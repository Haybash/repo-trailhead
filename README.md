# repo-trailhead

Tools that help someone new to a repository see its shape before its details.

The first tool is **repo-atlas**, a skill for coding agents. Ask your agent to "map this
repo" and it produces one self-contained web page: a calm map of how the repo's parts fit
together, where every box links to the real files and docs behind it. The page works offline and
has three depth levels: Overview, Details and Sources.

The second tool is **repo-quiz**. Once a repo has its map, ask your agent to "quiz this repo"
and it writes a short multiple-choice quiz about how the parts fit together, at three levels:
newcomer, contributor and maintainer. Every answer is checked against the map and the repo's
files before it reaches the page.

[![Map of this repo](docs/repo-atlas/map.svg)](https://haybash.github.io/repo-trailhead/repo-atlas/map.html)

Status: in development. The build plan is [docs/PLAN.md](docs/PLAN.md), and future tools are in
[ROADMAP.md](ROADMAP.md).

## Requirements

- Python 3.10 or newer (standard library only)
- Node 18 or newer, used only to compute the layout
- git

## Install

1. Clone this repo anywhere.
2. From the repo root, run `./install.sh`. It links the `repo-atlas` and `repo-quiz` skills
   into `~/.claude/skills/` (Claude Code) and `~/.copilot/skills/` (GitHub Copilot), and runs
   `npm ci` once for its one pinned package, lucide-static, for the icons.
3. Run `./install.sh --check` at any time to see what is missing or stale. It changes nothing.

The installer never overwrites a folder or a link it didn't make; it reports them instead.

To update, on each computer: run `git pull` in this repo, then `./install.sh` and
`./install.sh --check`. Maps you already have keep working; to give them a new version's
changes, see "A map made before this feature" under "Publish on Pages". Pages setup files are
committed in the mapped repo, so another computer gets them with `git pull` there; only a
self-hosted GitLab host must be named again in each new clone (`trailhead scan --gitlab-host`).

## Map a repo

Open the repo you want to map in Claude Code and type:

```text
/repo-atlas
```

This runs the skill by name; you can add the repo's path: `/repo-atlas ~/code/my-repo`. With
GitHub Copilot (VS Code agent mode or the Copilot CLI), type `/` in the chat box: if your
version lists installed skills, pick `repo-atlas`; if not, name it in words: "use repo-atlas to
map this repo". In either tool you can also just ask:

> map this repo

The agent scans the repo, groups its parts into boxes, checks its work and draws the page. It
reads only files that git tracks, so ignored secrets and data never reach the map, and the map
shows structure, never values such as amounts, tokens or personal details.

## Quiz a repo

Map the repo first (above). Then type `/repo-quiz` (in Copilot, as for the map above), or ask in words:

> quiz this repo

The agent writes a question bank, `docs/repo-quiz/quiz.json`, from the map. `trailhead quiz
check` proves each right answer from `map.json` and the repo's tracked files; questions that
still fail after one fix are dropped and listed. `trailhead quiz render` then writes
`docs/repo-quiz/quiz.html`: one offline page that asks 10 questions of the level you pick (or
all of them, when the level has fewer) and shows the map with each answer. Nothing is kept
between visits. It then re-draws the map page, which gains a "Quiz me" link. Both quiz files
are outputs: to change them, rerun the skill. The format is
[shared/schema/quiz.schema.md](shared/schema/quiz.schema.md).

## Where the output goes

In the mapped repo:

| Path | What it is | Commit it? |
|---|---|---|
| `docs/repo-atlas/map.html` | The page. One file, works offline. | Yes |
| `docs/repo-atlas/map.json` | The map itself: boxes, groups, arrows, quotes, sources. | Yes |
| `docs/repo-atlas/map.svg` | A still image of the top screen, for READMEs. | Yes, if you embed it |
| `docs/repo-quiz/quiz.html` | The quiz page. One file, works offline; loads the map's `map.css`. | Yes |
| `docs/repo-quiz/quiz.json` | The question bank. | Yes |
| `.trailhead/` | Working files (`facts.json`, `layout.json`, and `previous.json` on a rerun). | No: add it to `.gitignore` |

To put the output somewhere else first, for example a scratch folder to review, ask the agent to
use one, or pass `--work <folder> --out <folder>` to the commands below.

## Show the map in a README

```markdown
[![Map of this repo](docs/repo-atlas/map.svg)](docs/repo-atlas/map.html)
```

The image follows the reader's light or dark mode. GitHub shows `map.html` as source code, not
as a page, so the link is most useful in a local clone or from a site that serves the folder. If
the repo publishes `docs/` on GitHub Pages, link the image to the page's Pages address instead,
as this README does; this repo's `docs/index.html` also sends the bare Pages address to the map.
`trailhead pages` sets that up for you (see "Publish on Pages").
Links inside the page are paths from the page's folder to the files, so they work in a clone and
offline. Render the page where it will live: a page copied to another folder has broken links
(`trailhead render` checks every link from the folder it writes to).

## Rebuild without AI

`map.json`, `map.html` and `map.svg` are outputs: don't edit them by hand. To change what the
map says, rerun the skill; when the repo's docs don't say something the map needs, fix the docs.
`map.json` is plain JSON (format: [shared/schema/map.schema.md](shared/schema/map.schema.md)).
These commands re-check, re-draw or upgrade a map without changing its content; run them from
this repo's root:

```sh
./trailhead scan  <repo>   # refresh facts.json, and save the current map as the previous one
./trailhead check <repo>   # every box must cite real files; no values in the text
./trailhead render <repo>  # check again, lay out, check the lines, write map.html and map.svg
./trailhead upgrade <repo> # bring a map from an older format version up to the current one
./trailhead pages <repo>   # show, ask, then write the files that publish docs/ on GitHub or GitLab Pages
./trailhead quiz check <repo>   # prove every quiz answer from map.json and the tracked files
./trailhead quiz render <repo>  # check again, drop failing questions, write quiz.html, re-draw the map
```

`render` draws nothing while `check` reports problems, and nothing while the layout's lines
break the line rules ([docs/DESIGN.md](docs/DESIGN.md), "Line rules"): it prints each failed
check and how far over its limit it is. Before that, the layout step has already searched the
row orders and tried a column fallback by itself. The skill then fixes the content only where it
is wrong and renders again (SKILL.md); without it, `--fallback-layout` puts every screen in the
column layout, and `--draw-anyway` draws the page with a warning. `render` also sets `generated_on`
in `map.json` to the day it draws and `drawn_by` to the repo-trailhead commit that drew it (shown in
the page footer too). Exit codes: 0 done, 1 the map or its lines have problems, 2 the command
couldn't run.

After a layout or link fix in this repo, re-draw existing maps with `./trailhead scan <repo>` then
`./trailhead render <repo>`: the `drawn_by` stamp shows which maps were drawn before the fix. A map
made at an older commit is re-drawn as it is, with a note; `check` still asks for a skill rerun.
`scan`, `check` and `render` warn, once each, when the map's `repo.commit` isn't on the history of
the repo's HEAD, or the repo doesn't hold it (after a history rewrite, say): the footer's link to
that commit breaks, and a clone without that commit can't tell what changed since it, so a rerun
holds nothing to the old map. Only a skill rerun records the current commit. `check` and `render`
also warn, once each, when the map was made at an older commit, naming the boxes whose files
changed or were removed since then (uncommitted changes included): those boxes may now describe their part wrongly.
They also note the boxes no doc covers: no quote, no doc among their sources and no doc linking to
their files. That never fails the check; it shows where the mapped repo's docs could say more.
And they note documented features that may be hard to find on the map: a section of the top
README, or the title of a doc a box cites, that no box's label, purpose or quote names (setup,
development, licence and archived sections are left out). That never fails either: it asks the
reader to check that a newcomer can find each one, and naming it in a box is enough.

## Publish on Pages

GitHub Pages and GitLab Pages can serve the repo's `docs/` folder, map and quiz included, as a
website. `trailhead pages <repo>` writes the files that set this up. It shows each file as a diff
first and asks before writing; `--check` only shows them, and `--yes` writes without asking (with
no terminal and no `--yes`, it writes nothing). Through the agent, the repo-atlas skill offers the
same step and writes only after you say yes. It never changes repo settings.

- **GitHub:** writes `docs/.nojekyll`, so Pages serves `docs/` as it is, without Jekyll. Then turn
  Pages on yourself: Settings > Pages > "Deploy from a branch", the default branch, `/docs`.
- **GitLab** (gitlab.com or self-hosted): writes `.gitlab/trailhead-pages.yml`, a `pages` job that
  publishes `docs/`, and adds one `include:` line for it to `.gitlab-ci.yml` (creating that file
  if there is none). It never otherwise edits your CI file: if the line can't be added safely,
  it says what to add by hand.
- **Both:** adds `docs/index.html`, which sends the bare Pages address to the map, unless that
  file exists or you pass `--no-index`. It also prints the map's likely Pages address
  (`https://<owner>.github.io/<repo>/...` or `https://<group>.gitlab.io/<project>/...`; on GitLab,
  check it under Deploy > Pages). Through the agent, the skill then offers to point the README
  picture's link at that address, after your yes.

It stops, writing nothing, when the setup would clash with what the repo has: a `pages` job
already, a GitHub workflow that deploys Pages, a Jekyll site in `docs/` (`docs/_config.yml`),
tracked files in `public/`, or a map outside `docs/`. It also stops when the map page has no
GitHub or GitLab link for a file outside `docs/`, or links to another host: the page was drawn
before the scan knew the host, and those links would be 404s on Pages. Run `trailhead render`
again, then `trailhead pages`. It warns when the map's commit isn't pushed: on Pages, links to
files outside `docs/` go to the forge at that commit, so they are 404s until it is.

For a self-hosted GitLab, name the server once per clone: `./trailhead scan <repo> --gitlab-host
gitlab.example.com`. It is saved in the work folder (`.trailhead/gitlab-host.txt` by default), so
later scans of that clone know it; a new `--gitlab-host` replaces the saved list. gitlab.com and
github.com are known already. Do this before `trailhead render`: `facts.json`'s `repo.forge`
should then name the server. When `render` draws a page into `docs/` with no known host, it
warns that the page's links outside `docs/` would be 404s on Pages.

After publishing, open the map on its Pages address and follow one folder link and one file
link: both should open the repo on GitHub or GitLab. GitLab's own access rules still apply.

On Pages, or any web address, the page's links to files outside `docs/` go to the file on GitHub
or GitLab at the map's commit. Opened as a file, or from this machine (`localhost`, `*.localhost`, `127.x.x.x`, `0.0.0.0`), every link stays a path
(D24, D25).

**A map made before this feature** needs no skill rerun. Update this repo (`git pull`,
`./install.sh`), then for each mapped repo:

```sh
./trailhead scan    <repo>   # records the repo's host (add --gitlab-host for a self-hosted GitLab)
./trailhead upgrade <repo>   # only if render reports an older format version
./trailhead render  <repo>   # re-draws the page with GitHub or GitLab links
./trailhead pages   <repo>   # the Pages files, after a yes
```

Then commit and push. Rerun the skill only when `check` or `render` says boxes are out of date.

## Development

Run the tests from the repo root:

```sh
python3 -m unittest discover -s tests
```

After a change to the page template, layout or renderer, take browser screenshots of a rendered
map and look at them. This needs Playwright, installed for your user (not a repo dependency):

```sh
python3 -m pip install --user playwright && python3 -m playwright install chromium
python3 tools/screenshots.py path/to/map.html --out /tmp/trailhead-shots
```

The screenshot script also runs the line checks on every screen and level and in every hover
view (the arrows a hovered box shows), and prints the top screen's Overview measures. It checks
how the map sits beside an open card at 1280 px, hovers each box in turn with one screenshot per
box in `hover/`, and puts them all on a contact sheet (`hover-sheet.png`).

To measure a layout without a browser (add `--map` for the hover views and the scored measures):

```sh
python3 tools/layout_metrics.py path/to/.trailhead/layout.json [--map path/to/map.json]
```

To render every fixture map (the sample repos' maps and the made-up shapes in
`tests/fixtures/shapes/`), print each view's measures (with its hover views' totals) and
screenshot each page:

```sh
python3 tools/fixture_maps.py /tmp/trailhead-fixtures --shots [--extra path/to/map.html]
```

The line checks themselves live in `skills/repo-atlas/scripts/line_checks.py`, with every limit
and its reason in one table; `trailhead render` runs them on every map.

Rules for agents (and people) working here are in [AGENTS.md](AGENTS.md).

### Agent guidance

`AGENTS.md` holds the core rules from AI Guidance Toolkit 2.8.0, adapted to this repo. Claude Code
loads it through `CLAUDE.md`, which contains only `@AGENTS.md`; Copilot reads `AGENTS.md`
directly. `ai-guidance.lock.json` holds the machine-readable adoption record (release, CHECKSUMS
digest, and per rule its revision, disposition, layer, owners and section digests). This ledger
holds only the approvals, reasons and limits. The toolkit lives outside this repo; nothing from it
is copied here.

**Runs**

- **2026-12-15, release 2.8.0 (tag `v2.8.0` at `a1228a1`, CHECKSUMS `a715a963…`), TASK-15.**
  Apply mode, scoped by the rule dispositions in docs/PLAN.md M0, which Aneez approved for build
  on 2026-12-15. Outcome: R01–R19 adapted, R20 pending.

**Decisions**

1. One root `AGENTS.md` holds the core layer, with a `CLAUDE.md` adapter (plan M0). The repo is
   small and mostly Python, so Python, test, docs and agent-file rules sit in `AGENTS.md` as
   short sections instead of file-scoped rule files.
2. The layout is early: there is no code yet. Its layout proposal is the repo structure in
   docs/PLAN.md, approved with the plan, so no separate proposal was written.
3. Follow-up proposals go to the Projects Hub, project `repo-trailhead`.
4. This ledger lives in the README, out of always-on context.

**Local variations**

- **R01, R02, R10, R11, R12, R17, R18:** core, in "Working rules"; wording adapted, meaning kept.
  R10's golden files are the stored `expected_*.json` files in `tests/`.
- **R03, R04, R08, R09, R13, R14:** one-line reminders in "Working rules", with the parts that
  matter most here in "Python and tests".
- **R05, R06, R07, R19:** a compact "Python and tests" section. R06 names this repo's real
  boundary, the target repo (tracked files only, never run its code). R19: scripts print to
  stderr; no logging framework.
- **R08:** standard library only for Python, stronger than the toolkit. Approved Node packages:
  lucide-static 1.92.0 (ISC), checked against the npm registry on 2026-12-15 and pinned in
  `package-lock.json`. elkjs was removed on 2026-12-16, when the layout stopped using it (D18).
- **R15, R16:** a short "Docs and agent files" section.
- Local rules outside the toolkit's numbering: structure, never values (D10); tracked files only;
  no layout code in generated pages (D5).

**Pending**

- **R20 (browser end-to-end checks):** the output is a browser page, so this applies eventually.
  For the MVP, Python tests check the generated HTML's structure, and the developer script
  `tools/screenshots.py` takes browser screenshots after any change to the template, layout or
  renderer (rule in `AGENTS.md`). Playwright for it (Python package 1.66.0 and its Chromium) is
  installed for the user, outside this repo, with Aneez's approval on 2026-12-15; it is not a
  repo dependency, and the script prints "skipped" without it. The developer script
  `tools/browser_checks.py` is the first step of a Playwright suite, and prints "skipped" without
  Playwright; what it covers and what
  comes next are in [ROADMAP.md](ROADMAP.md).

**Limits**

- Checked 2026-12-15 in a fresh headless Claude Code 2.1.337 session with no tools: it quoted a
  bullet from `AGENTS.md` verbatim and named its section, so the `@AGENTS.md` import loads.
- Copilot loading `AGENTS.md` was not checked in this run; M5 tests a real Copilot session.
