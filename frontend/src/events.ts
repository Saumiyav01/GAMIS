import type { LiveEvent, LiveEventKind } from "./api";

const limit = 1024;
const timelineLimit = 160;

function wellFormed(kind: LiveEventKind, data: Record<string, unknown>) {
  if (data.seq !== undefined && (!Number.isSafeInteger(data.seq) || Number(data.seq) < 1)) return false;
  if (data.reason_codes !== undefined && (!Array.isArray(data.reason_codes) || data.reason_codes.some((code) => typeof code !== "string"))) return false;
  if (kind === "grant_issued") return typeof data.grant_id === "string" && typeof data.host === "string";
  if (kind === "step") return typeof data.task_id === "string" && typeof data.status === "string";
  if (kind === "complete") {
    const budget = data.budget as Record<string, unknown> | null;
    const trace = data.trace as Record<string, unknown> | null;
    return typeof data.status === "string" && typeof data.verdict === "string" && budget
      && Number.isSafeInteger(budget.case_calls) && Number.isSafeInteger(budget.case_cap)
      && (trace === null || (trace && trace.work_order && trace.evidence_graph && trace.evidence_bundle && Array.isArray(trace.gateway_events)));
  }
  return true;
}

export function parseEvent(kind: LiveEventKind, message: Pick<MessageEvent, "data" | "lastEventId">, mission: string) {
  try {
    if (typeof message.data !== "string" || message.data.length > 2_000_000) return null;
    const data = JSON.parse(message.data);
    const id = Number(message.lastEventId);
    if (!Number.isSafeInteger(id) || id < 0 || !data || data.mission_id !== mission
      || (kind !== "timeout" && (id === 0 || typeof data.event_key !== "string" || data.event_key.length > 512))
      || !wellFormed(kind, data)) return null;
    return { id, event: kind, data } as LiveEvent;
  } catch {
    return null;
  }
}

export class MissionEvents {
  private readonly events = new Map<string, LiveEvent>();
  private ledgerFloor = 0;

  add(event: LiveEvent) {
    const key = String(event.data.event_key);
    const seq = Number(event.data.seq) || 0;
    if (this.events.has(key) || (seq > 0 && seq <= this.ledgerFloor)) return false;
    this.events.set(key, event);
    if (this.events.size > limit) {
      let oldest: string | undefined;
      let minimum = Infinity;
      for (const [candidate, record] of this.events) {
        const order = Number(record.data.seq) || 0;
        if (order < minimum) { minimum = order; oldest = candidate; }
      }
      if (oldest !== undefined) this.events.delete(oldest);
      if (minimum > this.ledgerFloor) this.ledgerFloor = minimum;
    }
    return true;
  }

  visible() {
    const ordered = [...this.events.values()].sort((a, b) => {
      const rank = (row: LiveEvent) => row.event === "complete" ? Infinity : (Number(row.data.seq) || 0);
      const left = rank(a), right = rank(b);
      return left === right ? a.id - b.id : left - right;
    });
    return ordered.slice(-timelineLimit);
  }
}
