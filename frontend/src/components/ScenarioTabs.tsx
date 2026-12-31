import type { IndexEntry } from "../types";
import { GuardrailMark, StatusBadge } from "./ui";

export function ScenarioTabs({ scenarios, selected, onSelect }: {
  scenarios: IndexEntry[]; selected: string; onSelect: (id: string) => void;
}) {
  return (
    <nav aria-label="Scenarios" className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6" role="tablist">
      {scenarios.map((s, i) => {
        const active = s.scenario_id === selected;
        return (
          <button key={s.scenario_id} role="tab" aria-selected={active} onClick={() => onSelect(s.scenario_id)}
            className={`flex min-w-0 flex-col gap-2 rounded-xl border p-3 text-left transition-colors ${
              active ? "border-accent bg-surface" : "border-line bg-surface hover:border-muted"}`}>
            <span className="flex items-center gap-2 text-xs text-muted">
              <span className="tabular">{String(i + 1).padStart(2, "0")}</span>
              {active && <span className="h-1.5 w-1.5 rounded-full bg-accent" aria-hidden />}
            </span>
            <span className="text-sm font-semibold leading-snug">{s.title}</span>
            <span className="flex flex-wrap items-center gap-2">
              <StatusBadge status={s.status} />
              <GuardrailMark passed={s.passed} compact />
            </span>
          </button>
        );
      })}
    </nav>
  );
}
