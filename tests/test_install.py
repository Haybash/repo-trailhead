"""Tests for `install.sh --check`: it reports dead skill links into its own checkout, and changes
nothing. Every test runs a copy of the script in a made-up checkout, with a temporary HOME and both
skill folders inside it, so your real skill folders are never touched."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fixture_repos import ROOT

SKILLS = ("repo-atlas", "repo-quiz")
DEAD = "dead link into this repo"
REMOVE = "remove the link with: "


def make_checkout(folder: Path) -> Path:
    """Make a checkout with install.sh, two skills and up-to-date Node packages, so its check is
    clean once the skills are linked."""
    for name in SKILLS:
        (folder / "skills" / name).mkdir(parents=True)
        (folder / "skills" / name / "SKILL.md").write_text("# skill\n", "utf-8")
    shutil.copy2(ROOT / "install.sh", folder / "install.sh")
    package = folder / "node_modules" / "lucide-static" / "package.json"
    package.parent.mkdir(parents=True)
    package.write_text(json.dumps({"version": "1.0.0"}), "utf-8")
    (folder / "package-lock.json").write_text(
        json.dumps({"packages": {"node_modules/lucide-static": {"version": "1.0.0"}}}), "utf-8")
    return folder


def snapshot(folder: Path) -> dict[str, tuple[int, int, str | bytes]]:
    """Map every path under `folder`, without following links, to its mode, change time and
    content (a link's target, a file's bytes)."""
    found = {}
    for parent, folders, files in os.walk(folder):
        for name in (".", *folders, *files):
            path = Path(parent, name)
            info = path.lstat()
            content: str | bytes = ""
            if path.is_symlink():
                content = os.readlink(path)
            elif path.is_file():
                content = path.read_bytes()
            found[str(path)] = (info.st_mode, info.st_mtime_ns, content)
    return found


@unittest.skipUnless(shutil.which("node"), "install.sh checks the Node packages with Node.js")
class DeadLinkCheckTest(unittest.TestCase):
    """`install.sh --check` with links whose target is gone, next to healthy and foreign ones."""

    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        # Resolved, because install.sh links to the checkout's real path (macOS: /private/var).
        self.tmp = Path(scratch.name).resolve()
        self.repo = make_checkout(self.tmp / "repo-trailhead")
        self.home = self.tmp / "home"
        self.claude = self.home / "claude skills"
        self.copilot = self.home / ".copilot" / "skills"
        for root in (self.claude, self.copilot):
            root.mkdir(parents=True)
            for name in SKILLS:
                (root / name).symlink_to(self.repo / "skills" / name)

    def check(self) -> subprocess.CompletedProcess[str]:
        """Run `install.sh --check` on the temporary folders, and assert it changed nothing."""
        env = {**os.environ, "HOME": str(self.home), "TRAILHEAD_CLAUDE_SKILLS": str(self.claude),
               "TRAILHEAD_COPILOT_SKILLS": str(self.copilot),
               "PATH": os.pathsep.join((str(Path(sys.executable).parent), os.environ["PATH"]))}
        before = snapshot(self.tmp)
        result = subprocess.run(["bash", str(self.repo / "install.sh"), "--check"], env=env,
                                capture_output=True, text=True, check=False)
        self.assertEqual(snapshot(self.tmp), before)
        self.assertEqual(result.stderr, "")
        return result

    def dead_lines(self, result: subprocess.CompletedProcess[str]) -> list[str]:
        """The report's lines about dead links."""
        return [line for line in result.stdout.splitlines() if DEAD in line]

    def assert_clean(self) -> None:
        """Assert the check finds nothing wrong."""
        result = self.check()
        self.assertEqual(self.dead_lines(result), [])
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_healthy_setup_is_clean(self) -> None:
        self.assert_clean()

    def test_lists_every_dead_link_in_both_folders(self) -> None:
        dead = [self.claude / "trailhead-map", self.claude / ".hidden", self.copilot / "trailhead-map",
                self.copilot / "old-quiz"]
        for link in dead:
            link.symlink_to(self.repo / "skills" / link.name)
        result = self.check()
        self.assertEqual(result.returncode, 1)
        lines = self.dead_lines(result)
        self.assertEqual(len(lines), len(dead), result.stdout)
        for link in dead:
            shown = str(link).replace(" ", "\\ ")
            with self.subTest(link=link):
                self.assertEqual(len([line for line in lines if line.endswith(f"{REMOVE}rm -- {shown})")]), 1, lines)

    def test_a_dead_link_in_either_folder_alone_fails(self) -> None:
        for root in (self.claude, self.copilot):
            with self.subTest(root=root):
                link = root / "trailhead-map"
                link.symlink_to(self.repo / "skills" / "trailhead-map")
                result = self.check()
                self.assertEqual(result.returncode, 1)
                self.assertEqual(len(self.dead_lines(result)), 1, result.stdout)
                link.unlink()

    def test_leaves_foreign_links_and_real_folders_alone(self) -> None:
        other = self.tmp / "other"
        other.mkdir()
        (self.claude / "real-folder").mkdir()
        for name, target in {
            "foreign-good": other,
            "foreign-dead": other / "gone",
            "sibling": self.tmp / "repo-trailhead-old" / "skills" / "gone",
            "sibling-newline": f"{self.repo}\n",
            "climbs-out": self.repo / ".." / "other" / "gone",
            "climbs-out-of-gone": self.repo / "gone" / ".." / ".." / "other" / "gone",
            "loop": self.claude / "loop",
            "live-in-repo": self.repo / "node_modules",
        }.items():
            (self.claude / name).symlink_to(target)
        self.assert_clean()

    def test_finds_the_repo_through_a_linked_folder(self) -> None:
        (self.tmp / "alias").symlink_to(self.repo)
        (self.claude / "old").symlink_to(self.tmp / "alias" / "skills" / "old")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(self.dead_lines(result)), 1, result.stdout)

    def test_current_skill_with_a_dead_link_is_reported_once(self) -> None:
        link = self.claude / "repo-atlas"
        link.unlink()
        link.symlink_to(self.repo / "skills" / "trailhead-map")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(self.dead_lines(result)), 1, result.stdout)
        self.assertEqual(result.stdout.count(REMOVE), 1, result.stdout)
        self.assertNotIn("left alone", result.stdout)

    def test_missing_and_empty_folders(self) -> None:
        shutil.rmtree(self.claude)
        for link in self.copilot.iterdir():
            link.unlink()
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.count("not linked yet"), 2 * len(SKILLS), result.stdout)
        self.assertEqual(self.dead_lines(result), [])

    def test_printed_command_removes_only_the_dead_link(self) -> None:
        for name in ("two words", "it's", 'say "hi"', "-rf", "$(touch pwned)", "`touch pwned`; *", "new\nline",
                     "esc\x1b[31m", "back\\slash", "caf\u00e9"):
            with self.subTest(name=name):
                link = self.claude / name
                link.symlink_to(self.repo / "skills" / name)
                lines = self.dead_lines(self.check())
                self.assertEqual(len(lines), 1, lines)
                self.assertNotIn("\x1b", lines[0])
                command = lines[0].split(REMOVE, 1)[1].removesuffix(")")
                before = snapshot(self.tmp)
                subprocess.run(["bash", "-c", command], cwd=self.tmp, check=True)
                after = snapshot(self.tmp)
                self.assertEqual(before.keys() - after.keys(), {str(link)})
                self.assertEqual(after.keys() - before.keys(), set())
                self.assert_clean()

    def assert_only_dead(self, links: list[Path]) -> list[str]:
        """Assert the check fails and lists exactly `links`, each once with its own removal
        command. Return those commands."""
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stdout)
        commands = [line.split(REMOVE, 1)[1].removesuffix(")") for line in self.dead_lines(result)]
        self.assertEqual(sorted(shlex.split(command) for command in commands),
                         sorted(["rm", "--", str(link)] for link in links), result.stdout)
        self.assertNotIn("left alone", result.stdout)
        return commands

    def test_lists_dead_relative_links_in_both_folders(self) -> None:
        dead = []
        for root in (self.claude, self.copilot):
            repo = os.path.relpath(self.repo, root)
            for name, target in {
                "plain": f"{repo}/skills/gone",
                "dots": f"./{repo}/./skills/../skills//gone/",
                "through-missing": f"{repo}/gone/../skills/also-gone",
                "through-missing-outside": f"gone/../{repo}/skills/gone",
                "leaves-and-returns": f"{repo}/../{self.repo.name}/skills/gone",
                "repo-root": f"{repo}/gone/..",
                "below-a-file": f"{repo}/install.sh/gone",
            }.items():
                (root / name).symlink_to(target)
                dead.append(root / name)
        self.assert_only_dead(dead)

    def test_leaves_relative_lookalikes_alone(self) -> None:
        (self.tmp / "other").mkdir()
        (self.repo / "way-out").symlink_to(self.tmp / "other")
        for root in (self.claude, self.copilot):
            repo = os.path.relpath(self.repo, root)
            for name, target in {
                "sibling": f"{repo}-old/skills/gone",
                "shorter-sibling": f"{repo[:-1]}/skills/gone",
                "leaves": f"{repo}/../other/gone",
                "leaves-through-missing": f"{repo}/gone/../../other/gone",
                "leaves-through-link": f"{repo}/way-out/gone",
                "leaves-through-missing-and-link": f"{repo}/gone/../way-out/gone",
                "same-name-elsewhere": f"{self.repo.name}/skills/gone",
                "names-the-repo-path": f".{self.repo}/skills/gone",
                "foreign-good": os.path.relpath(self.tmp / "other", root),
                "live-in-repo": f"{repo}/node_modules",
            }.items():
                (root / name).symlink_to(target)
        self.assert_clean()

    def test_relative_link_starts_from_the_real_folder(self) -> None:
        real = self.tmp / "dot files" / "deep" / "er" / "skills"
        real.parent.mkdir(parents=True)
        self.claude.rename(real)
        self.claude.symlink_to(real)
        (self.claude / "dead").symlink_to(os.path.relpath(self.repo / "skills" / "gone", real))
        # Read from the linked spelling, this one would seem to enter the repo.
        (self.claude / "foreign").symlink_to(os.path.relpath(self.repo / "skills" / "gone", self.claude))
        self.assert_only_dead([self.claude / "dead"])

    def test_follows_a_chain_of_links(self) -> None:
        other = self.tmp / "other"
        other.mkdir()
        (other / "second").symlink_to("third")
        (other / "third").symlink_to(os.path.relpath(self.repo / "skills" / "gone", other))
        (other / "elsewhere").symlink_to("gone")
        (self.repo / "loop").symlink_to("loop")
        (self.claude / "into-repo").symlink_to(other / "second")
        (self.claude / "foreign").symlink_to(other / "elsewhere")
        (self.claude / "endless").symlink_to(self.repo / "loop")
        self.assert_only_dead([self.claude / "into-repo"])

    def test_finds_the_repo_in_another_letter_case(self) -> None:
        spelled = self.tmp / self.repo.name.upper()
        if not spelled.exists():
            self.skipTest("this disk tells upper and lower case apart")
        (self.claude / "absolute").symlink_to(spelled / "skills" / "gone")
        (self.claude / "relative").symlink_to(os.path.relpath(spelled / "skills" / "gone", self.claude))
        self.assert_only_dead([self.claude / "absolute", self.claude / "relative"])

    def test_current_skills_with_dead_relative_links_are_reported_once(self) -> None:
        dead = []
        for root in (self.claude, self.copilot):
            for name in SKILLS:
                (root / name).unlink()
                (root / name).symlink_to(os.path.relpath(self.repo / "skills" / "gone", root))
                dead.append(root / name)
        self.assert_only_dead(dead)

    def test_spaces_in_every_path(self) -> None:
        self.repo = make_checkout(self.tmp / "my  checkouts" / "repo trailhead")
        self.copilot = self.home / "copilot  skills"
        self.copilot.mkdir()
        dead = []
        for root in (self.claude, self.copilot):
            for name in SKILLS:
                (root / name).unlink(missing_ok=True)
                (root / name).symlink_to(self.repo / "skills" / name)
            repo = os.path.relpath(self.repo, root)
            (root / "foreign one").symlink_to(f"{repo} old/skills/gone")
            (root / "foreign two").symlink_to(self.repo.parent / "repo")
            (root / "old  relative").symlink_to(f"{repo}/skills/old skill")
            (root / " old absolute ").symlink_to(self.repo / "skills" / "old skill")
            dead += [root / "old  relative", root / " old absolute "]
        commands = self.assert_only_dead(dead)
        before = snapshot(self.tmp)
        for command in commands:
            subprocess.run(["bash", "-c", command], cwd=self.tmp, check=True)
        after = snapshot(self.tmp)
        self.assertEqual(before.keys() - after.keys(), {str(link) for link in dead})
        self.assertEqual(after.keys() - before.keys(), set())
        self.assert_clean()


if __name__ == "__main__":
    unittest.main()
