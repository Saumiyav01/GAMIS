import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import ts from "typescript";

const source = readFileSync(new URL("../src/events.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: {
  target: ts.ScriptTarget.ES2020, module: ts.ModuleKind.ESNext,
} });
const { MissionEvents, parseEvent } = await import("data:text/javascript;base64," + Buffer.from(outputText).toString("base64"));

const event = (seq, id = seq, mission_id = "M1") =>
  ({ event: "tool_call", id, data: { mission_id, event_key: "ledger:" + seq, seq } });

test("malformed, cross-investigation, and invalid terminal frames are discarded", () => {
  assert.equal(parseEvent("tool_call", { data: "{bad", lastEventId: "1" }, "M1"), null);
  assert.equal(parseEvent("tool_call", { data: JSON.stringify(event(2, 2, "M2").data), lastEventId: "2" }, "M1"), null);
  assert.equal(parseEvent("complete", { data: JSON.stringify(event(3).data), lastEventId: "3" }, "M1"), null);
  assert.deepEqual(parseEvent("tool_call", { data: JSON.stringify(event(4).data), lastEventId: "4" }, "M1"), event(4));
});

test("reconnection replay deduplicates by a stable key, even if the connection id changed", () => {
  const stream = new MissionEvents();
  assert.equal(stream.add(event(100, 4)), true);
  assert.equal(stream.add(event(100, 12)), false);
  assert.equal(stream.visible().length, 1);
});

test("out-of-order audit sequences reconcile chronologically", () => {
  const stream = new MissionEvents();
  for (const row of [event(10, 3), event(8, 4), event(9, 5)]) stream.add(row);
  assert.deepEqual(stream.visible().map((e) => e.data.seq), [8, 9, 10]);
});

test("long streams keep a bounded displayed window and retire earlier replayed events", () => {
  const stream = new MissionEvents();
  for (let i = 1; i <= 1500; i++) stream.add(event(i));
  assert.equal(stream.visible().length, 160);
  assert.equal(stream.visible()[0].data.seq, 1341);
  assert.equal(stream.add(event(250, 2000)), false);
});
