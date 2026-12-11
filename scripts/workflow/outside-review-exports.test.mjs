// A repo's critic or delegate script imports these from the shared module; this stands in for one.
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { DEFAULT_MODEL, FLOORS, agyArgs, allowedReads, hookDecisions, outcome, quota, quotaLeft, readOnly, spawned, underFloors } from "../../tools/outside-review/outside-review.mjs";

test("a script outside the tool uses every helper the shared module exports for repos", async (t) => {
  const args = agyArgs({ model: "m" }, { schema: "s.json", prompt: "p" });
  assert.ok(Array.isArray(args) && args.includes("m"));
  const answer = JSON.stringify({ status: "SUCCESS", structured_output: { findings: [] } });
  assert.equal(outcome({ status: 0, stdout: answer, stderr: "", reads: 1 }).line, "reviewed: 0 findings");
  // A stand-in agy, alone on the PATH: its usage report for /usage, else it echoes its arguments.
  const bin = mkdtempSync(join(tmpdir(), "exports-bin-"));
  const usage = '{"command":{"data":{"groups":[{"name":"Gemini Models","buckets":[{"window":"5h","remaining_fraction":0.7}]}]}}}';
  const agy = `#!${process.execPath}\nconsole.log(process.argv.includes("/usage") ? ${JSON.stringify(usage)} : process.argv.slice(2).join(" "));\n`;
  writeFileSync(join(bin, "agy"), agy, { mode: 0o755 });
  const path = process.env.PATH;
  t.after(() => (process.env.PATH = path));
  process.env.PATH = bin;
  assert.deepEqual(quotaLeft(), { "5h": 0.7 });
  const ran = await spawned(["-p", "x"], {}, 10_000);
  assert.deepEqual([ran.status, ran.stdout], [0, "-p x\n"]);
  mkdirSync(join(bin, "empty"));
  process.env.PATH = join(bin, "empty");
  assert.equal((await spawned([], {}, 10_000)).missing, true);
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
