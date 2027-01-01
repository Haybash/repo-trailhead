"""Tests for Pages setup (D25): host detection in the scanner, pages_setup.py's plan, and the
`trailhead pages` command, including the upgrade path for a map made before D25."""

from __future__ import annotations

import hashlib
import importlib.machinery
import importlib.util
import json
import os
import pty
import select
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fixture_repos import ROOT, git, make_repo
from test_render import NEEDS_NODE, page_data, prepare, run

sys.path.insert(0, str(ROOT / "shared" / "scan"))
sys.path.insert(0, str(ROOT / "skills" / "repo-atlas" / "scripts"))
import pages_setup
import scan

GITHUB = {"kind": "github", "url": "https://github.com/example-org/handbook"}
GITLAB = {"kind": "gitlab", "url": "https://git.example.com/team/sub/handbook"}


class ForgeFromRemoteTest(unittest.TestCase):
    """The scanner names the forge from origin's URL, without credentials or port."""

    def test_github_forms(self) -> None:
        for url in ("git@github.com:o/r.git", "https://someone:abc123@github.com/o/r", "ssh://git@github.com/o/r.git"):
            with self.subTest(url=url):
                self.assertEqual(scan.forge_from_remote(url), {"kind": "github", "url": "https://github.com/o/r"})

    def test_gitlab_com_with_subgroups(self) -> None:
        self.assertEqual(scan.forge_from_remote("git@gitlab.com:team/sub/proj.git"),
                         {"kind": "gitlab", "url": "https://gitlab.com/team/sub/proj"})

    def test_self_hosted_gitlab_only_when_named(self) -> None:
        url = "ssh://git@git.example.com:2222/team/proj.git"
        self.assertIsNone(scan.forge_from_remote(url))
        self.assertEqual(scan.forge_from_remote(url, ("Git.Example.com",)),
                         {"kind": "gitlab", "url": "https://git.example.com/team/proj"})

    def test_unknown_hosts_and_odd_paths_give_none(self) -> None:
        for url in ("https://bitbucket.org/o/r.git", "https://github.com/o/r/extra", "https://gitlab.com/solo",
                    "https://gitlab.com/g/../p"):
            with self.subTest(url=url):
                self.assertIsNone(scan.forge_from_remote(url))


class ScanHostTest(unittest.TestCase):
    """`trailhead scan --gitlab-host` records the forge and remembers the host for later scans."""

    def test_flag_is_saved_and_reused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(Path(tmp) / "r", {"a.txt": "a\n"})
            git(repo, "remote", "add", "origin", "https://git.example.com/team/r.git")
            work = Path(tmp) / "work"
            first = run("scan", repo, "--work", work, "--gitlab-host", "git.example.com")
            self.assertEqual(first.returncode, 0, first.stderr)
            (work / "facts.json").unlink()
            again = run("scan", repo, "--work", work)
            self.assertEqual(again.returncode, 0, again.stderr)
            facts = json.loads((work / "facts.json").read_text("utf-8"))
        self.assertEqual(facts["schema_version"], 2)
        self.assertEqual(facts["repo"]["forge"], {"kind": "gitlab", "url": "https://git.example.com/team/r"})
        self.assertIsNone(facts["repo"]["github_url"])


def page_with_links(links: dict[str, str], pages: dict[str, str]) -> str:
    """A rendered-looking map page whose embedded data holds `links` and `pages` (render.data_json)."""
    data = json.dumps({"map": {}, "layout": {}, "links": links, "pages": pages})
    return f'<!DOCTYPE html>\n<script type="application/json" id="trailhead-data">{data}</script>\n'


def pages_repo(parent: Path, files: dict[str, str] | None = None) -> Path:
    """A committed repo with a rendered-looking map page in docs/repo-atlas that links nothing
    outside docs/."""
    return make_repo(parent / "repo", {"README.md": "# r\n", "docs/repo-atlas/map.html": page_with_links({}, {}),
                                       **(files or {})})


class PlanTest(unittest.TestCase):
    """pages_setup.plan_pages plans the right files and stops on every clash."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.parent = Path(self.tmp.name)

    def plan(self, repo: Path, forge: dict | None, **kwargs) -> pages_setup.PagesPlan:
        return pages_setup.plan_pages(repo, forge, repo / "docs" / "repo-atlas", scan.tracked_paths(repo), **kwargs)

    def test_github_plans_nojekyll_index_and_the_settings_step(self) -> None:
        repo = pages_repo(self.parent)
        plan = self.plan(repo, GITHUB)
        self.assertEqual([c.path for c in plan.changes], ["docs/.nojekyll", "docs/index.html"])
        self.assertIn('url=repo-atlas/map.html"', plan.changes[1].new)
        self.assertIn("Settings > Pages", plan.steps[0])

    def test_pages_addresses(self) -> None:
        """The likely Pages address of the map; none for a self-hosted GitLab."""
        repo = pages_repo(self.parent)
        cases = {
            "https://github.com/Example-Org/handbook": "https://example-org.github.io/handbook/repo-atlas/map.html",
            "https://github.com/someone/someone.github.io": "https://someone.github.io/repo-atlas/map.html",
            "https://gitlab.com/team/sub/handbook": "https://team.gitlab.io/sub/handbook/repo-atlas/map.html",
        }
        for url, address in cases.items():
            with self.subTest(url=url):
                kind = "github" if "github" in url else "gitlab"
                self.assertEqual(self.plan(repo, {"kind": kind, "url": url}).address, address)
        plan = self.plan(repo, GITLAB)
        self.assertIsNone(plan.address)
        self.assertIn("pages address: unknown", pages_setup.describe(plan))

    def test_no_index_and_an_existing_index_is_kept(self) -> None:
        repo = pages_repo(self.parent, {"docs/index.html": "<p>home</p>\n"})
        self.assertEqual([c.path for c in self.plan(repo, GITHUB, index=False).changes], ["docs/.nojekyll"])
        plan = self.plan(repo, GITHUB)
        self.assertEqual([c.path for c in plan.changes], ["docs/.nojekyll"])
        self.assertTrue([note for note in plan.notes if "docs/index.html exists" in note])

    def test_versioning_leaves_a_customised_redirect_alone(self) -> None:
        target = "repo-atlas/map.html?v=aaaaaaaaaaaaaaaa"
        custom = pages_setup.redirect_page(target).replace("Repo map", "Our map")
        repo = pages_repo(self.parent, {"docs/index.html": custom})
        plan = self.plan(repo, GITHUB, version_links=True)
        self.assertEqual([c.path for c in plan.changes], ["docs/.nojekyll"])
        self.assertIn("docs/index.html exists", plan.notes[0])

    def test_versioning_does_not_rewrite_a_redirect_through_a_symlink(self) -> None:
        repo = pages_repo(self.parent, {"home.html": pages_setup.redirect_page("repo-atlas/map.html")})
        (repo / "docs/index.html").symlink_to("../home.html")
        plan = self.plan(repo, GITHUB, version_links=True)
        self.assertEqual([c.path for c in plan.changes], ["docs/.nojekyll"])
        self.assertIn("symlink", plan.notes[0])

    def test_gitlab_without_ci_creates_job_and_ci_file(self) -> None:
        repo = pages_repo(self.parent)
        plan = self.plan(repo, GITLAB, index=False)
        changes = {c.path: c for c in plan.changes}
        self.assertEqual(sorted(changes), [".gitlab-ci.yml", ".gitlab/trailhead-pages.yml"])
        self.assertIsNone(changes[".gitlab-ci.yml"].old)
        self.assertEqual(changes[".gitlab-ci.yml"].new, "include:\n  - local: '.gitlab/trailhead-pages.yml'\n")
        self.assertIn("cp -r docs public", changes[".gitlab/trailhead-pages.yml"].new)

    def test_gitlab_adds_one_line_to_an_include_list(self) -> None:
        ci = "stages: [test, deploy]\ninclude:\n  # shared\n  - project: g/templates\n    file: ci.yml\ntest:\n  script: [make]\n"
        repo = pages_repo(self.parent, {".gitlab-ci.yml": ci})
        plan = self.plan(repo, GITLAB, index=False)
        new = {c.path: c.new for c in plan.changes}[".gitlab-ci.yml"]
        self.assertEqual(new, ci.replace("include:\n", "include:\n  - local: '.gitlab/trailhead-pages.yml'\n"))
        self.assertTrue([note for note in plan.notes if "stages" in note])

    def test_gitlab_adds_to_an_unindented_list_and_keeps_crlf(self) -> None:
        """YAML allows list items at the key's own indent; a CRLF file keeps its endings."""
        self.assertEqual(pages_setup.include_ci("include:\n- local: a.yml\n"),
                         "include:\n- local: '.gitlab/trailhead-pages.yml'\n- local: a.yml\n")
        self.assertEqual(pages_setup.include_ci("include:\r\n  - local: a.yml\r\n"),
                         "include:\r\n  - local: '.gitlab/trailhead-pages.yml'\r\n  - local: a.yml\r\n")

    def test_jekyll_home_page_gets_a_note(self) -> None:
        repo = pages_repo(self.parent, {"docs/index.md": "# Home\n"})
        plan = self.plan(repo, GITHUB)
        self.assertTrue([note for note in plan.notes if "docs/index.md" in note])

    def test_gitlab_pages_keyword_in_a_job_gets_a_note(self) -> None:
        repo = pages_repo(self.parent, {".gitlab-ci.yml": "site:\n  pages:\n    publish: out\n"})
        plan = self.plan(repo, GITLAB, index=False)
        self.assertTrue([note for note in plan.notes if "pages: keyword" in note])

    def test_a_symlink_out_of_the_repo_stops_the_plan(self) -> None:
        repo = pages_repo(self.parent)
        outside = self.parent / "outside"
        outside.mkdir()
        (repo / ".gitlab").symlink_to(outside)
        with self.assertRaisesRegex(pages_setup.PagesError, "outside the repo"):
            self.plan(repo, GITLAB, index=False)

    def test_a_failed_write_names_what_was_written(self) -> None:
        repo = pages_repo(self.parent)
        plan = pages_setup.PagesPlan("gitlab", [pages_setup.FileChange("docs/ok.txt", None, "x"),
                                                pages_setup.FileChange("docs/repo-atlas/map.html/x", None, "x")])
        with self.assertRaisesRegex(pages_setup.PagesError, "ok.txt"):
            pages_setup.apply(plan, repo)

    def test_commit_pushed_refuses_odd_commits(self) -> None:
        repo = pages_repo(self.parent)
        for commit in (None, 123, "--all", "HEAD"):
            with self.subTest(commit=commit):
                self.assertFalse(pages_setup.commit_pushed(repo, commit))

    def test_gitlab_appends_include_when_there_is_none(self) -> None:
        self.assertEqual(pages_setup.include_ci("test:\n  script: [make]\n"),
                         "test:\n  script: [make]\n\ninclude:\n  - local: '.gitlab/trailhead-pages.yml'\n")
        self.assertEqual(pages_setup.include_ci("test:\r\n  script: [make]\r\n"),
                         "test:\r\n  script: [make]\r\n\r\ninclude:\r\n  - local: '.gitlab/trailhead-pages.yml'\r\n")

    def test_gitlab_include_already_there_changes_nothing(self) -> None:
        ci = "include:\n  - local: '.gitlab/trailhead-pages.yml'\n"
        repo = pages_repo(self.parent, {".gitlab-ci.yml": ci, ".gitlab/trailhead-pages.yml": pages_setup.GITLAB_JOB})
        self.assertEqual(self.plan(repo, GITLAB, index=False).changes, [])

    def test_clashes_stop_the_plan(self) -> None:
        cases = {
            "pages job": ({".gitlab-ci.yml": "pages:\n  script: [echo]\n"}, GITLAB),
            "one-line include": ({".gitlab-ci.yml": "include: 'other.yml'\n"}, GITLAB),
            "map-form include": ({".gitlab-ci.yml": "include:\n  local: other.yml\n"}, GITLAB),
            "tracked public": ({"public/index.html": "x\n"}, GITLAB),
            "changed job file": ({".gitlab/trailhead-pages.yml": "pages: {}\n"}, GITLAB),
            "pages workflow": ({".github/workflows/site.yml": "steps:\n  - uses: actions/deploy-pages@v4\n"}, GITHUB),
            "gh-pages action": ({".github/workflows/site.yml": "steps:\n  - uses: peaceiris/actions-gh-pages@v3\n"}, GITHUB),
            "jekyll site": ({"docs/_config.yml": "title: x\n"}, GITHUB),
        }
        for name, (files, forge) in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                repo = pages_repo(Path(tmp), files)
                with self.assertRaises(pages_setup.PagesError):
                    self.plan(repo, forge)

    def test_no_forge_or_map_outside_docs_stops(self) -> None:
        repo = pages_repo(self.parent)
        with self.assertRaisesRegex(pages_setup.PagesError, "--gitlab-host"):
            self.plan(repo, None)
        with self.assertRaisesRegex(pages_setup.PagesError, "into docs/"):
            pages_setup.plan_pages(repo, GITHUB, self.parent / "elsewhere", [])


class ForgeLinkCheckTest(unittest.TestCase):
    """TASK-22: a map page drawn before the scan recorded the forge, or for another host, stops
    the plan, since its links outside docs/ would be 404s on Pages."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.parent = Path(self.tmp.name)

    def plan_with_page(self, page: str, forge: dict) -> pages_setup.PagesPlan:
        repo = pages_repo(self.parent, {"docs/repo-atlas/map.html": page})
        return pages_setup.plan_pages(repo, forge, repo / "docs" / "repo-atlas", scan.tracked_paths(repo))

    def test_a_page_without_forge_links_stops_the_plan(self) -> None:
        page = page_with_links({"src": "../../src", "README.md": "../../README.md", "docs/a.md": "../a.md"}, {})
        with self.assertRaisesRegex(pages_setup.PagesError, r"2 file\(s\).*README.md, src.*render` again"):
            self.plan_with_page(page, GITLAB)

    def test_links_to_another_host_stop_the_plan(self) -> None:
        page = page_with_links({"src": "../../src"}, {"src": "https://github.com/example-org/handbook/tree/abc/src"})
        with self.assertRaisesRegex(pages_setup.PagesError, "git.example.com/team/sub/handbook link for 1"):
            self.plan_with_page(page, GITLAB)

    def test_a_page_with_forge_links_passes(self) -> None:
        page = page_with_links({"src": "../../src", "docs/a.md": "../a.md"},
                               {"src": "https://git.example.com/team/sub/handbook/-/tree/abc/src"})
        self.assertEqual(self.plan_with_page(page, GITLAB).kind, "gitlab")

    def test_a_page_with_no_data_stops_the_plan(self) -> None:
        with self.assertRaisesRegex(pages_setup.PagesError, "no link table"):
            self.plan_with_page("<!DOCTYPE html>\n", GITHUB)


class PagesCommandTest(unittest.TestCase):
    """`trailhead pages`: --check writes nothing, no terminal and no --yes writes nothing, --yes
    writes; warns when the map's commit isn't pushed."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        parent = Path(self.tmp.name)
        self.repo = pages_repo(parent)
        git(self.repo, "remote", "add", "origin", "git@gitlab.com:team/repo.git")
        commit = git(self.repo, "rev-parse", "HEAD").strip()
        (self.repo / "docs" / "repo-atlas" / "map.json").write_text(json.dumps({"repo": {"commit": commit}}), "utf-8")
        self.work = parent / "work"
        scanned = run("scan", self.repo, "--work", self.work)
        self.assertEqual(scanned.returncode, 0, scanned.stderr)

    def pages(self, *flags: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ROOT / "trailhead"), "pages", str(self.repo), "--work",
                               str(self.work), *flags], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              check=False)

    def test_check_shows_the_diff_and_writes_nothing(self) -> None:
        result = self.pages("--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("+++ b/.gitlab/trailhead-pages.yml", result.stdout)
        self.assertIn("by hand:", result.stdout)
        self.assertIn("isn't on any fetched remote branch", result.stderr)
        self.assertFalse((self.repo / ".gitlab-ci.yml").exists())

    def test_without_a_terminal_or_yes_nothing_is_written(self) -> None:
        result = self.pages()
        self.assertEqual(result.returncode, 1)
        self.assertIn("confirm with --yes", result.stderr)
        self.assertFalse((self.repo / ".gitlab").exists())

    def test_yes_writes_the_files_and_a_second_run_has_nothing_to_do(self) -> None:
        result = self.pages("--yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.repo / ".gitlab" / "trailhead-pages.yml").read_text("utf-8"), pages_setup.GITLAB_JOB)
        self.assertTrue((self.repo / "docs" / "index.html").is_file())
        again = self.pages("--yes")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("nothing to write", again.stdout)

    def test_version_tracks_the_html_in_the_address_and_generated_redirect(self) -> None:
        page = self.repo / "docs/repo-atlas/map.html"
        index = self.repo / "docs/index.html"
        self.assertEqual(self.pages("--yes").returncode, 0)
        plain = pages_setup.redirect_page("repo-atlas/map.html")
        self.assertEqual(index.read_text("utf-8"), plain)
        for content in (page.read_bytes(), page.read_bytes() + b"\r\n"):
            page.write_bytes(content)
            target = "repo-atlas/map.html?v=" + hashlib.sha256(content).hexdigest()[:16]
            before = index.read_bytes()
            preview = self.pages("--version-links", "--check")
            self.assertEqual(preview.returncode, 0, preview.stderr)
            self.assertIn("pages address: https://team.gitlab.io/repo/" + target, preview.stdout)
            self.assertIn("url=" + target, preview.stdout)
            self.assertEqual(index.read_bytes(), before)
            self.assertEqual(self.pages("--version-links", "--yes").returncode, 0)
            self.assertEqual(index.read_text("utf-8"), pages_setup.redirect_page(target))
            self.assertIn("nothing to write", self.pages("--version-links", "--check").stdout)
        self.assertEqual(self.pages("--yes").returncode, 0)
        self.assertEqual(index.read_text("utf-8"), plain)

    def test_versioned_address_without_an_index(self) -> None:
        result = self.pages("--no-index", "--version-links", "--yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("map.html?v=", result.stdout)
        self.assertFalse((self.repo / "docs/index.html").exists())

    def in_terminal(self, reply: bytes) -> tuple[int, str]:
        """Run `trailhead pages` in a pseudo-terminal, send `reply` at its question; return the
        exit code and the output."""
        pid, fd = pty.fork()
        if pid == 0:
            os.execv(sys.executable, [sys.executable, str(ROOT / "trailhead"), "pages", str(self.repo),
                                      "--work", str(self.work)])
        output = b""
        while True:
            ready, _, _ = select.select([fd], [], [], 30)
            if not ready:
                break
            try:
                chunk = os.read(fd, 4096)
            except OSError:
                break
            if not chunk:
                break
            output += chunk
            if b"[y/N]" in chunk:
                os.write(fd, reply)
        _, status = os.waitpid(pid, 0)
        os.close(fd)
        return os.waitstatus_to_exitcode(status), output.decode("utf-8", "replace")

    @unittest.skipUnless(hasattr(os, "fork"), "needs a pseudo-terminal")
    def test_in_a_terminal_it_asks_and_only_yes_writes(self) -> None:
        for reply in (b"n\n", b"\x04", b"\n"):
            with self.subTest(reply=reply):
                code, output = self.in_terminal(reply)
                self.assertEqual(code, 1, output)
                self.assertIn("nothing was written", output)
                self.assertFalse((self.repo / ".gitlab").exists())
        code, output = self.in_terminal(b"y\n")
        self.assertEqual(code, 0, output)
        self.assertTrue((self.repo / ".gitlab" / "trailhead-pages.yml").is_file())

    def test_yes_keeps_crlf_in_an_existing_ci_file(self) -> None:
        (self.repo / ".gitlab-ci.yml").write_bytes(b"test:\r\n  script: [make]\r\n")
        result = self.pages("--yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        written = (self.repo / ".gitlab-ci.yml").read_bytes()
        self.assertEqual(written, b"test:\r\n  script: [make]\r\n\r\ninclude:\r\n"
                                  b"  - local: '.gitlab/trailhead-pages.yml'\r\n")

    def test_yes_keeps_crlf_when_adding_to_an_include_list(self) -> None:
        (self.repo / ".gitlab-ci.yml").write_bytes(b"include:\r\n  - local: a.yml\r\n")
        result = self.pages("--yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.repo / ".gitlab-ci.yml").read_bytes(),
                         b"include:\r\n  - local: '.gitlab/trailhead-pages.yml'\r\n  - local: a.yml\r\n")

    def test_a_clash_writes_nothing_and_fails(self) -> None:
        (self.repo / ".gitlab-ci.yml").write_text("pages:\n  script: [echo]\n", "utf-8")
        result = self.pages("--yes")
        self.assertEqual(result.returncode, 1)
        self.assertIn("already has a pages job", result.stderr)
        self.assertFalse((self.repo / ".gitlab").exists())

    def test_old_facts_ask_for_a_new_scan(self) -> None:
        facts_path = self.work / "facts.json"
        facts = json.loads(facts_path.read_text("utf-8"))
        facts["schema_version"] = 1
        facts_path.write_text(json.dumps(facts), "utf-8")
        result = self.pages("--check")
        self.assertEqual(result.returncode, 2)
        self.assertIn("run `trailhead scan` again", result.stderr)


@NEEDS_NODE
class UpgradePathTest(unittest.TestCase):
    """A map drawn before D25 gets GitLab links from `scan` and `render` alone, with no skill
    rerun, and its content is unchanged."""

    def test_rescan_and_render_switch_an_existing_map_to_gitlab_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo, work, staged = prepare("mixed", Path(tmp))
            out = repo / "docs" / "repo-atlas"
            out.mkdir(parents=True)
            shutil.copy(staged / "map.json", out / "map.json")
            first = run("render", repo, "--work", work)
            self.assertEqual(first.returncode, 0, first.stderr)
            before = json.loads((out / "map.json").read_text("utf-8"))
            self.assertTrue(all("github.com" in url for url in page_data((out / "map.html").read_text("utf-8"))["pages"].values()))

            git(repo, "remote", "set-url", "origin", "ssh://git@git.example.com:2222/team/sub/weather-digest.git")
            scanned = run("scan", repo, "--work", work, "--gitlab-host", "git.example.com")
            self.assertEqual(scanned.returncode, 0, scanned.stderr)
            again = run("render", repo, "--work", work)
            self.assertEqual(again.returncode, 0, again.stderr)
            pages = page_data((out / "map.html").read_text("utf-8"))["pages"]
            after = json.loads((out / "map.json").read_text("utf-8"))
        self.assertTrue(pages)
        for url in pages.values():
            self.assertTrue(url.startswith("https://git.example.com/team/sub/weather-digest/-/"), url)
        self.assertEqual(before, after)


class RenderWarningTest(unittest.TestCase):
    """TASK-22: `trailhead render` warns about missing forge links only for a page in docs/ that
    links something outside docs/ while no forge is known."""

    @classmethod
    def setUpClass(cls) -> None:
        loader = importlib.machinery.SourceFileLoader("trailhead_command", str(ROOT / "trailhead"))
        cls.command = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.command)

    def warning(self, out: str, sources: list[str], forge: dict | None) -> str | None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            map_data = {"repo": {"commit": "abc"}, "nodes": [{"sources": sources}]}
            return self.command.pages_link_warning(repo, repo / out, map_data, {"repo": {"forge": forge}})

    def test_warns_for_a_page_in_docs_with_outside_links_and_no_forge(self) -> None:
        self.assertIn("--gitlab-host", self.warning("docs/repo-atlas", ["src", "docs/a.md"], None))

    def test_quiet_outside_docs_with_only_docs_links_or_with_a_forge(self) -> None:
        self.assertIsNone(self.warning("atlas", ["src"], None))
        self.assertIsNone(self.warning("docs/repo-atlas", ["docs/a.md", "docs"], None))
        self.assertIsNone(self.warning("docs/repo-atlas", ["src"], GITLAB))


@NEEDS_NODE
class SelfHostedEndToEndTest(unittest.TestCase):
    """TASK-22: on a self-hosted GitLab, the order that broke links (render, then scan with
    --gitlab-host) is caught by `trailhead pages`, and the fixed order gives folder links to
    /-/tree/ and file links to /-/blob/ on the self-hosted host, at the map's commit."""

    HOST = "https://git.example.com/team/sub/weather-digest"

    def test_stale_page_is_stopped_and_a_fresh_render_links_the_host(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo, work, staged = prepare("mixed", Path(tmp))
            out = repo / "docs" / "repo-atlas"
            out.mkdir(parents=True)
            shutil.copy(staged / "map.json", out / "map.json")
            git(repo, "remote", "set-url", "origin", "git@git.example.com:team/sub/weather-digest.git")
            unknown = run("scan", repo, "--work", work)
            self.assertEqual(unknown.returncode, 0, unknown.stderr)
            drawn = run("render", repo, "--work", work)
            self.assertEqual(drawn.returncode, 0, drawn.stderr)
            self.assertIn("--gitlab-host", drawn.stderr)

            scanned = run("scan", repo, "--work", work, "--gitlab-host", "git.example.com")
            self.assertEqual(scanned.returncode, 0, scanned.stderr)
            stale = run("pages", repo, "--work", work, "--check")
            self.assertEqual(stale.returncode, 1)
            self.assertIn("run `trailhead render` again", stale.stderr)

            again = run("render", repo, "--work", work)
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertNotIn("--gitlab-host", again.stderr)
            fresh = run("pages", repo, "--work", work, "--check")
            self.assertEqual(fresh.returncode, 0, fresh.stderr)
            data = page_data((out / "map.html").read_text("utf-8"))
            commit = json.loads((out / "map.json").read_text("utf-8"))["repo"]["commit"]
            folders = [target for target in data["pages"] if (repo / target.partition("#")[0]).is_dir()]
            files = [target for target in data["pages"] if (repo / target.partition("#")[0]).is_file()]
        self.assertTrue(folders and files)
        for target in folders:
            self.assertEqual(data["pages"][target], f"{self.HOST}/-/tree/{commit}/{target.rstrip('/')}")
        for target in files:
            self.assertTrue(data["pages"][target].startswith(f"{self.HOST}/-/blob/{commit}/{target.partition('#')[0]}"))
        outside = [target for target in data["links"] if target != "docs" and not target.startswith("docs/")]
        self.assertEqual(sorted(data["pages"]), sorted(outside))


if __name__ == "__main__":
    unittest.main()
