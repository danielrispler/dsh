// A repo's critic or delegate script imports these from the shared module; this stands in for one.
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { DEFAULT_MODEL, FLOORS, agyArgs, allowedReads, hookDecisions, outcome, quota, quotaLeft, readOnly, spawned, underFloors } from "../../tools/outside-review/outside-review.mjs";

test("a script outside the tool uses every helper the shared module exports for repos", () => {
  const args = agyArgs({ model: "m" }, { schema: "s.json", prompt: "p" });
  assert.ok(Array.isArray(args) && args.includes("m"));
  assert.equal(typeof outcome, "function");
  assert.equal(typeof spawned, "function");
  assert.equal(typeof quotaLeft, "function");
  assert.deepEqual(quota('{"command":{"data":{"groups":[{"name":"Gemini Models","buckets":[{"window":"5h","remaining_fraction":0.9}]}]}}}'), { "5h": 0.9 });
  assert.deepEqual(underFloors(FLOORS.agy, { "5h": 0.1, weekly: 0.5 }), ["5h"]);
  const folder = mkdtempSync(join(tmpdir(), "exports-"));
  const log = join(folder, "hook.log");
  writeFileSync(log, '{"decision":"allow","tool":"read_file"}\n{"decision":"deny","tool":"run"}\n');
  const decisions = hookDecisions(log);
  assert.equal(decisions.length, 2);
  assert.equal(allowedReads(decisions), 1);
  readOnly(folder, join(folder, "x.log"));
  assert.match(DEFAULT_MODEL, /gemini/);
});
