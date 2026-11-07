"""The theme picker: the Ctrl+P panel with live theme preview.

The picker is the same modal as the command palette, filled with theme names
instead of commands. Highlighting a theme applies it, Escape puts the previous
one back, and only Enter remembers the choice.
"""

from __future__ import annotations

from textual.screen import Screen

from .command_palette import CommandPaletteScreen, PaletteCommand
from ..strings import Strings


class ThemePalette(CommandPaletteScreen):
    """A theme list in the command-palette panel, previewing on highlight."""

    def __init__(self, parent: Screen, strings: Strings) -> None:
        names = sorted(parent.app.available_themes)
        super().__init__(
            parent, strings,
            commands=[PaletteCommand(f"theme-{name}", name, category="themes")
                      for name in names],
            title_key="palette_theme", search_key="palette_search_themes")
        self._previous = ""
        self._chosen: str | None = None
        self._preview_ready = False

    def on_mount(self) -> None:
        self._previous = self.app.theme
        self.app._theme_preview = True
        super().on_mount()

    def command_highlighted(self, command: PaletteCommand | None) -> None:
        # Automatic highlights (opening, rebuilding) must not switch away from
        # the current theme; only the user's typing or arrow keys preview.
        if (self._preview_ready and command is not None
                and command.title in self.app.available_themes):
            self.app.theme = command.title

    def on_input_changed(self, event) -> None:
        self._preview_ready = True
        super().on_input_changed(event)

    def action_cursor_up(self) -> None:
        self._preview_ready = True
        super().action_cursor_up()

    def action_cursor_down(self) -> None:
        self._preview_ready = True
        super().action_cursor_down()

    def _activate(self, index: int) -> None:
        command = self._by_index.get(index)
        if command is None:
            return
        self._chosen = command.title
        self.app.theme = command.title
        self.dismiss()

    def on_unmount(self) -> None:
        self.app._end_theme_preview(self._chosen is not None, self._previous)
        super().on_unmount()
