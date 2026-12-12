#!/usr/bin/env python3
"""実データを使わず、取り込みと既存ファイルの保護を確認する。"""

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "claudeai-import.py"
SID = "00000000-0000-4000-8000-000000000001"
EMPTY_SID = "00000000-0000-4000-8000-000000000002"
TIMESTAMP = "2026-01-02T03:04:05Z"


class ImportTest(unittest.TestCase):
    def test_conversion_and_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cwd = root / "import"
            cwd.mkdir()
            source = root / "conversations.json"
            config = root / "config"
            message = {"sender": "human", "created_at": TIMESTAMP, "content": [
                {"type": "text", "text": "日本語の質問"},
                {"type": "image", "text": "取り込まない"},
                {"type": "text", "text": "二行目"},
            ]}
            conversation = {"uuid": SID, "name": "試験", "updated_at": TIMESTAMP,
                            "chat_messages": [message, {
                                "sender": "assistant", "created_at": TIMESTAMP,
                                "content": [{"type": "text", "text": "回答"}],
                            }]}
            empty = {**conversation, "uuid": EMPTY_SID, "chat_messages": [
                {"sender": "human", "text": "fallback は使わない", "content": []},
            ]}
            source.write_text(json.dumps([conversation, empty]), encoding="utf-8")

            def run(*args, expected=0, cwd_arg=cwd):
                result = subprocess.run(
                    [sys.executable, str(SCRIPT), str(source), str(config),
                     str(cwd_arg), *args], capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, expected, result.stderr)
                return result.stdout

            self.assertIn("converted=1 skipped=0", run("--uuid", SID))
            files = list(config.rglob("*.jsonl"))
            self.assertEqual(len(files), 1)
            output = files[0]
            self.assertEqual(output.name, SID + ".jsonl")
            self.assertEqual(output.parent.name, "".join(
                char if char.isascii() and char.isalnum() else "-" for char in str(cwd)
            ))
            original = output.read_bytes()
            lines = [json.loads(line) for line in original.decode().splitlines()]
            self.assertEqual(lines[0], {"type": "custom-title", "customTitle": "試験",
                                        "sessionId": SID})
            user, assistant = lines[1:]
            self.assertEqual(user["message"]["content"], "日本語の質問\n二行目")
            self.assertIsNone(user["parentUuid"])
            self.assertEqual(assistant["parentUuid"], user["uuid"])
            self.assertEqual(assistant["message"]["content"], [{"type": "text", "text": "回答"}])
            self.assertEqual(assistant["message"]["model"], "claude-imported")
            for line in (user, assistant):
                self.assertEqual(line["version"], "2.1.292")
                self.assertEqual(line["cwd"], str(cwd))
                self.assertEqual(line["sessionId"], SID)
                self.assertFalse(line["isSidechain"])
            self.assertEqual(output.stat().st_mtime,
                             datetime.fromisoformat(TIMESTAMP.replace("Z", "+00:00")).timestamp())
            self.assertIn("converted=0 skipped=2", run("--all"))
            self.assertEqual(output.read_bytes(), original)
            self.assertEqual(list(config.rglob("*.jsonl")), files)
            run(expected=2)
            run("--uuid", expected=2)
            run("--all", "--uuid", SID, expected=2)
            run("--uuid", EMPTY_SID, expected=0)
            run("--uuid", "bad-uuid", expected=2)
            run("--uuid", "00000000-0000-4000-8000-000000000003", expected=2)
            run("--all", expected=2, cwd_arg=root / "missing")
            source.write_text(json.dumps([{**conversation, "uuid": "../outside"}]))
            run("--all", expected=2)
            source.write_text("{}")
            run("--all", expected=2)
            source.write_text("invalid json")
            run("--all", expected=2)


if __name__ == "__main__":
    unittest.main()
