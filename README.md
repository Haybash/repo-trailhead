# repo-trailhead

Tools that help someone new to a repository see its shape before its details.

A new repo can be a lot to take in: many Markdown docs and a lot of code, often partly written by
AI. repo-trailhead gives you a map first. One glance shows what the repo does and how its parts
fit together. Then you can go deeper where you need to.

The first tool is **repo-atlas**, a skill for coding agents. Ask your agent to "map this
repo" and it produces one self-contained web page: a calm map of how the repo's parts fit
together, where every box links to the real files and docs behind it. The page works offline and
has three depth levels: Overview, Details and Sources.

The second tool is **repo-quiz**. Once a repo has its map, ask your agent to "quiz this repo"
and it writes a short multiple-choice quiz about how the parts fit together, at three levels:
newcomer, contributor and maintainer. Every answer is checked against the map and the repo's
files before it reaches the page.

<!-- trailhead:start -->
**See how this repo's parts fit together: [open the repo map →](https://haybash.github.io/repo-trailhead/repo-atlas/map.html)**

**Test what you know about this repo: [take the quiz →](https://haybash.github.io/repo-trailhead/repo-quiz/quiz.html)**

[![Map of this repo](docs/repo-atlas/map.svg)](https://haybash.github.io/repo-trailhead/repo-atlas/map.html)
<!-- trailhead:end -->

*The block above shows how your repo's README links to its map and quiz once trailhead is
[deployed to your repo](docs/USAGE.md#links-at-the-top-of-the-readme).*

## Quick start

You need Python 3.10+, Node 18+ and git. Clone this repo, then run `./install.sh` from its root:
it links the two skills into Claude Code and GitHub Copilot. Open the repo you want to map and
ask your agent:

> map this repo

At the end, the agent offers a quiz, a Pages site, links at the top of that repo's README and a
rule that tells agents to keep the map current, each only after your yes. Later, "update the map
of this repo" updates the map and the quiz. The full steps, including Copilot, updates and the
commands that run without AI, are in [docs/USAGE.md](docs/USAGE.md).

## What it writes

In the mapped repo:

| Path | What it is | Commit it? |
|---|---|---|
| `docs/repo-atlas/map.html` | The page. One file, works offline. | Yes |
| `docs/repo-atlas/map.json` | The map itself: boxes, groups, arrows, quotes, sources. | Yes |
| `docs/repo-atlas/map.svg` | A still image of the top screen, for READMEs. | Yes, if you embed it |
| `docs/repo-quiz/quiz.html` | The quiz page. One file, works offline; loads the map's `map.css`. | Yes |
| `docs/repo-quiz/quiz.json` | The question bank. | Yes |
| `README.md` | Links to the map and the quiz at the top, if you said yes. | Yes |
| `AGENTS.md` or similar | The rule to update the map after a folder change, if you said yes. | Yes |
| `.trailhead/` | Working files (`facts.json`, `layout.json`, and `previous.json` on a rerun). | No: add it to `.gitignore` |

## Docs

| Doc | What it holds |
|---|---|
| [docs/USAGE.md](docs/USAGE.md) | Install and update; map and quiz a repo; keep them current; the `trailhead` commands; README links; Pages |
| [CHANGELOG.md](CHANGELOG.md) | What each version changed, for repos already mapped |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Tests and checks, releasing a version, a link to the agent guidance ledger |
| [AGENTS.md](AGENTS.md) | Rules for agents and people working on this repo |
| [docs/PLAN.md](docs/PLAN.md), [docs/QUIZ-PLAN.md](docs/QUIZ-PLAN.md) | The build plans and their settled decisions |
| [docs/DESIGN.md](docs/DESIGN.md) | The page's look and the line rules |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Future tools and known issues |
| [docs/REPO_INDEX.md](docs/REPO_INDEX.md) | What each folder holds |

Status: public beta. It works today, but commands and file formats may still change before 1.0.
The current version is in [VERSION](VERSION).
