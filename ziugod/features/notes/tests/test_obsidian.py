"""The Obsidian dialect: what the editor styles, the page must render."""

import re
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from core import config
from core.markdown import plain_text, render_inline, render_markdown
from core.markdown.callouts import CALLOUT_GROUPS

from ..models import Note

EDITOR_SYNTAX = Path(settings.BASE_DIR).parent / "editor" / "src" / "syntax.js"


class HighlightAndCommentTests(SimpleTestCase):
    def test_highlight(self):
        self.assertIn(
            "<mark>hi <strong>x</strong></mark>", render_markdown("==hi **x**==")
        )

    def test_comparisons_are_not_highlights(self):
        for text in ("a == b and c == d", "if x === y", "=== title ==="):
            with self.subTest(text=text):
                self.assertNotIn("<mark>", render_markdown(text))

    def test_inline_comment_never_reaches_the_page(self):
        html = render_markdown("before %%secret **x**%% after")

        self.assertNotIn("secret", html)
        self.assertIn("before  after", html)

    def test_block_comment_across_paragraphs(self):
        html = render_markdown("a\n\n%%\nsecret\n\nmore\n%%\n\nb")

        self.assertNotIn("secret", html)
        self.assertNotIn("more", html)
        self.assertIn("<p>b</p>", html)

    def test_unclosed_comment_stays_visible(self):
        self.assertIn("rest", render_markdown("%%timeit\nrest of the note"))

    def test_code_keeps_comment_and_highlight_marks(self):
        self.assertIn("<code>%%a%% ==b==</code>", render_markdown("`%%a%% ==b==`"))


class TaskListTests(SimpleTestCase):
    def test_open_and_done(self):
        html = render_markdown("- [ ] open\n- [x] done\n- plain")

        self.assertIn('<li class="md-task">', html)
        self.assertIn('<li class="md-task md-task-done">', html)
        self.assertEqual(html.count('type="checkbox" disabled'), 2)
        self.assertEqual(html.count(" checked "), 1)
        self.assertNotIn("[ ]", html)

    def test_brackets_outside_lists_stay_text(self):
        self.assertIn("[ ] not a task", render_markdown("[ ] not a task"))


class CalloutTests(SimpleTestCase):
    def test_default_title_and_group(self):
        html = render_markdown("> [!warning]\n> body")

        self.assertIn(
            '<div class="md-callout md-callout-warning" data-callout="warning">', html
        )
        self.assertIn('<p class="md-callout-title">Warning</p>', html)
        self.assertIn("<p>body</p>", html)
        self.assertNotIn("<blockquote", html)

    def test_custom_title_with_formatting(self):
        html = render_markdown("> [!tip] Use **this**")

        self.assertIn('<p class="md-callout-title">Use <strong>this</strong></p>', html)

    def test_foldable(self):
        closed = render_markdown("> [!note]- More\n> hidden")
        opened = render_markdown("> [!note]+ More\n> shown")

        self.assertIn("<details", closed)
        self.assertNotIn(" open=", closed)
        self.assertIn('open="open"', opened)
        self.assertIn('<summary class="md-callout-title">More</summary>', closed)
        self.assertIn("</details>", closed)

    def test_nested_callouts(self):
        html = render_markdown("> [!info]\n> a\n> > [!bug]\n> > b\n\nafter")

        self.assertEqual(html.count("</div>"), 2)
        self.assertIn("md-callout-danger", html)
        self.assertIn("<p>after</p>", html)

    def test_plain_quote_is_unchanged(self):
        self.assertIn("<blockquote>", render_markdown("> quote"))

    def test_title_and_type_cannot_inject_html(self):
        html = render_markdown('> [!x" onclick="y] <script>')

        self.assertNotIn("<script", html)
        self.assertNotIn('onclick="y"', html)

    def test_editor_and_server_agree_on_callout_groups(self):
        if not EDITOR_SYNTAX.is_file():
            self.skipTest("editor sources are not shipped in this environment")
        source = EDITOR_SYNTAX.read_text(encoding="utf-8")
        block = re.search(r"CALLOUT_GROUPS = \{(.*?)\};", source, re.S).group(1)
        groups = {
            name: tuple(re.findall(r'"([a-z]+)"', body))
            for name, body in re.findall(r"(\w+): \[(.*?)\]", block, re.S)
        }

        self.assertEqual(groups, CALLOUT_GROUPS)


class CodeHighlightTests(SimpleTestCase):
    def test_known_language_gets_token_classes(self):
        html = render_markdown('```python\ndef f():\n    return "x"\n```')

        self.assertIn('<pre class="md-code" data-lang="python">', html)
        self.assertIn('<span class="k">def</span>', html)

    def test_code_is_escaped_with_and_without_colors(self):
        for language in ("html", "unknown-language", ""):
            with self.subTest(language=language):
                html = render_markdown(f"```{language}\n<script>x</script>\n```")

                self.assertNotIn("<script>", html)

    def test_language_name_cannot_break_out_of_the_attribute(self):
        self.assertNotIn("<script>", render_markdown('```python"><script>\nx\n```'))

    def test_very_long_blocks_are_left_plain(self):
        with mock.patch.object(config, "MARKDOWN_HIGHLIGHT_MAX_CHARS", 5):
            html = render_markdown("```python\ndef f(): pass\n```")

        self.assertNotIn("md-code", html)
        self.assertIn("def f(): pass", html)


class LinkTests(SimpleTestCase):
    def test_bare_urls_are_linked_with_rel(self):
        html = render_markdown("see https://example.com now")

        self.assertIn(
            '<a href="https://example.com" rel="nofollow noopener noreferrer">', html
        )

    def test_file_names_are_not_links(self):
        self.assertNotIn("<a ", render_markdown("edit manage.py and notes.md"))

    def test_heading_anchors_are_unique(self):
        html = render_markdown("## Ação rápida\n\n## Ação rápida")

        self.assertIn('id="md-ação-rápida"', html)
        self.assertIn('id="md-ação-rápida-2"', html)

    def test_wikilink_to_heading_in_the_same_note(self):
        html = render_markdown("[[#My Part]]")

        self.assertIn('<a class="md-wikilink" href="#md-my-part">My Part</a>', html)

    def test_unresolved_wikilink_is_not_a_link(self):
        html = render_markdown("[[Nowhere <b>|label]]")

        self.assertNotIn("<a ", html)
        self.assertNotIn("<b>", html)
        self.assertIn("md-wikilink-missing", html)


class WikilinkPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("w", password="x")
        cls.target = Note.objects.create(
            title="Target Note", content="t", author=cls.user
        )
        Note.objects.create(title="Other", content="o", author=cls.user)

    def note(self, title, content):
        return Note.objects.create(title=title, content=content, author=self.user)

    def get(self, note):
        return self.client.get(reverse("read_note", args=[note.pk]))

    def test_links_resolve_by_title_ignoring_case(self):
        note = self.note(
            "a", "[[Target Note]] [[target note|alias]] [[Target Note#Part]]"
        )
        url = reverse("read_note", args=[self.target.pk])

        response = self.get(note)

        self.assertContains(response, f'href="{url}">Target Note</a>')
        self.assertContains(response, f'href="{url}">alias</a>')
        self.assertContains(response, f'href="{url}#md-part">Target Note &gt; Part</a>')

    def test_alias_inside_a_table(self):
        note = self.note("t", "|a|\n|-|\n|[[Other\\|there]]|")

        self.assertContains(self.get(note), ">there</a>")

    def test_any_number_of_links_costs_one_query(self):
        plain = self.note("p", "text")
        linked = self.note("l", "[[Target Note]] [[Other]] [[Missing]] [[Other]]")

        with CaptureQueriesContext(connection) as without:
            self.get(plain)
        with CaptureQueriesContext(connection) as with_links:
            self.get(linked)

        self.assertEqual(len(with_links), len(without) + 1)


class InlineTests(SimpleTestCase):
    def test_formatting_only(self):
        self.assertEqual(
            render_inline("**b** *i* ~~s~~ ==h== `c`"),
            "<strong>b</strong> <em>i</em> <s>s</s> <mark>h</mark> <code>c</code>",
        )

    def test_blocks_links_and_html_stay_text(self):
        for text in ("# one", "- two", "> three", "--- four"):
            with self.subTest(text=text):
                self.assertNotRegex(render_inline(text), r"<(h\d|ul|li|blockquote|hr)")
        self.assertNotIn("<a ", render_inline("[a](https://x.y) https://x.y"))
        self.assertNotIn("<img", render_inline("<img src=x onerror=1>"))

    def test_never_renders_empty(self):
        self.assertEqual(render_inline("%%all%%"), "%%all%%")
        self.assertEqual(plain_text("%%all%%"), "%%all%%")

    def test_plain_text_drops_the_marks(self):
        self.assertEqual(plain_text("**b** `c` ==h== a & b"), "b c h a & b")


class ExcerptTests(TestCase):
    def test_delete_page_never_cuts_a_mark_in_half(self):
        author = get_user_model().objects.create_user("x", password="x")
        note = Note.objects.create(
            title="long", content="**" + "word " * 40 + "end**", author=author
        )
        self.client.force_login(author)

        response = self.client.get(reverse("delete_note", args=[note.pk]))

        self.assertContains(response, "<strong>word")
        self.assertContains(response, "…</strong>")
