# repo-trailhead

Tools that help someone new to a repository see its shape before its details.

The first tool is **trailhead-map**, a skill for coding agents. Ask your agent to "map this
repo" and it produces one self-contained web page: a calm map of how the repo's parts fit
together, where every box links to the real files and docs behind it. The page works offline and
has three depth levels: Overview, Details and Sources.

Status: in development. The build plan is [docs/PLAN.md](docs/PLAN.md), and future tools are in
[ROADMAP.md](ROADMAP.md).

## Requirements

- Python 3.10 or newer (standard library only)
- Node 18 or newer, used only to compute the layout
- git

## Install

1. Clone this repo.
2. From the repo root, run `npm ci`. It installs the two pinned layout and icon packages into
   `node_modules/`.

## Use

In Claude Code or GitHub Copilot agent mode, open the repo you want to map and ask: "map this
repo". The finished page goes to `docs/trailhead/map.html` in that repo.

After editing `docs/trailhead/map.json` by hand, rebuild the page without an AI session:
`./trailhead render <repo>` checks the map, lays it out and writes `map.html` and `map.svg`.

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
  elkjs 0.12.2 (EPL-2.0 OR GPL-3.0-or-later) and lucide-static 1.92.0 (ISC), both checked against
  the npm registry on 2026-12-15 and pinned in `package-lock.json`.
- **R15, R16:** a short "Docs and agent files" section.
- Local rules outside the toolkit's numbering: structure, never values (D10); tracked files only;
  no ELK code in generated pages (D5).

**Pending**

- **R20 (browser end-to-end checks):** the output is a browser page, so this applies eventually.
  For the MVP, Python tests check the generated HTML's structure, and the developer script
  `tools/screenshots.py` takes browser screenshots after any change to the template, layout or
  renderer (rule in `AGENTS.md`). Playwright for it (Python package 1.66.0 and its Chromium) is
  installed for the user, outside this repo, with Aneez's approval on 2026-12-15; it is not a
  repo dependency, and the script prints "skipped" without it. A Playwright test suite is on the
  roadmap.

**Limits**

- Checked 2026-12-15 in a fresh headless Claude Code 2.1.337 session with no tools: it quoted a
  bullet from `AGENTS.md` verbatim and named its section, so the `@AGENTS.md` import loads.
- Copilot loading `AGENTS.md` was not checked in this run; M5 tests a real Copilot session.
