#!/usr/bin/env python3
"""mise taskのPython本文をdisposable HOMEで実行する回帰試験。

一時HOMEの構成・symlink差し替え・成果物検査はmiseのshell taskでは煩雑になるため、
テスト本体をPythonに置き、mise run test:apm-sync-commandsから呼ぶ。
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest

TASK = Path(__file__).resolve().parents[1] / "tasks/dev.toml"
CODE = tomllib.loads(TASK.read_text())["apm:sync-commands"]["run"].split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        modules = self.home / ".apm/apm_modules/classmethod/tsumiki"
        (modules / "commands").mkdir(parents=True)
        (modules / "commands/test.md").write_text("command\n")
        (modules / "skills/example").mkdir(parents=True)
        (modules / "skills/example/SKILL.md").write_text("skill\n")
        self.skills = self.home / ".claude/skills"
        self.skills.parent.mkdir()
        self.state = self.home / ".local/state/apm-command-sync/generated-paths.json"

    def run_sync(self, *, removed=False, ok=True, code=CODE):
        if removed:
            code = code.replace('{"module_path": "classmethod/tsumiki/skills", "directory": ".claude/skills"},', '')
        result = subprocess.run([sys.executable, "-c", code], env={**os.environ, "HOME": str(self.home)}, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result

    def test_normal_and_removed_source(self):
        self.run_sync()
        (self.skills / "personal").mkdir()
        self.run_sync()
        self.run_sync(removed=True)
        self.assertFalse((self.skills / "example").exists())
        self.assertTrue((self.skills / "personal").is_dir())

    def test_stable_external_symlink(self):
        external = self.root / "external"
        external.mkdir()
        self.skills.symlink_to(external, target_is_directory=True)
        self.run_sync()
        self.run_sync()
        self.run_sync(removed=True)
        self.assertFalse((external / "example").exists())

    def test_retargeted_symlink_preserves_both_targets_and_state(self):
        self.run_sync()
        command_output = self.home / ".claude/commands/tsumiki-test.md"
        command_output.parent.mkdir(parents=True)
        command_output.write_text("previous command\n")
        original_state = self.state.read_bytes()
        self.skills.rename(self.root / "original")
        external = self.root / "unrelated"
        (external / "example").mkdir(parents=True)
        marker = external / "example/personal.txt"
        marker.write_text("keep")
        self.skills.symlink_to(external, target_is_directory=True)
        result = self.run_sync(removed=True, ok=False)
        self.assertIn("Managed root changed", result.stderr)
        self.assertEqual(marker.read_text(), "keep")
        self.assertTrue((self.root / "original/example/SKILL.md").exists())
        self.assertEqual(self.state.read_bytes(), original_state)
        # 検証中に先行するcommand成果物も消していない。
        self.assertEqual(command_output.read_text(), "previous command\n")
        self.assertTrue((self.home / ".config/rulesync/.rulesync/commands/tsumiki-test.md").exists())

    def test_legacy_plain_state_migrates(self):
        self.run_sync()
        self.state.write_text(json.dumps(json.loads(self.state.read_text())["paths"]))
        self.run_sync()
        self.assertIn("resolved_roots", json.loads(self.state.read_text()))

    def test_legacy_symlink_requires_explicit_migration(self):
        external = self.root / "external"
        external.mkdir()
        self.skills.symlink_to(external, target_is_directory=True)
        self.run_sync()
        self.state.write_text(json.dumps(json.loads(self.state.read_text())["paths"]))
        result = self.run_sync(removed=True, ok=False)
        self.assertIn("legacy symlink is unverified", result.stderr)
        self.assertTrue((external / "example/SKILL.md").exists())

    def test_leaf_symlink_is_still_rejected(self):
        self.skills.mkdir()
        external = self.root / "external"
        external.mkdir()
        (self.skills / "example").symlink_to(external, target_is_directory=True)
        self.run_sync(ok=False)
        self.assertFalse((external / "SKILL.md").exists())


if __name__ == "__main__":
    unittest.main()
