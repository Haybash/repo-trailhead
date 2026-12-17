"""Tests for skills/repo-quiz/scripts/render_quiz.py, check_quiz.split_problems and
`trailhead quiz render`."""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fixture_repos import FIXTURES, ROOT, make_fixture_repo

sys.path.insert(0, str(ROOT / "shared" / "scan"))
sys.path.insert(0, str(ROOT / "skills" / "repo-atlas" / "scripts"))
sys.path.insert(0, str(ROOT / "skills" / "repo-quiz" / "scripts"))
import check_quiz
import render_quiz
import scan

MAP = json.loads((FIXTURES / "map_mixed.json").read_text("utf-8"))
DATA = render_quiz.re.compile(r'<script type="application/json" id="quiz-data">(.*?)</script>', render_quiz.re.S)


def made_svg(node_ids: list[str]) -> str:
    """A small map.svg in render.py's shape: one named box per id, and dark colours."""
    groups = "".join(
        f'<g class="t1" data-node="{node_id}"><rect class="box" x="{10 + 200 * i}" y="20" width="180" height="60" rx="10"/>'
        f'<rect class="tile" x="0" y="0" width="32" height="32"/></g>'
        for i, node_id in enumerate(node_ids)
    )
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{200 * len(node_ids) + 20}" height="100" '
            f'viewBox="0 0 {200 * len(node_ids) + 20} 100"><style>.box{{fill:white}}'
            f'@media (prefers-color-scheme:dark){{.box{{fill:black}}}}</style>{groups}</svg>\n')


SVG = made_svg([node["id"] for node in MAP["nodes"]])


def good_bank() -> dict:
    bank = json.loads((FIXTURES / "quiz_mixed.json").read_text("utf-8"))
    bank["atlas"] = {"commit": MAP["repo"]["commit"], "structure_hash": check_quiz.structure_hash(MAP)}
    return bank


def setUpModule() -> None:
    global TRACKED
    with tempfile.TemporaryDirectory() as tmp:
        TRACKED = scan.tracked_paths(make_fixture_repo("mixed", Path(tmp)))


class SplitProblemsTests(unittest.TestCase):
    """split_problems sorts the bank's own problems from each question's."""

    def test_good_bank_has_none(self) -> None:
        self.assertEqual(check_quiz.split_problems(good_bank(), MAP, TRACKED, set()), ([], {}))

    def test_a_broken_question_is_filed_under_its_index(self) -> None:
        bank = good_bank()
        bank["questions"][1]["claim"]["doc"] = "README.md"
        bank_problems, by_question = check_quiz.split_problems(bank, MAP, TRACKED, set())
        self.assertEqual(bank_problems, [])
        self.assertEqual(list(by_question), [1])
        self.assertIn("claim doesn't hold", by_question[1][0])

    def test_a_broken_note_belongs_to_the_bank(self) -> None:
        bank = good_bank()
        bank["note"] = "hand made"
        bank_problems, by_question = check_quiz.split_problems(bank, MAP, TRACKED, set())
        self.assertEqual(len(bank_problems), 1)
        self.assertIn("note", bank_problems[0])
        self.assertEqual(by_question, {})


class RenderQuizTests(unittest.TestCase):
    """The page's data, from the fixture bank."""

    def page_data(self, questions: list[dict] | None = None) -> dict:
        page = render_quiz.render_page(questions or good_bank()["questions"], MAP, SVG, Path("/repo"),
                                       Path("/repo/docs/repo-quiz"), Path("/repo/docs/repo-atlas"))
        return json.loads(DATA.search(page).group(1))

    def test_box_positions_read_each_named_box(self) -> None:
        width, height, boxes = render_quiz.box_positions(SVG)
        self.assertEqual((width, height), (1020.0, 100.0))
        self.assertEqual(boxes["pipeline"], {"x": 210.0, "y": 20.0, "width": 180.0, "height": 60.0})

    def test_an_svg_without_box_names_is_refused(self) -> None:
        with self.assertRaisesRegex(render_quiz.QuizRenderError, "re-draw the atlas"):
            render_quiz.box_positions(SVG.replace("data-node", "data-other"))

    def test_themed_images_force_each_colour_set(self) -> None:
        images = render_quiz.themed_images(SVG)
        light = render_quiz.base64.b64decode(images["light"].split(",", 1)[1]).decode()
        dark = render_quiz.base64.b64decode(images["dark"].split(",", 1)[1]).decode()
        self.assertIn("@media not all{", light)
        self.assertIn("@media all{", dark)
        self.assertNotIn("prefers-color-scheme", light + dark)

    def test_box_options_show_labels_and_paths_stay_paths(self) -> None:
        questions = {q["id"]: q for q in self.page_data()["questions"]}
        owner = questions["q-clean-owner"]
        self.assertEqual(owner["options"][owner["answer"]], "Clean")
        self.assertFalse(owner["path_options"])
        doc = questions["q-runner-doc"]
        self.assertEqual(doc["options"][doc["answer"]], "docs/running.md")
        self.assertTrue(doc["path_options"])

    def test_a_sub_map_box_highlights_its_top_screen_box(self) -> None:
        questions = {q["id"]: q for q in self.page_data()["questions"]}
        self.assertEqual(questions["q-clean-owner"]["highlight"], "pipeline")
        self.assertEqual(questions["q-clean-owner"]["inside"], "Cleaning pipeline")
        self.assertEqual(questions["q-runner-doc"]["highlight"], "runner")
        self.assertIsNone(questions["q-runner-doc"]["inside"])

    def test_sources_link_from_the_quiz_folder(self) -> None:
        questions = {q["id"]: q for q in self.page_data()["questions"]}
        self.assertEqual(questions["q-runner-doc"]["sources"], [{"path": "docs/running.md", "url": "../running.md"}])
        self.assertEqual(self.page_data()["atlas"], "../repo-atlas/map.html")

    def test_repo_text_cannot_end_the_data_script(self) -> None:
        questions = copy.deepcopy(good_bank()["questions"])
        questions[0]["prompt"] = "</script><script>alert(1)</script>"
        page = render_quiz.render_page(questions, MAP, SVG, Path("/repo"), Path("/repo/docs/repo-quiz"),
                                       Path("/repo/docs/repo-atlas"))
        self.assertNotIn("<script>alert", page)
        self.assertEqual(self.page_data(questions)["questions"][0]["prompt"], questions[0]["prompt"])

    def test_a_level_without_questions_gets_no_page(self) -> None:
        questions = [q for q in good_bank()["questions"] if q["level"] != "maintainer"]
        with self.assertRaisesRegex(render_quiz.QuizRenderError, "maintainer"):
            self.page_data(questions)


class QuizRenderCommandTests(unittest.TestCase):
    """`trailhead quiz render` on a fixture repo with its atlas and bank in place."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo = make_fixture_repo("mixed", self.tmp)
        atlas = self.repo / "docs" / "repo-atlas"
        atlas.mkdir(parents=True)
        (atlas / "map.json").write_text(json.dumps(MAP), encoding="utf-8")
        (atlas / "map.svg").write_text(SVG, encoding="utf-8")
        self.quiz_dir = self.repo / "docs" / "repo-quiz"
        self.quiz_dir.mkdir(parents=True)
        self.page = self.quiz_dir / "quiz.html"

    def run_render(self, bank: dict) -> subprocess.CompletedProcess:
        (self.quiz_dir / "quiz.json").write_text(json.dumps(bank), encoding="utf-8")
        return subprocess.run([sys.executable, str(ROOT / "trailhead"), "quiz", "render", str(self.repo)],
                              capture_output=True, text=True, check=False)

    def shown_ids(self) -> list[str]:
        data = json.loads(DATA.search(self.page.read_text("utf-8")).group(1))
        return [q["id"] for q in data["questions"]]

    def test_good_bank_writes_the_page(self) -> None:
        result = self.run_render(good_bank())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.shown_ids(), [q["id"] for q in good_bank()["questions"]])
        self.assertNotIn("dropped", result.stderr)

    def test_a_failing_question_is_dropped_and_named(self) -> None:
        bank = good_bank()
        bank["questions"].append(copy.deepcopy(bank["questions"][0]) | {"id": "q-extra", "answer": 1})
        result = self.run_render(bank)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("dropped q-extra:", result.stderr)
        self.assertIn("dropped 1 failing question(s)", result.stderr)
        self.assertNotIn("q-extra", self.shown_ids())

    def test_a_broken_bank_writes_nothing(self) -> None:
        bank = good_bank()
        bank["schema_version"] = 99
        result = self.run_render(bank)
        self.assertEqual(result.returncode, 1)
        self.assertIn("nothing was written", result.stderr)
        self.assertFalse(self.page.exists())

    def test_a_level_emptied_by_drops_writes_nothing(self) -> None:
        bank = good_bank()
        maintainer = next(q for q in bank["questions"] if q["level"] == "maintainer")
        maintainer["claim"]["to"] = maintainer["claim"]["from"]
        result = self.run_render(bank)
        self.assertEqual(result.returncode, 2)  # the command can't run, as for any CommandError
        self.assertIn("the maintainer level(s) have no questions", result.stderr)
        self.assertFalse(self.page.exists())

    def test_a_missing_map_picture_is_named(self) -> None:
        (self.repo / "docs" / "repo-atlas" / "map.svg").unlink()
        result = self.run_render(good_bank())
        self.assertEqual(result.returncode, 2)  # the command can't run, as for any CommandError
        self.assertIn("map.svg", result.stderr)
        self.assertFalse(self.page.exists())


if __name__ == "__main__":
    unittest.main()
