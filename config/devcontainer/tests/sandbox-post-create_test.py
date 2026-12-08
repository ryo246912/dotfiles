#!/usr/bin/env python3
# 一時 HOME と sbx の代役を使う回帰検証は Python で記述し、mise task から呼び出す。
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
POST_CREATE = (ROOT / "config/devcontainer/scripts/sandbox-post-create.sh").read_text()
AGENT = (ROOT / "local/bin/sbx-agent").read_text()
FUNCTIONS = POST_CREATE[:POST_CREATE.index('# バックグラウンド worker')]
RUN_POST_CREATE = AGENT[AGENT.index('run_post_create() {'):AGENT.index('# 作成したときの呼び出し')]


class SandboxPostCreateTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="sbx init '")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.env = {**os.environ, "HOME": str(self.home)}

    def bash(self, script):
        return subprocess.run(["bash", "-c", script], env=self.env, text=True, capture_output=True)

    def run_post_create(self, host, image, bridge="false"):
        self.env.update(HOST_SCRIPT=str(host), IMAGE_SCRIPT=str(image), HOST_BRIDGE=bridge)
        return self.bash(RUN_POST_CREATE + '''
log_info() { :; }
log_warn() { printf '%s\\n' "$1" >&2; }
sbx() {
    shift
    while [ "$1" = --env ]; do export "$2"; shift 2; done
    shift
    "$@"
}
sandbox_host_port() { printf '%s' "$1"; }
CRIT_SANDBOX_PORT=7842
TSUZURI_SANDBOX_PORT=8770
SANDBOX_NAME=test
SANDBOX_POST_CREATE=$IMAGE_SCRIPT
dotfiles_repo=$HOST_SCRIPT
run_post_create
''')

    def test_shared_script_precedes_old_image_and_preserves_path(self):
        host = self.home / "dotfiles ' $(touch injected)"
        shared = host / "config/devcontainer/scripts/sandbox-post-create.sh"
        shared.parent.mkdir(parents=True)
        shared.write_text('printf "shared\\n"\n')
        image = self.home / "old-image.sh"
        image.write_text('#!/bin/bash\nprintf "old\\n"\n')
        image.chmod(0o700)
        result = self.run_post_create(host, image)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "shared\n")
        self.assertFalse((ROOT / "injected").exists())

    def test_shared_script_receives_both_dedicated_host_ports(self):
        host = self.home / "dotfiles"
        shared = host / "config/devcontainer/scripts/sandbox-post-create.sh"
        shared.parent.mkdir(parents=True)
        shared.write_text('printf "%s %s" "$SBX_CRIT_HOST_PORT" "$SBX_TSUZURI_HOST_PORT"')
        result = self.run_post_create(host, self.home / "missing-image", bridge="true")
        self.assertEqual(result.stdout, "7842 8770")

    def test_missing_share_falls_back_to_image_with_warning(self):
        image = self.home / "old-image.sh"
        image.write_text('#!/bin/bash\nprintf "old\\n"\n')
        image.chmod(0o700)
        result = self.run_post_create(self.home / "missing", image)
        self.assertEqual(result.stdout, "old\n")
        self.assertIn("image 内のコピー", result.stderr)

    def test_missing_image_reports_recovery(self):
        result = self.run_post_create(self.home / "missing", self.home / "missing-image")
        self.assertIn("mise run sandbox:build-template", result.stderr)

    def require_sudo(self):
        if subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode:
            self.skipTest("passwordless sudo required")

    def root_config(self):
        config = self.home / ".config"
        config.mkdir()
        subprocess.run(["sudo", "-n", "chown", "0:0", str(config)], check=True)
        self.addCleanup(subprocess.run, ["sudo", "-n", "chown", "-h", f"{os.getuid()}:{os.getgid()}", str(config)], check=True)
        return config

    def test_repairs_root_owned_config_and_creates_ssh_config_idempotently(self):
        self.require_sudo()
        config = self.root_config()
        key = self.home / "key"
        key.write_text("fixture\n")
        self.env["SBX_HOST_SSH_KEY"] = str(key)
        result = self.bash(FUNCTIONS + '\nfix_config_dir_owner && setup_ssh_config && setup_ssh_config')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(config.stat().st_uid, os.getuid())
        text = (config / "ssh/config").read_text()
        self.assertEqual(text.count("Host mac-host\n"), 1)

    def test_symlink_swapped_after_check_does_not_change_target_owner(self):
        self.require_sudo()
        config = self.root_config()
        target = self.home / "target"
        target.touch()
        subprocess.run(["sudo", "-n", "chown", "0:0", str(target)], check=True)
        self.addCleanup(subprocess.run, ["sudo", "-n", "chown", f"{os.getuid()}:{os.getgid()}", str(target)], check=True)
        result = self.bash(FUNCTIONS + '''
sudo() {
    if [ "${2:-}" = chown ]; then
        rmdir "$HOME/.config" || return
        ln -s "$HOME/target" "$HOME/.config" || return
    fi
    command sudo "$@"
}
fix_config_dir_owner
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(config.is_symlink())
        self.assertEqual(target.stat().st_uid, 0)


if __name__ == "__main__":
    unittest.main()
