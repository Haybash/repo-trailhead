"""Tests for the line checks (skills/repo-atlas/scripts/line_checks.py): each measure on small
hand-made layouts, failing and passing, the limits at every level, and the developer command
tools/layout_metrics.py."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from fixture_repos import ROOT

sys.path.insert(0, str(ROOT / "skills" / "repo-atlas" / "scripts"))
sys.path.insert(0, str(ROOT / "tools"))
import layout_metrics
import line_checks as lm

LANE = lm.LANE_SPACING


def view(*edges: tuple[list[list[float]], dict | None]) -> dict:
    """A layout view holding arrows given as (points, label box or None)."""
    return {"edges": [{"index": k, "points": points, "label": label} for k, (points, label) in enumerate(edges)]}


def label_on(x: float, y: float, width: float = 40, height: float = 18) -> dict:
    """A label box centred on (x, y)."""
    return {"x": x - width / 2, "y": y - height / 2, "width": width, "height": height}


class CrossingTest(unittest.TestCase):
    def test_a_plus_is_one_crossing(self) -> None:
        found = lm.measure(view(([[0, 50], [100, 50]], None), ([[50, 0], [50, 100]], None)))
        self.assertEqual(found.crossings, 1)

    def test_lines_meeting_at_an_end_do_not_cross(self) -> None:
        found = lm.measure(view(([[0, 50], [50, 50]], None), ([[50, 0], [50, 100]], None)))
        self.assertEqual(found.crossings, 0)

    def test_parallel_lines_do_not_cross(self) -> None:
        found = lm.measure(view(([[0, 0], [100, 0]], None), ([[0, 30], [100, 30]], None)))
        self.assertEqual(found.crossings, 0)


class BendTest(unittest.TestCase):
    def test_a_z_has_two_bends(self) -> None:
        found = lm.measure(view(([[0, 0], [0, 40], [100, 40], [100, 80]], None)))
        self.assertEqual((found.max_bends, found.over_two_bends), (2, 0))

    def test_a_detour_has_four_bends_and_is_over_the_limit(self) -> None:
        detour = [[0, 0], [0, 30], [-50, 30], [-50, 120], [40, 120], [40, 150]]
        found = lm.measure(view((detour, None)))
        self.assertEqual((found.max_bends, found.over_two_bends), (4, 1))
        problems = lm.view_problems("_root", "wide", "details", view((detour, None)))
        self.assertEqual([(p.measure, p.value, p.limit) for p in problems], [("over_two_bends", 1, 0)])

    def test_points_in_a_straight_run_are_not_bends(self) -> None:
        self.assertEqual(lm.bends([[0, 0], [0, 20], [0, 20], [0, 60]]), 0)


class JogTest(unittest.TestCase):
    def test_a_short_middle_piece_is_a_jog(self) -> None:
        found = lm.measure(view(([[0, 0], [0, 40], [10, 40], [10, 80]], None)))
        self.assertEqual(found.short_jogs, 1)

    def test_a_short_piece_into_a_corner_is_a_jog(self) -> None:
        found = lm.measure(view(([[0, 0], [0, 8], [100, 8], [100, 60]], None)))
        self.assertEqual(found.short_jogs, 1)

    def test_a_short_straight_arrow_is_not_a_jog(self) -> None:
        self.assertEqual(lm.measure(view(([[0, 0], [0, 12]], None))).short_jogs, 0)


class SpacingTest(unittest.TestCase):
    @staticmethod
    def lanes(gap: float) -> dict:
        """Two arrows whose middle pieces (lanes) run side by side `gap` px apart."""
        return view(([[0, 0], [0, 40], [200, 40], [200, 100]], None),
                    ([[20, 0], [20, 40 + gap], [220, 40 + gap], [220, 100]], None))

    def test_lanes_one_lane_apart_are_fine(self) -> None:
        self.assertEqual(lm.measure(self.lanes(LANE)).spacing, 0)

    def test_lanes_too_close_are_a_problem(self) -> None:
        self.assertEqual(lm.measure(self.lanes(LANE - 4)).spacing, 1)

    def test_lanes_unevenly_apart_are_a_problem(self) -> None:
        self.assertEqual(lm.measure(self.lanes(LANE + 6)).spacing, 1)

    def test_lanes_two_lanes_apart_are_not_side_by_side(self) -> None:
        self.assertEqual(lm.measure(self.lanes(2 * LANE)).spacing, 0)

    def test_lines_on_top_of_each_other_are_a_problem(self) -> None:
        found = lm.measure(view(([[0, 50], [100, 50]], None), ([[40, 50], [160, 50]], None)))
        self.assertEqual(found.spacing, 1)

    def test_only_neighbours_are_compared(self) -> None:
        three = view(([[0, 0], [0, 40], [200, 40], [200, 100]], None),
                     ([[30, 0], [30, 40 + LANE], [230, 40 + LANE], [230, 100]], None),
                     ([[60, 0], [60, 40 + 2 * LANE], [260, 40 + 2 * LANE], [260, 100]], None))
        self.assertEqual(lm.measure(three).spacing, 0)

    def test_end_pieces_need_only_a_lane_between_them(self) -> None:
        ends = view(([[0, 0], [0, 100]], None), ([[LANE + 6, 0], [LANE + 6, 100]], None))
        self.assertEqual(lm.measure(ends).spacing, 0)


class LabelTest(unittest.TestCase):
    def test_a_label_on_its_own_line_is_fine(self) -> None:
        found = lm.measure(view(([[0, 50], [200, 50]], label_on(100, 50))))
        self.assertEqual((found.labels_off_line, found.labels_near_other), (0, 0))

    def test_a_label_away_from_its_line_is_off_it(self) -> None:
        found = lm.measure(view(([[0, 50], [200, 50]], label_on(100, 80))))
        self.assertEqual(found.labels_off_line, 1)

    def test_a_label_another_line_runs_through_is_nearer_that_line(self) -> None:
        found = lm.measure(view(([[0, 50], [200, 50]], label_on(100, 50)), ([[100, 0], [100, 100]], None)))
        self.assertEqual(found.labels_near_other, 1)

    def test_a_line_running_along_a_label_edge_is_too_near(self) -> None:
        # the label spans y 41..59 on its own line; another line runs 5 px below its edge
        found = lm.measure(view(([[0, 50], [200, 50]], label_on(100, 50)), ([[0, 64], [200, 64]], None)))
        self.assertEqual(found.labels_near_other, 1)
        clear = lm.measure(view(([[0, 50], [200, 50]], label_on(100, 50)), ([[0, 68], [200, 68]], None)))
        self.assertEqual(clear.labels_near_other, 0)  # 9 px away: at least LABEL_GAP

    def test_a_label_beside_its_lane_with_room_is_fine(self) -> None:
        beside = {"x": 50, "y": 41, "width": 47, "height": 18}  # ends 3 px left of its lane at x=100
        other = [[100 - 20, 0], [100 - 20, 30]]  # another line, but above the label
        found = lm.measure(view(([[100, 0], [100, 100]], beside), (other, None)))
        self.assertEqual((found.labels_off_line, found.labels_near_other), (0, 0))


def rows(*bands: tuple[float, float], arrows: tuple[list[list[float]], ...] = ()) -> dict:
    """A view with one band and one box per row, top to bottom, each band given as (x, width),
    and the arrows given as point lists."""
    groups, nodes = {}, {}
    for k, (x, width) in enumerate(bands):
        groups[f"g{k}"] = {"x": x, "y": k * 200, "width": width, "height": 100}
        nodes[f"n{k}"] = {"x": x + 10, "y": k * 200 + 30, "width": width - 20, "height": 60}
    return {**view(*((points, None) for points in arrows)), "groups": groups, "nodes": nodes}


class BalanceTest(unittest.TestCase):
    def test_rows_centred_under_the_widest_are_fine(self) -> None:
        found = lm.measure(rows((0, 1000), (300, 400), (250, 500)))
        self.assertEqual((found.rows_past_widest, found.rows_off_centre), (0, 0))

    def test_a_row_sticking_out_past_the_widest_is_a_problem(self) -> None:
        found = lm.measure(rows((0, 1000), (700, 400)))
        self.assertEqual(found.rows_past_widest, 1)
        problems = lm.view_problems("_root", "wide", "compact", rows((0, 1000), (700, 400)), lm.BALANCE)
        self.assertIn("rows_past_widest", [p.measure for p in problems])

    def test_a_row_under_one_half_is_off_centre(self) -> None:
        lopsided = rows((0, 1000), (550, 400))  # centre 750, the widest's 500
        self.assertEqual((lm.measure(lopsided).rows_past_widest, lm.measure(lopsided).rows_off_centre), (0, 1))
        problems = lm.view_problems("_root", "wide", "compact", lopsided, lm.BALANCE)
        self.assertEqual([(p.measure, p.value) for p in problems], [("rows_off_centre", 1)])
        self.assertIn("rows off centre 1, limit 0", str(problems[0]))

    def test_balance_never_fails_the_line_checks(self) -> None:
        """A row may sit off centre where that keeps an arrow straighter, so `trailhead render`
        reports balance but still draws the map."""
        lopsided = rows((0, 1000), (550, 400), (700, 400))
        layout = {"screens": {"_root": {width: {"compact": lopsided} for width in ("wide", "narrow")}}}
        self.assertEqual(lm.layout_problems(layout), [])
        self.assertEqual(len(lm.scored_problems(layout)), 4)  # 2 balance measures on each width

    def test_a_row_a_little_off_centre_is_fine(self) -> None:
        found = lm.measure(rows((0, 1000), (300 + lm.CENTRE_TOLERANCE, 400)))
        self.assertEqual(found.rows_off_centre, 0)

    def test_a_straight_arrow_holds_a_row_off_centre(self) -> None:
        # the arrow runs straight down from the centred row's box (x 10-110) to the lower one
        held = rows((0, 1000), (0, 400), (0, 1000), arrows=([[60, 90], [60, 230]],))
        self.assertEqual(lm.measure(held).rows_off_centre, 0)

    def test_a_bent_arrow_does_not_hold_a_row(self) -> None:
        bent = rows((0, 1000), (0, 400), arrows=([[500, 90], [500, 150], [60, 150], [60, 230]],))
        self.assertEqual(lm.measure(bent).rows_off_centre, 1)


def boxes_view(*edges: list[list[float]]) -> dict:
    """Three boxes, a, b and c, in a row 100 px apart, in bands "left" (a and b) and "right" (c),
    with the arrows given as point lists."""
    nodes = {"a": {"x": 0, "y": 100, "width": 100, "height": 60},
             "b": {"x": 200, "y": 100, "width": 100, "height": 60},
             "c": {"x": 400, "y": 100, "width": 100, "height": 60}}
    groups = {"left": {"x": -16, "y": 70, "width": 332, "height": 106},
              "right": {"x": 384, "y": 70, "width": 132, "height": 106}}
    return {**view(*((points, None) for points in edges)), "nodes": nodes, "groups": groups}


class BoxOverlapTest(unittest.TestCase):
    """An arrow never passes through, or within BOX_CLEAR of, a box it doesn't connect to."""

    def test_an_arrow_through_another_box_counts(self) -> None:
        found = lm.measure(boxes_view([[100, 130], [400, 130]]))  # a to c, through b
        self.assertEqual((found.box_overlaps, found.involved["box_overlaps"]), (1, {0}))

    def test_an_arrow_along_a_box_edge_counts(self) -> None:
        along = [[50, 160], [50, 160 + lm.BOX_CLEAR - 3], [450, 160 + lm.BOX_CLEAR - 3], [450, 160]]
        self.assertEqual(lm.measure(boxes_view(along)).box_overlaps, 1)  # runs 5 px under b

    def test_an_arrow_clear_of_the_boxes_between_is_fine(self) -> None:
        under = [[50, 160], [50, 160 + lm.BOX_CLEAR], [450, 160 + lm.BOX_CLEAR], [450, 160]]
        self.assertEqual(lm.measure(boxes_view(under)).box_overlaps, 0)

    def test_an_arrow_touches_its_own_boxes(self) -> None:
        self.assertEqual(lm.measure(boxes_view([[100, 130], [200, 130]])).box_overlaps, 0)

    def test_it_is_a_line_rule(self) -> None:
        problems = lm.view_problems("_root", "wide", "compact", boxes_view([[100, 130], [400, 130]]))
        self.assertEqual([(p.measure, p.value, p.limit) for p in problems], [("box_overlaps", 1, 0)])


class BandCrossingTest(unittest.TestCase):
    """An arrow that passes through a band holding neither of its boxes crosses it; it is scored
    and reported, never a line-rule failure."""

    @staticmethod
    def through_right() -> dict:
        """a (band "left") up, across above the bands and down through band "right", 10 px right
        of c, into box d below, which no band holds."""
        crossing = boxes_view([[50, 100], [50, 40], [510, 40], [510, 300]])
        crossing["nodes"]["d"] = {"x": 460, "y": 300, "width": 100, "height": 60}
        return crossing

    def test_crossing_a_band_it_doesnt_feed_counts(self) -> None:
        found = lm.measure(self.through_right())
        self.assertEqual((found.band_crossings, found.box_overlaps), (1, 0))

    def test_its_own_band_is_not_crossed(self) -> None:
        self.assertEqual(lm.measure(boxes_view([[100, 130], [200, 130]])).band_crossings, 0)

    def test_it_is_scored_never_a_line_rule(self) -> None:
        self.assertEqual(lm.view_problems("_root", "wide", "compact", self.through_right()), [])
        scored = lm.view_problems("_root", "wide", "compact", self.through_right(), lm.SCORED)
        self.assertEqual([p.measure for p in scored], ["band_crossings"])


def hover_map() -> dict:
    """A map whose spanning box "rules" has two arrows, and whose boxes a and b one each way."""
    return {"groups": [{"id": "rules-g", "spans": "all"}, {"id": "main"}],
            "nodes": [{"id": "rules", "group": "rules-g"}, {"id": "a", "group": "main"}, {"id": "b", "group": "main"}],
            "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "a"}, {"from": "rules", "to": "a"},
                      {"from": "rules", "to": "b"}]}


class HoverViewTest(unittest.TestCase):
    """Each box's hover view holds the arrows the page shows at full strength for it, and the
    line checks measure it on its own."""

    def test_a_box_shows_its_own_arrows_and_a_spanning_box_its_reveal_routes(self) -> None:
        self.assertEqual(lm.focus_sets(hover_map()), {"rules": [2, 3], "a": [0, 1], "b": [0, 1]})

    def test_a_hover_view_draws_reveal_routes(self) -> None:
        layout_view = {"edges": [{"index": 0, "points": [[0, 0], [0, 50]]},
                                 {"index": 2, "hidden": True, "reveal": [[9, 0], [9, 90]], "label": None}]}
        shown = lm.hover_view(layout_view, [2])
        self.assertEqual(shown["edges"], [{"index": 2, "points": [[9, 0], [9, 90]], "label": None}])

    def test_crossings_are_limited_by_the_arrows_a_hover_view_shows(self) -> None:
        # four arrows and one crossing (between 0 and 1) are fine on the view, but box a shows
        # only arrows 0 and 1, so that crossing is over its limit
        crossing = view(([[0, 50], [100, 50]], None), ([[50, 0], [50, 100]], None),
                        ([[300, 0], [300, 100]], None), ([[340, 0], [340, 100]], None))
        layout = {"screens": {"_root": {width: {"compact": crossing} for width in ("wide", "narrow")}}}
        self.assertEqual(lm.layout_problems(layout), [])
        problems = lm.layout_problems(layout, hover_map())
        self.assertEqual({(p.width, p.focus, p.measure) for p in problems},
                         {(width, box, "crossings") for width in ("wide", "narrow") for box in ("a", "b")})
        self.assertIn("top screen, wide, Overview, a hovered: crossings 1, limit 0", str(problems[0]))

    def test_a_layout_with_a_screen_the_map_lacks_is_refused(self) -> None:
        layout = {"screens": {"_root": {w: {"compact": view()} for w in ("wide", "narrow")},
                              "kit": {w: {"compact": view()} for w in ("wide", "narrow")}}}
        with self.assertRaises(lm.LineCheckError):
            lm.layout_problems(layout, hover_map())


def plus(count: int) -> dict:
    """A view of `count` short level arrows, each crossed by one vertical arrow: `count`
    crossings among 2 * count arrows."""
    routes = []
    for k in range(count):
        routes += [([[k * 100, 50], [k * 100 + 80, 50]], None), ([[k * 100 + 40, 0], [k * 100 + 40, 100]], None)]
    return {**view(*routes), "edges_raw": routes}


def layout_of(wide_details: dict | None = None, top: dict | None = None, sub: dict | None = None) -> dict:
    """A layout whose views are all empty but the ones given."""
    def screen(compact: dict | None, details: dict | None) -> dict:
        return {width: {"compact": compact or view(), "details": details or view()} for width in ("wide", "narrow")}
    screens = {"_root": screen(top, wide_details)}
    if sub is not None:
        screens["kit"] = screen(sub, None)
    return {"screens": screens}


class LimitTest(unittest.TestCase):
    def test_a_clean_view_has_no_problems(self) -> None:
        clean = view(([[0, 0], [0, 40], [100, 40], [100, 80]], label_on(50, 40)))
        self.assertEqual(lm.view_problems("_root", "wide", "compact", clean), [])

    def test_one_crossing_among_two_arrows_is_over_the_limit(self) -> None:
        problems = lm.view_problems("_root", "wide", "compact", plus(1))
        self.assertEqual([(p.measure, p.value, p.limit) for p in problems], [("crossings", 1, 0)])
        self.assertIn("top screen, wide, Overview: crossings 1, limit 0, 1 over", str(problems[0]))
        self.assertEqual(problems[0].arrows, (0, 1))  # the two arrows that cross

    def test_a_problem_names_only_the_arrows_it_counted(self) -> None:
        bent = view(([[0, 0], [0, 30], [-50, 30], [-50, 120], [40, 120], [40, 150]], None),
                    ([[300, 0], [300, 100]], None))
        problems = lm.view_problems("kit", "narrow", "details", bent)
        self.assertEqual([(p.measure, p.arrows) for p in problems], [("over_two_bends", (0,))])

    def test_crossings_may_grow_with_the_arrows_on_every_view(self) -> None:
        per = lm.LIMITS["crossings"].per_arrows
        spare = [([[1000 + 30 * k, 0], [1000 + 30 * k, 100]], None) for k in range(per - 2)]
        one_in_per = view(*plus(1)["edges_raw"], *spare)  # per arrows, 1 crossing: allowed
        self.assertEqual(lm.view_problems("_root", "wide", "details", one_in_per), [])
        self.assertEqual(lm.view_problems("kit", "narrow", "compact", one_in_per), [])
        tangle = plus(per)  # 2 * per arrows and per crossings: 2 allowed
        problems = lm.view_problems("_root", "narrow", "details", tangle)
        self.assertEqual([(p.measure, p.value, p.limit) for p in problems], [("crossings", per, 2)])
        self.assertEqual(lm.view_problems("_root", "wide", "compact", one_in_per), [])  # the top Overview too

    def test_the_other_limits_are_zero_at_every_level(self) -> None:
        for key, rule in lm.LIMITS.items():
            if key != "crossings":
                with self.subTest(measure=key):
                    self.assertEqual((rule.fixed, rule.per_arrows), (0, None))
                    self.assertTrue(rule.reason)

    def test_layout_problems_cover_every_screen_width_and_level(self) -> None:
        bad = view(([[0, 0], [0, 30], [-50, 30], [-50, 120], [40, 120], [40, 150]], None))
        problems = lm.layout_problems(layout_of(wide_details=bad, sub=bad))
        self.assertEqual({(p.screen, p.width, p.level) for p in problems},
                         {("_root", "wide", "details"), ("_root", "narrow", "details"),
                          ("kit", "wide", "compact"), ("kit", "narrow", "compact")})

    def test_a_layout_without_the_top_screen_is_refused(self) -> None:
        with self.assertRaises(lm.LineCheckError):
            lm.layout_problems({"screens": {}})


class CommandTest(unittest.TestCase):
    def run_main(self, layout: object) -> tuple[int, str, str]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "layout.json"
            path.write_text(json.dumps(layout) if not isinstance(layout, str) else layout, "utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = layout_metrics.main([str(path)])
        return code, out.getvalue(), err.getvalue()

    def test_clean_layout_exits_0(self) -> None:
        clean = view(([[0, 0], [0, 80]], label_on(0, 40)))
        code, out, _ = self.run_main({"screens": {"_root": {"wide": {"compact": clean}, "narrow": {"compact": clean}}}})
        self.assertEqual(code, 0)
        self.assertIn("_root wide compact: 1 arrows, 0 crossings", out)

    def test_problems_exit_1(self) -> None:
        crossing = view(([[0, 50], [100, 50]], None), ([[50, 0], [50, 100]], None),
                        ([[20, 0], [20, 100]], None))
        code, out, _ = self.run_main({"screens": {"_root": {"wide": {"compact": crossing}, "narrow": {"compact": view()}}}})
        self.assertEqual(code, 1)
        self.assertIn("problem: top screen, wide, Overview: crossings 2, limit 0", out)

    def test_unreadable_layout_exits_2(self) -> None:
        code, _, err = self.run_main("{not json")
        self.assertEqual(code, 2)
        self.assertIn("can't read", err)


if __name__ == "__main__":
    unittest.main()
