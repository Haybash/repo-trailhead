"""Tests for repo-trailhead's version stamp, `trailhead refresh` and `trailhead readme`
(readme_block.py): a refresh re-draws without changing content and says what is left to do; the
README block is planned, placed and replaced in place, and written only after a yes."""

from __future__ import annotations

import copy
import hashlib
import importlib.machinery
import importlib.util
import json
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fixture_repos import FIXTURES, ROOT, git, make_fixture_repo, make_repo

sys.path.insert(0, str(ROOT / "shared" / "scan"))
sys.path.insert(0, str(ROOT / "skills" / "repo-atlas" / "scripts"))
sys.path.insert(0, str(ROOT / "skills" / "repo-quiz" / "scripts"))
import check_quiz
import readme_block

TRAILHEAD = ROOT / "trailhead"
HAS_NODE = shutil.which("node") is not None and (ROOT / "node_modules" / "lucide-static").is_dir()
NEEDS_NODE = unittest.skipUnless(HAS_NODE, "the layout step needs Node.js, and the page `npm ci`")
VERSION = (ROOT / "VERSION").read_text("utf-8").strip()
MAP = json.loads((FIXTURES / "map_mixed.json").read_text("utf-8"))
CONTENT = ("groups", "nodes", "edges", "skipped", "note")


def load_trailhead():
    """The `trailhead` script as a module, for its helpers."""
    loader = importlib.machinery.SourceFileLoader("trailhead_cli", str(TRAILHEAD))
    spec = importlib.util.spec_from_loader("trailhead_cli", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def run(*args: object) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TRAILHEAD), *map(str, args)], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, check=False)


class VersionTests(unittest.TestCase):
    """One version, in VERSION, shown the same in the plugin manifest and the changelog."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.cli = load_trailhead()

    def test_version_file_matches_the_plugin_and_the_changelog(self) -> None:
        plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text("utf-8"))
        self.assertEqual(plugin["version"], VERSION)
        changelog = (ROOT / "CHANGELOG.md").read_text("utf-8")
        self.assertEqual(self.cli.CHANGELOG_HEADING.search(changelog).group(1), VERSION)

    def test_the_stamp_names_the_version_then_the_commit(self) -> None:
        self.assertRegex(self.cli.tool_version(), rf"^v{VERSION} \([0-9a-f]{{7,}}(\+changes)?\)$")

    def test_drawn_version_reads_the_stamp(self) -> None:
        self.assertEqual(self.cli.drawn_version("v0.3.1 (abc1234+changes)"), "0.3.1")
        self.assertEqual(self.cli.drawn_version("v0.2.0"), "0.2.0")
        for old in ("abc1234", "unknown", None):  # drawn before versions were recorded
            self.assertEqual(self.cli.drawn_version(old), "0.1.0")

    def test_changes_since_lists_only_newer_versions(self) -> None:
        changelog = ("# Changelog\n\nIntro.\n\n## 0.3.0 (2027-01-02)\n\n- Third.\n  More of it.\n\n"
                     "## 0.2.0\n\n- Second.\n\n## 0.1.0\n\n- First.\n")
        self.assertEqual(self.cli.changes_since(changelog, "0.1.0", "0.3.0"),
                         ["## 0.3.0 (2027-01-02)", "- Third.", "  More of it.", "## 0.2.0", "- Second."])
        self.assertEqual(self.cli.changes_since(changelog, "0.2.0", "0.2.0"), [])
        self.assertEqual(self.cli.changes_since(changelog, "0.1.0", "0.2.0"), ["## 0.2.0", "- Second."])


class MapChangesTests(unittest.TestCase):
    """Which tracked changes count when deciding whether a map needs an update."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = make_repo(Path(tmp.name) / "repo", {"docs/guide.md": "# Guide\n"})
        self.commit = git(self.repo, "rev-parse", "HEAD").strip()

    def test_custom_atlas_folder_can_also_hold_real_docs(self) -> None:
        docs = self.repo / "docs"
        (docs / "index.html").write_text("<h1>Our home page</h1>\n", encoding="utf-8")
        git(self.repo, "add", "docs/index.html")
        changes = load_trailhead().map_changes(self.repo, self.commit, docs)
        self.assertEqual(changes, ["docs/index.html"])

    def test_new_readme_with_only_generated_links_still_counts_as_changed(self) -> None:
        block = readme_block.block_lines("docs/repo-atlas/map.html", None, "docs/repo-atlas/map.svg")
        (self.repo / "README.md").write_text("\n".join(block) + "\n", encoding="utf-8")
        git(self.repo, "add", "README.md")
        changes = load_trailhead().map_changes(self.repo, self.commit, self.repo / "docs" / "repo-atlas")
        self.assertEqual(changes, ["README.md"])

    def test_only_default_quiz_outputs_are_ignored(self) -> None:
        for folder in ("repo-quiz", "custom"):
            directory = self.repo / "docs" / folder
            directory.mkdir()
            for name in ("quiz.html", "quiz.json"):
                (directory / name).touch()
        git(self.repo, "add", "docs")
        changes = load_trailhead().map_changes(self.repo, self.commit, self.repo / "docs" / "repo-atlas")
        self.assertEqual(changes, ["docs/custom/quiz.html", "docs/custom/quiz.json"])


@NEEDS_NODE
class RefreshCommandTests(unittest.TestCase):
    """`trailhead refresh` on the mixed fixture, with its atlas drawn in docs/repo-atlas."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo = make_fixture_repo("mixed", self.tmp)
        self.work = self.tmp / "work"
        self.assertEqual(run("scan", self.repo, "--work", self.work).returncode, 0)
        self.atlas = self.repo / "docs" / "repo-atlas"
        self.atlas.mkdir(parents=True)
        self.map = copy.deepcopy(MAP)
        self.map["repo"]["commit"] = json.loads((self.work / "facts.json").read_text("utf-8"))["repo"]["commit"]
        self.write_map(self.map)
        drawn = run("render", self.repo, "--work", self.work)
        self.assertEqual(drawn.returncode, 0, drawn.stderr)

    def write_map(self, map_data: dict) -> None:
        (self.atlas / "map.json").write_text(json.dumps(map_data, indent=2), encoding="utf-8")

    def read_map(self) -> dict:
        return json.loads((self.atlas / "map.json").read_text("utf-8"))

    def refresh(self) -> subprocess.CompletedProcess:
        result = run("refresh", self.repo, "--work", self.work)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def add_quiz(self, structure_hash: str | None = None) -> Path:
        bank = json.loads((FIXTURES / "quiz_mixed.json").read_text("utf-8"))
        bank["atlas"] = {"commit": self.map["repo"]["commit"],
                         "structure_hash": structure_hash or check_quiz.structure_hash(self.map)}
        quiz_dir = self.repo / "docs" / "repo-quiz"
        quiz_dir.mkdir(parents=True)
        (quiz_dir / "quiz.json").write_text(json.dumps(bank), encoding="utf-8")
        return quiz_dir

    def test_an_up_to_date_map_is_redrawn_and_says_so(self) -> None:
        before = self.read_map()
        result = self.refresh()
        self.assertIn(f"drawn by v{VERSION}", result.stderr)
        self.assertIn("verdict: up to date", result.stderr)
        after = self.read_map()
        self.assertEqual({k: after.get(k) for k in CONTENT}, {k: before.get(k) for k in CONTENT})
        self.assertEqual(after["repo"]["commit"], before["repo"]["commit"])

    def test_an_old_map_is_upgraded_and_told_what_changed(self) -> None:
        old = self.read_map()
        old["schema_version"] = 4
        old["repo"]["drawn_by"] = "abc1234"  # drawn before versions were recorded
        self.write_map(old)
        result = self.refresh()
        self.assertIn("upgraded from version 4", result.stderr)
        self.assertIn(f'drawn by v0.1.0 ("abc1234") before, now re-drawn by v{VERSION}', result.stderr)
        self.assertIn(f"## {VERSION}", result.stderr)
        after = self.read_map()
        self.assertEqual(after["schema_version"], 5)
        self.assertTrue(after["repo"]["drawn_by"].startswith(f"v{VERSION} ("))
        self.assertEqual({k: after.get(k) for k in CONTENT}, {k: old.get(k) for k in CONTENT})

    def test_a_quiz_is_redrawn_and_the_atlas_links_it(self) -> None:
        self.add_quiz()
        result = self.refresh()
        self.assertTrue((self.repo / "docs" / "repo-quiz" / "quiz.html").is_file())
        self.assertIn("Quiz me", (self.atlas / "map.html").read_text("utf-8"))
        self.assertIn("verdict: up to date", result.stderr)

    def test_versioned_refresh_uses_the_final_map_and_checks_the_readme(self) -> None:
        quiz = self.add_quiz() / "quiz.html"
        args = ("refresh", self.repo, "--work", self.work, "--version-links")
        readme = ("readme", self.repo, "--site", "https://example.org/site/", "--version-links", "--yes")
        self.assertEqual(run(*readme).returncode, 0)
        first = run(*args)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn(f"trailhead readme {self.repo} --version-links", first.stderr)
        version = hashlib.sha256((self.atlas / "map.html").read_bytes()).hexdigest()[:16]
        self.assertIn(f"../repo-atlas/map.html?v={version}", quiz.read_text("utf-8"))
        self.assertEqual(run(*readme).returncode, 0)
        before = quiz.read_bytes()
        for flags in [("--check",), ()]:
            again = run(*args, *flags)
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertIn("verdict: up to date", again.stderr)
            self.assertEqual(quiz.read_bytes(), before)

    def test_a_quiz_from_another_map_asks_for_a_quiz_run(self) -> None:
        self.add_quiz(structure_hash="0" * 16)
        result = self.refresh()
        self.assertIn("the quiz was built from another version of the map: rerun the repo-quiz skill", result.stderr)

    def test_repo_changes_ask_for_a_skill_run_and_still_draw(self) -> None:
        (self.repo / "config" / "settings.json").write_text('{"changed": true}\n', encoding="utf-8")
        (self.repo / "extra").mkdir()
        (self.repo / "extra" / "tool.py").write_text("print('new')\n", encoding="utf-8")
        git(self.repo, "add", "config", "extra")
        git(self.repo, "commit", "-q", "-m", "Change settings and add a folder")
        before = self.read_map()
        result = self.refresh()
        self.assertIn("1 box(es) may be out of date: settings", result.stderr)
        self.assertIn("1 new top-level part(s) have no box: extra", result.stderr)
        self.assertIn("note: 1 top-level part(s) are on no box", result.stderr)
        self.assertIn("thing(s) to do", result.stderr)
        self.assertEqual(self.read_map()["nodes"], before["nodes"])

    def test_committing_the_map_itself_makes_no_box_stale(self) -> None:
        """The guides box cites docs/, which holds the map's own output: committing the map and
        quiz must not make it look out of date."""
        self.add_quiz()
        self.refresh()
        git(self.repo, "add", "docs")
        git(self.repo, "commit", "-q", "-m", "Commit the map and the quiz")
        result = self.refresh()
        self.assertIn("verdict: up to date", result.stderr)

    def test_publishing_new_link_versions_does_not_require_another_map_update(self) -> None:
        quiz = self.add_quiz()
        bank = (quiz / "quiz.json").read_bytes()
        readme, index = self.repo / "README.md", self.repo / "docs" / "index.html"

        def publish() -> None:
            for command in [("pages", self.repo, "--work", self.work),
                            ("readme", self.repo, "--site", "https://example.org/site/")]:
                result = run(*command, "--version-links", "--yes")
                self.assertEqual(result.returncode, 0, result.stderr)
            git(self.repo, "add", "docs", "README.md")
            git(self.repo, "commit", "-q", "-m", "Publish the map and quiz")

        self.refresh()
        publish()
        before = readme.read_bytes(), index.read_bytes()
        # A skill rerun records a new commit without changing any questions.
        self.assertEqual(run("scan", self.repo, "--work", self.work).returncode, 0)
        updated = self.read_map()
        updated["repo"]["commit"] = git(self.repo, "rev-parse", "HEAD").strip()
        self.write_map(updated)
        for command in [("render", self.repo), ("quiz", "render", self.repo, "--version-links")]:
            result = run(*command, "--work", self.work)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        version = hashlib.sha256((self.atlas / "map.html").read_bytes()).hexdigest()[:16]
        self.assertIn(f"../repo-atlas/map.html?v={version}", (quiz / "quiz.html").read_text("utf-8"))
        self.assertEqual((quiz / "quiz.json").read_bytes(), bank)
        publish()
        self.assertNotEqual(readme.read_bytes(), before[0])
        self.assertNotEqual(index.read_bytes(), before[1])

        def check() -> str:
            result = run("refresh", self.repo, "--work", self.work, "--version-links", "--check")
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stderr

        self.assertIn("verdict: up to date", check())
        self.assertEqual(json.loads((self.work / "previous.json").read_text("utf-8"))["changed"], [])
        readme.write_text(readme.read_text("utf-8") + "\nMore instructions.\n", encoding="utf-8")
        index.write_text(index.read_text("utf-8") + "<!-- custom -->\n", encoding="utf-8")
        self.assertIn("box(es) may be out of date: guides", check())
        self.assertEqual(json.loads((self.work / "previous.json").read_text("utf-8"))["changed"],
                         ["README.md", "docs/index.html"])

    def test_readme_suggestion_can_be_replayed_with_a_custom_atlas(self) -> None:
        repo = self.repo.rename(self.tmp / "repo with spaces")
        atlas = repo / "docs" / "other atlas"
        (repo / "docs" / "repo-atlas").rename(atlas)
        result = run("readme", repo, "--out", atlas, "--site", "https://example.org/", "--yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        result = run("refresh", repo, "--work", self.work, "--out", atlas, "--version-links", "--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        command = shlex.split(result.stderr.split("run `trailhead readme ")[1].split("`")[0])
        self.assertEqual(command, [str(repo), "--out", str(atlas), "--version-links"])
        preview = run("readme", *command, "--check")
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertIn("https://example.org/other%20atlas/map.html?v=", preview.stdout)

    def test_an_out_of_date_readme_block_is_named(self) -> None:
        readme = self.repo / "README.md"
        readme.write_text(readme.read_text("utf-8") + "\n" + "\n".join(
            readme_block.block_lines("docs/repo-atlas/map.html", None, "docs/repo-atlas/map.svg")) + "\n", "utf-8")
        self.add_quiz()
        result = self.refresh()
        self.assertIn("README.md's trailhead block is out of date: run `trailhead readme", result.stderr)

    def test_a_map_elsewhere_leaves_the_default_quiz_alone(self) -> None:
        quiz_dir = self.add_quiz()
        other = self.tmp / "other-out"
        shutil.copytree(self.atlas, other)
        result = run("refresh", self.repo, "--work", self.work, "--out", other)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("belongs to the map in docs/repo-atlas", result.stderr)
        self.assertFalse((quiz_dir / "quiz.html").exists())
        self.assertNotIn("repo-quiz", result.stderr.split("verdict:")[-1])

    def outputs(self) -> dict[Path, bytes]:
        paths = [self.atlas / name for name in ("map.json", "map.html", "map.svg")]
        return {path: path.read_bytes() for path in paths + [self.repo / "docs" / "repo-quiz" / "quiz.html"]}

    def test_check_reports_and_writes_nothing(self) -> None:
        self.add_quiz()
        self.refresh()
        old = self.read_map()
        old["repo"]["drawn_by"] = "abc1234"
        self.write_map(old)
        (self.repo / "extra").mkdir()
        (self.repo / "extra" / "tool.py").write_text("print('new')\n", encoding="utf-8")
        git(self.repo, "add", "extra")
        git(self.repo, "commit", "-q", "-m", "Add a folder")
        before = self.outputs()
        result = run("refresh", self.repo, "--work", self.work, "--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f'drawn by v0.1.0 ("abc1234") before, would be re-drawn by v{VERSION}', result.stderr)
        self.assertIn("1 new top-level part(s) have no box: extra", result.stderr)
        self.assertIn("nothing in the output folders was written", result.stderr)
        self.assertEqual(self.outputs(), before)

    def test_check_names_a_missing_quiz_page(self) -> None:
        quiz_dir = self.add_quiz()
        result = run("refresh", self.repo, "--work", self.work, "--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("the quiz has no quiz.html yet", result.stderr)
        self.assertFalse((quiz_dir / "quiz.html").exists())

    def test_check_names_an_older_format_and_writes_nothing(self) -> None:
        old = self.read_map()
        old["schema_version"] = 4
        self.write_map(old)
        before = (self.atlas / "map.json").read_bytes()
        result = run("refresh", self.repo, "--work", self.work, "--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("older format (schema_version 4)", result.stderr)
        self.assertEqual((self.atlas / "map.json").read_bytes(), before)

    def test_check_says_when_the_map_cant_be_redrawn(self) -> None:
        broken = self.read_map()
        broken["nodes"][0]["sources"] = ["no/such/path"]
        self.write_map(broken)
        result = run("refresh", self.repo, "--work", self.work, "--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("verdict: the map can't be re-drawn as it is", result.stderr)

    def test_the_version_report_comes_even_when_render_fails(self) -> None:
        broken = self.read_map()
        broken["nodes"][0]["sources"] = ["no/such/path"]
        self.write_map(broken)
        result = run("refresh", self.repo, "--work", self.work)
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"drawn by v{VERSION}", result.stderr)
        self.assertIn("can't be re-drawn as it is", result.stderr)

    def test_no_map_is_a_clear_error(self) -> None:
        (self.atlas / "map.json").unlink()
        result = run("refresh", self.repo, "--work", self.work)
        self.assertEqual(result.returncode, 2)
        self.assertIn("there is no map to refresh", result.stderr)


def readme_repo(parent: Path, readme: str, quiz: bool = False) -> Path:
    """A committed repo with `readme` as README.md and a drawn atlas (stand-in files) in
    docs/repo-atlas, and a quiz page when `quiz`."""
    files = {"README.md": readme, "docs/guide.md": "# Guide\n"}
    repo = make_repo(parent / "repo", files)
    atlas = repo / "docs" / "repo-atlas"
    atlas.mkdir(parents=True)
    for name in ("map.html", "map.svg"):
        (atlas / name).write_text("<!-- stand-in -->\n", encoding="utf-8")
    if quiz:
        (repo / "docs" / "repo-quiz").mkdir()
        (repo / "docs" / "repo-quiz" / "quiz.html").write_text("<!-- stand-in -->\n", encoding="utf-8")
    return repo


class ReadmeBlockTests(unittest.TestCase):
    """readme_block.plan_readme: where the block goes, which links it holds, and what stops it."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.parent = Path(self.tmp.name)

    def plan(self, readme: str, quiz: bool = False, site: str | None = None) -> readme_block.ReadmePlan:
        repo = readme_repo(self.parent, readme, quiz)
        return readme_block.plan_readme(repo, "README.md", repo / "docs" / "repo-atlas", site)

    def test_only_a_generated_block_can_be_ignored_when_checking_for_changes(self) -> None:
        plan = self.plan("# Tool\n\nIntro.\n")
        self.assertTrue(readme_block.only_block_changed(plan.old, plan.new))
        for edit in [plan.new.replace(readme_block.END, ""), plan.new + readme_block.START,
                     plan.new.replace("open the repo map", "our own link"), plan.new + "Extra text."]:
            with self.subTest(edit=edit):
                self.assertFalse(readme_block.only_block_changed(plan.new, edit))
                self.assertFalse(readme_block.only_block_changed(edit, plan.new))

    def test_block_goes_under_the_title_with_paths_and_no_quiz_line(self) -> None:
        plan = self.plan("# Tool\n\nIt does things.\n")
        self.assertEqual(plan.how, "added the block under the title")
        self.assertEqual(plan.new, "# Tool\n\n<!-- trailhead:start -->\n"
                         "**See how this repo's parts fit together: [open the repo map →](docs/repo-atlas/map.html)**\n\n"
                         "[![Map of this repo](docs/repo-atlas/map.svg)](docs/repo-atlas/map.html)\n"
                         "<!-- trailhead:end -->\n\nIt does things.\n")
        self.assertIsNone(plan.quiz_link)

    def test_the_quiz_line_comes_with_a_quiz_page(self) -> None:
        plan = self.plan("# Tool\n", quiz=True)
        self.assertIn("**Test what you know about this repo: [take the quiz →](docs/repo-quiz/quiz.html)**",
                      plan.new)

    def test_the_old_picture_is_replaced_and_its_pages_address_kept(self) -> None:
        readme = ("# Tool\n\nIntro.\n\n[![Map of this repo](docs/repo-atlas/map.svg)]"
                  "(https://team.github.io/tool/repo-atlas/map.html)\n\nMore.\n")
        plan = self.plan(readme, quiz=True)
        self.assertEqual(plan.how, "replaced the map picture")
        self.assertEqual(plan.map_link, "https://team.github.io/tool/repo-atlas/map.html")
        self.assertEqual(plan.quiz_link, "https://team.github.io/tool/repo-quiz/quiz.html")
        self.assertTrue(plan.new.startswith("# Tool\n\nIntro.\n\n<!-- trailhead:start -->\n"))
        self.assertTrue(plan.new.endswith("<!-- trailhead:end -->\n\nMore.\n"))
        self.assertIn("[![Map of this repo](docs/repo-atlas/map.svg)](https://team.github.io/tool/repo-atlas/map.html)",
                      plan.new)

    def test_a_second_run_changes_nothing_and_a_new_quiz_updates_the_block(self) -> None:
        first = self.plan("# Tool\n\nIntro.\n")
        repo = self.parent / "repo"
        (repo / "README.md").write_text(first.new, encoding="utf-8")
        again = readme_block.plan_readme(repo, "README.md", repo / "docs" / "repo-atlas")
        self.assertEqual(again.how, "unchanged")
        (repo / "docs" / "repo-quiz").mkdir()
        (repo / "docs" / "repo-quiz" / "quiz.html").write_text("x", encoding="utf-8")
        updated = readme_block.plan_readme(repo, "README.md", repo / "docs" / "repo-atlas")
        self.assertEqual(updated.how, "replaced the trailhead block")
        self.assertIn("take the quiz", updated.new)
        self.assertEqual(updated.new.count(readme_block.START), 1)

    def test_a_site_address_sends_the_links_there(self) -> None:
        plan = self.plan("# Tool\n", site="https://docs.example.org/tool")
        self.assertEqual(plan.map_link, "https://docs.example.org/tool/repo-atlas/map.html")
        self.assertIn("(docs/repo-atlas/map.svg)", plan.new)

    def test_crlf_and_a_title_in_a_code_block(self) -> None:
        plan = self.plan("```\n# not a title\n```\r\n# Tool\r\nText.\r\n")
        self.assertIn("# Tool\r\n\r\n<!-- trailhead:start -->\r\n", plan.new)
        self.assertIn("<!-- trailhead:end -->\r\n\r\nText.\r\n", plan.new)

    def test_with_no_title_the_block_goes_first(self) -> None:
        self.assertEqual(self.plan("No title here.\n").new.index(readme_block.START), 0)

    def test_what_stops_the_plan(self) -> None:
        picture = "[![Map](docs/repo-atlas/map.svg)](docs/repo-atlas/map.html)\n"
        for readme, message in (("# T\n<!-- trailhead:start -->\n", "one <!-- trailhead:start -->"),
                                (f"# T\n{picture}\n{picture}", "2 map pictures")):
            with self.subTest(message=message), self.assertRaisesRegex(readme_block.ReadmeError, message):
                self.plan(readme)
            shutil.rmtree(self.parent / "repo")
        repo = readme_repo(self.parent, "# T\n")
        (repo / "docs" / "repo-atlas" / "map.html").unlink()
        with self.assertRaisesRegex(readme_block.ReadmeError, "draw the map with `trailhead render` first"):
            readme_block.plan_readme(repo, "README.md", repo / "docs" / "repo-atlas")

    def test_site_of_reads_a_pages_link(self) -> None:
        self.assertEqual(readme_block.site_of("https://o.github.io/r/repo-atlas/map.html", "repo-atlas"),
                         "https://o.github.io/r/")
        self.assertEqual(readme_block.site_of("https://o.github.io/r/map.html", "."), "https://o.github.io/r/")
        self.assertIsNone(readme_block.site_of("docs/repo-atlas/map.html", "repo-atlas"))

    def test_find_readme(self) -> None:
        self.assertEqual(readme_block.find_readme(["docs/README.md", "Readme.md", "src/x.py"]), "Readme.md")
        with self.assertRaisesRegex(readme_block.ReadmeError, "no tracked README.md"):
            readme_block.find_readme(["docs/README.md", "README.rst"])


class ReadmeCommandTests(unittest.TestCase):
    """`trailhead readme`: --check writes nothing, no terminal and no --yes writes nothing, --yes
    writes, and a second run has nothing to do."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = readme_repo(Path(self.tmp.name), "# Tool\n\nIntro.\n", quiz=True)
        self.readme = self.repo / "README.md"

    def test_check_shows_the_diff_and_writes_nothing(self) -> None:
        result = run("readme", self.repo, "--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("+<!-- trailhead:start -->", result.stdout)
        self.assertIn("quiz link: docs/repo-quiz/quiz.html", result.stdout)
        self.assertEqual(self.readme.read_text("utf-8"), "# Tool\n\nIntro.\n")

    def test_only_pages_links_get_independent_html_versions(self) -> None:
        site = "https://example.org/project/"
        args = ("readme", self.repo, "--version-links")
        self.assertNotIn("?v=", run(*args, "--check").stdout)
        page = self.repo / "docs/repo-atlas/map.html"
        quiz = self.repo / "docs/repo-quiz/quiz.html"
        quiz.write_bytes(b"Quiz\r\n")
        first = run(*args, "--site", site, "--yes")
        self.assertEqual(first.returncode, 0, first.stderr)
        block = self.readme.read_text("utf-8")
        link = site + "repo-atlas/map.html?v=" + hashlib.sha256(page.read_bytes()).hexdigest()[:16]
        self.assertEqual(block.count(link), 2)
        self.assertIn("(docs/repo-atlas/map.svg)", block)
        self.assertIn(site + "repo-quiz/quiz.html?v=" + hashlib.sha256(quiz.read_bytes()).hexdigest()[:16], block)
        page.touch()
        self.assertIn("nothing to write", run(*args, "--check").stdout)
        quiz.write_bytes(b"Quiz\n")
        self.assertEqual(run(*args, "--yes").returncode, 0)
        changed = self.readme.read_text("utf-8")
        self.assertNotEqual(changed, block)
        self.assertEqual(changed.count(link), 2)
        self.assertIn(site + "repo-quiz/quiz.html?v=" + hashlib.sha256(quiz.read_bytes()).hexdigest()[:16], changed)
        self.assertEqual(run("readme", self.repo, "--yes").returncode, 0)
        self.assertIn(site + "repo-atlas/map.html)", self.readme.read_text("utf-8"))

    def test_version_lookup_refuses_a_quiz_symlink_outside_docs(self) -> None:
        quiz = self.repo / "docs/repo-quiz/quiz.html"
        quiz.unlink()
        quiz.symlink_to(self.readme)
        result = run("readme", self.repo, "--site", "https://example.org/", "--version-links", "--yes")
        self.assertEqual(result.returncode, 1)
        self.assertIn("outside the repo's docs/", result.stderr)
        self.assertNotIn(readme_block.START, self.readme.read_text("utf-8"))

    def test_without_a_terminal_or_yes_nothing_is_written(self) -> None:
        result = run("readme", self.repo)
        self.assertEqual(result.returncode, 1)
        self.assertIn("confirm with --yes", result.stderr)
        self.assertNotIn(readme_block.START, self.readme.read_text("utf-8"))

    def test_yes_writes_and_a_second_run_has_nothing_to_do(self) -> None:
        result = run("readme", self.repo, "--yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("take the quiz", self.readme.read_text("utf-8"))
        again = run("readme", self.repo, "--yes")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("nothing to write", again.stdout)

    def test_a_problem_writes_nothing_and_fails(self) -> None:
        self.readme.write_text("# Tool\n<!-- trailhead:end -->\n", encoding="utf-8")
        result = run("readme", self.repo, "--yes")
        self.assertEqual(result.returncode, 1)
        self.assertIn("nothing was written", result.stderr)


if __name__ == "__main__":
    unittest.main()
