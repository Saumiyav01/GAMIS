import { useEffect, useState, type FormEvent } from "react";
import { apiRequest, postJson, type MissionAccepted } from "../api";
import type { ImportBatch, IntakeSource } from "../dashboardTypes";
import { Chip, Panel } from "./ui";

const roles = ["evidence-reader", "intel-analyst", "responder"] as const;
const labels = ["Research Worker", "Analysis Worker", "Verification Worker"];
type Notice = { text: string; error: boolean };

export function DatasetPanel({ onStart, missionBusy }: { onStart: (mission: MissionAccepted) => void; missionBusy: boolean }) {
  const [catalog, setCatalog] = useState<IntakeSource[] | null>(null);
  const [dataset, setDataset] = useState("");
  const [source, setSource] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [format, setFormat] = useState("csv");
  const [file, setFile] = useState<File | null>(null);
  const [batch, setBatch] = useState<ImportBatch | null>(null);
  const [offset, setOffset] = useState("");
  const [encoding, setEncoding] = useState("utf-8");
  const [columns, setColumns] = useState("");
  const [caseId, setCaseId] = useState("");
  const [host, setHost] = useState("");
  const [focus, setFocus] = useState("");
  const [opposition, setOpposition] = useState("");
  const [objective, setObjective] = useState("");
  const [provider, setProvider] = useState("mock");
  const [callCap, setCallCap] = useState(8);
  const [tokenCap, setTokenCap] = useState(100000);
  const [receipt, setReceipt] = useState<File | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [busy, setBusy] = useState(false);
  const sources = catalog?.filter((item) => item.dataset_id === dataset) ?? [];
  const names = [...new Set(catalog?.map((item) => item.dataset_id) ?? [])];
  const hosts = [...new Set(sources.flatMap((item) => item.hosts))];
  const chosen = sources.find((item) => item.source_id === source);

  async function updateCatalog(signal?: AbortSignal) {
    const result = await apiRequest<{ sources: IntakeSource[] }>("/api/datasets/catalog", { signal });
    setCatalog(result.sources);
    setDataset((prior) => prior || result.sources[0]?.dataset_id || "");
  }

  useEffect(() => {
    const read = new AbortController();
    updateCatalog(read.signal).catch((error: Error) => {
      if (!read.signal.aborted) setNotice({ text: error.message, error: true });
    });
    return () => read.abort();
  }, []);

  useEffect(() => {
    const all = catalog?.filter((item) => item.dataset_id === dataset) ?? [];
    setSource(all[0]?.source_id ?? "");
    setSelected(all.slice(0, 3).map((item) => item.source_id));
    setHost(all.find((item) => item.hosts.length)?.hosts[0] ?? "");
  }, [dataset]);

  async function perform(operation: () => Promise<void>) {
    setBusy(true); setNotice(null);
    try { await operation(); }
    catch (error) { setNotice({ text: error instanceof Error ? error.message : String(error), error: true }); }
    finally { setBusy(false); }
  }

  const upload = (event: FormEvent) => {
    event.preventDefault();
    if (!file || busy) return;
    void perform(async () => {
      const query = new URLSearchParams({ dataset, source, format, encoding });
      if (offset) query.set("offset", offset);
      if (format === "csv" && columns) query.set("columns", columns);
      const result = await apiRequest<ImportBatch>("/api/datasets/import?" + query, {
        method: "POST", body: file, headers: { "Content-Type": "application/octet-stream" },
      });
      setBatch(result);
      await updateCatalog();
      setNotice({ text: "Import " + result.batch.status.toLowerCase(), error: result.batch.status === "FAILED" });
    });
  };

  const start = (event: FormEvent) => {
    event.preventDefault();
    void perform(async () => {
      const result = await postJson<MissionAccepted>("/api/datasets/missions", {
        dataset_id: dataset, case_id: caseId, host, objective, provider, focus,
        opposition: opposition.split(",").map((value) => value.trim()).filter(Boolean),
        sources: Object.fromEntries(roles.map((role, index) => [role, [selected[index]]])),
        max_tool_calls: callCap, max_tokens: tokenCap,
      });
      onStart(result);
    });
  };

  function loadRows(after: number) {
    if (!batch) return;
    void perform(async () => {
      const page = await apiRequest<ImportBatch>("/api/datasets/batches/" + batch.batch.batch_id + "?after=" + after);
      setBatch({ ...page, bytes: batch.bytes });
    });
  }

  return (
    <Panel title="Registered datasets" subtitle="Upload an authorized file into its registered source. Imported missions are read-only.">
      {notice && <p role={notice.error ? "alert" : "status"} className={notice.error ? "status-error" : "status-info"}>{notice.text}</p>}
      {catalog === null && !notice?.error && <p className="text-muted">Loading authorized datasets…</p>}
      {catalog?.length === 0 && <p className="text-muted">No sources are registered. Enroll a local source using the dataset CLI.</p>}
      {names.length > 0 && <>
        <label className="field">Dataset<select value={dataset} onChange={(event) => { setDataset(event.target.value); setBatch(null); }}>
          {names.map((name) => <option key={name}>{name}</option>)}
        </select></label>
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <form aria-label="Import records" onSubmit={upload} className="space-y-3">
            <h3 className="text-sm font-semibold">Import records</h3>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="field">Registered source<select value={source} onChange={(event) => setSource(event.target.value)}>
                {sources.map((value) => <option key={value.source_id}>{value.source_id}</option>)}
              </select></label>
              <label className="field">Format<select value={format} onChange={(event) => setFormat(event.target.value)}>
                <option value="csv">CSV</option><option value="json">JSON</option>
                <option value="jsonl">JSON Lines</option><option value="syslog">Syslog</option>
              </select></label>
            </div>
            {chosen && <p className="text-xs text-muted">Source family {chosen.family_id ?? "unknown"} · acquisition {chosen.acquisition_id}</p>}
            <label className="field">File<input type="file" required onChange={(event) => setFile(event.target.files?.[0] ?? null)} /></label>
            {file && <p className="break-all text-xs text-muted">{file.name} · {file.size.toLocaleString()} bytes</p>}
            <details>
              <summary className="text-sm">Encoding, timezone, and CSV mapping</summary>
              <div className="mt-2 grid gap-3 sm:grid-cols-2">
                <label className="field">Encoding<select value={encoding} onChange={(event) => setEncoding(event.target.value)}>
                  <option>utf-8</option><option>utf-8-sig</option><option>latin-1</option>
                </select></label>
                <label className="field">Assumed UTC offset<input value={offset} onChange={(event) => setOffset(event.target.value)} placeholder="+00:00" maxLength={6} /></label>
              </div>
              {format === "csv" && <label className="field mt-2">Column mapping JSON<textarea value={columns} onChange={(event) => setColumns(event.target.value)} maxLength={1500} rows={2} /></label>}
            </details>
            <button className="secondary-button" disabled={busy || !file || !source}>Import records</button>
          </form>
          <form aria-label="Run dataset investigation" onSubmit={start} className="space-y-3">
            <h3 className="text-sm font-semibold">Run dataset investigation</h3>
            <label className="field">Dataset objective<textarea rows={2} value={objective} minLength={8} required
              onChange={(event) => setObjective(event.target.value)} /></label>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="field">Case reference<input required value={caseId} onChange={(event) => setCaseId(event.target.value)} /></label>
              <label className="field">Host scope<input required value={host} list="dataset-hosts" onChange={(event) => setHost(event.target.value)} />
                <datalist id="dataset-hosts">{hosts.map((value) => <option key={value} value={value} />)}</datalist></label>
              <label className="field">Supporting event type<input required value={focus} onChange={(event) => setFocus(event.target.value)} /></label>
              <label className="field">Opposing event types<input value={opposition} onChange={(event) => setOpposition(event.target.value)} placeholder="Optional, comma-separated" /></label>
              {roles.map((role, index) => <label className="field" key={role}>{labels[index]} source
                <select required value={selected[index] ?? ""} onChange={(event) => setSelected((previous) =>
                  roles.map((_, slot) => index === slot ? event.target.value : previous[slot] ?? ""))}>
                  <option value="">Select a source</option>
                  {sources.map((item) => <option key={item.source_id}>{item.source_id}</option>)}
                </select></label>)}
              <label className="field">Dataset provider<select value={provider} onChange={(event) => setProvider(event.target.value)}>
                <option value="mock">Deterministic mock</option><option value="ollama">Local Ollama</option>
              </select></label>
              <label className="field">Maximum tool calls<input type="number" required min={1} max={8} value={callCap} onChange={(event) => setCallCap(event.target.valueAsNumber)} /></label>
              <label className="field">Maximum tokens<input type="number" required min={8000} max={100000} value={tokenCap} onChange={(event) => setTokenCap(event.target.valueAsNumber)} /></label>
            </div>
            <button className="primary-button" disabled={busy || missionBusy || selected.filter(Boolean).length !== 3}>Run dataset investigation</button>
          </form>
        </div>
        <details className="mt-4 border-t border-line pt-3">
          <summary className="text-sm font-medium">Import a historical acquisition receipt</summary>
          <form className="mt-3 flex flex-wrap items-end gap-3" onSubmit={(event) => {
            event.preventDefault();
            void perform(async () => {
              const query = new URLSearchParams({ case_id: caseId });
              const result = await apiRequest<{ status: string; receipt_id: string }>("/api/datasets/receipts?" + query,
                { method: "POST", body: receipt, headers: { "Content-Type": "application/json" } });
              setNotice({ text: result.status + " · " + result.receipt_id, error: false });
            });
          }}>
            <label className="field">Signed receipt file<input type="file" accept=".json,application/json" onChange={(event) => setReceipt(event.target.files?.[0] ?? null)} /></label>
            <button type="submit" className="secondary-button" disabled={busy || !receipt || !caseId}>Verify and import receipt</button>
            {!caseId && <p className="text-xs text-muted">Enter the case reference above to check the binding.</p>}
          </form>
        </details>
      </>}
      {busy && <p role="status" className="mt-2 text-sm text-muted">Waiting for the backend.</p>}
      {batch && <section className="mt-4 border-t border-line pt-4" aria-label="Import results">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-sm font-semibold">Import batch</h3><code className="break-all text-xs">{batch.batch.batch_id}</code>
          <Chip>{batch.batch.status}</Chip>
        </div>
        <p className="mt-2 text-sm tabular">{batch.batch.total} records · {batch.batch.accepted} accepted · {batch.batch.rejected} rejected · {batch.batch.duplicates} duplicates</p>
        <p className="text-sm text-muted">Family {batch.source_family ?? "unknown"} · timestamps {batch.timestamps ?? "unavailable"} · {batch.witness_required ? "Historical witness required" : "No witness required by source registration"}</p>
        {batch.batch.document_error && <p role="alert" className="status-error">{batch.batch.document_error}</p>}
        <div className="mt-3 max-h-48 overflow-auto"><table className="detail-table">
          <thead><tr><th>Original record</th><th>Disposition</th><th>Reason</th></tr></thead>
          <tbody>{batch.rows.map((row) => <tr key={row.ordinal}><td>{row.reference}</td><td>{row.disposition}</td><td>{row.reason ?? "—"}</td></tr>)}</tbody>
        </table></div>
        <div className="mt-2 flex flex-wrap gap-2">
          <button className="secondary-button" disabled={busy || !batch.rows[0] || batch.rows[0].ordinal <= 1}
            onClick={() => loadRows(Math.max(0, batch.rows[0].ordinal - 101))}>Previous rows</button>
          <button className="secondary-button" disabled={busy || (batch.rows.slice(-1)[0]?.ordinal ?? 0) >= batch.batch.total}
            onClick={() => loadRows(batch.rows.slice(-1)[0]?.ordinal ?? 0)}>Next rows</button>
        </div>
      </section>}
    </Panel>
  );
}
