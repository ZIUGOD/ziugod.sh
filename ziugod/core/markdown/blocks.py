"""Block-level Obsidian behaviour: %% comments, task lists, callouts, headings."""

import re

from markdown_it import MarkdownIt
from markdown_it.rules_block import StateBlock
from markdown_it.rules_core import StateCore
from markdown_it.token import Token

from .callouts import callout_group
from .inline import wikilink_label
from .limits import lines_ahead
from .slugs import heading_slug

TASK = re.compile(r"\[([ xX])\](?:\s+|$)")
# "[!type]+ optional title" on the first line of a quote.
CALLOUT = re.compile(r"\[!([A-Za-z][\w-]*)\]([+-])?[ \t]*([^\n]*)(?:\n|$)")


# --- %% block comments -------------------------------------------------------


def _line(state: StateBlock, number: int) -> str:
    return state.src[state.bMarks[number] + state.tShift[number] : state.eMarks[number]]


def _comment_block(state: StateBlock, start: int, end: int, silent: bool) -> bool:
    """A line opening "%%" hides everything up to the line that closes it.

    Without a closing line it is ordinary text, so one stray "%%" never makes
    the rest of a note disappear.
    """
    if state.is_code_block(start):
        return False
    first = _line(state, start)
    if not first.startswith("%%") or "%%" in first[2:]:
        return False
    for number in lines_ahead(state, start, end):
        if state.sCount[number] < state.blkIndent:
            break
        if _line(state, number).rstrip().endswith("%%"):
            if not silent:
                state.line = number + 1
            return True
    return False


# --- Task lists --------------------------------------------------------------


def _mark_tasks(state: StateCore) -> None:
    """Take "[ ] " off list items (before inline parsing sees the brackets)."""
    tokens = state.tokens
    for index in range(2, len(tokens)):
        token = tokens[index]
        if (
            token.type != "inline"
            or tokens[index - 1].type != "paragraph_open"
            or tokens[index - 2].type != "list_item_open"
        ):
            continue
        match = TASK.match(token.content)
        if not match:
            continue
        done = match.group(1) != " "
        tokens[index - 2].attrJoin(
            "class", "md-task md-task-done" if done else "md-task"
        )
        token.content = token.content[match.end() :]
        token.meta = {**token.meta, "task_done": done}


def _add_checkboxes(state: StateCore) -> None:
    for token in state.tokens:
        if token.type == "inline" and "task_done" in token.meta:
            box = Token("task_checkbox", "input", 0)
            box.meta = {"done": token.meta["task_done"]}
            token.children.insert(0, box)


def _render_checkbox(self, tokens, idx, options, env) -> str:
    done = tokens[idx].meta["done"]
    checked = " checked" if done else ""
    label = "Done task" if done else "Open task"
    return f'<input class="md-checkbox" type="checkbox" disabled{checked} aria-label="{label}" /> '


# --- Callouts ----------------------------------------------------------------


def _closing(tokens: list[Token], opening: int) -> int:
    depth = 0
    for index in range(opening, len(tokens)):
        if tokens[index].type == "blockquote_open":
            depth += 1
        elif tokens[index].type == "blockquote_close":
            depth -= 1
            if depth == 0:
                return index
    raise ValueError("unbalanced blockquote")


def _title_tokens(title: str, foldable: bool, level: int) -> list[Token]:
    kind, tag = ("callout_summary", "summary") if foldable else ("paragraph", "p")
    opening = Token(f"{kind}_open", tag, 1, block=True, level=level)
    opening.attrSet("class", "md-callout-title")
    inline = Token("inline", "", 0, block=True, level=level + 1)
    inline.content = title
    inline.children = []
    closing = Token(f"{kind}_close", tag, -1, block=True, level=level)
    return [opening, inline, closing]


def _callouts(state: StateCore) -> None:
    """Turn "> [!type] title" quotes into callout boxes ("+"/"-" make them fold)."""
    tokens = state.tokens
    index = 0
    while index + 2 < len(tokens):
        quote, body = tokens[index], tokens[index + 2]
        if (
            quote.type != "blockquote_open"
            or tokens[index + 1].type != "paragraph_open"
        ):
            index += 1
            continue
        match = CALLOUT.match(body.content)
        if not match:
            index += 1
            continue

        kind = match.group(1).lower()
        fold = match.group(2)
        title = match.group(3).strip() or kind.capitalize()

        close = tokens[_closing(tokens, index)]
        quote.tag = close.tag = "details" if fold else "div"
        quote.attrSet("class", f"md-callout md-callout-{callout_group(kind)}")
        quote.attrSet("data-callout", kind)
        if fold == "+":
            quote.attrSet("open", "open")

        rest = body.content[match.end() :]
        if rest:
            body.content = rest
        else:
            del tokens[index + 1 : index + 4]
        tokens[index + 1 : index + 1] = _title_tokens(
            title, bool(fold), quote.level + 1
        )
        index += 4


# --- Headings ----------------------------------------------------------------


def _plain(children: list[Token]) -> str:
    parts = []
    for child in children:
        if child.type in ("text", "code_inline", "tag"):
            parts.append(child.content)
        elif child.type == "wikilink":
            parts.append(wikilink_label(child.meta))
    return "".join(parts)


def _headings(state: StateCore) -> None:
    """Demote headings one level and give each an anchor.

    The note page already has an <h1> (the note title): "#" becomes <h2>, and so
    on, capped at <h6>. The original level stays in a class so the stylesheet
    can keep the "#" look.
    """
    used: dict[str, int] = {}
    for index, token in enumerate(state.tokens):
        if token.type not in ("heading_open", "heading_close"):
            continue
        level = int(token.tag[1])
        token.tag = f"h{min(level + 1, 6)}"
        if token.type == "heading_close":
            continue
        token.attrSet("class", f"md-h{level}")
        slug = heading_slug(_plain(state.tokens[index + 1].children or []))
        if slug:
            used[slug] = used.get(slug, 0) + 1
            token.attrSet("id", slug if used[slug] == 1 else f"{slug}-{used[slug]}")


# --- Plugin ------------------------------------------------------------------


def obsidian_blocks(md: MarkdownIt) -> None:
    md.block.ruler.before(
        "fence",
        "comment_block",
        _comment_block,
        {"alt": ["paragraph", "blockquote", "list"]},
    )
    md.core.ruler.after("block", "callouts", _callouts)
    md.core.ruler.after("callouts", "tasks", _mark_tasks)
    md.core.ruler.push("checkboxes", _add_checkboxes)
    md.core.ruler.push("headings", _headings)
    md.add_render_rule("task_checkbox", _render_checkbox)
