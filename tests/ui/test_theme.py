"""Appearance: the terminal-native system theme and Textual's presets.

``system`` keeps the terminal's own background and ANSI palette, following its
light/dark mode. ``ansi-dark``/``ansi-light`` force a black or white body;
Textual's other presets replace the palette entirely.
"""

from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_VENDOR = ROOT / "vendor"
if _VENDOR.is_dir():
    sys.path.insert(0, str(_VENDOR))
HAS_TEXTUAL = importlib.util.find_spec("textual") is not None

from installer.ui.theme import resolve_mode, resolve_theme  # noqa: E402

if HAS_TEXTUAL:
    from installer import settings
    from installer.detect import OsInfo, Probe, System
    from installer.paths import Paths
    from installer.ui.app import KosApp


def fake_system() -> "System":
    return System(
        os=OsInfo(id="cachyos", version="", like=("arch",), pretty="CachyOS"),
        family="arch",
        method="kosctl",
        arch="x86_64",
        probes=[Probe("probe_os", "PASS", "CachyOS")],
    )


class ResolveModeTest(unittest.TestCase):
    def test_a_terminal_that_reports_nothing_is_dark(self) -> None:
        self.assertEqual(resolve_mode(None, {}), "dark")

    def test_the_default_ignores_a_light_terminal(self) -> None:
        self.assertEqual(resolve_mode(None, {"COLORFGBG": "0;7"}), "dark")
        self.assertEqual(resolve_mode(None, {"COLORFGBG": "0;15"}), "dark")

    def test_an_explicit_system_follows_the_terminal(self) -> None:
        self.assertEqual(resolve_mode("system", {"COLORFGBG": "15;0"}), "dark")
        self.assertEqual(resolve_mode("system", {"COLORFGBG": "0;8"}), "dark")
        self.assertEqual(resolve_mode("system", {"COLORFGBG": "0;7"}), "light")
        self.assertEqual(resolve_mode("system", {"COLORFGBG": "0;15"}), "light")
        self.assertEqual(resolve_mode("system", {}), "dark")

    def test_explicit_wins_over_everything(self) -> None:
        env = {"KOS_THEME": "dark", "COLORFGBG": "0;15"}
        self.assertEqual(resolve_mode("dark", env), "dark")
        self.assertEqual(resolve_mode("light", env), "light")

    def test_kos_theme_is_an_explicit_choice(self) -> None:
        self.assertEqual(resolve_mode(None, {"KOS_THEME": "dark", "COLORFGBG": "0;15"}),
                         "dark")
        self.assertEqual(resolve_mode(None, {"KOS_THEME": "light", "COLORFGBG": "15;0"}),
                         "light")
        self.assertEqual(resolve_mode(None, {"KOS_THEME": "system",
                                             "COLORFGBG": "0;15"}), "light")

    def test_unknown_values_stay_dark(self) -> None:
        self.assertEqual(resolve_mode("bogus", {"COLORFGBG": "0;15"}), "dark")
        self.assertEqual(resolve_mode("bogus", {"KOS_THEME": "nope"}), "dark")


@unittest.skipUnless(HAS_TEXTUAL, "textual is not vendored (run tools/vendor.py)")
class ResolveThemeTest(unittest.TestCase):
    def test_the_default_is_the_system_theme(self) -> None:
        self.assertEqual(resolve_theme(None, {}), "system")
        self.assertEqual(resolve_theme(None, {"COLORFGBG": "0;15"}), "system")

    def test_dark_and_light_select_the_forced_ansi_pair(self) -> None:
        self.assertEqual(resolve_theme("dark", {"COLORFGBG": "0;15"}),
                         "ansi-dark")
        self.assertEqual(resolve_theme("light", {"COLORFGBG": "15;0"}),
                         "ansi-light")

    def test_a_builtin_theme_keeps_its_name(self) -> None:
        self.assertEqual(resolve_theme("nord", {}), "nord")
        self.assertEqual(resolve_theme("ansi-light", {}), "ansi-light")

    def test_kos_theme_names_a_builtin_theme(self) -> None:
        self.assertEqual(resolve_theme(None, {"KOS_THEME": "gruvbox"}),
                         "gruvbox")
        self.assertEqual(resolve_theme(None, {"KOS_THEME": "system"}),
                         "system")

    def test_an_unknown_name_falls_back_to_system(self) -> None:
        self.assertEqual(resolve_theme("bogus", {"COLORFGBG": "0;15"}),
                         "system")


@unittest.skipUnless(HAS_TEXTUAL, "textual is not vendored (run tools/vendor.py)")
class AppModeTest(unittest.IsolatedAsyncioTestCase):
    def make_app(self, theme: str | None, *, remember: bool = False,
                 paths=None) -> "KosApp":
        return KosApp(lang="en", system=fake_system(), theme=theme,
                      remember=remember,
                      paths=paths or Paths.resolve(source_root=ROOT))

    def test_theme_sets_dark_and_the_secondary_style(self) -> None:
        light = self.make_app("light")
        self.assertEqual(light.theme, "ansi-light")
        self.assertIs(light.dark, False)
        self.assertEqual(light.secondary_style, "bright_black")
        dark = self.make_app("dark")
        self.assertEqual(dark.theme, "ansi-dark")
        self.assertIs(dark.dark, True)
        self.assertEqual(dark.secondary_style, "dim")

    def test_the_default_system_theme_follows_the_terminal(self) -> None:
        with mock.patch.dict(os.environ, {"COLORFGBG": "0;15"}):
            default = self.make_app(None)
            self.assertEqual(default.theme, "system")
            self.assertIs(default.dark, False)
            self.assertEqual(default.theme_variables["background"], "ansi_default")
            self.assertEqual(default.theme_variables["surface"], "#F5F5F5")
            self.assertEqual(default.secondary_style, "bright_black")
            forced = self.make_app("dark")
            self.assertEqual(forced.theme, "ansi-dark")
            self.assertIs(forced.dark, True)
            self.assertEqual(forced.secondary_style, "dim")

    async def test_secondary_line_is_styled_by_mode(self) -> None:
        # The rendered span carries the terminal's own ANSI 8 on light, so the
        # secondary text is a grey the palette owns rather than a dimmed body.
        for mode, expected in (("dark", "dim"), ("light", "ansi_bright_black")):
            app = self.make_app(mode)
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                # The Welcome language label is secondary text.
                text = app.screen.query_one("#language").render()
                styles = {str(span.style) for span in text.spans}
                self.assertIn(expected, styles)

    def test_the_default_is_system_and_native(self) -> None:
        app = self.make_app(None)
        self.assertEqual(app.theme, "system")
        self.assertTrue(app.current_theme.ansi)
        self.assertEqual(app.theme_variables["background"], "ansi_default")
        self.assertEqual(app.theme_variables["foreground"], "ansi_default")
        self.assertEqual(app.theme_variables["surface"], "#1E1E1E")

    def test_ansi_light_forces_a_light_background(self) -> None:
        app = self.make_app("light")
        self.assertEqual(app.theme, "ansi-light")
        self.assertIs(app.dark, False)
        self.assertEqual(app.theme_variables["background"], "ansi_white")
        self.assertEqual(app.theme_variables["foreground"], "ansi_black")

    def test_a_builtin_theme_is_selected(self) -> None:
        app = self.make_app("nord")
        self.assertEqual(app.theme, "nord")
        self.assertFalse(app.current_theme.ansi)
        self.assertIs(app.dark, True)
        self.assertEqual(app.theme_variables["background"], "#2E3440")

    async def test_switching_themes_updates_live(self) -> None:
        app = self.make_app(None)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            app.theme = "nord"
            for _ in range(50):
                await pilot.pause()
                if app.theme_variables.get("background") == "#2E3440":
                    break
            self.assertEqual(app.current_theme.name, "nord")
            self.assertEqual(app.theme_variables["background"], "#2E3440")
            app.theme = "system"
            for _ in range(50):
                await pilot.pause()
                if app.theme_variables.get("background") == "ansi_default":
                    break
            self.assertTrue(app.current_theme.ansi)
            self.assertEqual(app.theme_variables["background"], "ansi_default")

    async def test_the_theme_palette_switches_live(self) -> None:
        app = self.make_app(None)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            app.search_themes()
            await pilot.pause()
            app.screen.query_one("#command-input").value = "nord"
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(app.theme, "nord")
            self.assertTrue(app.screen.query("#intro"))
            self.assertEqual(app.theme_variables["background"], "#2E3440")
            app.search_themes()
            await pilot.pause()
            app.screen.query_one("#command-input").value = "system"
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(app.theme, "system")
            self.assertEqual(app.theme_variables["background"], "ansi_default")

    async def test_the_theme_palette_reuses_the_command_panel(self) -> None:
        app = self.make_app(None)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            app.search_themes()
            await pilot.pause()
            screen = app.screen
            self.assertTrue(screen.query("#command-palette"))
            self.assertTrue(screen.query_one("#command-input").display)
            self.assertEqual(str(screen.query_one("#command-title").render()),
                             app.strings("palette_theme"))
            self.assertEqual(app.focused.id, "command-input")

    async def test_the_theme_palette_previews_then_cancels(self) -> None:
        app = self.make_app(None)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            app.search_themes()
            await pilot.pause()
            app.screen.query_one("#command-input").value = "nord"
            for _ in range(50):
                await pilot.pause()
                if app.theme == "nord":
                    break
            self.assertEqual(app.theme, "nord")
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(app.theme, "system")
            self.assertTrue(app.screen.query("#intro"))

    async def test_the_theme_palette_commits_and_remembers(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            paths = Paths.resolve(env={"XDG_STATE_HOME": directory})
            app = self.make_app(None, remember=True, paths=paths)
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                app.search_themes()
                await pilot.pause()
                app.screen.query_one("#command-input").value = "nord"
                for _ in range(50):
                    await pilot.pause()
                    if app.theme == "nord":
                        break
                await pilot.press("enter")
                await pilot.pause()
                self.assertEqual(app.theme, "nord")
            self.assertEqual(settings.load(paths).get("theme"), "nord")

    async def test_a_cancelled_preview_is_not_remembered(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            paths = Paths.resolve(env={"XDG_STATE_HOME": directory})
            app = self.make_app(None, remember=True, paths=paths)
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                app.search_themes()
                await pilot.pause()
                app.screen.query_one("#command-input").value = "nord"
                for _ in range(50):
                    await pilot.pause()
                    if app.theme == "nord":
                        break
                await pilot.press("escape")
                await pilot.pause()
                self.assertEqual(app.theme, "system")
            self.assertIsNone(settings.load(paths).get("theme"))

    async def test_a_chosen_theme_is_remembered(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            paths = Paths.resolve(env={"XDG_STATE_HOME": directory})
            app = self.make_app(None, remember=True, paths=paths)
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                app.theme = "nord"
                await pilot.pause()
            self.assertEqual(settings.load(paths).get("theme"), "nord")

    def test_system_is_available_even_when_a_preset_starts(self) -> None:
        app = self.make_app("nord")
        self.assertEqual(app.theme, "nord")
        self.assertIn("system", app.available_themes)

    def test_the_list_has_system_the_ansi_pair_and_the_presets(self) -> None:
        app = self.make_app(None)
        themes = app.available_themes
        for name in ("system", "ansi-dark", "ansi-light", "nord"):
            self.assertIn(name, themes)
        self.assertTrue(themes["system"].ansi)
        self.assertTrue(themes["ansi-dark"].ansi)
        self.assertFalse(themes["ansi-light"].dark)
        self.assertFalse(themes["nord"].ansi)
