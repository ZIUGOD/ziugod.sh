# Roadmap

## Markdown

The supported dialect is described in the [README](../README.md#whats-in-the-box).

### Decisions

- **Library:** `markdown-it-py` (CommonMark) with local plugins in `core/markdown/`. Raw HTML is disabled (`html=False`) and `javascript:` / `data:` links are blocked, because any signed-in user writes notes that everyone reads.
- **Storage:** the raw text is stored. No migration, no data loss. Rendering happens on read through template filters.
- **Old notes:** they are plain text with single line breaks, so line breaks are preserved (`breaks=True`).
- **Titles and statuses:** inline formatting only. Links and blocks stay as text, because a title is itself shown inside a link.
- **Images load from the web** (`http`/`https` only, no referrer), as in Obsidian. The trade-off is that an image's server sees each reader's IP; `MARKDOWN_IMAGES=false` turns them into links.
- **Raw HTML stays disabled.** A few bare, properly closed tags are parsed as syntax of their own (`core/markdown/extras.py`). Anything beyond that would need a sanitizer such as `nh3`.
- **Math** is sent as escaped TeX and typeset in the browser by Temml (MathML, `trust: false`), in the editor and on the page alike.
- **Editor:** it styles Markdown as you type instead of showing a side-by-side preview (CodeMirror 6). See [editor/README.md](../editor/README.md).

### Done

- [x] Server rendering with tables, strikethrough, task lists, callouts, wikilinks, highlight, comments, bare URLs, heading anchors and code highlighting
- [x] Live editor for content, titles and statuses, matching the same dialect
- [x] Markdown on every page that shows user text
- [x] CI job that fails when the committed bundle is stale

### Open

- [ ] Check the editor on real touch devices and with a screen reader
- [ ] Autocomplete for `[[wikilinks]]`
- [ ] Optional formatting toolbar
- [ ] `#tags` and note embeds, if they turn out to be needed

## Maintenance

- [ ] Automated dependency updates (for example Dependabot for `uv` and `npm`)
- [ ] Self-host the Bootstrap stylesheet instead of loading it from a CDN
