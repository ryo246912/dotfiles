"""render_code_structure_review.py の検証・変異の結果の読み込み・出力先の守りのテスト。"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from render_code_structure_review import (
    CodeStructureReviewError,
    build_page,
    check_out,
    inline,
    load,
    nav_links,
    read_code,
    render_cards,
    source_html,
)


def card(**extra):
    base = {
        "id": "c1",
        "title": "`share`: 共有の Promise",
        "kinds": ["A"],
        "location": {"path": "a.ts", "lines": [1, 3]},
        "explain": ["2 つの 401 が同時に来る", "- 発行が 2 回走る"],
        "reasons": [
            {"id": "r1", "lines": [2, 2], "code": "count -= 1", "why": "止まったままになる"}
        ],
        "verdict": "best",
        "verdict_reason": "代替案はどれも劣る",
    }
    return base | extra


class RenderTest(unittest.TestCase):
    def test_source_link_encodes_path(self):
        out = source_html(
            {"repo": "o/r", "sha": "abc"},
            {"kind": "file", "path": "docs/a b%#?.md", "lines": [3, 4]},
        )
        self.assertIn('href="https://github.com/o/r/blob/abc/docs/a%20b%25%23%3F.md#L3-L4"', out)

    def test_inline_links_bare_and_markdown_urls(self):
        out = inline(
            "経緯は https://example.com/pr/1 と [Issue](https://example.com/i/2)。`https://x.test`"
        )
        self.assertIn('<a href="https://example.com/pr/1">https://example.com/pr/1</a> と', out)
        self.assertIn('<a href="https://example.com/i/2">Issue</a>。', out)
        self.assertIn("<code>https://x.test</code>", out)
        wiki = "https://en.wikipedia.org/wiki/Foo_(bar)"
        self.assertIn(f'<a href="{wiki}">{wiki}</a>）', inline(f"（{wiki}）"))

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
            "overview": "このファイルは 1 つの部品でできています。",
            "cards": cards,
        }
        (self.work / "code-structure-review.json").write_text(json.dumps(data), encoding="utf-8")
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
        self.assertIn('data-reason="csr-c1-r1"', html)
        self.assertIn("&lt;b&gt;", html)
        self.assertIn('<tr id="csr-c1-r1">', html)

    def test_code_stays_visible_and_only_explanation_folds(self):
        self.write([card(notes=[{"line": 2, "text": "ここで減らす"}])])
        html = render_cards(load(self.work))
        explain = html.index('<details class="csr-explain">')
        self.assertLess(html.index('<div class="csr-code">'), explain)
        self.assertIn("// ここで減らす", html)
        self.assertLess(explain, html.index("<ul><li>発行が 2 回走る</li></ul>"))

    def test_parts_premise_timeline_and_flow(self):
        part = {
            "title": "`count`: 件数で持つ",
            "code": [[1, 1], [3, 3]],
            "timeline": {"steps": ["ログアウトする", "← 残る"]},
            "reasons": [{"id": "r2", "lines": [3, 3], "code": "<b>", "why": "x"}],
        }
        self.write([card(parts=[part])])
        data = json.loads((self.work / "code-structure-review.json").read_text(encoding="utf-8"))
        data["premise"] = {"title": "なぜ要るか", "points": ["Cookie が消える"]}
        data["flow"] = {"title": "全体の流れ", "tree": "a\n└─ b", "notes": ["分ける理由"]}
        (self.work / "code-structure-review.json").write_text(json.dumps(data), encoding="utf-8")
        data = load(self.work)
        html = render_cards(data)
        self.assertIn("1-a. <code>count</code>: 件数で持つ", html)
        self.assertIn("csr-gap", html)
        self.assertIn("①</span>ログアウトする", html)
        self.assertIn("前提: なぜ要るか", html)
        self.assertIn('<pre class="csr-tree">a\n└─ b</pre>', html)
        self.assertEqual(
            [anchor for anchor, _ in nav_links(data)], ["csr-premise", "csr-c1", "csr-flow"]
        )

    def test_reason_ids_are_unique_across_parts(self):
        part = {"title": "p", "reasons": [card()["reasons"][0]]}
        self.write([card(parts=[part])])
        with self.assertRaises(CodeStructureReviewError):
            load(self.work)

    def test_cause_and_survivor_are_checked_whenever_present(self):
        for extra in (
            {"cause": {"category": "?"}},
            {"reasons": [card()["reasons"][0] | {"survivor": {"verdict": "?", "why": "x"}}]},
        ):
            self.write([card(**extra)])
            with self.assertRaises(CodeStructureReviewError):
                load(self.work)

    def test_each_part_requires_code(self):
        part = {"title": "p", "reasons": [{"id": "r2", "lines": [3, 3], "why": "x"}]}
        self.write([card(parts=[part])])
        with self.assertRaisesRegex(CodeStructureReviewError, "code"):
            load(self.work)

    def test_survived_mutation_requires_survivor(self):
        self.write([card()], self.result("survived", 0))
        with self.assertRaises(CodeStructureReviewError):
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
            "history に what が無い": card(
                kinds=["B"],
                history=[{"source": {"kind": "commit"}}],
                cause={"category": "legacy"},
            ),
            "不明な cause": card(kinds=["B"], history=[{"what": "x", "source": {"kind": "commit"}}])
            | {"cause": {"category": "other"}},
        }
        for name, bad in cases.items():
            with self.subTest(name):
                self.write([bad])
                with self.assertRaises(CodeStructureReviewError):
                    load(self.work)

    def test_timeout_is_not_guarded(self):
        self.write([card()], self.result("timeout", None))
        html = render_cards(load(self.work))
        self.assertIn('<span class="csr-guard csr-unverified">未検証</span>', html)
        self.assertNotIn("csr-guarded", html)

    def test_malformed_json_is_a_decode_error(self):
        (self.work / "code-structure-review.json").write_text("{", encoding="utf-8")
        with self.assertRaises(json.JSONDecodeError):
            load(self.work)

    def test_malformed_cards_are_validation_errors(self):
        self.write(["not a card"])
        with self.assertRaises(CodeStructureReviewError):
            load(self.work)
        self.write([card(location={"path": "../secret", "lines": [1, 1]})])
        with self.assertRaises(CodeStructureReviewError):
            load(self.work)

    def test_reads_code_only_inside_repo_and_at_the_sha(self):
        (self.root / "outside.txt").write_text("secret", encoding="utf-8")
        repo = self.root / "repo"
        repo.mkdir()
        (repo / "link.txt").symlink_to(self.root / "outside.txt")
        (repo / "a.ts").write_text("worktree", encoding="utf-8")
        self.assertIsNone(read_code({"repo_root": str(repo)}, "link.txt", None))
        self.assertEqual(read_code({"repo_root": str(repo)}, "a.ts", None), ["worktree"])
        self.assertIsNone(read_code({"repo_root": str(repo), "sha": "0" * 40}, "a.ts", None))

    def test_reads_code_at_the_sha_not_the_worktree(self):
        repo = self.root / "repo"
        repo.mkdir()
        (repo / "a.ts").write_text("committed\n", encoding="utf-8")
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.test"]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run([*git, "add", "a.ts"], check=True)
        subprocess.run([*git, "-c", "commit.gpgsign=false", "commit", "-qm", "a"], check=True)
        sha = subprocess.run(
            [*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        (repo / "a.ts").write_text("worktree\n", encoding="utf-8")
        self.assertEqual(
            read_code({"repo_root": str(repo), "sha": sha}, "a.ts", None), ["committed"]
        )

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
        self.assertIn('href="#csr-c1"', page)
        self.assertIn("csr-explain", page)
        self.assertIn("修正の上塗り", page)
        self.assertNotIn("javascript:", page)
        self.assertNotIn("{{", page)
        self.assertEqual(nav_links(data), [("csr-c1", "1. share: 共有の Promise（最善）")])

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

    def test_refuses_output_under_symlinked_directory(self):
        (self.root / "elsewhere").mkdir()
        (self.root / "plan").symlink_to(self.root / "elsewhere")
        cwd = Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, cwd)
        self.assertIsNotNone(check_out(Path("plan/out.html")))
        self.assertIsNone(check_out(Path("work/out.html")))


if __name__ == "__main__":
    unittest.main()
