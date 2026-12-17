"""Tests for skills/repo-quiz/scripts/check_quiz.py and `trailhead quiz check`."""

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
import scan

MAP = json.loads((FIXTURES / "map_mixed.json").read_text("utf-8"))


def setUpModule() -> None:
    """List the mixed fixture's tracked files once; every test checks a variant of its good bank."""
    global TRACKED, GOOD
    with tempfile.TemporaryDirectory() as tmp:
        TRACKED = scan.tracked_paths(make_fixture_repo("mixed", Path(tmp)))
    GOOD = good_bank()


def good_bank() -> dict:
    """The fixture bank, recording the fixture map as its atlas."""
    bank = json.loads((FIXTURES / "quiz_mixed.json").read_text("utf-8"))
    bank["atlas"] = {"commit": MAP["repo"]["commit"], "structure_hash": check_quiz.structure_hash(MAP)}
    return bank


def question(bank: dict, qid: str) -> dict:
    return next(q for q in bank["questions"] if q["id"] == qid)


class CheckQuizTests(unittest.TestCase):
    """Each broken bank gives exactly the expected problem."""

    def problems(self, qid: str | None, mutate, allowed: set[str] | None = None) -> list[str]:
        bank = copy.deepcopy(GOOD)
        mutate(question(bank, qid) if qid else bank)
        return check_quiz.check_quiz(bank, MAP, TRACKED, allowed or set())

    def assertOnly(self, problems: list[str], *expected: str) -> None:
        self.assertEqual(len(problems), len(expected), problems)
        for problem, text in zip(problems, expected):
            self.assertIn(text, problem)

    def test_good_bank_passes(self) -> None:
        self.assertEqual(check_quiz.check_quiz(GOOD, MAP, TRACKED, set()), [])

    # Format.

    def test_wrong_note_and_version(self) -> None:
        def mutate(bank: dict) -> None:
            bank["note"], bank["schema_version"] = "hand made", 2
        self.assertOnly(self.problems(None, mutate), "note: must be exactly", "schema_version: must be 1")

    def test_no_questions(self) -> None:
        self.assertOnly(self.problems(None, lambda bank: bank.update(questions=[])),
                        "questions: must be a list with at least one question")

    def test_repeated_id(self) -> None:
        def mutate(bank: dict) -> None:
            bank["questions"][1]["id"] = bank["questions"][0]["id"]
        self.assertOnly(self.problems(None, mutate), "q-settings-configure: id is used by another question")

    def test_answer_out_of_range(self) -> None:
        self.assertOnly(self.problems("q-runner-doc", lambda q: q.update(answer=3)),
                        "answer must be the index of one option, 0 to 2")

    def test_too_few_options(self) -> None:
        self.assertOnly(self.problems("q-load-feeds", lambda q: q.update(options=["clean-step", "report-step"], answer=0)),
                        "options must be a list of 3 or 4 texts")

    def test_explain_over_two_sentences(self) -> None:
        self.assertOnly(self.problems("q-runner-doc", lambda q: q.update(explain="One. Two. Three.")),
                        "explain has more than 2 sentences")

    # The cases QM1 names.

    def test_missing_source(self) -> None:
        self.assertOnly(self.problems("q-runner-doc", lambda q: q.update(sources=["docs/missing.md"])),
                        "q-runner-doc: source 'docs/missing.md' is not a tracked file or folder")

    def test_git_ignored_source(self) -> None:
        self.assertOnly(self.problems("q-runner-doc", lambda q: q.update(sources=["local_config.json"])),
                        "source 'local_config.json' is not a tracked file or folder")

    def test_unknown_box_id(self) -> None:
        self.assertOnly(self.problems("q-runner-doc", lambda q: q.update(box_id="nowhere")),
                        "box_id 'nowhere' is not a box on the map")

    def test_box_id_not_in_claim(self) -> None:
        self.assertOnly(self.problems("q-runner-doc", lambda q: q.update(box_id="pipeline")),
                        "box_id 'pipeline' is not one of the boxes its claim names (runner)")

    def test_unknown_kind(self) -> None:
        self.assertOnly(self.problems("q-runner-doc", lambda q: q.update(kind="why")),
                        "kind 'why' is not one of")

    def test_claim_with_wrong_fields(self) -> None:
        self.assertOnly(self.problems("q-runner-doc", lambda q: q.update(claim={"box": "runner"})),
                        "a doc-for claim must have exactly these text fields: box, doc")

    def test_arrow_that_does_not_exist(self) -> None:
        def mutate(q: dict) -> None:
            q["claim"] = {"from": "settings", "to": "pipeline", "ask": "to"}
            q["options"] = ["pipeline", "runner", "readings"]
        self.assertOnly(self.problems("q-settings-configure", mutate),
                        "claim doesn't hold: there is no arrow from 'settings' to 'pipeline'")

    def test_file_owned_by_another_box(self) -> None:
        self.assertOnly(self.problems("q-clean-owner", lambda q: q["claim"].update(path="src/pipeline/load.py")),
                        "claim doesn't hold: 'clean-step' doesn't own 'src/pipeline/load.py' (owner: load-step)")

    def test_doc_that_does_not_cover_the_box(self) -> None:
        def mutate(q: dict) -> None:
            q["claim"]["doc"], q["options"] = "docs/pipeline.md", ["README.md", "docs/pipeline.md", "docs/running.md"]
            q["answer"] = 1
        self.assertOnly(self.problems("q-runner-doc", mutate),
                        "claim doesn't hold: 'docs/pipeline.md' is not 'runner''s quote source or among its sources")

    def test_output_path_not_proved(self) -> None:
        def mutate(q: dict) -> None:
            q["claim"]["path"], q["options"], q["answer"] = "config", ["config", "src/pipeline", "scripts"], 0
        self.assertOnly(self.problems("q-readings-go", mutate), "claim doesn't hold: 'config' is neither named")

    def test_output_path_that_is_a_bare_word_in_the_purpose(self) -> None:
        def mutate(q: dict) -> None:
            q["claim"]["path"], q["options"], q["answer"] = "a", ["a", "config", "scripts"], 0
        self.assertOnly(self.problems("q-readings-go", mutate), "claim doesn't hold: 'a' is neither named")

    def test_paths_named_in_prose_are_whole_paths(self) -> None:
        self.assertEqual(check_quiz.named_paths("Writes `.trailhead/facts.json` and reads data/, then settings.json."),
                         {".trailhead/facts.json", "data", "settings.json"})
        self.assertEqual(check_quiz.named_paths("a one-page summary, e.g pipe"), set())

    def test_sub_map_that_does_not_hold_the_box(self) -> None:
        self.assertOnly(self.problems("q-report-home", lambda q: q["claim"].update(holds="readings")),
                        "claim doesn't hold: 'pipeline' has no sub-map holding 'readings'")

    def test_right_option_is_not_the_claims_answer(self) -> None:
        self.assertOnly(self.problems("q-clean-owner", lambda q: q.update(answer=0)),
                        "the right option ('load-step') is not the claim's answer ('clean-step')")

    def test_made_up_box_option(self) -> None:
        self.assertOnly(self.problems("q-clean-owner", lambda q: q["options"].__setitem__(3, "parser-step")),
                        "option 'parser-step' is not a box on the map")

    def test_made_up_path_option(self) -> None:
        self.assertOnly(self.problems("q-readings-go", lambda q: q["options"].__setitem__(3, "build/output")),
                        "option 'build/output' is neither a tracked path nor a path named in the map")

    def test_word_fragment_path_option(self) -> None:
        self.assertOnly(self.problems("q-readings-go", lambda q: q["options"].__setitem__(3, "pipe")),
                        "option 'pipe' is neither a tracked path nor a path named in the map")

    def test_made_up_doc_option(self) -> None:
        self.assertOnly(self.problems("q-runner-doc", lambda q: q["options"].__setitem__(0, "docs/setup.md")),
                        "option 'docs/setup.md' is not a tracked Markdown doc")

    def test_wrong_option_that_is_also_right(self) -> None:
        def mutate(q: dict) -> None:
            q["claim"] = {"from": "readings", "to": "pipeline", "ask": "from"}
            q["box_id"], q["options"], q["answer"] = "pipeline", ["readings", "runner", "settings"], 0
        self.assertOnly(self.problems("q-settings-configure", mutate), "option 'runner' is also right")

    def test_arrow_option_from_another_screen(self) -> None:
        self.assertOnly(self.problems("q-load-feeds", lambda q: q["options"].__setitem__(2, "runner")),
                        "option 'runner' is not on the same screen as the arrow")

    def test_newcomer_question_in_a_sub_map(self) -> None:
        self.assertOnly(self.problems("q-load-feeds", lambda q: q.update(level="newcomer")),
                        "a newcomer question asks about the top screen only; clean-step, load-step, report-step")

    def test_newcomer_file_owner_question(self) -> None:
        self.assertOnly(self.problems("q-clean-owner", lambda q: q.update(level="newcomer")),
                        "a newcomer question can't be a file-owner question")

    def test_contributor_question_about_the_top_screen(self) -> None:
        self.assertOnly(self.problems("q-runner-doc", lambda q: q.update(level="contributor")),
                        "a contributor doc-for question must be about a box in a sub-map")

    def test_value_in_prompt_and_option(self) -> None:
        def mutate(q: dict) -> None:
            q["prompt"] = "Who reads mail sent to ops@example.org?"
        self.assertOnly(self.problems("q-runner-doc", mutate), "prompt contains an email address")

    def test_value_allowed_by_the_allow_list(self) -> None:
        def mutate(q: dict) -> None:
            q["explain"] = "Station 1234567 is only an example."
        self.assertEqual(self.problems("q-runner-doc", mutate, allowed={"1234567"}), [])

    # Warnings and notes.

    def test_stale_atlas_warns_with_the_current_hash(self) -> None:
        changed = copy.deepcopy(MAP)
        changed["edges"].pop()
        warning = check_quiz.stale_warning(GOOD, changed)
        self.assertIn("the atlas changed since this quiz was built", warning)
        self.assertIn(check_quiz.structure_hash(changed), warning)

    def test_redraw_keeps_the_hash(self) -> None:
        redrawn = copy.deepcopy(MAP)
        redrawn["repo"].update(generated_on="2027-01-01", drawn_by="abc1234")
        redrawn["note"] = "changed"
        self.assertIsNone(check_quiz.stale_warning(GOOD, redrawn))

    def test_small_levels_are_noted(self) -> None:
        notes = check_quiz.level_notes(GOOD)
        self.assertEqual(len(notes), 3)
        self.assertIn("the newcomer level has 3 question(s), fewer than 10", notes[0])
        bank = copy.deepcopy(GOOD)
        bank["questions"] = [q for q in bank["questions"] if q["level"] != "maintainer"]
        self.assertIn("the maintainer level has no questions", check_quiz.level_notes(bank)[2])


class QuizCommandTests(unittest.TestCase):
    """`trailhead quiz check` on a fixture repo with its atlas and bank in place."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo = make_fixture_repo("mixed", self.tmp)
        atlas = self.repo / "docs" / "repo-atlas"
        atlas.mkdir(parents=True)
        (atlas / "map.json").write_text(json.dumps(MAP), encoding="utf-8")
        self.quiz_dir = self.repo / "docs" / "repo-quiz"
        self.quiz_dir.mkdir(parents=True)

    def run_check(self, bank: dict | None) -> subprocess.CompletedProcess:
        if bank is not None:
            (self.quiz_dir / "quiz.json").write_text(json.dumps(bank), encoding="utf-8")
        return subprocess.run([sys.executable, str(ROOT / "trailhead"), "quiz", "check", str(self.repo)],
                              capture_output=True, text=True, check=False)

    def test_good_bank_passes_with_notes(self) -> None:
        result = self.run_check(GOOD)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("passes", result.stderr)
        self.assertIn("note: the maintainer level has 1 question(s)", result.stderr)
        self.assertNotIn("atlas changed", result.stderr)

    def test_bad_bank_fails(self) -> None:
        bank = copy.deepcopy(GOOD)
        bank["questions"][0]["sources"] = ["docs/missing.md"]
        result = self.run_check(bank)
        self.assertEqual(result.returncode, 1)
        self.assertIn("q-settings-configure: source 'docs/missing.md'", result.stdout)

    def test_stale_bank_warns_but_passes(self) -> None:
        bank = copy.deepcopy(GOOD)
        bank["atlas"]["structure_hash"] = "sha256:old"
        result = self.run_check(bank)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("warning: the atlas changed since this quiz was built", result.stderr)

    def test_no_atlas_stops_with_a_clear_message(self) -> None:
        (self.repo / "docs" / "repo-atlas" / "map.json").unlink()
        result = self.run_check(GOOD)
        self.assertEqual(result.returncode, 2)
        self.assertIn("make the atlas first", result.stderr)

    def test_malformed_map_stops_with_a_clear_message(self) -> None:
        broken = copy.deepcopy(MAP)
        broken["nodes"][0]["sources"] = "scripts"
        (self.repo / "docs" / "repo-atlas" / "map.json").write_text(json.dumps(broken), encoding="utf-8")
        result = self.run_check(GOOD)
        self.assertEqual(result.returncode, 2)
        self.assertIn("isn't a well-formed map (node 'runner': sources is not a list)", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_no_bank(self) -> None:
        result = self.run_check(None)
        self.assertEqual(result.returncode, 2)
        self.assertIn("quiz.json not found", result.stderr)


if __name__ == "__main__":
    unittest.main()
