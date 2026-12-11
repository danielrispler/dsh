import assert from "node:assert/strict";
import { execFileSync, spawn, spawnSync } from "node:child_process";
import { once } from "node:events";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { setTimeout as delay } from "node:timers/promises";
import { SKIPPED, agyArgs, brief, decide, loadRules, options, outcome, quota, underFloors } from "./outside-review.mjs";

test("the model comes from the config unless --model names another, and defaults to the tool's", () => {
  assert.equal(options([]).model, "gemini-4-neon-medium");
  assert.equal(options([], { model: "from-config" }).model, "from-config");
  assert.equal(options(["--model", "from-flag"], { model: "from-config" }).model, "from-flag");
});

test("--issue takes an issue number, nothing else", () => {
  assert.equal(options(["--issue", "110"]).issue, 110);
  assert.equal(options([]).issue, null);
  for (const bad of [["--issue"], ["--issue", "x"], ["--issue", "0"], ["--issue", "#110"]])
    assert.throws(() => options(bad), /unknown or incomplete option --issue/, bad.join(" "));
});

// A diff that adds `text` as line `line` of `path`, after the context line `before`.
const adds = (path, line, text, before = "") =>
  [`diff --git a/${path} b/${path}`, `--- a/${path}`, `+++ b/${path}`, `@@ -${line - 1},1 +${line - 1},2 @@`, ` ${before}`, `+${text}`, ""].join("\n");
const config = {
  risky: [
    { path: "src/auth/**/*.ts", label: "auth changed" },
    { path: "db/migrations/", label: "a migration changed" },
    { path: "src/**/*.rs", label: "a serde type changed", lines: "derive\\(.*Deserialize" },
  ],
};
const quiet = options([]);

test("a risky path glob, a folder pattern and a line regex each give `<label>: <path>`", () => {
  const cases = {
    "src/auth/session/token.ts": [adds("src/auth/session/token.ts", 3, "x = 1"), "auth changed: src/auth/session/token.ts"],
    "db/migrations/004_more.sql": [adds("db/migrations/004_more.sql", 3, "ALTER TABLE t;"), "a migration changed: db/migrations/004_more.sql"],
    "src/model/note.rs": [adds("src/model/note.rs", 3, "#[derive(Clone, Deserialize)]"), "a serde type changed: src/model/note.rs"],
  };
  for (const [path, [diff, why]] of Object.entries(cases)) assert.deepEqual(decide(quiet, { diff, config }), { review: true, why }, path);
});

test("a removed line matches a line regex, and a deleted or renamed file matches its path", () => {
  const path = "src/model/note.rs";
  const removed = [`diff --git a/${path} b/${path}`, `--- a/${path}`, `+++ b/${path}`, "@@ -1,2 +1,1 @@", "-#[derive(Deserialize)]", " struct Note;", ""].join("\n");
  assert.equal(decide(quiet, { diff: removed, config }).why, `a serde type changed: ${path}`);
  const old = "db/migrations/003_cache.sql";
  const deleted = [`diff --git a/${old} b/${old}`, "deleted file mode 100644", `--- a/${old}`, "+++ /dev/null", "@@ -1 +0,0 @@", "-CREATE TABLE t (a);", ""].join("\n");
  assert.equal(decide(quiet, { diff: deleted, config }).why, `a migration changed: ${old}`);
  const to = "db/migrations/004_cache.sql";
  const renamed = [`diff --git a/${old} b/${to}`, "similarity index 100%", `rename from ${old}`, `rename to ${to}`, ""].join("\n");
  assert.match(decide(quiet, { diff: renamed, config }).why, /a migration changed: db\/migrations\/00[34]_cache\.sql/);
});

test("a binary file, an empty new file and a mode-only change match their path", () => {
  const path = "db/migrations/005_seed.bin";
  const why = `a migration changed: ${path}`;
  const diffs = {
    binary: [`diff --git a/${path} b/${path}`, "new file mode 100644", "index 0000000..1234567", `Binary files /dev/null and b/${path} differ`, ""],
    empty: [`diff --git a/${path} b/${path}`, "new file mode 100644", "index 0000000..e69de29", ""],
    "mode-only": [`diff --git a/${path} b/${path}`, "old mode 100644", "new mode 100755", ""],
  };
  for (const [name, lines] of Object.entries(diffs)) assert.deepEqual(decide(quiet, { diff: lines.join("\n"), config }), { review: true, why }, name);
});

test("a file beside a risky path, or a line the regex does not match, gets no review", () => {
  for (const diff of [
    adds("src/authz.ts", 3, "x = 1"),
    adds("db/migrations.md", 3, "notes"),
    adds("src/model/note.rs", 3, "fn beside() {}"),
    adds("docs/auth.md", 3, "src/auth/session/token.ts changed"),
  ])
    assert.deepEqual(decide(quiet, { diff, config }), { review: false, line: SKIPPED });
});

test("no config gives `skipped: no risk match`, and --force reviews any diff", () => {
  assert.equal(SKIPPED, "skipped: no risk match");
  const diff = adds("src/auth/session/token.ts", 3, "x = 1");
  assert.deepEqual(decide(quiet, { diff, config: {} }), { review: false, line: SKIPPED });
  assert.deepEqual(decide(options(["--force"]), { diff, config: {} }), { review: true, why: "--force" });
});

const flag = (args, name) => args[args.indexOf(name) + 1];

test("agy runs the chosen model, cut at 15 minutes, answering in the findings' JSON shape", () => {
  const args = agyArgs(options(["--model", "gemini-4-neon-high"]), { schema: "/w/review/schema.json", prompt: "p" });
  assert.equal(flag(args, "--model"), "gemini-4-neon-high");
  assert.equal(flag(args, "--print-timeout"), "15m");
  assert.equal(flag(args, "--output-format"), "json");
  assert.equal(flag(args, "--json-schema"), "/w/review/schema.json");
  assert.equal(flag(args, "-p"), "p");
});

const finding = { file: "src/auth/token.ts", line: 17, summary: "no check", failure_scenario: "an expired token" };
const success = JSON.stringify({
  status: "SUCCESS",
  duration_seconds: 120,
  structured_output: { findings: [finding] },
  usage: { total_tokens: 21626 },
});

test("a finished review is `reviewed`, with its findings and tokens, also when agy warns about the quota", () => {
  const result = outcome({ status: 0, stdout: success, stderr: "warn: quota 80% used", reads: 4 });
  assert.equal(result.line, "reviewed: 1 finding");
  assert.deepEqual(result.findings, [finding]);
  assert.equal(result.tokens, 21626);
  assert.equal(result.exit, 0);
});

test("a review that cannot run is `review unavailable`, and still exits 0", () => {
  const cases = {
    "the turn was cut by --print-timeout": { status: 3, stdout: "", stderr: "" },
    "the Gemini quota is used up": { status: 1, stdout: "", stderr: "Error: RESOURCE_EXHAUSTED: quota exceeded" },
    "agy is not installed": { status: null, missing: true, stdout: "", stderr: "" },
    "agy printed no JSON": { status: 0, stdout: "not json", stderr: "" },
    "the reviewer could read no file": { status: 0, stdout: success, stderr: "", reads: 0 },
  };
  for (const [name, ran] of Object.entries(cases)) {
    const result = outcome({ reads: 4, ...ran });
    assert.match(result.line, /^review unavailable: \S/, name);
    assert.equal(result.exit, 0, name);
    assert.equal(result.findings, undefined, name);
  }
  const line = (ran) => outcome({ stdout: "", stderr: "", reads: 0, ...ran }).line;
  assert.equal(line({ status: 3 }), "review unavailable: the review was cut at 15 minutes");
  assert.equal(line({ status: 1, stderr: "429: rate limit" }), "review unavailable: the Gemini quota is used up");
  // agy exits 3 when the quota runs out mid-review too.
  const exhausted = JSON.stringify({ status: "ERROR", error: "Individual quota reached. Resets in 2h5m6s." });
  assert.equal(line({ status: 3, stdout: exhausted, stderr: "AGY_ERROR: RESOURCE_EXHAUSTED (code 429)" }), "review unavailable: the Gemini quota is used up");
});

test("the brief gives absolute paths and no @ mention, which agy may read without a tool call", () => {
  const prompt = brief("/tmp/outside-review-x");
  assert.ok(!prompt.includes("@"));
  for (const path of ["review/diff.patch", "review/changed.txt", "review/tree.txt", "repo"])
    assert.ok(prompt.includes(`/tmp/outside-review-x/${path}`), path);
});

test("the brief names the ticket on a `Ticket: #<n>` line, and has no such line without one", () => {
  assert.match(brief("/w", 55), /\nTicket: #55\n/);
  assert.doesNotMatch(brief("/w", null), /Ticket:/);
});

test("the rules module gets the branch and the ticket, from --issue or else an `issue-<n>-` branch name", () => {
  const diff = adds("README.md", 3, "x");
  const seen = (opts, branch) => {
    let context;
    decide(opts, { diff, config: {}, branch, rules: (_, more) => ((context = more), []) });
    return context;
  };
  assert.deepEqual(seen(options(["--issue", "12"]), "issue-57-fix"), { branch: "issue-57-fix", issue: 12 });
  assert.deepEqual(seen(quiet, "issue-57-fix"), { branch: "issue-57-fix", issue: 57 });
  assert.deepEqual(seen(quiet, "feat/issue-8"), { branch: "feat/issue-8", issue: 8 });
  assert.deepEqual(seen(quiet, "issue-outside-review"), { branch: "issue-outside-review", issue: null });
});

test("the Gemini quota left is read from agy's usage report, and checked against floors", () => {
  const bucket = (window, remaining_fraction) => ({ window, remaining_fraction });
  const usage = (groups) => JSON.stringify({ status: "SUCCESS", command: { name: "usage", data: { groups } } });
  const report = usage([
    { name: "Gemini Models", buckets: [bucket("weekly", 0.968), bucket("5h", 0.3)] },
    { name: "Claude and GPT models", buckets: [bucket("weekly", 1), bucket("5h", 1)] },
  ]);
  const left = quota(report);
  assert.deepEqual(left, { weekly: 0.968, "5h": 0.3 });
  assert.equal(quota("no report"), null);
  assert.deepEqual(underFloors({ "5h": 0.5, weekly: 0.1 }, left), ["5h"]);
  assert.deepEqual(underFloors({ weekly: 0.1 }, left), []);
  assert.equal(underFloors({ monthly: 0.1 }, left), "unread");
});

// The deny hook, as `agy` runs it: the tool call on stdin, the decision on stdout.
const hook = join(import.meta.dirname, "deny-hook.mjs");

test("the deny hook allows a read inside its root and the answer's hand-over, and denies writes, commands, subagents and reads that leave the root", () => {
  const root = realpathSync(mkdtempSync(join(tmpdir(), "deny-hook-")));
  try {
    mkdirSync(join(root, "in"));
    writeFileSync(join(root, "in/notes.txt"), "inside");
    writeFileSync(join(root, "outside.txt"), "outside");
    symlinkSync(join(root, "outside.txt"), join(root, "in/link.txt"));
    mkdirSync(join(root, "in-too"));
    writeFileSync(join(root, "in-too/notes.txt"), "beside");
    const log = join(root, "hook.log");
    const decision = (name, args) => {
      const input = JSON.stringify({ cwd: join(root, "in"), toolCall: { name, args } });
      const ran = spawnSync(process.execPath, [hook, join(root, "in"), log], { input, encoding: "utf8" });
      return JSON.parse(ran.stdout).decision;
    };
    assert.equal(decision("read_file", { Path: join(root, "in/notes.txt") }), "allow");
    assert.equal(decision("read_file", { Path: join(root, "outside.txt") }), "deny");
    assert.equal(decision("read_file", { Path: join(root, "in/link.txt") }), "deny");
    assert.equal(decision("read_file", { Path: "../outside.txt" }), "deny");
    assert.equal(decision("read_file", { Path: join(root, "in-too/notes.txt") }), "deny");
    assert.equal(decision("write_file", { Path: join(root, "in/b.txt"), Content: "x" }), "deny");
    assert.equal(decision("run_command", { CommandLine: "cat notes.txt" }), "deny");
    for (const tool of ["invoke_subagent", "send_message", "swarm", "run_workflow", "define_subagent", "manage_subagents", "some_new_tool"])
      assert.equal(decision(tool, {}), "deny", tool);
    // `agy --json-schema` hands its answer over through this tool; denied, the findings never arrive.
    assert.equal(decision("finish", { findings: [] }), "allow");
    const logged = readFileSync(log, "utf8");
    assert.equal(logged.trim().split("\n").length, 15);
    assert.ok(!logged.includes("inside"));
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("the formatter reads stdin only when called as a CLI", () => {
  const formatter = join(import.meta.dirname, "format-review.mjs");
  const input = '{"verdict":"fixture"}';
  const cli = execFileSync(process.execPath, [formatter, "--stdin"], { input, encoding: "utf8" });
  assert.match(cli, /## Outside review\n\nfixture/);
  const imported = spawnSync(process.execPath, [
    "--input-type=module", "-e", "await import(process.argv[3]);", import.meta.filename, "--stdin", formatter,
  ], { input, encoding: "utf8" });
  assert.equal(imported.status, 0, imported.stderr);
  assert.equal(imported.stdout, "");
});

// The command, as `dsh-outside-review` on the PATH, in a scratch repository with a stand-in `agy`:
// it asks the deny hook the review wrote for a read and a write, then answers as FAKE_AGY says.
// The PATH holds no real `agy`.
function fakeAgy() {
  const { execSync, spawn } = require("node:child_process");
  const { appendFileSync, existsSync, readFileSync, writeFileSync } = require("node:fs");
  const { join } = require("node:path");
  const { env } = process;
  const dir = env.FAKE_AGY_DIR;
  if (process.argv.includes("/usage")) {
    const bucket = (window, left) => ({ window, remaining_fraction: Number(left ?? 0.9) });
    const buckets = [bucket("weekly", env.FAKE_AGY_WEEKLY), bucket("5h", env.FAKE_AGY_5H)];
    console.log(JSON.stringify({ command: { data: { groups: [{ name: "Gemini Models", buckets }] } } }));
    return;
  }
  const command = JSON.parse(readFileSync(".agents/hooks.json", "utf8")).readonly.PreToolUse[0].hooks[0].command;
  const call = (name, args) => JSON.parse(execSync(command, { input: JSON.stringify({ cwd: process.cwd(), toolCall: { name, args } }) })).decision;
  const arg = (name) => process.argv[process.argv.indexOf(name) + 1];
  const read = call("read_file", { Path: join(process.cwd(), "review/diff.patch") });
  const write = call("write_file", { Path: join(process.cwd(), "repo/x"), Content: "x" });
  const ticket = /^Ticket: #\d+$/m.exec(arg("-p"))?.[0] ?? null;
  const run = { cwd: process.cwd(), model: arg("--model"), worktree: existsSync("repo/.git"), read, write, ticket };
  appendFileSync(join(dir, "agy-runs.jsonl"), JSON.stringify(run) + "\n");
  if (env.FAKE_AGY === "exit3") process.exit(3);
  if (env.FAKE_AGY === "write") writeFileSync("repo/slipped.txt", "past the hook");
  if (env.FAKE_AGY === "sleep") {
    // A child in agy's process group that would write late: ending the review must end it too.
    const late = "setTimeout(() => require('node:fs').writeFileSync(process.argv[1], 'late'), 1000)";
    spawn(process.execPath, ["-e", late, join(dir, "late-write")], { stdio: "ignore" });
    writeFileSync(join(dir, "ready"), process.cwd());
    setInterval(() => {}, 1000);
    return;
  }
  const finding = { file: "src/auth/token.ts", line: 1, summary: "no check", failure_scenario: "an expired token" };
  console.log(JSON.stringify({ status: "SUCCESS", duration_seconds: 1, structured_output: { findings: [finding] }, usage: { total_tokens: 10 } }));
}

const tool = join(import.meta.dirname, "outside-review.mjs");
const risky = { risky: [{ path: "src/auth/", label: "auth changed" }] };
const nothingLeft = { worktrees: 1, folders: [], status: "" };

const scratch = (t, { config = risky } = {}) => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), "outside-review-test-")));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const repo = join(dir, "work");
  for (const folder of ["bin", "tmp", "out", "work/src/auth", "work/docs/agents"]) mkdirSync(join(dir, folder), { recursive: true });
  writeFileSync(join(dir, "bin/agy"), `#!${process.execPath}\n(${fakeAgy})();\n`, { mode: 0o755 });
  symlinkSync(tool, join(dir, "bin/dsh-outside-review"));
  const env = {
    ...process.env,
    PATH: [join(dir, "bin"), dirname(process.execPath), "/usr/bin", "/bin"].join(":"),
    TMPDIR: join(dir, "tmp"),
    GIT_CONFIG_GLOBAL: "/dev/null",
    GIT_CONFIG_NOSYSTEM: "1",
    FAKE_AGY_DIR: dir,
  };
  const git = (...args) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@example.com", ...args], { cwd: repo, env, encoding: "utf8" });
  git("init", "--quiet", "--initial-branch=main");
  writeFileSync(join(repo, ".gitignore"), "/local-evidence/\n");
  writeFileSync(join(repo, "src/auth/token.ts"), "export const ttl = 60;\n");
  if (config) writeFileSync(join(repo, "docs/agents/outside-review.json"), JSON.stringify(config));
  git("add", "-A");
  git("commit", "--quiet", "-m", "base");
  git("clone", "--quiet", "--bare", ".", join(dir, "origin.git"));
  git("remote", "add", "origin", join(dir, "origin.git"));
  git("fetch", "--quiet", "origin");
  git("checkout", "--quiet", "-b", "change");
  writeFileSync(join(repo, "src/auth/token.ts"), "export const ttl = 0;\n");
  git("commit", "--quiet", "-am", "ttl");
  const run = (argv = [], { cwd = repo, ...more } = {}) =>
    spawnSync("dsh-outside-review", ["--out", join(dir, "out"), ...argv], { cwd, env: { ...env, FAKE_AGY: "ok", ...more }, encoding: "utf8" });
  const jsonl = (file) => (existsSync(file) ? readFileSync(file, "utf8").trim().split("\n").map((line) => JSON.parse(line)) : []);
  return {
    dir,
    repo,
    env,
    git,
    run,
    agyRuns: () => jsonl(join(dir, "agy-runs.jsonl")),
    runs: () => jsonl(join(repo, "local-evidence/outside-review/runs.jsonl")),
    left: () => ({ worktrees: git("worktree", "list").trim().split("\n").length, folders: readdirSync(join(dir, "tmp")), status: git("status", "--porcelain") }),
  };
};
const verdict = (ran) => ran.stdout.split("\n")[0];

test("a risky diff prints `reviewed` first, writes the findings to --out and one run-log line, and leaves nothing behind", (t) => {
  const s = scratch(t);
  const ran = s.run(["--issue", "55"]);
  assert.equal(ran.status, 0, ran.stderr);
  const [first, findings] = ran.stdout.split("\n");
  assert.equal(first, "reviewed: 1 finding (gemini-4-neon-medium; auth changed: src/auth/token.ts)");
  const file = findings.replace("findings: ", "");
  assert.equal(dirname(file), join(s.dir, "out"));
  assert.equal(JSON.parse(readFileSync(file, "utf8")).findings[0].summary, "no check");
  const [agy] = s.agyRuns();
  assert.deepEqual([agy.worktree, agy.read, agy.write], [true, "allow", "deny"], "the reviewer's folder is not the read-only one");
  assert.ok(!agy.cwd.startsWith(s.repo));
  const runs = s.runs();
  assert.equal(runs.length, 1);
  const { at, base, head, quotaBefore, quotaAfter, ...rest } = runs[0];
  assert.ok(!Number.isNaN(Date.parse(at)));
  assert.equal(base, s.git("rev-parse", "main").trim());
  assert.equal(head, s.git("rev-parse", "change").trim());
  assert.deepEqual(rest, {
    branch: "change",
    issue: 55,
    model: "gemini-4-neon-medium",
    verdict: "reviewed: 1 finding",
    why: "auth changed: src/auth/token.ts",
    findings: 1,
    tokens: 10,
    seconds: 1,
  });
  assert.deepEqual(s.left(), nothingLeft);
});

test("with no config the command prints `skipped: no risk match`, logged in the main checkout when run from a worktree", (t) => {
  const s = scratch(t, { config: null });
  const linked = join(s.dir, "linked");
  s.git("worktree", "add", "--quiet", "--detach", linked, "change");
  const ran = s.run([], { cwd: linked });
  assert.equal(ran.status, 0, ran.stderr);
  assert.equal(verdict(ran), SKIPPED);
  assert.equal(s.runs().at(-1).verdict, SKIPPED);
  assert.ok(!existsSync(join(linked, "local-evidence")), "the run log went to the worktree");
  assert.deepEqual(s.agyRuns(), []);
});

test("with no agy the command prints `review unavailable` and exits 0", (t) => {
  const s = scratch(t);
  rmSync(join(s.dir, "bin/agy"));
  const ran = s.run();
  assert.equal(ran.status, 0, ran.stderr);
  assert.match(verdict(ran), /^review unavailable: \S/);
  assert.deepEqual(s.left(), nothingLeft);
});

test("the quota floors come from the config, with the tool's floors when it has none, and hold under --force too", (t) => {
  const own = scratch(t, { config: { ...risky, floors: { "5h": 0.95 } } });
  const ran = own.run(["--force"]);
  assert.equal(ran.status, 0, ran.stderr);
  assert.equal(verdict(ran), "review unavailable: the Gemini quota is under its floor (5h 90% left, floor 95%)");
  assert.deepEqual(own.agyRuns(), [], "agy ran a review under the floor");
  assert.equal(own.runs().at(-1).verdict, verdict(ran));
  const tools = scratch(t);
  assert.equal(verdict(tools.run([], { FAKE_AGY_5H: "0.4" })), "review unavailable: the Gemini quota is under its floor (5h 40% left, floor 50%)");
  // A config that sets one window keeps the tool's floor for the others.
  const partial = scratch(t, { config: { ...risky, floors: { "5h": 0.2 } } });
  assert.equal(verdict(partial.run([], { FAKE_AGY_WEEKLY: "0.05" })), "review unavailable: the Gemini quota is under its floor (weekly 5% left, floor 10%)");
});

test("the model comes from the config, and --model overrides it", (t) => {
  const s = scratch(t, { config: { ...risky, model: "from-config" } });
  assert.match(verdict(s.run()), /^reviewed: 1 finding \(from-config; /);
  s.run(["--model", "from-flag"]);
  assert.deepEqual(s.agyRuns().map((run) => run.model), ["from-config", "from-flag"]);
});

test("the base comes from the config", (t) => {
  const s = scratch(t, { config: { ...risky, base: "origin/release" } });
  s.git("push", "--quiet", "origin", "change:release");
  assert.match(verdict(s.run()), /^skipped: no change between \w{9} and HEAD$/);
});

test("the brief names the ticket from --issue, else from an `issue-<n>-` branch name", (t) => {
  const s = scratch(t);
  s.git("checkout", "--quiet", "-b", "issue-57-ttl");
  s.run();
  s.run(["--issue", "12"]);
  assert.deepEqual(s.agyRuns().map((run) => run.ticket), ["Ticket: #57", "Ticket: #12"]);
});

test("--force reviews a diff no rule names", (t) => {
  const s = scratch(t, { config: null });
  const ran = s.run(["--force"]);
  assert.equal(verdict(ran), "reviewed: 1 finding (gemini-4-neon-medium; --force)");
  assert.equal(s.runs().at(-1).why, "--force");
});

test("a reviewer that writes past the hook is reported, and its throwaway tree still goes", (t) => {
  const s = scratch(t);
  const ran = s.run([], { FAKE_AGY: "write" });
  assert.equal(ran.status, 0, ran.stderr);
  assert.match(ran.stdout, /warning: the review changed its throwaway tree, so the deny hook let a write through:\n\?\? slipped\.txt/);
  assert.deepEqual(s.left(), nothingLeft);
});

test("a review cut by agy's exit code 3 is `review unavailable`, exits 0 and leaves nothing behind", (t) => {
  const s = scratch(t);
  const ran = s.run([], { FAKE_AGY: "exit3" });
  assert.equal(ran.status, 0, ran.stderr);
  assert.equal(verdict(ran), "review unavailable: the review was cut at 15 minutes");
  assert.deepEqual(s.left(), nothingLeft);
});

test("interruption prints `review unavailable`, exits 0, stops the review's process group and removes its worktree", { skip: process.platform === "win32" }, async (t) => {
  const s = scratch(t);
  const runner = spawn("dsh-outside-review", ["--out", join(s.dir, "out")], { cwd: s.repo, env: { ...s.env, FAKE_AGY: "sleep" }, stdio: ["ignore", "pipe", "pipe"] });
  t.after(() => runner.exitCode === null && runner.signalCode === null && runner.kill("SIGKILL"));
  const closed = once(runner, "close");
  let errors = "";
  let output = "";
  runner.stderr.on("data", (data) => (errors += data));
  runner.stdout.on("data", (data) => (output += data));
  const ready = join(s.dir, "ready");
  for (let i = 0; i < 200 && !existsSync(ready) && runner.exitCode === null; i++) await delay(25);
  assert.ok(existsSync(ready), errors || "the stand-in agy did not start");
  const workspace = readFileSync(ready, "utf8");
  // Two signals, as Ctrl-C to the process group and then to the tool: the second must not cut the clean-up short.
  runner.kill("SIGINT");
  await delay(1);
  runner.kill("SIGINT");
  const [code] = await closed;
  assert.equal(code, 0, errors);
  assert.equal(output.split("\n")[0], "review unavailable: the review was interrupted");
  assert.equal(existsSync(workspace), false, errors);
  assert.deepEqual(s.left(), nothingLeft);
  await delay(1050);
  assert.equal(existsSync(join(s.dir, "late-write")), false, "a review child survived cancellation");
});

test("link-skills.sh installs dsh-outside-review in ~/.local/bin", (t) => {
  const home = realpathSync(mkdtempSync(join(tmpdir(), "link-skills-home-")));
  t.after(() => rmSync(home, { recursive: true, force: true }));
  const ran = spawnSync("bash", [join(import.meta.dirname, "../../scripts/link-skills.sh")], { env: { ...process.env, HOME: home }, encoding: "utf8" });
  assert.equal(ran.status, 0, ran.stderr);
  const command = join(home, ".local/bin/dsh-outside-review");
  assert.equal(existsSync(command) && realpathSync(command), tool);
});

test("an --out folder that cannot be made is `review unavailable`, exits 0, before agy runs", (t) => {
  const s = scratch(t);
  const out = join(s.dir, "bin/agy/out");
  const ran = s.run(["--out", out]);
  assert.equal(ran.status, 0, ran.stderr);
  assert.equal(verdict(ran), `review unavailable: --out ${out} cannot be made`);
  assert.deepEqual(s.agyRuns(), []);
});

test("a wrong option exits 2 with the usage, before any review", (t) => {
  const s = scratch(t);
  const ran = s.run(["--modle", "x"]);
  assert.equal(ran.status, 2);
  assert.match(ran.stderr, /unknown or incomplete option --modle\nusage: dsh-outside-review/);
  assert.deepEqual(s.agyRuns(), []);
});

test("a rules module's reasons alone make a diff reviewed, and with JSON rules they are combined and deduplicated", () => {
  const diff = adds("src/auth/session/token.ts", 3, "x = 1");
  const rules = () => ["custom thing", "auth changed: src/auth/session/token.ts", "custom thing"];
  assert.deepEqual(decide(quiet, { diff, config: {}, rules }), { review: true, why: "custom thing; auth changed: src/auth/session/token.ts" });
  assert.deepEqual(decide(quiet, { diff, config, rules }), { review: true, why: "auth changed: src/auth/session/token.ts; custom thing" });
  assert.deepEqual(decide(quiet, { diff: adds("README.md", 3, "x"), config, rules: () => [] }), { review: false, line: SKIPPED });
});

test("decide(hunks) gets each hunk's file after the change, its changed line numbers and its text", () => {
  const diff = [
    "diff --git a/old.txt b/new.txt", "similarity index 90%", "rename from old.txt", "rename to new.txt",
    "--- a/old.txt", "+++ b/new.txt", "@@ -1,3 +1,4 @@", " a", "-b", "+B", "+B2", " c", "",
    "diff --git a/gone.txt b/gone.txt", "deleted file mode 100644", "--- a/gone.txt", "+++ /dev/null", "@@ -1,2 +0,0 @@", "-x", "-y", "",
  ].join("\n");
  let seen;
  decide(quiet, { diff, config: {}, rules: (hunks) => ((seen = hunks), []) });
  assert.equal(seen.length, 2);
  assert.equal(seen[0].file, "new.txt");
  assert.deepEqual(seen[0].lines, [2, 3]);
  assert.match(seen[0].text, /^@@ -1,3 \+1,4 @@\n a\n-b\n\+B\n\+B2\n c/);
  assert.equal(seen[1].file, "gone.txt");
  // A deleted file has no new side: its numbers are the removed lines' in the old file.
  assert.deepEqual(seen[1].lines, [1, 2]);
});

test("the rules module is loaded only from the checkout it is given, and a checkout without one gets none", async () => {
  const top = mkdtempSync(join(tmpdir(), "rules-"));
  assert.equal(await loadRules(top), null);
  mkdirSync(join(top, "docs/agents"), { recursive: true });
  writeFileSync(join(top, "docs/agents/outside-review.rules.mjs"), 'export const decide = (hunks) => hunks.map((h) => "saw " + h.file);\n');
  assert.deepEqual((await loadRules(top))([{ file: "a" }]), ["saw a"]);
  const bad = mkdtempSync(join(tmpdir(), "rules-"));
  mkdirSync(join(bad, "docs/agents"), { recursive: true });
  writeFileSync(join(bad, "docs/agents/outside-review.rules.mjs"), "export const other = 1;\n");
  await assert.rejects(loadRules(bad), /decide/);
  rmSync(top, { recursive: true });
  rmSync(bad, { recursive: true });
});

