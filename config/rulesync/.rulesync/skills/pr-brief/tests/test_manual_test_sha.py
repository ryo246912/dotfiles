"""動作確認した環境の SHA が brief の SHA と異なるときの扱いのテスト。"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from render_brief import check_manual_test, manual_test_section

BRIEF_SHA = "a" * 40
ENV_SHA = "b" * 40


def brief(execution: dict) -> dict:
    return {
        "head_sha": BRIEF_SHA,
        "manual_test": {
            "steps": [
                {
                    "id": "step-1",
                    "title": "一覧を開く",
                    "actions": ["一覧を開く"],
                    "expected": ["一覧が表示される"],
                    "status": "PASS",
                    "actual": "一覧の表示を確認した",
                    "pending": [],
                }
            ],
            "execution": {"status": "PASS", **execution},
            "lesson_capture": {"status": "NO_CHANGE", "files": [], "note": "新規知見なし"},
        },
    }


def sha_errors(data: dict) -> list[str]:
    return [e for e in check_manual_test(data) if "SHA" in e]


class ManualTestShaTest(unittest.TestCase):
    def test_different_sha_with_note_is_accepted(self):
        data = brief({"head_sha": ENV_SHA, "note": "環境は1コミット前。差分は文言のみ"})
        self.assertEqual(sha_errors(data), [])

    def test_different_sha_without_note_is_rejected(self):
        self.assertTrue(sha_errors(brief({"head_sha": ENV_SHA})))

    def test_different_sha_is_shown_next_to_checked_sha(self):
        data = brief({"head_sha": ENV_SHA, "note": "環境は1コミット前"})
        with tempfile.TemporaryDirectory() as tmp:
            html = manual_test_section(data, Path(tmp))
        self.assertIn("briefのSHA <code>aaaaaaa</code> と異なる", html)


if __name__ == "__main__":
    unittest.main()
