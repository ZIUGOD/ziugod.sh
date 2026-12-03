# Roadmap

## Markdown support for notes

Status: planned, not started.

### Decisions

- **Library:** `markdown-it-py` (CommonMark). Raw HTML is disabled (`html=False`) and `javascript:` / `data:` links are blocked, because any signed-in user writes notes that everyone reads.
- **Storage:** `Note.content` keeps the raw text. No migration, no data loss. Rendering happens on read through a `|markdown` template filter.
- **Old notes:** they are plain text with single line breaks, so line breaks are preserved (`breaks=True`) and they look the same as before.
- **Configuration** (in `core/config.py`, overridable by environment): `MARKDOWN_ENABLED`, `MARKDOWN_BREAKS`, `MARKDOWN_LINKIFY`, `MARKDOWN_ALLOW_HTML` (default `false`). Tables and strikethrough on.
- **Styling:** a `.md` class in `static/core/css/`, terminal look, colors from the existing tokens only. Blockquotes use a full border (no side bar), line length capped at 72ch, tables scroll horizontally on small screens.

### Sprint 1: core rendering

- [ ] Add `markdown-it-py` to `requirements.txt`
- [ ] `|markdown` template filter backed by one shared renderer
- [ ] `.md` stylesheet
- [ ] Use the filter in `notes/read_note.html`
- [ ] Config options above, with validation
- [ ] Tests: XSS (`<script>`, `javascript:`, `<img onerror>`), old plain-text notes unchanged, no extra queries, `MARKDOWN_ENABLED=false`

### Sprint 2: editing

- [ ] Live preview in the editor (login + CSRF protected `POST` endpoint using the same renderer)
- [ ] Short syntax hint next to the editor
- [ ] Optional formatting toolbar

### Sprint 3: extras

- [ ] Server-side code highlighting (Pygments)
- [ ] Task lists
- [ ] Heading anchors
- [ ] If `MARKDOWN_ALLOW_HTML` is ever enabled, sanitize with `nh3` first

### Working agreement

One issue per story, one branch per story (`feat/markdown-render`), small pull requests, CI green before merging to `main`.
