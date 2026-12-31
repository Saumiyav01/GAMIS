import { useEffect, useState, type ReactNode } from "react";
import { BaselineChart } from "./components/BaselineChart";
import { BundlePanel } from "./components/BundlePanel";
import { EvidenceGraph } from "./components/EvidenceGraph";
import { GatewayTimeline } from "./components/GatewayTimeline";
import { ScenarioTabs } from "./components/ScenarioTabs";
import { GuardrailMark, Icon, StatusBadge } from "./components/ui";
import { WorkOrderPanel } from "./components/WorkOrderPanel";
import { loadTraces, type TraceData } from "./data";
import { humanize } from "./format";

type Theme = "system" | "light" | "dark";

function readStored(key: string): string | null {
  try { return window.localStorage.getItem(key); } catch { return null; }
}
function writeStored(key: string, value: string) {
  try { window.localStorage.setItem(key, value); } catch { /* storage unavailable: keep in memory */ }
}

function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(() => (readStored("gamis-theme") as Theme) || "system");
  useEffect(() => {
    const root = document.documentElement;
    if (theme === "system") delete root.dataset.theme;
    else root.dataset.theme = theme;
    writeStored("gamis-theme", theme);
  }, [theme]);
  const next = () => setTheme((t) => (t === "system" ? "light" : t === "light" ? "dark" : "system"));
  return [theme, next];
}

export default function App() {
  const [data, setData] = useState<TraceData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string>(() => window.location.hash.slice(1));
  const [theme, cycleTheme] = useTheme();

  useEffect(() => {
    loadTraces().then(setData).catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)));
  }, []);

  useEffect(() => {
    const onHash = () => setSelected(window.location.hash.slice(1));
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const select = (id: string) => {
    setSelected(id);
    window.history.replaceState(null, "", `#${id}`);
  };

  if (error) {
    return (
      <Shell theme={theme} onTheme={cycleTheme}>
        <div className="rounded-xl border border-bad bg-surface p-5 text-sm">
          <p className="font-semibold">Could not load the traces.</p>
          <p className="mt-1 text-muted">{error}</p>
          <p className="mt-3 text-muted">Generate them with <code className="font-mono">python backend/scripts/demo.py --export-json frontend/public/traces</code>,
            then serve this folder over HTTP (<code className="font-mono">npm run dev</code> or <code className="font-mono">npm run preview</code>).</p>
        </div>
      </Shell>
    );
  }
  if (!data) {
    return <Shell theme={theme} onTheme={cycleTheme}><p className="text-sm text-muted">Loading traces...</p></Shell>;
  }

  const { index, traces, baselines } = data;
  const currentId = traces[selected] ? selected : index.scenarios[0].scenario_id;
  const trace = traces[currentId];

  return (
    <Shell theme={theme} onTheme={cycleTheme} index={data.index}>
      <section className="space-y-3">
        <h2 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-muted">
          <span className="tabular inline-flex h-5 w-5 items-center justify-center rounded-full bg-sunken text-xs">1</span>
          Scenario
        </h2>
        <ScenarioTabs scenarios={index.scenarios} selected={currentId} onSelect={select} />
      </section>

      <section className="rounded-xl border border-line bg-surface p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-xl font-semibold">{trace.title}</h2>
          <StatusBadge status={trace.status} />
          <GuardrailMark passed={trace.passed} />
        </div>
        <p className="mt-2 text-sm"><span className="text-muted">Expected guardrail: </span>{trace.expected_guardrail}</p>
        <p className="mt-1 text-sm"><span className="text-muted">Stop reason: </span>{trace.stop_reason}</p>
        <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5">
          {Object.entries(trace.checks).map(([name, ok]) => (
            <li key={name} className="flex items-center gap-1 text-xs">
              <span className={ok ? "text-good" : "text-bad"}><Icon name={ok ? "check" : "cross"} className="h-3.5 w-3.5" /></span>
              {humanize(name)}
            </li>
          ))}
        </ul>
      </section>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <WorkOrderPanel order={trace.work_order} usage={trace.budget_usage} />
        <EvidenceGraph graph={trace.evidence_graph} gating={trace.evidence_bundle.gated_claim} />
      </div>

      <GatewayTimeline events={trace.gateway_events} actions={trace.evidence_bundle.final_action_effect.actions} />
      <BundlePanel bundle={trace.evidence_bundle} />
      <BaselineChart baselines={baselines} />
    </Shell>
  );
}

function Shell({ children, theme, onTheme, index }: {
  children: ReactNode; theme: Theme; onTheme: () => void; index?: TraceData["index"];
}) {
  return (
    <div className="min-h-screen">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-4">
          <div className="min-w-0">
            <h1 className="text-lg font-semibold">GAMIS trace viewer</h1>
            <p className="text-sm text-muted">
              Governed Autonomous Multi-Agent Investigation System
              {index && <> · case <span className="font-mono">{index.case_id}</span> · caps {index.caps.worker_cap} per worker / {index.caps.case_cap} per case</>}
            </p>
          </div>
          <div className="flex items-center gap-3">
            {index && <span className="hidden text-xs text-muted sm:inline">Traces generated {new Date(index.generated_at).toLocaleString()}</span>}
            <button onClick={onTheme} className="rounded-md border border-line px-2.5 py-1 text-xs hover:border-muted"
              aria-label={`Theme: ${theme}. Change theme`}>
              Theme: {theme}
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl space-y-4 px-4 py-6">{children}</main>
      <footer className="mx-auto max-w-7xl px-4 pb-8 text-xs text-muted">
        Static replay of traces exported by <span className="font-mono">backend/scripts/demo.py</span> against the real gateway
        (mock LLM, synthetic data). No backend is contacted.
      </footer>
    </div>
  );
}
