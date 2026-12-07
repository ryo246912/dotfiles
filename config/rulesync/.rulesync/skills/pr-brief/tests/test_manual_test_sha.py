"""動作確認した環境の SHA が brief の SHA と異なるときの扱いのテスト。"""

import copy
import json
import re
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
        self.assertIn("不明（briefのSHAとの対応未確認）", html)
        self.assertNotIn("と異なる", html)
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
        prep = html.split('id="prep-1"')[1].split("</li>")[0]
        result = html.split('id="step-1"')[1].split("</li>")[0]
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

    def test_item_provenance_fields_are_a_pair(self):
        valid = {"head_sha": BRIEF_SHA, "sha_note": "version API"}
        invalid = [{"sha_note": "version API"}, {"head_sha": BRIEF_SHA}]
        for field in valid:
            for value in ("", " \t\n", None, 1, True, [], {}):
                invalid.append({**valid, field: value})
        for kind in ("preparation", "steps"):
            for fields in [{}, valid, {"head_sha": "不明", "sha_note": "API非公開"}, *invalid]:
                with self.subTest(kind=kind, fields=fields):
                    data = brief({"head_sha": BRIEF_SHA, "note": "API非公開の場合はSHA不明"})
                    item = data["manual_test"]["steps"].pop()
                    data["manual_test"][kind] = [{**item, **fields}]
                    if fields in invalid:
                        self.assertTrue(sha_errors(data))
                    else:
                        self.assertEqual(check_manual_test(data), [])

    def test_item_sha_difference_requires_execution_note_after_return_to_brief_sha(self):
        for kind in ("preparation", "steps"):
            for item_sha in (BRIEF_SHA, ENV_SHA, "不明"):
                for note in (None, "", " \t", 1, "準備中は別SHA、その後briefのSHAへ更新"):
                    with self.subTest(kind=kind, item_sha=item_sha, note=note):
                        data = brief({"head_sha": BRIEF_SHA, "note": note})
                        item = data["manual_test"]["steps"][0]
                        data["manual_test"][kind] = [
                            {
                                **item,
                                "id": "observed-1",
                                "head_sha": item_sha,
                                "sha_note": "version API",
                            }
                        ]
                        needs_note = item_sha != BRIEF_SHA
                        usable_note = isinstance(note, str) and bool(note.strip())
                        self.assertEqual(bool(sha_errors(data)), needs_note and not usable_note)

    def test_matching_sha_is_not_labeled_as_different(self):
        with tempfile.TemporaryDirectory() as tmp:
            html = manual_test_section(brief({"head_sha": BRIEF_SHA}), Path(tmp))
        self.assertIn(BRIEF_SHA, html)
        self.assertNotIn("と異なる", html)
        self.assertNotIn("対応未確認", html)

    def test_documented_step_validates_and_preserves_provenance(self):
        source = Path(__file__).resolve().parents[1] / "references" / "screenshots.md"
        sample = json.loads(re.findall(r"```json\n(.*?)\n```", source.read_text(), re.DOTALL)[0])
        original = copy.deepcopy(sample)
        for kind in ("preparation", "steps"):
            with self.subTest(kind=kind):
                data = brief({"head_sha": sample["head_sha"], "note": "環境はbriefと別SHA"})
                data["manual_test"]["steps"] = []
                data["manual_test"][kind] = [sample]
                self.assertEqual(check_manual_test(data), [])
                with tempfile.TemporaryDirectory() as tmp:
                    html = manual_test_section(data, Path(tmp))
                self.assertEqual(sample, original)
                self.assertIn(sample["head_sha"], html)
                self.assertIn(sample["sha_note"], html)

    def test_different_sha_is_shown_next_to_checked_sha(self):
        data = brief({"head_sha": ENV_SHA, "note": "環境は1コミット前"})
        with tempfile.TemporaryDirectory() as tmp:
            html = manual_test_section(data, Path(tmp))
        self.assertIn("briefのSHA <code>aaaaaaa</code> と異なる", html)


if __name__ == "__main__":
    unittest.main()
