"""Expose site-wide values from `core.config` to every template as `site`."""

from core import config


def site(request):
    return {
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
        }
    }
