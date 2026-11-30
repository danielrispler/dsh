"""truce core: one command-line entry for hook and state commands (Python 3.9, stdlib only).

    truce.py hook                          hook event JSON on stdin, hook JSON (or nothing) on stdout
    truce.py approve <a> <b> --lead <name> Bridge text on stdin; stores the Pair as bridged
    truce.py show <a> <b>                  the Pair's record as JSON, with its Bridge file path
"""
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import sys
import tempfile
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


def store():
    data = os.environ.get("CLAUDE_PLUGIN_DATA")
    if not data:
        raise SystemExit("truce: CLAUDE_PLUGIN_DATA is not set")
    return Store(data)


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
                st.put_record(Store.new_record(a, b))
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


COMMANDS = {"hook": cmd_hook, "approve": cmd_approve, "show": cmd_show}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        print("usage: truce.py {%s} ..." % ",".join(sorted(COMMANDS)), file=sys.stderr)
        return 2
    return COMMANDS[argv[0]](argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
