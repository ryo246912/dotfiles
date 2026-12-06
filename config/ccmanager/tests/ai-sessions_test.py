#!/usr/bin/env python3
# Python assertions and process fixtures are clearer here than in a TOML task.
"""Regression checks for asynchronous ccmanager state hooks."""
import itertools
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "local/bin/ai-sessions"
MODULE = runpy.run_path(str(SCRIPT))
record_state = MODULE["record_state"]


class StateHooksTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.state_dir = Path(self.directory.name) / "ai-sessions"
        self.original = record_state.__globals__["STATE_DIR"]
        record_state.__globals__["STATE_DIR"] = self.state_dir
        self.addCleanup(record_state.__globals__.__setitem__, "STATE_DIR", self.original)

    def state_path(self, session):
        return MODULE["session_state_path"](session)

    def deliver(self, session, transition):
        old, new = transition
        with patch.dict(os.environ, {"CCMANAGER_SESSION_ID": session,
                                    "CCMANAGER_OLD_STATE": old, "CCMANAGER_NEW_STATE": new}):
            record_state()
        return json.loads(self.state_path(session).read_text())

    def test_cycles_in_every_delivery_order(self):
        paths = [
            ["busy", "idle", "busy", "waiting_input"],
            ["busy", "waiting_input", "busy", "idle", "busy", "waiting_input"],
            ["busy", "pending_auto_approval", "waiting_input", "busy", "idle"],
            ["busy", "idle", "busy"],
        ]
        for path in paths:
            transitions = list(zip(path, path[1:]))
            for number, order in enumerate(itertools.permutations(transitions)):
                session = f"{path}-{number}"
                for transition in order:
                    saved = self.deliver(session, transition)
                with self.subTest(path=path, order=order):
                    self.assertEqual(saved["state"], path[-1])
                    self.assertEqual(sum(saved["balances"].values()), 1)

    def test_missing_predecessor_is_unknown_until_it_arrives(self):
        self.assertEqual(self.deliver("delayed", ("idle", "waiting_input"))["state"], "unknown")
        self.assertEqual(self.deliver("delayed", ("busy", "idle"))["state"], "waiting_input")

    def test_pending_approval_renders_unknown_and_keeps_balance(self):
        self.assertEqual(self.deliver("approval", ("busy", "pending_auto_approval"))["state"], "unknown")
        self.assertEqual(self.deliver("approval", ("pending_auto_approval", "waiting_input"))["state"],
                         "waiting_input")

    def test_existing_state_is_migrated(self):
        path = self.state_path("existing")
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"state": "idle"}))
        self.assertEqual(self.deliver("existing", ("idle", "waiting_input"))["state"], "waiting_input")

    def test_concurrent_hook_processes(self):
        transitions = [("busy", "idle"), ("idle", "busy")] * 8 + [("busy", "waiting_input")]
        children = []
        try:
            for old, new in reversed(transitions):
                env = {**os.environ, "XDG_STATE_HOME": self.directory.name,
                       "CCMANAGER_SESSION_ID": "parallel", "CCMANAGER_OLD_STATE": old,
                       "CCMANAGER_NEW_STATE": new}
                children.append(subprocess.Popen(["python3", str(SCRIPT), "record-state"], env=env))
            for child in children:
                self.assertEqual(child.wait(timeout=10), 0)
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                    child.wait()
        self.assertEqual(json.loads(self.state_path("parallel").read_text())["state"], "waiting_input")

    def test_every_state_has_an_enabled_absolute_path_hook(self):
        config = json.loads((ROOT / "config/ccmanager/config.json").read_text())
        for state in MODULE["HOOK_STATES"]:
            hook = config["statusHooks"][state]
            self.assertTrue(hook["enabled"])
            self.assertTrue(hook["command"].startswith('"$HOME/.local/bin/ai-sessions" record-state'))


if __name__ == "__main__":
    unittest.main()
