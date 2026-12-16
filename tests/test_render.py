"""Tests for layout.mjs, render.py and `trailhead render`: every fixture renders to an offline
page whose data, links and layout hold together, and the failure cases stop with a message.

The layout step needs Node.js and `npm ci`; without them those tests are skipped, by name.
"""

from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ElementTree
from pathlib import Path

from fixture_repos import FIXTURES, ROOT, make_fixture_repo

sys.path.insert(0, str(ROOT / "skills" / "repo-atlas" / "scripts"))
import render

TRAILHEAD = ROOT / "trailhead"
LAYOUT = ROOT / "skills" / "repo-atlas" / "scripts" / "layout.mjs"
LUCIDE = ROOT / "node_modules" / "lucide-static"
HAS_NODE = shutil.which("node") is not None and (ROOT / "node_modules" / "elkjs").is_dir()
NEEDS_NODE = unittest.skipUnless(HAS_NODE, "the layout step needs Node.js and `npm ci`")
# Fixture repo and map for each render. "code-only-session" is the map a fresh Claude Code
# session wrote in M5; its two parallel arrows once hid one label under the other.
RENDERS = {"code-only": "code-only", "docs-only": "docs-only", "mixed": "mixed",
           "code-only-session": "code-only"}
DATA = re.compile(r'<script type="application/json" id="trailhead-data">(.*?)</script>', re.S)
PAGE_LIMIT = 100 * 1024
NARROW_LIMIT = 328  # a 360 px phone minus the page's 16 px side padding
TOUCH = 1.01  # px of slack for "on the border"


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TRAILHEAD), *map(str, args)],
                          capture_output=True, text=True, check=False)


def prepare(name: str, parent: Path, map_name: str | None = None) -> tuple[Path, Path, Path]:
    """Make fixture repo `name`, scan it and put map_<map_name>.json (default: the
    fixture's own map) in place; return repo, work, out."""
    repo = make_fixture_repo(name, parent)
    work, out = parent / "work", parent / "out"
    scanned = run("scan", repo, "--work", work)
    if scanned.returncode != 0:
        raise AssertionError(scanned.stderr)
    facts = json.loads((work / "facts.json").read_text("utf-8"))
    map_data = json.loads((FIXTURES / f"map_{map_name or name}.json").read_text("utf-8"))
    map_data["repo"]["commit"] = facts["repo"]["commit"]
    out.mkdir(parents=True)
    (out / "map.json").write_text(json.dumps(map_data), "utf-8")
    return repo, work, out


def page_data(page: str) -> dict:
    return json.loads(DATA.search(page).group(1))


def overlaps(a: dict, b: dict) -> bool:
    return (a["x"] < b["x"] + b["width"] - TOUCH and b["x"] < a["x"] + a["width"] - TOUCH
            and a["y"] < b["y"] + b["height"] - TOUCH and b["y"] < a["y"] + a["height"] - TOUCH)


def inside(inner: dict, outer: dict) -> bool:
    return (inner["x"] >= outer["x"] - TOUCH and inner["y"] >= outer["y"] - TOUCH
            and inner["x"] + inner["width"] <= outer["x"] + outer["width"] + TOUCH
            and inner["y"] + inner["height"] <= outer["y"] + outer["height"] + TOUCH)


def on_border(point: list[float], box: dict) -> bool:
    x, y = point
    within_x = box["x"] - TOUCH <= x <= box["x"] + box["width"] + TOUCH
    within_y = box["y"] - TOUCH <= y <= box["y"] + box["height"] + TOUCH
    near_side = min(abs(x - box["x"]), abs(x - box["x"] - box["width"])) <= TOUCH
    near_edge = min(abs(y - box["y"]), abs(y - box["y"] - box["height"])) <= TOUCH
    return within_x and within_y and (near_side or near_edge)


def setUpModule() -> None:
    """Render every fixture once; the tests read the results."""
    global TMP, RESULTS
    TMP = tempfile.TemporaryDirectory()
    RESULTS = {}
    if not HAS_NODE:
        return
    for name, fixture in RENDERS.items():
        repo, work, out = prepare(fixture, Path(TMP.name) / name, name)
        result = run("render", repo, "--work", work, "--out", out)
        RESULTS[name] = {
            "result": result, "repo": repo, "work": work, "out": out,
            "facts": json.loads((work / "facts.json").read_text("utf-8")),
            "map": json.loads((out / "map.json").read_text("utf-8")),
        }


def tearDownModule() -> None:
    TMP.cleanup()


@NEEDS_NODE
class RenderedPageTest(unittest.TestCase):
    def test_render_succeeds_and_writes_both_files(self) -> None:
        for name, entry in RESULTS.items():
            with self.subTest(fixture=name):
                self.assertEqual(entry["result"].returncode, 0, entry["result"].stderr)
                self.assertTrue((entry["out"] / "map.html").is_file())
                self.assertTrue((entry["work"] / "layout.json").is_file())
                ElementTree.parse(entry["out"] / "map.svg")  # well-formed SVG

    def test_page_is_offline_and_holds_no_elk(self) -> None:
        for name, entry in RESULTS.items():
            with self.subTest(fixture=name):
                page = (entry["out"] / "map.html").read_text("utf-8")
                for needle in ("elkjs", "org.eclipse.elk", "src=", "<link", "@import"):
                    self.assertNotIn(needle, page)
                self.assertNotRegex(page, r"url\((?!#)", "only in-page url(#...) references are allowed")
                self.assertNotRegex(page, r"__[A-Z_]+__", "a placeholder was left in the page")

    def test_page_weight_before_data_is_under_limit(self) -> None:
        for name, entry in RESULTS.items():
            with self.subTest(fixture=name):
                page = (entry["out"] / "map.html").read_text("utf-8")
                data = DATA.search(page).group(1)
                self.assertLess(len(page.encode()) - len(data.encode()), PAGE_LIMIT)

    def test_every_node_is_in_data_layout_and_outline(self) -> None:
        for name, entry in RESULTS.items():
            with self.subTest(fixture=name):
                page = (entry["out"] / "map.html").read_text("utf-8")
                data = page_data(page)
                self.assertEqual(data["map"], entry["map"])
                outline = page.split("<noscript>")[1].split("</noscript>")[0]
                for screen_id, screen in render.screens(entry["map"]).items():
                    for node in screen["nodes"]:
                        self.assertIn(f"<strong>{node['label']}</strong>", outline)
                        for width in ("wide", "narrow"):
                            for level in ("compact", "details", "sources"):
                                placed = data["layout"]["screens"][screen_id][width][level]["nodes"]
                                self.assertIn(node["id"], placed, f"{screen_id} {width} {level}")

    def test_every_link_target_is_present_and_points_at_the_file(self) -> None:
        for name, entry in RESULTS.items():
            with self.subTest(fixture=name):
                data = page_data((entry["out"] / "map.html").read_text("utf-8"))
                commit = entry["facts"]["repo"]["commit"]
                for node in render.all_nodes(entry["map"]):
                    targets = list(node["sources"]) + ([node["quote"]["source"]] if node.get("quote") else [])
                    for target in targets:
                        self.assertIn(target, data["links"])
                        url = data["links"][target]
                        path = target.split("#")[0]
                        if entry["facts"]["repo"]["github_url"]:
                            self.assertRegex(url, rf"^https://github\.com/example-org/weather-digest/(blob|tree)/{commit}/")
                        else:
                            self.assertTrue((entry["out"] / url.split("#")[0]).resolve().exists(), url)
                        self.assertIn(path, url)

    def test_snapshot_names_the_commit_and_date(self) -> None:
        for name, entry in RESULTS.items():
            with self.subTest(fixture=name):
                page = (entry["out"] / "map.html").read_text("utf-8")
                self.assertIn(entry["facts"]["repo"]["commit"][:7], page)
                self.assertIn("made 15 Dec 2026", page)


@NEEDS_NODE
class LayoutTest(unittest.TestCase):
    def views(self) -> list[tuple]:
        """(fixture, screen id, screen, width, level, layout view) for every view rendered."""
        found = []
        for name, entry in RESULTS.items():
            layout = json.loads((entry["work"] / "layout.json").read_text("utf-8"))
            for screen_id, screen in render.screens(entry["map"]).items():
                for width in ("wide", "narrow"):
                    for level in ("compact", "details", "sources"):
                        found.append((name, screen_id, screen, width, level,
                                      layout["screens"][screen_id][width][level]))
        return found

    def test_boxes_never_overlap_and_sit_inside_their_band(self) -> None:
        for name, screen_id, screen, width, level, view in self.views():
            with self.subTest(fixture=name, screen=screen_id, width=width, level=level):
                boxes = view["nodes"]
                ids = list(boxes)
                for i, a in enumerate(ids):
                    for b in ids[i + 1:]:
                        self.assertFalse(overlaps(boxes[a], boxes[b]), f"{a} overlaps {b}")
                for node in screen["nodes"]:
                    self.assertTrue(inside(boxes[node["id"]], view["groups"][node["group"]]), node["id"])
                    self.assertTrue(inside(boxes[node["id"]], {"x": 0, "y": 0, **view}), node["id"])

    def test_arrows_join_their_boxes_and_labels_clear_every_box(self) -> None:
        for name, screen_id, screen, width, level, view in self.views():
            with self.subTest(fixture=name, screen=screen_id, width=width, level=level):
                self.assertEqual(sorted(edge["index"] for edge in view["edges"]), list(range(len(screen["edges"]))))
                for edge in view["edges"]:
                    spec = screen["edges"][edge["index"]]
                    self.assertGreaterEqual(len(edge["points"]), 2)
                    self.assertTrue(on_border(edge["points"][0], view["nodes"][spec["from"]]), spec)
                    self.assertTrue(on_border(edge["points"][-1], view["nodes"][spec["to"]]), spec)
                    for box_id, box in view["nodes"].items():
                        self.assertFalse(overlaps(edge["label"], box), f"label {spec['label']!r} on {box_id}")

    def test_labels_never_overlap_each_other(self) -> None:
        for name, screen_id, screen, width, level, view in self.views():
            with self.subTest(fixture=name, screen=screen_id, width=width, level=level):
                labels = [edge["label"] for edge in view["edges"]]
                for i, a in enumerate(labels):
                    for b in labels[i + 1:]:
                        self.assertFalse(overlaps(a, b), f"{a} overlaps {b}")

    def test_boxes_side_by_side_share_a_height(self) -> None:
        for name, screen_id, screen, width, level, view in self.views():
            with self.subTest(fixture=name, screen=screen_id, width=width, level=level):
                boxes = list(view["nodes"].values())
                for i, a in enumerate(boxes):
                    for b in boxes[i + 1:]:
                        side_by_side = a["y"] < b["y"] + b["height"] and b["y"] < a["y"] + a["height"]
                        if side_by_side:
                            self.assertEqual(a["height"], b["height"], width)

    def test_narrow_is_one_column_that_fits_a_phone(self) -> None:
        for name, screen_id, screen, width, level, view in self.views():
            with self.subTest(fixture=name, screen=screen_id, width=width, level=level):
                if width != "narrow":
                    continue
                self.assertLessEqual(view["width"], NARROW_LIMIT)
                self.assertEqual(len({box["x"] for box in view["nodes"].values()}), 1)

    def test_layout_is_the_same_every_run(self) -> None:
        entry = RESULTS["mixed"]
        again = Path(TMP.name) / "mixed-again.json"
        result = subprocess.run(["node", str(LAYOUT), str(entry["out"] / "map.json"), str(again)],
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(again.read_text("utf-8"), (entry["work"] / "layout.json").read_text("utf-8"))


def lanes_map() -> dict:
    """A made-up map shaped like the first real run's (four bands, nine boxes, three side
    lanes on phones). There, lane labels landed in the same row as other labels and read as
    one phrase ("freezes episode pages checks with")."""
    groups = {"rules": ["agents", "book", "notes"], "checks": ["tests"],
              "make": ["build", "board"], "share": ["kit", "site", "guard"]}
    edges = [("notes", "build", "documents"), ("tests", "build", "pins output of"),
             ("build", "board", "renders"), ("build", "site", "rebuilds front page"),
             ("board", "kit", "feeds"), ("kit", "site", "freezes episode pages"),
             ("site", "guard", "checks with"), ("kit", "guard", "checks with")]
    return {
        "schema_version": 2,
        "repo": {"name": "lanes", "purpose": "Test map", "commit": "a" * 40, "generated_on": "2026-12-15"},
        "layout_type": "layered",
        "groups": [{"id": g, "label": g.title(), "tone": i + 1} for i, g in enumerate(groups)],
        "nodes": [{"id": n, "label": f"The {n} part", "folder": f"{n}/", "icon": "box", "group": g,
                   "purpose": f"Does the {n} work", "sources": [f"{n}"]}
                  for g, ids in groups.items() for n in ids],
        "edges": [{"from": a, "to": b, "label": label, "kind": "flow"} for a, b, label in edges],
        "skipped": [],
    }


ROW_CLEAR = 16  # px between two labels that share a row (over two characters), so they read as two


@NEEDS_NODE
class NarrowLabelTest(unittest.TestCase):
    """On phones, a label shares its row with another label only when it has to, and then
    keeps clear of it."""

    @classmethod
    def setUpClass(cls) -> None:
        folder = Path(TMP.name) / "lanes"
        folder.mkdir()
        (folder / "map.json").write_text(json.dumps(lanes_map()), "utf-8")
        result = subprocess.run(["node", str(LAYOUT), str(folder / "map.json"), str(folder / "layout.json")],
                                capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise AssertionError(result.stderr)
        layout = json.loads((folder / "layout.json").read_text("utf-8"))
        cls.views = dict(layout["screens"]["_root"]["narrow"])
        for name, entry in RESULTS.items():
            fixture = json.loads((entry["work"] / "layout.json").read_text("utf-8"))
            for screen_id, screen in fixture["screens"].items():
                for level, view in screen["narrow"].items():
                    cls.views[f"{name} {screen_id} {level}"] = view

    @staticmethod
    def same_row(a: dict, b: dict) -> bool:
        return a["y"] < b["y"] + b["height"] - TOUCH and b["y"] < a["y"] + a["height"] - TOUCH

    @staticmethod
    def gaps(view: dict, top: float, bottom: float) -> list[tuple[float, float]]:
        """The spaces between consecutive boxes that lie inside [top, bottom]."""
        boxes = sorted(view["nodes"].values(), key=lambda box: box["y"])
        found = []
        for upper, lower in zip(boxes, boxes[1:]):
            start, end = upper["y"] + upper["height"], lower["y"]
            if start >= top - TOUCH and end <= bottom + TOUCH:
                found.append((start, end))
        return found

    def test_labels_in_one_row_keep_clear(self) -> None:
        for name, view in self.views.items():
            labels = [edge["label"] for edge in view["edges"]]
            for i, a in enumerate(labels):
                for b in labels[i + 1:]:
                    with self.subTest(view=name, a=a, b=b):
                        if self.same_row(a, b):
                            space = max(b["x"] - a["x"] - a["width"], a["x"] - b["x"] - b["width"])
                            self.assertGreaterEqual(space, ROW_CLEAR)

    def test_a_lane_label_shares_a_row_only_when_every_gap_is_taken(self) -> None:
        for name, view in self.views.items():
            labels = [edge["label"] for edge in view["edges"]]
            for edge in view["edges"]:
                if len(edge["points"]) != 4:
                    continue  # a straight arrow, not a side lane
                label = edge["label"]
                if not any(other is not label and self.same_row(label, other) for other in labels):
                    continue
                ys = [point[1] for point in edge["points"]]
                for start, end in self.gaps(view, min(ys), max(ys)):
                    row = {"y": start, "height": end - start}
                    with self.subTest(view=name, label=label, gap=(start, end)):
                        self.assertTrue(any(self.same_row(row, other) for other in labels),
                                        "a gap along the lane holds no label")


ONE_SCREEN = (1216, 620)  # the map area of a 1280 x 800 screen, below the page header
MIN_FIT = 0.8  # the page shrinks a wide map to fit, never below this


def busy_map() -> dict:
    """A made-up map shaped like the second real run's top screen: 9 boxes plus 3 outside
    boxes, a 4-box group with a long arrow label, and 11 arrows (8 side lanes on phones)."""
    groups = {"notes": ["guide", "agents", "book"], "checks": ["old", "tests"],
              "make": ["source", "build", "board"], "share": ["site", "kit", "maker", "host"]}
    outside = {"source", "maker", "host"}
    edges = [("source", "build", "feeds"), ("build", "board", "renders"), ("build", "site", "builds front page"),
             ("board", "kit", "feeds snapshot"), ("kit", "maker", "sends prompt"),
             ("kit", "site", "freezes episode page"), ("site", "host", "deploys to"),
             ("book", "board", "sets alert rules"), ("guide", "build", "documents"),
             ("tests", "build", "checks"), ("tests", "kit", "checks")]
    nodes = []
    for group, ids in groups.items():
        for n in ids:
            box = {"id": n, "label": f"The {n} part of it", "icon": "box", "group": group,
                   "purpose": f"Does the {n} work", "sources": ["README.md"]}
            if n in outside:
                box["outside"] = True
            else:
                box["folder"] = f"{n}/"
            nodes.append(box)
    return {
        "schema_version": 2,
        "repo": {"name": "busy", "purpose": "Test map", "commit": "a" * 40, "generated_on": "2026-12-16"},
        "layout_type": "layered",
        "groups": [{"id": g, "label": g.title(), "tone": i + 1} for i, g in enumerate(groups)],
        "nodes": nodes,
        "edges": [{"from": a, "to": b, "label": label, "kind": "flow"} for a, b, label in edges],
        "skipped": [],
    }


def layout_of(map_data: dict, name: str) -> dict:
    """Run layout.mjs on `map_data` in the module's temp folder; return layout.json's content."""
    folder = Path(TMP.name) / name
    folder.mkdir()
    (folder / "map.json").write_text(json.dumps(map_data), "utf-8")
    result = subprocess.run(["node", str(LAYOUT), str(folder / "map.json"), str(folder / "layout.json")],
                            capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return json.loads((folder / "layout.json").read_text("utf-8"))


@NEEDS_NODE
class BusyMapTest(unittest.TestCase):
    """A full top screen still fits: one screen wide, one row per group, a phone's width."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.map = busy_map()
        cls.layout = layout_of(cls.map, "busy")["screens"]["_root"]

    def test_groups_stay_one_row_at_every_level(self) -> None:
        for level, view in self.layout["wide"].items():
            for group in self.map["groups"]:
                tops = {view["nodes"][n["id"]]["y"] for n in self.map["nodes"] if n["group"] == group["id"]}
                with self.subTest(level=level, group=group["id"]):
                    self.assertEqual(len(tops), 1)

    def test_overview_fits_one_screen_at_the_shrink_floor(self) -> None:
        view = self.layout["wide"]["compact"]
        self.assertLessEqual(view["width"] * MIN_FIT, ONE_SCREEN[0])
        self.assertLessEqual(view["height"] * MIN_FIT, ONE_SCREEN[1])

    def test_phone_layout_fits_a_phone(self) -> None:
        for level, view in self.layout["narrow"].items():
            with self.subTest(level=level):
                self.assertLessEqual(view["width"], NARROW_LIMIT)


def one_box_map(**fields: str) -> dict:
    """A map of one box; `fields` replace its label, folder or purpose."""
    box = {"id": "only", "label": "Short", "icon": "box", "group": "g", "folder": "src/",
           "purpose": "Does one thing", "sources": ["README.md"], **fields}
    return {
        "schema_version": 2,
        "repo": {"name": "one", "purpose": "Test map", "commit": "a" * 40, "generated_on": "2026-12-16"},
        "layout_type": "layered",
        "groups": [{"id": "g", "label": "Group", "tone": 1}],
        "nodes": [box], "edges": [], "skipped": [],
    }


@NEEDS_NODE
class WholeTextTest(unittest.TestCase):
    """Nothing in a box is cut: a long label, folder or purpose makes the box taller instead
    of stopping at two lines (only quotes are limited, by the check's quote rule)."""

    LONG_PURPOSE = " ".join(["Reads the readings, cleans them and writes the summary"] * 5)
    LONG_LABEL = "Extraordinarily comprehensive internationalisation configuration documentation"
    LONG_FOLDER = "a/very/long/folder/path/that/needs/more/than/one/line/to/show.md"

    def heights(self, name: str, level: str, **fields: str) -> dict:
        """The box's height at `level` on wide and narrow screens."""
        screens = layout_of(one_box_map(**fields), name)["screens"]["_root"]
        return {width: screens[width][level]["nodes"]["only"]["height"] for width in ("wide", "narrow")}

    def test_a_long_purpose_is_shown_whole(self) -> None:
        short = self.heights("purpose-short", "details", purpose="Reads the readings and cleans them all up")
        long = self.heights("purpose-long", "details", purpose=self.LONG_PURPOSE)
        for width in ("wide", "narrow"):
            with self.subTest(width=width):  # at least four more lines than a two-line purpose
                self.assertGreaterEqual(long[width] - short[width], 4 * 18)

    def test_a_long_label_and_folder_are_shown_whole(self) -> None:
        short = self.heights("label-short", "compact")
        long = self.heights("label-long", "compact", label=self.LONG_LABEL, folder=self.LONG_FOLDER)
        for width in ("wide", "narrow"):
            with self.subTest(width=width):  # label: 2+ more lines; folder: 2+ more lines
                self.assertGreaterEqual(long[width] - short[width], 2 * 18.75 + 2 * 14.3)


@NEEDS_NODE
class WideBandsTest(unittest.TestCase):
    """On wide screens each group is one row of boxes, and groups stack top to bottom, so a
    long chain of arrows still fits one screen."""

    def test_each_group_is_one_row(self) -> None:
        for name, entry in RESULTS.items():
            layout = json.loads((entry["work"] / "layout.json").read_text("utf-8"))
            for screen_id, screen in render.screens(entry["map"]).items():
                for level, view in layout["screens"][screen_id]["wide"].items():
                    for group in screen["groups"]:
                        tops = {view["nodes"][n["id"]]["y"] for n in screen["nodes"] if n["group"] == group["id"]}
                        with self.subTest(fixture=name, screen=screen_id, level=level, group=group["id"]):
                            self.assertLessEqual(len(tops), 1)

    def test_a_six_step_chain_fits_one_screen(self) -> None:
        folder = Path(TMP.name) / "bands"
        folder.mkdir()
        (folder / "map.json").write_text(json.dumps(lanes_map()), "utf-8")
        result = subprocess.run(["node", str(LAYOUT), str(folder / "map.json"), str(folder / "layout.json")],
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        view = json.loads((folder / "layout.json").read_text("utf-8"))["screens"]["_root"]["wide"]["compact"]
        self.assertLessEqual(view["width"], ONE_SCREEN[0])
        self.assertLessEqual(view["height"], ONE_SCREEN[1])


@NEEDS_NODE
class RenderFailureTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo, self.work, self.out = prepare("mixed", Path(self.tmp.name))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_map_with_problems_is_not_drawn(self) -> None:
        map_data = json.loads((self.out / "map.json").read_text("utf-8"))
        map_data["nodes"][0]["purpose"] = "Mails reports to someone@example.com"
        (self.out / "map.json").write_text(json.dumps(map_data), "utf-8")
        result = run("render", self.repo, "--work", self.work, "--out", self.out)
        self.assertEqual(result.returncode, 1)
        self.assertIn("email", result.stdout)
        self.assertIn("nothing was drawn", result.stderr)
        self.assertFalse((self.out / "map.html").exists())

    def test_missing_facts_cannot_run(self) -> None:
        (self.work / "facts.json").unlink()
        result = run("render", self.repo, "--work", self.work, "--out", self.out)
        self.assertEqual(result.returncode, 2)
        self.assertIn("run `trailhead scan` first", result.stderr)

    def test_layout_failure_is_reported(self) -> None:
        result = subprocess.run(["node", str(LAYOUT), str(self.out / "missing.json"), str(self.work / "x.json")],
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn("can't read", result.stderr)


class RenderUnitTest(unittest.TestCase):
    """render.py on its own, with a layout made by hand: no Node needed."""

    def setUp(self) -> None:
        self.map = json.loads((FIXTURES / "map_docs-only.json").read_text("utf-8"))
        self.map["repo"]["commit"] = "a" * 40
        self.facts = {"repo": {"github_url": None, "dirty": False}, "files": [{"path": "docs/reference/kit.md"}]}
        box = {"x": 0, "y": 0, "width": 10, "height": 10}
        view = {"width": 100, "height": 100, "groups": {g["id"]: box for g in self.map["groups"]},
                "nodes": {n["id"]: box for n in self.map["nodes"]},
                "edges": [{"index": i, "points": [[0, 0], [5, 5]], "label": box} for i in range(len(self.map["edges"]))]}
        levels = {level: view for level in ("compact", "details", "sources")}
        self.layout = {"screens": {"_root": {"wide": levels, "narrow": levels}}}

    @unittest.skipUnless(LUCIDE.is_dir(), "icons need `npm ci`")
    def test_repo_text_can_neither_end_the_script_nor_fill_a_placeholder(self) -> None:
        tricky = "Ends </script><b>here</b> and says __CSS__ & __DATA__"
        self.map["nodes"][0]["purpose"] = tricky
        self.map["repo"]["purpose"] = tricky
        links = render.link_targets(self.map, self.facts, Path("/repo"), Path("/repo/docs/repo-atlas"))
        page = render.render_page(self.map, self.layout, self.facts, links, LUCIDE)
        self.assertNotIn("</script><b>", page)
        self.assertEqual(page.count("</script>"), 2)  # the data block and the page script
        self.assertEqual(page_data(page)["map"]["nodes"][0]["purpose"], tricky)
        self.assertIn("Ends &lt;/script&gt;&lt;b&gt;here", page)

    @unittest.skipUnless(LUCIDE.is_dir(), "icons need `npm ci`")
    def test_an_outside_box_is_marked_in_the_outline_and_the_image(self) -> None:
        outside = self.map["nodes"][0]
        outside["outside"] = True
        outside.pop("folder", None)
        inside = self.map["nodes"][1]
        links = render.link_targets(self.map, self.facts, Path("/repo"), Path("/repo/docs/repo-atlas"))
        page = render.render_page(self.map, self.layout, self.facts, links, LUCIDE)
        outline = page.split("<noscript>")[1]
        self.assertIn(f"<strong>{outside['label']}</strong> (outside this repo):", outline)
        self.assertNotIn(f"<strong>{inside['label']}</strong> (outside this repo)", outline)
        self.assertIn('id="key-outside" hidden', page)  # the page's script shows it
        image = render.render_svg(self.map, self.layout, LUCIDE)
        self.assertEqual(image.count('class="box outside"'), 1)
        self.assertEqual(image.count(">outside this repo</text>"), 1)

    def test_relative_links_from_the_output_folder(self) -> None:
        links = render.link_targets(self.map, self.facts, Path("/repo"), Path("/repo/docs/repo-atlas"))
        self.assertEqual(links["README.md"], "../../README.md")
        self.assertEqual(links["docs/reference"], "../reference")

    def test_github_links_use_blob_for_files_tree_for_folders_and_keep_anchors(self) -> None:
        self.facts["repo"]["github_url"] = "https://github.com/example-org/handbook"
        self.map["nodes"][1]["quote"]["source"] = "docs/guide.md#safety-talk"
        links = render.link_targets(self.map, self.facts, Path("/repo"), Path("/repo/docs/repo-atlas"))
        base = "https://github.com/example-org/handbook"
        self.assertEqual(links["README.md"], f"{base}/blob/{'a' * 40}/README.md")
        self.assertEqual(links["docs/reference"], f"{base}/tree/{'a' * 40}/docs/reference")
        self.assertEqual(links["docs/guide.md#safety-talk"], f"{base}/blob/{'a' * 40}/docs/guide.md#safety-talk")

    def test_snapshot_says_when_the_tree_had_uncommitted_changes(self) -> None:
        self.facts["repo"]["dirty"] = True
        self.assertIn("plus uncommitted changes", render.snapshot_html(self.map, self.facts))

    def test_layout_missing_a_node_is_refused(self) -> None:
        broken = copy.deepcopy(self.layout)
        del broken["screens"]["_root"]["narrow"]["details"]["nodes"]["guide"]
        with self.assertRaisesRegex(render.RenderError, "misses guide"):
            render.check_layout(self.map, broken)

    def test_missing_icon_says_to_install(self) -> None:
        with self.assertRaisesRegex(render.RenderError, "npm ci"):
            render.icon_symbols({"no-such-icon"}, LUCIDE)

    def test_wrap_words_never_cuts_text(self) -> None:
        text = "one two three four five six seven"
        lines = render.wrap_words(text, 10, 60)
        self.assertEqual(" ".join(lines), text)
        self.assertTrue(all(len(line) <= 6 for line in lines))
        self.assertNotIn("…", "".join(lines))

    def test_a_word_longer_than_a_line_is_broken_not_cut(self) -> None:
        self.assertEqual(render.wrap_words("abcdefghij", 10, 40), ["abcd", "efgh", "ij"])
        self.assertEqual(render.wrap_path("wheel_dashboard.html", 10, 80), ["wheel_da", "shboard.", "html"])


if __name__ == "__main__":
    unittest.main()
