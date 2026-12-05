"""HTML tags, <details>, images, footnotes, definition lists and math."""

import re
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase

from core import config
from core.markdown import plain_text, render_inline, render_markdown
from core.markdown.extras import HTML_TAGS
from core.markdown.renderer import _build_block_renderer


class HtmlTagTests(SimpleTestCase):
    def test_bare_tags_are_rendered_with_markdown_inside(self):
        for tag in HTML_TAGS:
            with self.subTest(tag=tag):
                self.assertIn(
                    f"<{tag}><strong>x</strong></{tag}>",
                    render_markdown(f"<{tag}>**x**</{tag}>"),
                )
        self.assertIn("a<br />", render_markdown("a<br>b"))

    def test_attributes_unknown_and_unclosed_tags_stay_text(self):
        for source in (
            '<u onclick="alert(1)">x</u>',
            "<mark style=x>x</mark>",
            "<span>x</span>",
            "<u>never closed",
            "</u> stray",
        ):
            with self.subTest(source=source):
                html = render_markdown(source)

                self.assertNotRegex(html, r"<(u|mark|span)[ >]")
                self.assertIn("&lt;", html)

    def test_titles_accept_tags_and_plain_titles_drop_them(self):
        self.assertEqual(render_inline("<u>a</u> b"), "<u>a</u> b")
        self.assertEqual(plain_text("<u>a</u> b"), "a b")

    def test_editor_knows_the_same_tags(self):
        source = Path(settings.BASE_DIR).parent / "editor" / "src" / "syntax.js"
        block = re.search(r"HTML_TAGS = \[(.*?)\];", source.read_text(), re.S)

        self.assertEqual(tuple(re.findall(r'"(\w+)"', block.group(1))), HTML_TAGS)


class DetailsTests(SimpleTestCase):
    def test_details_with_summary_and_markdown(self):
        html = render_markdown(
            "<details>\n<summary>More</summary>\n\n- **in**\n\n</details>\n\nout"
        )

        self.assertRegex(
            html, r'<details class="md-details">\s*<summary>More</summary>'
        )
        self.assertIn("<strong>in</strong>", html)
        self.assertLess(html.index("</details>"), html.index("out"))

    def test_open_attribute_and_summary_on_the_same_line(self):
        html = render_markdown("<details open><summary>S</summary>\nx\n</details>")

        self.assertIn('open="open"', html)
        self.assertIn("<summary>S</summary>", html)

    def test_closing_tag_inside_code_does_not_close(self):
        html = render_markdown("<details>\n\n```\n</details>\n```\n\n</details>")

        self.assertEqual(html.count("</details>"), 1)
        self.assertIn("&lt;/details&gt;", html)

    def test_unclosed_or_with_attributes_stays_text(self):
        for source in ("<details>\nx", "<details onclick=x>\ny\n</details>"):
            with self.subTest(source=source):
                self.assertNotIn("<details", render_markdown(source))


class ImageTests(SimpleTestCase):
    def test_obsidian_size(self):
        html = render_markdown("![logo|120x40](https://example.com/a.png)")

        self.assertIn('alt="logo" width="120" height="40"', html)

    def test_attributes_cannot_be_injected(self):
        html = render_markdown('![a" onerror="x](https://example.com/a.png)')

        self.assertNotIn('onerror="', html)

    def test_can_be_turned_off(self):
        with mock.patch.object(config, "MARKDOWN_IMAGES", False):
            html = _build_block_renderer().render("![a](https://example.com/a.png)")

        self.assertNotIn("<img", html)
        self.assertIn('<a href="https://example.com/a.png"', html)


class FootnoteDefinitionListAndMathTests(SimpleTestCase):
    def test_footnotes(self):
        html = render_markdown("text[^a]\n\n[^a]: The **note**.")

        self.assertIn('class="footnote-ref"', html)
        self.assertIn("<strong>note</strong>", html)
        self.assertNotIn("[^a]", html)

    def test_definition_list(self):
        html = render_markdown("Term\n: Meaning")

        self.assertIn("<dt>Term</dt>", html)
        self.assertIn("<dd>Meaning</dd>", html)

    def test_inline_and_block_math_keep_the_tex(self):
        html = render_markdown("so $a_1 * b_2$ and\n\n$$\n\\frac{1}{2}\n$$")

        self.assertIn('<span class="md-math">a_1 * b_2</span>', html)
        self.assertIn('<div class="md-math md-math-block">\\frac{1}{2}</div>', html)

    def test_math_is_escaped(self):
        for source in ("$<script>x</script>$", "$$\n<img src=x>\n$$"):
            with self.subTest(source=source):
                html = render_markdown(source)

                self.assertNotRegex(html, r"<(script|img)")

    def test_money_is_not_math(self):
        self.assertNotIn("md-math", render_markdown("pay $5 and $10 today"))
