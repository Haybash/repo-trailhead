"""Tests for skills/repo-quiz/scripts/render_quiz.py, check_quiz.split_problems and
`trailhead quiz render`, including its atlas re-draw with the "Quiz me" link (Q2)."""

from __future__ import annotations

import copy
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fixture_repos import FIXTURES, ROOT, git, make_fixture_repo

sys.path.insert(0, str(ROOT / "shared" / "scan"))
sys.path.insert(0, str(ROOT / "skills" / "repo-atlas" / "scripts"))
sys.path.insert(0, str(ROOT / "skills" / "repo-quiz" / "scripts"))
import check_quiz
import render_quiz
import scan

TRAILHEAD = ROOT / "trailhead"
HAS_NODE = shutil.which("node") is not None and (ROOT / "node_modules" / "lucide-static").is_dir()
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

    def test_sources_outside_docs_get_a_pages_link(self) -> None:
        """D24: with a GitHub address, a source outside docs/ also carries its GitHub link at
        the map's commit; a source inside docs/ doesn't, since Pages serves it."""
        page = render_quiz.render_page(good_bank()["questions"], MAP, SVG, Path("/repo"),
                                       Path("/repo/docs/repo-quiz"), Path("/repo/docs/repo-atlas"),
                                       forge={"kind": "github", "url": "https://github.com/example-org/pipeline"})
        questions = {q["id"]: q for q in json.loads(DATA.search(page).group(1))["questions"]}
        commit = render_quiz.quote(MAP["repo"]["commit"])  # the fixture's commit is a placeholder
        clean = questions["q-clean-owner"]["sources"][0]
        self.assertEqual(clean["path"], "src/pipeline/clean.py")
        self.assertEqual(clean["url"], "../../src/pipeline/clean.py")
        self.assertEqual(clean["pages"], f"https://github.com/example-org/pipeline/blob/{commit}/src/pipeline/clean.py")
        self.assertNotIn("pages", questions["q-runner-doc"]["sources"][0])

    def test_gitlab_sources_get_gitlab_links(self) -> None:
        """D25: on GitLab, a source outside docs/ links to /-/blob/ at the map's commit."""
        page = render_quiz.render_page(good_bank()["questions"], MAP, SVG, Path("/repo"),
                                       Path("/repo/docs/repo-quiz"), Path("/repo/docs/repo-atlas"),
                                       forge={"kind": "gitlab", "url": "https://git.example.com/team/sub/pipeline"})
        questions = {q["id"]: q for q in json.loads(DATA.search(page).group(1))["questions"]}
        commit = render_quiz.quote(MAP["repo"]["commit"])
        self.assertEqual(questions["q-clean-owner"]["sources"][0]["pages"],
                         f"https://git.example.com/team/sub/pipeline/-/blob/{commit}/src/pipeline/clean.py")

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


def run_trailhead(*args: object) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TRAILHEAD), *map(str, args)],
                          capture_output=True, text=True, check=False)


@unittest.skipUnless(HAS_NODE, "the atlas re-draw needs Node.js, and the page `npm ci`")
class QuizRenderCommandTests(unittest.TestCase):
    """`trailhead quiz render` on a fixture repo, scanned, with its atlas drawn by `trailhead
    render` and the bank in place."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo = make_fixture_repo("mixed", self.tmp)
        self.work = self.tmp / "work"
        scanned = run_trailhead("scan", self.repo, "--work", self.work)
        self.assertEqual(scanned.returncode, 0, scanned.stderr)
        self.atlas = self.repo / "docs" / "repo-atlas"
        self.atlas.mkdir(parents=True)
        map_data = copy.deepcopy(MAP)
        map_data["repo"]["commit"] = json.loads((self.work / "facts.json").read_text("utf-8"))["repo"]["commit"]
        (self.atlas / "map.json").write_text(json.dumps(map_data), encoding="utf-8")
        drawn = run_trailhead("render", self.repo, "--work", self.work)
        self.assertEqual(drawn.returncode, 0, drawn.stderr)
        self.assertNotIn("Quiz me", self.atlas_page())
        self.quiz_dir = self.repo / "docs" / "repo-quiz"
        self.quiz_dir.mkdir(parents=True)
        self.page = self.quiz_dir / "quiz.html"

    def atlas_page(self) -> str:
        return (self.atlas / "map.html").read_text("utf-8")

    def run_render(self, bank: dict) -> subprocess.CompletedProcess:
        (self.quiz_dir / "quiz.json").write_text(json.dumps(bank), encoding="utf-8")
        return run_trailhead("quiz", "render", self.repo, "--work", self.work)

    def shown_ids(self) -> list[str]:
        data = json.loads(DATA.search(self.page.read_text("utf-8")).group(1))
        return [q["id"] for q in data["questions"]]

    def test_good_bank_writes_the_page(self) -> None:
        result = self.run_render(good_bank())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.shown_ids(), [q["id"] for q in good_bank()["questions"]])
        self.assertNotIn("dropped", result.stderr)

    def test_open_map_versions_the_redrawn_page_and_is_stable_on_rerun(self) -> None:
        (self.quiz_dir / "quiz.json").write_text(json.dumps(good_bank()), "utf-8")
        args = ("quiz", "render", self.repo, "--work", self.work)
        before = self.atlas_page()
        result = run_trailhead(*args, "--version-links")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(self.atlas_page(), before)
        version = hashlib.sha256((self.atlas / "map.html").read_bytes()).hexdigest()[:16]
        first = self.page.read_text("utf-8")
        self.assertEqual(json.loads(DATA.search(first).group(1))["atlas"], f"../repo-atlas/map.html?v={version}")
        self.assertEqual(run_trailhead(*args, "--version-links").returncode, 0)
        self.assertEqual(self.page.read_text("utf-8"), first)
        self.assertEqual(run_trailhead(*args).returncode, 0)
        self.assertEqual(json.loads(DATA.search(self.page.read_text("utf-8")).group(1))["atlas"], "../repo-atlas/map.html")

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

    def test_the_atlas_is_redrawn_with_a_quiz_link(self) -> None:
        before = (self.atlas / "map.json").read_text("utf-8")
        result = self.run_render(good_bank())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("re-drawing the atlas", result.stderr)
        self.assertNotIn("gets no", result.stderr)
        self.assertIn('<p class="quiz-link"><a href="../repo-quiz/quiz.html">Quiz me</a></p>', self.atlas_page())
        after = json.loads((self.atlas / "map.json").read_text("utf-8"))
        for key in ("groups", "nodes", "edges"):
            self.assertEqual(after[key], json.loads(before)[key], key)

    def test_a_map_made_at_an_older_commit_is_redrawn_with_the_link(self) -> None:
        with (self.repo / "README.md").open("a", encoding="utf-8") as readme:
            readme.write("\nMore words.\n")
        git(self.repo, "add", "README.md")
        git(self.repo, "commit", "-q", "-m", "later work")
        scanned = run_trailhead("scan", self.repo, "--work", self.work)
        self.assertEqual(scanned.returncode, 0, scanned.stderr)
        result = self.run_render(good_bank())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("re-drawing it as it is", result.stderr)
        self.assertIn('<p class="quiz-link"><a href="../repo-quiz/quiz.html">Quiz me</a></p>', self.atlas_page())

    def test_a_quiz_elsewhere_is_told_it_gets_no_link(self) -> None:
        elsewhere = self.tmp / "scratch-quiz"
        elsewhere.mkdir()
        (elsewhere / "quiz.json").write_text(json.dumps(good_bank()), encoding="utf-8")
        result = run_trailhead("quiz", "render", self.repo, "--work", self.work, "--out", elsewhere)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("gets no \"Quiz me\" link", result.stderr)
        self.assertNotIn("Quiz me", self.atlas_page())

    def test_no_page_means_no_redraw_and_no_link(self) -> None:
        bank = good_bank()
        bank["schema_version"] = 99
        self.run_render(bank)
        self.assertNotIn("Quiz me", self.atlas_page())

    def test_a_failed_redraw_says_the_quiz_page_was_written(self) -> None:
        (self.work / "facts.json").unlink()
        result = self.run_render(good_bank())
        self.assertEqual(result.returncode, 2)
        self.assertTrue(self.page.exists())
        self.assertIn("quiz.html was written, but the atlas wasn't re-drawn", result.stderr)
        self.assertIn("run `trailhead scan` first", result.stderr)

    def test_a_missing_map_picture_is_named(self) -> None:
        (self.repo / "docs" / "repo-atlas" / "map.svg").unlink()
        result = self.run_render(good_bank())
        self.assertEqual(result.returncode, 2)  # the command can't run, as for any CommandError
        self.assertIn("map.svg", result.stderr)
        self.assertFalse(self.page.exists())


if __name__ == "__main__":
    unittest.main()
