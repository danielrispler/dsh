"""truce core tests, driven only through the core's command-line entry (the spec's single seam).

Run: python3 -m unittest discover -s plugins/truce/tests
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

CORE = Path(__file__).resolve().parents[1] / "core" / "truce.py"

# A stand-in for `claude`: records each call as calls/<pid>.json, then acts as STUB_* variables say.
STUB = """#!%s
import json, os, signal, sys, time
d = os.environ["STUB_DIR"]
call = {"argv": sys.argv[1:], "cwd": os.getcwd(), "cwd_entries": os.listdir("."), "stdin": sys.stdin.read(),
        "pid": os.getpid(), "ppid": os.getppid(),
        "env": {k: os.environ.get(k) for k in ("CLAUDECODE", "TRUCE_INTERNAL")}}
with open(os.path.join(d, "calls", "%%d.json" %% os.getpid()), "w") as f:
    json.dump(call, f)
while os.environ.get("STUB_WAIT") and not os.path.exists(os.path.join(d, "release")):
    time.sleep(0.05)
time.sleep(float(os.environ.get("STUB_SLEEP", "0")))
if os.environ.get("STUB_CRASH"):
    os.kill(os.getppid(), signal.SIGKILL)
sys.stdout.write(os.environ.get("STUB_OUT", ""))
sys.exit(int(os.environ.get("STUB_EXIT", "0")))
""" % sys.executable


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
        self.stub_dir = self.tmp / "stub"
        (self.stub_dir / "calls").mkdir(parents=True)
        self.stub = self.stub_dir / "claude"
        self.stub.write_text(STUB)
        self.stub.chmod(0o755)
        self.stub_env = {"TRUCE_CLAUDE": str(self.stub), "STUB_DIR": str(self.stub_dir)}

    def cleanup(self):
        """Wait for Detectors still running on this fixture (their argv names its skill paths), then delete it."""
        self.release()
        self.wait(lambda: subprocess.run(["pgrep", "-f", str(self.tmp)], capture_output=True).returncode != 0,
                  "Detectors to exit", timeout=30)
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
        env["TMPDIR"] = str(self.tmp)  # model-call folders a crashed Detector leaves behind go with the fixture
        env.update(self.stub_env)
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

    # Detector helpers

    def answer(self, verdict, confidence, reason="r"):
        """Make the stub answer with this Verdict."""
        self.stub_env["STUB_OUT"] = json.dumps({"verdict": verdict, "confidence": confidence, "reason": reason})

    def calls(self):
        out = []
        for p in sorted((self.stub_dir / "calls").iterdir()):
            try:
                out.append(json.loads(p.read_text()))
            except ValueError:  # still being written
                pass
        return out

    def error_lines(self):
        log = self.data / "errors.log"
        return log.read_text().splitlines() if log.exists() else []

    def release(self):
        (self.stub_dir / "release").write_text("")

    def wait(self, cond, what, timeout=15):
        end = time.time() + timeout
        while time.time() < end:
            v = cond()
            if v:
                return v
            time.sleep(0.05)
        raise AssertionError("timed out waiting for " + what)

    def wait_state(self, a, b, state):
        return self.wait(lambda: (self.show(a, b) or {}).get("state") == state and self.show(a, b),
                         "%s+%s to be %s" % (a, b, state))

    def wait_detectors_done(self, n):
        """Wait for n stub calls, then for every Detector process that made them to exit."""
        calls = self.wait(lambda: len(self.calls()) >= n and self.calls(), "%d Detector calls" % n)

        def gone(pid):
            try:
                os.kill(pid, 0)
                return False
            except ProcessLookupError:
                return True
        self.wait(lambda: all(gone(c["ppid"]) for c in calls), "Detectors to exit")
        return calls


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


class DetectorTest(unittest.TestCase):
    def setUp(self):
        self.f = Fixture()
        self.addCleanup(self.f.cleanup)
        self.f.personal_skill("alpha")
        self.f.personal_skill("beta")

    def test_clash_at_or_above_threshold_is_stored_as_clash(self):
        self.f.answer("CLASH", 0.8, "alpha asks first, beta builds first")
        self.f.load("alpha")
        self.assertIsNone(self.f.load("beta"))

        rec = self.f.wait_state("alpha", "beta", "clash")
        self.assertEqual((rec["verdict"], rec["confidence"]), ("CLASH", 0.8))
        self.assertEqual(rec["reason"], "alpha asks first, beta builds first")

    def test_detector_call_is_isolated_and_sees_only_the_two_skill_files(self):
        self.f.personal_skill("alpha", "---\nname: alpha\n---\nAlways ask {B} first.\n")
        self.f.answer("NO_CLASH", 0.9)
        self.f.load("alpha", CLAUDECODE="1")
        self.f.load("beta", CLAUDECODE="1")

        [call] = self.f.wait_detectors_done(1)
        self.assertEqual(call["argv"], ["-p", "--setting-sources", "project,local", "--disable-slash-commands",
                                        "--tools", "", "--no-session-persistence"])
        self.assertEqual(call["cwd_entries"], [])
        self.assertFalse(call["cwd"].startswith(str(self.f.repo.resolve())))
        self.assertFalse(os.path.exists(call["cwd"]), "the call's temp folder should be removed")
        self.assertEqual(call["env"], {"CLAUDECODE": None, "TRUCE_INTERNAL": "1"})
        self.assertIn("===== SKILL A: alpha =====\n---\nname: alpha\n---\nAlways ask {B} first.\n", call["stdin"])
        self.assertIn("===== SKILL B: beta =====\n---\nname: beta\n---\nRules of beta.\n", call["stdin"])
        self.assertTrue(call["stdin"].startswith("You are a clash detector for AI-agent skills."))

    def assert_failure_stores_nothing(self, a, b, session, logged, **env):
        before = len(self.f.error_lines())
        self.f.personal_skill(a)
        self.f.personal_skill(b)
        self.f.load(a, session=session, **env)
        self.f.load(b, session=session, **env)
        self.f.wait(lambda: len(self.f.error_lines()) > before, "an error-log line for %s+%s" % (a, b))
        self.f.wait(lambda: subprocess.run(["pgrep", "-f", "detect %s" % a], capture_output=True).returncode != 0,
                    "the Detector to exit")
        lines = self.f.error_lines()[before:]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn(logged, lines[0])
        rec = self.f.show(a, b)
        self.assertEqual(rec["state"], "unseen")
        for field in ("verdict", "confidence", "reason", "verdict_hashes"):
            self.assertIsNone(rec[field], field)

    def test_failed_or_invalid_answers_store_nothing_and_log_one_line(self):
        bad = [
            ({"STUB_EXIT": "1", "STUB_OUT": '{"verdict":"CLASH","confidence":0.9}'}, "exited 1"),
            ({"STUB_OUT": "I cannot decide."}, "no JSON"),
            ({"STUB_OUT": '{"verdict":"MAYBE","confidence":0.9,"reason":"r"}'}, "verdict"),
            ({"STUB_OUT": '{"verdict":"CLASH","confidence":1.5,"reason":"r"}'}, "confidence"),
            ({"STUB_OUT": '{"verdict":"CLASH","confidence":"0.9","reason":"r"}'}, "confidence"),
            ({"STUB_OUT": '{"verdict":"CLASH","reason":"r"}'}, "confidence"),
            ({"STUB_OUT": '{"verdict":"CLASH","confidence":0.9,'}, "not valid JSON"),
            ({"TRUCE_CLAUDE": str(self.f.tmp / "no-such-claude")}, "not found"),
        ]
        for i, (env, logged) in enumerate(bad):
            with self.subTest(env=env):
                self.assert_failure_stores_nothing("fa%d" % i, "fb%d" % i, "fs%d" % i, logged, **env)

    def test_call_hanging_past_the_timeout_is_killed_stores_nothing_and_logs_one_line(self):
        self.f.answer("CLASH", 0.9)
        self.assert_failure_stores_nothing("ta", "tb", "ts", "timed out", TRUCE_TIMEOUT="1", STUB_SLEEP="25")
        [call] = self.f.calls()
        self.assertEqual(subprocess.run(["ps", "-p", str(call["pid"])], capture_output=True).returncode, 1,
                         "the hung claude process was not killed")

    def test_braces_inside_a_valid_reason_parse_fine(self):
        answer = {"verdict": "CLASH", "confidence": 0.7, "reason": "alpha wants {plan} first; beta says } then {"}
        self.f.stub_env["STUB_OUT"] = "Answer: " + json.dumps(answer) + "\n{trailing noise}\n"
        self.f.load("alpha")
        self.f.load("beta")
        rec = self.f.wait_state("alpha", "beta", "clash")
        self.assertEqual(rec["reason"], "alpha wants {plan} first; beta says } then {")
        self.assertEqual(self.f.error_lines(), [])

    def test_control_and_escape_characters_are_stripped_from_the_reason(self):
        self.f.answer("CLASH", 0.9, "\x1b[31mred\x1b[0m alert\x07 \x1b]0;pwned\x07title\r C1\x9b2J\x00 end")
        self.f.load("alpha")
        self.f.load("beta")
        rec = self.f.wait_state("alpha", "beta", "clash")
        self.assertEqual(rec["reason"], "red alert title C12J end")

    def test_hook_returns_without_waiting_for_the_detector(self):
        self.f.answer("CLASH", 0.9)
        self.f.stub_env["STUB_SLEEP"] = "4"
        self.f.load("alpha")
        started = time.time()
        self.assertIsNone(self.f.load("beta"))
        self.assertLess(time.time() - started, 2)
        self.assertEqual(self.f.show("alpha", "beta")["state"], "unseen")
        self.f.wait_state("alpha", "beta", "clash")

    def test_verdict_arriving_after_the_pair_was_bridged_is_discarded(self):
        self.f.answer("CLASH", 0.9)
        self.f.stub_env["STUB_WAIT"] = "1"
        self.f.load("alpha")
        self.f.load("beta")
        self.f.wait(self.f.calls, "the Detector call")
        self.assertEqual(self.f.approve("alpha", "beta", "alpha", "Alpha leads.\n").returncode, 0)
        self.f.release()
        self.f.wait_detectors_done(1)

        rec = self.f.show("alpha", "beta")
        self.assertEqual((rec["state"], rec["verdict"], rec["verdict_hashes"]), ("bridged", None, None))
        self.assertEqual(self.f.error_lines(), [])

    def test_verdict_records_the_hashes_of_the_text_the_detector_saw(self):
        alpha = self.f.personal_skill("alpha")
        beta = self.f.personal_skill("beta")
        seen = {"alpha": hashlib.sha256(alpha.read_bytes()).hexdigest(),
                "beta": hashlib.sha256(beta.read_bytes()).hexdigest()}
        self.f.answer("NO_CLASH", 0.9)
        self.f.stub_env["STUB_WAIT"] = "1"
        self.f.load("alpha")
        self.f.load("beta")
        self.f.wait(self.f.calls, "the Detector call")
        self.f.personal_skill("beta", "---\nname: beta\n---\nEdited while the Detector ran.\n")
        self.f.release()

        rec = self.f.wait_state("alpha", "beta", "no-clash")
        self.assertEqual(rec["verdict_hashes"], seen)

    def test_no_detector_starts_under_ci(self):
        self.f.answer("CLASH", 0.9)
        self.f.load("alpha", CI="true")
        self.f.load("beta", CI="true")
        time.sleep(1.5)
        self.assertEqual(self.f.calls(), [])
        self.assertEqual(self.f.show("alpha", "beta")["state"], "unseen")

    def test_pair_in_flight_is_not_detected_twice(self):
        self.f.answer("CLASH", 0.9)
        self.f.stub_env["STUB_WAIT"] = "1"
        self.f.load("alpha")
        self.f.load("beta")
        self.f.load("alpha", session="other")
        self.f.load("beta", session="other")
        self.f.wait(self.f.calls, "the Detector call")
        time.sleep(1)
        self.assertEqual(len(self.f.calls()), 1)
        self.f.release()
        self.f.wait_state("alpha", "beta", "clash")

    def test_with_two_detectors_running_a_third_pair_starts_nothing_and_stays_unseen(self):
        self.f.personal_skill("gamma")
        self.f.answer("NO_CLASH", 0.9)
        self.f.stub_env["STUB_WAIT"] = "1"
        for skill in ("alpha", "beta", "gamma"):  # three Pairs: alpha+beta, alpha+gamma, beta+gamma
            self.f.load(skill)
        self.f.wait(lambda: len(self.f.calls()) >= 2, "two Detector calls")
        time.sleep(1)
        self.assertEqual(len(self.f.calls()), 2)
        self.f.release()
        self.f.wait_detectors_done(2)

        pairs = [("alpha", "beta"), ("alpha", "gamma"), ("beta", "gamma")]
        states = {p: self.f.show(*p)["state"] for p in pairs}
        self.assertEqual(sorted(states.values()), ["no-clash", "no-clash", "unseen"], states)
        self.assertEqual(self.f.error_lines(), [])

        [skipped] = [p for p in pairs if states[p] == "unseen"]
        self.f.load("gamma")  # a later load tries the skipped Pair again
        self.f.wait_state(skipped[0], skipped[1], "no-clash")

    def test_in_flight_lock_of_a_crashed_detector_expires_after_the_timeout(self):
        self.f.answer("CLASH", 0.9)
        self.f.stub_env.update(TRUCE_TIMEOUT="3", STUB_CRASH="1")  # the stub kills the Detector that called it
        started = time.time()
        self.f.load("alpha")
        self.f.load("beta")
        self.f.wait_detectors_done(1)

        del self.f.stub_env["STUB_CRASH"]
        self.f.load("beta", session="again")
        self.f.load("alpha", session="again")
        time.sleep(0.5)
        self.assertLess(time.time() - started, 3)
        self.assertEqual(len(self.f.calls()), 1, "a live in-flight lock should block a second Detector")

        time.sleep(max(0, started + 3.5 - time.time()))
        self.f.load("alpha", session="later")
        self.f.load("beta", session="later")
        self.f.wait_state("alpha", "beta", "clash")
        self.assertEqual(len(self.f.calls()), 2)

    def test_detect_runs_synchronously_for_other_commands(self):
        alpha = self.f.personal_skill("alpha")
        beta = self.f.personal_skill("beta")
        self.f.answer("CLASH", 0.75, "r")
        p = self.f.run(["detect", "alpha", str(alpha), "beta", str(beta)])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.f.show("alpha", "beta")["state"], "clash")

        self.f.stub_env["STUB_OUT"] = "no answer"
        p = self.f.run(["detect", "alpha", str(alpha), "gamma", str(beta)])
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(len(self.f.error_lines()), 1)

    def test_error_log_drops_its_oldest_half_at_1_mb(self):
        self.f.data.mkdir()
        old = ["2026-01-01T00:00:00+00:00 old failure %06d %s\n" % (i, "x" * 60) for i in range(16000)]
        (self.f.data / "errors.log").write_text("".join(old))
        self.f.stub_env["STUB_OUT"] = "no answer"
        self.f.load("alpha")
        self.f.load("beta")
        self.f.wait(lambda: "detector alpha+beta" in self.f.error_lines()[-1], "the new error-log line")
        log = (self.f.data / "errors.log").read_bytes()
        self.assertLessEqual(len(log), 1024 * 1024)
        lines = self.f.error_lines()
        self.assertEqual(lines[:-1], [l.rstrip("\n") for l in old[8000:]])

    def test_clash_at_exactly_threshold_is_clash_and_below_it_or_no_clash_is_no_clash(self):
        cases = [("CLASH", 0.6, "clash"), ("CLASH", 0.59, "no-clash"), ("NO_CLASH", 0.95, "no-clash")]
        for i, (verdict, confidence, state) in enumerate(cases):
            a, b = "a%d" % i, "b%d" % i
            self.f.personal_skill(a)
            self.f.personal_skill(b)
            self.f.answer(verdict, confidence)
            self.f.load(a, session="s%d" % i)
            self.f.load(b, session="s%d" % i)
            rec = self.f.wait(lambda: (self.f.show(a, b) or {}).get("state") != "unseen" and self.f.show(a, b),
                              "a Verdict for %s+%s" % (a, b))
            self.assertEqual((rec["state"], rec["verdict"], rec["confidence"]), (state, verdict, confidence))


if __name__ == "__main__":
    unittest.main()
