"""The "living terminal" effects: which ones exist and what the page needs.

The animations themselves are in static/core/js/effects.js and
static/core/css/effects.css; every switch and number is in core/config.py.
They run in the browser only and never ask the server for anything.
"""

from core import config

# name (used by effects.js), config switch, label and description in the panel.
EFFECTS = (
    ("idle", "EFFECT_IDLE_TERMINAL", "idle_terminal", "the footer types commands"),
    ("pulse", "EFFECT_PULSE", "heartbeat", "beats while you are connected"),
    ("avatar", "EFFECT_AVATAR", "avatar", "floats and glitches"),
    ("boot", "EFFECT_BOOT", "boot", "lists load like a boot"),
    ("rain", "EFFECT_RAIN", "rain", "note titles you saw, falling"),
)


def available_effects() -> list[str]:
    if not config.EFFECTS_ENABLED:
        return []
    return [name for name, switch, *_ in EFFECTS if getattr(config, switch)]


def page_effects(request) -> dict | None:
    """Template data, or None when there is nothing to animate."""
    available = available_effects()
    if not available:
        return None

    user = getattr(request, "user", None)
    return {
        "panel": config.EFFECTS_PANEL,
        "idle": "idle" in available,
        "rain": "rain" in available,
        "choices": [
            {"name": name, "label": label, "description": description}
            for name, _, label, description in EFFECTS
            if name in available
        ],
        # Handed to effects.js through json_script (escaped there).
        "settings": {
            "effects": available,
            "user": user.get_username() if user and user.is_authenticated else "guest",
            "glitchSeconds": config.AVATAR_GLITCH_SECONDS,
            "typingMs": config.IDLE_TERMINAL_TYPING_MS,
            "pauseMs": config.IDLE_TERMINAL_PAUSE_MS,
            "phrases": config.IDLE_TERMINAL_PHRASES,
            "bootTypingMs": config.BOOT_TYPING_MS,
            "bootLineMs": config.BOOT_LINE_MS,
            "rainOpacity": min(config.RAIN_OPACITY_PERCENT, 100) / 100,
            "rainFps": config.RAIN_FPS,
            "rainFontPx": config.RAIN_FONT_PX,
            "rainGlyphs": config.RAIN_GLYPHS,
        },
    }
