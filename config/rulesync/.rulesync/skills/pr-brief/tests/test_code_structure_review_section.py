"""pr-code-structure-review の code-structure-review.json を「コード解説」の章に入れる回帰テスト。"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from render_brief import build

CARD = {
    "id": "c1",
    "title": "共有の Promise",
    "kinds": ["A"],
    "location": {"path": "a.ts", "lines": [1, 2]},
    "explain": ["2 つの 401 が同時に来ると、発行が 2 回走る"],
    "reasons": [{"id": "r1", "lines": [2, 2], "code": "count -= 1", "why": "止まったままになる"}],
    "verdict": "best",
    "verdict_reason": "代替案はどれも劣る",
}


class CodeStructureReviewSectionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.work = Path(self.tmp.name)
        (self.work / "a.ts").write_text("let count = 0\ncount -= 1\n", encoding="utf-8")
        (self.work / "code-structure-review").mkdir()
        (self.work / "api_calls.json").write_text("[]", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, brief: dict, cards: list[dict]) -> None:
        (self.work / "brief.json").write_text(json.dumps(brief), encoding="utf-8")
        (self.work / "code-structure-review" / "code-structure-review.json").write_text(
            json.dumps(
                {
                    "title": "t",
                    "repo_root": str(self.work),
                    "target": {"kind": "pr", "label": "#1"},
                    "overview": "1 つの部品でできています。",
                    "cards": cards,
                }
            ),
            encoding="utf-8",
        )

    def test_cards_precede_focus(self):
        self.write(
            {"title": "確認", "tldr": ["概要"], "focus": [{"path": "a.ts", "why": "x"}]}, [CARD]
        )
        page, errors = build(self.work)
        self.assertEqual(errors, [])
        self.assertLess(page.index('id="code-structure-review"'), page.index('id="focus"'))
        self.assertIn('href="#csr-c1"', page)
        self.assertIn("csr-card", page)
        self.assertIn("1 つの部品でできています。", page)
        self.assertNotIn("{{extras}}", page)

    def test_invalid_cards_are_errors(self):
        self.write({"title": "確認", "tldr": ["概要"]}, [{**CARD, "verdict": "great"}])
        page, errors = build(self.work)
        self.assertEqual(page, "")
        self.assertTrue(any(error.startswith("code-structure-review/") for error in errors))

    def test_ticket_mode_skips_cards(self):
        self.write({"title": "確認", "tldr": ["概要"], "mode": "ticket"}, [CARD])
        page, errors = build(self.work)
        self.assertEqual(errors, [])
        self.assertNotIn('id="code-structure-review"', page)


if __name__ == "__main__":
    unittest.main()
