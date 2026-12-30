// Run against the built React preview and a local API sharing GAMIS_STATE_DIR.
const assert = require("node:assert/strict");
const { join } = require("node:path");
const { DatabaseSync } = require("node:sqlite");
const { chromium } = require(process.env.GAMIS_PLAYWRIGHT_MODULE || "playwright");

const ui = process.env.GAMIS_UI_URL || "http://127.0.0.1:4173";
const state = process.env.GAMIS_STATE_DIR;
assert.ok(state, "GAMIS_STATE_DIR must point to the local API's state directory");

function rows(database, query, missionId) {
  const db = new DatabaseSync(join(state, database), { readOnly: true });
  try {
    return db.prepare(query).all(missionId);
  } finally {
    db.close();
  }
}

async function main() {
  const browser = await chromium.launch({ executablePath: process.env.GAMIS_BROWSER_EXECUTABLE });
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(ui);
    await page.getByRole("tab", { name: "Live Run" }).click();
    assert.ok(await page.getByRole("radio", { name: /READ-only/ }).isChecked());
    const acceptedResponse = page.waitForResponse((res) => res.url().endsWith("/api/missions")
      && res.request().method() === "POST" && res.status() === 202);
    await page.getByRole("button", { name: "Run investigation" }).click();
    const accepted = await (await acceptedResponse).json();
    const id = accepted.mission_id;
    await page.getByText(`Mission ${id} · live from the audit ledger`, { exact: true }).waitFor();
    await page.getByText("Gate cleared, no action taken", { exact: true }).waitFor();

    const path = `/api/missions/${id}`;
    const read = async (suffix) => {
      const response = await page.request.get(ui + path + suffix);
      assert.equal(response.status(), 200);
      return response.json();
    };
    const [status, report, tasks, receipts] = await Promise.all([
      read(""), read("/report"), read("/tasks"), read("/receipts"),
    ]);
    const response = await page.request.get(ui + accepted.stream_url);
    assert.equal(response.status(), 200);
    const complete = (await response.text()).split("\n\n").find((frame) => frame.includes("\nevent: complete\n"));
    assert.ok(complete);
    const end = JSON.parse(complete.split("\n").find((line) => line.startsWith("data: ")).slice(6));
    const storedMission = rows("missions.db", "SELECT status, report_json FROM missions WHERE mission_id=?", id)[0];
    const storedClaims = JSON.parse(storedMission.report_json);
    const storedEvidence = rows("evidence.db", "SELECT DISTINCT evidence_id FROM evidence_links WHERE mission_id=?", id);
    const storedReceipts = rows("evidence.db", "SELECT receipt_id FROM tool_receipts WHERE mission_id=?", id);
    const storedCalls = rows("gateway.db", "SELECT SUM(calls) AS calls FROM gateway_usage WHERE mission_id=?", id)[0].calls;
    const writes = rows("gateway.db", "SELECT operation_id FROM case_effects WHERE mission_id=?", id);

    assert.equal(id, end.mission_id);
    assert.equal(end.status, "COMPLETE");
    assert.equal(status.status, storedMission.status);
    assert.equal(status.status, end.status);
    assert.equal(tasks.tasks.length, 3);
    assert.equal(storedClaims.worker_reports.length, tasks.tasks.length);
    assert.deepEqual(storedClaims, report.report);
    const citedEvidence = new Set(report.report.worker_reports.flatMap((worker) => worker.evidence_ids));
    assert.deepEqual(storedEvidence.map((row) => row.evidence_id).sort(), [...citedEvidence].sort());
    assert.deepEqual(storedReceipts.map((row) => row.receipt_id).sort(),
      receipts.receipts.map((row) => row.receipt_id).sort());
    assert.equal(storedCalls, status.budgets.tool_calls_used);
    assert.equal(storedCalls, end.budget.case_calls);
    assert.equal(writes.length, 0);
    await page.getByText(`k = ${end.k} · ${storedCalls} / 8 calls`, { exact: true }).waitFor();
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({
      browser: browser.version(), mission_id: id, status: status.status, workers: tasks.tasks.length,
      evidence_count: storedEvidence.length, receipt_count: storedReceipts.length, calls: storedCalls,
      effects: writes.length, verdict: end.verdict,
    }, null, 2));
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
