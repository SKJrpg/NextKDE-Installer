"""Ctrl+P: the centered, searchable install command palette."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_VENDOR = ROOT / "vendor"
if _VENDOR.is_dir():
    sys.path.insert(0, str(_VENDOR))
HAS_TEXTUAL = importlib.util.find_spec("textual") is not None

if HAS_TEXTUAL:
    from textual.widgets import Input, OptionList

    from installer.detect import OsInfo, Probe, System
    from installer.paths import Paths
    from installer.strings import Strings
    from installer.ui.app import KosApp
    from installer.ui.command_palette import CommandPaletteScreen
    from installer.ui.palette import ThemePalette
    from installer.ui.screens.installation import InstallationScreen
    from installer.ui.screens.management import ManagementScreen


def fake_system() -> "System":
    return System(
        os=OsInfo(id="cachyos", version="", like=("arch",), pretty="CachyOS"),
        family="arch", method="kosctl", arch="x86_64",
        probes=[Probe("probe_os", "PASS", "CachyOS")])


@unittest.skipUnless(HAS_TEXTUAL, "textual is not vendored (run tools/vendor.py)")
class PaletteTest(unittest.IsolatedAsyncioTestCase):
    def make_app(self, lang: str = "en") -> "KosApp":
        return KosApp(lang=lang, system=fake_system(),
                      paths=Paths.resolve(source_root=ROOT))

    async def open_palette(self, pilot, app) -> "CommandPaletteScreen":
        await pilot.press("ctrl+p")
        for _ in range(50):
            await pilot.pause()
            if isinstance(app.screen, CommandPaletteScreen):
                return app.screen
        self.fail("the command palette did not open")

    async def test_ctrl_p_opens_one_focused_palette(self) -> None:
        app = self.make_app()
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            palette = await self.open_palette(pilot, app)
            self.assertIsInstance(app.focused, Input)
            self.assertEqual(app.focused.id, "command-input")
            before = len(app.screen_stack)
            await pilot.press("ctrl+p")
            await pilot.pause()
            self.assertIs(app.screen, palette)
            self.assertEqual(len(app.screen_stack), before)

    async def test_panel_is_opaque_without_backdrop(self) -> None:
        app = self.make_app()
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            palette = await self.open_palette(pilot, app)
            self.assertAlmostEqual(palette.styles.background.a, 0.0, places=2)
            panel = palette.query_one("#command-palette")
            self.assertAlmostEqual(panel.styles.background.a, 1.0, places=2)
            self.assertEqual(panel.styles.border_top[0], "round")
            self.assertTrue(app.screen_stack[-2].query("#intro"))

    async def test_groups_and_shortcuts_are_rendered(self) -> None:
        app = self.make_app()
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            palette = await self.open_palette(pilot, app)
            prompts = "\n".join(
                option.prompt.plain for option in
                palette.query_one("#command-list", OptionList).options)
            for text in ("COMPONENTS", "SETTINGS", "SYSTEM",
                         Strings("en")("nav_manage")):
                self.assertIn(text, prompts)
            self.assertNotIn(Strings("en")("cmd_language"), prompts)

    async def test_search_runs_the_selected_command(self) -> None:
        app = self.make_app()
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            palette = await self.open_palette(pilot, app)
            palette.query_one("#command-input", Input).value = "manage"
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            self.assertIsInstance(app.screen, ManagementScreen)

    async def test_arrows_and_clear_keep_the_input_focused(self) -> None:
        app = self.make_app()
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            palette = await self.open_palette(pilot, app)
            listing = palette.query_one("#command-list", OptionList)
            first = listing.highlighted
            self.assertIsNotNone(first)
            await pilot.press("down")
            await pilot.pause()
            self.assertNotEqual(listing.highlighted, first)
            self.assertTrue(listing.get_option_at_index(listing.highlighted).id != "manage")
            await pilot.press("up")
            await pilot.pause()
            self.assertEqual(listing.highlighted, first)
            self.assertIs(app.focused, palette.query_one("#command-input", Input))
            palette.query_one("#command-input", Input).value = "manage"
            await pilot.pause()
            await pilot.press("ctrl+u")
            await pilot.pause()
            self.assertEqual(palette.query_one("#command-input", Input).value, "")

    async def test_empty_search_is_a_state_not_a_result(self) -> None:
        app = self.make_app()
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            palette = await self.open_palette(pilot, app)
            palette.query_one("#command-input", Input).value = "zzzzzz"
            await pilot.pause()
            listing = palette.query_one("#command-list", OptionList)
            self.assertEqual(len(listing.options), 1)
            self.assertIn(Strings("en")("palette_no_results"),
                          listing.options[0].prompt.plain)
            await pilot.press("enter")
            await pilot.pause()
            self.assertIs(app.screen, palette)

    async def test_escape_closes_and_restores_focus(self) -> None:
        app = self.make_app()
        async with app.run_test(size=(100, 30)) as pilot:
            app.push_screen(ManagementScreen(Strings("en")))
            await pilot.pause()
            previous = app.focused
            self.assertIsNotNone(previous)
            await self.open_palette(pilot, app)
            await pilot.press("escape")
            await pilot.pause()
            self.assertIsInstance(app.screen, ManagementScreen)
            self.assertIs(app.focused, previous)

    async def test_underlying_keys_do_not_fire(self) -> None:
        app = self.make_app()
        async with app.run_test(size=(100, 30)) as pilot:
            app.push_screen(ManagementScreen(Strings("en")))
            await pilot.pause()
            palette = await self.open_palette(pilot, app)
            await pilot.press("1")
            await pilot.pause()
            self.assertIs(app.screen, palette)

    async def test_disabled_command_stays_visible_but_not_selectable(self) -> None:
        app = self.make_app()
        async with app.run_test(size=(100, 30)) as pilot:
            app.push_screen(ManagementScreen(Strings("en")))
            await pilot.pause()
            palette = await self.open_palette(pilot, app)
            option = palette.query_one("#command-list", OptionList).get_option("manage")
            self.assertIsNotNone(option)
            self.assertTrue(option.disabled)

    async def test_run_page_offers_no_unsafe_management_commands(self) -> None:
        app = self.make_app()
        async with app.run_test(size=(100, 30)) as pilot:
            app.push_screen(InstallationScreen(Strings("en")))
            await pilot.pause()
            palette = await self.open_palette(pilot, app)
            ids = {command.command_id for command in palette._commands}
            self.assertNotIn("manage", ids)
            self.assertNotIn("install-start", ids)
            self.assertIn("install-abort", ids)

    async def test_theme_command_opens_the_theme_picker(self) -> None:
        app = self.make_app()
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            palette = await self.open_palette(pilot, app)
            palette.query_one("#command-input", Input).value = "theme"
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            self.assertIsInstance(app.screen, ThemePalette)

    async def test_panel_fits_a_small_terminal(self) -> None:
        app = self.make_app()
        async with app.run_test(size=(40, 12)) as pilot:
            await pilot.pause()
            palette = await self.open_palette(pilot, app)
            panel = palette.query_one("#command-palette")
            self.assertLessEqual(panel.region.width, 40)
            self.assertLessEqual(panel.region.height, 12)
