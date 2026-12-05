"""Expose values from `core.config` to every template as `site` and `effects`."""

from core import config
from core.effects import page_effects


def site(request):
    return {
        "effects": page_effects(request),
        "site": {
            "name": config.SITE_NAME,
            "tagline": config.SITE_TAGLINE,
            "description": config.SITE_DESCRIPTION,
            "author": config.SITE_AUTHOR,
            "hostname": config.SITE_HOSTNAME,
            "language": config.SITE_LANGUAGE,
            "theme_color": config.SITE_THEME_COLOR,
            "avatar_url": config.SITE_AVATAR_URL,
            "source_url": config.SOURCE_URL,
            "author_url": config.AUTHOR_URL,
            "author_link_label": config.AUTHOR_LINK_LABEL,
            "delete_confirm_delay_ms": config.DELETE_CONFIRM_DELAY_MS,
            "status_max_length": config.STATUS_MAX_LENGTH,
        },
    }
