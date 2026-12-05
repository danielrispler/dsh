import assert from "node:assert/strict";
import { execFileSync, spawn, spawnSync } from "node:child_process";
import { once } from "node:events";
import { existsSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { setTimeout as delay } from "node:timers/promises";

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

test("interruption stops the review process group and removes its locked worktree", { skip: process.platform === "win32" }, async () => {
  const root = realpathSync(mkdtempSync(join(tmpdir(), "dsh-review-test-")));
  const git = (...args) => execFileSync("git", args, { cwd: root, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
  const ready = join(root, "review-workspace");
  const late = join(root, "late-write");
  let runner;
  try {
    git("init", "-b", "main");
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "--allow-empty", "-m", "base");
    writeFileSync(join(root, "change"), "fixture");
    git("add", "change");
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "change");
    const originalWorktrees = git("worktree", "list", "--porcelain");
    writeFileSync(join(root, "agy"), `#!${process.execPath}
const { execFileSync, spawn } = require("node:child_process");
if (process.argv.includes("/usage")) {
  console.log(JSON.stringify({ command: { data: { groups: [{
    name: "Gemini Models", buckets: ["5h", "weekly"].map((window) => ({ window, remaining_fraction: 1 })),
  }] } } }));
} else {
  execFileSync("git", ["-C", "repo", "worktree", "lock", process.cwd() + "/repo"]);
  spawn(process.execPath, ["-e", ${JSON.stringify(`
    const { writeFileSync } = require("node:fs");
    writeFileSync(${JSON.stringify(ready)}, process.cwd());
    setTimeout(() => writeFileSync(${JSON.stringify(late)}, "still running"), 1000);
  `)}], { stdio: "ignore" });
  setInterval(() => {}, 1000);
}
`, { mode: 0o700 });
    const module = new URL("./outside-review.mjs", import.meta.url).href;
    const program = `
      import { review } from ${JSON.stringify(module)};
      await review({ model: "fixture", out: "." }, { baseRef: "HEAD~1", decide: () => ({ review: true, why: "fixture" }) });
    `;
    runner = spawn(process.execPath, ["--input-type=module", "-e", program], {
      cwd: root, env: { ...process.env, PATH: `${root}:${process.env.PATH}`, TMPDIR: root },
      stdio: ["ignore", "ignore", "pipe"],
    });
    const closed = once(runner, "close");
    let errors = "";
    runner.stderr.on("data", (data) => { errors += data; });
    for (let i = 0; i < 100 && !existsSync(ready) && runner.exitCode === null; i++) await delay(25);
    assert.ok(existsSync(ready), errors || "the mock reviewer did not start");
    const workspace = readFileSync(ready, "utf8");
    assert.equal(runner.kill("SIGTERM"), true);
    const [code] = await closed;
    assert.equal(code, 1, errors);
    assert.equal(existsSync(workspace), false, errors);
    assert.equal(git("worktree", "list", "--porcelain"), originalWorktrees, errors);
    await delay(1050);
    assert.equal(existsSync(late), false, "a review child survived cancellation");
  } finally {
    if (runner?.exitCode === null && runner.signalCode === null) runner.kill("SIGTERM");
    rmSync(root, { recursive: true, force: true });
  }
});
