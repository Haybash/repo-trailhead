"""Tests for check_map.py and `trailhead check`: one passing map and one broken map per check."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fixture_repos import FIXTURES, ROOT, git, make_fixture_repo

sys.path.insert(0, str(ROOT / "shared" / "scan"))
sys.path.insert(0, str(ROOT / "skills" / "repo-atlas" / "scripts"))
import check_map
import scan

ICONS = {"play", "workflow", "database", "settings", "book-open", "file-input", "filter", "file-text"}


def setUpModule() -> None:
    """Scan the mixed fixture once; every test checks a variant of its passing map."""
    global FACTS, GOOD_MAP
    with tempfile.TemporaryDirectory() as tmp:
        FACTS = scan.scan_repo(make_fixture_repo("mixed", Path(tmp)))
    GOOD_MAP = json.loads((FIXTURES / "map_mixed.json").read_text("utf-8"))
    GOOD_MAP["repo"]["commit"] = FACTS["repo"]["commit"]


def node(data: dict, node_id: str) -> dict:
    """Return the node with `node_id`, searching sub-maps too."""
    stack = list(data["nodes"])
    while stack:
        item = stack.pop()
        if item["id"] == node_id:
            return item
        stack += item.get("children", {}).get("nodes", [])
    raise KeyError(node_id)


class CheckMapTests(unittest.TestCase):
    """Each broken map gives exactly the expected problem."""

    def problems(self, mutate, allowed: set[str] | None = None, read_doc=None) -> list[str]:
        data = copy.deepcopy(GOOD_MAP)
        mutate(data)
        return check_map.check_map(data, FACTS, ICONS, allowed or set(), read_doc)

    def assertOnly(self, problems: list[str], *expected: str) -> None:
        self.assertEqual(len(problems), len(expected), problems)
        for problem, text in zip(problems, expected):
            self.assertIn(text, problem)

    def test_good_map_passes(self) -> None:
        self.assertEqual(check_map.check_map(GOOD_MAP, FACTS, ICONS, set()), [])

    # Sources and quotes point at tracked files.

    def test_source_that_is_not_tracked(self) -> None:
        problems = self.problems(lambda m: node(m, "runner")["sources"].append("scripts/old.py"))
        self.assertOnly(problems, 'map.nodes[runner].sources[1]: "scripts/old.py" is not a tracked file or folder')

    def test_source_that_is_git_ignored(self) -> None:
        problems = self.problems(lambda m: node(m, "settings")["sources"].append("local_config.json"))
        self.assertOnly(problems, '"local_config.json" is not a tracked file or folder')

    def test_quote_source_that_is_not_tracked(self) -> None:
        def mutate(m: dict) -> None:
            node(m, "runner")["quote"]["source"] = "docs/missing.md#intro"
        self.assertOnly(self.problems(mutate), 'map.nodes[runner].quote.source: "docs/missing.md" is not a tracked')

    def test_node_without_sources(self) -> None:
        problems = self.problems(lambda m: node(m, "readings").update(sources=[]))
        self.assertOnly(
            problems,
            "map.nodes[readings].sources: a node needs at least one source path",
            'coverage: top-level folder "data" is in no node\'s sources',
        )

    # Size limits.

    def test_screen_with_more_than_nine_nodes(self) -> None:
        def mutate(m: dict) -> None:
            children = node(m, "pipeline")["children"]
            for index in range(7):
                extra = copy.deepcopy(children["nodes"][0])
                extra["id"] = f"extra-{index}"
                children["nodes"].append(extra)
        self.assertOnly(self.problems(mutate), "map.nodes[pipeline].children: has 10 nodes; a screen holds at most 9")

    def test_label_over_eight_words(self) -> None:
        def mutate(m: dict) -> None:
            node(m, "runner")["label"] = "The one script that runs the whole digest today"
        self.assertOnly(self.problems(mutate), "map.nodes[runner].label: has 9 words; use at most 8")

    def test_edge_label_over_four_words(self) -> None:
        def mutate(m: dict) -> None:
            m["edges"][0]["label"] = "starts and then waits for"
        self.assertOnly(self.problems(mutate), "map.edges[0].label: has 5 words; use at most 4")

    def test_quote_over_two_sentences(self) -> None:
        def mutate(m: dict) -> None:
            node(m, "runner")["quote"]["text"] = "One. Two. Three."
        self.assertOnly(self.problems(mutate), "map.nodes[runner].quote.text: has 3 sentences")

    # Quotes: whole sentences from a doc's prose that add to the purpose.

    RUNNING_DOC = (
        "# Running\n\n## Running the digest\n\nRun `python3 scripts/run_digest.py` from the\n"
        "repo root. It writes the summary.\n\n```\nscripts/   Holds the one runner script.\n```\n"
    )

    def reader(self, running: str | None) -> object:
        """The mixed fixture's real docs, with docs/running.md replaced by `running`."""
        real = check_map.doc_reader(FIXTURES / "mixed", FACTS)
        return lambda path: running if path == "docs/running.md" else real(path)

    def test_quote_found_in_the_doc_with_its_marks_and_line_breaks_dropped(self) -> None:
        self.assertEqual(self.problems(lambda m: None, read_doc=self.reader(self.RUNNING_DOC)), [])

    def test_quote_only_in_a_code_block_is_refused(self) -> None:
        def mutate(m: dict) -> None:
            node(m, "runner")["quote"]["text"] = "Holds the one runner script."
        self.assertOnly(self.problems(mutate, read_doc=self.reader(self.RUNNING_DOC)),
                        "map.nodes[runner].quote.text: is not in the text of docs/running.md word for word")

    def test_quote_whose_doc_cannot_be_read(self) -> None:
        self.assertOnly(self.problems(lambda m: None, read_doc=self.reader(None)),
                        "map.nodes[runner].quote.text: can't read docs/running.md")

    def test_quote_that_is_cut_off(self) -> None:
        def mutate(m: dict) -> None:
            node(m, "runner")["quote"]["text"] = "Run python3 scripts/run_digest.py from the…"
            node(m, "pipeline")["quote"]["text"] = "The pipeline has three steps"
        self.assertOnly(self.problems(mutate),
                        "map.nodes[runner].quote.text: looks cut off",
                        "map.nodes[pipeline].quote.text: looks cut off")

    def test_quote_too_long_for_its_box(self) -> None:
        def mutate(m: dict) -> None:
            node(m, "runner")["quote"]["text"] = "Run it " + "again and " * 18 + "stop."
        self.assertOnly(self.problems(mutate), "map.nodes[runner].quote.text: has 192 characters; quote at most 160")

    def test_quote_that_repeats_the_purpose(self) -> None:
        def mutate(m: dict) -> None:
            node(m, "runner")["quote"]["text"] = "This script runs the whole digest from the command line."
        self.assertOnly(self.problems(mutate), "map.nodes[runner].quote: repeats the box's purpose")

    def test_quote_that_points_at_text_around_it(self) -> None:
        def mutate(m: dict) -> None:
            node(m, "runner")["quote"]["text"] = "Every step below is required."
        self.assertOnly(self.problems(mutate),
                        'map.nodes[runner].quote.text: points at text around it in its doc ("below")')

    def test_quote_from_a_file_that_is_not_a_doc(self) -> None:
        def mutate(m: dict) -> None:
            node(m, "runner")["quote"]["source"] = "scripts/run_digest.py"
        self.assertOnly(self.problems(mutate),
                        "map.nodes[runner].quote.source: \"scripts/run_digest.py\" is not a Markdown doc")

    # Outside boxes: things beyond the repo, described by its docs.

    @staticmethod
    def outside_box(box_id: str) -> dict:
        return {"id": box_id, "label": "Weather station feed", "icon": "database", "group": "inputs",
                "purpose": "Sends the daily readings", "sources": ["docs/running.md"], "outside": True}

    def test_outside_boxes_do_not_count_toward_nine(self) -> None:
        def mutate(m: dict) -> None:
            for index in range(4):
                extra = copy.deepcopy(node(m, "runner"))
                extra.pop("children", None)
                extra["id"] = f"extra-{index}"
                m["nodes"].append(extra)
            m["nodes"] += [self.outside_box(f"feed-{index}") for index in range(3)]
        self.assertEqual(self.problems(mutate), [])

    def test_more_than_three_outside_boxes(self) -> None:
        def mutate(m: dict) -> None:
            m["nodes"] += [self.outside_box(f"feed-{index}") for index in range(4)]
        self.assertOnly(self.problems(mutate), "map: has 4 outside boxes; a screen holds at most 3")

    def test_outside_box_with_folder_or_sub_map(self) -> None:
        def mutate(m: dict) -> None:
            box = self.outside_box("feed")
            box["folder"] = "feeds/"
            part = {"id": "feed-part", "label": "Part", "icon": "database", "group": "feed-parts",
                    "purpose": "One part", "sources": ["docs/running.md"]}
            box["children"] = {"groups": [{"id": "feed-parts", "label": "Parts", "tone": 1}],
                               "nodes": [part], "edges": []}
            m["nodes"].append(box)
        self.assertOnly(self.problems(mutate),
                        "map.nodes[feed].folder: an outside box has no folder",
                        "map.nodes[feed].children: an outside box can't have a sub-map")

    def test_outside_box_sources_must_be_docs(self) -> None:
        def mutate(m: dict) -> None:
            box = self.outside_box("feed")
            box["sources"] = ["config/settings.json", "data", "docs/pipeline.md"]
            m["nodes"].append(box)
        self.assertOnly(self.problems(mutate),
                        "map.nodes[feed].sources[0]: \"config/settings.json\" is not a Markdown doc",
                        "map.nodes[feed].sources[1]: \"data\" is not a Markdown doc")

    def test_outside_must_be_true_or_false(self) -> None:
        def mutate(m: dict) -> None:
            node(m, "runner")["outside"] = "yes"
        self.assertOnly(self.problems(mutate), "map.nodes[runner].outside: must be true or false")

    # References between parts of the map.

    def test_edge_to_missing_node(self) -> None:
        problems = self.problems(lambda m: m["edges"][0].update(to="nowhere"))
        self.assertOnly(problems, 'map.edges[0].to: "nowhere" is not a node on this screen')

    def test_edge_to_node_on_another_screen(self) -> None:
        problems = self.problems(lambda m: m["edges"][0].update(to="load-step"))
        self.assertOnly(problems, 'map.edges[0].to: "load-step" is not a node on this screen')

    def test_node_in_missing_group(self) -> None:
        problems = self.problems(lambda m: node(m, "settings").update(group="config"))
        self.assertOnly(problems, 'map.nodes[settings].group: "config" is not a group on this screen')

    def test_duplicate_id_across_screens(self) -> None:
        def mutate(m: dict) -> None:
            node(m, "load-step")["id"] = "runner"
            node(m, "pipeline")["children"]["edges"][0]["from"] = "runner"
        self.assertOnly(self.problems(mutate), '.id: "runner" is already used at map.nodes[runner]')

    # Icons.

    def test_icon_that_is_not_lucide(self) -> None:
        problems = self.problems(lambda m: node(m, "readings").update(icon="database-x-ray"))
        self.assertOnly(problems, 'map.nodes[readings].icon: "database-x-ray" is not a Lucide icon name')

    # Coverage of top-level folders and docs.

    def test_top_level_folder_not_covered(self) -> None:
        problems = self.problems(lambda m: node(m, "settings").update(sources=["config/settings.json"]))
        self.assertEqual(problems, [])
        problems = self.problems(lambda m: m["nodes"].remove(node(m, "settings")) or m["edges"].pop(2))
        self.assertOnly(problems, 'coverage: top-level folder "config" is in no node\'s sources and not in skipped')

    def test_top_level_doc_not_covered(self) -> None:
        problems = self.problems(lambda m: node(m, "guides").update(sources=["docs"]))
        self.assertOnly(problems, 'coverage: top-level doc "README.md" is in no node\'s sources and not in skipped')

    def test_a_redraw_notes_uncovered_parts_instead_of_failing(self) -> None:
        """A map made at an older commit can't know a folder or doc added since: `render`
        re-draws it and notes them (uncovered_areas), while `check` still fails."""
        def mutate(m: dict) -> None:
            m["nodes"].remove(node(m, "settings"))
            m["edges"].pop(2)
            node(m, "guides")["sources"] = ["docs"]
        data = copy.deepcopy(GOOD_MAP)
        mutate(data)
        self.assertEqual(check_map.check_map(data, FACTS, ICONS, set(), redraw=True), [])
        self.assertEqual(check_map.uncovered_areas(data, FACTS), [("folder", "config"), ("doc", "README.md")])
        self.assertEqual(len(self.problems(mutate)), 2)
        self.assertEqual(check_map.uncovered_areas(GOOD_MAP, FACTS), [])

    def test_skipped_counts_as_covered(self) -> None:
        def mutate(m: dict) -> None:
            node(m, "guides")["sources"] = ["docs"]
            m["skipped"].append({"path": "README.md", "reason": "Shown as the page title"})
        self.assertEqual(self.problems(mutate), [])

    # Values in reader-facing text.

    def test_email_in_purpose(self) -> None:
        problems = self.problems(lambda m: node(m, "settings").update(purpose="Ask ops@example.com for access"))
        self.assertOnly(problems, 'map.nodes[settings].purpose: contains an email address ("ops@example.com")')

    def test_currency_amount_in_quote(self) -> None:
        def mutate(m: dict) -> None:
            node(m, "runner")["quote"]["text"] = "The account earned $1,250.40 last week."
        self.assertOnly(self.problems(mutate), 'quote.text: contains a currency amount ("$1,250.40")')

    def test_amount_with_currency_code_in_edge_label(self) -> None:
        problems = self.problems(lambda m: m["edges"][1].update(label="adds 300 USD"))
        self.assertOnly(problems, 'map.edges[1].label: contains a currency amount ("300 USD")')

    def test_long_digit_run_in_label(self) -> None:
        problems = self.problems(lambda m: node(m, "readings").update(label="Account U1234567 readings"))
        self.assertOnly(problems, 'map.nodes[readings].label: contains a run of 6 or more digits ("1234567")')

    def test_token_in_repo_purpose(self) -> None:
        def mutate(m: dict) -> None:
            m["repo"]["purpose"] = "Uses key ghp_abcdefghijklmnop1234 to fetch"
        self.assertOnly(self.problems(mutate), 'repo.purpose: contains a token or key ("ghp_abcdefghijklmnop1234")')

    def test_allow_list_accepts_an_exact_match(self) -> None:
        problems = self.problems(
            lambda m: node(m, "readings").update(label="Readings since 202601"), allowed={"202601"},
        )
        self.assertEqual(problems, [])

    def test_dates_and_paths_are_not_values(self) -> None:
        def mutate(m: dict) -> None:
            node(m, "readings")["purpose"] = "Readings from 2026-01-01 onwards"
            node(m, "readings")["folder"] = "data/2026010112345"
        self.assertEqual(self.problems(mutate), [])

    # Format.

    def test_commit_that_does_not_match_facts(self) -> None:
        problems = self.problems(lambda m: m["repo"].update(commit="0" * 40))
        self.assertOnly(problems, "repo.commit: " + "0" * 40 + " doesn't match facts.json")

    def test_bad_tone_kind_date_and_id(self) -> None:
        def mutate(m: dict) -> None:
            m["groups"][0]["tone"] = 7
            m["edges"][0]["kind"] = "calls"
            m["repo"]["generated_on"] = "15/12/2026"
            node(m, "readings")["id"] = "Readings Box"
        problems = self.problems(mutate)
        self.assertTrue(any("tone: must be a whole number from 1 to 6" in p for p in problems), problems)
        self.assertTrue(any("kind: must be one of flow, uses, optional" in p for p in problems), problems)
        self.assertTrue(any("generated_on: '15/12/2026' is not a YYYY-MM-DD date" in p for p in problems), problems)
        self.assertTrue(any("'Readings Box' must be lower-case letters" in p for p in problems), problems)

    def test_the_do_not_edit_note_is_required_word_for_word(self) -> None:
        expected = f"note: must be exactly {json.dumps(check_map.NOTE)}"
        self.assertOnly(self.problems(lambda m: m.pop("note")), expected)
        self.assertOnly(self.problems(lambda m: m.update(note="Hand-tuned map")), expected)

    def test_older_format_version_is_refused(self) -> None:
        problems = self.problems(lambda m: m.update(schema_version=2))
        self.assertOnly(problems, f"schema_version: must be {check_map.SCHEMA_VERSION}, found 2; run `trailhead upgrade <repo>`")

    def test_drawn_by_is_optional_text(self) -> None:
        self.assertEqual(self.problems(lambda m: m["repo"].update(drawn_by="8e72e96")), [])
        self.assertOnly(self.problems(lambda m: m["repo"].update(drawn_by=7)),
                        "repo.drawn_by: must name the repo-trailhead version and commit that drew the page; "
                        "leave it out, `trailhead render` sets it")

    def test_spans_is_all_or_absent(self) -> None:
        self.assertEqual(self.problems(lambda m: m["groups"][2].update(spans="all")), [])
        problems = self.problems(lambda m: m["groups"][2].update(spans="most"))
        self.assertOnly(problems, "map.groups[guides].spans: must be \"all\" when present, found 'most'")

    def test_a_screen_where_every_group_spans_is_refused(self) -> None:
        def mutate(m: dict) -> None:
            for group in m["groups"]:
                group["spans"] = "all"
        self.assertOnly(self.problems(mutate), "map: every group has \"spans\": \"all\"")

    def test_not_an_object(self) -> None:
        self.assertEqual(check_map.check_map([], FACTS, ICONS, set()), ["map: the file must hold a JSON object"])


class DocReaderTests(unittest.TestCase):
    """doc_reader reads only the Markdown docs facts.json lists, inside the repo."""

    def test_reads_listed_docs_only_and_never_through_a_link(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo, outside = Path(tmp) / "repo", Path(tmp) / "secret.md"
            (repo / "docs").mkdir(parents=True)
            (repo / "docs" / "guide.md").write_text("Guide text.", "utf-8")
            (repo / "notes.md").write_text("Not listed.", "utf-8")
            outside.write_text("Outside the repo.", "utf-8")
            (repo / "docs" / "linked.md").symlink_to(outside)
            facts = {"docs": [{"path": "docs/guide.md"}, {"path": "docs/linked.md"}]}
            read = check_map.doc_reader(repo, facts)
            self.assertEqual(read("docs/guide.md"), "Guide text.")
            self.assertIsNone(read("notes.md"))
            self.assertIsNone(read("docs/linked.md"))
            self.assertIsNone(read("../secret.md"))


class CheckCommandTests(unittest.TestCase):
    """`trailhead check` reads the files, prints problems and sets the exit code."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = make_fixture_repo("mixed", Path(self.tmp.name))
        self.work = Path(self.tmp.name) / "work"
        self.out = Path(self.tmp.name) / "out"
        self.out.mkdir()

    def run_trailhead(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(ROOT / "trailhead"), *args, str(self.repo),
             "--work", str(self.work)] + (["--out", str(self.out)] if args[0] in ("scan", "check", "upgrade") else []),
            capture_output=True, text=True,
        )

    def write_map(self, data: dict) -> None:
        (self.out / "map.json").write_text(json.dumps(data), encoding="utf-8")

    def test_check_without_facts_says_to_scan_first(self) -> None:
        self.write_map(GOOD_MAP)
        result = self.run_trailhead("check")
        self.assertEqual(result.returncode, 2)
        self.assertIn("run `trailhead scan` first", result.stderr)

    @unittest.skipUnless((ROOT / "node_modules" / "lucide-static").is_dir(), "needs `npm ci`")
    def test_good_map_passes_and_broken_map_fails(self) -> None:
        self.assertEqual(self.run_trailhead("scan").returncode, 0)
        self.write_map(GOOD_MAP)
        result = self.run_trailhead("check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("passes", result.stderr)

        broken = copy.deepcopy(GOOD_MAP)
        node(broken, "readings")["icon"] = "no-such-icon"
        self.write_map(broken)
        result = self.run_trailhead("check")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(
            result.stdout.strip(), 'map.nodes[readings].icon: "no-such-icon" is not a Lucide icon name',
        )

    @unittest.skipUnless((ROOT / "node_modules" / "lucide-static").is_dir(), "needs `npm ci`")
    def test_allow_list_in_work_folder_is_used(self) -> None:
        self.assertEqual(self.run_trailhead("scan").returncode, 0)
        data = copy.deepcopy(GOOD_MAP)
        node(data, "readings")["label"] = "Readings since 202601"
        self.write_map(data)
        self.assertEqual(self.run_trailhead("check").returncode, 1)
        (self.work / "allow.txt").write_text("# false positives\n202601\n", encoding="utf-8")
        self.assertEqual(self.run_trailhead("check").returncode, 0)

    def test_invalid_json_is_reported(self) -> None:
        self.assertEqual(self.run_trailhead("scan").returncode, 0)
        (self.out / "map.json").write_text("{not json", encoding="utf-8")
        result = self.run_trailhead("check")
        self.assertEqual(result.returncode, 2)
        self.assertIn("is not valid JSON", result.stderr)

    def test_a_trailing_comma_is_named(self) -> None:
        self.assertEqual(self.run_trailhead("scan").returncode, 0)
        (self.out / "map.json").write_text('{\n "a": 1,\n "b": [1, 2,]\n}\n', encoding="utf-8")
        result = self.run_trailhead("check")
        self.assertEqual(result.returncode, 2)
        self.assertIn("remove the trailing comma on line 3, before ']'", result.stderr)

    def test_upgrade_sets_the_version_and_keeps_the_rest(self) -> None:
        old = json.dumps({**GOOD_MAP, "schema_version": 2}, indent=2)
        (self.out / "map.json").write_text(old, encoding="utf-8")
        result = self.run_trailhead("upgrade")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"upgraded from version 2 to {check_map.SCHEMA_VERSION}", result.stderr)
        new = (self.out / "map.json").read_text(encoding="utf-8")
        self.assertEqual(new, old.replace('"schema_version": 2', f'"schema_version": {check_map.SCHEMA_VERSION}'))
        self.assertIn(f"already version {check_map.SCHEMA_VERSION}", self.run_trailhead("upgrade").stderr)

    def test_upgrade_from_version_4_only_sets_the_number(self) -> None:
        """Version 5 added repo.drawn_by, which `trailhead render` sets; nothing else moves."""
        old = json.dumps({**GOOD_MAP, "schema_version": 4}, indent=1)
        (self.out / "map.json").write_text(old, encoding="utf-8")
        self.assertEqual(self.run_trailhead("upgrade").returncode, 0)
        new = (self.out / "map.json").read_text(encoding="utf-8")
        self.assertEqual(new, old.replace('"schema_version": 4', '"schema_version": 5'))

    def test_upgrade_adds_the_note_to_a_map_without_it(self) -> None:
        old_map = {key: value for key, value in GOOD_MAP.items() if key != "note"}
        for indent in (2, None):
            with self.subTest(indent=indent):
                old = json.dumps({**old_map, "schema_version": 3}, indent=indent)
                (self.out / "map.json").write_text(old, encoding="utf-8")
                self.assertEqual(self.run_trailhead("upgrade").returncode, 0)
                new = (self.out / "map.json").read_text(encoding="utf-8")
                self.assertEqual(json.loads(new), {**old_map, "schema_version": check_map.SCHEMA_VERSION, "note": check_map.NOTE})
                if indent:
                    self.assertTrue(new.startswith('{\n  "note": '))

    def test_upgrade_refuses_an_unknown_version(self) -> None:
        (self.out / "map.json").write_text(json.dumps({**GOOD_MAP, "schema_version": 9}), encoding="utf-8")
        result = self.run_trailhead("upgrade")
        self.assertEqual(result.returncode, 2)
        self.assertIn("version 9 can't be upgraded", result.stderr)

    def test_out_help_says_map_json_is_read_from_it(self) -> None:
        result = subprocess.run([sys.executable, str(ROOT / "trailhead"), "render", "--help"], capture_output=True, text=True)
        self.assertIn("map.json is read from it", " ".join(result.stdout.split()))



class KeepPreviousMapTests(unittest.TestCase):
    """A rerun keeps what hasn't changed: `trailhead scan` saves the map already in the output
    folder with the paths changed since its commit, and `trailhead check` refuses a new map
    that drops or rewords a box none of whose files changed. The fixture: the mixed repo's
    map, then one small change to the repo (one file of the cleaning step)."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = make_fixture_repo("mixed", Path(tmp.name))
        self.work, self.out = Path(tmp.name) / "work", Path(tmp.name) / "out"
        self.out.mkdir()
        self.write_map(GOOD_MAP)  # the previous run's map, at the fixture's first commit
        clean = self.repo / "src" / "pipeline" / "clean.py"
        clean.write_text(clean.read_text(encoding="utf-8") + "\n# drop duplicate readings too\n", encoding="utf-8")
        git(self.repo, "commit", "-qam", "Clean: drop duplicates")
        self.scanned = self.run_trailhead("scan")
        self.commit = git(self.repo, "rev-parse", "HEAD").strip()

    def run_trailhead(self, command: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ROOT / "trailhead"), command, str(self.repo),
                               "--work", str(self.work), "--out", str(self.out)], capture_output=True, text=True)

    def write_map(self, data: dict) -> None:
        (self.out / "map.json").write_text(json.dumps(data), encoding="utf-8")

    def rerun(self, change=None) -> subprocess.CompletedProcess:
        """Write the rerun's map: the previous one at the new commit, with `change` applied;
        return trailhead check's result."""
        data = copy.deepcopy(GOOD_MAP)
        data["repo"]["commit"] = self.commit
        if change:
            change(data)
        self.write_map(data)
        return self.run_trailhead("check")

    def node(self, data: dict, node_id: str) -> dict:
        for screen in [data] + [n["children"] for n in data["nodes"] if n.get("children")]:
            for node in screen["nodes"]:
                if node["id"] == node_id:
                    return node
        raise KeyError(node_id)

    def test_scan_saves_the_previous_map_and_what_changed(self) -> None:
        self.assertEqual(self.scanned.returncode, 0, self.scanned.stderr)
        self.assertIn("1 path(s) changed since", self.scanned.stderr)
        record = json.loads((self.work / "previous.json").read_text(encoding="utf-8"))
        self.assertEqual(record["changed"], ["src/pipeline/clean.py"])
        self.assertEqual(record["map"], GOOD_MAP)

    def test_the_same_map_at_the_new_commit_passes(self) -> None:
        result = self.rerun()
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_the_changed_part_may_change(self) -> None:
        def reword(data: dict) -> None:
            self.node(data, "clean-step")["purpose"] = "Drops bad and duplicate readings"
            self.node(data, "pipeline")["purpose"] = "Loads, cleans, de-duplicates and summarises"
        result = self.rerun(reword)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_an_unchanged_box_keeps_its_id_and_wording(self) -> None:
        result = self.rerun(lambda d: self.node(d, "runner").update(label="Command runner"))
        self.assertEqual(result.returncode, 1)
        self.assertIn('kept.runner.label: changed from "', result.stdout)
        renamed = self.rerun(lambda d: [self.node(d, "load-step").update(id="loader"),
                                        d["nodes"][1]["children"]["edges"][0].update({"from": "loader"})])
        self.assertIn("kept.load-step: box gone, but none of its files changed since", renamed.stdout)

    def test_an_unchanged_box_keeps_its_group_and_the_group_its_name(self) -> None:
        moved = self.rerun(lambda d: self.node(d, "settings").update(group="run"))
        self.assertIn("kept.settings: moved from group inputs to run", moved.stdout)
        renamed = self.rerun(lambda d: d["groups"][1].update(label="Data in"))
        self.assertIn('kept group inputs.label: changed from "Inputs" to "Data in"', renamed.stdout)

    def test_unchanged_boxes_keep_their_order_and_arrows(self) -> None:
        def swap(data: dict) -> None:
            nodes = data["nodes"]
            a, b = nodes.index(self.node(data, "readings")), nodes.index(self.node(data, "settings"))
            nodes[a], nodes[b] = nodes[b], nodes[a]
        self.assertIn("kept order on screen _root", self.rerun(swap).stdout)
        relabel = self.rerun(lambda d: d["edges"][2].update(label="sets up"))
        self.assertIn("kept edge settings -> runner: gone or changed", relabel.stdout)

    def test_a_kept_field_the_previous_map_got_wrong_may_be_fixed(self) -> None:
        """The runner's files don't change, but its old quote breaks today's quote rule: the
        rerun may replace it, and keeping it fails that rule."""
        pointing = "Every step below is required."
        doc = self.repo / "docs" / "running.md"
        doc.write_text(doc.read_text(encoding="utf-8") + f"\n{pointing}\n", encoding="utf-8")
        git(self.repo, "commit", "-qam", "Docs: a note")
        old = copy.deepcopy(GOOD_MAP)
        old["repo"]["commit"] = git(self.repo, "rev-parse", "HEAD").strip()
        self.node(old, "runner")["quote"] = {"text": pointing, "source": "docs/running.md#running-the-digest"}
        self.write_map(old)
        clean = self.repo / "src" / "pipeline" / "clean.py"
        clean.write_text(clean.read_text(encoding="utf-8") + "# and empty ones\n", encoding="utf-8")
        git(self.repo, "commit", "-qam", "Clean: drop empty readings")
        self.assertEqual(self.run_trailhead("scan").returncode, 0)
        self.commit = git(self.repo, "rev-parse", "HEAD").strip()
        fixed = self.rerun()
        self.assertEqual(fixed.returncode, 0, fixed.stdout)
        kept = self.rerun(lambda d: self.node(d, "runner").update(quote=self.node(old, "runner")["quote"]))
        self.assertEqual(kept.returncode, 1)
        self.assertIn('runner].quote.text: points at text around it in its doc ("below")', kept.stdout)
        self.assertNotIn("kept.", kept.stdout)

    def test_a_previous_commit_this_repo_does_not_know_holds_nothing(self) -> None:
        old = copy.deepcopy(GOOD_MAP)
        old["repo"]["commit"] = "--output=elsewhere"
        self.write_map(old)
        scanned = self.run_trailhead("scan")
        self.assertIn("can't tell what changed", scanned.stderr)
        result = self.rerun(lambda d: self.node(d, "runner").update(label="Command runner"))
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_no_map_in_the_output_folder_removes_an_old_record(self) -> None:
        (self.out / "map.json").unlink()
        self.assertEqual(self.run_trailhead("scan").returncode, 0)
        self.assertFalse((self.work / "previous.json").exists())



class CommitHistoryWarningTests(unittest.TestCase):
    """scan, check and render warn once, without failing for it, when the map's commit isn't
    on the history of the repo's HEAD: after a history rewrite (same trees, new commit ids)
    the old commit is left behind here, and a fresh clone doesn't have it at all."""

    WARNING = "warning: map.json's repo.commit"

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = Path(tmp.name)
        self.repo = make_fixture_repo("mixed", self.parent)
        self.work, self.out = self.parent / "work", self.parent / "out"
        self.out.mkdir()
        self.made = git(self.repo, "rev-parse", "HEAD").strip()
        data = copy.deepcopy(GOOD_MAP)
        data["repo"]["commit"] = self.made
        (self.out / "map.json").write_text(json.dumps(data), encoding="utf-8")

    def run_trailhead(self, command: str, repo: Path | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ROOT / "trailhead"), command, str(repo or self.repo),
                               "--work", str(self.work), "--out", str(self.out)], capture_output=True, text=True)

    def rewrite(self) -> None:
        """Rewrite HEAD with a new author email only; the tree stays the same."""
        git(self.repo, "commit", "-q", "--amend", "--no-edit", "--author=Fixture <rewritten@example.invalid>")
        new = git(self.repo, "rev-parse", "HEAD").strip()
        self.assertNotEqual(new, self.made)
        self.assertEqual(git(self.repo, "rev-parse", f"{new}^{{tree}}"), git(self.repo, "rev-parse", f"{self.made}^{{tree}}"))

    def assert_warned_once(self, result: subprocess.CompletedProcess, reason: str) -> None:
        self.assertEqual(result.stderr.count(self.WARNING), 1, result.stderr)
        self.assertIn(f"repo.commit ({self.made[:7]}) {reason}", result.stderr)
        self.assertIn("Rerun the skill to record the current commit", result.stderr)

    def record(self) -> dict:
        return json.loads((self.work / "previous.json").read_text(encoding="utf-8"))

    def test_a_commit_on_the_history_gets_no_warning(self) -> None:
        for command in ("scan", "check"):
            with self.subTest(command=command):
                result = self.run_trailhead(command)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertNotIn(self.WARNING, result.stderr)

    def test_a_rewritten_commit_with_the_same_tree_warns_once_in_each_command(self) -> None:
        self.rewrite()
        scanned = self.run_trailhead("scan")
        self.assertEqual(scanned.returncode, 0, scanned.stderr)
        self.assert_warned_once(scanned, "isn't on the history of HEAD")
        self.assertEqual(self.record()["changed"], [])  # this clone still holds the old commit
        checked = self.run_trailhead("check")
        self.assert_warned_once(checked, "isn't on the history of HEAD")
        self.assertIn("doesn't match facts.json", checked.stdout)
        drawn = self.run_trailhead("render")
        self.assertEqual(drawn.returncode, 0, drawn.stdout + drawn.stderr)
        self.assert_warned_once(drawn, "isn't on the history of HEAD")
        self.assertEqual(json.loads((self.out / "map.json").read_text("utf-8"))["repo"]["commit"], self.made)

    def test_a_commit_missing_from_a_fresh_clone_warns_once_and_scan_says_nothing_is_held(self) -> None:
        self.rewrite()
        clone = self.parent / "clone"
        git(self.parent, "clone", "-q", "--no-local", str(self.repo), str(clone))
        scanned = self.run_trailhead("scan", clone)
        self.assertEqual(scanned.returncode, 0, scanned.stderr)
        self.assert_warned_once(scanned, "isn't in this repo")
        self.assertIn("can't tell what changed since it, so a rerun holds nothing to this map", scanned.stderr)
        self.assertNotIn("found a previous map, but", scanned.stderr)
        self.assertIsNone(self.record()["changed"])
        self.assert_warned_once(self.run_trailhead("check", clone), "isn't in this repo")


class StaleBoxTests(unittest.TestCase):
    """stale_boxes names the boxes whose paths changed or vanished; check warns with them."""

    def test_names_boxes_whose_paths_changed_or_are_gone(self) -> None:
        facts = copy.deepcopy(FACTS)
        facts["files"] = [f for f in facts["files"] if f["path"] != "config/settings.json"]
        stale = check_map.stale_boxes(GOOD_MAP, ["src/pipeline/clean.py"], facts)
        self.assertEqual(stale, {"pipeline": ["src/pipeline"], "clean-step": ["src/pipeline/clean.py"],
                                 "settings": ["config"]})

    def test_nothing_changed_names_nothing(self) -> None:
        self.assertEqual(check_map.stale_boxes(GOOD_MAP, [], FACTS), {})

    @unittest.skipUnless((ROOT / "node_modules" / "lucide-static").is_dir(), "needs `npm ci`")
    def test_check_warns_once_after_a_newer_commit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_fixture_repo("mixed", Path(tmp))
            work, out = Path(tmp) / "work", Path(tmp) / "out"
            out.mkdir()
            data = copy.deepcopy(GOOD_MAP)
            data["repo"]["commit"] = git(repo, "rev-parse", "HEAD").strip()
            (out / "map.json").write_text(json.dumps(data), encoding="utf-8")

            def run(command: str) -> subprocess.CompletedProcess:
                return subprocess.run([sys.executable, str(ROOT / "trailhead"), command, str(repo),
                                       "--work", str(work), "--out", str(out)], capture_output=True, text=True)

            self.assertEqual(run("scan").returncode, 0)
            self.assertNotIn("may be out of date", run("check").stderr)
            with (repo / "src" / "pipeline" / "clean.py").open("a", encoding="utf-8") as file:
                file.write("# changed\n")
            self.assertEqual(run("scan").returncode, 0)
            self.assertNotIn("may be out of date", run("check").stderr)  # uncommitted only: same commit
            git(repo, "commit", "-q", "-am", "Change clean")
            self.assertEqual(run("scan").returncode, 0)
            checked = run("check")
            self.assertIn("doesn't match facts.json", checked.stdout)  # check still asks for a rerun
            self.assertEqual(checked.stderr.count("may be out of date"), 1, checked.stderr)
            self.assertIn("2 box(es) may be out of date", checked.stderr)
            self.assertIn("clean-step (src/pipeline/clean.py); pipeline (src/pipeline)", checked.stderr)


class DocGapTests(unittest.TestCase):
    """undocumented_boxes names the boxes no doc covers; check notes them without failing."""

    def test_a_box_with_a_doc_a_quote_or_a_doc_link_is_covered(self) -> None:
        facts = copy.deepcopy(FACTS)
        for doc in facts["docs"]:
            doc["links"] = []
        gaps = check_map.undocumented_boxes(GOOD_MAP, facts)
        self.assertIn("settings", gaps)          # sources: config only
        self.assertNotIn("pipeline", gaps)       # docs/pipeline.md among its sources
        self.assertNotIn("guides", gaps)         # README.md among its sources
        facts["docs"][0]["links"] = ["config/settings.json"]
        self.assertNotIn("settings", check_map.undocumented_boxes(GOOD_MAP, facts))  # a link inside it

    def test_a_link_to_a_folder_covers_the_boxes_inside_it(self) -> None:
        facts = copy.deepcopy(FACTS)
        for doc in facts["docs"]:
            doc["links"] = []
        facts["docs"][0]["links"] = ["src"]
        gaps = check_map.undocumented_boxes(GOOD_MAP, facts)
        self.assertNotIn("load-step", gaps)
        self.assertNotIn("clean-step", gaps)

    def test_outside_boxes_are_left_out(self) -> None:
        data = copy.deepcopy(GOOD_MAP)
        data["nodes"].append({"id": "host", "label": "Host", "icon": "play", "group": "run", "outside": True,
                              "purpose": "Serves it", "sources": ["config"]})
        facts = copy.deepcopy(FACTS)
        for doc in facts["docs"]:
            doc["links"] = []
        self.assertNotIn("host", check_map.undocumented_boxes(data, facts))

    @unittest.skipUnless((ROOT / "node_modules" / "lucide-static").is_dir(), "needs `npm ci`")
    def test_check_notes_the_gaps_once_and_still_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_fixture_repo("mixed", Path(tmp))
            work, out = Path(tmp) / "work", Path(tmp) / "out"
            out.mkdir()
            data = copy.deepcopy(GOOD_MAP)
            data["repo"]["commit"] = git(repo, "rev-parse", "HEAD").strip()
            (out / "map.json").write_text(json.dumps(data), encoding="utf-8")
            run = [sys.executable, str(ROOT / "trailhead"), "{}", str(repo), "--work", str(work), "--out", str(out)]
            subprocess.run([a.format("scan") if a == "{}" else a for a in run], capture_output=True, check=True)
            checked = subprocess.run([a.format("check") if a == "{}" else a for a in run], capture_output=True, text=True)
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
            self.assertEqual(checked.stderr.count("have no doc that covers them"), 1, checked.stderr)
            self.assertIn("1 box(es) have no doc that covers them", checked.stderr)
            self.assertIn("files): readings.", checked.stderr)


def with_readme_sections(facts: dict, *headings: str) -> dict:
    """A copy of `facts` whose README.md also has a level-2 section for each of `headings`."""
    facts = copy.deepcopy(facts)
    readme = next(doc for doc in facts["docs"] if doc["path"] == "README.md")
    readme["headings"] = readme.get("headings", []) + [{"level": 2, "text": text} for text in headings]
    return facts


class HiddenFeatureTests(unittest.TestCase):
    """TASK-23: hidden_features names documented features no box names, as a prompt to judge;
    a named feature needs no box of its own, and generic, archived or skipped material is no
    candidate."""

    def test_a_distinct_feature_cited_only_as_a_source_is_named(self) -> None:
        facts = with_readme_sections(FACTS, "Frost alerts by email")
        self.assertIn(("README.md", "Frost alerts by email"), check_map.hidden_features(GOOD_MAP, facts))

    def test_a_feature_named_in_a_label_purpose_or_quote_passes_without_an_extra_box(self) -> None:
        facts = with_readme_sections(FACTS, "The cleaning pipeline", "Station readings", "Run it daily")
        data = copy.deepcopy(GOOD_MAP)
        data["nodes"][0]["purpose"] = "Runs the whole digest daily from the command line"
        hidden = check_map.hidden_features(data, facts)
        self.assertEqual(hidden, [])
        self.assertEqual(len(data["nodes"]), len(GOOD_MAP["nodes"]))

    def test_generic_and_archived_sections_are_no_candidates(self) -> None:
        facts = with_readme_sections(FACTS, "Installation", "Getting started", "License", "Development",
                                     "Old exporter (archived)", "Legacy uploader")
        self.assertEqual(check_map.hidden_features(GOOD_MAP, facts), [])

    def test_a_cited_doc_title_counts_and_a_skipped_doc_does_not(self) -> None:
        facts = copy.deepcopy(FACTS)
        facts["docs"].append({"path": "docs/alerts.md", "title": "Frost alerts", "headings": [], "links": []})
        data = copy.deepcopy(GOOD_MAP)
        data["nodes"][3]["sources"] = data["nodes"][3]["sources"] + ["docs/alerts.md"]
        self.assertIn(("docs/alerts.md", "Frost alerts"), check_map.hidden_features(data, facts))
        data["nodes"][3]["purpose"] = "Tells the runner where the readings are and when to send frost alerts"
        self.assertEqual(check_map.hidden_features(data, facts), [])
        skipped = with_readme_sections(FACTS, "Frost alerts by email")
        data = copy.deepcopy(GOOD_MAP)
        data["skipped"] = data.get("skipped", []) + [{"path": "README.md", "reason": "test"}]
        self.assertEqual(check_map.hidden_features(data, skipped), [])

    def test_a_nested_feature_cited_only_as_a_source_is_named(self) -> None:
        facts = with_readme_sections(FACTS, "Using the tools")
        readme = next(doc for doc in facts["docs"] if doc["path"] == "README.md")
        readme["headings"].append({"level": 3, "text": "Optional templates"})
        self.assertIn(("README.md", "Optional templates"), check_map.hidden_features(GOOD_MAP, facts))
        data = copy.deepcopy(GOOD_MAP)
        data["nodes"][0]["purpose"] = "Runs the digest, with optional templates for common tasks"
        self.assertNotIn(("README.md", "Optional templates"), check_map.hidden_features(data, facts))
        self.assertEqual(len(data["nodes"]), len(GOOD_MAP["nodes"]))

    def test_install_can_document_a_feature_in_a_linked_folder(self) -> None:
        facts = with_readme_sections(FACTS, "Install")
        readme = next(doc for doc in facts["docs"] if doc["path"] == "README.md")
        readme["links"].append("templates/default.txt")
        readme["headings"].extend([
            {"level": 3, "text": "Optional templates"},
            {"level": 3, "text": "Homebrew formula"},
            {"level": 2, "text": "Archived setup"},
            {"level": 3, "text": "Legacy templates"},
            {"level": 3, "text": "Template library"},
        ])
        data = copy.deepcopy(GOOD_MAP)
        data["nodes"][0]["sources"].append("templates")
        self.assertEqual(check_map.hidden_features(data, facts), [("README.md", "Optional templates")])
        data["nodes"][0]["purpose"] = "Runs the digest, with optional templates for common tasks"
        self.assertEqual(check_map.hidden_features(data, facts), [])

    def test_nested_setup_steps_and_archived_headings_are_no_candidates(self) -> None:
        facts = with_readme_sections(FACTS, "Installation", "Old exporter (archived)")
        readme = next(doc for doc in facts["docs"] if doc["path"] == "README.md")
        readme["headings"].insert(-1, {"level": 3, "text": "Homebrew formula"})
        readme["headings"].append({"level": 3, "text": "Exporter queue"})
        readme["headings"].append({"level": 2, "text": "Using it"})
        readme["headings"].append({"level": 3, "text": "Legacy uploader"})
        self.assertEqual(check_map.hidden_features(GOOD_MAP, facts), [("README.md", "Using it")])

    def test_a_level_3_heading_outside_a_level_2_section_is_no_candidate(self) -> None:
        facts = with_readme_sections(FACTS, "Using it")
        readme = next(doc for doc in facts["docs"] if doc["path"] == "README.md")
        readme["headings"].insert(0, {"level": 3, "text": "Frost alerts intro"})
        readme["headings"] += [{"level": 1, "text": "Appendix"}, {"level": 3, "text": "Frost alerts appendix"}]
        self.assertEqual(check_map.hidden_features(GOOD_MAP, facts), [("README.md", "Using it")])

    def test_a_malformed_map_gets_its_problem_list_not_a_crash(self) -> None:
        facts = with_readme_sections(FACTS, "Frost alerts by email")
        data = copy.deepcopy(GOOD_MAP)
        data["nodes"][0]["label"] = None
        data["nodes"][1]["sources"] = [3]
        data["nodes"][2]["quote"] = "not an object"
        data["skipped"] = [{"path": 5, "reason": "x"}]
        self.assertIn(("README.md", "Frost alerts by email"), check_map.hidden_features(data, facts))
        self.assertTrue(check_map.check_map(data, facts, ICONS, set()))

    def test_the_note_is_advisory_and_changes_no_check_result(self) -> None:
        facts = with_readme_sections(FACTS, "Frost alerts by email")
        args = (ICONS, set(), None)
        self.assertEqual(check_map.check_map(GOOD_MAP, facts, *args), check_map.check_map(GOOD_MAP, FACTS, *args))

    @unittest.skipUnless((ROOT / "node_modules" / "lucide-static").is_dir(), "needs `npm ci`")
    def test_check_notes_a_hidden_feature_once_and_still_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_fixture_repo("mixed", Path(tmp))
            with (repo / "README.md").open("a", encoding="utf-8") as readme:
                readme.write("\n## Frost alerts by email\n\nThe digest can email a frost alert.\n")
            git(repo, "commit", "-qam", "alerts")
            work, out = Path(tmp) / "work", Path(tmp) / "out"
            out.mkdir()
            data = copy.deepcopy(GOOD_MAP)
            data["repo"]["commit"] = git(repo, "rev-parse", "HEAD").strip()
            (out / "map.json").write_text(json.dumps(data), encoding="utf-8")
            run = [sys.executable, str(ROOT / "trailhead"), "{}", str(repo), "--work", str(work), "--out", str(out)]
            subprocess.run([a.format("scan") if a == "{}" else a for a in run], capture_output=True, check=True)
            checked = subprocess.run([a.format("check") if a == "{}" else a for a in run], capture_output=True, text=True)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertEqual(checked.stderr.count("may be hard to find"), 1, checked.stderr)
        self.assertIn('1 documented feature(s) may be hard to find', checked.stderr)
        self.assertIn('"Frost alerts by email" (README.md)', checked.stderr)


if __name__ == "__main__":
    unittest.main()
