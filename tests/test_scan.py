"""Tests for the fact scanner (shared/scan/scan.py) and `trailhead scan`."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fixture_repos import FIXTURE_NAMES, FIXTURES, ROOT, git, make_fixture_repo, make_repo

sys.path.insert(0, str(ROOT / "shared" / "scan"))
import scan


def normalised(facts: dict) -> dict:
    """Replace the commit id, which depends on git internals, with a fixed marker."""
    facts["repo"]["commit"] = "<commit>" if facts["repo"]["commit"] else None
    return facts


class FixtureFactsTests(unittest.TestCase):
    """Each fixture's facts match the reviewed expected file."""

    def test_fixtures_match_expected_facts(self) -> None:
        for name in FIXTURE_NAMES:
            with self.subTest(fixture=name), tempfile.TemporaryDirectory() as tmp:
                repo = make_fixture_repo(name, Path(tmp))
                facts = normalised(scan.scan_repo(repo))
                expected = json.loads((FIXTURES / f"expected_facts_{name}.json").read_text("utf-8"))
                self.assertEqual(facts, expected)


class TrackedFilesOnlyTests(unittest.TestCase):
    """The scanner lists and reads only files git tracks."""

    def test_comparing_text_skips_symlinks_and_untracked_replacements(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(Path(tmp) / "repo", {"README.md": "Original\n"})
            commit = git(repo, "rev-parse", "HEAD").strip()
            path = repo / "README.md"
            target = Path(tmp) / "outside"
            target.write_text("Changed\n", encoding="utf-8")
            path.unlink()
            path.symlink_to(target)
            self.assertIsNone(scan.tracked_text_change(repo, commit, "README.md"))
            path.unlink()
            git(repo, "rm", "--cached", "README.md")
            path.write_text("Replacement\n", encoding="utf-8")
            self.assertIsNone(scan.tracked_text_change(repo, commit, "README.md"))

    def test_ignored_and_untracked_files_never_appear(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_fixture_repo("mixed", Path(tmp))
            (repo / "notes-untracked.md").write_text("# Private\n\nsecret plan\n", "utf-8")
            text = json.dumps(scan.scan_repo(repo))
        self.assertNotIn("local_config.json", text)
        self.assertNotIn("not-a-real-token", text)
        self.assertNotIn("notes-untracked.md", text)
        self.assertNotIn("secret plan", text)

    def test_trailhead_output_folders_are_excluded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(Path(tmp) / "r", {
                "README.md": "# R\n\nA repo.\n",
                "docs/repo-atlas/map.json": "{}\n",
                ".trailhead/facts.json": "{}\n",
            })
            paths = [f["path"] for f in scan.scan_repo(repo)["files"]]
        self.assertEqual(paths, ["README.md"])


class ReadingLimitTests(unittest.TestCase):
    """Large and binary files are listed but never read; code is read to line 200."""

    def test_large_and_binary_files_are_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(Path(tmp) / "r", {
                "big.md": "# Big\n\n" + "word " * 210_000,
                "image.bin": b"\x00\x01\x02",
                "small.md": "# Small\n\nFine.\n",
            })
            facts = scan.scan_repo(repo)
        by_path = {f["path"]: f for f in facts["files"]}
        self.assertEqual(by_path["big.md"]["skipped"], "large")
        self.assertEqual(by_path["image.bin"]["skipped"], "binary")
        self.assertNotIn("skipped", by_path["small.md"])
        self.assertEqual([d["path"] for d in facts["docs"]], ["small.md"])

    def test_imports_after_line_200_are_not_read_but_a_late_main_guard_is_found(self) -> None:
        filler = "x = 1\n" * 250
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(Path(tmp) / "r", {
                "early.py": "",
                "late.py": "",
                "tool.py": "import early\n" + filler + "import late\n\nif __name__ == '__main__':\n    pass\n",
            })
            facts = scan.scan_repo(repo)
        targets = [link["to"] for link in facts["code_links"]]
        self.assertEqual(targets, ["early.py"])
        self.assertEqual(facts["entry_points"], [{"path": "tool.py", "kind": "python-main"}])

    def test_python_that_does_not_parse_falls_back_to_import_lines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(Path(tmp) / "r", {
                "helper.py": "",
                "broken.py": "import helper\ndef oops(:\n",
            })
            facts = scan.scan_repo(repo)
        self.assertEqual(
            facts["code_links"], [{"from": "broken.py", "to": "helper.py", "kind": "python-import"}],
        )


class RepoInfoTests(unittest.TestCase):
    """Repo name, commit and remote."""

    def test_github_remote_drops_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(Path(tmp) / "r", {"a.txt": "a\n"})
            git(repo, "remote", "add", "origin", "https://someone:abc123@github.com/owner/name.git")
            info = scan.scan_repo(repo)["repo"]
        self.assertEqual(info["github_url"], "https://github.com/owner/name")

    def test_non_github_remote_gives_no_url(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(Path(tmp) / "r", {"a.txt": "a\n"})
            git(repo, "remote", "add", "origin", "https://gitlab.example.com/owner/name.git")
            info = scan.scan_repo(repo)["repo"]
        self.assertIsNone(info["github_url"])

    def test_uncommitted_change_marks_repo_dirty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(Path(tmp) / "r", {"a.txt": "a\n"})
            self.assertFalse(scan.scan_repo(repo)["repo"]["dirty"])
            (repo / "a.txt").write_text("changed\n", "utf-8")
            self.assertTrue(scan.scan_repo(repo)["repo"]["dirty"])

    def test_folder_that_is_not_a_repo_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(scan.ScanError, "not a git repository"):
                scan.scan_repo(Path(tmp))

    def test_missing_folder_is_rejected(self) -> None:
        with self.assertRaisesRegex(scan.ScanError, "not a folder"):
            scan.scan_repo(Path("/nonexistent/trailhead-test"))


class ScanCommandTests(unittest.TestCase):
    """`trailhead scan` writes facts.json to the work folder."""

    def run_trailhead(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(ROOT / "trailhead"), *args], capture_output=True, text=True,
        )

    def test_scan_writes_to_the_default_work_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_fixture_repo("docs-only", Path(tmp))
            result = self.run_trailhead("scan", str(repo))
            self.assertEqual(result.returncode, 0, result.stderr)
            facts = json.loads((repo / ".trailhead" / "facts.json").read_text("utf-8"))
        self.assertEqual(facts["repo"]["name"], "docs-only")

    def test_scan_writes_to_a_chosen_work_folder_and_leaves_the_repo_alone(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_fixture_repo("docs-only", Path(tmp))
            work = Path(tmp) / "scratch"
            result = self.run_trailhead("scan", str(repo), "--work", str(work))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((work / "facts.json").is_file())
            self.assertFalse((repo / ".trailhead").exists())
            self.assertEqual(git(repo, "status", "--porcelain"), "")

    def test_scan_of_a_non_repo_fails_with_a_message(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_trailhead("scan", tmp, "--work", str(Path(tmp) / "w"))
        self.assertEqual(result.returncode, 2)
        self.assertIn("not a git repository", result.stderr)



class CommitStandingTests(unittest.TestCase):
    """scan.commit_standing says whether a map's commit is on the history of the repo's HEAD,
    left behind by a history rewrite, or missing (as in a fresh clone after a rewrite)."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = Path(tmp.name)
        self.repo = make_repo(self.parent / "repo", {"README.md": "# Repo\n"})
        self.first = git(self.repo, "rev-parse", "HEAD").strip()
        (self.repo / "notes.md").write_text("Notes\n", encoding="utf-8")
        git(self.repo, "add", "notes.md")
        git(self.repo, "commit", "-qm", "Notes")
        self.head = git(self.repo, "rev-parse", "HEAD").strip()

    def rewrite(self) -> str:
        """Rewrite HEAD with a new author email only, as a history rewrite does; return the new
        commit, whose tree is the old one's."""
        git(self.repo, "commit", "-q", "--amend", "--no-edit", "--author=Fixture <rewritten@example.invalid>")
        new = git(self.repo, "rev-parse", "HEAD").strip()
        self.assertNotEqual(new, self.head)
        self.assertEqual(git(self.repo, "rev-parse", f"{new}^{{tree}}"), git(self.repo, "rev-parse", f"{self.head}^{{tree}}"))
        return new

    def test_head_and_its_ancestors_are_on_the_history(self) -> None:
        self.assertEqual(scan.commit_standing(self.repo, self.head), "ancestor")
        self.assertEqual(scan.commit_standing(self.repo, self.first), "ancestor")
        self.assertEqual(scan.commit_standing(self.repo, self.first[:7]), "ancestor")

    def test_a_rewritten_commit_with_the_same_tree_is_left_behind(self) -> None:
        new = self.rewrite()
        self.assertEqual(scan.commit_standing(self.repo, self.head), "elsewhere")
        self.assertEqual(scan.commit_standing(self.repo, new), "ancestor")
        self.assertEqual(scan.commit_standing(self.repo, self.first), "ancestor")

    def test_a_fresh_clone_after_a_rewrite_is_missing_the_old_commit(self) -> None:
        self.rewrite()
        clone = self.parent / "clone"
        git(self.parent, "clone", "-q", "--no-local", str(self.repo), str(clone))
        self.assertEqual(scan.commit_standing(clone, self.head), "missing")
        self.assertIsNone(scan.changed_since(clone, self.head))

    def test_an_unknown_commit_or_a_non_id_is_missing(self) -> None:
        for commit in ("0" * 40, "--output=elsewhere", "", None, 7):
            with self.subTest(commit=commit):
                self.assertEqual(scan.commit_standing(self.repo, commit), "missing")

    def test_a_folder_that_is_not_a_repo_fails(self) -> None:
        with self.assertRaisesRegex(scan.ScanError, "not a git repository"):
            scan.commit_standing(self.parent, self.head)


if __name__ == "__main__":
    unittest.main()
