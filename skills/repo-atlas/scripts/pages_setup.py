"""Plan the files that publish a repo's `docs/` folder, map included, on GitHub or GitLab Pages.

`trailhead pages <repo>` uses this (D25). It plans, and never writes: the command shows the plan,
asks, and writes the files itself. It touches only the Pages setup files:

- GitHub: `docs/.nojekyll` (Pages then serves `docs/` as it is, without Jekyll) and, unless
  asked not to, `docs/index.html`, a redirect from the bare Pages address to the map. Turning
  Pages on is a repo setting, so the plan ends with that step for the owner to do.
- GitLab: `.gitlab/trailhead-pages.yml`, a `pages` job that publishes `docs/`, hooked into
  `.gitlab-ci.yml` with one `include:` entry (the file is created when missing), and the same
  optional `docs/index.html`. The repo's own CI file is never parsed or rewritten: when the
  entry can't be added as one line, the plan stops and says what to add by hand.

A clash stops the plan with a PagesError, and nothing is changed: an existing `pages` job, a
GitHub workflow that already deploys Pages, a Jekyll site in `docs/` (a `_config.yml`, which
`.nojekyll` would stop being built), tracked files in `public/` (the folder GitLab publishes),
a changed `.gitlab/trailhead-pages.yml`, a map outside `docs/`, or a file to write that a
symlink would put outside the repo. A map page drawn without forge links for its files
outside `docs/`, or with links to another host, stops the plan too: on Pages those links
would be 404s, so the page must be rendered again after the scan has recorded the forge.
"""

from __future__ import annotations

import difflib
import html
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

GITLAB_JOB_FILE = ".gitlab/trailhead-pages.yml"
GITLAB_CI_FILE = ".gitlab-ci.yml"
INCLUDE_ENTRY = f"- local: '{GITLAB_JOB_FILE}'"

GITLAB_JOB = f"""# Written by repo-trailhead (`trailhead pages`). It publishes docs/, where the repo-atlas
# map and the repo-quiz quiz live, on GitLab Pages from the default branch. To stop, delete
# this file and its include entry in {GITLAB_CI_FILE}.
pages:
  stage: deploy
  script:
    - rm -rf public
    - cp -r docs public
  artifacts:
    paths:
      - public
  rules:
    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH
"""

TOP_LEVEL_PAGES_JOB = re.compile(r"""^["']?pages["']?\s*:""", re.M)
TOP_LEVEL_INCLUDE = re.compile(r"^include\s*:(.*)$", re.M)
TOP_LEVEL_STAGES = re.compile(r"^stages\s*:", re.M)
JOB_PAGES_KEYWORD = re.compile(r"^\s+pages\s*:", re.M)
PAGES_DEPLOY_ACTIONS = ("actions/deploy-pages", "peaceiris/actions-gh-pages", "JamesIves/github-pages-deploy-action")
JEKYLL_HOMES = ("docs/index.md", "docs/index.markdown", "docs/README.md")

# trailhead and the tests put shared/scan on the path already; this keeps the module importable
# on its own. COMMIT_ID has one home, in scan.py.
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared" / "scan"))
from scan import COMMIT_ID

import render

class PagesError(Exception):
    """Pages can't be set up as planned; the message says why and what to do. Nothing changed."""


@dataclass
class FileChange:
    """One file to write: `path` is repo-relative; `old` is its current text, None if new."""
    path: str
    old: str | None
    new: str


@dataclass
class PagesPlan:
    """What `trailhead pages` would do: the files to write, notes about the repo, and the steps
    left for the owner to do by hand."""
    kind: str
    changes: list[FileChange] = field(default_factory=list)
    address: str | None = None
    notes: list[str] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)


def plan_pages(repo_root: Path, forge: dict | None, atlas_dir: Path, tracked: list[str],
               index: bool = True, version_links: bool = False) -> PagesPlan:
    """Plan the Pages setup for the repo at `repo_root` on `forge` (render.repo_forge), whose map
    page is in `atlas_dir`. `tracked` is the repo's tracked paths. With `index`, the plan adds a
    `docs/index.html` redirect or updates the version in an exact copy of our redirect.
    `version_links` adds the map's HTML version to its address and redirect. Raises PagesError
    on a clash (see the module docstring)."""
    if not forge:
        raise PagesError("the repo's origin remote isn't on GitHub or a known GitLab server, so there is no "
                         "Pages to set up; for a self-hosted GitLab, run `trailhead scan <repo> --gitlab-host "
                         "<host>` first")
    docs = (repo_root / "docs").resolve()
    atlas = atlas_dir.resolve()
    if not atlas.is_relative_to(docs):
        raise PagesError(f"Pages publishes the repo's docs/ folder, but the map is in {atlas_dir}; render it "
                         "into docs/ (the default, docs/repo-atlas) first")
    page = atlas / "map.html"
    if not page.is_file():
        raise PagesError(f"there is no map page in {atlas_dir}; run `trailhead render` first")
    try:
        version = render.page_version(page, repo_root) if version_links else ""
    except render.RenderError as err:
        raise PagesError(str(err)) from err
    check_forge_links(page, forge)
    target = quote(page.relative_to(docs).as_posix())
    plan = PagesPlan(kind=forge["kind"])
    base = pages_base(forge)
    if base:
        plan.address = base + quote(atlas.relative_to(docs).as_posix()) + "/map.html" + version
    if forge["kind"] == "github":
        _plan_github(plan, repo_root, tracked)
    else:
        _plan_gitlab(plan, repo_root, tracked)
    if index:
        _plan_index(plan, repo_root, target, version)
    root = repo_root.resolve()
    for change in plan.changes:
        if not (repo_root / change.path).resolve().is_relative_to(root):
            raise PagesError(f"{change.path} would be written outside the repo (a symlink on the way?); "
                             "set Pages up by hand")
    return plan


def check_forge_links(page_path: Path, forge: dict) -> None:
    """Raise PagesError when the map page at `page_path` lacks a forge link on `forge` for a
    file or folder outside `docs/`: it was drawn before the scan recorded the forge (or for
    another host), and on Pages it would fall back to paths that are 404s there."""
    try:
        links, pages = render.page_links(page_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as err:
        raise PagesError(f"can't read the map page {page_path}: {err}") from err
    except render.RenderError as err:
        raise PagesError(str(err)) from err
    missing = render.missing_pages_links(links, pages, forge)
    if missing:
        shown = ", ".join(missing[:3]) + (", ..." if len(missing) > 3 else "")
        raise PagesError(f"the map page has no {forge['url']} link for {len(missing)} file(s) or folder(s) "
                         f"outside docs/ ({shown}), so they would be 404s on Pages; it was drawn before the "
                         "scan recorded this host: run `trailhead render` again, then this command")


def _plan_github(plan: PagesPlan, repo_root: Path, tracked: list[str]) -> None:
    for path in tracked:
        if path.startswith(".github/workflows/") and path.endswith((".yml", ".yaml")):
            text = _read(repo_root / path) or ""
            if any(action in text for action in PAGES_DEPLOY_ACTIONS):
                raise PagesError(f"{path} already deploys GitHub Pages with a workflow; Pages serves one "
                                 "source, so add docs/ to that workflow instead")
    if "docs/_config.yml" in tracked:
        raise PagesError("docs/_config.yml says docs/ is a Jekyll site; docs/.nojekyll would stop GitHub "
                         "building it, so set Pages up by hand (the map pages need no Jekyll)")
    homes = [path for path in JEKYLL_HOMES if path in tracked]
    if homes and _read(repo_root / "docs" / ".nojekyll") is None:
        plan.notes.append(f"{homes[0]} is served as the home page only while Jekyll runs; with docs/.nojekyll "
                          "it is no longer turned into a page")
    if _read(repo_root / "docs" / ".nojekyll") is None:
        plan.changes.append(FileChange("docs/.nojekyll", None, ""))
    plan.steps.append("On GitHub, open the repo's Settings > Pages and choose \"Deploy from a branch\", "
                      "with the default branch and the /docs folder. Only the repo owner can turn Pages on, "
                      "and the site is public even for a private repo on most plans")


def _plan_gitlab(plan: PagesPlan, repo_root: Path, tracked: list[str]) -> None:
    clashing = [path for path in tracked if path.startswith("public/")]
    if clashing:
        raise PagesError(f"the Pages job publishes docs/ as public/, but public/ already holds tracked files "
                         f"({', '.join(clashing[:3])}{', ...' if len(clashing) > 3 else ''}); this repo "
                         "seems to publish public/ already, so add docs/ to that job by hand")
    job = _read(repo_root / GITLAB_JOB_FILE)
    if job is not None and job != GITLAB_JOB:
        raise PagesError(f"{GITLAB_JOB_FILE} exists and differs from the one trailhead writes; delete it, or "
                         "keep it and leave Pages as it is")
    if job is None:
        plan.changes.append(FileChange(GITLAB_JOB_FILE, None, GITLAB_JOB))
    ci = _read(repo_root / GITLAB_CI_FILE, keep_newlines=True)
    if ci is not None and TOP_LEVEL_PAGES_JOB.search(ci):
        raise PagesError(f"{GITLAB_CI_FILE} already has a pages job; GitLab runs one Pages site, so add docs/ "
                         "to that job instead")
    if ci is not None and JOB_PAGES_KEYWORD.search(ci):
        plan.notes.append(f"{GITLAB_CI_FILE} uses a pages: keyword inside a job, which may publish Pages "
                          "already; GitLab serves one site, so check before pushing")
    with_include = include_ci(ci)
    if with_include != ci:
        plan.changes.append(FileChange(GITLAB_CI_FILE, ci, with_include))
    if ci is not None and TOP_LEVEL_STAGES.search(ci):
        plan.notes.append(f"{GITLAB_CI_FILE} lists its own stages; check that they include deploy, the "
                          "stage the pages job runs in")
    plan.steps.append("Push to the default branch: the pages job then publishes docs/. GitLab shows the "
                      "site's address under Deploy > Pages; on a self-hosted GitLab, an admin must have "
                      "Pages turned on. If the project sets a custom CI file path, include "
                      "the job file from that file instead")


def pages_base(forge: dict) -> str | None:
    """The likely Pages address of the repo's docs/ folder, ending in "/": on GitHub
    https://<owner>.github.io/<repo>/ (the root for a repo named <owner>.github.io), on gitlab.com
    https://<group>.gitlab.io/<rest of the path>/ (a project may use a unique domain instead,
    shown under Deploy > Pages). None for a self-hosted GitLab, whose Pages domain an admin sets."""
    host, _, path = forge["url"].removeprefix("https://").partition("/")
    first, _, rest = path.partition("/")
    if forge["kind"] == "github" and host == "github.com":
        site = f"{first.lower()}.github.io"
    elif forge["kind"] == "gitlab" and host == "gitlab.com":
        site = f"{first.lower()}.gitlab.io"
    else:
        return None
    return f"https://{site}/" if rest.lower() == site else f"https://{site}/{rest}/"


def include_ci(ci: str | None) -> str:
    """`ci`, the text of .gitlab-ci.yml (None when there is none), with the include entry for
    the Pages job added as one line, or as it is when it names the job already. Raises
    PagesError when the entry can't be added as one line (an `include:` written on one line,
    or as a single map)."""
    if ci is None:
        return f"include:\n  {INCLUDE_ENTRY}\n"
    if GITLAB_JOB_FILE in ci:
        return ci
    ending = "\r\n" if "\r\n" in ci else "\n"
    found = list(TOP_LEVEL_INCLUDE.finditer(ci))
    if not found:
        block = f"include:{ending}  {INCLUDE_ENTRY}{ending}"
        return f"{ci.rstrip(chr(13) + chr(10))}{ending}{ending}{block}" if ci.strip() else block
    by_hand = (f"add `{INCLUDE_ENTRY}` to the include: list in {GITLAB_CI_FILE} by hand, then run "
               "`trailhead pages` again")
    if len(found) > 1 or found[0].group(1).split("#")[0].strip():
        raise PagesError(f"{GITLAB_CI_FILE}'s include: isn't a plain list, so it can't be extended by one line; {by_hand}")
    rest = ci[found[0].end():]
    first = next((line for line in rest.split("\n")[1:] if line.strip() and not line.lstrip().startswith("#")), "")
    item = re.match(r"^([ \t]*)-\s", first)
    if not item:
        raise PagesError(f"{GITLAB_CI_FILE}'s include: isn't a plain list, so it can't be extended by one line; {by_hand}")
    at = found[0].end() + 1
    return f"{ci[:at]}{item.group(1)}{INCLUDE_ENTRY}{ending}{ci[at:]}"


def redirect_page(target: str) -> str:
    """A small docs/index.html that sends the bare Pages address to `target`, a relative URL."""
    safe = html.escape(target)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Repo map</title>
<meta http-equiv="refresh" content="0; url={safe}">
<link rel="canonical" href="{safe}">
</head>
<body>
<p>Written by repo-trailhead. The map is at <a href="{safe}">{safe}</a>.</p>
</body>
</html>
"""


def is_redirect(text: str, target: str) -> bool:
    """True only for our exact redirect to this map, with or without a version."""
    previous = render.VERSION_QUERY.search(text)
    return text == redirect_page(target + (previous.group() if previous else ""))


def _plan_index(plan: PagesPlan, repo_root: Path, target: str, version: str) -> None:
    """Only replace a redirect we generated for this exact map, including its fallback link."""
    index = repo_root / "docs" / "index.html"
    if index.is_symlink():
        plan.notes.append("docs/index.html is a symlink, so its target is left alone")
        return
    current = _read(index)
    new = redirect_page(target + version)
    if current == new:
        return
    if current is None or is_redirect(current, target):
        plan.changes.append(FileChange("docs/index.html", current, new))
    else:
        plan.notes.append("docs/index.html exists, so it is left as it is; link it to the map yourself "
                          f"({target}{version}) if it doesn't")


def describe(plan: PagesPlan) -> str:
    """The plan as text: a unified diff for each file, then the notes and the manual steps."""
    out = []
    for change in plan.changes:
        old_lines = (change.old or "").splitlines(keepends=True)
        new_lines = change.new.splitlines(keepends=True)
        if not change.new:
            out.append(f"new empty file {change.path}\n")
            continue
        out.append("".join(difflib.unified_diff(old_lines, new_lines,
                                                "/dev/null" if change.old is None else f"a/{change.path}",
                                                f"b/{change.path}")))
    if not plan.changes:
        out.append("Every Pages setup file is in place already; nothing to write.\n")
    for note in plan.notes:
        out.append(f"note: {note}\n")
    for step in plan.steps:
        out.append(f"by hand: {step}\n")
    if plan.address:
        check = " (check it under Deploy > Pages: a project may use a unique domain)" if plan.kind == "gitlab" else ""
        out.append(f"pages address: {plan.address}{check}\n")
    else:
        out.append("pages address: unknown for this server; GitLab shows it under Deploy > Pages\n")
    return "".join(out)


def apply(plan: PagesPlan, repo_root: Path) -> list[Path]:
    """Write the plan's files under `repo_root`; return their paths. Raises PagesError when a
    write fails, naming the files already written."""
    written = []
    for change in plan.changes:
        path = repo_root / change.path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("w", encoding="utf-8", newline="") as handle:  # write the text's line endings as they are (LF on every OS for new files)
                handle.write(change.new)
        except OSError as err:
            done = ", ".join(str(p) for p in written) or "none"
            raise PagesError(f"can't write {path} ({err}); files written before it: {done}") from err
        written.append(path)
    return written


def commit_pushed(repo_root: Path, commit: str | None) -> bool:
    """True when a remote-tracking branch holds `commit` (as of the last fetch). The page's forge
    links point at that commit, so they 404 until it is pushed. False when it can't be told."""
    if not isinstance(commit, str) or not COMMIT_ID.fullmatch(commit):
        return False
    try:
        result = subprocess.run(["git", "-C", str(repo_root), "branch", "-r", "--contains", commit],
                                capture_output=True, text=True, check=False)
    except OSError:
        return False
    return result.returncode == 0 and bool(result.stdout.strip())


def _read(path: Path, keep_newlines: bool = False) -> str | None:
    """The file's text, or None when it doesn't exist. With `keep_newlines`, CRLF line endings
    stay as they are (so a rewrite can keep them); otherwise they read as LF. Raises PagesError
    when the file can't be read."""
    try:
        with path.open(encoding="utf-8", newline="" if keep_newlines else None) as handle:
            return handle.read()
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as err:
        raise PagesError(f"can't read {path}: {err}") from err
