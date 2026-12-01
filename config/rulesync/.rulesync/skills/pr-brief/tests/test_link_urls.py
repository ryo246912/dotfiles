"""レポートの文中の URL がリンクになることのテスト。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from render_brief import inline, render_hunk
from render_pictures import link_urls


class InlineUrlTest(unittest.TestCase):
    def test_bare_url_becomes_anchor_without_trailing_punctuation(self):
        out = inline("詳細は https://example.com/a?b=1&c=2 を参照。https://example.com/x.")
        self.assertIn(
            '<a href="https://example.com/a?b=1&amp;c=2">https://example.com/a?b=1&amp;c=2</a> を参照',
            out,
        )
        self.assertIn('<a href="https://example.com/x">https://example.com/x</a>.', out)

    def test_url_followed_by_japanese_or_quote_stops_there(self):
        self.assertIn(
            '<a href="https://example.com/a">https://example.com/a</a>を参照',
            inline("https://example.com/aを参照"),
        )
        self.assertIn('&quot;<a href="https://example.com/q">', inline('"https://example.com/q"'))

    def test_markdown_link_is_linked_once(self):
        out = inline("[資料](https://example.com/doc)")
        self.assertEqual(out, '<a href="https://example.com/doc">資料</a>')

    def test_url_in_code_and_other_schemes_are_not_linked(self):
        out = inline("`https://example.com/c` javascript:alert(1)")
        self.assertNotIn("<a ", out)

    def test_strong_still_works_next_to_url(self):
        out = inline("**注意** https://example.com/s")
        self.assertIn("<strong>注意</strong>", out)
        self.assertIn('<a href="https://example.com/s">', out)

    def test_strong_spanning_url(self):
        out = inline("**詳しくは https://example.com/a を見て**")
        self.assertEqual(
            out,
            '<strong>詳しくは <a href="https://example.com/a">https://example.com/a</a> を見て</strong>',
        )

    def test_strong_does_not_enter_link_markup(self):
        self.assertEqual(
            inline("[資料](https://example.com/**a**)"),
            '<a href="https://example.com/**a**">資料</a>',
        )
        self.assertEqual(
            inline("**[**資料**](https://example.com/a)**"),
            '<strong><a href="https://example.com/a">**資料**</a></strong>',
        )

    def test_balanced_parentheses_stay_in_url(self):
        wiki = "https://en.wikipedia.org/wiki/Foo_(bar)"
        self.assertIn(f'<a href="{wiki}">{wiki}</a>', inline(f"{wiki} を参照"))
        self.assertIn(f'<a href="{wiki}">Foo</a>', inline(f"[Foo]({wiki})"))
        self.assertIn(
            '<a href="https://example.com/a">https://example.com/a</a>)',
            inline("(see https://example.com/a)"),
        )
        self.assertIn('<a href="https://example.com/(x)">', link_urls("https://example.com/(x)"))
        nested = "https://example.com/a_(b_(c))"
        self.assertIn(f'<a href="{nested}">{nested}</a>)', inline(f"({nested})"))
        self.assertIn(f'<a href="{nested}">x</a>', inline(f"[x]({nested})"))
        self.assertEqual(inline("https://"), "https://")

    def test_url_with_secret_is_masked_and_not_linked(self):
        cases = {
            "https://example.com/?token=(secret) を参照": "https://example.com/?token=*** を参照",
            "https://example.com/cb?state=1&code=abc": "https://example.com/cb?state=1&amp;code=***",
            "https://u:pw@example.com/a": "https://***@example.com/a",
            "https://example.com/#access_token=abc": "https://example.com/#access_token=***",
            "[資料](https://s3.example.com/f?X-Amz-Signature=abc)": "資料 (https://s3.example.com/f?X-Amz-Signature=***)",
        }
        for text, expected in cases.items():
            with self.subTest(text):
                out = inline(text)
                self.assertNotIn("<a ", out)
                self.assertEqual(out, expected)
        self.assertEqual(
            link_urls("https://example.com/a?page=2"),
            '<a href="https://example.com/a?page=2">https://example.com/a?page=2</a>',
        )

    def test_hunk_link_encodes_path(self):
        hunk = {
            "path": "docs/a b#%.md",
            "old_path": "docs/a b#%.md",
            "status": "modified",
            "new_start": 3,
            "lines": [],
            "id": "h1",
            "header": "",
            "added": 0,
            "removed": 0,
        }
        out = render_hunk(hunk, "https://github.com/o/r/blob/abc")
        self.assertIn('href="https://github.com/o/r/blob/abc/docs/a%20b%23%25.md#L3"', out)

    def test_picture_text_links_url(self):
        self.assertEqual(
            link_urls("出典 https://example.com/p <b>"),
            '出典 <a href="https://example.com/p">https://example.com/p</a> &lt;b&gt;',
        )


if __name__ == "__main__":
    unittest.main()
