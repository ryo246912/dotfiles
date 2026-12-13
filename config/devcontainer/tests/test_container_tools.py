"""Subprocess assertions live in Python because mise tasks cannot isolate/mock processes conveniently."""

import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
from pathlib import Path

MISE_EXECUTABLE = shutil.which("mise")

TASKS = tomllib.loads(
    (Path(__file__).parents[1] / "tasks/container-tools.toml").read_text()
)
EXPECTED = {
    "aqua:anthropics/claude-code",
    "aqua:cli/cli",
    "aqua:openai/codex",
    "aqua:rtk-ai/rtk",
    "github:github/gh-stack",
    "http:claude-code-japanese-guard",
    "http:coderabbit",
    "npm:oxfmt",
    "npm:t3",
    "pipx:basic-memory",
    "github:tomasz-tomczyk/crit",
    "aqua:jqlang/jq",
    "aqua:tamasfe/taplo",
    "core:node",
    "aqua:astral-sh/uv",
    "core:python",
}


class ContainerToolsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.env = os.environ | {
            "PATH": f"{self.root}:{os.environ['PATH']}",
            "HOME": str(self.root),
            "TEST_ROOT": str(self.root),
            "MISE_STATE_DIR": str(self.root / "state"),
        }

    def stub(self, body):
        stub = self.root / "mise"
        stub.write_text(f"#!{sys.executable}\n" + body)
        stub.chmod(0o755)

    def run_task(self, name, *, check=False):
        return subprocess.run(
            ["bash", "-c", TASKS[f"container:tools:{name}"]["run"]],
            env=self.env,
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=5,
            check=check,
        )

    def test_tasks_parse_with_the_mise_template_engine(self):
        task_file = Path(__file__).parents[1] / "tasks/container-tools.toml"
        (self.root / "tasks").mkdir()
        (self.root / "tasks/container-tools.toml").write_text(
            task_file.read_text().replace('dir = "/mise"', f'dir = "{self.root}"')
        )
        (self.root / "mise.toml").write_text(
            '[task_config]\nincludes = ["tasks/*.toml"]\n'
        )
        env = {
            "PATH": os.defpath,
            "HOME": str(self.root),
            "MISE_OFFLINE": "1",
            "MISE_CONFIG_DIR": str(self.root / "config"),
            "MISE_DATA_DIR": str(self.root / "data"),
            "MISE_STATE_DIR": str(self.root / "state"),
            "MISE_CACHE_DIR": str(self.root / "cache"),
            "MISE_GLOBAL_CONFIG_FILE": str(self.root / "global.toml"),
            "MISE_SYSTEM_CONFIG_FILE": str(self.root / "system.toml"),
            "MISE_TRUSTED_CONFIG_PATHS": str(self.root),
        }
        for name in TASKS:
            with self.subTest(task=name):
                result = subprocess.run(
                    [
                        MISE_EXECUTABLE,
                        "-C",
                        str(self.root),
                        "run",
                        "--dry-run",
                        "--skip-tools",
                        name,
                    ],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def image_stub(self):
        (self.root / "configured").write_text(json.dumps(sorted(EXPECTED)))
        self.stub("""import json, os, sys
from pathlib import Path
p = Path(os.environ["TEST_ROOT"])
args = sys.argv[1:]
with (p / "calls").open("a") as f:
    f.write(json.dumps(args) + "\\n")
if args[0] == "install" and os.environ.get("FAIL_INSTALL"):
    sys.exit(7)
if args[0] == "ls":
    tools = [t.removeprefix("core:") for t in json.loads((p / "configured").read_text())]
    tools += ["go", "npm:pnpm"]
    if "--current" in args:
        disabled = {t.removeprefix("core:") for t in os.environ.get("MISE_DISABLE_TOOLS", "").split(",")}
        tools = [t for t in tools if t not in disabled]
    else:
        assert os.environ["MISE_DISABLE_TOOLS"] == ""
    for tool in tools:
        print(tool + " 1.0 fixture.toml 1.0")
""")
        # Selecting/removing tools must work even if jq itself is disabled.
        jq = self.root / "jq"
        jq.write_text("#!/bin/sh\nexit 127\n")
        jq.chmod(0o755)

    def calls(self):
        return [json.loads(s) for s in (self.root / "calls").read_text().splitlines()]

    def test_image_selection_removes_old_optional_cache(self):
        self.image_stub()
        self.run_task("install-image", check=True)
        calls = self.calls()
        self.assertEqual(set(calls[1][1:]), {t.removeprefix("core:") for t in EXPECTED})
        self.assertEqual(
            calls[3:],
            [
                ["uninstall", "--yes", "--all", "go"],
                ["uninstall", "--yes", "--all", "npm:pnpm"],
            ],
        )

    def test_disabled_tools_are_not_installed_and_are_removed_from_cache(self):
        self.image_stub()
        self.env["MISE_DISABLE_TOOLS"] = "aqua:jqlang/jq,core:python"
        self.run_task("install-image", check=True)
        calls = self.calls()
        self.assertNotIn("aqua:jqlang/jq", calls[1])
        self.assertNotIn("python", calls[1])
        self.assertIn(["uninstall", "--yes", "--all", "aqua:jqlang/jq"], calls)
        self.assertIn(["uninstall", "--yes", "--all", "python"], calls)

    def test_empty_selection_never_calls_bare_install(self):
        self.image_stub()
        self.env["MISE_DISABLE_TOOLS"] = ",".join(EXPECTED)
        self.run_task("install-image", check=True)
        self.assertFalse(any(call[0] == "install" for call in self.calls()))

    def test_failed_image_install_does_not_remove_cache(self):
        self.image_stub()
        self.env["FAIL_INSTALL"] = "1"
        self.assertEqual(self.run_task("install-image").returncode, 7)
        self.assertEqual([call[0] for call in self.calls()], ["ls", "install"])

    def test_partial_install_failure_still_configures_available_tools(self):
        self.env.update(INSTALL_LOCAL_LEFTHOOK="1", CONTAINER_WORKSPACE=str(self.root))
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.stub("""import sys
if sys.argv[1] == "install":
    sys.exit(7)
""")
        gh = self.root / "gh"
        gh.write_text('#!/bin/bash\ntouch "$TEST_ROOT/extension-configured"\n')
        gh.chmod(0o755)
        helper = self.root / ".config/devcontainer/scripts/install-local-lefthook.sh"
        helper.parent.mkdir(parents=True)
        helper.write_text('#!/bin/bash\ntouch "$TEST_ROOT/hooks-configured"\n')
        self.assertEqual(self.run_task("install").returncode, 7)
        self.assertTrue((self.root / "extension-configured").exists())
        self.assertTrue((self.root / "hooks-configured").exists())

    def test_optional_format_hooks_skip_missing_tools(self):
        hooks = json.loads(
            (
                Path(__file__).parents[3] / "config/rulesync/.rulesync/hooks.json"
            ).read_text()
        )["claudecode"]["hooks"]["postToolUse"]
        for tool in ("tsgo", "shfmt"):
            with self.subTest(tool=tool):
                command = next(
                    row["command"] for row in hooks if f"-- {tool} " in row["command"]
                )
                result = subprocess.run(
                    ["/bin/bash", "-c", command],
                    env=self.env | {"PATH": str(self.root)},
                    input='{"tool_input":{"file_path":"file.ts"}}',
                    text=True,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def wait_for(self, predicate):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.02)
        self.fail("background worker did not reach expected state")

    def test_async_detaches_locks_logs_and_retries(self):
        self.env["MISE_DISABLE_TOOLS"] = "bun"
        self.stub("""import os, signal, sys, time
from pathlib import Path
signal.alarm(5)
p = Path(os.environ["TEST_ROOT"])
with (p / "calls").open("a") as f:
    f.write("started\\n")
print("installer failed", flush=True)
print("excluded=" + os.environ["MISE_DISABLE_TOOLS"], flush=True)
while not (p / "release").exists():
    time.sleep(0.01)
sys.exit(7)
""")
        flock = self.root / "flock"
        flock.write_text(
            f'#!/bin/bash\n{shutil.which("flock")} "$@"\nprintf "%s\\n" "$?" >> "$TEST_ROOT/flock-exits"\n'
        )
        flock.chmod(0o755)
        self.run_task("install-async", check=True)
        self.wait_for(lambda: (self.root / "calls").exists())
        lock_path = self.root / "state/container-tools/install.lock"
        with lock_path.open() as lock, self.assertRaises(BlockingIOError):
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.run_task("install-async", check=True)
        self.wait_for(lambda: (self.root / "flock-exits").exists())
        # Keep the first worker active until the duplicate has exited.
        self.assertEqual((self.root / "calls").read_text(), "started\n")
        (self.root / "release").touch()

        def lock_released():
            with lock_path.open() as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return True
                except BlockingIOError:
                    return False

        self.wait_for(lock_released)
        (self.root / "release").unlink()
        self.run_task("install-async", check=True)
        self.wait_for(lambda: (self.root / "calls").read_text().count("started") == 2)
        (self.root / "release").touch()
        self.wait_for(lock_released)
        log = (lock_path.parent / "install.log").read_text()
        self.assertEqual(log.count("installer failed"), 2)
        self.assertEqual(log.count("excluded=bun"), 2)


if __name__ == "__main__":
    unittest.main()
