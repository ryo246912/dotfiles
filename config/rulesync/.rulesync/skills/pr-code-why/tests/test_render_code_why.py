"""render_code_why.py の検証・変異の結果の読み込み・出力先の守りのテスト。"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from render_code_why import CodeWhyError, build_page, check_out, load, nav_links, render_cards


def card(**extra):
    base = {
        "id": "c1",
        "title": "共有の Promise",
        "summary": "同時の呼び出しを 1 本にまとめる",
        "kinds": ["A"],
        "location": {"path": "a.ts", "lines": [1, 3]},
        "problem": {"premise": "2 つの 401 が同時に来る", "if_absent": "発行が 2 回走る"},
        "reasons": [
            {"id": "r1", "lines": [2, 2], "code": "count -= 1", "breaks": "止まったままになる"}
        ],
        "verdict": "best",
        "verdict_reason": "代替案はどれも劣る",
    }
    return base | extra


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "a.ts").write_text("let count = 0\ncount -= 1\n<b>\n", encoding="utf-8")
        self.work = self.root / "work"
        (self.work / "mutations").mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, cards, result=None):
        data = {
            "title": "a.ts",
            "repo_root": str(self.root),
            "target": {"kind": "path", "label": "a.ts"},
            "verify": "run",
            "cards": cards,
        }
        (self.work / "code-why.json").write_text(json.dumps(data), encoding="utf-8")
        if result:
            path = self.work / "mutations" / "c1.result.json"
            path.write_text(json.dumps(result), encoding="utf-8")

    def result(self, status, failed):
        return {
            "card": "c1",
            "command": ["tsx", "--test"],
            "baseline": {"status": "passed", "failed": 0},
            "mutants": [
                {"id": "m1", "reason": "r1", "kind": "mutation", "description": "`= 0` にする"}
                | {"status": status, "failed": failed}
            ],
        }

    def test_merges_mutation_results_into_reasons(self):
        self.write([card()], self.result("killed", 1))
        data = load(self.work)
        self.assertEqual(data["cards"][0]["reasons"][0]["mutation"]["failed"], 1)
        html = render_cards(data)
        self.assertIn("守られている", html)
        self.assertIn("失敗 1 件", html)
        self.assertIn('data-reason="cw-c1-r1"', html)
        self.assertIn("&lt;b&gt;", html)

    def test_survived_mutation_requires_survivor(self):
        self.write([card()], self.result("survived", 0))
        with self.assertRaises(CodeWhyError):
            load(self.work)
        survivor = {"verdict": "missing-test", "why": "2 回目のログアウトを試すテストが無い"}
        reasons = [card()["reasons"][0] | {"survivor": survivor}]
        self.write([card(reasons=reasons)], self.result("survived", 0))
        html = render_cards(load(self.work))
        self.assertIn("守られていない", html)
        self.assertIn("テストが足りない", html)

    def test_required_fields_per_kind_and_verdict(self):
        cases = {
            "A に reasons が無い": card(reasons=[]),
            "B に history が無い": card(kinds=["B"], cause={"category": "legacy"}),
            "improvable に diff が無い": card(verdict="improvable"),
            "needs-spec に spec_change が無い": card(verdict="needs-spec"),
            "不明な cause": card(kinds=["B"], history=[{"what": "x", "source": {"kind": "commit"}}])
            | {"cause": {"category": "other"}},
        }
        for name, bad in cases.items():
            with self.subTest(name):
                self.write([bad])
                with self.assertRaises(CodeWhyError):
                    load(self.work)

    def test_unverified_without_results(self):
        self.write([card(verify_note="テストが無い")])
        html = render_cards(load(self.work))
        self.assertIn("未検証", html)
        self.assertIn("テストが無い", html)

    def test_page_has_nav_assets_and_safe_links(self):
        history = [
            {"what": "x", "source": {"kind": "pr", "ref": "#1", "url": "javascript:alert(1)"}}
        ]
        b = card(kinds=["A", "B"], history=history, cause={"category": "patchwork", "detail": "d"})
        self.write([b])
        data = load(self.work)
        page = build_page(data, None, "2026-11-30 10:00")
        self.assertIn('href="#cw-c1"', page)
        self.assertIn("cw-card", page)
        self.assertIn("修正の上塗り", page)
        self.assertNotIn("javascript:", page)
        self.assertNotIn("{{", page)
        self.assertEqual(nav_links(data), [("cw-c1", "1. 共有の Promise（最善）")])

    def test_refuses_tracked_or_symlink_output(self):
        repo = self.root / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / "tracked.html").write_text("x", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "tracked.html"], check=True)
        (repo / "link.html").symlink_to(repo / "tracked.html")
        self.assertIsNotNone(check_out(repo / "tracked.html"))
        self.assertIsNotNone(check_out(repo / "link.html"))
        self.assertIsNone(check_out(repo / "new.html"))


if __name__ == "__main__":
    unittest.main()
