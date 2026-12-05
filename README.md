# ziugod.sh

My notes, but dressed up as a terminal. Django + SQLite, living at [ziugod.site](https://ziugod.site).

The home page is an `ls`, reading is a `cat`, editing is a `nano` and deleting is a scary `rm`. Yes, on purpose.

## New machine? Start here

Grab `git` and `curl`, then:

```bash
# uv does the heavy lifting (open a new terminal after this one)
curl -LsSf https://astral.sh/uv/install.sh | sh

# needs my SSH key on GitHub
git clone git@github.com:ZIUGOD/ziugod.sh.git
cd ziugod.sh

uv sync                                            # right Python + all the libs
uv run python ziugod/manage.py migrate             # database
uv run python ziugod/manage.py createsuperuser     # me
uv run python ziugod/manage.py runserver           # http://127.0.0.1:8000
```

That's it.

- Want my actual notes? The database isn't in Git. Stop the server, copy `ziugod/db.sqlite3` over, run `migrate` again.
- Want to tweak settings? `cp .env.example ziugod/.env`. Totally optional in dev.
- Want junk to play with? `uv run python ziugod/manage.py seed_notes --count 200`

### Messing with the editor

Only then I need Node (version in `.nvmrc`, so `nvm install` sorts it out). Node 26 on Debian also wants `sudo apt install libatomic1`.

```bash
cd editor
npm ci
npm test
npm run build   # commit the bundle it spits into ziugod/static
```

## Stuff I always forget

```bash
uv add something                                   # new lib
uv remove something                                # bye lib
uv lock --upgrade && uv sync                       # update everything (within ranges)
uv tree --outdated --depth 1                       # what's lagging behind
uv run python ziugod/manage.py makemigrations      # after touching models
uv export --frozen --no-hashes -o requirements.txt # for old-school pip days
```

A jump past a range (Django 6.1 → 6.2, for instance) means bumping `pyproject.toml` first. The editor libs are pinned in `editor/package.json`.

Before committing:

```bash
uv run ruff check .
uv run ruff format --check .
(cd ziugod && uv run djlint templates --check)
(cd ziugod && uv run python manage.py test)
```

CI runs all that on Python 3.12 → 3.15, plus the editor and a deploy check.

## What's in the box

- **Notes.** Public ones are readable by anyone. Writing needs a login, and only the author edits or deletes. No sign-up page: I make the accounts.
- **Private notes.** Author only, admin included in the "nope". It's *not* encryption, though. Whoever has the database can read them.
- **Markdown, Obsidian style.** Tables, tasks, `==highlights==`, `%%comments%%`, `[[wikilinks]]`, callouts, code, footnotes, `$math$`, images. No `![[embeds]]`, and random HTML gets escaped.
- **Tags.** Just type `#django` or `#linux/wsl`. Saved to the database along with the note. Accents matter.
- **Browser toys.** Table of contents, reading bar, drafts, `ctrl+k`.
- **Living terminal.** Glitchy avatar, rain, boot sequence and friends. All client side, so AWS doesn't bill me for vibes.
- **Brakes.** Click throttle in the browser, lockout after bad logins, nginx limits in `deploy/`.

## Where's that thing?

| Looking for | Go to |
| --- | --- |
| Any knob or on/off switch | `ziugod/core/config.py` |
| Colors | `ziugod/static/core/css/base.css` |
| Markdown on the server | `ziugod/core/markdown/` |
| Markdown in the editor | `editor/` ([more here](editor/README.md)) |
| Notes and tags | `ziugod/features/notes/` |
| Login lockout | `ziugod/features/security/` |
| Pages, CSS, JS | `ziugod/templates/` and `ziugod/static/` |

Change the Markdown on one side, change it on the other too.

## Shipping it (AWS)

Full walkthrough in [docs/DEPLOY-AWS.md](docs/DEPLOY-AWS.md). Don't skip these:

- One instance only, database on a persistent volume.
- **Back up the database before updating.** Seriously.
- `SECRET_KEY` and `ALLOWED_HOSTS` are mandatory.
- Behind nginx or a load balancer? `TRUSTED_PROXIES=1`.
- The nginx config has never actually run. Test it first.

Someday-maybe list: [docs/ROADMAP.md](docs/ROADMAP.md).
