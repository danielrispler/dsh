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


def managed_dir():
    """Claude Code's managed settings directory (TRUCE_MANAGED_DIR overrides it, for tests)."""
    override = os.environ.get("TRUCE_MANAGED_DIR")
    if override:
        return override
    return "/Library/Application Support/ClaudeCode" if sys.platform == "darwin" else "/etc/claude-code"


def project_dirs(cwd):
    """cwd up to the repo root (the folder holding .git); only cwd itself when no repo root is above it."""
    dirs = []
    d = os.path.abspath(cwd)
    while True:
        dirs.append(d)
        if os.path.exists(os.path.join(d, ".git")):
            return dirs
        parent = os.path.dirname(d)
        if parent == d:
            return dirs[:1]
        d = parent


def _read_json_file(path):
    try:
        with open(path) as f:
            doc = json.load(f)
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


def enabled_plugin_roots(cwd, sub="skills"):
    """[(plugin name, `sub` folder)] for plugins that are enabled, at their installed version only."""
    home = os.path.join(os.path.expanduser("~"), ".claude")
    layers = [os.path.join(home, "settings.json")]
    for d in reversed(project_dirs(cwd)):
        layers += [os.path.join(d, ".claude", "settings.json"), os.path.join(d, ".claude", "settings.local.json")]
    enabled = {}  # plugin@marketplace -> bool; later layers (project, local) override earlier ones
    for layer in layers:
        flags = _read_json_file(layer).get("enabledPlugins")
        if isinstance(flags, dict):
            enabled.update({k: v is True for k, v in flags.items()})
    plugins = _read_json_file(os.path.join(home, "plugins", "installed_plugins.json")).get("plugins")
    if not isinstance(plugins, dict):
        return []
    here = [os.path.realpath(d) for d in project_dirs(cwd)]
    roots = []
    for key in sorted(plugins):
        if not enabled.get(key) or not isinstance(plugins[key], list):
            continue
        entries = [e for e in plugins[key] if isinstance(e, dict) and e.get("installPath")]
        scoped = [e for e in entries if e.get("projectPath") and os.path.realpath(e["projectPath"]) in here]  # a project entry for this repo wins
        unscoped = [e for e in entries if not e.get("projectPath")]
        chosen = (scoped or unscoped or [None])[-1]
        if chosen:
            roots.append((key.split("@")[0], os.path.join(chosen["installPath"], sub)))
    return roots


def _roots(cwd, sub):
    roots = [("", os.path.join(managed_dir(), ".claude", sub)),
             ("", os.path.join(os.path.expanduser("~"), ".claude", sub))]
    roots += [("", os.path.join(d, ".claude", sub)) for d in project_dirs(cwd)]
    return roots + [(plugin + ":", folder) for plugin, folder in enabled_plugin_roots(cwd, sub)]


def skill_roots(cwd):
    """[(name prefix, folder)] in Claude Code's precedence: managed, personal, project (cwd up to the repo root), plugins."""
    return _roots(cwd, "skills")


def agent_roots(cwd):
    """The same roots for agent definitions (`<root>/<agent>.md`), plugin agents prefixed `plugin:`."""
    return _roots(cwd, "agents")


def frontmatter_skills(path):
    """The `skills:` list of an agent definition's frontmatter (block or inline list); [] when absent."""
    try:
        with open(path) as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    if not lines or lines[0].strip() != "---":
        return []
    skills, in_list = [], False
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if in_list and line.strip().startswith("-"):
            skills.append(line.strip()[1:].strip().strip("\"'"))
            continue
        in_list = False
        key, _, value = line.partition(":")
        if key.strip() == "skills" and not line.startswith((" ", "\t")):
            value = value.strip()
            if value.startswith("["):
                skills += [v.strip().strip("\"'") for v in value.strip("[]").split(",") if v.strip()]
            elif value:
                skills.append(value.strip("\"'"))
            else:
                in_list = True
    return [n for n in skills if n]


def resolve_agent_skills(agent_type, cwd):
    """The skills an agent definition preloads, resolved to {canonical name: SKILL.md path}.

    Built-in agents have no definition file, so they (and unknown names) resolve to nothing."""
    if not agent_type or "/" in agent_type:
        return {}
    plugin, _, name = agent_type.rpartition(":")
    if name in ("", ".", ".."):
        return {}
    for prefix, root in agent_roots(cwd):
        if plugin and prefix != plugin + ":":
            continue
        path = os.path.join(root, name + ".md")
        if os.path.isfile(path):
            found = (resolve_skill(n, cwd) for n in frontmatter_skills(path))
            return {n: p for n, p in filter(None, found)}
    return {}


def resolve_skill(name, cwd):
    """Return (canonical name, SKILL.md path) for a skill name, or None if no SKILL.md is found.

    `name` is a bare folder name or `plugin:skill`; the canonical name is the folder name, `plugin:`-prefixed
    for plugin skills."""
    if not name or "/" in name or name in (".", ".."):
        return None
    plugin, _, folder = name.rpartition(":")
    if folder in ("", ".", ".."):
        return None
    for prefix, root in skill_roots(cwd):
        if plugin and prefix != plugin + ":":
            continue
        path = os.path.join(root, folder, "SKILL.md")
        if os.path.isfile(path):
            return prefix + folder, path
    return None


def resolve_read(file_path, cwd):
    """Resolve a Read of a SKILL.md to (canonical name, path), or None if it is not a skill in a known root.

    The path counts as given (symlinks not followed) when it lies in a root; failing that, when its real path
    is the real path of a skill's SKILL.md in a root (roots often hold symlinks to skills kept elsewhere)."""
    if not file_path or os.path.basename(file_path) != "SKILL.md":
        return None
    path = os.path.normpath(os.path.join(cwd, file_path))
    folder = os.path.dirname(path)
    roots = skill_roots(cwd)
    for prefix, root in roots:
        if os.path.dirname(folder) == os.path.normpath(root):
            return prefix + os.path.basename(folder), path
    real = os.path.realpath(path)
    for prefix, root in roots:
        try:
            entries = sorted(os.listdir(root))
        except OSError:
            continue
        for entry in entries:
            candidate = os.path.join(root, entry, "SKILL.md")
            if os.path.isfile(candidate) and os.path.realpath(candidate) == real:
                return prefix + entry, candidate
    return None


def resolve_event(event):
    """The skill a hook event loads, as (canonical name, SKILL.md path), or None for anything else."""
    cwd = event.get("cwd") or os.getcwd()
    name, tool = event.get("hook_event_name"), event.get("tool_name")
    tool_input = event.get("tool_input") or {}
    if name == "PreToolUse" and tool == "Skill":
        return resolve_skill(tool_input.get("skill"), cwd)
    if name == "PreToolUse" and tool == "Read":
        return resolve_read(tool_input.get("file_path"), cwd)
    if name == "UserPromptExpansion" and event.get("expansion_type") == "slash_command":
        return resolve_skill(event.get("command_name"), cwd)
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


def on_skill_load(event, resolved):
    """Record the skill, then handle every active Pair; return the Bridges to inject."""
    name, path = resolved
    return _record_and_handle(event, {name: path})


def on_subagent_start(event):
    """Record the skills the started subagent preloads (for that subagent only), then handle its Pairs."""
    skills = resolve_agent_skills(event.get("agent_type"), event.get("cwd") or os.getcwd())
    if not skills or not event.get("agent_id"):
        return []
    return _record_and_handle(event, skills)


def _record_and_handle(event, skills):
    session_id, agent_id = event.get("session_id") or "", event.get("agent_id")
    st = store()
    with st.lock():
        return _handle_active_pairs(st, session_id, agent_id, skills)


def _handle_active_pairs(st, session_id, agent_id, skills):
    session = st.get_session(session_id, agent_id)
    session["skills"].update(skills)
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
    if event.get("hook_event_name") == "SubagentStart":
        bridges = on_subagent_start(event)
    else:
        resolved = resolve_event(event)
        bridges = on_skill_load(event, resolved) if resolved else []
    if bridges:
        json.dump({"hookSpecificOutput": {
            "hookEventName": event["hook_event_name"],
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
