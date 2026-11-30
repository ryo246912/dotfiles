"""レポートの文中の URL がリンクになることのテスト。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from render_brief import inline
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

    def test_picture_text_links_url(self):
        self.assertEqual(
            link_urls("出典 https://example.com/p <b>"),
            '出典 <a href="https://example.com/p">https://example.com/p</a> &lt;b&gt;',
        )


if __name__ == "__main__":
    unittest.main()
