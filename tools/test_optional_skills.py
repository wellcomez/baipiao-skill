"""Smoke test both installer choices without changing the actual user's home."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class OptionalSkill(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.project = self.home / "project"
        self.project.mkdir()
        (self.home / ".codex").mkdir()
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                        IAM_HOME=str(self.home / ".iam"))

    def invoke(self, name, *args):
        result = subprocess.run([sys.executable, ROOT / "tools" / (name + ".py"), *args, "--json"],
                                env=self.env, capture_output=True, text=True, cwd=self.project)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_off(self):
        self.invoke("install", "--host", "codex")
        self.assertFalse((self.home / ".iam/protocol/agent-comm").exists())
        self.assertFalse((self.home / ".agent-comm").exists())
        self.invoke("deploy", "--only", "claude", "--no-verify")
        self.assertNotIn("agent-comm", (self.project / "AGENTS.md").read_text())

    @unittest.skipUnless((ROOT / "agent-comm/tools/install.py").exists(), "initialize submodule")
    def test_on(self):
        args = ["--host", "codex", "--with-agent-comm"]
        self.invoke("install", *args, "--dry-run")
        self.assertFalse((self.home / ".agent-comm").exists())
        self.invoke("install", *args)
        for name in ("iam", "agent-comm"):
            self.assertTrue((self.home / ".codex/skills" / name / "SKILL.md").exists())
        opts = ["--only", "claude", "--no-verify", "--with-agent-comm"]
        self.invoke("deploy", *opts)
        self.invoke("deploy", *opts)
        rules = (self.project / "AGENTS.md").read_text()
        for marker in ("iam:deploy:begin", "agent-comm:begin"):
            self.assertEqual(rules.count(marker), 1)
        self.assertFalse((self.project / ".codex").exists())
        self.assertFalse((self.project / ".iamdb").exists())


if __name__ == "__main__":
    unittest.main()
