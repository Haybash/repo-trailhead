"""Tests for tools/screenshots.py: reading a map page, choosing what to open, and
skipping cleanly without Playwright. No browser runs here."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fixture_repos import FIXTURES, ROOT

sys.path.insert(0, str(ROOT / "tools"))
import screenshots


def write_page(folder: Path, data: object) -> Path:
    """Write a minimal map page that embeds `data` the way the renderer does."""
    text = json.dumps(data).replace("</", "<\\/")
    page = folder / "map.html"
    page.write_text(
        f'<!DOCTYPE html><title>t</title>'
        f'<script type="application/json" id="trailhead-data">{text}</script>',
        encoding="utf-8",
    )
    return page


class PageDataTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.map = json.loads((FIXTURES / "map_mixed.json").read_text("utf-8"))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_reads_embedded_data_including_escaped_closing_tags(self) -> None:
        self.map["nodes"][0]["purpose"] = "Ends with </script> on purpose"
        data = screenshots.page_data(write_page(self.folder, {"map": self.map}))
        self.assertEqual(data["map"]["nodes"][0]["purpose"], "Ends with </script> on purpose")

    def test_page_without_data_block_fails_clearly(self) -> None:
        page = self.folder / "other.html"
        page.write_text("<!DOCTYPE html><p>not a map</p>", encoding="utf-8")
        with self.assertRaisesRegex(screenshots.ScreenshotError, "no trailhead-data block"):
            screenshots.page_data(page)

    def test_broken_data_block_fails_clearly(self) -> None:
        page = self.folder / "broken.html"
        page.write_text('<script type="application/json" id="trailhead-data">{nope</script>', encoding="utf-8")
        with self.assertRaisesRegex(screenshots.ScreenshotError, "broken trailhead-data block"):
            screenshots.page_data(page)

    def test_missing_file_fails_clearly(self) -> None:
        with self.assertRaisesRegex(screenshots.ScreenshotError, "can't read"):
            screenshots.page_data(self.folder / "missing.html")


class PickTargetsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.data = {"map": json.loads((FIXTURES / "map_mixed.json").read_text("utf-8"))}

    def test_defaults_to_first_box_and_first_box_with_a_submap(self) -> None:
        first = self.data["map"]["nodes"][0]["id"]
        with_children = next(n["id"] for n in self.data["map"]["nodes"] if n.get("children"))
        self.assertEqual(screenshots.pick_targets(self.data, None, None), (first, with_children))

    def test_given_ids_win(self) -> None:
        self.assertEqual(screenshots.pick_targets(self.data, "runner", "pipeline"), ("runner", "pipeline"))

    def test_no_submap_on_the_map_gives_none(self) -> None:
        for node in self.data["map"]["nodes"]:
            node.pop("children", None)
        self.assertIsNone(screenshots.pick_targets(self.data, None, None)[1])

    def test_rejects_unknown_card_and_box_without_submap(self) -> None:
        with self.assertRaisesRegex(screenshots.ScreenshotError, "--card 'nope'"):
            screenshots.pick_targets(self.data, "nope", None)
        with self.assertRaisesRegex(screenshots.ScreenshotError, "--submap 'runner'"):
            screenshots.pick_targets(self.data, None, "runner")

    def test_sub_map_box_is_not_a_top_level_card(self) -> None:
        with self.assertRaisesRegex(screenshots.ScreenshotError, "--card 'clean-step'"):
            screenshots.pick_targets(self.data, "clean-step", None)


class SubmapIdsTest(unittest.TestCase):
    def test_every_sub_map_at_every_depth_in_reading_order(self) -> None:
        deep = json.loads((FIXTURES / "shapes" / "deep.json").read_text("utf-8"))
        self.assertEqual(screenshots.submap_ids(deep), ["platform", "storage"])

    def test_a_map_without_sub_maps_has_none(self) -> None:
        self.assertEqual(screenshots.submap_ids({"nodes": [{"id": "a"}, {"id": "b", "children": {"nodes": []}}]}), [])


class MainTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.map = json.loads((FIXTURES / "map_mixed.json").read_text("utf-8"))
        self.page = write_page(Path(self.tmp.name), {"map": self.map})

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_main(self, *args: str) -> tuple[int, str]:
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = screenshots.main([str(self.page), *args])
        return code, err.getvalue()

    def test_skips_cleanly_without_playwright(self) -> None:
        with mock.patch.dict(sys.modules, {"playwright": None, "playwright.sync_api": None}):
            code, err = self.run_main("--out", str(Path(self.tmp.name) / "shots"))
        self.assertEqual(code, 0)
        self.assertIn("skipped: Playwright is not installed", err)
        self.assertFalse((Path(self.tmp.name) / "shots").exists())

    def test_bad_page_exits_2(self) -> None:
        self.page.write_text("<p>nothing</p>", encoding="utf-8")
        code, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("no trailhead-data block", err)


class ShotListTest(unittest.TestCase):
    """The screenshots taken, with a stand-in for Playwright that records what the page is
    asked to do (every check it runs finds nothing)."""

    def test_details_is_shot_with_no_card_open_at_both_widths(self) -> None:
        pages = []

        def new_page() -> mock.MagicMock:
            page = mock.MagicMock()
            page.evaluate.return_value = []
            pages.append(page)
            return page

        playwright = mock.MagicMock()
        browser = playwright.__enter__.return_value.chromium.launch.return_value
        browser.new_context.return_value.new_page.side_effect = new_page
        out = Path("/nowhere")
        shots, problems = screenshots.take_screenshots(lambda: playwright, Path("map.html"), out, "runner", None)
        self.assertEqual(problems, [])
        for tag in ("1280-light", "1280-dark", "390-light", "390-dark"):
            self.assertIn(out / f"{tag}-details.png", shots)
        for page in pages:
            steps = [(c[0], c[1][0] if c[1] else c[2]["path"]) for c in page.method_calls if c[0] in ("click", "screenshot")]
            shot = next(k for k, (name, arg) in enumerate(steps) if name == "screenshot" and arg.endswith("-details.png"))
            self.assertEqual(steps[shot - 1], ("click", 'label[for="depth-details"]'))
            self.assertEqual(steps[shot + 1], ("click", '[data-id="runner"] .node-hit'))


class HoverShotTest(unittest.TestCase):
    """Each box is hovered in turn at the Overview of every screen, shot, and checked to show
    the arrows the line checks measure for it."""

    DATA = {
        "map": {"groups": [{"id": "g"}], "nodes": [{"id": "a", "group": "g"}, {"id": "b", "group": "g"}],
                "edges": [{"from": "a", "to": "b"}]},
        "layout": {"screens": {"_root": {width: {"compact": {"edges": [{"index": 0, "points": [[0, 0], [9, 0]]}]}}
                                         for width in ("wide", "narrow")}}},
    }

    def page(self, shown: int) -> mock.MagicMock:
        page = mock.MagicMock()
        page.evaluate.side_effect = lambda script, *args: shown if script == screenshots.NEAR_JS else None
        return page

    def test_every_box_is_hovered_and_shot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            page = self.page(1)
            problems: list[str] = []
            shots = screenshots.shoot_hovers(page, "1280-light", self.DATA, Path(tmp), problems)
            self.assertEqual(problems, [])
            self.assertEqual([shot.name for shot in shots], ["1280-light-_root-a.png", "1280-light-_root-b.png"])
            hovered = [c[1][0] for c in page.method_calls if c[0] == "hover"]
            self.assertEqual(hovered, ['.node[data-id="a"]', '.node[data-id="b"]'])

    def test_a_box_showing_other_arrows_is_a_problem(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            problems: list[str] = []
            screenshots.shoot_hovers(self.page(0), "390-dark", self.DATA, Path(tmp), problems)
            self.assertEqual(problems, ["390-dark _root a hovered: 0 arrows shown, 1 expected",
                                        "390-dark _root b hovered: 0 arrows shown, 1 expected"])


class LineReportTest(unittest.TestCase):
    """The line checks of every view, from the page's own layout."""

    @staticmethod
    def overview(*routes: list[list[float]]) -> dict:
        return {"edges": [{"index": k, "points": points} for k, points in enumerate(routes)]}

    def test_a_crossing_on_the_top_overview_is_a_problem(self) -> None:
        plus = self.overview([[0, 50], [100, 50]], [[50, 0], [50, 100]])
        layout = {"screens": {"_root": {"wide": {"compact": plus}, "narrow": {"compact": self.overview()}}}}
        summaries, problems = screenshots.line_report({"layout": layout})
        self.assertEqual([s.split(":")[0] for s in summaries], ["lines wide", "lines narrow"])
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("lines: top screen, wide, Overview: crossings 1, limit 0, 1 over"), problems)

    def test_a_layout_without_the_top_overview_fails_clearly(self) -> None:
        with self.assertRaisesRegex(screenshots.ScreenshotError, "can't be measured"):
            screenshots.line_report({"layout": {"screens": {}}})


if __name__ == "__main__":
    unittest.main()
