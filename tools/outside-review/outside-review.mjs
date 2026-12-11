#!/usr/bin/env node
// The outside review: Gemini, through `agy`, reads a risky diff before its PR is opened.
//
//   dsh-outside-review [--force] [--issue <n>] [--model <id>] [--out <folder>]
//
// It reviews the commits of HEAD since the merge-base with the config's `base`, once: there is no
// second round. The repo it runs in says what is risky in `docs/agents/outside-review.json`
// (`base`, `model`, `floors`, `risky`); with no config or no matching rule the diff is skipped.
// Its first line is the verdict: `reviewed: <n> findings`, `skipped: <reason>` or
// `review unavailable: <reason>`. It never fails a PR: whatever stops the review, it says why and
// exits 0; only a wrong option exits 2, before any review runs. The findings go to a JSON file in
// `--out`. Every run also leaves one line in the main checkout's
// `local-evidence/outside-review/runs.jsonl`, when git ignores that folder.
//
// The reviewer cannot write, run a command or read outside its throwaway folder: `deny-hook.mjs`
// denies every tool but a read inside that folder. So the tool hands it the diff and the file list
// as files, and checks afterwards that the reviewed tree is still clean. Repo scripts import the
// hook set-up, the quota reading and FLOORS from here.
import { execFileSync, spawn, spawnSync } from "node:child_process";
import { appendFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, matchesGlob } from "node:path";
import { pathToFileURL } from "node:url";

export const DEFAULT_MODEL = "gemini-4-neon-medium";
const TIMEOUT_MINUTES = 15;

class Usage extends Error {}

/** The command's options; `config` is the repo's `docs/agents/outside-review.json`. */
export const options = (argv, config = {}) => {
  const opts = { force: false, issue: null, model: config.model ?? DEFAULT_MODEL, out: tmpdir() };
  for (let i = 0; i < argv.length; i++) {
    const name = argv[i].replace(/^--/, "");
    if (argv[i] === "--force") opts.force = true;
    else if (argv[i] === "--issue" && /^[1-9]\d*$/.test(argv[i + 1] ?? "")) opts.issue = Number(argv[++i]);
    else if (["--model", "--out"].includes(argv[i]) && argv[i + 1]) opts[name] = argv[++i];
    else throw new Usage(`unknown or incomplete option ${argv[i]}`);
  }
  return opts;
};

export const SKIPPED = "skipped: no risk match";

// Each file the diff touches: its paths before and after the change (a deleted or renamed file
// counts too) and the text of the lines it adds or removes. A binary, empty or mode-only change
// has no ---/+++ lines; its one path is in the `diff --git a/P b/P` header.
const files = (diff) =>
  diff.split(/^(?=diff --git )/m).map((section) => {
    const [head, ...hunks] = section.split(/^(?=@@ )/m);
    const paths = head
      .split("\n")
      .map((line) => (/^diff --git a\/(.*) b\/\1$/.exec(line) ?? /^(?:--- a\/|\+\+\+ b\/|rename from |rename to )(.*)$/.exec(line))?.[1]?.replace(/\t$/, ""))
      .filter(Boolean);
    const lines = hunks.join("").split("\n").filter((line) => /^[+-]/.test(line)).map((line) => line.slice(1));
    return { paths: [...new Set(paths)], lines };
  });

// A `risky` path: a glob, or with a trailing `/` everything under that folder.
const under = (pattern, path) => (pattern.endsWith("/") ? path.startsWith(pattern) : matchesGlob(path, pattern));

// The ticket the review is for: `--issue`, else the number of an `issue-<n>-` branch name; null without one.
const ticket = (opts, branch) => opts.issue ?? (Number(/(?:^|\/)issue-(\d+)(?:-|$)/.exec(branch ?? "")?.[1]) || null);

/** Why this diff gets a review, from the config's `risky` rules and the rules module's `decide(hunks, { branch, issue })`, or that it gets none. */
export const decide = (opts, { diff, config, rules, branch = null }) => {
  if (opts.force) return { review: true, why: "--force" };
  const why = new Set();
  for (const file of files(diff))
    for (const rule of config.risky ?? []) {
      const lines = rule.lines === undefined ? null : new RegExp(rule.lines);
      if (lines && !file.lines.some((line) => lines.test(line))) continue;
      for (const path of file.paths) if (under(rule.path, path)) why.add(`${rule.label}: ${path}`);
    }
  for (const reason of rules?.(hunks(diff), { branch, issue: ticket(opts, branch) }) ?? []) why.add(reason);
  return why.size ? { review: true, why: [...why].join("; ") } : { review: false, line: SKIPPED };
};

// What a rules module's `decide` gets: each hunk's file after the change, the new-side numbers of
// its changed lines (a removal counts at the line that follows it) and the hunk's text. A deleted
// file has no new side, so its hunks name the old path and the removed lines' old-side numbers.
const hunks = (diff) =>
  diff.split(/^(?=diff --git )/m).flatMap((section) => {
    const [head, ...parts] = section.split(/^(?=@@ )/m);
    const path = (prefix) => new RegExp(`^${prefix}(.*)$`, "m").exec(head)?.[1]?.replace(/\t$/, "");
    const file = path("\\+\\+\\+ b/") ?? path("--- a/");
    const deleted = /^\+\+\+ \/dev\/null$/m.test(head);
    return parts.map((text) => {
      const [, from, to] = /^@@ -(\d+)(?:,\d+)? \+(\d+)/.exec(text) ?? [];
      let line = Number((deleted ? from : to) ?? 0);
      const lines = [];
      for (const row of text.split("\n").slice(1)) {
        if (row[0] === "+") lines.push(line++);
        else if (row[0] === "-") lines.push(deleted ? line++ : line);
        else if (row[0] === " ") line++;
      }
      return { file, lines: [...new Set(lines)], text };
    });
  });

const RULES = "docs/agents/outside-review.rules.mjs";

/** `decide` of the rules module in the checkout at `top`; null when it has none. */
export const loadRules = async (top) => {
  if (!existsSync(join(top, RULES))) return null;
  const { decide } = await import(pathToFileURL(join(top, RULES)).href);
  if (typeof decide !== "function") throw new Error(`${RULES} must export decide(hunks, { branch, issue })`);
  return decide;
};

/** The findings' shape, enforced by `agy --json-schema`. */
const SCHEMA = {
  type: "object",
  properties: {
    findings: {
      type: "array",
      items: {
        type: "object",
        properties: {
          file: { type: "string" },
          line: { type: "integer" },
          summary: { type: "string" },
          failure_scenario: { type: "string" },
        },
        required: ["file", "line", "summary", "failure_scenario"],
      },
    },
  },
  required: ["findings"],
};

// What the reviewer is asked. It names files by absolute path, the only form its read tool takes,
// and holds no at-sign: a file mentioned that way may be read with no tool call, past the hook.
export const brief = (folder, issue) => `You are reviewing a code change for defects, before its pull request is opened.
${issue ? `\nTicket: #${issue}\n` : ""}
You can change nothing. Your only working tool is read_file, and it takes absolute paths only. Do not try to write a file or run a command: those calls are denied, and so is a read outside ${folder}.

- The change, as a unified diff: ${folder}/review/diff.patch
- The changed files, one absolute path a line: ${folder}/review/changed.txt
- Every file of the repository, one absolute path a line: ${folder}/review/tree.txt
- The repository as it is after the change: ${folder}/repo

Read the whole diff first. Then read the changed files, and the code that calls them or that they call, until you can say how the change behaves.

Look for correctness defects at the changed interfaces.

Report only defects you can tie to a line the change adds or edits. Give each one the file's path relative to the repository, the line in the file after the change, one sentence saying what is wrong, and a concrete failure scenario: the input or state, and the wrong result. No style remarks and no praise. An empty list is a valid answer.
`;

/** The arguments of an `agy` review run: `opts.model`, cut at 15 minutes, answering in the schema at `schema`. */
export const agyArgs = (opts, { schema, prompt }) => [
  ...["--model", opts.model, "--print-timeout", `${TIMEOUT_MINUTES}m`],
  ...["--output-format", "json", "--json-schema", schema, "-p", prompt],
];

// The verdict of a finished `agy` run. `reads` is how many reads the hook allowed: with none, the
// reviewer saw no file (a broken hook denies every tool), so its empty answer is no review.
/** @param {{ status: number | null; missing?: boolean; stdout: string; stderr: string; reads: number }} run */
export const outcome = ({ status, missing, stdout, stderr, reads }) => {
  const unavailable = (reason) => ({ line: `review unavailable: ${reason}`, exit: 0 });
  if (missing) return unavailable("agy is not installed");
  let result = null;
  try {
    result = JSON.parse(stdout);
  } catch {}
  const findings = result?.structured_output?.findings;
  if (status !== 0 || result?.status !== "SUCCESS" || !Array.isArray(findings)) {
    const said = `${stderr}\n${result?.status === "SUCCESS" ? "" : stdout}`;
    // Checked before the exit code: agy also exits 3 when the quota runs out mid-review.
    if (/quota|resource.exhausted|rate.limit/i.test(said)) return unavailable("the Gemini quota is used up");
    if (status === 3) return unavailable(`the review was cut at ${TIMEOUT_MINUTES} minutes`);
    const tail = said.trim().split("\n").at(-1).slice(0, 200);
    return unavailable(`agy exited with status ${status}${tail ? `: ${tail}` : ""}`);
  }
  if (!reads) return unavailable("the reviewer could read no file; see the hook's log");
  return {
    line: `reviewed: ${findings.length} finding${findings.length === 1 ? "" : "s"}`,
    exit: 0,
    findings,
    tokens: result.usage?.total_tokens ?? null,
    seconds: result.duration_seconds ?? null,
  };
};

/** Makes `folder` a read-only workspace for an `agy` run started in it: `deny-hook.mjs` denies every tool but a read inside it, logging each decision to `log`. */
export const readOnly = (folder, log) => {
  const hook = join(import.meta.dirname, "deny-hook.mjs");
  const command = [process.execPath, hook, folder, log].map((part) => `'${part.replaceAll("'", "'\\''")}'`).join(" ");
  mkdirSync(join(folder, ".agents"));
  writeFileSync(
    join(folder, ".agents/hooks.json"),
    JSON.stringify({ readonly: { PreToolUse: [{ matcher: "*", hooks: [{ type: "command", command, timeout: 10 }] }] } }),
  );
};

/** The hook's decisions, from its log. */
export const hookDecisions = (log) =>
  safe(() => readFileSync(log, "utf8"), "")
    .split("\n")
    .flatMap((line) => safe(() => [JSON.parse(line)], []));

/** How many reads the hook allowed: none means the run saw no file. */
export const allowedReads = (decisions) => decisions.filter((d) => d.decision === "allow" && d.tool === "read_file").length;

/** The Gemini quota left, by window, as fractions, from `agy -p /usage --output-format json`. */
export const quota = (stdout) => {
  try {
    const groups = JSON.parse(stdout).command.data.groups;
    const gemini = groups.find((g) => g.name === "Gemini Models");
    return Object.fromEntries(gemini.buckets.map((b) => [b.window, b.remaining_fraction]));
  } catch {
    return null;
  }
};

/** The Gemini quota left now, asked of `agy` the way the review runs it; null when it cannot say. */
export const quotaLeft = () =>
  quota(spawnSync("agy", ["-p", "/usage", "--output-format", "json"], { encoding: "utf8", cwd: tmpdir(), timeout: 30_000 }).stdout);

// The quota a CLI must have left, by window, before it is run: Gemini leaves room for a large review
// in its 5-hour window and keeps 10% of its week. The outside review and a repo's critic script both read these; a CLI
// with no floors is always eligible. A repo sets its own in its config's `floors`.
export const FLOORS = { agy: { "5h": 0.5, weekly: 0.1 } };

/** The windows of `left` under their `floors`, in the floors' order; "unread" when a window has no reading. Empty when all hold. */
export const underFloors = (floors, left) => {
  const windows = Object.keys(floors);
  if (windows.some((window) => typeof left?.[window] !== "number")) return "unread";
  return windows.filter((window) => left[window] < floors[window]);
};

const safe = (f, otherwise) => {
  try {
    return f();
  } catch {
    return otherwise;
  }
};

// Runs `agy` without blocking, so a signal still reaches this script while the review runs.
// `started` gets the child; past `limit` milliseconds it is ended, as agy's own exit code 3.
export const spawned = (args, more, limit, started = () => {}, signal) =>
  new Promise((done) => {
    const group = process.platform !== "win32";
    const child = spawn("agy", args, { ...more, detached: group, stdio: ["ignore", "pipe", "pipe"] });
    started(child);
    const out = { stdout: "", stderr: "" };
    const terminate = () => {
      if (!child.pid) return;
      // Hooks can still be writing when agy is interrupted. Stop the whole process group.
      try {
        if (group) process.kill(-child.pid, "SIGKILL");
        else child.kill("SIGKILL");
      } catch (error) {
        if (error.code !== "ESRCH") throw error;
      }
    };
    let late = false;
    const timer = setTimeout(() => {
      late = true;
      terminate();
    }, limit);
    if (signal?.aborted) terminate();
    else signal?.addEventListener("abort", terminate, { once: true });
    const finish = (result) => {
      clearTimeout(timer);
      signal?.removeEventListener("abort", terminate);
      done({ ...out, ...result });
    };
    child.stdout.on("data", (data) => (out.stdout += data));
    child.stderr.on("data", (data) => (out.stderr += data));
    child.on("error", (error) => {
      finish({ status: null, missing: /** @type {NodeJS.ErrnoException} */ (error).code === "ENOENT" });
    });
    child.on("close", (status) => {
      finish({ status: late ? 3 : status });
    });
  });

const CONFIG = "docs/agents/outside-review.json";

/** The config of the checkout at `top`; `{}` when it has none. */
const readConfig = (top) => {
  if (!top || !existsSync(join(top, CONFIG))) return {};
  try {
    const config = JSON.parse(readFileSync(join(top, CONFIG), "utf8"));
    for (const rule of config.risky ?? []) {
      if (typeof rule.path !== "string" || typeof rule.label !== "string") throw new Error("each risky rule needs a path and a label");
      if (rule.lines !== undefined) new RegExp(rule.lines);
    }
    return config;
  } catch (error) {
    throw new Error(`${CONFIG}: ${error.message}`);
  }
};

const main = async (opts, config, rules) => {
  const run = (command, args, more = {}) =>
    execFileSync(command, args, { encoding: "utf8", maxBuffer: 1 << 28, stdio: ["ignore", "pipe", "pipe"], ...more });
  const git = (...args) => run("git", args).trimEnd();
  const notes = [];
  const baseRef = config.base ?? "origin/main";
  const floors = { ...FLOORS.agy, ...config.floors };
  // A remote branch is fetched first, so the diff is not against a stale copy of it.
  const [remote, ...branch] = baseRef.split("/");
  if (branch.length && safe(() => run("git", ["fetch", "--quiet", remote, branch.join("/")], { timeout: 30_000 }), null) === null)
    notes.push(`note: \`git fetch\` failed; the diff is against the ${baseRef} already here`);
  const head = git("rev-parse", "HEAD");
  const base = git("merge-base", "--", "HEAD", baseRef);
  const about = { branch: git("rev-parse", "--abbrev-ref", "HEAD"), issue: opts.issue, head, base, model: opts.model };
  // One line per run in the main checkout's local-evidence/, and a reviewed run's findings beside
  // it. Only where git ignores that folder, so no checkout gets an untracked file; a record that
  // cannot be written changes nothing else.
  const record = (entry, kept) =>
    safe(() => {
      const checkout = dirname(git("rev-parse", "--path-format=absolute", "--git-common-dir"));
      git("-C", checkout, "check-ignore", "--quiet", "local-evidence/outside-review/runs.jsonl");
      const folder = join(checkout, "local-evidence/outside-review");
      mkdirSync(folder, { recursive: true });
      appendFileSync(join(folder, "runs.jsonl"), JSON.stringify({ at: new Date().toISOString(), ...about, ...entry }) + "\n");
      if (kept) writeFileSync(join(folder, kept.name), kept.text);
    });
  const skip = (line) => {
    record({ verdict: line });
    console.log([line, ...notes].join("\n"));
  };
  const diff = git("-c", "core.quotepath=false", "diff", "--no-color", "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/", base, head);
  if (!diff) return skip(`skipped: no change between ${base.slice(0, 9)} and HEAD`);
  const decided = decide(opts, { diff, config, rules, branch: about.branch });
  if (!decided.review) return skip(decided.line);
  const before = git("status", "--porcelain");
  if (before) notes.push("note: uncommitted changes are not reviewed; the review reads HEAD");
  // Before any quota is spent: the findings must have somewhere to go.
  if (safe(() => mkdirSync(opts.out, { recursive: true }), null) === null) return skip(`review unavailable: --out ${opts.out} cannot be made`);

  // --force too: a review under the floor would spend the quota the floor keeps.
  const quotaBefore = quotaLeft();
  const under = underFloors(floors, quotaBefore);
  if (under === "unread" || under.length) {
    const [window] = under;
    const pct = (fraction) => `${Math.round(fraction * 100)}%`;
    const reason = under === "unread" ? "could not be read" : `is under its floor (${window} ${pct(quotaBefore[window])} left, floor ${pct(floors[window])})`;
    return skip(`review unavailable: the Gemini quota ${reason}`);
  }
  const folder = realpathSync(mkdtempSync(join(tmpdir(), "outside-review-")));
  const repo = join(folder, "repo");
  const log = join(folder, "hook.log");
  const cleanup = () => {
    try {
      git("worktree", "remove", "--force", "--force", repo);
    } catch (error) {
      // An interrupted or failed `worktree add` can leave an unregistered directory.
      // If Git still owns the path, keep it available for a targeted retry.
      if (git("worktree", "list", "--porcelain", "-z").split("\0").includes(`worktree ${repo}`)) throw error;
    }
    rmSync(folder, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
  };
  // Wait for agy's close event before touching its workspace.
  const abort = new AbortController();
  const signals = ["SIGINT", "SIGTERM", "SIGHUP"];
  const onSignal = () => abort.abort();
  for (const signal of signals) process.on(signal, onSignal);
  const lines = [];
  let verdict = null;
  let cost = {};
  let kept = null;
  try {
    git("worktree", "add", "--quiet", "--detach", repo, head);
    const absolute = (paths) => paths.split("\n").filter(Boolean).map((p) => join(repo, p)).join("\n") + "\n";
    mkdirSync(join(folder, "review"));
    writeFileSync(join(folder, "review/diff.patch"), diff + "\n");
    writeFileSync(join(folder, "review/changed.txt"), absolute(git("-c", "core.quotepath=false", "diff", "--name-only", "--diff-filter=d", base, head)));
    writeFileSync(join(folder, "review/tree.txt"), absolute(git("-c", "core.quotepath=false", "ls-tree", "-r", "--name-only", head)));
    writeFileSync(join(folder, "review/schema.json"), JSON.stringify(SCHEMA));
    readOnly(folder, log);
    const args = agyArgs(opts, { schema: join(folder, "review/schema.json"), prompt: brief(folder, ticket(opts, about.branch)) });
    const ran = await spawned(args, { cwd: folder }, (TIMEOUT_MINUTES + 2) * 60_000, undefined, abort.signal);
    if (abort.signal.aborted) throw new Error("the review was interrupted");
    const decisions = hookDecisions(log);
    const result = outcome({ ...ran, reads: allowedReads(decisions) });
    const dirty = safe(() => git("-C", repo, "status", "--porcelain"), "");
    if (dirty) notes.push(`warning: the review changed its throwaway tree, so the deny hook let a write through:\n${dirty}`);
    if (safe(() => git("status", "--porcelain"), before) !== before) notes.push("warning: the reviewed checkout changed during the review");
    const name = `outside-review-${head.slice(0, 9)}`;
    verdict = result.line;
    if (result.findings) {
      const quotaAfter = quotaLeft();
      const denied = decisions.filter((d) => d.decision === "deny").map(({ tool, path, command }) => ({ tool, path, command }));
      const { findings, tokens, seconds } = result;
      const report = { model: opts.model, base, head, why: decided.why, findings, tokens, seconds, denied, quotaBefore, quotaAfter, notes };
      kept = { name: `${name}.json`, text: JSON.stringify(report, null, 2) + "\n" };
      cost = { findings: findings.length, tokens, seconds, quotaBefore, quotaAfter };
      writeFileSync(join(opts.out, kept.name), kept.text);
      const reasons = decided.why.split("; ");
      const more = reasons.length > 2 ? `; and ${reasons.length - 2} more reasons` : "";
      const percent = (fraction) => (typeof fraction === "number" ? `${Math.round(fraction * 100)}%` : "?");
      const windows = Object.keys(quotaAfter ?? quotaBefore ?? {});
      const quotas = windows.map((w) => `${w} ${percent(quotaBefore?.[w])} to ${percent(quotaAfter?.[w])}`).join(", ");
      lines.push(`${result.line} (${opts.model}; ${reasons.slice(0, 2).join("; ")}${more})`);
      lines.push(`findings: ${join(opts.out, `${name}.json`)}`);
      lines.push(`cost: ${((seconds ?? 0) / 60).toFixed(1)} min, ${tokens ?? "?"} tokens; Gemini quota left: ${quotas || "unknown"}`);
    } else {
      lines.push(result.line);
      if (!ran.missing) {
        // What `agy` said, kept for whoever asks why: the throwaway folder is about to go.
        const output = join(opts.out, `${name}-unavailable.json`);
        writeFileSync(output, JSON.stringify({ ...ran, decisions }, null, 2));
        notes.push(`note: agy's output is in ${output}`);
      }
    }
  } catch (error) {
    verdict = `review unavailable: ${String(error.message ?? error).split("\n")[0]}`;
    lines.push(verdict);
  } finally {
    try {
      cleanup();
    } catch (error) {
      console.error(`Warning: could not clean up outside review workspace ${folder}: ${error.message}`);
    } finally {
      for (const signal of signals) process.off(signal, onSignal);
    }
  }
  record({ verdict, why: decided.why, ...cost }, kept);
  console.log([...lines, ...notes].join("\n"));
};

// `import.meta.filename` is the real path; the command on the PATH is a symlink to it.
if (process.argv[1] && realpathSync(process.argv[1]) === import.meta.filename) {
  try {
    // Both come from the checkout being reviewed, never from the tool's own folder.
    const top = safe(() => execFileSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim(), null);
    const config = readConfig(top);
    await main(options(process.argv.slice(2), config), config, top && (await loadRules(top)));
  } catch (error) {
    if (error instanceof Usage) {
      console.error(`${error.message}\nusage: dsh-outside-review [--force] [--issue <n>] [--model <id>] [--out <folder>]`);
      process.exit(2);
    }
    // Whatever else stops the review, the PR goes ahead with the reason.
    console.log(`review unavailable: ${String(error.message ?? error).split("\n")[0]}`);
  }
}
