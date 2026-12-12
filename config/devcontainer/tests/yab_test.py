"""SSH が引数を再解釈しても JS と MCP の stdin を壊さないことを確認する。"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

WRAPPER = Path(__file__).resolve().parents[1] / "scripts/yab"


class YabBridgeTest(unittest.TestCase):
    def test_arguments_stdin_and_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".config/ssh").mkdir(parents=True)
            (home / ".config/ssh/config").touch()
            (home / ".local/bin").mkdir(parents=True)
            ssh = home / "ssh"
            ssh.write_text('#!/bin/bash\nexec /bin/sh -c "${@: -1}"\n')
            ssh.chmod(0o755)
            yab = home / ".local/bin/yab"
            yab.write_text(
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                "print(json.dumps([sys.argv[1:], sys.stdin.read()]))\n"
                "sys.exit(3)\n"
            )
            yab.chmod(0o755)
            args = [
                "exec",
                "",
                "return 'quoted' + \"double\";\n",
                "$(exit 99)`exit 99`",
                "a b",
                "\\",
            ]
            payload = '{"jsonrpc":"2.0","method":"initialize"}\n'
            result = subprocess.run(
                [str(WRAPPER), *args],
                input=payload,
                text=True,
                capture_output=True,
                check=False,
                env={**os.environ, "HOME": tmp, "PATH": f"{tmp}:{os.environ['PATH']}"},
            )
            self.assertEqual(result.returncode, 3, result.stderr)
            self.assertEqual(json.loads(result.stdout), [args, payload])

    def test_missing_bridge(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [str(WRAPPER), "status"],
                text=True,
                capture_output=True,
                check=False,
                env={**os.environ, "HOME": tmp},
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("enable the mac-host bridge", result.stderr)


if __name__ == "__main__":
    unittest.main()
