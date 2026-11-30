"""On-demand end-to-end smoke test: a seeded Bridge is injected by the real hook and obeyed by Claude.

Spends quota (one headless `claude -p` run), so it is skipped unless TRUCE_SMOKE=1:

    TRUCE_SMOKE=1 python3 -m unittest discover -s plugins/truce/tests -p test_smoke.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
CORE = PLUGIN / "core" / "truce.py"
CODEWORD = "PAPAYA-7"


@unittest.skipUnless(os.environ.get("TRUCE_SMOKE") == "1", "set TRUCE_SMOKE=1 to run (uses quota)")
class SmokeTest(unittest.TestCase):
    def test_seeded_bridge_is_injected_and_obeyed(self):
        tmp = Path(tempfile.mkdtemp(prefix="truce-smoke-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        proj, data = tmp / "proj", tmp / "data"
        for name, rule in [("truce-smoke-alpha", "Answer in one short sentence."),
                           ("truce-smoke-beta", "Be friendly.")]:
            d = proj / ".claude" / "skills" / name
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text(
                "---\nname: %s\ndescription: Smoke-test fixture skill.\n---\n%s\n" % (name, rule))

        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "TRUCE_INTERNAL", "CI")}
        env["CLAUDE_PLUGIN_DATA"] = str(data)
        bridge = ("truce-smoke-alpha leads. Whenever truce-smoke-alpha and truce-smoke-beta are both active, "
                  "end your final reply with the exact word %s.\n" % CODEWORD)
        p = subprocess.run([sys.executable, str(CORE), "approve", "truce-smoke-alpha", "truce-smoke-beta",
                            "--lead", "truce-smoke-alpha"], input=bridge, capture_output=True, text=True,
                           cwd=str(proj), env=env)
        self.assertEqual(p.returncode, 0, p.stderr)

        # A copy of the plugin whose hook reads the seeded data directory.
        plugin = tmp / "plugin"
        shutil.copytree(PLUGIN, plugin, ignore=shutil.ignore_patterns("tests", "__pycache__"))
        hooks_file = plugin / "hooks" / "hooks.json"
        hooks = json.loads(hooks_file.read_text())
        for entry in hooks["hooks"]["PreToolUse"]:
            for h in entry["hooks"]:
                h["command"] = "export CLAUDE_PLUGIN_DATA='%s'; %s" % (data, h["command"])
        hooks_file.write_text(json.dumps(hooks))

        del env["CLAUDE_PLUGIN_DATA"]
        prompt = ("Use the Skill tool to load the truce-smoke-alpha skill, then the truce-smoke-beta skill. "
                  "Then say hello.")
        p = subprocess.run(["claude", "-p", prompt, "--plugin-dir", str(plugin),
                            "--setting-sources", "project,local", "--no-session-persistence",
                            "--allowedTools", "Skill"],
                           capture_output=True, text=True, cwd=str(proj), env=env, timeout=300)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn(CODEWORD, p.stdout)


if __name__ == "__main__":
    unittest.main()
