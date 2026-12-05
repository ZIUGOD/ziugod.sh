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

# --- UI behaviour -----------------------------------------------------------
DELETE_CONFIRM_DELAY_MS = _int("DELETE_CONFIRM_DELAY_MS", 1750)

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
PASSWORD_RESET_TIMEOUT = _int("PASSWORD_RESET_TIMEOUT", 3600 * 24)
USE_X_FORWARDED_PROTO = _bool("USE_X_FORWARDED_PROTO", False)
# Path answered by the load balancer health check (see core/middleware.py).
HEALTHCHECK_PATH = _str("HEALTHCHECK_PATH", "/healthz/")
# Set to false only to try production settings locally over plain HTTP.
SSL_REDIRECT = _bool("SSL_REDIRECT", True)
HSTS_SECONDS = _int("HSTS_SECONDS", 31_536_000)  # 1 year
