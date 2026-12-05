# ziugod.sh

A personal notes system with a terminal soul, built with Django and live at [ziugod.site](https://ziugod.site).

Everyone can read. Signed-in users write. Only the author can edit or delete a note. Every screen is a shell session: prompts, window bars, blinking cursors and commands like `ls --sort=time`, `cat note_12.txt` and `rm note_12.txt`.

## What it is

- **A terminal-styled notes archive.** The home page is an `ls` of the latest notes, a note page is a `cat`, editing is a `nano`, and deleting is an `rm` that asks for confirmation.
- **Public profiles.** Each user has a `finger`-style page with join date, note count, last activity, an optional one-line status and their own paginated notes. Private data is never shown.
- **A site that is easy to bend.** Page size, texts, limits and timings live in one configuration module, and every value can be overridden through the environment.

## Design

The look is dark, phosphor green, with violet, cyan, amber and red as accents. It is a deliberate aesthetic, not a skin.

- **One color system.** Every color is a CSS token (`--terminal-green`, `--terminal-purple`, ...) with an `-rgb` twin for translucent layers. Change a token and the whole site follows.
- **One interaction language.** Buttons, note rows and form fields share a single hover effect: a faint two-color tint at rest, then a saturated gradient, a 1px ring and a soft glow. Each button color defines its own gradient pair.
- **Readable by default.** Note text is capped at 72 characters per line, secondary text uses a muted green tuned for the dark background, and the whole note row is a single click target.
- **Accessible.** Skip link on every page, a single `<main>` landmark, labelled navigation, visible keyboard focus, `prefers-reduced-motion` respected, and decorative glyphs hidden from assistive technology.
- **Careful with destruction.** The delete button stays disabled for a moment after the page loads, and the page states what will be removed.

## How it is built

| Layer | Choice |
| --- | --- |
| Backend | Django 6.1 on Python 3.12+ |
| Database | SQLite |
| Frontend | Server-rendered templates, Bootstrap 5.3 for the grid and base components, hand-written CSS and a few lines of vanilla JavaScript |
| Static files | WhiteNoise with compressed, hashed file names |
| Serving | Gunicorn |
| Quality | 143 Django tests plus 13 editor tests, `djlint` for templates, Django system checks, GitHub Actions on Python 3.12 and 3.13 |

### Project layout

```
ziugod/
├── core/                # settings (base / development / production), config, urls
├── features/notes/      # models, views, forms, urls, admin, tests, management commands
├── static/              # core/ (shared), notes/, registration/
└── templates/           # every template lives here, none inside the apps
editor/                  # source of the live Markdown editor (CodeMirror 6), bundled into static/
docs/                    # deployment guide and roadmap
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
- **Escaped output.** User content is escaped by the template engine, and tests assert that script tags in note content and statuses are never rendered.
- **Production hardening.** HTTPS redirect, HSTS, secure and HTTP-only cookies, `nosniff`, a strict referrer policy, `X-Frame-Options: DENY` and a refusal to start without a secret key and allowed hosts. A deployment check runs in CI.
- **Central configuration.** One module defines every tunable value with validation, so an invalid setting stops the server with a clear message instead of failing later.
- **Own error pages.** Custom 403, 404 and 500 pages in the same terminal style. The 500 page is standalone, so it still renders when the app is broken.

## Deployment

The project ships a container image, a load balancer friendly health check (`/healthz/`) and environment-driven configuration. See [docs/DEPLOY-AWS.md](docs/DEPLOY-AWS.md) for the architecture constraints (SQLite means a single instance with a persistent volume) and a deployment checklist.

## Markdown

Note content renders as Markdown on read and in the delete confirmation preview: CommonMark with tables and strikethrough, raw HTML escaped, images disabled and dangerous link schemes blocked. Content is still stored as plain text, so existing notes look the same. Note headings are demoted one level so the page keeps a single `<h1>`, and the Markdown styles are scoped to note content, so titles and buttons remain untouched.

The create and edit pages use an Obsidian-style live editor: formatting appears as you type, and the syntax marks (`**`, `#`, backticks) hide while the cursor is outside the span and come back when it enters. It enhances the plain textarea, so the form works without JavaScript, and the server never trusts what the editor shows. See [editor/README.md](editor/README.md).

## Roadmap

Code highlighting, task lists and heading anchors are next. See [docs/ROADMAP.md](docs/ROADMAP.md).

## License

MIT. See [LICENSE](LICENSE).
