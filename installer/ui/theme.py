"""Appearance: the terminal-native ``system`` theme plus Textual's presets.

``system`` is the original look: the terminal's own background and text, its
ANSI palette, and the focused-row blue the sheet already kept. It follows the
terminal's reported light/dark mode, so a light terminal gets a light body.

Textual's ``ansi-dark``/``ansi-light`` are the forced-mode pair: the terminal's
ANSI palette on a black or white body. ``dark``/``light`` are aliases for that
pair; any other name is one of Textual's built-in themes; unknown values fall
back to ``system``.
"""

from __future__ import annotations

import os

_LIGHT_BACKGROUNDS = frozenset(range(9, 16)) | {7}
SYSTEM = "system"
ANSI_DARK = "ansi-dark"
ANSI_LIGHT = "ansi-light"
FORCED_ANSI = frozenset({ANSI_DARK, ANSI_LIGHT})


def resolve_mode(explicit: str | None = None, env=None) -> str:
    """``"dark"`` or ``"light"``; ``system`` follows the terminal, else dark."""
    env = os.environ if env is None else env
    if explicit in ("dark", "light"):
        return explicit
    chosen = env.get("KOS_THEME", "").strip().lower()
    if chosen in ("dark", "light"):
        return chosen
    if explicit == "system" or chosen == "system":
        background = env.get("COLORFGBG", "").split(";")[-1].strip()
        if background.isdigit():
            return "light" if int(background) in _LIGHT_BACKGROUNDS else "dark"
    return "dark"


def _builtin_themes():
    from textual.theme import BUILTIN_THEMES

    return BUILTIN_THEMES


def resolve_theme(requested: str | None = None, env=None) -> str:
    """The theme name to select.

    ``requested`` is the explicit ``--theme``/config value; when it is absent,
    ``KOS_THEME`` names the appearance. ``dark``/``light`` select the forced
    ANSI pair; other built-in names keep their name; anything else is the
    terminal-native ``system`` theme.
    """
    env = os.environ if env is None else env
    raw = requested if requested is not None else env.get("KOS_THEME", "")
    name = str(raw).strip().lower()
    if name == "dark":
        return ANSI_DARK
    if name == "light":
        return ANSI_LIGHT
    if name in _builtin_themes():
        return name
    return SYSTEM


def system_theme(mode: str = "dark"):
    """The terminal-native theme; ``ansi`` keeps its colours native."""
    from textual.theme import Theme

    dark = mode != "light"
    # A solid modal surface must contrast with the terminal's default text:
    # dark terminals keep the original near-black panel, light ones get a
    # near-white one. The body itself stays the terminal's own background.
    surface = "#1E1E1E" if dark else "#F5F5F5"
    panel = "#242F38" if dark else "#D0D0D0"
    cursor_background = "#E0E0E0" if dark else "#121212"
    cursor_foreground = "#121212" if dark else "#E0E0E0"
    selection_foreground = "#E0E0E0" if dark else "#121212"
    return Theme(
        name=SYSTEM,
        ansi=True,
        dark=dark,
        # Primary is the one non-ANSI colour the original sheet kept for the
        # focused row; the rest map back to the terminal's own palette.
        primary="#0178D4",
        secondary="ansi_cyan",
        warning="ansi_yellow",
        error="ansi_red",
        success="ansi_green",
        accent="ansi_green",
        foreground="ansi_default",
        background="ansi_default",
        surface=surface,
        panel=panel,
        boost="ansi_default",
        variables={
            "surface": surface,
            "panel": panel,
            "text-disabled": "ansi_bright_black",
            "block-cursor-background": "#0178D4",
            "block-cursor-foreground": "#E0E0E0",
            "block-cursor-text-style": "bold",
            "block-cursor-blurred-background": "#0178D44C",
            "block-cursor-blurred-foreground": "#E0E0E0",
            "block-hover-background": "#FFFFFF19",
            "input-cursor-background": cursor_background,
            "input-cursor-foreground": cursor_foreground,
            "input-selection-background": "#368AE966",
            "input-selection-foreground": selection_foreground,
            "scrollbar": "ansi_default",
            "scrollbar-hover": "ansi_default",
            "scrollbar-active": "ansi_default",
            "scrollbar-background": "transparent",
            "scrollbar-background-hover": "transparent",
            "scrollbar-background-active": "transparent",
            "ansi-background": "transparent",
            "ansi-foreground": "transparent",
        },
    )
