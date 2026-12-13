"""Subprocess assertions live in Python because mise tasks cannot isolate/mock processes conveniently."""

import fcntl
import json
import os
import shutil
import subprocess
import tempfile
import time
import tomllib
import unittest
from pathlib import Path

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
            "TEST_ROOT": str(self.root),
            "MISE_STATE_DIR": str(self.root / "state"),
        }

    def stub(self, body):
        stub = self.root / "mise"
        stub.write_text("#!/usr/bin/env python3\n" + body)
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

    def test_image_selection_removes_old_optional_cache(self):
        self.stub("""import json, os, sys
from pathlib import Path
p = Path(os.environ["TEST_ROOT"])
args = sys.argv[1:]
with (p / "calls").open("a") as f:
    f.write(json.dumps(args) + "\\n")
if args[0] == "ls":
    keep = json.loads((p / "calls").read_text().splitlines()[0])[1:]
    tools = [t.removeprefix("core:") for t in keep] + ["go", "npm:pnpm"]
    print(json.dumps(dict.fromkeys(tools, [])))
""")
        self.run_task("install-image", check=True)
        calls = [json.loads(s) for s in (self.root / "calls").read_text().splitlines()]
        self.assertEqual(set(calls[0][1:]), EXPECTED)
        self.assertEqual(
            calls[2:],
            [
                ["uninstall", "--yes", "--all", "go"],
                ["uninstall", "--yes", "--all", "npm:pnpm"],
            ],
        )

    def test_failed_image_install_does_not_remove_cache(self):
        self.stub("import sys\nsys.exit(7)\n")
        self.assertEqual(self.run_task("install-image").returncode, 7)

    def wait_for(self, predicate):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.02)
        self.fail("background worker did not reach expected state")

    def test_async_detaches_locks_logs_and_retries(self):
        self.stub("""import os, signal, sys
from pathlib import Path
signal.alarm(5)
p = Path(os.environ["TEST_ROOT"])
with (p / "calls").open("a") as f:
    f.write("started\\n")
print("installer failed", flush=True)
with (p / "release").open() as f:
    f.read()
sys.exit(7)
""")
        flock = self.root / "flock"
        flock.write_text(
            f'#!/bin/bash\n{shutil.which("flock")} "$@"\nprintf "%s\\n" "$?" >> "$TEST_ROOT/flock-exits"\n'
        )
        flock.chmod(0o755)
        os.mkfifo(self.root / "release")
        self.run_task("install-async", check=True)
        self.wait_for(lambda: (self.root / "calls").exists())
        lock_path = self.root / "state/container-tools/install.lock"
        with lock_path.open() as lock, self.assertRaises(BlockingIOError):
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.run_task("install-async", check=True)
        self.wait_for(lambda: (self.root / "flock-exits").exists())
        # A FIFO keeps the first worker active until the assertion completes.
        self.assertEqual((self.root / "calls").read_text(), "started\n")
        with (self.root / "release").open("w") as release:
            release.write("finish")

        def lock_released():
            with lock_path.open() as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return True
                except BlockingIOError:
                    return False

        self.wait_for(lock_released)
        self.run_task("install-async", check=True)
        self.wait_for(lambda: (self.root / "calls").read_text().count("started") == 2)
        with (self.root / "release").open("w") as release:
            release.write("finish")
        self.wait_for(lock_released)
        self.assertIn(
            "installer failed", (lock_path.parent / "install.log").read_text()
        )


if __name__ == "__main__":
    unittest.main()
