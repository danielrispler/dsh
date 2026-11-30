"""truce core tests, driven only through the core's command-line entry (the spec's single seam).

Run: python3 -m unittest discover -s plugins/truce/tests
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CORE = Path(__file__).resolve().parents[1] / "core" / "truce.py"


class Fixture:
    """A temp world: a HOME with personal skills, a git repo with project skills, a data directory."""

    def __init__(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="truce-test-"))
        self.home = self.tmp / "home"
        self.repo = self.tmp / "repo"
        self.data = self.tmp / "data"
        (self.repo / ".git").mkdir(parents=True)
        self.cwd = self.repo / "sub"
        self.cwd.mkdir()
        self.home.mkdir()

    def cleanup(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def personal_skill(self, name, text=None):
        return self._skill(self.home / ".claude" / "skills", name, text)

    def project_skill(self, name, text=None):
        return self._skill(self.repo / ".claude" / "skills", name, text)

    @staticmethod
    def _skill(root, name, text):
        d = root / name
        d.mkdir(parents=True, exist_ok=True)
        path = d / "SKILL.md"
        path.write_text(text if text is not None else "---\nname: %s\n---\nRules of %s.\n" % (name, name))
        return path

    def plugin(self, name, skills=(), market="mkt", version="1.0.0", enabled=True, scope="user", project_path=None,
               settings=None):
        """An installed plugin in the fixture HOME's plugin cache; returns its installPath."""
        install = self.home / ".claude" / "plugins" / "cache" / market / name / version
        for skill in skills:
            self._skill(install / "skills", skill, None)
        key = "%s@%s" % (name, market)
        entry = {"scope": scope, "installPath": str(install), "version": version}
        if project_path:
            entry["projectPath"] = str(project_path)
        listing = self.home / ".claude" / "plugins" / "installed_plugins.json"
        doc = json.loads(listing.read_text()) if listing.exists() else {"version": 2, "plugins": {}}
        doc["plugins"].setdefault(key, []).append(entry)
        listing.parent.mkdir(parents=True, exist_ok=True)
        listing.write_text(json.dumps(doc))
        if settings is not False:
            self.settings(settings or self.home / ".claude" / "settings.json", {key: enabled})
        return install

    @staticmethod
    def settings(path, flags):
        path = Path(path)
        doc = json.loads(path.read_text()) if path.exists() else {}
        doc.setdefault("enabledPlugins", {}).update(flags)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc))

    @staticmethod
    def agent(root, name, skills=()):
        """An agent definition `<root>/<name>.md` whose frontmatter preloads `skills`."""
        root = Path(root)
        root.mkdir(parents=True, exist_ok=True)
        lines = ["---", "name: %s" % name, "description: test agent"]
        if skills:
            lines += ["skills:"] + ["  - %s" % s for s in skills]
        (root / (name + ".md")).write_text("\n".join(lines + ["---", "You are %s." % name, ""]))

    def personal_agent(self, name, skills=()):
        self.agent(self.home / ".claude" / "agents", name, skills)

    def subagent_start(self, agent_type, agent_id="agent-1", session="sess-1", **extra_env):
        return self.hook({"hook_event_name": "SubagentStart", "session_id": session,
                          "agent_type": agent_type, "agent_id": agent_id}, **extra_env)

    def env(self, **extra):
        env = {k: v for k, v in os.environ.items() if k not in ("TRUCE_INTERNAL", "CI", "CLAUDE_PLUGIN_DATA")}
        env["HOME"] = str(self.home)
        env["CLAUDE_PLUGIN_DATA"] = str(self.data)
        env.update(extra)
        return env

    def run(self, args, stdin="", **extra_env):
        return subprocess.run(
            [sys.executable, str(CORE)] + list(args),
            input=stdin, capture_output=True, text=True, cwd=str(self.cwd), env=self.env(**extra_env),
        )

    def load_event(self, skill, session="sess-1", agent=None):
        event = {
            "session_id": session, "transcript_path": "/tmp/t.jsonl", "cwd": str(self.cwd),
            "hook_event_name": "PreToolUse", "tool_name": "Skill", "tool_input": {"skill": skill},
            "tool_use_id": "toolu_1", "prompt_id": "p1", "permission_mode": "default",
            "effort": {"level": "medium"},
        }
        if agent:
            event.update({"agent_type": "general-purpose", "agent_id": agent})
        return json.dumps(event)

    def load(self, skill, session="sess-1", agent=None, **extra_env):
        """Feed a Skill load to the hook; return the injected context, or None if the hook printed nothing."""
        p = self.run(["hook"], self.load_event(skill, session, agent), **extra_env)
        if p.returncode != 0:
            raise AssertionError("hook failed: %s" % p.stderr)
        if not p.stdout.strip():
            return None
        out = json.loads(p.stdout)
        return out["hookSpecificOutput"]["additionalContext"]

    def hook(self, event, **extra_env):
        """Feed any hook event; return the injected context, or None if the hook printed nothing."""
        base = {"session_id": "sess-1", "transcript_path": "/tmp/t.jsonl", "cwd": str(self.cwd)}
        base.update(event)
        p = self.run(["hook"], json.dumps(base), **extra_env)
        if p.returncode != 0:
            raise AssertionError("hook failed: %s" % p.stderr)
        if not p.stdout.strip():
            return None
        out = json.loads(p.stdout)["hookSpecificOutput"]
        self.last_event_name = out["hookEventName"]
        return out["additionalContext"]

    def type_command(self, name, **base):
        """The user types /<name>: UserPromptExpansion, as captured in docs/truce/hook-payloads.md."""
        return self.hook({"hook_event_name": "UserPromptExpansion", "prompt": "/" + name,
                          "expansion_type": "slash_command", "command_name": name, "command_args": "",
                          "command_source": "projectSettings", **base})

    def read(self, path, **base):
        """Claude reads a file: PreToolUse for Read, as captured in docs/truce/hook-payloads.md."""
        return self.hook({"hook_event_name": "PreToolUse", "tool_name": "Read",
                          "tool_input": {"file_path": str(path)}, "tool_use_id": "toolu_2", **base})

    def approve(self, a, b, lead, text):
        return self.run(["approve", a, b, "--lead", lead], text)

    def show(self, a, b):
        p = self.run(["show", a, b])
        if p.returncode != 0:
            return None
        return json.loads(p.stdout)


class TruceTest(unittest.TestCase):
    def setUp(self):
        self.f = Fixture()
        self.addCleanup(self.f.cleanup)

    def test_approved_bridge_is_injected_when_its_pair_becomes_active(self):
        self.f.personal_skill("alpha")
        self.f.project_skill("beta")
        p = self.f.approve("alpha", "beta", "alpha", "Alpha leads. Example: do X.\n")
        self.assertEqual(p.returncode, 0, p.stderr)

        self.assertIsNone(self.f.load("alpha"))
        ctx = self.f.load("beta")
        self.assertIsNotNone(ctx)
        self.assertIn("Alpha leads. Example: do X.", ctx)

    def test_bridge_is_injected_once_per_session_and_again_in_a_new_session(self):
        self.f.personal_skill("alpha")
        self.f.personal_skill("beta")
        self.f.approve("alpha", "beta", "beta", "Beta leads.\n")

        self.f.load("alpha", session="s1")
        self.assertIn("Beta leads.", self.f.load("beta", session="s1"))
        self.assertIsNone(self.f.load("alpha", session="s1"))
        self.assertIsNone(self.f.load("beta", session="s1"))

        self.assertIsNone(self.f.load("beta", session="s2"))
        self.assertIn("Beta leads.", self.f.load("alpha", session="s2"))

    def test_stale_bridge_is_not_injected(self):
        self.f.personal_skill("alpha")
        self.f.personal_skill("beta")
        self.f.approve("alpha", "beta", "alpha", "Alpha leads.\n")
        self.f.personal_skill("beta", "---\nname: beta\n---\nEdited rules.\n")

        self.f.load("alpha")
        self.assertIsNone(self.f.load("beta"))

    def test_new_pair_injects_nothing_and_is_recorded_unseen(self):
        self.f.personal_skill("alpha")
        self.f.project_skill("beta")
        self.assertIsNone(self.f.show("alpha", "beta"))

        self.assertIsNone(self.f.load("beta"))
        self.assertIsNone(self.f.load("alpha"))

        rec = self.f.show("beta", "alpha")
        self.assertIsNotNone(rec)
        self.assertEqual(rec["state"], "unseen")
        self.assertEqual(rec["skills"], ["alpha", "beta"])
        for field in ("verdict", "confidence", "reason", "verdict_hashes", "lead", "bridge_hashes"):
            self.assertIsNone(rec[field], field)
        self.assertTrue(rec["updated"])

    def test_truce_internal_prints_nothing_and_writes_nothing(self):
        self.f.personal_skill("alpha")
        self.f.personal_skill("beta")
        self.f.personal_skill("gamma")
        self.f.approve("alpha", "beta", "alpha", "Alpha leads.\n")
        self.f.load("alpha")
        snapshot = lambda: {str(p): p.read_bytes() for p in self.f.data.rglob("*") if p.is_file()}
        before = snapshot()

        for skill in ("beta", "gamma"):
            p = self.f.run(["hook"], self.f.load_event(skill), TRUCE_INTERNAL="1")
            self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertEqual(snapshot(), before)

        self.assertIsNone(self.f.show("alpha", "gamma"))
        self.assertIn("Alpha leads.", self.f.load("beta"))

    def test_concurrent_writers_lose_no_update(self):
        names = ["s%d" % i for i in range(8)]
        for n in names:
            self.f.personal_skill(n)
        pairs = [(a, b) for i, a in enumerate(names) for b in names[i + 1:]]

        def spawn(args, stdin):
            p = subprocess.Popen([sys.executable, str(CORE)] + args, stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                 cwd=str(self.f.cwd), env=self.f.env())
            p.stdin.write(stdin)  # small payloads fit the pipe buffer, so every process gets going at once
            p.stdin.close()
            return p

        def finish(procs):
            outs = []
            for p in procs:
                out, err = p.stdout.read(), p.stderr.read()
                p.wait()
                p.stdout.close()
                p.stderr.close()
                self.assertEqual(p.returncode, 0, err)
                outs.append(out)
            return outs

        # Records: every approval races loads in other sessions that create the same Pairs as unseen.
        procs = [spawn(["approve", a, b, "--lead", a], "Bridge %s+%s.\n" % (a, b)) for a, b in pairs]
        procs += [spawn(["hook"], self.f.load_event(n, session="warm-%d" % k)) for k in range(3) for n in names]
        finish(procs)
        for a, b in pairs:
            self.assertEqual(self.f.show(a, b)["state"], "bridged", (a, b))

        # Session state: all skills load at once in the same sessions; each Bridge is injected exactly once per session.
        sessions = ["c%d" % k for k in range(3)]
        procs = [spawn(["hook"], self.f.load_event(n, session=s)) for s in sessions for n in names]
        outs = finish(procs)
        for s in sessions:
            self.assertEqual([self.f.load(n, session=s) for n in names], [None] * len(names))
        injected = []
        for out in outs:
            if out.strip():
                injected += json.loads(out)["hookSpecificOutput"]["additionalContext"].split("\n\n")
        expected = sorted("Bridge %s+%s." % p for p in pairs for _ in sessions)
        self.assertEqual(sorted(injected), expected)

    def test_approve_rejects_bad_input_and_stores_nothing(self):
        self.f.personal_skill("alpha")
        self.f.personal_skill("beta")
        for a, b, lead, text in [("alpha", "ghost", "alpha", "Text.\n"),
                                 ("alpha", "beta", "gamma", "Text.\n"),
                                 ("alpha", "beta", "alpha", " \n")]:
            p = self.f.approve(a, b, lead, text)
            self.assertNotEqual(p.returncode, 0, (a, b, lead, text))
            self.assertTrue(p.stderr.strip())
            self.assertIsNone(self.f.show(a, b))

    def test_approve_records_lead_and_current_hashes(self):
        alpha = self.f.personal_skill("alpha")
        beta = self.f.project_skill("beta")
        self.f.approve("beta", "alpha", "beta", "Beta leads.\n")

        rec = self.f.show("alpha", "beta")
        self.assertIsNotNone(rec)
        self.assertEqual(rec["state"], "bridged")
        self.assertEqual(rec["lead"], "beta")
        sha = lambda p: __import__("hashlib").sha256(p.read_bytes()).hexdigest()
        self.assertEqual(rec["bridge_hashes"], {"alpha": sha(alpha), "beta": sha(beta)})
        self.assertEqual(Path(rec["bridge_path"]).read_text(), "Beta leads.\n")

    def test_typed_command_is_the_same_pair_as_a_skill_load(self):
        self.f.personal_skill("alpha")
        self.f.project_skill("beta")
        self.f.approve("alpha", "beta", "alpha", "Alpha leads.\n")

        self.assertIsNone(self.f.load("alpha"))
        ctx = self.f.type_command("beta")
        self.assertIn("Alpha leads.", ctx)
        self.assertEqual(self.f.last_event_name, "UserPromptExpansion")
        self.assertEqual(self.f.show("alpha", "beta")["state"], "bridged")

    def test_typed_command_that_is_not_a_skill_is_ignored(self):
        self.f.personal_skill("alpha")
        self.f.approve("alpha", "alpha2", "alpha", "x\n")  # no such skill: nothing stored
        self.assertIsNone(self.f.type_command("compact"))
        self.assertIsNone(self.f.type_command("alpha2"))
        self.assertFalse(self.f.data.exists())

    def test_read_of_skill_md_is_the_same_pair_as_a_skill_load(self):
        alpha = self.f.personal_skill("alpha")
        beta = self.f.project_skill("beta")
        self.f.approve("alpha", "beta", "alpha", "Alpha leads.\n")

        self.assertIsNone(self.f.read(alpha))
        self.assertIn("Alpha leads.", self.f.read(beta))
        self.assertEqual(self.f.last_event_name, "PreToolUse")

    def test_read_of_a_relative_skill_path_resolves_against_cwd(self):
        self.f.personal_skill("alpha")
        self.f.project_skill("beta")
        self.f.approve("alpha", "beta", "alpha", "Alpha leads.\n")
        self.f.load("alpha")
        self.assertIn("Alpha leads.", self.f.read("../.claude/skills/beta/SKILL.md"))

    def test_other_reads_are_ignored(self):
        self.f.personal_skill("alpha")
        beta = self.f.project_skill("beta")
        self.f.approve("alpha", "beta", "alpha", "Alpha leads.\n")
        self.f.load("alpha")
        (self.f.repo / "notes.md").write_text("hi")
        elsewhere = self.f.tmp / "other-repo" / ".claude" / "skills" / "beta"
        elsewhere.mkdir(parents=True)
        (elsewhere / "SKILL.md").write_text("an unrelated beta\n")
        extra = beta.parent / "reference.md"
        extra.write_text("supporting file")

        for path in (self.f.repo / "notes.md", elsewhere / "SKILL.md", extra, beta.parent):
            self.assertIsNone(self.f.read(path), path)
        self.assertIn("Alpha leads.", self.f.read(beta))  # the real one still counts

    def test_read_through_a_symlinked_personal_skill_counts(self):
        self.f.project_skill("beta")
        kept = self.f.tmp / "skills-repo" / "engineering" / "gamma-real"
        kept.mkdir(parents=True)
        (kept / "SKILL.md").write_text("---\nname: gamma\n---\nGamma rules.\n")
        personal = self.f.home / ".claude" / "skills"
        personal.mkdir(parents=True)
        (personal / "gamma").symlink_to(kept)
        self.f.approve("beta", "gamma", "beta", "Beta leads.\n")

        self.f.load("beta")
        self.assertIn("Beta leads.", self.f.read(kept / "SKILL.md"))  # via the link's target
        self.assertEqual(self.f.show("beta", "gamma")["skills"], ["beta", "gamma"])

    def test_plugin_skill_is_named_with_its_plugin_prefix(self):
        self.f.plugin("plug", ["beta"])
        self.f.personal_skill("alpha")
        p = self.f.approve("alpha", "plug:beta", "alpha", "Alpha leads.\n")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.f.show("alpha", "plug:beta")["skills"], ["alpha", "plug:beta"])

        for load in (lambda: self.f.load("plug:beta"), lambda: self.f.load("beta"),
                     lambda: self.f.type_command("plug:beta"),
                     lambda: self.f.read(self.f.home / ".claude/plugins/cache/mkt/plug/1.0.0/skills/beta/SKILL.md")):
            self.f.cleanup()
            self.setUp()
            self.f.plugin("plug", ["beta"])
            self.f.personal_skill("alpha")
            self.f.approve("alpha", "plug:beta", "alpha", "Alpha leads.\n")
            self.f.load("alpha")
            self.assertIn("Alpha leads.", load())

    def test_plugin_skill_ignored_when_disabled_or_not_the_installed_version(self):
        self.f.personal_skill("alpha")
        self.f.plugin("off", ["beta"], enabled=False)
        old = self.f.home / ".claude/plugins/cache/mkt/vers/0.9.0/skills/old"
        old.mkdir(parents=True)
        (old / "SKILL.md").write_text("old version\n")
        self.f.plugin("vers", ["new"], version="1.0.0")
        self.f.plugin("unlisted", ["ghost"], settings=False)

        for name in ("off:beta", "beta", "vers:old", "old", "unlisted:ghost"):
            self.assertIsNone(self.f.load(name), name)
            self.assertIsNone(self.f.read(self.f.home / ".claude/plugins/cache/mkt" / (
                {"off:beta": "off/1.0.0/skills/beta", "beta": "off/1.0.0/skills/beta",
                 "vers:old": "vers/0.9.0/skills/old", "old": "vers/0.9.0/skills/old",
                 "unlisted:ghost": "unlisted/1.0.0/skills/ghost"}[name]) / "SKILL.md"), name)
        self.assertFalse(self.f.data.exists())
        self.assertEqual(self.f.approve("alpha", "off:beta", "alpha", "x\n").returncode, 1)
        self.assertEqual(self.f.approve("alpha", "vers:old", "alpha", "x\n").returncode, 1)
        self.assertEqual(self.f.approve("alpha", "vers:new", "alpha", "x\n").returncode, 0)

    def test_project_settings_override_user_settings_for_plugins(self):
        self.f.plugin("plug", ["beta"])  # enabled for the user
        self.f.settings(self.f.repo / ".claude" / "settings.local.json", {"plug@mkt": False})
        self.assertEqual(self.f.approve("beta", "beta", "beta", "x\n").returncode, 1)
        self.f.personal_skill("alpha")
        self.assertEqual(self.f.approve("alpha", "plug:beta", "alpha", "x\n").returncode, 1)

    def test_project_scope_plugin_entry_counts_only_inside_its_project(self):
        self.f.plugin("plug", ["beta"], scope="project", project_path=self.f.tmp / "elsewhere")
        self.f.personal_skill("alpha")
        self.assertEqual(self.f.approve("alpha", "plug:beta", "alpha", "x\n").returncode, 1)
        self.f.plugin("mine", ["beta"], scope="project", project_path=self.f.repo)
        self.assertEqual(self.f.approve("alpha", "mine:beta", "alpha", "x\n").returncode, 0)

    def test_managed_skills_resolve_and_win_over_personal(self):
        managed = self.f.tmp / "managed"
        self.f._skill(managed / ".claude" / "skills", "alpha", "---\nname: alpha\n---\nManaged alpha.\n")
        self.f.personal_skill("alpha")
        self.f.personal_skill("beta")
        env = {"TRUCE_MANAGED_DIR": str(managed)}
        p = self.f.run(["approve", "alpha", "beta", "--lead", "alpha"], "Alpha leads.\n", **env)
        self.assertEqual(p.returncode, 0, p.stderr)
        sha = lambda p: __import__("hashlib").sha256(p.read_bytes()).hexdigest()
        self.assertEqual(self.f.show("alpha", "beta")["bridge_hashes"]["alpha"],
                         sha(managed / ".claude/skills/alpha/SKILL.md"))
        self.f.load("beta", **env)
        self.assertIn("Alpha leads.", self.f.load("alpha", **env))

    def test_read_prefilter_never_starts_python_for_ordinary_reads(self):
        hooks = json.loads((CORE.parents[1] / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"]
        commands = [h["command"] for e in hooks if e["matcher"] == "Read" for h in e["hooks"]]
        self.assertEqual(len(commands), 1)
        spy = self.f.tmp / "bin"
        spy.mkdir()
        log = self.f.tmp / "python-ran"
        (spy / "python3").write_text("#!/bin/sh\necho ran >> '%s'\ncat > /dev/null\n" % log)
        (spy / "python3").chmod(0o755)

        def run_hook(path):
            event = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Read", "cwd": str(self.f.cwd),
                                "tool_input": {"file_path": str(path)}})
            env = self.f.env(PATH="%s:%s" % (spy, os.environ["PATH"]), CLAUDE_PLUGIN_ROOT=str(CORE.parents[1]))
            return subprocess.run(["sh", "-c", commands[0]], input=event, capture_output=True, text=True, env=env)

        for path in ("/etc/hosts", "/repo/src/main.py", "/repo/SKILL.md.bak", "/repo/docs/skill.md", "/repo/NOT-SKILL.md"):
            p = run_hook(path)
            self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse(log.exists(), "python ran for an ordinary read")
        run_hook("/repo/.claude/skills/x/SKILL.md")
        self.assertTrue(log.exists(), "python did not run for a SKILL.md read")

    def test_subagent_preloading_a_bridged_pair_gets_the_bridge_once(self):
        self.f.personal_skill("alpha")
        self.f.personal_skill("beta")
        self.f.approve("alpha", "beta", "beta", "Beta leads.\n")
        self.f.personal_agent("worker", skills=["alpha", "beta"])

        self.assertIn("Beta leads.", self.f.subagent_start("worker"))
        self.assertEqual(self.f.last_event_name, "SubagentStart")
        self.assertIsNone(self.f.subagent_start("worker"))
        # the main session's once-per-session state is unaffected
        self.f.load("alpha")
        self.assertIn("Beta leads.", self.f.load("beta"))

    def test_built_in_agents_do_nothing(self):
        self.f.personal_skill("alpha")
        self.f.personal_skill("beta")
        self.f.approve("alpha", "beta", "beta", "Beta leads.\n")
        for agent_type in ("general-purpose", "Explore", "Plan"):
            self.assertIsNone(self.f.subagent_start(agent_type, agent_id="a-" + agent_type))
        self.assertFalse((self.f.data / "sessions").exists())

    def test_plugin_agent_is_resolved_with_its_plugin_prefix(self):
        install = self.f.plugin("plug", skills=["gamma"])
        self.f.personal_skill("alpha")
        self.f.agent(install / "agents", "pagent", skills=["alpha", "plug:gamma"])
        self.f.approve("alpha", "plug:gamma", "alpha", "Alpha leads over gamma.\n")

        self.assertIn("Alpha leads over gamma.", self.f.subagent_start("plug:pagent"))

    def test_hooks_json_registers_the_read_and_command_hooks(self):
        hooks = json.loads((CORE.parents[1] / "hooks" / "hooks.json").read_text())["hooks"]
        self.assertEqual(sorted(e["matcher"] for e in hooks["PreToolUse"]), ["Read", "Skill"])
        self.assertIn("UserPromptExpansion", hooks)

    def test_hooks_json_registers_subagent_start(self):
        hooks = json.loads((CORE.parents[1] / "hooks" / "hooks.json").read_text())["hooks"]
        self.assertIn("SubagentStart", hooks)


if __name__ == "__main__":
    unittest.main()
