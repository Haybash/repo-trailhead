"""Tests for layout.mjs, render.py and `trailhead render`: every fixture renders to an offline
page whose data, links and layout hold together, and the failure cases stop with a message.

The layout step needs Node.js and `npm ci`; without them those tests are skipped, by name.
"""

from __future__ import annotations

import copy
import datetime
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from urllib.parse import unquote

from fixture_repos import (EXPECTED_LINE_PROBLEMS, FALLBACK_LINE_PROBLEMS, FIXTURES, MAP_FIXTURES, ROOT, SHAPES, git,
                            make_fixture_repo, make_map_fixture)

sys.path.insert(0, str(ROOT / "skills" / "repo-atlas" / "scripts"))
import check_map
import line_checks
import render

TRAILHEAD = ROOT / "trailhead"
LAYOUT = ROOT / "skills" / "repo-atlas" / "scripts" / "layout.mjs"
LUCIDE = ROOT / "node_modules" / "lucide-static"
HAS_NODE = shutil.which("node") is not None and LUCIDE.is_dir()
NEEDS_NODE = unittest.skipUnless(HAS_NODE, "the layout step needs Node.js, and the page `npm ci`")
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


def spans_arrow(screen: dict, edge: dict) -> bool:
    """True when `edge` joins a box in a spanning group ("spans": "all")."""
    spanning = {group["id"] for group in screen["groups"] if group.get("spans") == "all"}
    group_of = {node["id"]: node["group"] for node in screen["nodes"]}
    return group_of[edge["from"]] in spanning or group_of[edge["to"]] in spanning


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
                for node in render.all_nodes(entry["map"]):
                    targets = list(node["sources"]) + ([node["quote"]["source"]] if node.get("quote") else [])
                    for target in targets:
                        self.assertIn(target, data["links"])
                        url = data["links"][target]
                        path = target.split("#")[0]
                        reached = (entry["out"] / unquote(url.split("#")[0])).resolve()
                        self.assertEqual(reached, (entry["repo"] / path).resolve(), url)

    def test_snapshot_names_the_commit_and_date(self) -> None:
        for name, entry in RESULTS.items():
            with self.subTest(fixture=name):
                page = (entry["out"] / "map.html").read_text("utf-8")
                self.assertIn(entry["facts"]["repo"]["commit"][:7], page)
                # render sets generated_on to the day it ran: today, or yesterday past midnight
                stored = json.loads((entry["out"] / "map.json").read_text("utf-8"))
                made = datetime.date.fromisoformat(stored["repo"]["generated_on"])
                today = datetime.date.today()
                self.assertIn(made, (today, today - datetime.timedelta(days=1)))
                self.assertIn(f"made {made.day} {made:%b %Y}", page)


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
                    if edge.get("hidden"):  # only a spanning group's arrow, at every level
                        self.assertTrue(spans_arrow(screen, spec), spec)
                        self.assertTrue(on_border(edge["reveal"][0], view["nodes"][spec["from"]]), spec)
                        self.assertTrue(on_border(edge["reveal"][-1], view["nodes"][spec["to"]]), spec)
                        continue
                    self.assertGreaterEqual(len(edge["points"]), 2)
                    self.assertTrue(on_border(edge["points"][0], view["nodes"][spec["from"]]), spec)
                    self.assertTrue(on_border(edge["points"][-1], view["nodes"][spec["to"]]), spec)
                    for box_id, box in view["nodes"].items():
                        self.assertFalse(overlaps(edge["label"], box), f"label {spec['label']!r} on {box_id}")

    def test_labels_never_overlap_each_other(self) -> None:
        for name, screen_id, screen, width, level, view in self.views():
            with self.subTest(fixture=name, screen=screen_id, width=width, level=level):
                labels = [edge["label"] for edge in view["edges"] if not edge.get("hidden")]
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

    def test_every_view_keeps_within_the_line_limits(self) -> None:
        """line_checks.py's limits on every screen, width and level, and on every hover view:
        crossings, bends, short jogs, spacing, where labels sit and boxes kept clear."""
        for name, entry in RESULTS.items():
            layout = json.loads((entry["work"] / "layout.json").read_text("utf-8"))
            with self.subTest(fixture=name):
                self.assertEqual([str(p) for p in line_checks.layout_problems(layout, entry["map"])], [])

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
        "note": check_map.NOTE,
        "schema_version": check_map.SCHEMA_VERSION,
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
    """The "busy" shape fixture (tests/fixtures/shapes/busy.json): shaped like the second real
    run's top screen, 9 boxes plus 3 outside boxes, a 4-box group with a long arrow label, and
    11 arrows, with no spanning group."""
    data = json.loads((SHAPES / "busy.json").read_text("utf-8"))
    data["repo"]["commit"] = "a" * 40
    return data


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


def spans_map() -> dict:
    """busy_map with its notes and checks groups marked as applying to the whole screen."""
    data = busy_map()
    for group in data["groups"]:
        if group["id"] in ("notes", "checks"):
            group["spans"] = "all"
    return data


NOTE_BOTTOM = 25 + 14  # map.js draws a spanning band's note 25 px below its top, 14 px tall


@NEEDS_NODE
class SpanningGroupTest(unittest.TestCase):
    """A spanning group's band sits on top with room for its note, and no level draws its
    arrows: each has only a reveal route, drawn on demand."""

    SPANNING = {"notes", "checks"}

    @classmethod
    def setUpClass(cls) -> None:
        cls.map = spans_map()
        cls.layout = layout_of(cls.map, "spans")["screens"]["_root"]

    def views(self) -> list[tuple[str, str, dict]]:
        return [(width, level, view) for width, levels in self.layout.items() for level, view in levels.items()]

    def test_spanning_bands_sit_above_the_others(self) -> None:
        for width, level, view in self.views():
            with self.subTest(width=width, level=level):
                bands = view["groups"]
                lowest = max(bands[g]["y"] + bands[g]["height"] for g in self.SPANNING)
                others = [g["id"] for g in self.map["groups"] if g["id"] not in self.SPANNING]
                self.assertLessEqual(lowest, min(bands[g]["y"] for g in others))

    def test_no_level_draws_their_arrows(self) -> None:
        spans = {i for i, edge in enumerate(self.map["edges"]) if spans_arrow(self.map, edge)}
        self.assertEqual(len(spans), 4)
        for width, level, view in self.views():
            with self.subTest(width=width, level=level):
                hidden = {edge["index"] for edge in view["edges"] if edge.get("hidden")}
                self.assertEqual(hidden, spans)
                for edge in view["edges"]:
                    self.assertEqual("points" in edge, not edge.get("hidden"), edge)
                    self.assertEqual("reveal" in edge, bool(edge.get("hidden")), edge)
                self.assertEqual(line_checks.measure(view).arrows, len(self.map["edges"]) - len(spans))

    def test_revealed_arrows_carry_labels_clear_of_the_boxes(self) -> None:
        def overlaps(a: dict, b: dict) -> bool:
            return a["x"] < b["x"] + b["width"] and b["x"] < a["x"] + a["width"] \
                and a["y"] < b["y"] + b["height"] and b["y"] < a["y"] + a["height"]
        for width, level, view in self.views():
            for edge in view["edges"]:
                if not edge.get("hidden"):
                    continue
                with self.subTest(width=width, level=level, edge=edge["index"]):
                    label = edge["label"]
                    self.assertGreaterEqual(label["x"], 0)
                    self.assertLessEqual(label["x"] + label["width"], view["width"])
                    self.assertFalse([n for n, box in view["nodes"].items() if overlaps(label, box)])

    def test_a_spanning_band_leaves_room_for_its_note(self) -> None:
        for width, level, view in self.views():
            for group in self.map["groups"]:
                tops = [view["nodes"][n["id"]]["y"] for n in self.map["nodes"] if n["group"] == group["id"]]
                room = min(tops) - view["groups"][group["id"]]["y"]
                with self.subTest(width=width, level=level, group=group["id"]):
                    if group["id"] in self.SPANNING:
                        self.assertGreaterEqual(room, NOTE_BOTTOM + 8)
                    else:
                        self.assertLess(room, NOTE_BOTTOM)

    def test_overview_fits_one_screen_at_the_shrink_floor(self) -> None:
        view = self.layout["wide"]["compact"]
        self.assertLessEqual(view["width"] * MIN_FIT, ONE_SCREEN[0])
        self.assertLessEqual(view["height"] * MIN_FIT, ONE_SCREEN[1])

    def test_the_column_fallback_keeps_a_spanning_band_on_top(self) -> None:
        """Six boxes in one group, joined by long-labelled arrows, are too wide for one row even
        with the arrows in lanes, so the column fallback lays the screen out; the spanning band
        stays on top though it draws no arrow."""
        ids = ["a", "b", "c", "d", "e", "f"]
        data = one_box_map()
        data["groups"] = [{"id": "main", "label": "Main", "tone": 1},
                          {"id": "rules", "label": "Rules", "tone": 2, "spans": "all"}]
        data["nodes"] = [{"id": n, "label": f"Box {n}", "icon": "box", "group": "main", "purpose": "Does it",
                          "sources": ["README.md"]} for n in ids]
        data["nodes"].append({"id": "book", "label": "Rule book", "icon": "book", "group": "rules",
                              "purpose": "Sets the rules", "sources": ["README.md"]})
        data["edges"] = [{"from": a, "to": b, "label": "hands a long label to", "kind": "flow"}
                         for a, b in zip(ids, ids[1:])]
        data["edges"].append({"from": "book", "to": "c", "label": "governs", "kind": "uses"})
        for level, view in layout_of(data, "spans-fallback")["screens"]["_root"]["wide"].items():
            with self.subTest(level=level):
                self.assertEqual(len({view["nodes"][n]["x"] for n in ids}), 1)  # one column, not one row
                rules, main = view["groups"]["rules"], view["groups"]["main"]
                self.assertLessEqual(rules["y"] + rules["height"], main["y"])
                hidden = [edge["index"] for edge in view["edges"] if edge.get("hidden")]
                self.assertEqual(hidden, [5])

    def test_phone_overview_runs_down_the_column(self) -> None:
        """Every box order of the groups with arrows is tried at once, so here every arrow can
        point down the column; one group at a time got stuck with two pointing up."""
        view = self.layout["narrow"]["compact"]
        for edge in view["edges"]:
            if edge.get("hidden"):
                continue
            spec = self.map["edges"][edge["index"]]
            with self.subTest(arrow=f"{spec['from']} {spec['label']} {spec['to']}"):
                self.assertGreater(view["nodes"][spec["to"]]["y"], view["nodes"][spec["from"]]["y"])


def one_box_map(**fields: str) -> dict:
    """A map of one box; `fields` replace its label, folder or purpose."""
    box = {"id": "only", "label": "Short", "icon": "box", "group": "g", "folder": "src/",
           "purpose": "Does one thing", "sources": ["README.md"], **fields}
    return {
        "note": check_map.NOTE,
        "schema_version": check_map.SCHEMA_VERSION,
        "repo": {"name": "one", "purpose": "Test map", "commit": "a" * 40, "generated_on": "2026-12-16"},
        "layout_type": "layered",
        "groups": [{"id": "g", "label": "Group", "tone": 1}],
        "nodes": [box], "edges": [], "skipped": [],
    }


def flush_map() -> dict:
    """A spanning group of two boxes over a group of two: drawn as they are, the spanning row's
    outer boxes would end 16 px inside the lower band's edges."""
    data = busy_map()
    keep = {"guide", "agents", "source", "build"}
    data["groups"] = [dict(group, spans="all") if group["id"] == "notes" else group
                      for group in data["groups"] if group["id"] in ("notes", "make")]
    data["nodes"] = [node for node in data["nodes"] if node["id"] in keep]
    data["edges"] = [{"from": "guide", "to": "source", "label": "guides", "kind": "flow"},
                     {"from": "agents", "to": "build", "label": "guides", "kind": "flow"}]
    data["skipped"] = []
    return data


SPAN_CLEAR = 18  # layout.mjs: px a spanning row's outer box reaches past a band below it


@NEEDS_NODE
class SpanClearTest(unittest.TestCase):
    """A spanning row's outer boxes end either SPAN_CLEAR px or more past each band below or
    well inside it, never just past its edge, where a hover arrow would hug the band."""

    def assert_clear(self, map_data: dict, name: str) -> None:
        layout = layout_of(map_data, name)
        for screen_id, screen in render.screens(map_data).items():
            spanning = {g["id"] for g in screen["groups"] if g.get("spans") == "all"}
            if not spanning:
                continue
            for level, view in layout["screens"][screen_id]["wide"].items():
                if len({box["x"] for box in view["nodes"].values()}) == 1:
                    continue  # the column fallback: bands stacked, not in tiers
                boxes = [view["nodes"][n["id"]] for n in screen["nodes"] if n["group"] in spanning]
                left = min(box["x"] for box in boxes)
                right = max(box["x"] + box["width"] for box in boxes)
                for group_id, band in view["groups"].items():
                    if group_id in spanning:
                        continue
                    with self.subTest(screen=screen_id, level=level, band=group_id):
                        for past in (band["x"] - left, right - band["x"] - band["width"]):
                            self.assertFalse(-SPAN_CLEAR < past < SPAN_CLEAR - 0.5, past)

    def test_a_flush_spanning_row_is_spread_out(self) -> None:
        self.assert_clear(flush_map(), "flush")

    def test_the_spanning_shapes_keep_clear(self) -> None:
        for path in sorted(SHAPES.glob("*.json")):
            data = json.loads(path.read_text("utf-8"))
            if "spans" not in path.read_text("utf-8") or path.stem == "tangle":
                continue
            with self.subTest(shape=path.stem):
                data["repo"]["commit"] = "a" * 40
                self.assert_clear(data, f"clear-{path.stem}")


@NEEDS_NODE
class FlowOrderTest(unittest.TestCase):
    """Flow runs left to right in a row: a source (only arrows out) starts it, a sink (only
    arrows in) ends it, and arrows inside the row point right, whatever the map order."""

    def test_sources_start_and_sinks_end_their_row(self) -> None:
        """Shaped like a skill-made map: the old layout put the feed at the right end of its
        row, its arrow looping back under the row."""
        data = one_box_map()
        data["groups"] = [{"id": g, "label": g.title(), "tone": k + 1} for k, g in enumerate(("work", "show", "site"))]
        boxes = [("step", "work"), ("board", "work"), ("feed", "work"), ("film", "show"), ("channel", "show"),
                 ("pages", "site"), ("host", "site")]
        data["nodes"] = [{"id": n, "label": f"Box {n}", "icon": "box", "group": g, "purpose": "Does it",
                          "sources": ["README.md"]} for n, g in boxes]
        data["edges"] = [{"from": a, "to": b, "label": label, "kind": "flow"} for a, b, label in (
            ("feed", "step", "feeds data"), ("step", "board", "renders"), ("step", "pages", "rebuilds front page"),
            ("board", "film", "feeds episode data"), ("film", "pages", "freezes episode page"),
            ("pages", "host", "deployed to"), ("film", "channel", "uploaded to"))]
        for level, view in layout_of(data, "flow")["screens"]["_root"]["wide"].items():
            for row in (("feed", "step", "board"), ("film", "channel"), ("pages", "host")):
                with self.subTest(level=level, row=row):
                    xs = [view["nodes"][n]["x"] for n in row]
                    self.assertEqual(xs, sorted(xs))

    def test_tiers_follow_the_arrows(self) -> None:
        """skill-run-c's top screen: the episode band feeds the publish band, but the search
        put the publish band on top, so that arrow pointed up in every view. An arrow that
        points up now counts against a layout, and none is needed here."""
        data = json.loads((SHAPES / "skill-run-c.json").read_text("utf-8"))
        for width, levels in layout_of(data, "tiers")["screens"]["_root"].items():
            for level, view in levels.items():
                with self.subTest(width=width, level=level):
                    up = [edge["index"] for edge in view["edges"]
                          if edge.get("points") and edge["points"][-1][1] < edge["points"][0][1] - 1]
                    self.assertEqual(up, [])


@NEEDS_NODE
class BalanceTest(unittest.TestCase):
    """The drawing is no wider than its widest row, and each row sits under the middle of it
    unless a straight arrow holds it where it is."""

    def test_rows_are_centred_under_the_map(self) -> None:
        """skill-run-c is shaped like the private repo's map: the search once put its episode and publish
        rows under the right half, and their sub-maps' rows out past the widest row."""
        data = json.loads((SHAPES / "skill-run-c.json").read_text("utf-8"))
        layout = layout_of(data, "balance")
        for screen_id, width, level, view in line_checks.views(layout):
            found = line_checks.measure(view)
            with self.subTest(screen=screen_id, width=width, level=level):
                self.assertEqual((found.rows_past_widest, found.rows_off_centre), (0, 0))

    def test_side_by_side_bands_read_in_arrow_order_on_a_phone(self) -> None:
        """Where skill-run-c's episode and publish bands share a row, the phone column puts
        the episode band, which feeds the publish band, first."""
        data = json.loads((SHAPES / "skill-run-c.json").read_text("utf-8"))
        screen = layout_of(data, "phone-order")["screens"]["_root"]
        for level, view in screen["narrow"].items():
            with self.subTest(level=level):
                self.assertLess(view["groups"]["g-box2"]["y"], view["groups"]["g-box3"]["y"])

@NEEDS_NODE
class RevealRouteTest(unittest.TestCase):
    """The arrows a spanning group reveals on hover follow the routing rules. skill-run-c is
    shaped like the first real map: box6 (its privacy guard) and box7 (its tests) reveal
    arrows to box30 (the public site, bottom left, under a band they don't feed) and to box17
    (bottom right, under the same band)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.map = json.loads((SHAPES / "skill-run-c.json").read_text("utf-8"))
        cls.layout = layout_of(cls.map, "reveal-routes")

    def reveals(self) -> list[tuple[str, str, dict, dict, dict]]:
        """(width, level, view, map edge, layout edge) for every reveal route on the top screen."""
        return [(width, level, view, self.map["edges"][edge["index"]], edge)
                for width, levels in self.layout["screens"]["_root"].items() for level, view in levels.items()
                for edge in view["edges"] if edge.get("hidden")]

    def test_no_reveal_route_passes_through_or_along_a_box(self) -> None:
        for width, level, view, spec, edge in self.reveals():
            pieces = line_checks.segments(edge["index"], edge["reveal"])
            for node_id, box in view["nodes"].items():
                if node_id in (spec["from"], spec["to"]):
                    continue
                with self.subTest(width=width, level=level, arrow=spec["label"], box=node_id):
                    self.assertGreaterEqual(min(line_checks.rect_distance(box, piece) for piece in pieces),
                                            line_checks.BOX_CLEAR - line_checks.EPS)

    def test_arrows_to_the_far_box_go_around_the_band_between(self) -> None:
        """Like "guards pages" and "pins pages": around the band they don't feed, on every view."""
        checked = 0
        for width, level, view, spec, edge in self.reveals():
            if spec["to"] != "box30" or spec["from"] not in ("box6", "box7"):
                continue
            with self.subTest(width=width, level=level, arrow=spec["label"]):
                shown = {"nodes": view["nodes"], "groups": view["groups"], "edges": [{**edge, "points": edge["reveal"]}]}
                self.assertEqual(line_checks.measure(shown).band_crossings, 0)
                checked += 1
        self.assertEqual(checked, 12)  # two arrows, two widths, three levels

    def test_every_hover_view_keeps_the_line_rules(self) -> None:
        self.assertEqual([str(p) for p in line_checks.layout_problems(self.layout, self.map)], [])


@NEEDS_NODE
class LineMeasureCopyTest(unittest.TestCase):
    """line_checks.mjs, which the layout search scores by, counts exactly what line_checks.py
    counts, on every view and every hover view of every shape fixture's layout."""

    def test_both_count_the_same(self) -> None:
        script = ROOT / "skills" / "repo-atlas" / "scripts" / "line_checks.mjs"
        compared = hovers = 0
        for name, (folder, map_path) in MAP_FIXTURES.items():
            if folder is not None:
                continue
            map_data = json.loads(map_path.read_text("utf-8"))
            layout = layout_of(map_data, f"copy-{name}")
            path = Path(TMP.name) / f"copy-{name}"
            result = subprocess.run(["node", str(script), str(path / "layout.json"), str(path / "map.json")],
                                    capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            counted = json.loads(result.stdout)
            seen = [(f"{screen_id} {width} {level}", view) for screen_id, width, level, view in line_checks.views(layout)]
            seen += [(f"{screen_id} {width} {level} {box}", view)
                     for screen_id, width, level, box, view in line_checks.hover_views(layout, map_data)]
            for key, view in seen:
                found = line_checks.measure(view)
                with self.subTest(shape=name, view=key):
                    expected = {measure: getattr(found, measure) for measure in counted[key]}
                    self.assertEqual(counted[key], expected)
                    compared += 1
                    hovers += len(key.split()) == 4
            self.assertEqual(len(counted), len(seen), name)
        self.assertGreater(compared, 50)
        self.assertGreater(hovers, 200)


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


def render_shape(name: str, parent: Path, *flags: str) -> tuple[subprocess.CompletedProcess, Path, Path]:
    """Build shape fixture `name` in `parent`, scan it and render its map with `flags`; return the render's result, the work folder and the output folder."""
    repo, map_data = make_map_fixture(name, parent)
    work, out = parent / "work", parent / "out"
    scanned = run("scan", repo, "--work", work)
    if scanned.returncode != 0:
        raise AssertionError(scanned.stderr)
    map_data["repo"]["commit"] = json.loads((work / "facts.json").read_text("utf-8"))["repo"]["commit"]
    out.mkdir()
    (out / "map.json").write_text(json.dumps(map_data, indent=1), "utf-8")
    return run("render", repo, "--work", work, "--out", out, *flags), work, out


TANGLE_PROBLEM = EXPECTED_LINE_PROBLEMS["tangle"][0]


def render_screens(map_data: dict) -> dict[str, dict]:
    """Every screen of a map by its layout id: "_root", then each sub-map by its box's id."""
    screens = {}
    stack = [("_root", map_data)]
    while stack:
        screen_id, screen = stack.pop()
        screens[screen_id] = screen
        stack += [(node["id"], node["children"]) for node in screen["nodes"] if node.get("children", {}).get("nodes")]
    return screens


@NEEDS_NODE
class ShapeFixtureTest(unittest.TestCase):
    """Every made-up shape (tests/fixtures/shapes/) passes the line checks on every screen,
    wide and narrow, at every level and in every hover view; the tangle shape shows what
    happens when a map can't."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_every_shape_passes_the_line_checks(self) -> None:
        shapes = [name for name, (folder, _) in MAP_FIXTURES.items() if folder is None and name not in EXPECTED_LINE_PROBLEMS]
        self.assertGreaterEqual(len(shapes), 6)
        for name in shapes:
            with self.subTest(shape=name):
                result, work, out = render_shape(name, Path(self.tmp.name) / name)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertNotIn("lines:", result.stdout)
                layout = json.loads((work / "layout.json").read_text("utf-8"))
                map_data = json.loads((out / "map.json").read_text("utf-8"))
                self.assertEqual([str(p) for p in line_checks.layout_problems(layout, map_data)], [])
                self.assertTrue((out / "map.html").exists())

    def test_arrows_passing_both_ways_through_a_channel_keep_the_rows(self) -> None:
        """In passing-ends, one arrow drops from the setup row and another rises from the build
        row at the same x; their tracks are stacked so the two ends part instead of sharing a
        line, so the wide views stay in rows rather than taking the column fallback."""
        result, work, _ = render_shape("passing-ends", Path(self.tmp.name) / "passing-ends")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("column fallback", result.stderr)
        layout = json.loads((work / "layout.json").read_text("utf-8"))
        for level, view in layout["screens"]["_root"]["wide"].items():
            with self.subTest(level=level):
                xs = {box["x"] for box in view["nodes"].values()}
                self.assertGreater(len(xs), 1)
                self.assertEqual(line_checks.measure(view).spacing, 0)

    def test_a_row_may_point_left_when_no_rightward_order_keeps_the_line_rules(self) -> None:
        """In loop-back, the writer ends the ingest row and the review starts the publish row,
        so with every row pointing right the writer's arrow down crosses the three arrows
        rising into the ingest row. The second search turns the publish row round, review
        under writer, and the wide views stay in rows rather than taking the column fallback."""
        result, work, out = render_shape("loop-back", Path(self.tmp.name) / "loop-back")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("column fallback", result.stderr)
        layout = json.loads((work / "layout.json").read_text("utf-8"))
        map_data = json.loads((out / "map.json").read_text("utf-8"))
        self.assertEqual([str(p) for p in line_checks.layout_problems(layout, map_data)], [])
        for level, view in layout["screens"]["_root"]["wide"].items():
            with self.subTest(level=level):
                x = {box: view["nodes"][box]["x"] for box in ("review", "render", "export", "inbox", "writer")}
                self.assertLess(x["export"], x["render"])
                self.assertLess(x["render"], x["review"])
                self.assertLess(x["inbox"], x["writer"])  # rows that can point right still do

    def test_the_column_fallback_passes_every_shape(self) -> None:
        shapes = [name for name, (folder, _) in MAP_FIXTURES.items()
                  if folder is None and name not in EXPECTED_LINE_PROBLEMS and name not in FALLBACK_LINE_PROBLEMS]
        for name in shapes:
            with self.subTest(shape=name):
                result, work, out = render_shape(name, Path(self.tmp.name) / name, "--fallback-layout")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                layout = json.loads((work / "layout.json").read_text("utf-8"))
                map_data = json.loads((out / "map.json").read_text("utf-8"))
                self.assertEqual([str(p) for p in line_checks.layout_problems(layout, map_data)], [])
                for screen_id, widths in layout["screens"].items():
                    xs = {box["x"] for box in widths["wide"]["compact"]["nodes"].values()}
                    self.assertEqual(len(xs), 1, f"{name} {screen_id}: one column")

    def test_a_known_column_gap_still_shows(self) -> None:
        """Each FALLBACK_LINE_PROBLEMS shape still breaks the line rules in the forced column,
        as listed: when the column layout learns to keep them, the entry goes."""
        for name, problem in FALLBACK_LINE_PROBLEMS.items():
            with self.subTest(shape=name):
                result, _, _ = render_shape(name, Path(self.tmp.name) / name, "--fallback-layout")
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(problem, result.stdout)

    def test_a_band_with_no_arrows_keeps_the_wide_order_on_phones(self) -> None:
        # real-shape's rules band spans the map: at the Overview it draws no arrows
        map_data = json.loads((SHAPES / "real-shape.json").read_text("utf-8"))
        _, work, _ = render_shape("real-shape", Path(self.tmp.name) / "real-shape")
        layout = json.loads((work / "layout.json").read_text("utf-8"))
        checked = 0
        for screen_id, screen in render_screens(map_data).items():
            for level in ("compact", "details", "sources"):
                wide, narrow = (layout["screens"][screen_id][w][level] for w in ("wide", "narrow"))
                arrows = [screen["edges"][edge["index"]] for edge in line_checks.drawn_edges(narrow)]
                drawn = {box for arrow in arrows for box in (arrow["from"], arrow["to"])}
                for group in screen["groups"]:
                    boxes = [n["id"] for n in screen["nodes"] if n["group"] == group["id"]]
                    if drawn.isdisjoint(boxes):
                        with self.subTest(screen=screen_id, level=level, group=group["id"]):
                            by = lambda view, key: sorted(boxes, key=lambda b: (view["nodes"][b][key], view["nodes"][b]["x"]))
                            self.assertEqual(by(narrow, "y"), by(wide, "x"))
                            checked += 1
        self.assertGreater(checked, 0)

    def test_deep_shape_lays_out_every_level_of_sub_map(self) -> None:
        _, work, _ = render_shape("deep", Path(self.tmp.name) / "deep")
        layout = json.loads((work / "layout.json").read_text("utf-8"))
        self.assertEqual(set(layout["screens"]), {"_root", "platform", "storage"})

    def test_a_map_failing_the_line_checks_is_not_drawn_and_says_why(self) -> None:
        result, _, out = render_shape("tangle", Path(self.tmp.name) / "tangle")
        self.assertEqual(result.returncode, 1)
        lines = result.stdout.strip().splitlines()
        self.assertTrue(all(line.startswith("lines: top screen, ") for line in lines), lines)
        crossing = [line for line in lines if line.startswith(TANGLE_PROBLEM)]
        self.assertEqual(len(crossing), 1, lines)
        self.assertIn(f" ({line_checks.LIMITS['crossings'].reason}); arrows: ", crossing[0])
        self.assertRegex(crossing[0], r'arrows: ([a-z-]+ → [a-z-]+ \("[^"]+"\), )+[a-z-]+ → [a-z-]+ \("[^"]+"\)$')
        self.assertIn(f"{len(lines)} line check(s) failed (above); nothing was drawn", result.stderr)
        self.assertIn("move detail into a sub-map", result.stderr)
        self.assertIn("Never drop a real, sourced arrow just to pass a check", result.stderr)
        self.assertIn("--draw-anyway", result.stderr)
        self.assertIn("top screen: wide views use the column fallback", result.stderr)  # tried by itself
        self.assertFalse((out / "map.html").exists())

    def test_the_fallback_layout_is_checked_too(self) -> None:
        result, _, out = render_shape("tangle", Path(self.tmp.name) / "tangle", "--fallback-layout")
        self.assertEqual(result.returncode, 1)
        self.assertIn(TANGLE_PROBLEM, result.stdout)
        self.assertFalse((out / "map.html").exists())

    def test_draw_anyway_draws_with_a_warning(self) -> None:
        result, _, out = render_shape("tangle", Path(self.tmp.name) / "tangle", "--draw-anyway")
        self.assertEqual(result.returncode, 0)
        self.assertIn(TANGLE_PROBLEM, result.stdout)
        self.assertRegex(result.stderr, r"warning: \d+ line check\(s\) failed")
        self.assertTrue((out / "map.html").exists())


def tool_commit() -> str:
    """This checkout's version (the VERSION file) and short commit, with "+changes" when tracked
    files have changes: what `trailhead render` stamps into repo.drawn_by."""
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout.strip()
    commit = git("rev-parse", "--short", "HEAD")
    commit = f"{commit}+changes" if git("status", "--porcelain", "--untracked-files=no") else commit
    return f"v{(ROOT / 'VERSION').read_text('utf-8').strip()} ({commit})"


@NEEDS_NODE
class DrawnByTest(unittest.TestCase):
    """`trailhead render` records which repo-trailhead commit drew a map, in map.json and in
    the page footer, and changes nothing else in the map (D21)."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo, self.work, self.out = prepare("docs-only", Path(self.tmp.name))
        self.path = self.out / "map.json"
        self.path.write_text(json.dumps(json.loads(self.path.read_text("utf-8")), indent=2), "utf-8")

    def render(self) -> dict:
        result = run("render", self.repo, "--work", self.work, "--out", self.out)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(self.path.read_text("utf-8"))

    def test_render_stamps_the_map_and_the_footer(self) -> None:
        before = json.loads(self.path.read_text("utf-8"))
        after = self.render()
        self.assertEqual(after["repo"]["drawn_by"], tool_commit())
        text = self.path.read_text("utf-8")
        self.assertRegex(text, r'"generated_on": "[0-9-]+",\n    "drawn_by": "[^"]+"')
        for stamped in (before, after):
            stamped["repo"].pop("drawn_by", None)
            stamped["repo"].pop("generated_on")
        self.assertEqual(after, before)
        page = (self.out / "map.html").read_text("utf-8")
        self.assertIn(f"Drawn by repo-atlas <code>{tool_commit()}</code>.", page)

    def test_a_map_made_at_an_older_commit_is_redrawn_as_it_is(self) -> None:
        """Once the map is committed, the repo has moved on: render re-draws it with a note,
        while `trailhead check` still asks for a rerun."""
        made = json.loads(self.path.read_text("utf-8"))["repo"]["commit"]
        with (self.repo / "README.md").open("a", encoding="utf-8") as readme:
            readme.write("\nOne more line.\n")
        git(self.repo, "commit", "-q", "-am", "Grow the README")
        self.assertEqual(run("scan", self.repo, "--work", self.work, "--out", self.out).returncode, 0)
        checked = run("check", self.repo, "--work", self.work, "--out", self.out)
        self.assertEqual(checked.returncode, 1)
        self.assertIn("doesn't match facts.json", checked.stdout + checked.stderr)
        result = run("render", self.repo, "--work", self.work, "--out", self.out)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"map.json was made at {made[:7]}", result.stderr)
        self.assertEqual(json.loads(self.path.read_text("utf-8"))["repo"]["commit"], made)

    def test_a_redraw_replaces_an_old_stamp(self) -> None:
        self.render()
        self.path.write_text(self.path.read_text("utf-8").replace(tool_commit(), "0000000"), "utf-8")
        self.assertEqual(self.render()["repo"]["drawn_by"], tool_commit())
        self.assertEqual(self.path.read_text("utf-8").count('"drawn_by"'), 1)


@NEEDS_NODE
class LinkFromPageTest(unittest.TestCase):
    """Every file link is worked out from the folder the page is written to, and `trailhead
    render` stops when one doesn't reach its file from there."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def render_inside(self) -> tuple[Path, Path, Path]:
        """The mixed fixture (its origin is on GitHub), scanned, with its map in the default
        output folder <repo>/docs/repo-atlas; returns repo, work folder and output folder."""
        repo, work, staged = prepare("mixed", Path(self.tmp.name))
        out = repo / "docs" / "repo-atlas"
        out.mkdir(parents=True)
        shutil.copy(staged / "map.json", out / "map.json")
        return repo, work, out

    def test_links_resolve_from_a_page_in_a_nested_folder(self) -> None:
        repo, work, out = self.render_inside()
        result = run("render", repo, "--work", work)
        self.assertEqual(result.returncode, 0, result.stderr)
        links = page_data((out / "map.html").read_text("utf-8"))["links"]
        self.assertGreater(len(links), 5)
        for target, url in links.items():
            with self.subTest(target=target):
                reached = (out / unquote(url.split("#")[0])).resolve()
                self.assertEqual(reached, (repo / target.split("#")[0]).resolve(), url)
        self.assertNotIn("not inside", result.stderr)

    def test_a_page_outside_the_repo_is_flagged(self) -> None:
        repo, work, staged = prepare("mixed", Path(self.tmp.name))
        result = run("render", repo, "--work", work, "--out", staged)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("is not inside", result.stderr)
        self.assertIn("render it where it will live", result.stderr)


class DarkColoursTest(unittest.TestCase):
    """map.css sets the dark colours twice, for the system setting and for the colour switch's
    dark choice; both must set the same values."""

    def test_both_dark_blocks_match(self) -> None:
        css = (ROOT / "skills" / "repo-atlas" / "template" / "map.css").read_text("utf-8")
        chosen = re.search(r':root\[data-theme="dark"\] \{(.*?)\n\}', css, re.S)
        system = re.search(r':root:not\(\[data-theme="light"\]\) \{(.*?)\n  \}', css, re.S)
        self.assertIsNotNone(chosen)
        self.assertIsNotNone(system)

        def values(block: str) -> dict[str, str]:
            return dict(re.findall(r"(--[\w-]+):\s*([^;]+);", block))

        self.assertGreater(len(values(chosen.group(1))), 20)
        self.assertEqual(values(chosen.group(1)), values(system.group(1)))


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
    def test_quiz_me_link_only_with_a_quiz_link(self) -> None:
        links = render.link_targets(self.map, Path("/repo"), Path("/repo/docs/repo-atlas"))
        plain = render.render_page(self.map, self.layout, self.facts, links, LUCIDE)
        self.assertNotIn("Quiz me", plain)
        linked = render.render_page(self.map, self.layout, self.facts, links, LUCIDE, quiz="../repo-quiz/quiz.html")
        self.assertIn('<p class="quiz-link"><a href="../repo-quiz/quiz.html">Quiz me</a></p>', linked)

    def test_quiz_link_needs_the_quiz_page(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            out = repo / "docs" / "repo-atlas"
            self.assertIsNone(render.quiz_link(repo, out))
            page = repo / "docs" / "repo-quiz" / "quiz.html"
            page.parent.mkdir(parents=True)
            page.write_text("<!DOCTYPE html>", "utf-8")
            self.assertEqual(render.quiz_link(repo, out), "../repo-quiz/quiz.html")
            self.assertEqual(render.quiz_link(repo, repo / "scratch map"), "../docs/repo-quiz/quiz.html")

    @unittest.skipUnless(LUCIDE.is_dir(), "icons need `npm ci`")
    def test_repo_text_can_neither_end_the_script_nor_fill_a_placeholder(self) -> None:
        tricky = "Ends </script><b>here</b> and says __CSS__ & __DATA__"
        self.map["nodes"][0]["purpose"] = tricky
        self.map["repo"]["purpose"] = tricky
        links = render.link_targets(self.map, Path("/repo"), Path("/repo/docs/repo-atlas"))
        page = render.render_page(self.map, self.layout, self.facts, links, LUCIDE)
        self.assertNotIn("</script><b>", page)
        self.assertEqual(page.count("</script>"), 3)  # the early colour choice, the data block and the page script
        self.assertEqual(page_data(page)["map"]["nodes"][0]["purpose"], tricky)
        self.assertIn("Ends &lt;/script&gt;&lt;b&gt;here", page)

    @unittest.skipUnless(LUCIDE.is_dir(), "icons need `npm ci`")
    def test_an_outside_box_is_marked_in_the_outline_and_the_image(self) -> None:
        outside = self.map["nodes"][0]
        outside["outside"] = True
        outside.pop("folder", None)
        inside = self.map["nodes"][1]
        links = render.link_targets(self.map, Path("/repo"), Path("/repo/docs/repo-atlas"))
        page = render.render_page(self.map, self.layout, self.facts, links, LUCIDE)
        outline = page.split("<noscript>")[1]
        self.assertIn(f"<strong>{outside['label']}</strong> (outside this repo):", outline)
        self.assertNotIn(f"<strong>{inside['label']}</strong> (outside this repo)", outline)
        self.assertIn('id="key-outside" hidden', page)  # the page's script shows it
        image = render.render_svg(self.map, self.layout, LUCIDE)
        self.assertEqual(image.count('class="box outside"'), 1)
        self.assertEqual(image.count(">outside this repo</text>"), 1)

    def test_svg_names_each_top_screen_box(self) -> None:
        """repo-quiz finds a box in map.svg by its `data-node` id; the group's first rect is the box."""
        image = render.render_svg(self.map, self.layout, LUCIDE)
        for node in self.map["nodes"]:
            self.assertIn(f'data-node="{node["id"]}"><rect class="box', image)

    def test_relative_links_from_the_output_folder(self) -> None:
        links = render.link_targets(self.map, Path("/repo"), Path("/repo/docs/repo-atlas"))
        self.assertEqual(links["README.md"], "../../README.md")
        self.assertEqual(links["docs/reference"], "../reference")

    def test_links_stay_relative_on_github_and_keep_anchors(self) -> None:
        """D23: a map in a GitHub repo links to its files by path too, so the links work in a
        clone, offline and at whatever commit is checked out."""
        self.facts["repo"]["github_url"] = "https://github.com/example-org/handbook"
        self.map["nodes"][1]["quote"]["source"] = "docs/guide.md#safety-talk"
        links = render.link_targets(self.map, Path("/repo"), Path("/repo/docs/repo-atlas"))
        self.assertEqual(links["README.md"], "../../README.md")
        self.assertEqual(links["docs/guide.md#safety-talk"], "../guide.md#safety-talk")
        self.assertFalse([url for url in links.values() if "github.com" in url])

    def test_pages_links_go_to_github_only_outside_docs(self) -> None:
        """D24: Pages serves only docs/, so a file outside it gets a GitHub link at the map's
        commit (tree for a folder, blob for a file, anchor kept); files in docs/ keep none."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "src").mkdir()
            pages = render.pages_links(["README.md#setup", "src", "docs/guide.md", "docs"], repo,
                                       {"kind": "github", "url": "https://github.com/example-org/handbook"}, "abc123")
        self.assertEqual(pages, {
            "README.md#setup": "https://github.com/example-org/handbook/blob/abc123/README.md#setup",
            "src": "https://github.com/example-org/handbook/tree/abc123/src",
        })

    def test_gitlab_pages_links_use_the_dash_marker_and_subgroups(self) -> None:
        """D25: GitLab links put /-/ before blob or tree, and keep subgroups in the path."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "src").mkdir()
            pages = render.pages_links(["README.md#setup", "src", "docs/guide.md"], repo,
                                       {"kind": "gitlab", "url": "https://git.example.com/team/sub/handbook"}, "abc123")
        self.assertEqual(pages, {
            "README.md#setup": "https://git.example.com/team/sub/handbook/-/blob/abc123/README.md#setup",
            "src": "https://git.example.com/team/sub/handbook/-/tree/abc123/src",
        })

    def test_repo_forge_reads_forge_or_an_older_github_url(self) -> None:
        """facts.json version 2 has `forge`; a version 1 file has only `github_url`."""
        gitlab = {"kind": "gitlab", "url": "https://gitlab.com/g/p"}
        self.assertEqual(render.repo_forge({"forge": gitlab, "github_url": None}), gitlab)
        self.assertEqual(render.repo_forge({"github_url": "https://github.com/o/r"}),
                         {"kind": "github", "url": "https://github.com/o/r"})
        self.assertIsNone(render.repo_forge({"forge": None, "github_url": None}))

    def test_footer_links_the_commit_on_gitlab(self) -> None:
        self.facts["repo"]["forge"] = {"kind": "gitlab", "url": "https://gitlab.com/g/p"}
        self.map["repo"]["generated_on"] = "2026-12-18"
        self.assertIn('href="https://gitlab.com/g/p/-/commit/' + "a" * 40 + '"',
                      render.snapshot_html(self.map, self.facts))

    def test_no_pages_links_without_a_forge_or_commit(self) -> None:
        self.assertEqual(render.pages_links(["README.md"], Path("/repo"), None, "abc123"), {})
        self.assertEqual(render.pages_links(["README.md"], Path("/repo"), {"kind": "github", "url": "https://github.com/o/r"}, None), {})

    def test_page_carries_pages_links_and_switches_off_local_files(self) -> None:
        """D25: the page uses the forge links when served from any web address, and keeps
        paths when opened as a file or from localhost."""
        links = render.link_targets(self.map, Path("/repo"), Path("/repo/docs/repo-atlas"))
        pages = {"README.md": "https://github.com/example-org/handbook/blob/abc/README.md"}
        page = render.render_page(self.map, self.layout, self.facts, links, LUCIDE, pages=pages)
        data = json.loads(re.search(r'id="trailhead-data"[^>]*>(.*?)</script>', page, re.S).group(1))
        self.assertEqual(data["pages"], pages)
        self.assertEqual(data["links"], links)
        self.assertIn('location.protocol !== "file:"', page)
        self.assertIn("localhost|.+\\.localhost|127", page)
        self.assertNotIn("github\\.io", page)

    def test_a_link_that_reaches_nothing_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            (repo / "docs").mkdir(parents=True)
            (repo / "README.md").write_text("# Read me\n", "utf-8")
            links = {"README.md": "../README.md", "docs/gone.md": "gone.md",
                     "outside.md": "../../outside.md"}
            (Path(tmp) / "outside.md").write_text("not in the repo\n", "utf-8")
            self.assertEqual(render.broken_links(links, repo, repo / "docs"), ["docs/gone.md", "outside.md"])

    def test_nothing_is_written_when_a_link_reaches_nothing(self) -> None:
        """`trailhead check` stops a map whose sources aren't tracked; this catches the rest,
        such as files gone from disk, before any page is written."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            out = repo / "docs" / "repo-atlas"
            (repo / "README.md").parent.mkdir(parents=True)
            (repo / "README.md").write_text("# Read me\n", "utf-8")
            with self.assertRaisesRegex(render.RenderError, r"file link\(s\) don't resolve from .*docs/guide\.md"):
                render.write_outputs(self.map, self.layout, self.facts, repo, out, LUCIDE)
            self.assertFalse(out.exists())

    def test_snapshot_says_when_the_tree_had_uncommitted_changes(self) -> None:
        self.facts["repo"]["dirty"] = True
        self.assertIn("plus uncommitted changes", render.snapshot_html(self.map, self.facts))

    def test_layout_missing_a_node_is_refused(self) -> None:
        broken = copy.deepcopy(self.layout)
        del broken["screens"]["_root"]["narrow"]["details"]["nodes"]["guide"]
        with self.assertRaisesRegex(render.RenderError, "misses guide"):
            render.check_layout(self.map, broken)

    def test_layout_with_an_arrow_neither_routed_nor_hidden_is_refused(self) -> None:
        broken = copy.deepcopy(self.layout)
        broken["screens"]["_root"]["wide"]["compact"]["edges"][1] = {"index": 1, "points": []}
        with self.assertRaisesRegex(render.RenderError, "no route for arrow 1"):
            render.check_layout(self.map, broken)

    @unittest.skipUnless(LUCIDE.is_dir(), "icons need `npm ci`")
    def test_a_spanning_group_is_noted_and_the_image_leaves_out_its_arrows(self) -> None:
        group = self.map["groups"][2]  # "help": the contributing guide, joined by arrow 2
        group["spans"] = "all"
        layout = copy.deepcopy(self.layout)
        for width in ("wide", "narrow"):
            compact = copy.deepcopy(layout["screens"]["_root"][width]["compact"])
            compact["edges"][2] = {"index": 2, "hidden": True}
            layout["screens"]["_root"][width]["compact"] = compact
        render.check_layout(self.map, layout)  # a hidden arrow needs no route
        image = render.render_svg(self.map, layout, LUCIDE)
        self.assertEqual(image.count('<path class="edge'), len(self.map["edges"]) - 1)
        self.assertEqual(image.count(">Applies to everything below</text>"), 1)
        links = render.link_targets(self.map, Path("/repo"), Path("/repo/docs/repo-atlas"))
        outline = render.render_page(self.map, layout, self.facts, links, LUCIDE).split("<noscript>")[1]
        self.assertIn(f"<li>{group['label']} (applies to everything below)<ul>", outline)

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


    def test_a_path_breaks_only_after_a_separator(self) -> None:
        self.assertEqual(render.wrap_path("wheel_dashboard_snapshot.html", 10, 200),
                         ["wheel_dashboard_", "snapshot.html"])
        self.assertEqual(render.wrap_path("docs/repo-atlas/map.json", 10, 120), ["docs/repo-", "atlas/map.", "json"])

    def test_a_path_piece_longer_than_a_line_starts_a_line_then_breaks(self) -> None:
        self.assertEqual(render.wrap_path("wheel_dashboard.html", 10, 80), ["wheel_", "dashboar", "d.html"])

    def test_footer_names_the_version_or_the_old_commit_stamp(self) -> None:
        self.map["repo"]["drawn_by"] = "v0.2.0 (abc1234)"
        self.assertIn("Drawn by repo-atlas <code>v0.2.0 (abc1234)</code>.", render.generated_html(self.map))
        self.map["repo"]["drawn_by"] = "abc1234"  # drawn before versions were recorded
        self.assertIn("Drawn by repo-atlas at <code>abc1234</code>.", render.generated_html(self.map))
        del self.map["repo"]["drawn_by"]
        self.assertIn("Drawn by repo-atlas.", render.generated_html(self.map))


if __name__ == "__main__":
    unittest.main()
