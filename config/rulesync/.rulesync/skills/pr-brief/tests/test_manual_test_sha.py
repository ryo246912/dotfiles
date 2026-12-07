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

    def test_unusable_mismatch_notes_are_rejected(self):
        for note in ("", " \t\n", 1, True, ["理由"], {"reason": "理由"}):
            with self.subTest(note=note):
                self.assertTrue(sha_errors(brief({"head_sha": ENV_SHA, "note": note})))

    def test_unknown_sha_is_preserved(self):
        data = brief({"head_sha": "不明", "note": "デプロイ情報の取得を試みたがSHAは非公開"})
        self.assertEqual(sha_errors(data), [])
        with tempfile.TemporaryDirectory() as tmp:
            html = manual_test_section(data, Path(tmp))
        self.assertIn("不明", html)
        self.assertIn("デプロイ情報の取得を試みた", html)

    def test_deployment_change_preserves_each_observation(self):
        data = brief({"head_sha": ENV_SHA, "note": "準備後にデプロイ変更"})
        step = data["manual_test"]["steps"][0]
        step.update(head_sha=ENV_SHA, sha_note="確認時のversion API")
        data["manual_test"]["preparation"] = [
            {**step, "id": "prep-1", "head_sha": BRIEF_SHA, "sha_note": "準備時のversion API"}
        ]
        self.assertEqual(sha_errors(data), [])
        with tempfile.TemporaryDirectory() as tmp:
            html = manual_test_section(data, Path(tmp))
        prep = html.split('id="prep-1"')[1].split('</li>')[0]
        result = html.split('id="step-1"')[1].split('</li>')[0]
        self.assertIn(BRIEF_SHA, prep)
        self.assertIn("準備時のversion API", prep)
        self.assertIn(ENV_SHA, result)
        self.assertIn("確認時のversion API", result)

    def test_item_sha_requires_usable_verification_method(self):
        for sha, note in (("", "理由"), (1, "理由"), (ENV_SHA, " "), (ENV_SHA, 1)):
            with self.subTest(sha=sha, note=note):
                data = brief({"head_sha": BRIEF_SHA})
                data["manual_test"]["steps"][0].update(head_sha=sha, sha_note=note)
                self.assertTrue(sha_errors(data))

    def test_different_sha_is_shown_next_to_checked_sha(self):
        data = brief({"head_sha": ENV_SHA, "note": "環境は1コミット前"})
        with tempfile.TemporaryDirectory() as tmp:
            html = manual_test_section(data, Path(tmp))
        self.assertIn("briefのSHA <code>aaaaaaa</code> と異なる", html)


if __name__ == "__main__":
    unittest.main()
