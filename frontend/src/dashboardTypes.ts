export interface AuditEvent {
  seq: number;
  at: string;
  type: string;
  event_id: string;
  worker_id?: string;
  request_id?: string;
  tool_id?: string;
  decision?: string;
  execution_status?: string;
  reason_codes?: string[];
  error_code?: string;
  state?: string;
  receipt_id?: string;
  stop_reason?: string;
}
export interface AuditPage { events: AuditEvent[]; next: number | null }
export interface HistoryEntry { mission_id: string; objective: string; status: string; updated_at: string }
export interface WorkAssignment {
  assignment_id: string; worker_id: string; task_objective: string; permission_class: string;
  permitted_tools: string[]; forbidden_actions: string[]; success_criteria: string[]; expires_at: string;
  signature_status: string; current: boolean; revoked: boolean; expired: boolean; calls_used: number;
  resource_limits: { max_tool_calls: number; max_tokens: number; max_wall_clock_seconds: number };
  stopping_conditions: { description: string; condition_type: string }[];
}
export interface WorkerRow {
  task_id: string; role: string; status: string; stop_reason: string | null;
  assignment: WorkAssignment | null; report: { summary: string } | null;
}
export interface ReceiptRow {
  receipt_id: string; tool: string; operation: string; permission: string; status: string;
  duration_ms: number; worker_id: string; error_code: string | null;
}
export interface Observation {
  evidence_id: string; integrity: string; content_digest?: string; source_record_id?: string;
  source?: string; timestamp?: string; worker_id?: string; receipt_id?: string; receipt_verification?: string;
  event_id?: string; batch_id?: string; source_id?: string; family_id?: string | null; acquisition_id?: string;
  document_digest?: string; original_ref?: string; record_id?: string; normalized_digest?: string;
  event_timestamp?: string; observation?: string;
}
export interface ClaimRow {
  claim_id: string; description: string; verification_status: string; explanation: string;
  supporting_evidence_ids: string[]; contradicting_evidence_ids: string[];
}
export interface Sensitivity { kind: string; removed_id: string; changed_premises: string[] }
export interface PolicyResult {
  qualifying_families: string[]; blockers: string[]; opposing_observations?: string[]; pending_observations?: string[];
}
export interface Decision {
  decision_ref?: string; case_version?: number; evidence_revision?: number; eligible?: boolean;
  before?: PolicyResult; after?: PolicyResult; dual_evidence?: PolicyResult; sensitivity?: Sensitivity[];
  family_rules?: { family_id: string; collector_ids: string[] }[];
  evidence?: { observations: { observation_id: string; family_id: string; stance: string }[];
               appraisals: { binding: { record_id: string }; witness_id: string; coverage: string; accepted: boolean }[] };
  input?: { observations: { observation_id: string; family_id: string; stance: string }[];
            appraisals: { binding: { record_id: string }; witness_id: string; coverage: string; accepted: boolean }[] };
  read_outcome?: string;
  read_plan?: { selected_query_id: string | null; candidates: { query_id: string; addressed_premises: string[] }[] };
}
export interface Approval {
  binding: { approval_id: string; action: string; case_id: string; worker_id: string; decision_ref: string;
             arguments_digest: string; expires_at: string; evidence_revision: number; case_version: number };
  state: string; approved_by: string | null;
}
export interface Snapshot {
  mission: HistoryEntry & { evidence_count: number; receipt_count: number; provider: string; task_count: number;
    budgets: { tokens_used: number | null; tokens_limit: number | null; evidence_bytes_used: number } };
  mode: "dataset" | "synthetic"; case_id: string | null; dataset_id: string | null;
  supervisor: string; issuer: string; grant_signature: string; deadline: string; elapsed_seconds: number;
  workers: WorkerRow[]; usage: { case_calls: number; case_cap: number; action_calls: number; read_calls: number };
  inference: { reported_tokens: number | null; incomplete_usage_attempts: number };
  runtime: { configured_worker_mode: string; cpu_limit_seconds: number | null; address_space_limit_mib: number | null;
    observations: { state: string; worker_id: string; landlock_abi: number; cpu_ms: number | null; resident_bytes: number | null }[] };
  decision: Decision | null; evidence: Observation[]; claims: ClaimRow[]; conclusion: string | null;
  conflicts: { contradiction_id: string; description: string; evidence_ids: string[]; preserved_as_unresolved: boolean }[];
  claim_alignments: { claim_ids: string[]; relationship: string }[];
  correlations: { correlation_id: string; source_record_ids: string[]; explanation: string }[];
  missing: string[]; limitations: string[]; failure: string | null;
  approvals: Approval[]; receipts: ReceiptRow[]; uncertain_operations: string[];
}
export interface IntakeSource {
  dataset_id: string; source_id: string; family_id: string | null; acquisition_id: string; requires_witness: boolean; hosts: string[];
}
export interface ImportBatch {
  batch: { batch_id: string; dataset_id: string; source_id: string; status: string; total: number; accepted: number;
    rejected: number; duplicates: number; document_error: string | null; document_digest: string | null };
  bytes: number | null; source_family: string | null; witness_required: boolean; timestamps: string | null;
  rows: { ordinal: number; reference: string; disposition: string; reason: string | null; event_id: string | null }[];
}
