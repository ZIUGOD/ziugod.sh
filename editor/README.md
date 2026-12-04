# Live Markdown editor

Source of the Obsidian-style editor used on the create and edit note pages. It is built with CodeMirror 6 and bundled into `ziugod/static/core/js/editor.js`.

The bundle is committed on purpose: the Django app and the Docker image need no Node. Node is only needed to change the editor.

## How it behaves

- Formatting appears as you type (headings, bold, italic, strikethrough, inline code, links).
- The Markdown marks (`**`, `#`, backticks, `[]()`) are hidden while the cursor is outside that span and shown again when the cursor enters it.
- It is a progressive enhancement. The page ships a plain `<textarea data-md-editor>`; the script hides it, mounts the editor and keeps the textarea value in sync. Without JavaScript the textarea still works and the form is unchanged.
- It is visual only. The server re-renders the saved text with its own safety rules (`ziugod/core/rendering.py`), so what the editor shows is never trusted.

## Changing it

```bash
cd editor
npm ci
npm run build   # writes ../ziugod/static/core/js/editor.js
```

Commit the rebuilt bundle together with the source change. CI rebuilds it from the lockfile and fails if the committed file is stale.

## Known limits

- The bundle is about 500 KB (176 KB with `gzip -9`; WhiteNoise serves it compressed in production). It is loaded only on the create and edit pages.
- Tables, lists and block quotes are not styled live yet; they stay as plain Markdown text while editing and render fully on the note page.
- The editor and the server use different Markdown parsers, so rare edge cases can look different while typing.
- Not yet checked on touch devices or with a screen reader.
