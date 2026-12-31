// Compare a real React submission with FastAPI and the independently queried SQLite sink.
const assert = require("node:assert/strict");
const { join } = require("node:path");
const { DatabaseSync } = require("node:sqlite");
const { chromium } = require(process.env.GAMIS_PLAYWRIGHT_MODULE || "playwright");

const url = process.env.GAMIS_UI_URL || "http://127.0.0.1:4173";
const state = process.env.GAMIS_STATE_DIR;
assert.ok(state, "Set GAMIS_STATE_DIR to the local API state directory");

async function main() {
  const browser = await chromium.launch({ executablePath: process.env.GAMIS_BROWSER_EXECUTABLE });
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(url);
    await page.getByRole("tab", { name: "Live Run" }).click();
    await page.getByRole("button", { name: "Historical witness", exact: true }).click();
    await page.getByRole("radio", { name: /Request analyst review/ }).check();
    const acceptedResponse = page.waitForResponse((response) => response.url().endsWith("/api/missions")
      && response.request().method() === "POST" && response.status() === 202);
    await page.getByRole("button", { name: "Run investigation" }).click();
    const accepted = await (await acceptedResponse).json();
    await page.getByText("Independent families 1 → 2", { exact: true }).waitFor();
    await page.getByText("Follow-up ckpt.L-027 · RECORDED", { exact: true }).waitFor();
    await page.getByText("Escalated: actions applied through the gateway", { exact: true }).waitFor();
    const response = await page.request.get(`${url}/api/missions/${accepted.mission_id}/decision`);
    assert.equal(response.status(), 200);
    const decision = await response.json();
    await page.getByText(decision.decision_ref, { exact: true }).waitFor();
    const db = new DatabaseSync(join(state, "gateway.db"), { readOnly: true });
    try {
      const row = db.prepare("SELECT result_json FROM action_receipts WHERE mission_id=?")
        .get(accepted.mission_id);
      const action = JSON.parse(row.result_json);
      const inputs = db.prepare("SELECT receipt_id FROM case_inputs WHERE mission_id=?")
        .all(accepted.mission_id).map((item) => item.receipt_id);
      const effects = db.prepare("SELECT action FROM case_effects WHERE mission_id=?")
        .all(accepted.mission_id).map((item) => item.action);
      assert.equal(action.justification_ref, decision.decision_ref);
      assert.equal(action.version_before, decision.case_version);
      assert.deepEqual(inputs.sort(), decision.receipt_ids.sort());
      assert.deepEqual(effects, ["review"]);
      assert.deepEqual(errors, []);
      console.log(JSON.stringify({
        browser: browser.version(), mission_id: accepted.mission_id,
        decision_ref: decision.decision_ref, evidence_revision: decision.evidence_revision,
        before: decision.before.qualifying_families, after: decision.after.qualifying_families,
        query: decision.read_plan.selected_query_id, receipts: inputs.length, effects,
      }, null, 2));
    } finally {
      db.close();
    }
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
