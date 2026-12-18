#!/usr/bin/env python3
"""Browser checks of rendered map pages, for people building the tool: the first step of the
end-to-end suite (ROADMAP.md).

It renders a few fixture maps and opens them in Chromium through Playwright. Every problem
tools/screenshots.py reports (console errors, outside requests, text that overflows a box, a
card that hides what it shouldn't, arrows a hovered box shows, line checks) is a failure here,
and the colour switch is tested: a choice overrides the system setting, is kept between visits,
and "system" follows the system again. A quiz page built from the mixed fixture's bank, with
one level grown past 10 questions, must ask exactly 10 of them per session (Q4). Served from
a web address (a custom Pages domain, not *.github.io), its sources outside docs/ must link to
the forge, and opened as a file they must stay paths (D24, D25). The same holds for a map page
scanned with `--gitlab-host` and rendered into docs/: on a Pages address its cards link folders
to the self-hosted GitLab's /-/tree/ and files to /-/blob/ (TASK-22).

Playwright is not a dependency of this repo (install it as tools/screenshots.py says), and these
checks are not part of `python3 -m unittest discover -s tests`. Generated pages never use
Playwright. Without Playwright, or without Node.js and `npm ci` for the layout, the script
prints "skipped" and exits 0.

Usage: tools/browser_checks.py [unittest options, e.g. -v]

Exit codes: 0 every check passes (or skipped), 1 a check fails.
"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "tools"))
import fixture_maps
import screenshots

SYNC_PLAYWRIGHT = screenshots.load_playwright()
HAS_NODE = shutil.which("node") is not None and (ROOT / "node_modules" / "lucide-static").is_dir()
NEEDS_BROWSER = unittest.skipUnless(
    SYNC_PLAYWRIGHT is not None and HAS_NODE,
    "needs Playwright with Chromium (installed outside the repo) and Node.js with `npm ci`",
)
# mixed: sub-maps and docs; full: a spanning group, so hover-only arrows.
PAGES = ("mixed", "full")


def setUpModule() -> None:
    """Render each fixture in PAGES once; the tests open the pages."""
    global TMP, RENDERED
    TMP = tempfile.TemporaryDirectory()
    RENDERED = {}
    if SYNC_PLAYWRIGHT is None or not HAS_NODE:
        return
    for name in PAGES:
        with contextlib.redirect_stdout(io.StringIO()):
            page, problems = fixture_maps.render_fixture(name, Path(TMP.name) / "pages")
        if page is None or problems:
            raise AssertionError(f"{name} didn't render cleanly: {problems}")
        RENDERED[name] = page


def tearDownModule() -> None:
    TMP.cleanup()


@NEEDS_BROWSER
class PageProblemsTest(unittest.TestCase):
    """tools/screenshots.py's whole pass finds no problem: both widths, both colour schemes,
    every depth, card and sub-map, and every box hovered."""

    def test_no_page_shows_a_problem(self) -> None:
        for name, page in RENDERED.items():
            with self.subTest(page=name):
                data = screenshots.page_data(page)
                card, submap = screenshots.pick_targets(data, None, None)
                out = Path(TMP.name) / "shots" / name
                out.mkdir(parents=True)
                _, problems = screenshots.take_screenshots(
                    SYNC_PLAYWRIGHT, page, out, card, submap, screenshots.submap_ids(data["map"]), data)
                problems += screenshots.line_report(data)[1]
                self.assertEqual(problems, [])


# Runs in the page: the page's background colour and the colour switch's checked value.
THEME_JS = """() => [getComputedStyle(document.body).backgroundColor,
  document.querySelector('#theme-switch input:checked').value]"""


@NEEDS_BROWSER
class ColourSwitchTest(unittest.TestCase):
    """The colour switch picks light or dark over the system setting, keeps the choice between
    visits, and "system" follows the system again."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.url = RENDERED["mixed"].resolve().as_uri()
        cls.manager = SYNC_PLAYWRIGHT()
        cls.playwright = cls.manager.__enter__()
        cls.browser = cls.playwright.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()
        cls.manager.__exit__(None, None, None)

    def open(self, scheme: str):
        """A new page at `scheme`, with its own storage, showing the map."""
        context = self.browser.new_context(color_scheme=scheme)
        self.addCleanup(context.close)
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(errors, []))
        page.goto(self.url)
        return page

    def backgrounds(self) -> tuple[str, str]:
        """The page's background colour with no choice made, in light and in dark."""
        return tuple(self.open(scheme).evaluate(THEME_JS)[0] for scheme in ("light", "dark"))

    def test_with_no_choice_the_page_follows_the_system(self) -> None:
        light, dark = self.backgrounds()
        self.assertNotEqual(light, dark)
        self.assertEqual(self.open("dark").evaluate(THEME_JS), [dark, "system"])

    def test_a_choice_overrides_the_system_and_is_kept(self) -> None:
        light, dark = self.backgrounds()
        for scheme, choice, expected in (("light", "dark", dark), ("dark", "light", light)):
            with self.subTest(system=scheme, choice=choice):
                page = self.open(scheme)
                page.click(f'label[for="theme-{choice}"]')
                self.assertEqual(page.evaluate(THEME_JS), [expected, choice])
                page.reload()
                self.assertEqual(page.evaluate(THEME_JS), [expected, choice])

    def test_system_again_follows_the_system_after_a_reload(self) -> None:
        light, dark = self.backgrounds()
        page = self.open("light")
        page.click('label[for="theme-dark"]')
        page.click('label[for="theme-system"]')
        self.assertEqual(page.evaluate(THEME_JS), [light, "system"])
        page.reload()
        self.assertEqual(page.evaluate(THEME_JS), [light, "system"])


def quiz_page(folder: Path) -> Path:
    """Write a quiz.html from the mixed fixture's map and bank, with 14 newcomer questions (the
    bank's first one, copied under new ids), so a session has more than it may ask."""
    import test_render_quiz
    bank = test_render_quiz.good_bank()["questions"]
    first = bank[0]
    extra = [dict(first, id=f"{first['id']}-{n}") for n in range(14 - sum(q["level"] == "newcomer" for q in bank))]
    page = test_render_quiz.render_quiz.render_page(
        bank + extra, test_render_quiz.MAP, test_render_quiz.SVG, folder, folder / "docs" / "repo-quiz",
        folder / "docs" / "repo-atlas")
    path = folder / "quiz.html"
    path.write_text(page, encoding="utf-8")
    return path


@NEEDS_BROWSER
class QuizSessionTest(unittest.TestCase):
    """A level with more than 10 questions asks exactly 10, then shows the score."""

    def test_a_session_asks_ten_of_a_bigger_level(self) -> None:
        url = quiz_page(Path(TMP.name)).resolve().as_uri()
        with SYNC_PLAYWRIGHT() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                errors: list[str] = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(url)
                page.check('input[name="level"][value="newcomer"]')
                page.click("#start-form button[type=submit]")
                asked = 0
                while page.is_visible("#ask"):
                    asked += 1
                    self.assertEqual(page.text_content("#ask-count"), f"Question {asked} of 10")
                    page.click("#ask-options .option >> nth=0")
                    page.click("#answer-next")
                summary = page.is_visible("#summary")
            finally:
                browser.close()
            self.assertEqual(asked, 10)
            self.assertTrue(summary)
            self.assertEqual(errors, [])


@NEEDS_BROWSER
class PagesLinkTest(unittest.TestCase):
    """D24, D25: served from any web address (here a custom Pages domain), a source outside
    docs/ links to the forge (GitLab here); opened as a file or from localhost, every source
    keeps its relative path."""

    def source_links(self, url: str | None) -> list[str]:
        """The quiz's source links in one session, with the page served at `url`, or opened
        as a file when `url` is None."""
        import test_render_quiz
        folder = Path(TMP.name) / "pages"
        folder.mkdir(exist_ok=True)
        page_text = test_render_quiz.render_quiz.render_page(
            test_render_quiz.good_bank()["questions"], test_render_quiz.MAP, test_render_quiz.SVG, folder,
            folder / "docs" / "repo-quiz", folder / "docs" / "repo-atlas",
            forge={"kind": "gitlab", "url": "https://git.example.com/example-org/pipeline"})
        path = folder / "quiz.html"
        path.write_text(page_text, encoding="utf-8")
        url = url or path.resolve().as_uri()
        with SYNC_PLAYWRIGHT() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                for host in ("https://pages.example.com/**", "http://localhost:8000/**", "http://0.0.0.0:8000/**",
                             "http://127.0.0.2:8000/**", "http://site.localhost:8000/**", "http://192.168.1.5:8000/**"):
                    page.route(host, lambda route: route.fulfill(body=page_text, content_type="text/html"))
                page.goto(url)
                page.check('input[name="level"][value="contributor"]')
                page.click("#start-form button[type=submit]")
                links = []
                while page.is_visible("#ask"):
                    page.click("#ask-options .option >> nth=0")
                    links += page.eval_on_selector_all("#answer a[href]", "els => els.map(e => e.getAttribute('href'))")
                    page.click("#answer-next")
            finally:
                browser.close()
        return links

    def test_on_pages_sources_outside_docs_go_to_the_forge(self) -> None:
        links = self.source_links("https://pages.example.com/pipeline/quiz.html")
        self.assertTrue([url for url in links if url.startswith("https://git.example.com/example-org/pipeline/-/blob/")])
        self.assertFalse([url for url in links if url.startswith("../../")])

    def test_opened_as_a_file_every_source_stays_a_path(self) -> None:
        links = self.source_links(None)
        self.assertTrue(links)
        self.assertFalse([url for url in links if "git.example.com" in url])

    def test_from_this_machine_every_source_stays_a_path(self) -> None:
        for host in ("localhost", "0.0.0.0", "127.0.0.2", "site.localhost"):
            with self.subTest(host=host):
                links = self.source_links(f"http://{host}:8000/docs/repo-quiz/quiz.html")
                self.assertTrue(links)
                self.assertFalse([url for url in links if "git.example.com" in url])

    def test_a_lan_address_counts_as_a_web_address(self) -> None:
        links = self.source_links("http://192.168.1.5:8000/docs/repo-quiz/quiz.html")
        self.assertTrue([url for url in links if url.startswith("https://git.example.com/")])


@NEEDS_BROWSER
class MapPagesLinkTest(unittest.TestCase):
    """TASK-22: a map scanned with --gitlab-host and rendered into docs/repo-atlas links, served
    from a Pages address, folders outside docs/ to the self-hosted GitLab's /-/tree/ and files to
    its /-/blob/; opened as a file or from localhost, every source stays a path."""

    HOST = "https://git.example.com/team/sub/weather-digest/-/"

    @classmethod
    def setUpClass(cls) -> None:
        from fixture_repos import git, make_map_fixture
        folder = Path(TMP.name) / "selfhosted"
        folder.mkdir()
        repo, map_data = make_map_fixture("mixed", folder)
        git(repo, "remote", "set-url", "origin", "git@git.example.com:team/sub/weather-digest.git")
        work, out = folder / "work", repo / "docs" / "repo-atlas"
        scanned = fixture_maps.trailhead("scan", repo, "--work", work, "--gitlab-host", "git.example.com")
        if scanned.returncode != 0:
            raise AssertionError(scanned.stderr)
        map_data["repo"]["commit"] = json.loads((work / "facts.json").read_text("utf-8"))["repo"]["commit"]
        out.mkdir(parents=True)
        (out / "map.json").write_text(json.dumps(map_data), "utf-8")
        rendered = fixture_maps.trailhead("render", repo, "--work", work, "--draw-anyway")
        if rendered.returncode != 0:
            raise AssertionError(rendered.stderr)
        cls.page = out / "map.html"
        cls.nodes = [node["id"] for node in map_data["nodes"]]

    def card_links(self, url: str | None) -> list[str]:
        """Every source link in the top screen's cards, with the page served at `url`, or opened
        as a file when `url` is None."""
        text = self.page.read_text("utf-8")
        base = url or self.page.resolve().as_uri()
        links = []
        with SYNC_PLAYWRIGHT() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                for host in ("https://pages.example.com/**", "http://localhost:8000/**"):
                    page.route(host, lambda route: route.fulfill(body=text, content_type="text/html"))
                for node in self.nodes:
                    page.goto(f"{base}#details/{node}")
                    page.wait_for_selector("#card a[href]", state="attached")
                    links += page.eval_on_selector_all("#card a[href]", "els => els.map(e => e.getAttribute('href'))")
            finally:
                browser.close()
        return [link for link in links if not link.startswith("#")]

    def test_on_pages_folders_and_files_go_to_the_self_hosted_forge(self) -> None:
        links = self.card_links("https://pages.example.com/team/sub/weather-digest/repo-atlas/map.html")
        self.assertTrue([link for link in links if link.startswith(self.HOST + "tree/")], links)
        self.assertTrue([link for link in links if link.startswith(self.HOST + "blob/")], links)
        self.assertFalse([link for link in links if link.startswith("../../")], links)

    def test_as_a_file_or_from_localhost_every_source_stays_a_path(self) -> None:
        for url in (None, "http://localhost:8000/docs/repo-atlas/map.html"):
            with self.subTest(url=url):
                links = self.card_links(url)
                self.assertTrue(links)
                self.assertFalse([link for link in links if "git.example.com" in link], links)


def main(argv: list[str]) -> int:
    """Run the checks; return the exit code."""
    if SYNC_PLAYWRIGHT is None or not HAS_NODE:
        print(screenshots.SKIP_MESSAGE if SYNC_PLAYWRIGHT is None
              else "skipped: the layout needs Node.js and `npm ci`", file=sys.stderr)
        return 0
    program = unittest.main(module=__name__, argv=[sys.argv[0], *argv], exit=False)
    return 0 if program.result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
