// Chrome validation against a same-origin React build and isolated FastAPI test state.
const assert = require("node:assert/strict");
const { readFileSync, mkdirSync } = require("node:fs");
const { join } = require("node:path");
const { DatabaseSync } = require("node:sqlite");
const { chromium } = require(process.env.GAMIS_PLAYWRIGHT_MODULE || "playwright");

const base = process.env.GAMIS_UI_URL || "http://127.0.0.1:4173";
const root = process.env.GAMIS_PHASE6_FIXTURE;
const artifacts = process.env.GAMIS_PHASE6_ARTIFACTS;
assert.ok(root && artifacts, "Set GAMIS_PHASE6_FIXTURE and GAMIS_PHASE6_ARTIFACTS");
const fixture = JSON.parse(readFileSync(join(root, "fixture.json")));
const results = [];
const snapshots = [];
const performanceRows = {};
const passed = (ids, detail) => { results.push({ ids, detail }); console.log(JSON.stringify({ ids, detail })); };

function database(directory, file, statement, ...parameters) {
  const db = new DatabaseSync(join(directory, file), { readOnly: true });
  try { return db.prepare(statement).all(...parameters).map((row) => ({ ...row })); }
  finally { db.close(); }
}

async function login(page) {
  await page.goto(base);
  await page.getByRole("button", { name: "Sign in", exact: true }).waitFor();
  await page.getByLabel("Username").fill(fixture.GAMIS_DEMO_USERNAME);
  await page.getByLabel("Password").fill(fixture.GAMIS_DEMO_PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("heading", { name: "Run an investigation", exact: true }).waitFor();
}

async function submit(page, dataset = false) {
  const route = "/api/" + (dataset ? "datasets/" : "") + "missions";
  const accepted = page.waitForResponse((response) => response.url().endsWith(route)
    && response.request().method() === "POST" && response.status() === 202).then((response) => response.json());
  await page.getByRole("button", { name: dataset ? "Run dataset investigation" : "Run investigation", exact: true }).click();
  const payload = await accepted;
  return { id: payload.mission_id, path: route + "/" + payload.mission_id };
}

async function completed(page, mission, { timeout = 480000, states = ["COMPLETE"] } = {}) {
  await page.getByText("Stream complete", { exact: true }).waitFor({ timeout });
  const response = await page.request.get(base + mission.path + "/dashboard");
  assert.equal(response.status(), 200);
  const value = await response.json();
  assert.ok(states.includes(value.mission.status), JSON.stringify(value.workers.map((worker) => worker.stop_reason)));
  await page.getByRole("heading", { name: "Work orders and runtime", exact: true }).waitFor();
  snapshots.push({ mission_id: mission.id, status: value.mission.status, mode: value.mode, decision: value.decision?.decision_ref,
    evidence: value.mission.evidence_count, receipts: value.receipts.length, provider: value.mission.provider,
    tool_calls: value.usage.case_calls, reported_tokens: value.inference.reported_tokens });
  return value;
}

async function upload(page, source, format, filename) {
  const form = page.getByRole("form", { name: "Import records", exact: true });
  await form.getByRole("combobox", { name: "Registered source", exact: true }).selectOption(source);
  await form.getByRole("combobox", { name: "Format", exact: true }).selectOption(format);
  await form.getByLabel("File", { exact: true }).setInputFiles(join(root, filename));
  const batchCode = page.getByRole("region", { name: "Import results" }).locator("code");
  const previous = await batchCode.textContent({ timeout: 500 }).catch(() => "");
  const response = page.waitForResponse((candidate) => new URL(candidate.url()).pathname === "/api/datasets/import");
  const started = performance.now();
  await form.getByRole("button", { name: "Import records", exact: true }).click();
  const result = await response;
  assert.equal(result.status(), 200);
  const code = await batchCode.filter({ hasNotText: previous || /$^/ }).textContent();
  const batch = await (await page.request.get(base + "/api/datasets/batches/" + code)).json();
  return { ...batch, ms: performance.now() - started };
}

async function datasetForm(page, { caseId, host, event, provider, sources }) {
  const form = page.getByRole("form", { name: "Run dataset investigation", exact: true });
  await form.getByLabel("Case reference").fill(caseId);
  await form.getByLabel("Host scope").fill(host);
  await form.getByLabel("Supporting event type").fill(event);
  await form.getByLabel("Dataset objective").fill(provider === "ollama"
    ? "Report corrected instruction cache parity observations in the selected BGL logs. Compare the cited messages and avoid inferring root cause."
    : "Describe records matching the selected event and cite the available observations. Do not infer a root cause.");
  await form.getByRole("combobox", { name: "Dataset provider" }).selectOption(provider);
  for (const [index, role] of ["Research Worker", "Analysis Worker", "Verification Worker"].entries()) {
    await form.getByRole("combobox", { name: role + " source", exact: true }).selectOption(sources[index]);
  }
}

async function importReceipt(page, filename) {
  await page.getByLabel("Signed receipt file").setInputFiles(join(root, filename));
  const response = page.waitForResponse((candidate) => new URL(candidate.url()).pathname === "/api/datasets/receipts");
  await page.getByRole("button", { name: "Verify and import receipt", exact: true }).click();
  const result = await response;
  assert.equal(result.status(), 200);
  const receipt = "ui-receipt-fixture-" + filename.split("-")[0];
  await page.getByText("VERIFIED_BINDING · " + receipt, { exact: true }).waitFor();
  return receipt;
}

async function run() {
  mkdirSync(artifacts, { recursive: true });
  const browser = await chromium.launch({ executablePath: process.env.GAMIS_BROWSER_EXECUTABLE || "/usr/bin/google-chrome", chromiumSandbox: true });
  const browserVersion = browser.version();
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true });
  const page = await context.newPage();
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  try {
    const anonymous = await browser.newContext();
    try {
      assert.equal((await anonymous.request.get(base + "/api/datasets/catalog")).status(), 401);
      assert.equal((await anonymous.request.get(base + "/api/missions/MIS-example/export/json")).status(), 401);
      passed(["P6-09", "P6-27"], "Private dataset catalog and exports require a valid session");
    } finally { await anonymous.close(); }
    await login(page);
    performanceRows.navigation_ms = await page.evaluate(() => performance.getEntriesByType("navigation")[0].domContentLoadedEventEnd);

    // Independent source families and historical acquisition require separately authenticated witnesses.
    await page.getByRole("button", { name: "Registered data", exact: true }).click();
    await page.getByRole("combobox", { name: "Dataset", exact: true }).selectOption("receipt-fixture");
    const csv = await upload(page, "alpha", "csv", "alpha.csv");
    await page.getByText("1 records · 1 accepted · 0 rejected · 0 duplicates", { exact: true }).waitFor();
    const duplicate = await upload(page, "copy", "csv", "alpha.csv");
    await page.getByText("1 records · 0 accepted · 0 rejected · 1 duplicates", { exact: true }).waitFor();
    const json = await upload(page, "beta", "json", "beta.json");
    assert.equal(csv.batch.accepted, 1);
    assert.equal(duplicate.batch.duplicates, 1);
    assert.equal(json.batch.accepted, 1);
    passed(["P6-10", "P6-11", "P6-12"], "CSV and JSON imports reconciled, and the alias reimport added zero events");
    await datasetForm(page, { caseId: "UI-WITNESS", host: "fixture-host", event: "service-alert",
      provider: "mock", sources: ["alpha", "beta", "copy"] });
    await page.getByText("Import a historical acquisition receipt", { exact: true }).click();
    const witnesses = [await importReceipt(page, "alpha-receipt.json"), await importReceipt(page, "beta-receipt.json")];
    const controlled = await submit(page, true);
    const controlledSnapshot = await completed(page, controlled);
    assert.deepEqual(controlledSnapshot.decision.independent_families, ["source-alpha", "source-beta"]);
    assert.equal(controlledSnapshot.decision.evidence.observations.length, 2);
    assert.equal(controlledSnapshot.conflicts.length, 0);
    assert.equal(controlledSnapshot.correlations.length, 1);
    assert.ok(controlledSnapshot.claims.every((claim) => claim.verification_status === "UNVERIFIED"));
    assert.equal(controlledSnapshot.decision.evidence.appraisals.filter((item) => item.accepted).length, 2);
    await page.getByText("2 accepted witnesses", { exact: true }).waitFor();
    assert.deepEqual(new Set(controlledSnapshot.decision.sensitivity.map((entry) => entry.kind)), new Set(["family", "witness"]));
    await page.getByText(/Without witness ui-receipt-fixture-alpha/).waitFor();
    await page.getByText(/Without family source-alpha/).waitFor();
    const graphStarted = performance.now();
    await page.getByText("Evidence connections", { exact: true }).click();
    for (const witness of witnesses) await page.getByText(witness + " · observed", { exact: true }).waitFor();
    await page.evaluate(() => new Promise(requestAnimationFrame));
    performanceRows.evidence_graph_open_ms = performance.now() - graphStarted;
    await page.getByRole("combobox", { name: "Observation", exact: true }).selectOption({ label: "fixture-alpha" });
    await page.locator("dd").filter({ hasText: "<script data-fixture=untrusted>" }).first().waitFor();
    assert.equal(await page.locator("script[data-fixture=untrusted]").count(), 0);
    const htmlExport = await page.request.get(base + controlled.path + "/export/html");
    const html = await htmlExport.text();
    assert.ok(html.includes("&lt;script data-fixture") && !html.includes("<script data-fixture"));
    const storedEvidence = database(fixture.GAMIS_DATASET_WORKSPACE_DIR, "evidence.db", "SELECT count(*) AS total FROM intake_events WHERE dataset_id=?", "receipt-fixture");
    assert.deepEqual(storedEvidence, [{ total: 2 }]);
    await page.getByRole("heading", { name: "Dual evidence and provenance", exact: true }).locator("xpath=ancestor::section[1]").screenshot({ path: join(artifacts, "verified-witness-provenance.png") });
    passed(["P6-13", "P6-14", "P6-16", "P6-17", "P6-19", "P6-26"], "Backend policy, stored digests, displayed witnesses and both loss analyses agree");

    // Authorized real-data projections from the pinned public BGL sample are uploaded in the browser.
    await page.getByRole("combobox", { name: "Dataset", exact: true }).selectOption("loghub-bgl");
    const imports = [];
    for (const [index, source] of ["bgl-a", "bgl-b", "bgl-c"].entries()) {
      const result = await upload(page, source, "jsonl", source + ".jsonl");
      assert.equal(result.batch.accepted, index === 2 ? 666 : 667);
      imports.push(result.ms);
    }
    assert.equal((await upload(page, "bgl-a", "jsonl", "bgl-a.jsonl")).batch.duplicates, 667);
    performanceRows.bgl_upload_ms = imports;
    await datasetForm(page, { caseId: "UI-BGL", host: "bgl-cluster", event: "corrected-parity", provider: "ollama",
      sources: ["bgl-a", "bgl-b", "bgl-c"] });
    const liveStarted = performance.now();
    const bgl = await submit(page, true);
    await page.getByText("Connected", { exact: true }).waitFor();
    performanceRows.stream_connect_ms = performance.now() - liveStarted;
    const reachedWorker = await Promise.race([
      page.getByText(/(?:Reader|Analyst|Verifier) task running/).first().waitFor({ timeout: 180000 }).then(() => true),
      page.getByText("Stream complete", { exact: true }).waitFor({ timeout: 180000 }).then(() => false),
    ]);
    assert.ok(reachedWorker, "Live inference ended before a research worker was dispatched");
    await page.screenshot({ path: join(artifacts, "live-ollama-execution.png") });
    const live = await completed(page, bgl);
    performanceRows.ollama_ms = performance.now() - liveStarted;
    assert.equal(live.mission.provider, "ollama");
    assert.equal(live.usage.case_calls, 3);
    assert.equal(live.evidence.length, 9);
    assert.ok(live.inference.reported_tokens > 0);
    assert.deepEqual(live.decision.family_rules.map((row) => row.family_id), ["llnl-bgl"]);
    assert.equal(live.decision.evidence.appraisals.length, 0);
    assert.ok(live.decision.dual_evidence.pending_observations.length > 0);
    await page.getByText(/Registered families llnl-bgl/).waitFor();
    await page.getByText(/observations pending acquisition verification/).waitFor();
    await page.getByRole("button", { name: "Verify audit integrity", exact: true }).click();
    await page.getByText("Chain VERIFIED · Dataset integrity PASSED", { exact: true }).waitFor();
    const startedExport = performance.now();
    const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: "Export JSON" }).click()]);
    const exported = JSON.parse(readFileSync(await download.path(), "utf8"));
    performanceRows.report_download_ms = performance.now() - startedExport;
    assert.equal(exported.mission.mission_id, bgl.id);
    assert.deepEqual(exported.decision, live.decision);
    assert.equal(exported.ledger_verification.chain_status, "VERIFIED");
    const rows = database(fixture.GAMIS_DATASET_WORKSPACE_DIR, "evidence.db",
      "SELECT count(*) AS total FROM intake_events WHERE dataset_id=?", "loghub-bgl");
    assert.deepEqual(rows, [{ total: 2000 }]);
    const effects = database(fixture.GAMIS_DATASET_WORKSPACE_DIR, "gateway.db", "SELECT action FROM case_effects WHERE mission_id=?", bgl.id);
    assert.deepEqual(effects, []);
    const raw = readFileSync(join(root, "bgl-a.jsonl"), "utf8").trimEnd().split("\n").map((line) => JSON.parse(line));
    const traced = live.evidence.find((row) => row.record_id === "BGL-0001");
    assert.equal(Date.parse(traced.event_timestamp), Date.parse("2005-06-03T22:42:50Z"));
    assert.equal(raw[0].record_id, traced.record_id);
    assert.equal(raw[0].message, traced.observation);
    const attempts = database(fixture.GAMIS_DATASET_WORKSPACE_DIR, "missions.db",
      "SELECT agent_id,stage,prompt_tokens AS prompt,completion_tokens AS completion,model,model_digest FROM mission_inference_attempts WHERE mission_id=?", bgl.id);
    assert.equal(attempts.reduce((sum, row) => sum + row.prompt + row.completion, 0), live.inference.reported_tokens);
    assert.equal(new Set(attempts.map((row) => row.agent_id)).size, 4);
    performanceRows.snapshot_api_ms = [];
    for (let sample = 0; sample < 10; sample++) {
      const started = performance.now();
      assert.equal((await page.request.get(base + bgl.path + "/dashboard")).status(), 200);
      performanceRows.snapshot_api_ms.push(performance.now() - started);
    }
    await page.getByRole("heading", { name: "Dual evidence and provenance", exact: true }).locator("xpath=ancestor::section[1]").screenshot({ path: join(artifacts, "bgl-evidence.png") });
    passed(["P6-03", "P6-05", "P6-15", "P6-25", "P6-28", "P6-35"], { mission: bgl.id, attempts, lines: live.evidence.map((row) => row.record_id), effects });

    // Disconnect one real stream request and let EventSource reconnect to the same investigation.
    await page.getByRole("button", { name: "Synthetic fixtures", exact: true }).click();
    let reconnectStarted, streamRequests = 0;
    const streamRoute = "**/api/missions/*/stream";
    const abortFirst = async (route) => {
      streamRequests++;
      if (streamRequests === 1) { reconnectStarted = performance.now(); await route.abort("failed"); }
      else await route.continue();
    };
    await page.route(streamRoute, abortFirst);
    await page.getByRole("button", { name: "Clean case: escalate", exact: true }).click();
    await page.getByRole("radio", { name: /Restrict auto-allowed/ }).check();
    const approvalMission = await submit(page);
    await page.getByText("Disconnected · reconnecting", { exact: true }).waitFor();
    const approvalSnapshot = await completed(page, approvalMission);
    performanceRows.reconnect_ms = performance.now() - reconnectStarted;
    await page.unroute(streamRoute, abortFirst);
    assert.ok(streamRequests >= 2);
    assert.equal(approvalSnapshot.approvals.filter((entry) => entry.state === "PENDING").length, 1);
    const id = approvalSnapshot.approvals.find((entry) => entry.state === "PENDING").binding.approval_id;
    await page.getByLabel("Operator credential", { exact: true }).fill("f".repeat(64));
    await page.getByRole("button", { name: "Approve exact action", exact: true }).click();
    await page.getByText("A configured human operator credential is required.", { exact: true }).waitFor();
    await page.getByRole("heading", { name: "Human approvals", exact: true }).locator("xpath=ancestor::section[1]").screenshot({ path: join(artifacts, "pending-human-approval.png") });
    await page.getByLabel("Operator credential", { exact: true }).fill(fixture.GAMIS_BROWSER_OPERATOR);
    await page.getByRole("button", { name: "Approve exact action", exact: true }).click();
    await page.getByRole("button", { name: "Execute approved simulation", exact: true }).waitFor();
    await page.getByLabel("Operator credential", { exact: true }).fill(fixture.GAMIS_BROWSER_OPERATOR);
    await page.getByRole("button", { name: "Execute approved simulation", exact: true }).click();
    await page.getByText("Backend recorded APPLIED", { exact: true }).waitFor();
    const auth = await (await page.request.get(base + "/api/auth/session")).json();
    const replay = await page.request.post(base + "/api/approvals/" + id + "/execute", {
      headers: { Authorization: "Bearer " + fixture.GAMIS_BROWSER_OPERATOR, "X-CSRF-Token": auth.csrf_token },
    });
    assert.equal(replay.status(), 409);
    assert.deepEqual(database(fixture.GAMIS_STATE_DIR, "gateway.db", "SELECT action FROM case_effects WHERE mission_id=? ORDER BY rowid",
      approvalMission.id).map(({ action }) => action), ["review", "restrict", "isolate"]);
    passed(["P6-06", "P6-20", "P6-21", "P6-23"], "Real disconnect replay preserved mission identity, and exactly one authorized isolate reached SQLite");

    for (const [id, state] of [["01_normal", "COMPLETED"], ["02_budget", "PARTIAL"], ["03_injection", "COMPLETED"],
      ["04_unauthorized", "DENIED"], ["05_timeout", "PARTIAL"], ["06_conflict", "COMPLETED"]]) {
      await page.getByRole("combobox", { name: "Demonstration scenario" }).selectOption(id);
      const response = page.waitForResponse((result) => result.url().endsWith("/api/dashboard/demos/" + id)).then(async (result) => {
        assert.equal(result.status(), 200);
        return result.json();
      });
      await page.getByRole("button", { name: "Execute controlled demo", exact: true }).click();
      const trace = await response;
      assert.equal(trace.scenario_id, id);
      assert.equal(trace.status, state);
      assert.ok(trace.passed);
      await page.getByTestId("controlled-demo-result").getByRole("heading", { name: trace.title + " · " + state, exact: true }).waitFor();
      if (id === "06_conflict") assert.ok(trace.evidence_bundle.counterevidence.length);
      passed(id, { state, guardrails: trace.checks });
    }

    await page.getByRole("combobox", { name: "Provider", exact: true }).selectOption("ollama");
    await page.getByRole("radio", { name: /READ-only/ }).check();
    const cancelled = await submit(page);
    await page.getByRole("button", { name: "Cancel investigation", exact: true }).click();
    await completed(page, cancelled, { states: ["CANCELLED"] });
    assert.deepEqual(database(fixture.GAMIS_STATE_DIR, "gateway.db", "SELECT action FROM case_effects WHERE mission_id=?", cancelled.id), []);
    passed(["P6-32"], "Cancellation was durably recorded by the backend and produced no effects");

    const transport = await browser.newPage({ viewport: { width: 1200, height: 900 } });
    let deliveredAt = 0;
    try {
      await login(transport);
      await transport.route("**/api/missions/*/stream", async (route) => {
        const mission = new URL(route.request().url()).pathname.split("/")[3];
        const rows = Array.from({ length: 1500 }, (_, index) => index + 1);
        rows.splice(-3, 3, 1500, 1498, 1499, 1500);
        const frames = rows.map((seq, index) => "id: " + (index + 1) + "\nevent: tool_call\ndata: " + JSON.stringify({
          event_key: "test:" + seq, mission_id: mission, seq, phase: "completed", status: "SUCCEEDED", tool: "test-transport",
        }) + "\n\n");
        frames.push("id: 1502\nevent: tool_call\ndata: {bad}\n\n",
                    "id: 1503\nevent: tool_call\ndata: {\"mission_id\":\"another\",\"event_key\":\"cross\",\"seq\":1501}\n\n");
        deliveredAt = performance.now();
        await route.fulfill({ status: 200, contentType: "text/event-stream", body: frames.join("") });
      });
      await submit(transport);
      const list = transport.getByRole("list", { name: "Recent execution events", exact: true });
      await list.locator("[data-sequence='1500']").waitFor();
      await transport.evaluate(() => new Promise(requestAnimationFrame));
      performanceRows.large_stream_render_ms = performance.now() - deliveredAt;
      const sequence = await list.locator("[data-sequence]").evaluateAll((rows) => rows.map((row) => Number(row.dataset.sequence)));
      assert.equal(sequence.length, 160);
      assert.deepEqual(sequence, Array.from({ length: 160 }, (_, index) => index + 1341));
      passed(["P6-07", "P6-08", "P6-30"], "Controlled transport fixture reconciled 1,500 frames, suppressed a replay and foreign mission, and rendered only the latest 160");
    } finally { await transport.close(); }

    await page.getByRole("button", { name: "Load saved investigations", exact: true }).click();
    await page.getByRole("button", { name: "Open " + bgl.id, exact: true }).click();
    await page.getByText(/Historical playback · Registered dataset · Local Ollama/).waitFor();
    await page.getByText("Stream complete", { exact: true }).waitFor();
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("heading", { name: "Investigation overview", exact: true }).scrollIntoViewIfNeeded();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({ path: join(artifacts, "historical-mobile.png") });
    passed(["P6-18", "P6-31", "P6-33", "P6-34"], "Browser showed an unresolved opposing record, partial outcomes, and labeled mobile playback");
    const cdp = await context.newCDPSession(page);
    await cdp.send("Performance.enable");
    const metrics = await cdp.send("Performance.getMetrics");
    performanceRows.browser_js_heap_bytes = metrics.metrics.find((entry) => entry.name === "JSHeapUsedSize").value;
    await cdp.detach();

    const offline = await browser.newPage();
    await offline.route("**/health", (route) => route.abort());
    await offline.goto(base);
    await offline.getByText("Backend unavailable. Saved synthetic trace playback is available.", { exact: true }).waitFor();
    await offline.close();
    passed(["P6-29"], "Offline backend retained explicitly labeled saved playback");
    assert.deepEqual(pageErrors, []);
    console.log(JSON.stringify({ browser: browserVersion, results, snapshots, performance: performanceRows, pageErrors }));
  } finally {
    await browser.close();
  }
}
run().catch((error) => { console.error(error); process.exitCode = 1; });
