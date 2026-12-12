"""Exercise NUL path input through the CLI and the lesson glob filter."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import lessonlib as L
import lessons_query


class QueryPathsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.object(L, "LESSONS_DIR", self.root))
        self.enterContext(patch.object(L, "scope_keys", return_value=["global"]))
        for name, glob in (("python", "src/**/*.py"), ("option", "--index")):
            L.write(
                self.root / f"lessons/received/global/{name}.md",
                {
                    "title": name,
                    "type": "lesson",
                    "status": "active",
                    "source": "received",
                    "scope_key": "global",
                    "globs": [glob],
                },
                "\n## Rule\nパスを保つ。\n",
            )

    def query(self, data, *args):
        output = io.StringIO()
        with (
            patch.object(sys, "argv", ["lessons_query.py", "--paths0", *args]),
            patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(data))),
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(lessons_query.main(), 0)
        return {item["title"] for item in json.loads(output.getvalue())}

    def test_whitespace_and_option_like_paths_survive_filtering(self):
        self.assertEqual(self.query(b"src/a b\nc/file.py\0"), {"python"})
        self.assertEqual(self.query(b"--index\0"), {"option"})
        self.assertEqual(self.query(b"src/a\nb/file.txt\0"), set())
        self.assertFalse(L.matches(["src/*.py"], ["src/a\nb/file.py"]))

    def test_empty_entries_equal_no_path_filter(self):
        self.assertEqual(self.query(b""), {"python", "option"})
        self.assertEqual(self.query(b"\0\0"), self.query(b""))

    def test_unterminated_input_and_conflicting_options_are_rejected(self):
        for data, args in ((b"src/file.py", ()), (b"", ("--paths", "src/file.py"))):
            with self.subTest(data=data, args=args), self.assertRaises(SystemExit) as raised:
                self.query(data, *args)
            self.assertEqual(raised.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
