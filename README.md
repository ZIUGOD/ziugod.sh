# ziugod.sh

A personal notes system with a terminal soul, built with Django and live at [ziugod.site](https://ziugod.site).

Everyone can read public notes. Signed-in users write, and may mark a note private so that only they see it. Only the author can edit or delete a note. Every screen is a shell session: prompts, window bars, blinking cursors and commands like `ls --sort=time`, `cat note_12.txt` and `rm note_12.txt`.

## What it is

- **A terminal-styled notes archive.** The home page is an `ls` of the latest notes, a note page is a `cat`, editing is a `nano`, and deleting is an `rm` that asks for confirmation.
- **Markdown as in Obsidian.** Formatting appears as you type, and the same dialect renders on the pages.
- **Public profiles.** Each user has a `finger`-style page with join date, note count, last activity, an optional one-line status and their own paginated notes. Private data is never shown.
- **A site that is easy to bend.** Page size, texts, limits and timings live in one configuration module, and every value can be overridden through the environment.

## Getting started

You need [uv](https://docs.astral.sh/uv/). It installs the Python version in `.python-version` and the exact dependencies in `uv.lock`.

```bash
uv sync
uv run python ziugod/manage.py migrate
uv run python ziugod/manage.py createsuperuser
uv run python ziugod/manage.py runserver
```

Settings are optional in development. To change one, copy `.env.example` to `ziugod/.env`.

### Checks

```bash
uv run ruff check .
uv run ruff format --check .
(cd ziugod && uv run djlint templates --check)
(cd ziugod && uv run python manage.py test)
(cd editor && npm ci && npm test && npm run build)
```

Node (the version in `.nvmrc`) is only needed to change the editor.

### Dependencies

`pyproject.toml` lists the direct dependencies with their allowed ranges, development tools in their own group, and `uv.lock` pins every package. To upgrade within the ranges, run `uv lock --upgrade` and commit the lockfile. The editor's JavaScript dependencies are pinned in `editor/package.json` and `editor/package-lock.json`.

## Design

The look is dark, phosphor green, with violet, cyan, amber and red as accents. It is a deliberate aesthetic, not a skin.

- **One color system.** Every color is a CSS token (`--terminal-green`, `--terminal-purple`, ...) with an `-rgb` twin for translucent layers. Change a token and the whole site follows.
- **One window.** Every page is built from the same terminal window and prompt (`static/core/css/terminal.css`, `templates/components/`). A modifier turns it amber for editing or red for destructive actions.
- **One interaction language.** Buttons, note rows and form fields share a single hover effect: a faint two-color tint at rest, then a saturated gradient, a 1px ring and a soft glow. Each button color defines its own gradient pair.
- **Readable by default.** Note text has the same size and width in the editor and on the page, secondary text uses a muted green tuned for the dark background, and the whole note row is a single click target.
- **Accessible.** Skip link on every page, a single `<main>` landmark, labelled navigation, visible keyboard focus, `prefers-reduced-motion` respected, and decorative glyphs hidden from assistive technology.
- **Careful with destruction.** The delete button stays disabled for a moment after the page loads, and the page states what will be removed.

## Private notes

A checkbox on the create and edit pages makes a note private.

- Only its author sees it: it is left out of lists, counts and profiles, its address answers 404 to anyone else, `[[links]]` to it do not resolve for others, and the admin hides it from staff and superusers.
- The browser does not remember it for the palette or the effects.
- Public titles are unique across the site, private ones only among their author's notes.
- **It is not encryption.** Whoever has access to the server or the database file can read it.

## Tags

Write `#django` or `#linux/wsl` anywhere in a note, as in Obsidian. A tag starts a word and needs a letter, so headings, `#1984`, page anchors, code and comments are left alone.

- Tags are chips in the editor and links on the note page; a tag lists its notes (`grep -rl "#django" .`). A nested tag also files the note under its parents.
- The home page lists the most used ones (`ls ~/tags`), the editor suggests the existing ones while you type `#`, and `ctrl+k` finds them.
- Tags of private notes are visible to their author only.

Unlike the effects, tags use the database: they are filed when a note is saved (migration `0009` files the notes written before), the home page runs one extra query for the cloud and so does each note form for the suggestions. Limits and switches are in `ziugod/core/config.py` (`NOTE_MAX_TAGS`, `TAG_CLOUD_*`, `TAG_SUGGESTIONS`).

## Reading and writing tools

They run in the browser and add no request or query.

| Tool | What it does | Switch |
| --- | --- | --- |
| Table of contents | A note with headings gets a clickable `tree` of them | `NOTE_TOC_ENABLED` |
| Reading bar | `[#####-----] 52% · ~2 min left` while a long note scrolls, and the reading time with the note's counts | `READING_BAR_ENABLED` |
| Drafts | Text typed in a note form is kept in the browser until the server confirms the save, then offered back if it was lost | `DRAFTS_ENABLED` |
| Command palette | `ctrl+k` (or the footer button) finds commands, sections of the open note and notes | `PALETTE_ENABLED` |

- **The palette only finds notes this browser has seen** in a list or opened. Searching all of them would mean asking the server.
- **Drafts stay on that browser,** per user. A draft is never applied without a click, logging out erases them all, and they expire after `DRAFT_MAX_AGE_DAYS`.
- Inside the content editor `ctrl+k` still inserts a link.

## Request limits

- **In the browser:** the same link or form is not sent twice in a row, and a burst of clicks waits a few seconds. It is a courtesy brake, not a protection.
- **At sign-in:** after 5 failures for one name, or 20 for any name, an address waits 15 minutes (site and admin). Requires migration `security 0001`.
- **In front of the server:** nginx limits in `deploy/`. See [the deployment guide](docs/DEPLOY-AWS.md#rate-limits), including `TRUSTED_PROXIES` for anything behind a proxy.

Numbers and switches are in `ziugod/core/config.py` (`BRAKE_*`, `LOGIN_*`).

## Living terminal

Small things that move by themselves, so the site feels switched on. **They run entirely in the visitor's browser** and add no request, route or database query: they use what the pages already carry.

| Effect | What it does | Switch |
| --- | --- | --- |
| `idle_terminal` | A footer terminal types `uptime`, `ls`, `date`, `fortune` and friends, about this page and the notes this browser has seen | `EFFECT_IDLE_TERMINAL` |
| `heartbeat` | The service dot beats; the footer shows the page load time, or `no network` | `EFFECT_PULSE` |
| `avatar` | The header image floats and glitches now and then (and for a new note), and turns gray without network | `EFFECT_AVATAR` |
| `boot` | Note lists load like a boot, once per browser session | `EFFECT_BOOT` |
| `rain` | The titles this browser has seen fall behind the page | `EFFECT_RAIN` |

- **Not live on purpose:** a note written elsewhere, or the server going down, shows only on the next navigation.
- **Visitors** switch each one in the `[*] effects` panel in the footer, which also replays the boot. The choice and the remembered titles stay in their browser.
- **The server** removes one with its switch, all of them with `EFFECTS_ENABLED=false`, or only the panel with `EFFECTS_PANEL=false`.
- **Calm by rule:** pages with an editor stay still, effects start off when the system asks for reduced motion, loops rest in hidden tabs, and the decoration is hidden from screen readers.

Speeds, phrases, glyphs and rain visibility are in `ziugod/core/config.py` (and `.env.example`).

## Markdown

Note content, titles and statuses are stored as plain text and rendered on read.

| Where | What renders |
| --- | --- |
| Note content (note page, delete preview) | Everything below |
| Titles (lists, note page, delete page) and statuses | Inline only: bold, italic, strikethrough, highlight, inline code and comments |
| Browser tab title | The title without its marks |
| Buttons, labels, usernames and other interface text | Nothing: it is not user Markdown |

Supported: CommonMark, tables, task lists (`- [ ]`, `- [x]`), strikethrough, `==highlight==`, `%%comments%%` (inline and block), `[[wikilinks]]` with `|alias` and `#heading`, callouts (`> [!warning] Title`, foldable with `+` or `-`), fenced code with server-side syntax colors, heading anchors and bare URLs.

Also supported: footnotes (`[^1]`), definition lists, math (`$x$` and `$$ … $$`, typeset in the browser with Temml), `<details>`/`<summary>`, the bare tags `<u>`, `<kbd>`, `<mark>`, `<small>`, `<sup>`, `<sub>` and `<br>`, and web images (`![alt|300](https://…)`).

Not supported: `#tags` and embeds (`![[note]]`). Any other HTML, including tags with attributes, is escaped, and dangerous link schemes are blocked.

Images are loaded from their own server, which therefore sees each reader's IP address. Set `MARKDOWN_IMAGES=false` to show them as links instead.

Because titles are Markdown, a title such as `__init__` shows as bold. Wrap it in backticks to keep it literal.

The create, edit and status pages use a live editor: formatting appears as you type, and the syntax marks (`**`, `#`, backticks) hide while the cursor is outside the span and come back when it enters. It enhances the plain form fields, so the forms work without JavaScript, and the server never trusts what the editor shows. See [editor/README.md](editor/README.md).

## How it is built

| Layer | Choice |
| --- | --- |
| Backend | Django 6.1 on Python 3.12+ |
| Database | SQLite |
| Markdown | markdown-it-py with local plugins, Pygments for code |
| Frontend | Server-rendered templates, Bootstrap 5.3 CSS for the grid and base components, hand-written CSS, a CodeMirror 6 editor and a few lines of vanilla JavaScript |
| Static files | WhiteNoise with compressed, hashed file names |
| Serving | Gunicorn |
| Dependencies | uv with a lockfile; npm with a lockfile for the editor |
| Quality | Django tests, editor tests in Node, `ruff`, `djlint`, Django deployment checks, GitHub Actions on Python 3.12 and 3.13 |

### Project layout

```
ziugod/
├── core/                # settings (base / development / production), config, urls
│   └── markdown/        # the server renderer and its Obsidian plugins
├── features/security/   # limit of failed sign-ins
├── features/notes/      # models, views, forms, urls, admin, template filters, tests, commands
├── static/              # core/ (shared), notes/, registration/
└── templates/           # every template lives here, none inside the apps
editor/                  # source of the live Markdown editor, bundled into static/
deploy/                  # nginx rate limits and a compose file
docs/                    # deployment guide and roadmap
pyproject.toml, uv.lock  # Python dependencies and tool settings
```

Conventions that keep it tidy: templates only in `templates/<app>/`, shared assets in `static/core/`, one test module per subject in `tests/`, and no app-local template or static folders.

### Routes

| Path | Purpose |
| --- | --- |
| `/` | Paginated archive of notes, newest first |
| `/note/<id>/` | Read a note |
| `/create/` | Write a note (signed in) |
| `/update/<id>/`, `/delete/<id>/` | Edit or remove a note (author only) |
| `/u/<username>/` | Public profile with the user's notes |
| `/status/` | Set, change or clear your own status (signed in) |
| `/accounts/login/` | Sign in |

There is no public sign-up. Accounts are created by the site owner.

## Engineering notes

- **Stable pagination.** Notes are ordered by `-created_at, -pk`. The primary key breaks ties between notes created in the same instant, so no note is duplicated or skipped between pages. An index backs the ordering, and the listing defers the note body so large notes do not slow it down.
- **Tested at volume.** A test seeds 10,000 notes and walks hundreds of pages. The same data comes from a `seed_notes` management command.
- **Authorization at the source.** Edit and delete resolve the note and compare its author to the request user before doing anything, returning 403 otherwise. The status route takes no username, so it can only ever act on the signed-in user.
- **Escaped output.** User content is escaped by the template engine or by the Markdown renderer, and tests assert that script tags in note content, titles and statuses are never rendered.
- **Cheap wikilinks.** All the `[[links]]` of a note are resolved with a single query.
- **Production hardening.** HTTPS redirect, HSTS, secure and HTTP-only cookies, `nosniff`, a strict referrer policy, `X-Frame-Options: DENY` and a refusal to start without a secret key and allowed hosts. A deployment check runs in CI.
- **Central configuration.** One module defines every tunable value with validation, so an invalid setting stops the server with a clear message instead of failing later.
- **Own error pages.** Custom 403, 404 and 500 pages in the same terminal style. The 500 page is standalone, so it still renders when the app is broken.

## Deployment

The project ships a container image, a load balancer friendly health check (`/healthz/`) and environment-driven configuration. See [docs/DEPLOY-AWS.md](docs/DEPLOY-AWS.md) for the architecture constraints (SQLite means a single instance with a persistent volume) and a deployment checklist.

## Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md).

## License

MIT. See [LICENSE](LICENSE).
