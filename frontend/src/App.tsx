import { useEffect, useRef, useState, type ReactNode } from "react";
import { probeApi } from "./api";
import { BaselineChart } from "./components/BaselineChart";
import { BundlePanel } from "./components/BundlePanel";
import { EvidenceGraph } from "./components/EvidenceGraph";
import { GatewayTimeline } from "./components/GatewayTimeline";
import { LiveRun } from "./components/LiveRun";
import { ScenarioTabs } from "./components/ScenarioTabs";
import { GuardrailMark, Icon, StatusBadge } from "./components/ui";
import { WorkOrderPanel } from "./components/WorkOrderPanel";
import { loadTraces, type TraceData } from "./data";
import { humanize } from "./format";

type Theme = "system" | "light" | "dark";
type Mode = "live" | "replay";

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
  const [dataError, setDataError] = useState<string | null>(null);
  const [apiUp, setApiUp] = useState<boolean | null>(null);
  const [mode, setMode] = useState<Mode>("replay");
  const chosen = useRef(false);   // once the viewer picks a mode, the API probe no longer switches it
  const [selected, setSelected] = useState<string>(() => window.location.hash.slice(1));
  const [theme, cycleTheme] = useTheme();

  useEffect(() => {
    loadTraces().then(setData).catch((e: unknown) => setDataError(e instanceof Error ? e.message : String(e)));
    probeApi().then((up) => {
      setApiUp(up);
      // Static deployments (no API) stay on Saved Traces; with a reachable API, open Live Run.
      if (up && !chosen.current) setMode("live");
    });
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
  const chooseMode = (m: Mode) => { chosen.current = true; setMode(m); };
  const effectiveMode: Mode = apiUp === false ? "replay" : mode;

  return (
    <Shell theme={theme} onTheme={cycleTheme} index={effectiveMode === "replay" ? data?.index : undefined}
      modeToggle={<div className="flex flex-wrap items-center gap-2">
        <ModeToggle mode={effectiveMode} apiUp={apiUp} onChange={chooseMode} />
        {apiUp === false && <button className="secondary-button" onClick={() => {
          setApiUp(null);
          void probeApi().then((up) => { setApiUp(up); if (up) chooseMode("live"); });
        }}>Retry backend connection</button>}
      </div>}>
      {apiUp === false && <p className="status-info" role="status">Backend unavailable. Saved synthetic trace playback is available.</p>}
      {effectiveMode === "live" ? <LiveRun baselines={data?.baselines ?? null} /> : (
        <Replay data={data} error={dataError} selected={selected} onSelect={select} />
      )}
    </Shell>
  );
}

function ModeToggle({ mode, apiUp, onChange }: { mode: Mode; apiUp: boolean | null; onChange: (m: Mode) => void }) {
  const liveDisabled = apiUp !== true;
  const base = "px-3 py-1 text-xs font-medium transition-colors";
  return (
    <div role="tablist" aria-label="Mode" className="inline-flex overflow-hidden rounded-lg border border-line">
      <button role="tab" aria-selected={mode === "live"} disabled={liveDisabled} onClick={() => onChange("live")}
        title={apiUp === false ? "Backend API unreachable: start the API to run live investigations" : apiUp === null ? "Checking for the API..." : "Run a live mission"}
        className={`${base} ${mode === "live" ? "bg-accent text-white" : "bg-surface"} disabled:cursor-not-allowed disabled:opacity-50`}>
        Live Run
      </button>
      <button role="tab" aria-selected={mode === "replay"} onClick={() => onChange("replay")}
        className={`${base} border-l border-line ${mode === "replay" ? "bg-accent text-white" : "bg-surface"}`}>
        Saved Traces
      </button>
    </div>
  );
}

function Replay({ data, error, selected, onSelect }: {
  data: TraceData | null; error: string | null; selected: string; onSelect: (id: string) => void;
}) {
  if (error) {
    return (
      <div className="rounded-xl border border-bad bg-surface p-5 text-sm">
        <p className="font-semibold">Could not load the saved traces.</p>
        <p className="mt-1 text-muted">{error}</p>
        <p className="mt-3 text-muted">Generate them with <code className="font-mono">python backend/scripts/demo.py --export-json frontend/public/traces</code>,
          then serve this folder over HTTP (<code className="font-mono">npm run dev</code> or <code className="font-mono">npm run preview</code>).</p>
      </div>
    );
  }
  if (!data) return <p className="text-sm text-muted">Loading traces...</p>;

  const { index, traces, baselines } = data;
  const currentId = traces[selected] ? selected : index.scenarios[0].scenario_id;
  const trace = traces[currentId];
  return (
    <>
      <p className="text-sm text-muted">Saved synthetic trace playback</p>
      <section className="space-y-3">
        <h2 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-muted">
          <span className="tabular inline-flex h-5 w-5 items-center justify-center rounded-full bg-sunken text-xs">1</span>
          Scenario
        </h2>
        <ScenarioTabs scenarios={index.scenarios} selected={currentId} onSelect={onSelect} />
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
    </>
  );
}

function Shell({ children, theme, onTheme, index, modeToggle }: {
  children: ReactNode; theme: Theme; onTheme: () => void; index?: TraceData["index"]; modeToggle: ReactNode;
}) {
  return (
    <div className="min-h-screen">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-4">
          <div className="min-w-0">
            <h1 className="text-lg font-semibold">GAMIS</h1>
            <p className="text-sm text-muted">
              Governed Autonomous Multi-Agent Investigation System
              {index && <> · caps {index.caps.worker_cap} per worker / {index.caps.case_cap} per case</>}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            {modeToggle}
            <button onClick={onTheme} className="rounded-md border border-line px-2.5 py-1 text-xs hover:border-muted"
              aria-label={`Theme: ${theme}. Change theme`}>
              Theme: {theme}
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl space-y-4 px-4 py-6">{children}</main>
      <footer className="mx-auto max-w-7xl px-4 pb-8 text-xs text-muted">
        Live Run talks to the governed runtime (signed grants, Secure Tool Gateway, SQLite receipts). Saved Traces replays
        files exported by <span className="font-mono">backend/scripts/demo.py</span> and needs no backend.
      </footer>
    </div>
  );
}
