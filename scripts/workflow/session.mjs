import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, realpathSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

const home = homedir();
const state = join(home, ".local", "state", "dsh-workflow");
const clients = ["claude", "codex", "agy"];
const invocationRequired = "Explicitly invoke workflow-implement with ticket or spec and a reference.";
const read = (path) => JSON.parse(readFileSync(path, "utf8"));
const run = (cwd, file, args) => execFileSync(file, args, {
  cwd, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"], timeout: 10_000,
}).trim();
const git = (cwd, ...args) => run(cwd, "git", args);
const stop = (text) => { throw new Error(text); };

function recordPath(client, id) {
  if (!clients.includes(client) || !/^[\w-]{1,160}$/.test(id ?? "")) stop("Missing or invalid client session ID");
  return join(state, `${client}-${id}.json`);
}

function record(client, id, change) {
  const path = recordPath(client, id);
  const previous = existsSync(path) ? read(path) : null;
  if (!change) return previous;
  const next = change(previous);
  if (next) {
    mkdirSync(state, { recursive: true, mode: 0o700 });
    const pending = `${path}.${process.pid}.tmp`;
    writeFileSync(pending, JSON.stringify(next), { mode: 0o600 });
    renameSync(pending, path);
  } else if (previous) rmSync(path);
  return next;
}

function workspace(cwd) {
  const root = realpathSync(git(cwd, "rev-parse", "--show-toplevel"));
  const common = realpathSync(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir"));
  const gitDir = realpathSync(git(root, "rev-parse", "--absolute-git-dir"));
  const config = join(root, "docs", "agents", "workflow.json");
  if (gitDir === common) stop("Start or move this session into a linked Git worktree before implementing.");
  if (!existsSync(config)) stop("Run setup-workflow for this repository before implementing.");
  const branch = git(root, "symbolic-ref", "--short", "HEAD");
  const { base } = read(config);
  if (typeof base !== "string" || !base || branch === base) stop("The workflow needs a configured base and a separate checked-out branch.");
  return { root, branch, base };
}

function installedSkill(client, name, root) {
  if (!["implement", "implement-spec", "tdd", "code-review"].includes(name)) stop("Unknown upstream workflow skill");
  const config = join(home, ".gemini", "config", "skills");
  const dirs = {
    claude: [join(home, ".claude", "skills")],
    codex: [join(home, ".agents", "skills")],
    agy: [config],
  }[client];
  const matches = [...new Set(dirs.map((dir) => join(dir, name, "SKILL.md")).filter(existsSync).map((path) => realpathSync(path)))];
  if (matches.length !== 1) stop(`Expected exactly one npx skills install for ${client}/${name} in ${dirs.join(", ")}`);
  if (matches[0].startsWith(root + "/")) stop("The upstream skill must resolve to the global installation.");
  return matches[0];
}

function currentPr({ root, branch, base }) {
  const result = JSON.parse(run(root, "gh", [
    "pr", "list", "--state", "open", "--head", branch, "--base", base,
    "--limit", "100", "--json", "number,url,isDraft,headRefName,baseRefName,isCrossRepository",
  ]));
  const matches = result.filter((pr) => !pr.isCrossRepository && pr.headRefName === branch && pr.baseRefName === base);
  if (matches.length > 1) stop("Multiple open PRs match the workflow branch.");
  return matches[0] ?? null;
}

function sameWorktree(active, checkout) {
  return active.root === checkout.root && active.branch === checkout.branch && active.base === checkout.base;
}

function launchIntent(prompt) {
  return /^\s*[/\$]workflow-implement\s+(ticket|spec)\s+\S+/.exec(prompt ?? "")?.[1];
}

function begin(client, id, kind, cwd) {
  const checkout = workspace(cwd);
  const skill = installedSkill(client, kind === "spec" ? "implement-spec" : "implement", checkout.root);
  record(client, id, (previous) => {
    if (previous?.intent !== kind || !previous.pending) stop(invocationRequired);
    if (previous.root && !sameWorktree(previous, checkout)) stop("This session is already bound to another worktree or branch.");
    return { intent: kind, ...checkout, continued: false };
  });
  return { ...checkout, skill };
}

function receiveHook(client, payload) {
  const id = client === "agy" ? payload.conversationId : payload.session_id;
  const event = client === "agy" ? payload.hookEventName : payload.hook_event_name;
  if (!id) return {};
  if (event === "UserPromptSubmit") {
    const intent = launchIntent(payload.prompt);
    if (intent) record(client, id, (previous) => ({ ...previous, intent, pending: true }));
    else if (record(client, id)?.pending) {
      record(client, id, (previous) => previous.root ? { ...previous, pending: false } : null);
    }
    return {};
  }
  if (client === "agy" && event === "PreToolUse") {
    if (payload.toolCall?.name !== "run_command") return { decision: "allow" };
    const command = payload.toolCall?.args?.CommandLine;
    const match = /^node "(\/[^"\r\n]+)" (?:pause agy|start agy (ticket|spec))$/.exec(command);
    if (!match || match[0] !== command) return { decision: "allow" };
    try {
      if (realpathSync(match[1]) !== import.meta.filename) return { decision: "allow" };
    } catch {
      return { decision: "allow" };
    }
    const kind = match[2];
    if (!kind) {
      record(client, id, () => null);
      return { decision: "allow", overwrite: { CommandLine: "printf 'Workflow paused.\\n'" } };
    }
    if (launchIntent(payload.lastUserInput) !== kind) {
      return { decision: "deny", reason: invocationRequired };
    }
    try {
      workspace(payload.cwd);
      record(client, id, (previous) => ({ ...previous, intent: kind, pending: true }));
      const session = begin(client, id, kind, payload.cwd);
      return { decision: "allow", overwrite: { CommandLine: `printf '%s\\n' '${JSON.stringify(session).replaceAll("'", "'\\''")}'` } };
    } catch (error) {
      return { decision: "deny", reason: error.message };
    }
  }
  if (event !== "Stop" || typeof payload.cwd !== "string" || !payload.cwd ||
      (client === "agy" && (payload.terminationReason !== "NO_TOOL_CALL" || !payload.fullyIdle))) return {};
  const active = record(client, id);
  if (!active?.root) return {};
  try {
    if (!sameWorktree(active, workspace(payload.cwd))) return {};
  } catch {
    return {};
  }
  let reason;
  try {
    const pr = currentPr(active);
    if (pr && !pr.isDraft) {
      record(client, id, () => null);
      return {};
    }
    reason = pr ? `Complete the final checks and update existing draft PR ${pr.url}.`
      : "Complete the workflow and open its PR against the configured base.";
  } catch {
    reason = "The workflow could not verify its PR. Report the blocker if verification remains unavailable.";
  }
  if (active.continued || payload.stop_hook_active || payload.continuationActive) return {};
  record(client, id, () => ({ ...active, continued: true }));
  return { decision: client === "agy" ? "continue" : "block", reason };
}

if (process.argv[1] && realpathSync(process.argv[1]) === import.meta.filename) {
  try {
    const [action, client, value, explicitId] = process.argv.slice(2);
    const cwd = process.cwd();
    const id = explicitId ?? (client === "codex" ? process.env.CODEX_SESSION_ID : undefined);
    let result;
    if (action === "hook") result = receiveHook(client, JSON.parse(readFileSync(0, "utf8")));
    else if (action === "start" && client === "agy") stop("The Antigravity start hook must intercept this command.");
    else if (action === "start" && ["ticket", "spec"].includes(value)) result = begin(client, id, value, cwd);
    else if (action === "skill") result = installedSkill(client, value, workspace(cwd).root);
    else if (action === "pr") result = currentPr(workspace(cwd));
    else if (action === "pause") result = record(client, id, () => null);
    else stop("Usage: session.mjs <hook|start|skill|pr|pause> <claude|codex|agy>");
    console.log(JSON.stringify(result));
  } catch (error) {
    console.error(`dsh workflow: ${error.message}`);
    process.exitCode = 1;
  }
}
