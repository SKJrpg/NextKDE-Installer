"""The Ctrl+P command palette: a searchable, grouped list of real commands.

The palette is only a view.  Commands come from the active screen's existing
``commands()`` table and from a small registry of app-level actions, so the
palette cannot drift from the menus, the footers or the safety checks.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from functools import partial
from typing import Callable, Iterable

from rich.cells import cell_len
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.fuzzy import Matcher
from textual.screen import ModalScreen, Screen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from . import keymap
from ..strings import Strings

PANEL_WIDTH = 68
PANEL_MAX_HEIGHT = 0.80

# A run and its confirmation page must not get a second route around their
# existing guard; everything else can offer its normal command table.
COMMAND_CONTEXTS = keymap.ALL - {keymap.CONFIRM, keymap.RUN}

CATEGORY_ORDER = (
    "themes", "navigation", "installation", "components", "repository",
    "diagnostics", "settings", "system",
)
CATEGORY_KEYS = {
    "themes": "palette_themes",
    "navigation": "palette_cat_navigation",
    "installation": "palette_cat_installation",
    "system": "palette_cat_system",
    "components": "palette_cat_components",
    "repository": "palette_cat_repository",
    "diagnostics": "palette_cat_diagnostics",
    "settings": "palette_cat_settings",
}
_CATEGORY_BY_ID = {
    "manage": "components",
    "refresh": "diagnostics",
    "local-path": "repository",
    "log": "diagnostics",
    "details": "installation",
    "about": "settings",
    "quit": "system",
}
_STEP_KEYS = ("step_welcome", "step_system", "step_options", "step_review",
              "step_install")


@dataclass(frozen=True)
class PaletteCommand:
    """One row in the palette, independent of how the row is painted."""

    command_id: str
    title: str
    category: str = "system"
    description: str = ""
    shortcut: str = ""
    callback: Callable[[], object] | None = None
    keywords: tuple[str, ...] = ()
    enabled: bool = True
    reason: str = ""


CommandFactory = Callable[[object, Screen], Iterable[PaletteCommand]]
_FACTORIES: list[CommandFactory] = []


def register(factory: CommandFactory) -> CommandFactory:
    """Register a source of commands; later sources may not reuse an id."""
    _FACTORIES.append(factory)
    return factory


def build_commands(app, screen: Screen) -> list[PaletteCommand]:
    """Collect every command available on ``screen``, without duplicates."""
    commands: list[PaletteCommand] = []
    seen: set[str] = set()
    for factory in _FACTORIES:
        for command in factory(app, screen):
            if command.command_id in seen:
                continue
            seen.add(command.command_id)
            commands.append(command)
    return commands


@register
def _screen_commands(app, screen: Screen):
    """Reuse the screen's own menu rows; disabled rows keep their reason."""
    if getattr(screen, "CONTEXT", "") not in COMMAND_CONTEXTS:
        return
    commands = getattr(screen, "commands", None)
    if commands is None:
        return
    for command in commands():
        if command.id == "lang":
            # Language is the Welcome page's own choice, not a palette row.
            continue
        if command.choices or command.run is None:
            continue
        yield PaletteCommand(
            command.id, command.label,
            category=_CATEGORY_BY_ID.get(command.id, "system"),
            description=command.reason,
            shortcut=command.shortcut,
            callback=command.run,
            keywords=(command.id,),
            enabled=command.enabled,
            reason=command.reason,
        )


@register
def _app_commands(app, screen: Screen):
    s = app.strings
    active = any(
        worker is not None and not worker.is_finished
        for worker in (app.install_worker, app.prepare_worker, app.action_worker)
    )

    yield PaletteCommand(
        "theme", s("palette_theme"), category="settings",
        callback=app.search_themes, keywords=("theme", "color", "appearance"))

    if getattr(screen, "JUMP", False) and hasattr(screen, "goto_step") \
            and getattr(screen, "STEP", 0) > 0:
        for index in range(screen.STEP):
            yield PaletteCommand(
                f"goto-{index}", f"{s('palette_goto')} {s(_STEP_KEYS[index])}",
                category="navigation",
                callback=partial(screen.goto_step, index),
                keywords=("go", "page", s(_STEP_KEYS[index])))

    if hasattr(screen, "action_wizard_back") \
            and getattr(screen, "CONTEXT", "") not in (keymap.RUN, keymap.CONFIRM):
        yield PaletteCommand(
            "back", s("menu_back"), category="navigation",
            callback=screen.action_wizard_back,
            keywords=("back", "return", "previous"))

    if getattr(screen, "CONTEXT", "") == keymap.REVIEW and not app.prepare_error:
        yield PaletteCommand(
            "install-start", s("palette_start"), category="installation",
            callback=screen.action_review_continue,
            keywords=("install", "start", "begin"), shortcut="enter")

    if active or getattr(screen, "CONTEXT", "") == keymap.RUN:
        yield PaletteCommand(
            "install-abort", s("palette_abort"), category="installation",
            callback=app.abort, keywords=("abort", "cancel", "stop"),
            shortcut="ctrl+z", enabled=active,
            reason="" if active else s("palette_disabled"),
            description="" if active else s("palette_disabled"))


class CommandPaletteScreen(ModalScreen[None]):
    """A centered command palette over the still-visible app."""

    AUTO_FOCUS = "#command-input"
    BINDINGS = [
        Binding("escape", "dismiss_palette", "esc", show=False, priority=True),
        Binding("ctrl+u", "clear_search", show=False, priority=True),
        Binding("up", "cursor_up", show=False, priority=True),
        Binding("down", "cursor_down", show=False, priority=True),
        Binding("enter", "run_selected", show=False, priority=True),
    ]

    def __init__(self, parent: Screen, strings: Strings, *,
                 commands: Iterable[PaletteCommand] | None = None,
                 title_key: str = "cmd_title",
                 search_key: str = "palette_search", **kwargs) -> None:
        super().__init__(**kwargs)
        self.parent_screen = parent
        self.strings = strings
        self._title_key = title_key
        self._search_key = search_key
        self._supplied = None if commands is None else list(commands)
        self._restore_focus = True
        self._previous_focus = getattr(parent.app, "focused", None)
        self._commands: list[PaletteCommand] = []
        self._by_index: dict[int, PaletteCommand] = {}

    def compose(self) -> ComposeResult:
        with Vertical(id="command-palette"):
            with Horizontal(id="command-header"):
                yield Static(self.strings(self._title_key), id="command-title")
                yield Static("esc", id="command-hint")
            yield Input(placeholder=self.strings(self._search_key),
                        select_on_focus=False, id="command-input")
            yield OptionList(id="command-list")

    def on_mount(self) -> None:
        # The CSS carries the same values; setting them here makes the
        # documented Python constants the real source of truth.
        panel = self.query_one("#command-palette")
        panel.styles.width = PANEL_WIDTH
        panel.styles.max_height = f"{int(PANEL_MAX_HEIGHT * 100)}%"
        self._commands = (self._supplied if self._supplied is not None
                          else build_commands(self.app, self.parent_screen))
        self._rebuild("")
        self.query_one("#command-input", Input).focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        self._rebuild(event.value)

    def on_option_list_option_highlighted(
            self, event: OptionList.OptionHighlighted) -> None:
        command = (self._by_index.get(event.option_index)
                   if event.option_index is not None else None)
        self.command_highlighted(command)

    def command_highlighted(self, command: PaletteCommand | None) -> None:
        """Hook for a palette whose highlight changes the app (theme preview)."""

    def _category_label(self, category: str) -> str:
        return self.strings(CATEGORY_KEYS.get(category, "palette_cat_system"))

    def _filtered(self, query: str) -> list[PaletteCommand]:
        if not query:
            return self._commands
        matcher = Matcher(query, case_sensitive=False)
        scored: list[tuple[int, PaletteCommand]] = []
        for command in self._commands:
            haystack = " ".join((command.title, command.description,
                                 self._category_label(command.category),
                                 " ".join(command.keywords)))
            if (score := matcher.match(haystack)) > 0:
                scored.append((score, command))
        return [command for _, command in scored]

    def _row(self, command: PaletteCommand) -> Text:
        quiet = getattr(self.app, "secondary_style", "dim")
        text = Text(command.title, style="" if command.enabled else "dim italic")
        if command.description and not command.enabled:
            text.append("  " + command.description, style=f"{quiet} italic")
        if command.shortcut:
            width = cell_len(text.plain) + 1
            pad = max(2, 56 - width - cell_len(command.shortcut))
            text.append(" " * pad)
            text.append(command.shortcut, style=quiet)
        return text

    def _rebuild(self, query: str) -> None:
        listing = self.query_one("#command-list", OptionList)
        listing.clear_options()
        self._by_index.clear()
        groups: dict[str, list[PaletteCommand]] = {}
        for command in self._filtered(query):
            groups.setdefault(command.category, []).append(command)

        index = 0
        for category in CATEGORY_ORDER:
            group = groups.get(category)
            if not group:
                continue
            heading = Text(self._category_label(category).upper(),
                           style=f"bold {getattr(self.app, 'secondary_style', 'dim')}")
            listing.add_option(Option(heading, disabled=True))
            index += 1
            for command in group:
                listing.add_option(Option(
                    self._row(command), id=command.command_id,
                    disabled=not command.enabled))
                self._by_index[index] = command
                index += 1

        if not self._by_index:
            listing.add_option(Option(
                Text(self.strings("palette_no_results"),
                     style=f"{getattr(self.app, 'secondary_style', 'dim')} italic"),
                disabled=True))
            listing.highlighted = None
            return
        first = next((i for i, command in self._by_index.items() if command.enabled), None)
        listing.highlighted = first

    def action_cursor_down(self) -> None:
        self.query_one("#command-list", OptionList).action_cursor_down()

    def action_cursor_up(self) -> None:
        self.query_one("#command-list", OptionList).action_cursor_up()

    def action_clear_search(self) -> None:
        self.query_one("#command-input", Input).value = ""
        self.query_one("#command-input", Input).focus()

    def action_dismiss_palette(self) -> None:
        self.dismiss()

    def action_run_selected(self) -> None:
        listing = self.query_one("#command-list", OptionList)
        if listing.highlighted is not None:
            self._activate(listing.highlighted)

    def on_option_list_option_selected(
            self, event: OptionList.OptionSelected) -> None:
        self._activate(event.option_index)

    def _activate(self, index: int) -> None:
        command = self._by_index.get(index)
        if command is None or not command.enabled or command.callback is None:
            return
        self._restore_focus = False
        self.dismiss()
        self.app.call_after_refresh(lambda: _invoke(self.app, command))

    def on_unmount(self) -> None:
        previous = self._previous_focus
        if self._restore_focus and previous is not None and previous.is_mounted:
            self.app.call_after_refresh(previous.focus)


def _invoke(app, command: PaletteCommand) -> None:
    """Run after the modal has popped; exception text stays in a toast."""
    try:
        result = command.callback()
    except Exception as error:      # a command must not take the installer down
        app.notify(f"{command.title}: {error}", severity="error")
        return
    if inspect.isawaitable(result):
        app.run_worker(result)
