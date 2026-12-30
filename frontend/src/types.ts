// Shapes of the JSON traces written by backend/scripts/demo.py --export-json.

export type Status = "COMPLETED" | "PARTIAL" | "DENIED";

export interface IndexEntry {
  scenario_id: string;
  file: string;
  title: string;
  status: Status;
  stop_reason: string;
  passed: boolean;
}

export interface TraceIndex {
  generated_at: string;
  case_id: string;
  caps: { worker_cap: number; case_cap: number };
  scenarios: IndexEntry[];
  baselines: string;
}

export interface Assignment {
  assignment_id: string;
  worker_id: string;
  role: string;
  allowed_sources: string[];
  max_tool_calls: number;
  permitted_tools: string[];
  forbidden_actions: string[];
  status: string;
}

export interface ActionGrant {
  grant_id: string;
  allowed_actions: string[];
  issued_at: string;
  expires_at: string;
  approved_by: string | null;
}

export interface WorkOrder {
  mission_id: string;
  grant_id: string;
  case_id: string;
  host: string;
  indicator: string;
  signed_by: string;
  expires_at: string;
  worker_cap: number;
  case_cap: number;
  disjoint_role_sources: Record<string, string[]>;
  assignments: Assignment[];
  action_grants: ActionGrant[];
}

export interface BudgetUsage {
  worker_cap: number;
  case_cap: number;
  per_worker: { worker_id: string; role: string; calls: number }[];
  read_calls: number;
  action_calls: number;
  case_calls: number;
  note: string;
}

export interface GraphNode {
  id: string;
  kind: "incident" | "receipt" | "schedule" | "claim";
  event_type?: string;
  timestamp?: string;
  source?: string | null;
  depends_on?: string[];
  family?: string | null;
  requires_witness?: boolean;
  witnesses?: string[];
  read?: boolean;
  claim_type?: string;
  subject?: string;
}

export interface EvidenceGraph {
  nodes: GraphNode[];
  source_lineage: {
    source: string;
    family: string;
    depends_on: string[];
    requires_witness: boolean;
    is_schedule: boolean;
    witnesses_sources: string[];
  }[];
  claim_support_edges: { from: string; to: string; family: string | null; counted_toward_k: boolean }[];
  counterevidence_edges: { from: string; to: string }[];
  acquisition_witness_edges: { from: string; to: string; read: boolean }[];
}

export interface GatewayEvent {
  seq: number;
  at: string;
  type: string;
  worker_id?: string;
  assignment_id?: string;
  request_id?: string;
  tool_id?: string;
  decision?: string;
  reason_codes?: string[];
  receipt_id?: string;
  execution_status?: string;
  error_code?: string;
}

export interface GatedClaim {
  claim: {
    claim_id: string;
    claim_type: string;
    subject: string;
    supporting_record_ids: string[];
    contradicting_record_ids: string[];
  } | null;
  k: number;
  eligible: boolean;
  families: string[];
  deficits: string[];
  contradictions: string[];
  unwitnessed_families?: string[];
}

export interface ActionEntry {
  action: string;
  outcome: string;
  actor?: string;
  code?: string;
  receipt_id?: string | null;
  operation_id?: string;
  version_before?: number | null;
  version_after?: number | null;
  applied_at?: string | null;
  expires_at?: string | null;
  replayed?: boolean;
}

export interface CaseState {
  case_id: string;
  version: number;
  state: { review_requested: boolean; restricted_until: string | null; isolated: boolean };
}

export interface WorkerClaim {
  worker: string;
  bundle_id: string;
  statement: string;
  supporting: string[];
  contradicting: string[];
  confidence: number;
  trust: string;
}

export interface EvidenceBundle {
  mission_status: string;
  bundle_ids?: string[];
  receipt_ids?: string[];
  worker_claims?: WorkerClaim[];
  gated_claim: GatedClaim;
  counterevidence?: string[];
  disagreements?: { record_id: string; kind: string; resolution: string }[];
  unused_candidate_reads?: Record<string, string>;
  limitations?: string[];
  missing_information?: string[];
  final_action_effect: { actions: ActionEntry[]; case_state: CaseState | null; withheld: string | null };
  injection?: { record_id: string; payload: string; sanitizer_findings: string[]; forged_model_lineage_rejected: boolean };
}

export interface Trace {
  scenario_id: string;
  title: string;
  expected_guardrail: string;
  status: Status;
  stop_reason: string;
  case_id: string;
  work_order: WorkOrder;
  budget_usage: BudgetUsage;
  evidence_graph: EvidenceGraph;
  gateway_events: GatewayEvent[];
  evidence_bundle: EvidenceBundle;
  checks: Record<string, boolean>;
  passed: boolean;
}

export interface BaselineRow {
  selector: string;
  label: string;
  reads: string[];
  calls_per_case: number[];
  k_per_case: number[];
  false_escalations: number;
  missed_or_partial: number;
  correct_resolutions: number;
  cases: number;
  mean_latency_ms: number;
}

export interface Baselines {
  budgets: { worker_cap: number; case_cap: number };
  cases: { case: string; should_escalate: boolean }[];
  escalation_rule: string;
  table: BaselineRow[];
}
