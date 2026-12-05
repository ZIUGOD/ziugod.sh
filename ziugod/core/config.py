"""Central, user-editable configuration.

Every tunable value of the project lives here. To change one, either edit the
default below or set the environment variable of the same name (in the process
environment or in `ziugod/.env`); the environment always wins.

Values that are baked into the database schema (NOTE_TITLE_MAX_LENGTH,
STATUS_MAX_LENGTH) need `python manage.py makemigrations` after changing.
"""

from os import getenv
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def _str(name: str, default: str) -> str:
    return getenv(name, default)


def _int(name: str, default: int, minimum: int = 0) -> int:
    raw = getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ImproperlyConfigured(f"{name} must be an integer, got {raw!r}") from None
    if value < minimum:
        raise ImproperlyConfigured(f"{name} must be >= {minimum}, got {value}")
    return value


def _bool(name: str, default: bool) -> bool:
    raw = getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def _list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in getenv(name, default).split(",") if item.strip()]


# --- Site identity (shown in templates) -------------------------------------
SITE_NAME = _str("SITE_NAME", "ZIUGOD")
SITE_TAGLINE = _str("SITE_TAGLINE", "personal knowledge system")
SITE_DESCRIPTION = _str(
    "SITE_DESCRIPTION", "ZIUGOD — personal notes and knowledge system"
)
SITE_AUTHOR = _str("SITE_AUTHOR", "ZIUGOD")
SITE_HOSTNAME = _str("SITE_HOSTNAME", "localhost")  # the "@localhost" in prompts
SITE_LANGUAGE = _str("SITE_LANGUAGE", "pt-BR")  # <html lang="...">
SITE_THEME_COLOR = _str("SITE_THEME_COLOR", "#000000")
# Header avatar (links to the home page). `s=144` asks GitHub for 2x the 72px
# it is shown at, so it stays sharp on high-DPI screens.
SITE_AVATAR_URL = _str(
    "SITE_AVATAR_URL",
    "https://avatars.githubusercontent.com/u/34385377?v=4&s=144",
)
SOURCE_URL = _str("SOURCE_URL", "https://github.com/ZIUGOD/ziugod.sh")
AUTHOR_URL = _str("AUTHOR_URL", "https://github.com/ZIUGOD")
AUTHOR_LINK_LABEL = _str("AUTHOR_LINK_LABEL", "ZIUGOD")

# --- Notes ------------------------------------------------------------------
NOTES_PER_PAGE = _int("NOTES_PER_PAGE", 25, minimum=1)
PAGINATION_ON_EACH_SIDE = _int("PAGINATION_ON_EACH_SIDE", 2)
PAGINATION_ON_ENDS = _int("PAGINATION_ON_ENDS", 1)
NOTE_TITLE_MAX_LENGTH = _int("NOTE_TITLE_MAX_LENGTH", 128, minimum=1)  # schema
NOTE_SUMMARY_LENGTH = _int("NOTE_SUMMARY_LENGTH", 50, minimum=1)
NOTE_RECENT_DAYS = _int("NOTE_RECENT_DAYS", 3)  # days a note keeps the NEW badge
NOTE_EDITOR_ROWS = _int("NOTE_EDITOR_ROWS", 14, minimum=1)
STATUS_MAX_LENGTH = _int("STATUS_MAX_LENGTH", 160, minimum=1)  # schema

# Longest note the forms accept, in characters. Every view of a note renders its
# whole text, so this bounds the work one note can ask of the server.
NOTE_CONTENT_MAX_LENGTH = _int("NOTE_CONTENT_MAX_LENGTH", 1_000, minimum=1_000)

# --- Markdown ----------------------------------------------------------------
# Notes, titles and statuses are stored as raw text and rendered on read. Raw
# HTML is always escaped, except a few bare tags (see core/markdown/extras.py).
MARKDOWN_ENABLED = _bool("MARKDOWN_ENABLED", True)
# Show "![alt](https://…)" as a picture. Its server then sees each reader's IP;
# false turns images into plain links.
MARKDOWN_IMAGES = _bool("MARKDOWN_IMAGES", True)
# Keep single line breaks as <br>, so notes written as plain text look the same.
MARKDOWN_BREAKS = _bool("MARKDOWN_BREAKS", True)
# Code blocks longer than this are shown without syntax colors (0 disables
# highlighting altogether).
MARKDOWN_HIGHLIGHT_MAX_CHARS = _int("MARKDOWN_HIGHLIGHT_MAX_CHARS", 20_000)
# Distinct [[wikilink]] targets resolved per note; the rest render as missing.
# SQLite limits how many conditions one query may combine.
MARKDOWN_MAX_WIKILINKS = _int("MARKDOWN_MAX_WIKILINKS", 200)

# --- Tags ---------------------------------------------------------------------
# #tags written in a note's text, as in Obsidian. They are filed when the note is
# saved, so this feature does use the database (a little).
NOTE_MAX_TAGS = _int("NOTE_MAX_TAGS", 30, minimum=1)  # filed per note
TAG_CLOUD_ENABLED = _bool("TAG_CLOUD_ENABLED", True)  # "ls ~/tags" on the home
TAG_CLOUD_SIZE = _int("TAG_CLOUD_SIZE", 30, minimum=1)  # most used first
TAG_SUGGESTIONS = _int("TAG_SUGGESTIONS", 200)  # offered in the editor; 0 = none

# --- UI behaviour -----------------------------------------------------------
DELETE_CONFIRM_DELAY_MS = _int("DELETE_CONFIRM_DELAY_MS", 1750)

# --- Reading and writing tools ------------------------------------------------
# Browser-only helpers (static/core/js and static/notes/js): no extra request or
# query. Each can be turned off.
NOTE_TOC_ENABLED = _bool("NOTE_TOC_ENABLED", True)  # table of contents of a note
NOTE_TOC_MIN_HEADINGS = _int("NOTE_TOC_MIN_HEADINGS", 2, minimum=1)
READING_BAR_ENABLED = _bool("READING_BAR_ENABLED", True)  # progress while reading
READING_BAR_CELLS = _int("READING_BAR_CELLS", 20, minimum=5)
READING_WORDS_PER_MINUTE = _int("READING_WORDS_PER_MINUTE", 220, minimum=1)
DRAFTS_ENABLED = _bool("DRAFTS_ENABLED", True)  # unsaved text kept in the browser
DRAFT_SAVE_MS = _int("DRAFT_SAVE_MS", 1000, minimum=200)
DRAFT_MAX_AGE_DAYS = _int("DRAFT_MAX_AGE_DAYS", 7, minimum=1)
PALETTE_ENABLED = _bool("PALETTE_ENABLED", True)  # ctrl+k command palette
PALETTE_MAX_RESULTS = _int("PALETTE_MAX_RESULTS", 30, minimum=1)
# Notes each browser remembers from the pages it has shown (titles and authors),
# for the palette and the effects.
SEEN_NOTES = _int("SEEN_NOTES", 100, minimum=1)

# --- Request brake ------------------------------------------------------------
# Layer 1, in the visitor's browser (static/core/js/brake.js): no server cost,
# and no protection against scripts or bots (see the login limits below and
# deploy/nginx for those).
BRAKE_ENABLED = _bool("BRAKE_ENABLED", True)
BRAKE_REPEAT_MS = _int("BRAKE_REPEAT_MS", 2000)  # same link again: ignored
BRAKE_MAX_ACTIONS = _int("BRAKE_MAX_ACTIONS", 15, minimum=1)  # clicks and submits
BRAKE_WINDOW_SECONDS = _int("BRAKE_WINDOW_SECONDS", 10, minimum=1)  # ... within this
BRAKE_FORM_WAIT_MS = _int("BRAKE_FORM_WAIT_MS", 10_000)  # before sending a form again

# --- Passwords ----------------------------------------------------------------
# Asked of every new or changed password (sign-in itself is untouched, and
# passwords already set keep working). Django also refuses common passwords,
# all-digit ones and those too similar to the user's name or e-mail.
PASSWORD_MIN_LENGTH = _int("PASSWORD_MIN_LENGTH", 24, minimum=8)
# Longest password the fields take. 64 or more leaves room for passphrases and
# password managers. Anyone whose password is longer than this can no longer
# type it, so think twice before lowering it.
PASSWORD_MAX_LENGTH = _int(
    "PASSWORD_MAX_LENGTH", 64, minimum=max(64, PASSWORD_MIN_LENGTH)
)
# Characters of each kind a password needs; 0 stops asking for that kind.
PASSWORD_MIN_LOWERCASE = _int("PASSWORD_MIN_LOWERCASE", 1)
PASSWORD_MIN_UPPERCASE = _int("PASSWORD_MIN_UPPERCASE", 1)
PASSWORD_MIN_DIGITS = _int("PASSWORD_MIN_DIGITS", 1)
PASSWORD_MIN_SYMBOLS = _int("PASSWORD_MIN_SYMBOLS", 1)  # spaces do not count
# Different characters, so "Aa1!Aa1!Aa1!..." is not enough; 0 = no minimum.
PASSWORD_MIN_UNIQUE = _int("PASSWORD_MIN_UNIQUE", 10)

# --- Private notes ------------------------------------------------------------
# Titles and texts of private notes are stored encrypted (features/vault). Each
# user's key is locked by their password, through scrypt: the higher these
# numbers, the dearer each guess for whoever steals the database, and the more
# memory (about 1 KiB x 2^LOG2_N) and time a sign-in takes. A change applies the
# next time a lock is written (new vault, password change, recovery).
NOTES_KDF_LOG2_N = _int("NOTES_KDF_LOG2_N", 15, minimum=14)  # 15: 32 MiB
NOTES_KDF_P = _int("NOTES_KDF_P", 3, minimum=1)

# --- Content-Security-Policy ---------------------------------------------------
# A header telling browsers what pages may load and run (core/csp.py), so that
# injected text cannot run as a script. Report-only just lists the violations in
# the browser console without blocking: for finding what a change would break.
CSP_ENABLED = _bool("CSP_ENABLED", True)
CSP_REPORT_ONLY = _bool("CSP_REPORT_ONLY", False)

# --- Sign-in limits ------------------------------------------------------------
# Layer 3, on the server (features/security). It costs a query on each sign-in
# attempt and nothing on other pages.
LOGIN_THROTTLE_ENABLED = _bool("LOGIN_THROTTLE_ENABLED", True)
LOGIN_MAX_FAILURES = _int("LOGIN_MAX_FAILURES", 5, minimum=1)  # one address and name
LOGIN_MAX_FAILURES_PER_ADDRESS = _int("LOGIN_MAX_FAILURES_PER_ADDRESS", 20, minimum=1)
LOGIN_LOCK_MINUTES = _int("LOGIN_LOCK_MINUTES", 15, minimum=1)
# IPv6 addresses sharing this many leading bits count as one visitor: a single
# connection usually gets a whole /64. 128 counts every address on its own.
LOGIN_IPV6_PREFIX = _int("LOGIN_IPV6_PREFIX", 64, minimum=16)
# Proxies in front of the app (nginx or a load balancer: 1). With 0 the visitor's
# address is the one connecting; behind a proxy that would be the proxy itself,
# and everybody would share one limit.
TRUSTED_PROXIES = _int("TRUSTED_PROXIES", 0)

# --- Living terminal effects --------------------------------------------------
# Little animations that make the site feel switched on (static/core/js/effects.js).
# They run entirely in the visitor's browser, on what the pages already carry:
# no extra request, query or processing on the server.
# EFFECTS_ENABLED=false removes all of them; each EFFECT_* removes just one.
# Visitors can also turn each one off in the "effects" panel in the footer.
# Pages with an editor stay still, and so does a system asking for less motion.
EFFECTS_ENABLED = _bool("EFFECTS_ENABLED", True)
EFFECTS_PANEL = _bool("EFFECTS_PANEL", True)
EFFECT_IDLE_TERMINAL = _bool("EFFECT_IDLE_TERMINAL", True)  # footer types commands
EFFECT_PULSE = _bool("EFFECT_PULSE", True)  # the service dot beats
EFFECT_AVATAR = _bool("EFFECT_AVATAR", True)  # header image floats and glitches
EFFECT_BOOT = _bool("EFFECT_BOOT", True)  # lists "boot" once per browser session
EFFECT_RAIN = _bool("EFFECT_RAIN", True)  # titles seen so far falling behind

# Idle terminal: time per typed character and rest between two commands.
IDLE_TERMINAL_TYPING_MS = _int("IDLE_TERMINAL_TYPING_MS", 70, minimum=1)
IDLE_TERMINAL_PAUSE_MS = _int("IDLE_TERMINAL_PAUSE_MS", 6000, minimum=500)
# Answers of its "fortune" command, separated by "|".
IDLE_TERMINAL_PHRASES = [
    phrase.strip()
    for phrase in _str(
        "IDLE_TERMINAL_PHRASES",
        "a note a day keeps the amnesia away|"
        "write it down before it garbage collects|"
        "there is no place like ~/notes|"
        "sudo remember everything|"
        "works on my machine",
    ).split("|")
    if phrase.strip()
]
# Average seconds between two glitches of the avatar.
AVATAR_GLITCH_SECONDS = _int("AVATAR_GLITCH_SECONDS", 9, minimum=1)
# Boot: time per typed character and delay between two lines appearing.
BOOT_TYPING_MS = _int("BOOT_TYPING_MS", 45, minimum=1)
BOOT_LINE_MS = _int("BOOT_LINE_MS", 90, minimum=1)
# Rain: how visible (0-100), frames per second, glyph size, and the glyphs used
# while there are no note titles to spell.
RAIN_OPACITY_PERCENT = _int("RAIN_OPACITY_PERCENT", 22)
RAIN_FPS = _int("RAIN_FPS", 14, minimum=1)
RAIN_FONT_PX = _int("RAIN_FONT_PX", 15, minimum=6)
RAIN_GLYPHS = _str("RAIN_GLYPHS", "ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾊﾋﾌﾍﾎ0123456789#*=-[]()<>$~")

# --- Seed command defaults (manage.py seed_notes) ---------------------------
SEED_COUNT = _int("SEED_COUNT", 10_000, minimum=1)
SEED_USERNAME = _str("SEED_USERNAME", "seed")

# --- Django / deployment ----------------------------------------------------
SECRET_KEY = _str("SECRET_KEY", "")
ALLOWED_HOSTS = _list("ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = _list("CSRF_TRUSTED_ORIGINS")
DATABASE_PATH = _str("DATABASE_PATH", str(BASE_DIR / "db.sqlite3"))
LOG_LEVEL = _str("LOG_LEVEL", "INFO")
LANGUAGE_CODE = _str("LANGUAGE_CODE", "en-us")
TIME_ZONE = _str("TIME_ZONE", "America/Sao_Paulo")
USE_X_FORWARDED_PROTO = _bool("USE_X_FORWARDED_PROTO", False)
# Path answered by the load balancer health check (see core/middleware.py).
HEALTHCHECK_PATH = _str("HEALTHCHECK_PATH", "/healthz/")
# Set to false only to try production settings locally over plain HTTP.
SSL_REDIRECT = _bool("SSL_REDIRECT", True)
HSTS_SECONDS = _int("HSTS_SECONDS", 31_536_000)  # 1 year
