import type { Baselines, Trace, TraceIndex } from "./types";

// Traces are static files under public/traces/, so the viewer needs no backend.
const BASE = `${import.meta.env.BASE_URL}traces/`;

async function getJson<T>(file: string): Promise<T> {
  const response = await fetch(BASE + file, { cache: "no-cache" });
  if (!response.ok) throw new Error(`${file}: HTTP ${response.status}`);
  return (await response.json()) as T;
}

export interface TraceData {
  index: TraceIndex;
  traces: Record<string, Trace>;
  baselines: Baselines;
}

export async function loadTraces(): Promise<TraceData> {
  const index = await getJson<TraceIndex>("index.json");
  const [traces, baselines] = await Promise.all([
    Promise.all(index.scenarios.map((s) => getJson<Trace>(s.file))),
    getJson<Baselines>(index.baselines),
  ]);
  return { index, traces: Object.fromEntries(traces.map((t) => [t.scenario_id, t])), baselines };
}
