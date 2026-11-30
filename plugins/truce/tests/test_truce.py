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


if __name__ == "__main__":
    unittest.main()
