# Roadmap

## Markdown support for notes

Status: Sprint 1 implemented on `feat/markdown-render` (read-side rendering). Sprints 2 and 3 not started.

### Decisions

- **Library:** `markdown-it-py` (CommonMark). Raw HTML is disabled (`html=False`) and `javascript:` / `data:` links are blocked, because any signed-in user writes notes that everyone reads.
- **Storage:** `Note.content` keeps the raw text. No migration, no data loss. Rendering happens on read through a `|markdown` template filter.
- **Old notes:** they are plain text with single line breaks, so line breaks are preserved (`breaks=True`) and they look the same as before.
- **Configuration** (in `core/config.py`, overridable by environment): `MARKDOWN_ENABLED` and `MARKDOWN_BREAKS`. Tables and strikethrough are always on.
- **Deliberately not offered:** `MARKDOWN_ALLOW_HTML` and `MARKDOWN_LINKIFY`. Raw HTML stays escaped (allowing it safely needs a sanitizer such as `nh3`), and auto-linking needs the extra `linkify-it-py` dependency. Revisit if needed.
- **Images are disabled.** A note could otherwise make every reader's browser fetch a remote file (tracking). With images off, `![alt](url)` renders as a plain link.
- **Styling:** a `.md` class in `static/core/css/`, terminal look, colors from the existing tokens only. Blockquotes use a full border (no side bar), line length capped at 72ch, tables scroll horizontally on small screens.

### Sprint 1: core rendering

- [x] Add `markdown-it-py` to `requirements.txt`
- [x] `|markdown` template filter backed by one shared renderer (`core/rendering.py`)
- [x] `.md` stylesheet (`static/core/css/markdown.css`)
- [x] Use the filter in `notes/read_note.html`
- [x] Config options above
- [x] Tests: XSS (`<script>`, `javascript:`, `<img onerror>`), old plain-text notes unchanged, no extra queries, `MARKDOWN_ENABLED=false`
- [ ] Look at the rendered result in a browser (not done: no browser available in the dev environment)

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
