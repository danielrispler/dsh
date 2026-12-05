import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const fixture = realpathSync(mkdtempSync(join(tmpdir(), "dsh-workflow-test-")));
const root = join(fixture, "main");
const tree = join(fixture, "tree");
const tool = join(import.meta.dirname, "session.mjs");
const env = { ...process.env, HOME: fixture, PATH: `${fixture}:${process.env.PATH}` };

function git(cwd, ...args) {
  execFileSync("git", args, { cwd, env, stdio: "ignore" });
}

function invoke(cwd, args, input, extraEnv) {
  return spawnSync(process.execPath, [tool, ...args], {
    cwd, env: { ...env, ...extraEnv }, encoding: "utf8",
    input: input === undefined ? undefined : JSON.stringify(input),
  });
}

function output(result) {
  assert.equal(result.status, 0, result.stderr);
  return JSON.parse(result.stdout);
}

try {
  mkdirSync(join(root, "docs/agents"), { recursive: true });
  writeFileSync(join(root, "docs/agents/workflow.json"), '{"base":"main"}');
  git(root, "init", "-b", "main");
  git(root, "add", ".");
  git(root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "Fixture");
  git(root, "worktree", "add", "-b", "feature", tree);
  git(tree, "merge-base", "--", "HEAD", "main");
  for (const dir of [".claude/skills", ".agents/skills", ".gemini/config/skills"]) {
    mkdirSync(join(fixture, dir, "implement"), { recursive: true });
    writeFileSync(join(fixture, dir, "implement/SKILL.md"), "test");
  }
  writeFileSync(join(fixture, "gh"), '#!/bin/sh\nprintf "%s" "${PR_RESULT:-[]}"\n', { mode: 0o700 });
  const alias = join(fixture, "linked-session.mjs");
  symlinkSync(tool, alias);

  for (const client of ["claude", "codex", "agy"]) {
    const id = `${client}-fixture`;
    const state = join(fixture, ".local/state/dsh-workflow", `${client}-${id}.json`);
    const agy = client === "agy";
    const prompt = "/workflow-implement ticket 12";
    const draft = { isDraft: true, headRefName: "feature", baseRefName: "main", isCrossRepository: false, url: "https://example.invalid/12" };
    const hook = (event, cwd, fields = {}, extraEnv) =>
      output(invoke(cwd, ["hook", client], agy
        ? { hookEventName: event, conversationId: id, cwd, ...fields }
        : { hook_event_name: event, session_id: id, cwd, ...fields }, extraEnv));
    const idle = agy ? { terminationReason: "NO_TOOL_CALL", fullyIdle: true } : {};
    const continuing = { ...idle, [agy ? "continuationActive" : "stop_hook_active"]: true };
    assert.deepEqual(hook("Stop", tree, idle), {});
    if (agy) {
      const terminal = (command, lastUserInput = prompt) =>
        ({ lastUserInput, toolCall: { name: "run_command", args: { CommandLine: command } } });
      const start = terminal(`node "${alias}" start agy ticket`);
      const ordinary = {
        lastUserInput: "inspect only",
        toolCall: { name: "run_command", args: { CommandLine: "git status --short" } },
      };
      assert.deepEqual(hook("PreToolUse", tree, ordinary), { decision: "allow" });
      const unauthorized = hook("PreToolUse", tree, { ...start, lastUserInput: ordinary.lastUserInput });
      assert.equal(unauthorized.decision, "deny");
      assert.match(unauthorized.reason, /Explicitly invoke workflow-implement/);
      assert.equal(hook("PreToolUse", root, start).decision, "deny");
      assert.match(hook("PreToolUse", tree, start).overwrite.CommandLine, /^printf /);
      assert.ok(existsSync(state));
      assert.match(hook("PreToolUse", tree, terminal(`node "${alias}" pause agy`)).overwrite.CommandLine, /Workflow paused/);
      assert.ok(!existsSync(state));
      assert.match(hook("PreToolUse", tree, start).overwrite.CommandLine, /^printf /);
    } else {
      const args = ["start", client, "ticket", ...(client === "claude" ? [id] : [])];
      const extra = client === "codex" ? { CODEX_SESSION_ID: id } : {};
      assert.notEqual(invoke(tree, args, undefined, extra).status, 0);
      hook("UserPromptSubmit", root, { prompt });
      assert.match(invoke(root, args, undefined, extra).stderr, /linked Git worktree/);
      assert.equal(output(invoke(tree, args, undefined, extra)).root, tree);
    }
    assert.deepEqual(output(invoke(tree, ["pr", client], undefined, { PR_RESULT: JSON.stringify([draft]) })), draft);
    assert.deepEqual(hook("Stop", root, idle), {});
    assert.deepEqual(hook("Stop", tree, { ...idle, cwd: undefined }), {});
    const missing = hook("Stop", tree, idle);
    assert.equal(missing.decision, agy ? "continue" : "block");
    assert.match(missing.reason, /open its PR/);
    assert.deepEqual(hook("Stop", tree, continuing), {});
    assert.ok(existsSync(state));
    assert.deepEqual(hook("Stop", tree, continuing, { PR_RESULT: JSON.stringify([{ ...draft, isDraft: false }]) }), {});
    assert.ok(!existsSync(state));
  }
  console.log("Claude, Codex, and Antigravity hook payload fixtures passed.");
} finally {
  rmSync(fixture, { recursive: true, force: true });
}
