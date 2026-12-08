#!/usr/bin/env python3
# TOML 内の複数行シェルと mise の global config 読込を検証するため、mise task から Python を呼ぶ。
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "config.toml"
TEXT = SOURCE.read_text()
CONFIG = tomllib.loads(TEXT)
MISE = shutil.which("mise")


class DoctorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="mise-doctor-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo with spaces"
        self.repo.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("MISE_", "__MISE_", "GIT_", "LEFTHOOK_", "FNOX_", "GH_", "BASH_ENV"))}
        self.env.update(
            MISE_CONFIG_DIR=str(self.root / "mise"),
            MISE_CEILING_PATHS=str(self.root),
            MISE_SYSTEM_CONFIG_FILE=str(self.root / "system.toml"),
            MISE_DATA_DIR=str(self.root / "data"),
            MISE_CACHE_DIR=str(self.root / "cache"),
            MISE_STATE_DIR=str(self.root / "state"),
            MISE_TRUSTED_CONFIG_PATHS=str(self.root),
            GIT_CONFIG_GLOBAL=str(self.root / "gitconfig"),
            GIT_CONFIG_NOSYSTEM="1",
            PATH=str(self.bin) + os.pathsep + os.environ["PATH"],
        )
        config = Path(self.env["MISE_CONFIG_DIR"]) / "config.toml"
        config.parent.mkdir()
        # Keep the actual diagnostics verbatim; installing the user's tool list is unrelated.
        config.write_text(TEXT[TEXT.index("# mise doctor project でのみ"):])
        self.run_command(["git", "init", "-q", str(self.repo)])
        self.stub("gh", "exit ${AUTH_STATUS:-0}")
        self.stub("fnox", "exit ${FNOX_STATUS:-0}")
        self.stub("lefthook", 'if [ "$1" = dump ]; then printf "%s\\n" "${HOOK_DUMP:-pre-push:}"; exit "${DUMP_STATUS:-0}"; fi\nprintf installed > "$INSTALL_MARKER"')
        self.run_command(["git", "config", "--global", "secrets.providers", "git secrets --aws-provider"])
        self.hook = self.repo / ".git/hooks/pre-push"
        self.hook.write_text("#!/bin/sh\n# lefthook\n")
        self.hook.chmod(0o755)

    def stub(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)

    def run_command(self, args):
        return subprocess.run(args, cwd=self.repo, env=self.env, text=True, capture_output=True, check=True)

    def doctor(self, failed=()):
        result = subprocess.run([MISE, "doctor", "project", "--json"], cwd=self.repo, env=self.env, text=True, capture_output=True)
        report = json.loads(result.stdout)
        self.assertFalse(report["errors"], report)
        checks = {c["name"]: c["status"] for c in report["checks"]}
        self.assertEqual(set(checks), {"lefthook", "gh-auth", "git-secrets", "fnox-bws"})
        self.assertEqual({k for k, v in checks.items() if v != "pass"}, set(failed), report)
        self.assertEqual(result.returncode, int(bool(failed)), result.stderr)

    def test_global_checks_run_in_invocation_directory(self):
        self.doctor()
        self.hook.unlink()
        self.doctor(["lefthook"])

    def test_executable_hook_required(self):
        self.hook.chmod(0o644)
        self.doctor(["lefthook"])

    def test_unrelated_hook_rejected(self):
        self.hook.write_text("#!/bin/sh\nexit 0\n")
        self.doctor(["lefthook"])

    def test_precommit_only_and_no_config_are_out_of_scope(self):
        self.hook.unlink()
        self.env["HOOK_DUMP"] = "pre-commit:"
        self.doctor()
        self.env["DUMP_STATUS"] = "1"
        self.doctor()

    def test_broken_config_and_explicit_override(self):
        self.env["DUMP_STATUS"] = "1"
        (self.repo / ".config").mkdir()
        (self.repo / ".config/lefthook.jsonc").write_text("broken")
        self.doctor(["lefthook"])
        self.env["LEFTHOOK_CONFIG"] = "custom config.toml"
        self.doctor()
        (self.repo / "custom config.toml").write_text("broken")
        self.doctor(["lefthook"])

    def test_independent_failures_all_reported(self):
        self.env.update(AUTH_STATUS="1", FNOX_STATUS="1")
        self.run_command(["git", "config", "--global", "--unset-all", "secrets.providers"])
        self.doctor(["gh-auth", "fnox-bws", "git-secrets"])
        self.run_command(["git", "config", "--global", "secrets.patterns", "test-pattern"])
        self.env.update(AUTH_STATUS="0", FNOX_STATUS="0")
        self.doctor()

    def test_postinstall_uses_dump_and_surfaces_broken_config(self):
        marker = self.root / "installed"
        self.env["INSTALL_MARKER"] = str(marker)
        hook = CONFIG["hooks"]["postinstall"]
        self.run_command(["sh", "-c", hook])
        self.assertTrue(marker.exists())
        marker.unlink()
        self.env.update(DUMP_STATUS="1", LEFTHOOK_CONFIG="custom config.toml")
        self.run_command(["sh", "-c", hook])
        self.assertFalse(marker.exists())
        (self.repo / "custom config.toml").write_text("broken")
        self.run_command(["sh", "-c", hook])
        self.assertTrue(marker.exists())


if __name__ == "__main__":
    unittest.main()
