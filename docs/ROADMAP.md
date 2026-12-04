# Roadmap

## Markdown support for notes

Status: Sprint 1 (read-side rendering) is on `feat/markdown-render`. The Obsidian-style live editor (replacing the old "live preview" idea of Sprint 2) is on `feat/markdown-editor`. Sprint 3 not started.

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

### Sprint 2: Obsidian-style live editor

Decision: instead of a side-by-side preview, the editor styles Markdown as you type and hides the syntax marks while the cursor is outside the span (CodeMirror 6). See `editor/README.md`.

- [x] CodeMirror 6 editor in `editor/`, bundled to `static/core/js/editor.js` (committed, no Node needed to deploy)
- [x] Progressive enhancement over the existing `<textarea>` (form and server unchanged)
- [x] Loaded only on the create and edit pages
- [x] Note headings demoted one level (the page already has an `<h1>`); `#` look kept via `.md-hN` classes
- [x] CSS scope tests: `.md` and `.md-editor` rules never touch buttons, titles or the rest of the site
- [x] CI job that fails when the committed bundle is stale
- [x] Live styling for lists, block quotes, tables, code blocks, rules and underlined headings (13 Node tests, no browser needed)
- [x] Note titles stay raw text on the index, profile and note page (tested)
- [ ] Check on touch devices and with a screen reader
- [ ] Look at it in a real browser (not done: no browser available in the dev environment)
- [ ] Optional formatting toolbar

### Sprint 3: extras

- [ ] Server-side code highlighting (Pygments)
- [ ] Task lists
- [ ] Heading anchors
- [ ] If `MARKDOWN_ALLOW_HTML` is ever enabled, sanitize with `nh3` first

### Working agreement

One issue per story, one branch per story (`feat/markdown-render`), small pull requests, CI green before merging to `main`.
