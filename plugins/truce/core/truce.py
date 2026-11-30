"""truce core: one command-line entry for hook and state commands (Python 3.9, stdlib only).

    truce.py hook                          hook event JSON on stdin, hook JSON (or nothing) on stdout
    truce.py approve <a> <b> --lead <name> Bridge text on stdin; stores the Pair as bridged
    truce.py show <a> <b>                  the Pair's record as JSON, with its Bridge file path
    truce.py detect <a> <path-a> <b> <path-b>
                                           run the Detector for a Pair now and store its Verdict
                                           (the hook starts this detached)

Environment: CLAUDE_PLUGIN_DATA (state folder), TRUCE_INTERNAL=1 (hooks exit at once),
CI (no Detector), TRUCE_CLAUDE (the `claude` command; tests use a stub),
TRUCE_TIMEOUT (seconds per model call, default 120; for tests).
"""
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote

# --- Skill resolution -------------------------------------------------------


def skill_roots(cwd):
    """Skill roots in Claude Code's precedence order: personal, then project (cwd up to the repo root)."""
    roots = [os.path.join(os.path.expanduser("~"), ".claude", "skills")]
    project = []
    d = os.path.abspath(cwd)
    while True:
        project.append(os.path.join(d, ".claude", "skills"))
        if os.path.exists(os.path.join(d, ".git")):
            break
        parent = os.path.dirname(d)
        if parent == d:  # no repo root above cwd: only cwd's own folder counts
            project = project[:1]
            break
        d = parent
    return roots + project


def resolve_skill(name, cwd):
    """Return (canonical name, SKILL.md path) for a skill name, or None if no SKILL.md is found."""
    if not name or "/" in name or ":" in name or name in (".", ".."):
        return None
    for root in skill_roots(cwd):
        path = os.path.join(root, name, "SKILL.md")
        if os.path.isfile(path):
            return os.path.basename(os.path.dirname(path)), path
    return None


def skill_hash(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


# --- Store -------------------------------------------------------------------


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def pair_key(a, b):
    a, b = sorted((a, b))
    return quote(a, safe="-_.:") + "+" + quote(b, safe="-_.:")


class Store:
    """All persistent state, under ${CLAUDE_PLUGIN_DATA}."""

    def __init__(self, data_dir):
        self.dir = data_dir

    def _path(self, *parts):
        return os.path.join(self.dir, *parts)

    @contextlib.contextmanager
    def lock(self):
        """Hold the persistent lock file (never renamed or deleted) across a read-modify-write."""
        os.makedirs(self.dir, exist_ok=True)
        with open(self._path("lock"), "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

    def _write(self, path, text):
        """Write via a temp file in the same folder, renamed into place."""
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
        try:
            with os.fdopen(fd, "w") as f:
                f.write(text)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def _read_json(self, path):
        try:
            with open(path) as f:
                return json.load(f)
        except FileNotFoundError:
            return None

    # Pair records: one JSON file per Pair, the Bridge as Markdown beside it.

    def record_path(self, a, b):
        return self._path("pairs", pair_key(a, b) + ".json")

    def bridge_path(self, a, b):
        return self._path("pairs", pair_key(a, b) + ".md")

    def get_record(self, a, b):
        return self._read_json(self.record_path(a, b))

    @staticmethod
    def new_record(a, b):
        return {
            "skills": sorted((a, b)),
            "state": "unseen",  # unseen | no-clash | clash | bridged | allowed (Stale is computed, never stored)
            "verdict": None,  # CLASH | NO_CLASH
            "confidence": None,
            "reason": None,
            "verdict_hashes": None,  # {skill: sha256} the Verdict was made against
            "lead": None,
            "bridge_hashes": None,  # {skill: sha256} the Bridge was approved against
            "updated": None,
        }

    def put_record(self, rec):
        rec["updated"] = now()
        a, b = rec["skills"]
        self._write(self.record_path(a, b), json.dumps(rec, indent=2, sort_keys=True) + "\n")

    def get_bridge(self, a, b):
        try:
            with open(self.bridge_path(a, b)) as f:
                return f.read()
        except FileNotFoundError:
            return None

    def put_bridge(self, a, b, text):
        self._write(self.bridge_path(a, b), text)

    # Session state: one JSON file per session_id, one entry per agent ("main" when there is no agent_id).

    def _session_path(self, session_id):
        return self._path("sessions", quote(session_id, safe="-_.") + ".json")

    def get_session(self, session_id, agent_id):
        doc = self._read_json(self._session_path(session_id)) or {}
        s = doc.get("agents", {}).get(agent_id or "main", {})
        return {
            "skills": dict(s.get("skills", {})),  # canonical name -> SKILL.md path
            "injected": list(s.get("injected", [])),  # pair keys whose Bridge was injected
            "nudged": list(s.get("nudged", [])),  # pair keys already Nudged
        }

    def put_session(self, session_id, agent_id, state):
        path = self._session_path(session_id)
        doc = self._read_json(path) or {}
        doc.setdefault("agents", {})[agent_id or "main"] = state
        doc["updated"] = now()
        self._write(path, json.dumps(doc, indent=2, sort_keys=True) + "\n")

    # Error log: one line per failure, capped at 1 MB (the oldest half is dropped at the cap).

    ERROR_LOG_CAP = 1024 * 1024

    def log_error(self, message):
        """Append one line; call while holding the lock."""
        path = self._path("errors.log")
        try:
            with open(path) as f:
                text = f.read()
        except FileNotFoundError:
            text = ""
        text += "%s %s\n" % (now(), " ".join(clean_text(message).split()))
        if len(text.encode()) > self.ERROR_LOG_CAP:
            lines = text.splitlines(True)
            text = "".join(lines[len(lines) // 2:])
        self._write(path, text)

    # Detector in-flight lock: one file per Pair, live until the call timeout has passed.

    def _inflight_path(self, a, b):
        return self._path("inflight", pair_key(a, b))

    def take_inflight(self, a, b, ttl):
        """Take the Pair's in-flight lock unless a live one exists; return its token or None. Call under the lock."""
        path = self._inflight_path(a, b)
        try:
            if time.time() - os.path.getmtime(path) < ttl:
                return None
        except FileNotFoundError:
            pass
        token = "%d-%f" % (os.getpid(), time.time())
        self._write(path, token)
        return token

    def drop_inflight(self, a, b, token):
        """Release the Pair's in-flight lock if it is still ours. Call under the lock."""
        path = self._inflight_path(a, b)
        try:
            with open(path) as f:
                if f.read() == token:
                    os.unlink(path)
        except FileNotFoundError:
            pass

    def take_slot(self):
        """Return an open file holding one of the Detector slots, or None if all are taken.

        A slot is an fcntl lock on slots/<n>. The Detector inherits the open file, so the slot is
        held for as long as that process lives, and freed however it exits."""
        os.makedirs(self._path("slots"), exist_ok=True)
        for n in range(DETECTOR_SLOTS):
            f = open(self._path("slots", str(n)), "a")
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return f
            except OSError:
                f.close()
        return None


def store():
    data = os.environ.get("CLAUDE_PLUGIN_DATA")
    if not data:
        raise SystemExit("truce: CLAUDE_PLUGIN_DATA is not set")
    return Store(data)


# --- Model calls ---------------------------------------------------------------
# truce's one guarded path to a model. Every prompt (Detector, Lead proposal, drafting,
# shortening, editing) goes through run_claude, and every JSON answer through check_answer.

CLAUDE_FLAGS = ["-p", "--setting-sources", "project,local", "--disable-slash-commands",
                "--tools", "", "--no-session-persistence"]


class ModelCallFailed(Exception):
    """A model call that gave no usable answer: not found, failed, timed out, or failed its schema."""


def call_timeout():
    """Seconds per model call: 120 (TRUCE_TIMEOUT overrides it, for tests)."""
    try:
        return float(os.environ.get("TRUCE_TIMEOUT", "120"))
    except ValueError:
        return 120.0


def run_claude(prompt):
    """Run one isolated `claude -p` call with the prompt on stdin; return its stdout.

    Isolated: the spec's flags, an empty temp folder as cwd, CLAUDECODE removed and
    TRUCE_INTERNAL=1 set, and a timeout (call_timeout). The command is TRUCE_CLAUDE (default `claude`).
    Raises ModelCallFailed."""
    command = os.environ.get("TRUCE_CLAUDE") or "claude"
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    env["TRUCE_INTERNAL"] = "1"
    timeout = call_timeout()
    cwd = tempfile.mkdtemp(prefix="truce-call-")
    try:
        try:
            proc = subprocess.Popen([command] + CLAUDE_FLAGS, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, cwd=cwd, env=env, start_new_session=True)
        except OSError as e:
            raise ModelCallFailed("claude command not found or not runnable: %s (%s)" % (command, e))
        try:
            out, err = proc.communicate(prompt.encode(), timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)  # the whole group, so no grandchild keeps the pipes open
            proc.communicate()
            raise ModelCallFailed("claude timed out after %gs" % timeout)
        if proc.returncode != 0:
            raise ModelCallFailed("claude exited %d: %s" % (proc.returncode, err.decode(errors="replace")[:300]))
        return out.decode(errors="replace")
    finally:
        shutil.rmtree(cwd, ignore_errors=True)


def check_answer(text, schema):
    """Decode the JSON object starting at the first `{` of text and check it against schema.

    schema maps each field to a predicate on its value (None when the field is missing).
    Returns the object; raises ModelCallFailed if there is none or any predicate fails."""
    start = text.find("{")
    if start < 0:
        raise ModelCallFailed("no JSON object in answer: %r" % text[:200])
    try:
        obj, _ = json.JSONDecoder().raw_decode(text, start)
    except ValueError as e:
        raise ModelCallFailed("answer is not valid JSON (%s): %r" % (e, text[:200]))
    if not isinstance(obj, dict):
        raise ModelCallFailed("answer is not a JSON object: %r" % text[:200])
    for field, ok in schema.items():
        if not ok(obj.get(field)):
            raise ModelCallFailed("answer field %r is invalid: %r" % (field, obj.get(field)))
    return obj


_ESCAPE_SEQ = re.compile(r"\x1b(\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(\x07|\x1b\\)?|[@-Z\\-_])")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def clean_text(text):
    """Strip terminal escape sequences and control characters (newlines and tabs kept) from model text."""
    return _CONTROL.sub("", _ESCAPE_SEQ.sub("", text))


# --- Detector ------------------------------------------------------------------

CLASH_THRESHOLD = 0.6
DETECTOR_SLOTS = 2  # Detectors running at once, across all sessions


DETECTOR_PROMPT = """You are a clash detector for AI-agent skills. Two SKILL.md files are below, written by different authors. Decide whether they CLASH if both are active in the same agent session.

CLASH means: following one skill's instructions would make the agent violate a concrete instruction of the other (ordering, what or how to ask, output format or location, when to stop or proceed, what may or may not be built), so the user would need to decide which one leads.
NOT a clash: the skills merely overlap in topic, complement each other, one delegates to or wraps the other, or they would practically never be active together.

Answer with ONLY one line of JSON, no prose, no code fence:
{"verdict":"CLASH" or "NO_CLASH","confidence":0.0-1.0,"reason":"<one line, max 25 words; if CLASH name the two conflicting instructions>"}

===== SKILL A: {A} =====
{TA}

===== SKILL B: {B} =====
{TB}
"""

DETECTOR_SCHEMA = {
    "verdict": lambda v: v in ("CLASH", "NO_CLASH"),
    "confidence": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1,
    "reason": lambda v: v is None or isinstance(v, str),
}


def detector_prompt(a, text_a, b, text_b):
    """The Detector prompt (docs/truce/prompts/detector.md), filled in one pass so skill text is never re-expanded."""
    values = {"{A}": a, "{TA}": text_a, "{B}": b, "{TB}": text_b}
    return re.sub(r"\{(A|TA|B|TB)\}", lambda m: values[m.group(0)], DETECTOR_PROMPT)


def ask_detector(a, text_a, b, text_b):
    """Run the Detector synchronously; return (state, verdict, confidence, reason). Raises ModelCallFailed."""
    ans = check_answer(run_claude(detector_prompt(a, text_a, b, text_b)), DETECTOR_SCHEMA)
    clash = ans["verdict"] == "CLASH" and ans["confidence"] >= CLASH_THRESHOLD
    return ("clash" if clash else "no-clash"), ans["verdict"], ans["confidence"], clean_text(ans.get("reason") or "")


def start_detector(st, a, path_a, b, path_b):
    """Start a detached Detector for the Pair, unless CI is set, it is in flight, or no slot is free.

    Call under the store lock. Returns without waiting: the child runs in a new session with
    stdin, stdout and stderr on /dev/null, and inherits the slot file so the slot lives as long as it does."""
    if os.environ.get("CI"):
        return
    slot = st.take_slot()
    if slot is None:
        return  # both slots taken: skipped silently, tried again at a later load
    try:
        token = st.take_inflight(a, b, call_timeout())
        if token is None:
            return
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "detect", a, path_a, b, path_b],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True, pass_fds=(slot.fileno(),),
                         env=dict(os.environ, TRUCE_INFLIGHT=token))
    finally:
        slot.close()


# --- Hooks -------------------------------------------------------------------


def on_skill_load(event):
    """Record the skill, then handle every active Pair; return the Bridges to inject."""
    cwd = event.get("cwd") or os.getcwd()
    resolved = resolve_skill((event.get("tool_input") or {}).get("skill"), cwd)
    if not resolved:
        return []
    name, path = resolved
    session_id, agent_id = event.get("session_id") or "", event.get("agent_id")
    st = store()
    with st.lock():
        return _handle_active_pairs(st, session_id, agent_id, name, path)


def _handle_active_pairs(st, session_id, agent_id, name, path):
    session = st.get_session(session_id, agent_id)
    session["skills"][name] = path
    hashes = {n: skill_hash(p) for n, p in session["skills"].items()}
    active = sorted(n for n, h in hashes.items() if h)
    bridges = []
    for i, a in enumerate(active):
        for b in active[i + 1:]:
            key = pair_key(a, b)
            rec = st.get_record(a, b)
            if rec is None:
                rec = Store.new_record(a, b)
                st.put_record(rec)
            if rec["state"] == "unseen":
                start_detector(st, a, session["skills"][a], b, session["skills"][b])
                continue
            if rec["state"] != "bridged" or key in session["injected"]:
                continue
            if rec.get("bridge_hashes") != {a: hashes[a], b: hashes[b]}:
                continue  # Stale: not injected
            text = st.get_bridge(a, b)
            if text and text.strip():
                bridges.append(text.strip())
                session["injected"].append(key)
    st.put_session(session_id, agent_id, session)
    return bridges


def cmd_hook(_args):
    if os.environ.get("TRUCE_INTERNAL") == "1":
        return 0  # truce's own model calls must never trigger truce
    event = json.load(sys.stdin)
    if event.get("hook_event_name") == "PreToolUse" and event.get("tool_name") == "Skill":
        bridges = on_skill_load(event)
        if bridges:
            json.dump({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "additionalContext": "\n\n".join(bridges),
            }}, sys.stdout)
    return 0


# --- State commands ------------------------------------------------------------


def cmd_approve(args):
    if len(args) != 4 or args[2] != "--lead":
        print("usage: truce.py approve <a> <b> --lead <name>  (Bridge text on stdin)", file=sys.stderr)
        return 2
    cwd = os.getcwd()
    resolved = {}
    for n in args[:2]:
        r = resolve_skill(n, cwd)
        if not r:
            print("truce: skill not found: %s" % n, file=sys.stderr)
            return 1
        resolved[r[0]] = r[1]
    if len(resolved) != 2:
        print("truce: a Pair needs two different skills", file=sys.stderr)
        return 1
    a, b = sorted(resolved)
    if args[3] not in (a, b):
        print("truce: the Lead must be %s or %s" % (a, b), file=sys.stderr)
        return 1
    text = sys.stdin.read()
    if not text.strip():
        print("truce: the Bridge text is empty", file=sys.stderr)
        return 1
    st = store()
    with st.lock():
        rec = st.get_record(a, b) or Store.new_record(a, b)
        rec["state"] = "bridged"
        rec["lead"] = args[3]
        rec["bridge_hashes"] = {n: skill_hash(p) for n, p in resolved.items()}
        st.put_bridge(a, b, text)
        st.put_record(rec)
    print(st.bridge_path(a, b))
    return 0


def cmd_show(args):
    if len(args) != 2:
        print("usage: truce.py show <a> <b>", file=sys.stderr)
        return 2
    st = store()
    rec = st.get_record(*args)
    if rec is None:
        print("truce: no record for %s + %s" % tuple(sorted(args)), file=sys.stderr)
        return 1
    rec["bridge_path"] = st.bridge_path(*args)
    json.dump(rec, sys.stdout, indent=2, sort_keys=True)
    print()
    return 0


def cmd_detect(args):
    """Run the Detector for a Pair and store its Verdict only if the Pair is still unseen."""
    if len(args) != 4:
        print("usage: truce.py detect <a> <path-a> <b> <path-b>", file=sys.stderr)
        return 2
    a, path_a, b, path_b = args
    st = store()
    token = os.environ.get("TRUCE_INFLIGHT")
    try:
        return _detect(st, a, path_a, b, path_b)
    finally:
        if token:
            with st.lock():
                st.drop_inflight(a, b, token)


def _detect(st, a, path_a, b, path_b):
    try:
        with open(path_a, "rb") as fa, open(path_b, "rb") as fb:
            raw_a, raw_b = fa.read(), fb.read()
        state, verdict, confidence, reason = ask_detector(
            a, raw_a.decode(errors="replace"), b, raw_b.decode(errors="replace"))
    except (ModelCallFailed, OSError) as e:
        with st.lock():
            st.log_error("detector %s+%s: %s" % (a, b, e))
        return 1
    with st.lock():
        rec = st.get_record(a, b) or Store.new_record(a, b)
        if rec["state"] != "unseen":
            return 0  # bridged or allowed meanwhile: a late Verdict is discarded
        rec.update(state=state, verdict=verdict, confidence=confidence, reason=reason,
                   verdict_hashes={a: hashlib.sha256(raw_a).hexdigest(), b: hashlib.sha256(raw_b).hexdigest()})
        st.put_record(rec)
    return 0


COMMANDS = {"hook": cmd_hook, "approve": cmd_approve, "show": cmd_show, "detect": cmd_detect}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        print("usage: truce.py {%s} ..." % ",".join(sorted(COMMANDS)), file=sys.stderr)
        return 2
    return COMMANDS[argv[0]](argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
