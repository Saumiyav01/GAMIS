"""Local synthetic-only GAMIS runtime composition."""
from __future__ import annotations

import os
import threading
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from gamis.agents.orchestrator import MissionOrchestrator, MissionStore
from gamis.agents.intelligence import EvidenceIntelligence
from gamis.agents.supervisor import Supervisor
from gamis.agents.workers import WorkerAgent
from gamis.audit.events import AuditEventType, DatasetIntakePayload, WorkerRuntimePayload
from gamis.audit.ledger import SQLiteAuditLedger
from gamis.audit.recorder import AuditRecorder
from gamis.authority.persistence import PersistentAuthority
from gamis.authority.grants import issue_mission_grant
from gamis.authority.service import AuthorityService
from gamis.authority.verification import AssignmentVerifier
from gamis.evaluation.loader import load_all, load_seed
from gamis.evidence.store import EvidenceStore
from gamis.gateway import DEFAULT_TOOL_TIMEOUT_SECONDS, GatewayStore, GrantStatusStore, SecureToolGateway
from gamis.gateway.human import OperatorAccess
from gamis.ingestion.models import IngestionError
from gamis.ingestion.store import Intake, contains_datasets, private_state
from gamis.aggregation.case_evidence import HistoricalCapture
from gamis.aggregation.verification import revalidate_case_evidence
from gamis.llm.provider import LLMConfiguration, LLMError, LLMProvider, MockProvider, OllamaProvider, create_provider
from gamis.security.digest import canonical_digest
from gamis.llm.scoped import MissionInference
from gamis.schemas.assignment import WorkerIdentity
from gamis.schemas.common import Principal, PrincipalType
from gamis.schemas.mission import MissionGrant, ScopeEntry
from gamis.aggregation.gating import ClaimType
from gamis.aggregation.planner import SourcePlan, catalog_from_seed, distribute_to_roles, plan_sources
from gamis.evaluation.loader import load_all, load_seed
from gamis.schemas.separation import (CASE_TOOL_CALL_CAP, PREMISE_RESOURCE, source_scope_entries,
                                      validate_source_split)
from gamis.schemas.policy import PolicyVersion
from gamis.schemas.signature import SignedObjectType

from gamis.schemas.action import ACTION_GRANT_TTL, ActionGrant, ActionVerb
from gamis.security.deployment_keys import DeploymentKeyStore
from gamis.security.dev_keys import DevKeyStore
from gamis.security.keys import KeyManagementError
from gamis.security.signing import SignatureVerificationError, verify_object
from gamis.security.trust_io import save_trust_store
from gamis.tools.mock_tools import MockCaseAction, MockIntelLookup, MockLogSearch
from gamis.tools.sample_registry import SAMPLE_RESULT_VALIDATORS, build_sample_registry

DEFAULT_OBJECTIVE = (
    "Investigate suspicious network events and determine whether the available evidence supports a security incident."
)
POLICY = PolicyVersion(policy_id="gamis-sample-policy", version="1.0.0")
ROLE_TO_WORKER = {"evidence-reader": "worker-reader-1", "intel-analyst": "worker-intel-1",
                  "responder": "worker-responder-1"}
SUPERVISOR = Principal(principal_id="supervisor-local", principal_type=PrincipalType.SUPERVISOR)
WORKER_NAMES = {"evidence-reader": "Research Worker", "intel-analyst": "Analysis Worker",
                "responder": "Verification Worker"}


class LocalRuntime:
    """Owns the trust world and adapters; neither workers nor Supervisor receive adapter handles."""

    def __init__(self, state_dir: Path, *, configuration: LLMConfiguration | None = None,
                 provider: LLMProvider | None = None, concurrency: int | None = None, enable_intake: bool = False):
        self.state_dir = private_state(state_dir) if enable_intake else state_dir.expanduser().resolve()
        self.state_dir.mkdir(parents=True, exist_ok=True)
        if not enable_intake and contains_datasets(self.state_dir / "evidence.db"):
            raise IngestionError("DATASET_STATE_REQUIRES_LOCAL_OPERATOR_MODE")
        self.clock = lambda: datetime.now(timezone.utc)
        self.configuration = configuration or LLMConfiguration.from_environment()
        environment = os.getenv("GAMIS_ENV", "development").lower()
        if enable_intake and environment == "production":
            raise IngestionError("DATASET_STATE_REQUIRES_LOCAL_OPERATOR_MODE")
        if environment == "production" and self.configuration.provider != "mock":
            raise ValueError("the hosted demonstration requires GAMIS_LLM_PROVIDER=mock")
        self.provider = provider or create_provider(self.configuration)
        audit_path = self.state_dir / "audit.db"
        self.ledger = (SQLiteAuditLedger.open(audit_path, clock=self.clock) if audit_path.exists() else
                       SQLiteAuditLedger.create(audit_path, ledger_id="gamis-local-audit",
                                                actor=Principal(principal_id="audit-local",
                                                                principal_type=PrincipalType.AUDIT_SERVICE),
                                                clock=self.clock))
        self.recorder = AuditRecorder(self.ledger)
        self.intake = Intake(self.state_dir, on_record=self._record_intake, clock=self.clock) if enable_intake else None
        if environment == "production":
            key_dir = Path(os.getenv("GAMIS_PRODUCTION_KEY_DIR", str(self.state_dir / "deployment-keys")))
            self.keys = DeploymentKeyStore(key_dir, environ={
                "GAMIS_ENV": environment,
                "GAMIS_PRODUCTION_KEY_PASSWORD": os.getenv("GAMIS_PRODUCTION_KEY_PASSWORD", ""),
            })
        else:
            key_dir = Path(os.getenv("GAMIS_DEV_KEY_DIR", str(self.state_dir / "dev-keys")))
            self.keys = DevKeyStore(key_dir, environ={"GAMIS_ENV": environment,
                                                      "GAMIS_DEV_KEY_DIR": str(key_dir)})
        start = self.clock()
        self.issuer_signer = self._signer(
            "mission-issuer", Principal(principal_id="issuer-local", principal_type=PrincipalType.MISSION_ISSUER),
            SignedObjectType.MISSION_GRANT, start)
        self.authority_signer = self._signer(
            "authority", Principal(principal_id="authority-local", principal_type=PrincipalType.AUTHORITY_SERVICE),
            SignedObjectType.AGENT_ASSIGNMENT, start)
        self.gateway_signer = self._signer(
            "gateway", Principal(principal_id="gateway-local", principal_type=PrincipalType.TOOL_GATEWAY),
            SignedObjectType.TOOL_RECEIPT, start)
        registry_signer = self._signer(
            "registry", Principal(principal_id="registry-local", principal_type=PrincipalType.REGISTRY_ADMIN),
            SignedObjectType.TOOL_REGISTRY, start)
        self.worker_signers = {}
        for role, worker_id in ROLE_TO_WORKER.items():
            self.worker_signers[role] = self._signer(
                f"worker-{role}", Principal(principal_id=worker_id, principal_type=PrincipalType.WORKER),
                SignedObjectType.EVIDENCE_BUNDLE, start)
        self.supervisor_signer = self._signer("supervisor-action-auth", SUPERVISOR,
                                             SignedObjectType.SUPERVISOR_REQUEST, start)
        self.audit_signer = self._signer(
            "audit-checkpoint", Principal(principal_id="audit-local", principal_type=PrincipalType.AUDIT_SERVICE),
            SignedObjectType.AUDIT_CHECKPOINT, start)
        save_trust_store(self.keys.trust_store, self.state_dir / "trust.json")

        self.registry = build_sample_registry(POLICY, Principal(principal_id="registry-local",
                                                               principal_type=PrincipalType.REGISTRY_ADMIN),
                                              recorder=self.recorder)
        self.action_enabled = (os.getenv("GAMIS_ACTION_ENABLED", "false").strip().lower() == "true"
                               and environment != "production" and not enable_intake)
        if self.action_enabled:
            self.registry.set_enabled("case_action", "1.0.0", True,
                                      actor=Principal(principal_id="registry-local",
                                                      principal_type=PrincipalType.REGISTRY_ADMIN))
        self.registry.seal(registry_signer, start)
        state_db = self.state_dir / "gateway.db"
        self.grant_status = GrantStatusStore(state_db, recorder=self.recorder, actor=self.issuer_signer.principal)
        self.worker_directory = PersistentAuthority(state_db, self.recorder, self.authority_signer.principal,
                                                    lambda: self.clock())
        for role, worker_id in ROLE_TO_WORKER.items():
            worker = WorkerIdentity(worker_id=worker_id, worker_role=role, display_name=WORKER_NAMES[role],
                                    enabled=True, registered_at=start)
            self.worker_directory.register(worker_id, PrincipalType.WORKER, self.worker_signers[role].public_key_raw(),
                                           worker=worker)
        self.worker_directory.register(SUPERVISOR.principal_id, PrincipalType.SUPERVISOR,
                                       self.supervisor_signer.public_key_raw())
        self.authority = AuthorityService(
            signer=self.authority_signer, trust_store=self.keys.trust_store, registry=self.registry.read_only(),
            workers=self.worker_directory, grant_status=self.grant_status, active_policy=POLICY,
            clock=self.clock, ledger=self.worker_directory, recorder=self.recorder)
        self.verifier = AssignmentVerifier(self.keys.trust_store, self.clock)
        self.operators = OperatorAccess(os.getenv("GAMIS_APPROVERS_FILE"), {SUPERVISOR.principal_id,
                                        *ROLE_TO_WORKER.values()})
        seeds = load_all()
        historical = tuple(HistoricalCapture.model_validate(item) for item in load_seed("capture_witnesses"))
        self.gateway_store = GatewayStore(state_db, recorder=self.recorder, actor=self.gateway_signer.principal,
            authority_clock=lambda: self.clock(), allow_legacy_actions=environment == "test" and not enable_intake,
            operator_active=self.operators.is_operator,
            case_revalidator=lambda db, mission, case, decision, now: revalidate_case_evidence(
                db, mission, case, decision, now, self.keys.trust_store, seeds["logs"], historical))
        self.evidence = EvidenceStore.open(self.state_dir / "evidence.db", self.state_dir / "evidence-objects",
                                           clock=self.clock, audit=self.ledger, trust_store=self.keys.trust_store)
        self.log_adapter = MockLogSearch(seeds["logs"])
        self.intel_adapter = MockIntelLookup(seeds["intel"])
        self.action_adapter = MockCaseAction(enabled=False)
        self.gateway = SecureToolGateway(
            verifier=self.verifier, trust_store=self.keys.trust_store, registry=self.registry.read_only(),
            grant_status=self.grant_status, signer=self.gateway_signer, clock=self.clock,
            workers=self.worker_directory,
            adapters={("log_search", "search"): self._log_search if enable_intake else self.log_adapter,
                      ("intel_lookup", "lookup"): self.intel_adapter,
                      ("case_action", "execute"): self.action_adapter},
            worker_public_keys={ROLE_TO_WORKER[role]: signer.public_key_raw()
                                for role, signer in self.worker_signers.items()},
            store=self.gateway_store, scope_validator=self._scope_check, recorder=self.recorder,
            evidence_store=self.evidence,
            result_validators=SAMPLE_RESULT_VALIDATORS,
            supervisor_public_keys={SUPERVISOR.principal_id: self.supervisor_signer.public_key_raw()},
            tool_timeout_seconds=float(os.getenv("GAMIS_TOOL_TIMEOUT_SECONDS", str(DEFAULT_TOOL_TIMEOUT_SECONDS))))
        self.mission_store = MissionStore(self.state_dir / "missions.db")
        self.concurrency = concurrency if concurrency is not None else int(os.getenv("GAMIS_WORKER_CONCURRENCY", "3"))
        if self.concurrency < 1 or self.concurrency > 32:
            raise ValueError("GAMIS_WORKER_CONCURRENCY must be between 1 and 32")
        self.worker_mode = os.getenv("GAMIS_WORKER_MODE", "compatibility" if environment == "production" else "contained")
        if self.worker_mode not in {"contained", "compatibility"}:
            raise ValueError("GAMIS_WORKER_MODE must be contained or compatibility")
        self.worker_cpu_seconds = int(os.getenv("GAMIS_WORKER_CPU_SECONDS", "2"))
        self.worker_memory_mb = int(os.getenv("GAMIS_WORKER_MEMORY_MB", "192"))
        if not 1 <= self.worker_cpu_seconds <= 30 or not 64 <= self.worker_memory_mb <= 1024:
            raise ValueError("worker kernel limits require 1–30 CPU seconds and 64–1024 MiB")
        self._worker_slots = (threading.BoundedSemaphore(self.concurrency)
                              if self.worker_mode == "contained" else None)
        self._closed = False

    def _record_intake(self, operation, dataset, subject, digest):
        self.recorder.emit(AuditEventType.DATASET_INTAKE_RECORDED,
            Principal(principal_id="intake-local", principal_type=PrincipalType.EVIDENCE_SERVICE), subject,
            DatasetIntakePayload(operation=operation, dataset_id=dataset, subject_id=subject, digest=digest))

    def _record_worker_runtime(self, assignment, child, state):
        cpu_ms, resident = child.measurements()
        self.recorder.emit(AuditEventType.WORKER_RUNTIME_OBSERVED, self.authority_signer.principal,
            assignment.assignment_id, WorkerRuntimePayload(state=state, landlock_abi=child.landlock_abi,
                                                            cpu_ms=cpu_ms, resident_bytes=resident),
            mission_id=assignment.mission_id, grant_id=assignment.grant_id,
            assignment_id=assignment.assignment_id, worker_id=assignment.worker_id)

    def _log_search(self, arguments):
        dataset = arguments.get("dataset_id")
        if dataset is None:
            return self.log_adapter(arguments)
        if self.intake is None:
            raise IngestionError("DATASET_NOT_AVAILABLE")
        return self.intake.search(dataset, arguments["source"], arguments["host"], arguments["limit"])

    @staticmethod
    def _scope_check(request, assignment, grant) -> bool:
        scope = {item.resource_type: item.selector for item in assignment.authorized_scope}
        if scope.get("dataset") != "synthetic-seeds":
            return (request.tool_id == "log_search" and request.arguments.get("dataset_id") == scope.get("dataset")
                    and request.arguments.get("host") == scope.get("host")
                    and set(request.arguments) == {"dataset_id", "host", "source", "limit"}
                    and type(request.arguments.get("limit")) is int and 1 <= request.arguments["limit"] <= 5)
        if request.tool_id == "log_search":
            return "dataset_id" not in request.arguments and request.arguments.get("host") == scope.get("host")
        if request.tool_id == "intel_lookup":
            return request.arguments.get("indicator") == scope.get("indicator")
        return False

    def create_grant(self, objective: str, host: str, indicator: str,
                     sources_by_role: Mapping[str, Sequence[str]] | None = None, *,
                     case_id: str | None = None, premise_sources: tuple[str, ...] = (),
                     case_effects: tuple[str, ...] = (), dataset_id: str = "synthetic-seeds",
                     max_tool_calls: int | None = None, max_tokens: int | None = None) -> MissionGrant:
        calls = CASE_TOOL_CALL_CAP if max_tool_calls is None else max_tool_calls
        tokens = 100_000 if max_tokens is None else max_tokens
        if type(calls) is not int or not 1 <= calls <= CASE_TOOL_CALL_CAP or type(tokens) is not int or not 8_000 <= tokens <= 100_000:
            raise ValueError("requested mission budget exceeds approved limits")
        registered = dataset_id != "synthetic-seeds"
        if self.intake is not None and not registered:
            raise IngestionError("DATASET_SCOPE_REQUIRED")
        if registered:
            if self.intake is None or self.worker_mode != "contained" or not case_id or not sources_by_role or case_effects or premise_sources:
                raise IngestionError("READ_ONLY_CONTAINED_DATASET_SCOPE_REQUIRED")
            for sources in sources_by_role.values():
                for source in sources:
                    self.intake.source(dataset_id, source)
        if sources_by_role:
            validate_source_split(sources_by_role, ROLE_TO_WORKER)
        if (case_id is not None and not sources_by_role) or (premise_sources and case_id is None):
            raise ValueError("governed case and premise sources require a scoped case plan")
        if case_effects and (case_id is None or not self.action_enabled):
            raise ValueError("case effects require an enabled, scoped case plan")
        effects = tuple(ActionVerb(verb) for verb in case_effects)
        if premise_sources:
            initial = {source for sources in sources_by_role.values() for source in sources}
            if len(initial) >= CASE_TOOL_CALL_CAP or initial.intersection(premise_sources):
                raise ValueError("premise reads need a separate source and one available case call")
        now = self.clock()
        mission_id = f"MIS-{uuid.uuid4().hex[:12]}"
        grant_id = f"GRANT-{uuid.uuid4().hex[:12]}"
        permitted_operations = ({"tool_id": "log_search", "operation_id": "search", "permission_class": "READ"},)
        if not registered:
            permitted_operations += ({"tool_id": "intel_lookup", "operation_id": "lookup", "permission_class": "READ"},)
        raw = {
            "mission_id": mission_id, "grant_id": grant_id, "mission_objective": objective,
            "authorized_scope": [
                ScopeEntry(resource_type="dataset", selector=dataset_id).model_dump(mode="json"),
                ScopeEntry(resource_type="host", selector=host).model_dump(mode="json"),
                ScopeEntry(resource_type="indicator", selector=indicator).model_dump(mode="json"),
                *(e.model_dump(mode="json") for e in source_scope_entries(sources_by_role or {})),
                *([ScopeEntry(resource_type="case", selector=case_id)] if case_id is not None else []),
                *(ScopeEntry(resource_type="case-effect", selector=verb.value) for verb in effects),
                *(ScopeEntry(resource_type=PREMISE_RESOURCE, selector=source) for source in premise_sources)],
            "permitted_roles": tuple(ROLE_TO_WORKER),
            "permitted_tools": tuple(operation["tool_id"] for operation in permitted_operations),
            "permitted_operations": permitted_operations,
            "permitted_permission_classes": ("READ",), "maximum_worker_count": 3,
            "global_resource_limits": {"max_tool_calls": calls, "max_wall_clock_seconds": 3600,
                                       "max_tokens": tokens, "max_cost_units": 1000,
                                       "max_evidence_bytes": 1_000_000},
            "approval_requirements": (), "evidence_requirements": [{
                "requirement_id": "tool-receipts", "description": "All tool-derived evidence links a signed receipt",
                "minimum_items": 1, "require_tool_receipts": True, "accepted_source_types": ["TOOL_RESULT"],
                "applies_to_roles": ()}],
            "policy_version": POLICY.model_dump(mode="json"), "issued_at": now,
            "expires_at": now + (timedelta(hours=1) if case_id is not None else timedelta(days=30)),
            "issuer_identity": self.issuer_signer.principal,
            "revocation_reference": f"REV-{uuid.uuid4().hex[:12]}",
        }
        grant = MissionGrant.model_validate(raw)
        grant = issue_mission_grant(grant, self.issuer_signer, now=now, recorder=self.recorder)
        if case_id is not None:
            self.gateway_store.register_case_mission(grant, case_id)
        self.grant_status.activate(grant, now)
        return grant

    def submit(self, objective: str = DEFAULT_OBJECTIVE, *, host: str = "web-01",
               indicator: str = "203.0.113.50",
               sources_by_role: Mapping[str, Sequence[str]] | None = None) -> Any:
        self.validate_provider(self.configuration, self.provider)
        grant = self.create_grant(objective, host, indicator, sources_by_role)
        return self.execute_grant(grant, objective, host=host, indicator=indicator,
                                  configuration=self.configuration, provider_instance=self.provider)

    def plan_sources(self, claim_type: ClaimType, host: str, *, read_sources: Sequence[str] = (),
                     min_families: int = 2) -> tuple[SourcePlan, dict[str, tuple[str, ...]]]:
        """Deterministic, model-free source plan for one case plus its disjoint role split (see aggregation.planner).
        The catalog comes from trusted seed/adapter metadata only."""
        catalog = catalog_from_seed(load_all()["logs"], host=host)
        plan = plan_sources(claim_type, catalog, read_sources=read_sources, min_families=min_families,
                            remaining_calls=CASE_TOOL_CALL_CAP - len(read_sources))
        return plan, distribute_to_roles(plan.reads, catalog)

    def submit_planned(self, claim_type: ClaimType, objective: str = DEFAULT_OBJECTIVE, *, host: str,
                       indicator: str, min_families: int = 2) -> Any:
        """Plan the smallest source set that can raise k (always including the change schedule), then run it
        under the normal source-separated grant, so the 3-per-worker / 8-per-case caps still apply."""
        _, sources_by_role = self.plan_sources(claim_type, host, min_families=min_families)
        return self.submit(objective, host=host, indicator=indicator, sources_by_role=sources_by_role)

    def issue_action_grant(self, mission_id: str, case_id: str, allowed_actions: Sequence[str], *,
                           issued_at: datetime | None = None) -> ActionGrant:
        """Issue an ACTION grant (separate from the read-only MissionGrant) with the fixed 15-minute TTL."""
        if not self.action_enabled:
            raise RuntimeError("simulated case actions are disabled (GAMIS_ACTION_ENABLED / production)")
        issued_at = issued_at or self.clock()
        grant = ActionGrant(grant_id=f"AGR-{uuid.uuid4().hex[:12]}", mission_id=mission_id, case_id=case_id,
                            allowed_actions=tuple(ActionVerb(a) for a in allowed_actions), issued_at=issued_at,
                            expires_at=issued_at + ACTION_GRANT_TTL)
        return self.gateway_store.issue_action_grant(grant)

    def approve_action_grant(self, grant_id: str, approver_id: str, *, operation_id: str,
                             expected_version: int, justification_ref: str) -> ActionGrant:
        """Trusted local operator entry point. Bind approval to one proposed isolate operation."""
        if approver_id == SUPERVISOR.principal_id or approver_id in ROLE_TO_WORKER.values():
            raise ValueError("an agent principal cannot approve a case action")
        return self.gateway_store.approve_action_grant(
            grant_id, approver_id, self.clock(), operation_id=operation_id,
            expected_version=expected_version, justification_ref=justification_ref)

    def action_supervisor(self) -> Supervisor:
        """A supervisor holding the gateway action channel, for actions taken after an investigation."""
        return Supervisor(provider=self.provider, model="gamis-deterministic-mock", authority=self.authority,
                          worker_by_role=ROLE_TO_WORKER, clock=self.clock, provider_name=self.configuration.provider,
                          action_gateway=self.gateway, action_signer=self.supervisor_signer)

    @staticmethod
    def validate_provider(configuration: LLMConfiguration, provider: LLMProvider) -> tuple[str, ...]:
        if configuration.provider != "ollama":
            return ()
        try:
            available_models = set(provider.list_models())
        except LLMError as exc:
            raise RuntimeError(
                f"Cannot reach Ollama at {configuration.endpoint}. Start Ollama or run "
                f"`ollama serve`, then retry. Details: {exc}") from exc
        models = {configuration.supervisor_model,
                  *(configuration.model_for_role(role) for role in ROLE_TO_WORKER)}
        missing = sorted(model for model in models if model not in available_models)
        if missing:
            raise RuntimeError(
                f"Ollama model(s) {', '.join(repr(model) for model in missing)} are not installed. "
                f"Run `ollama pull {missing[0]}` or configure GAMIS_SUPERVISOR_MODEL / GAMIS_WORKER_MODEL.")
        return tuple(sorted(available_models))

    def execute_grant(self, grant: MissionGrant, objective: str, *, host: str = "web-01",
                      indicator: str = "203.0.113.50", configuration: LLMConfiguration | None = None,
                      provider_instance: LLMProvider | None = None,
                      after_collect: Callable | None = None) -> Any:
        configuration = configuration or self.configuration
        provider_instance = provider_instance or (
            self.provider if configuration == self.configuration else create_provider(configuration))
        try:
            self.validate_provider(configuration, provider_instance)
            orchestrator = self._orchestrator(grant, configuration=configuration,
                                               provider_instance=provider_instance)
            report = orchestrator.run(grant, objective, host=host, indicator=indicator,
                                      defer_completion=after_collect is not None)
            if self.mission_store.cancel_requested(grant.mission_id)[0]:
                cancelled = report.model_copy(update={"status": "cancelled"})
                return self._add_evidence_intelligence(cancelled)
            report = self._add_evidence_intelligence(report, persist=after_collect is None)
            if after_collect is not None:
                collected = after_collect(report, orchestrator)
                if collected is report:
                    self.mission_store.finish(report, self.clock())
                else:
                    report = self._add_evidence_intelligence(collected)
                orchestrator._checkpoint(grant)
        except Exception as exc:
            try:
                cancelled, _ = self.mission_store.cancel_requested(grant.mission_id)
            except KeyError:
                cancelled = False  # Provider validation can fail before the mission row exists.
            if not cancelled:
                self.grant_status.suspend(grant.grant_id, self.clock(),
                                          f"mission execution failed: {type(exc).__name__}"[:250])
            raise
        if self.mission_store.mission(grant.mission_id)["status"] == "COMPLETE":
            self.grant_status.complete(grant.grant_id, self.clock())
        return report

    def resume(self, mission_id: str, *, configuration: LLMConfiguration | None = None,
               provider_instance: LLMProvider | None = None) -> Any:
        configuration = configuration or self.configuration
        provider_instance = provider_instance or (
            self.provider if configuration == self.configuration else create_provider(configuration))
        mission = self.mission_store.mission(mission_id)
        grant = self.mission_store.grant(mission_id)
        if any(entry.resource_type == "case" for entry in grant.authorized_scope):
            raise RuntimeError("governed case recovery preserves the last decision; submit a new scoped mission")
        status = self.grant_status.get(grant.grant_id)
        if status is None or status.state.value != "ACTIVE":
            raise RuntimeError("mission cannot resume: its durable grant is not ACTIVE")
        if mission["status"] not in {"RUNNING", "PARTIAL", "INTERRUPTED"}:
            raise RuntimeError(f"mission cannot resume from status {mission['status']}")
        if grant.expires_at <= self.clock():
            raise RuntimeError("mission cannot resume: the signed grant has expired")
        try:
            verify_object(grant, self.keys.trust_store, now=self.clock())
        except SignatureVerificationError as exc:
            raise RuntimeError(f"mission cannot resume: signed grant verification failed: {exc}") from exc
        self.validate_provider(configuration, provider_instance)
        checkpoint = self.mission_store.verify_checkpoints(mission_id)
        if checkpoint is None:
            raise RuntimeError("mission cannot resume: no integrity-verified checkpoint exists")
        self._verify_checkpoint_audit(mission_id, checkpoint)
        assignments = tuple(task["assignment"] for task in self.mission_store.tasks(mission_id)
                            if task["assignment"] is not None)
        self._verify_checkpoint_progress(mission_id, checkpoint)
        self.authority._restore_assignments(grant, assignments)
        host, indicator = self.mission_target(grant)
        try:
            report = self._orchestrator(grant, configuration=configuration,
                                        provider_instance=provider_instance).resume(
                                            mission_id, host=host, indicator=indicator)
            report = self._add_evidence_intelligence(report)
        except Exception as exc:
            self.grant_status.suspend(grant.grant_id, self.clock(),
                                      f"mission recovery failed: {type(exc).__name__}"[:250])
            raise
        if report.status == "complete":
            self.grant_status.complete(grant.grant_id, self.clock())
        return report

    @staticmethod
    def mission_target(grant: MissionGrant) -> tuple[str, str]:
        """The host and indicator a mission was authorized for, read from its signed (and verified) grant scope.
        Fails instead of guessing when the persisted scope does not name exactly one of each."""
        def one(resource_type: str) -> str:
            values = [e.selector for e in grant.authorized_scope if e.resource_type == resource_type]
            if len(values) != 1:
                raise RuntimeError(f"mission cannot resume: its grant scope names {len(values)} {resource_type} "
                                   "entries; exactly one is required")
            return values[0]
        return one("host"), one("indicator")

    def cancel(self, mission_id: str, reason: str = "Operator requested cancellation.") -> None:
        self.mission_store.mission(mission_id)
        grant = self.mission_store.grant(mission_id)
        requested, _ = self.mission_store.cancel_requested(mission_id)
        if requested:
            return
        status = self.grant_status.get(grant.grant_id)
        if status is None or status.state.value != "ACTIVE":
            raise RuntimeError("mission cannot be cancelled because its durable grant is not ACTIVE")
        self.mission_store.request_cancel(mission_id, reason)
        self.grant_status.suspend(grant.grant_id, self.clock(), reason[:250])
        self._checkpoint_callback(grant, self.mission_store.create_checkpoint(
            mission_id, self.clock(), external_state=self._checkpoint_context(grant)))
        self.recorder.recovery_event(
            AuditEventType.MISSION_CANCELLED, Principal(principal_id="supervisor-local",
                                                        principal_type=PrincipalType.SUPERVISOR),
            mission_id=mission_id, grant_id=grant.grant_id, correlation_id=mission_id,
            state="CANCEL_REQUESTED", reason=reason)

    def _orchestrator(self, grant: MissionGrant, *, configuration: LLMConfiguration | None = None,
                      provider_instance: LLMProvider | None = None) -> MissionOrchestrator:
        configuration = configuration or self.configuration
        provider_instance = provider_instance or self.provider
        if self.intake is not None and type(provider_instance) is MockProvider:
            provider_instance = MockProvider(registered_dataset=True)
        supervisor_model = (configuration.supervisor_model if configuration.provider == "ollama"
                            else "gamis-deterministic-mock")
        worker_models = {role: configuration.model_for_role(role)
                         if configuration.provider == "ollama" else "gamis-deterministic-mock"
                         for role in ROLE_TO_WORKER}
        worker_model = configuration.worker_model if configuration.provider == "ollama" else \
            "gamis-deterministic-mock"
        inference = None
        if isinstance(provider_instance, OllamaProvider):
            def active_seconds() -> float:
                status = self.grant_status.get(grant.grant_id)
                if status is None or status.state.value != "ACTIVE":
                    raise LLMError("signed mission grant is inactive for inference")
                return (grant.expires_at - self.clock()).total_seconds()

            inference = MissionInference(provider_instance, self.mission_store, grant, active_seconds)
        supervisor = Supervisor(provider=provider_instance, model=supervisor_model,
                                authority=self.authority, worker_by_role=ROLE_TO_WORKER, clock=self.clock,
                                provider_name=configuration.provider, worker_model=worker_model,
                                worker_models=worker_models, action_gateway=self.gateway,
                                action_signer=self.supervisor_signer, inference=inference,
                                evidence_lookup=lambda evidence_id: self.evidence.get_evidence(
                                    evidence_id, purpose="supervisor consolidation"))
        workers = {
            role: WorkerAgent(worker_id=worker_id, role=role, signer=self.worker_signers[role],
                              gateway=self.gateway, provider=provider_instance, model=worker_models[role],
                              clock=self.clock, evidence_store=self.evidence, inference=inference,
                              containment_slots=self._worker_slots, cpu_seconds=self.worker_cpu_seconds,
                              memory_mb=self.worker_memory_mb, observe_runtime=self._record_worker_runtime,
                              token_budget=lambda assignment, count, g=grant:
                              self.mission_store.reserve_tokens(g.mission_id, assignment, count, g))
            for role, worker_id in ROLE_TO_WORKER.items()
        }
        return MissionOrchestrator(
            supervisor=supervisor, workers=workers, store=self.mission_store, clock=self.clock,
            concurrency=self.concurrency,
            task_timeout_seconds=(configuration.timeout_seconds + 30 if inference is None else
                                  configuration.timeout_seconds * (configuration.retries + 1) + 30),
            mission_timeout_seconds=max(600, (configuration.timeout_seconds + 30) * 3),
            checkpoint_context=self._checkpoint_context, checkpoint_callback=self._checkpoint_callback,
            recovery_callback=self._recovery_callback)

    def _add_evidence_intelligence(self, report, *, persist: bool = True):
        lineage = None
        if self.intake is not None:
            grant = self.mission_store.grant(report.mission_id)
            dataset = next(item.selector for item in grant.authorized_scope if item.resource_type == "dataset")

            def lineage(item):
                event = self.intake.event(item.source_record_id)
                if (event.dataset_id != dataset or not isinstance(item.content, Mapping)
                        or canonical_digest(self.intake.project(event, item.content["source"])) != item.integrity_digest):
                    raise IngestionError("DATASET_LINEAGE_MISMATCH")
                return event.content_digest, event.family_id

        intelligence = EvidenceIntelligence(self.evidence).analyze(
            report.mission_id, report.worker_reports, report.claims,
            model_interpretations=report.active_provider == "ollama" or lineage is not None, registered_lineage=lineage)
        enriched = type(report).model_validate({
            **report.model_dump(mode="python"), "evidence_intelligence": intelligence.model_dump(mode="python"),
            "evidence_count": intelligence.evidence_count, "receipt_count": len(intelligence.receipt_ids),
            "receipt_ids": intelligence.receipt_ids,
        })
        if persist:
            self.mission_store.finish(enriched, self.clock())
        return enriched

    def _checkpoint_context(self, grant: MissionGrant) -> dict[str, Any]:
        status = self.grant_status.get(grant.grant_id)
        receipts = tuple(sorted(receipt.receipt_id for receipt in self.gateway_store.list_receipts()
                                if receipt.mission_id == grant.mission_id))
        return {
            "durable_grant_state": None if status is None else status.state.value,
            "gateway": self.gateway_store.checkpoint_state(grant.mission_id),
            "evidence_ids": self.evidence.list_evidence_ids(mission_id=grant.mission_id),
            "receipt_ids": receipts,
        }

    def _checkpoint_callback(self, grant: MissionGrant, checkpoint: Mapping[str, Any]) -> None:
        self.recorder.recovery_event(
            AuditEventType.MISSION_CHECKPOINT_CREATED,
            Principal(principal_id="supervisor-local", principal_type=PrincipalType.SUPERVISOR),
            mission_id=grant.mission_id, grant_id=grant.grant_id,
            correlation_id=checkpoint["checkpoint_id"], checkpoint_id=checkpoint["checkpoint_id"],
            checkpoint_digest=checkpoint["digest"], state="PERSISTED")

    def _recovery_callback(self, event_name: str, grant: MissionGrant, **fields: Any) -> None:
        self.recorder.recovery_event(
            AuditEventType[event_name],
            Principal(principal_id="supervisor-local", principal_type=PrincipalType.SUPERVISOR),
            mission_id=grant.mission_id, grant_id=grant.grant_id,
            correlation_id=fields.get("task_id", fields.get("checkpoint_id", grant.mission_id)),
            **fields)

    def _verify_checkpoint_audit(self, mission_id: str, checkpoint: Mapping[str, Any]) -> None:
        for event in self.ledger.iter_events():
            if (event.event_type is AuditEventType.MISSION_CHECKPOINT_CREATED
                    and event.mission_id == mission_id
                    and event.event_payload.get("checkpoint_id") == checkpoint["checkpoint_id"]
                    and event.event_payload.get("checkpoint_digest") == checkpoint["digest"]):
                return
        raise RuntimeError("latest mission checkpoint does not match the append-only audit ledger")

    def _verify_checkpoint_progress(self, mission_id: str, checkpoint: Mapping[str, Any]) -> None:
        expected = checkpoint["state"]["external_state"]
        gateway_expected = expected.get("gateway", {})
        gateway_current = self.gateway_store.checkpoint_state(mission_id)
        for key in ("tool_usage", "evidence_usage"):
            current_by_key = {
                tuple(sorted((name, value) for name, value in row.items() if name not in {"calls", "byte_count"})):
                row.get("calls", row.get("byte_count", 0))
                for row in gateway_current.get(key, ())
            }
            for row in gateway_expected.get(key, ()):
                identity = tuple(sorted((name, value) for name, value in row.items()
                                        if name not in {"calls", "byte_count"}))
                expected_count = row.get("calls", row.get("byte_count", 0))
                if current_by_key.get(identity, 0) < expected_count:
                    raise RuntimeError(f"mission cannot resume: persistent {key} budget usage moved backwards")
        current_actions = {row["idempotency_key"]: row for row in gateway_current.get("actions", ())}
        for row in gateway_expected.get("actions", ()):
            current = current_actions.get(row["idempotency_key"])
            allowed = {
                "RESERVED": {"RESERVED", "DISPATCHED", "COMMITTED", "VERIFIED", "UNCERTAIN"},
                "DISPATCHED": {"DISPATCHED", "COMMITTED", "VERIFIED", "UNCERTAIN"},
                "COMMITTED": {"COMMITTED", "VERIFIED", "UNCERTAIN"},
                "VERIFIED": {"VERIFIED"},
                "UNCERTAIN": {"UNCERTAIN", "VERIFIED"},
            }
            if current is None or current["state"] not in allowed.get(row["state"], set()):
                raise RuntimeError("mission cannot resume: persisted action state moved backwards or disappeared")
        expected_ids = set(expected.get("evidence_ids", ()))
        if not expected_ids <= set(self.evidence.list_evidence_ids(mission_id=mission_id)):
            raise RuntimeError("mission cannot resume: persisted evidence inventory moved backwards")
        expected_receipts = set(expected.get("receipt_ids", ()))
        current_receipts = {receipt.receipt_id for receipt in self.gateway_store.list_receipts()
                            if receipt.mission_id == mission_id}
        if not expected_receipts <= current_receipts:
            raise RuntimeError("mission cannot resume: persisted receipt inventory moved backwards")

    def close(self) -> None:
        if self._closed:
            return
        self.mission_store.close()
        self.evidence.close()
        if self.intake is not None:
            self.intake.close()
        self.gateway_store.close()
        self.grant_status.close()
        self.worker_directory.close()
        self.ledger.close()
        self._closed = True

    def _signer(self, name: str, principal: Principal, object_type: SignedObjectType, now: datetime):
        try:
            signer = self.keys.current(name)
        except KeyManagementError:
            return self.keys.create_key(name, principal, (object_type,), now)
        record = self.keys.trust_store.get(signer.key_id)
        if signer.principal != principal or record is None or object_type not in record.allowed_object_types:
            raise KeyManagementError(f"persisted development key {name!r} has an unexpected identity or purpose")
        return signer

    def __enter__(self) -> "LocalRuntime":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


def default_state_dir() -> Path:
    return Path(os.getenv("GAMIS_STATE_DIR") or os.getenv("GAMIS_HOME") or Path.home() / ".gamis")


def with_provider(configuration: LLMConfiguration, provider: str | None) -> LLMConfiguration:
    return configuration if provider is None else replace(configuration, provider=provider)


def open_runtime(*, provider: str | None = None, concurrency: int | None = None,
                 state_dir: Path | None = None) -> LocalRuntime:
    config = with_provider(LLMConfiguration.from_environment(), provider)
    return LocalRuntime(state_dir or default_state_dir(), configuration=config, concurrency=concurrency)
