import { useState } from "react";
import type { BaselineRow, Baselines } from "../types";
import { Panel } from "./ui";

const OURS = "gated_planner";

interface Metric {
  key: string;
  title: string;
  hint: string;
  value: (r: BaselineRow) => number;
  label: (r: BaselineRow) => string;
  max: (rows: BaselineRow[]) => number;
}

const mean = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;
const fmt = (v: number) => (Number.isInteger(v) ? String(v) : v.toFixed(1));

const METRICS: Metric[] = [
  { key: "calls", title: "Tool calls per case", hint: "lower is cheaper", value: (r) => mean(r.calls_per_case),
    label: (r) => fmt(mean(r.calls_per_case)), max: (rows) => Math.max(...rows.map((r) => mean(r.calls_per_case))) },
  { key: "correct", title: "Correct resolutions", hint: "higher is better", value: (r) => r.correct_resolutions,
    label: (r) => `${r.correct_resolutions}/${r.cases}`, max: (rows) => Math.max(...rows.map((r) => r.cases)) },
  { key: "false", title: "False escalations", hint: "lower is safer", value: (r) => r.false_escalations,
    label: (r) => String(r.false_escalations), max: (rows) => Math.max(1, ...rows.map((r) => r.false_escalations)) },
  { key: "latency", title: "Mean latency (ms)", hint: "lower is faster; machine-dependent", value: (r) => r.mean_latency_ms,
    label: (r) => Math.round(r.mean_latency_ms).toLocaleString(), max: (rows) => Math.max(...rows.map((r) => r.mean_latency_ms)) },
];

export function BaselineChart({ baselines }: { baselines: Baselines }) {
  const [hover, setHover] = useState<string | null>(null);
  const [table, setTable] = useState(false);
  const rows = baselines.table;
  const hovered = rows.find((r) => r.selector === hover);

  return (
    <Panel title="Baseline comparison"
      subtitle={`Same ENG-07 cases (${baselines.cases.map((c) => c.case.split("/")[1]).join(", ")}), same ${baselines.budgets.worker_cap}/${baselines.budgets.case_cap} budgets, same escalation rule. The GAMIS gated planner is highlighted.`}
      actions={
        <button onClick={() => setTable((t) => !t)} className="rounded-md border border-line px-2.5 py-1 text-xs hover:border-muted">
          {table ? "Show chart" : "Show table"}
        </button>
      }>
      {table ? <BaselineTable rows={rows} /> : (
        <>
          <div className="grid gap-x-8 gap-y-6 md:grid-cols-2">
            {METRICS.map((m) => <SmallBars key={m.key} metric={m} rows={rows} hover={hover} setHover={setHover} />)}
          </div>
          <div className="mt-4 min-h-[2.5rem] rounded-lg bg-sunken px-3 py-2 text-xs" aria-live="polite">
            {hovered ? (
              <span>
                <span className="font-semibold">{hovered.label}</span> reads <span className="font-mono">{hovered.reads.join(", ")}</span>
                {" · "}calls {hovered.calls_per_case.join(" / ")} · k {hovered.k_per_case.join(" / ")} · correct {hovered.correct_resolutions}/{hovered.cases}
                {" · "}false escalations {hovered.false_escalations} · missed {hovered.missed_or_partial} · {Math.round(hovered.mean_latency_ms)} ms
              </span>
            ) : <span className="text-muted">Hover or focus a bar for that selector's full result.</span>}
          </div>
        </>
      )}
      <p className="mt-3 text-xs text-muted">
        Rule: {baselines.escalation_rule}. One local run with the deterministic mock provider on {baselines.cases.length} synthetic
        cases; it illustrates selection behaviour, not statistical performance.
      </p>
    </Panel>
  );
}

function SmallBars({ metric, rows, hover, setHover }: {
  metric: Metric; rows: BaselineRow[]; hover: string | null; setHover: (s: string | null) => void;
}) {
  const max = metric.max(rows) || 1;
  return (
    <figure className="min-w-0">
      <figcaption className="mb-2 flex items-baseline justify-between gap-2">
        <span className="text-sm font-semibold">{metric.title}</span>
        <span className="text-xs text-muted">{metric.hint}</span>
      </figcaption>
      <div className="space-y-1.5">
        {rows.map((r) => {
          const ours = r.selector === OURS;
          const pct = (metric.value(r) / max) * 100;
          const dim = hover !== null && hover !== r.selector;
          return (
            <div key={r.selector} tabIndex={0} role="img"
              aria-label={`${r.label}: ${metric.title} ${metric.label(r)}`}
              onMouseEnter={() => setHover(r.selector)} onMouseLeave={() => setHover(null)}
              onFocus={() => setHover(r.selector)} onBlur={() => setHover(null)}
              className={`grid cursor-default grid-cols-1 gap-1 rounded-md px-1 py-1 outline-none transition-opacity focus-visible:ring-2 focus-visible:ring-[var(--series-1)] sm:grid-cols-[11rem_minmax(0,1fr)] sm:items-center ${dim ? "opacity-50" : ""}`}>
              <span className={`truncate text-xs ${ours ? "font-semibold" : "text-muted"}`} title={r.label}>{r.label}</span>
              <span className="flex min-w-0 items-center gap-2">
                <span className="relative h-5 flex-1">
                  <span className="absolute inset-y-0 left-0 rounded-r"
                    style={{ width: `${pct}%`, background: ours ? "var(--series-1)" : "var(--context)", minWidth: metric.value(r) > 0 ? 3 : 0 }} />
                </span>
                <span className={`tabular w-14 shrink-0 text-right text-xs ${ours ? "font-semibold" : ""}`}>{metric.label(r)}</span>
              </span>
            </div>
          );
        })}
      </div>
    </figure>
  );
}

function BaselineTable({ rows }: { rows: BaselineRow[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[560px] text-left text-sm">
        <thead className="text-xs text-muted">
          <tr className="border-b border-line">
            {["Selector", "Reads", "Calls / case", "k / case", "False esc.", "Missed", "Correct", "Latency"].map((h) => (
              <th key={h} className="px-2 py-2 font-medium">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody className="tabular">
          {rows.map((r) => (
            <tr key={r.selector} className={`border-b border-line ${r.selector === OURS ? "font-semibold" : ""}`}>
              <td className="px-2 py-2">{r.label}</td>
              <td className="px-2 py-2 font-mono text-xs">{r.reads.join(", ")}</td>
              <td className="px-2 py-2">{r.calls_per_case.join(" / ")}</td>
              <td className="px-2 py-2">{r.k_per_case.join(" / ")}</td>
              <td className="px-2 py-2">{r.false_escalations}</td>
              <td className="px-2 py-2">{r.missed_or_partial}</td>
              <td className="px-2 py-2">{r.correct_resolutions}/{r.cases}</td>
              <td className="px-2 py-2">{Math.round(r.mean_latency_ms)} ms</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
