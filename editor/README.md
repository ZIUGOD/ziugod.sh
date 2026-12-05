# Live Markdown editor

Source of the Obsidian-style editor used for note titles, note content and statuses. It is built with CodeMirror 6 and bundled into `ziugod/static/core/js/editor.js`.

The bundle is committed on purpose: the Django app and the Docker image need no Node. Node is only needed to change the editor.

## How it behaves

- Formatting appears as you type. The syntax marks are hidden while the cursor is outside the construct and shown again when it enters; an editor without focus shows everything formatted.
- Content: headings, bold, italic, strikethrough, highlight, inline code, links, wikilinks, comments, quotes, callouts, lists, task lists (click a box to toggle it), fenced code with syntax colors, rules and tables (a grid until the cursor enters it).
- Titles and statuses use a single-line mode with inline formatting only. Enter submits the form.
- Shortcuts: `Ctrl/Cmd+B` bold, `+I` italic, `+E` code, `+K` link, `+Shift+H` highlight, `+Shift+X` strikethrough, `+Enter` toggle task, `+S` save, `Tab` and `Shift+Tab` indent list items.
- The `source_mode` button shows the raw text, and the choice is remembered.
- Leaving the page with unsaved text asks for confirmation.
- It is a progressive enhancement. The page ships a plain field marked `data-md-editor` (`="inline"` for a single line); the script hides it, mounts the editor and keeps its value in sync. Without JavaScript the field still works and the form is unchanged.
- It is visual only. The server re-renders the saved text with its own safety rules (`ziugod/core/markdown/`), so what the editor shows is never trusted.

## Changing it

```bash
cd editor
npm ci
npm test
npm run build   # writes editor.js and math.js to ../ziugod/static/core/js/, and Temml's styles to ../ziugod/static/vendor/temml/
```

| File | Content |
| --- | --- |
| `src/syntax.js` | The Markdown dialect and the code languages |
| `src/decorations.js` | What is styled and what is hidden |
| `src/widgets.js` | Bullets, checkboxes, callout labels, table grids, images and formulas |
| `src/typeset.js`, `src/math-page.js` | TeX to MathML, for the editor and for the reading page |
| `src/commands.js` | Shortcuts and single-line behaviour |
| `src/editor.js` | Mounting on the page |

The tests run without a browser and cover decorations and commands. The styles are in `ziugod/static/core/css/editor.css`. Commit the rebuilt bundle together with the source change: CI runs the tests, rebuilds from the lockfile and fails if the committed file is stale.

## Keeping it in step with the server

The editor and the server use different Markdown parsers. When you change the dialect, change both, and add a test on each side. A server test already compares the callout types of `src/syntax.js` and `core/markdown/callouts.py`.

## Known limits

- The editor bundle is about 850 KB and `math.js` about 210 KB before compression (WhiteNoise serves them compressed in production). They are loaded only on the pages that use them.
- The editor shows a close approximation of the final page; rare edge cases can look different while typing. The saved page is the reference.
- Not yet checked on real touch devices or with a screen reader.
