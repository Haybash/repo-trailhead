---
name: repo-atlas
description: Builds a one-screen visual map of a repository, a self-contained HTML page showing how its parts fit together, with every box linked to the real files and docs behind it, and keeps it up to date. Use when asked to map, visualise or give an overview of a repository's structure, for example "map this repo", or to update or refresh an existing map, for example "update the map of this repo".
---

# repo-atlas

Make a calm, one-screen map of a repository for someone new to it. Scripts collect the facts and
draw the page. Your job is the judgment in the middle: choosing the boxes, naming them and
connecting them, in `map.json`. Run every step yourself, from scan to finished page.

If the repo has a map already (`docs/repo-atlas/map.json`, or the `--out` folder's) and the user
asks to update or refresh it, follow "Updating a map" below instead of starting at step 1.

## Setup

- **The command.** Let `SKILL_DIR` be the folder that holds this file. Every scripted step runs
  through `python3 "$SKILL_DIR/../../trailhead"` (below, just `trailhead`). Passed to a program,
  that path works when this folder is a symlink, because the system resolves the link first. A
  shell's `cd` doesn't: to work in the tool's folder, use `cd -P "$SKILL_DIR/../.."`. Lucide icon
  names are the file names in its `node_modules/lucide-static/icons/`.
- **Needs** Python 3.10+, Node 18+ and git. If a `trailhead` command says to run `npm ci`
  (lucide-static missing, as after a plugin install), run `npm ci --ignore-scripts` once
  in `$SKILL_DIR/../..`.
- **The repo** is the root of the git repo the user wants mapped (`REPO` below), usually the
  current workspace.
- **Versioned Pages links.** Only if requested, add `--version-links` to `refresh`, `quiz render`,
  `pages` and `readme`, including previews. See [Version Pages links](../../docs/USAGE.md#version-pages-links).
- **Folders.** By default facts go to `REPO/.trailhead/` and the page to `REPO/docs/repo-atlas/`.
  For a custom work folder, pass the same `--work <folder>` to every command. For a custom
  map folder, write `map.json` there and pass `--out <folder>` to every atlas command.
  On quiz commands, `--atlas` names the map folder and `--out` names the quiz folder.
  Suggest adding `.trailhead/` to the repo's `.gitignore`, but don't edit it unasked.
- **Render where the page will live.** The page's file links are paths from the folder `render`
  writes to, so never copy a rendered page to another folder: its links break. To move a map
  reviewed in a scratch folder into the repo, copy only `map.json` there and run `trailhead
  render` again with that folder as `--out` (or the default).
- **Check the output folder is allowed.** Before writing into the repo, read its contributor
  rules (README, CONTRIBUTING, AGENTS.md or CLAUDE.md) and any test that checks which files or
  folders may exist (for example a test listing the allowed top-level docs). If they don't allow
  `docs/repo-atlas/`, or you can't tell, tell the user what you found and ask where to put the
  map; until they answer, write to a scratch folder with `--work` and `--out`. Never edit the
  repo's tests, rules or `.gitignore` to make room for the map yourself.

## Maps are outputs

`map.json`, `map.html` and `map.svg` come only from running this skill. Never edit them by hand
afterwards, and never ask the user to. If the map needs something the facts and the repo's docs
don't give you, don't invent it or patch it in: tell the user which doc should say it, and
suggest the change. Every `map.json` starts with the `note` field from the format, word for word.

## Steps

1. Run `trailhead scan REPO`. Then read `facts.json` and the repo's top README before anything
   else. `shared/schema/facts.schema.md` (in `$SKILL_DIR/../..`) explains each field.
   If the scan says it found the previous map, this is a rerun: see "Rerunning" below first.
   If `repo.forge` in `facts.json` is null but the repo's origin is a self-hosted GitLab, ask the
   user for the server's host name and run `trailhead scan REPO --gitlab-host HOST` now, before
   rendering: a page drawn without it has no links for Pages (render warns about this). Check
   that `repo.forge` then names the host.
2. Find the repo's purpose in one line, in the README's own words where possible. Then list the
   distinct things a user can do with it, from the README's sections and the docs it links to
   (for example "publish the map on Pages", "quiz a newcomer"). Leave out setup, development,
   licence and anything the docs call archived or old. You check this list in "Judging the
   grouping": it says what the map must make findable, not which boxes to draw.
3. Choose the top-level boxes by what each part is for, seen from the reader's side. Merge folders
   that serve one purpose. Split a folder only when it does two unrelated jobs.
4. Use at most 9 boxes per screen; fewer is better for a small repo. When more parts matter, nest
   them under a parent box as a sub-map (`children`). Never add a box just to fill space.
5. Name each box in plain words, at most 8 words, by purpose: "Weekly dashboard", not `scripts/`.
   Put the main folder or file in `folder`. Pick a Lucide icon that fits the purpose.
6. Add an outside box (`"outside": true`) for something beyond the repo that the main path
   starts from or ends in, when a repo doc describes it: a data source, a service the code
   calls, a host or platform it publishes to. Always include where the repo's output is
   published or deployed (for example YouTube for videos, Cloudflare Pages for a site): that is
   where the main path ends. Give it no `folder`; its `sources` are the docs that describe it.
   Put it in the group whose work it feeds or receives. Use at most 3 per screen (they don't
   count toward the 9). When there are more, keep the data sources and the publish destinations
   on the top screen and move the services the work passes through into the sub-map of the box
   that uses them. None for tools every repo uses (git, Python).
7. Draw an edge only when the facts show a link: an import (`code_links`), a doc link
   (`docs[].links`), a script that reads or writes another part's files, or a doc saying so.
   Label it with a short verb phrase: "builds", "feeds", "documents".
8. Quote the side-card text from the doc that owns the part: copy one or two whole sentences
   word for word from its prose, at most 160 characters, with the doc's path and heading as
   `source`. Prefer a sentence from running text; never quote a code block, a folder tree or a
   comment in one. Never cut a sentence short or add "…". Drop Markdown marks (link brackets,
   backticks, emphasis), since the page shows plain text. Write a one-line `purpose` for every
   box. Leave the quote out when it would only repeat the purpose: a quote must add something.
   Quote only a sentence that makes sense on its own: skip one that points at text around it
   in its doc and not on the map, with words such as "below", "above", "the following" or a
   "this" or "here" that means the doc ("Every step below is required." says nothing on a
   card). `check` refuses the plainest of these words.
   Never write values (see below).
9. Put every top-level folder and top-level doc in some box's `sources` or in `skipped`, with a
   reason.
10. Run `trailhead check REPO`. Fix everything it reports and run it again, until it passes.
    If it warns that boxes may be out of date, their files changed since the map's commit:
    on a rerun, those are the boxes to look at again.
11. Run `trailhead render REPO`, which computes the layout, checks its lines on every screen
    and writes the page. Report the paths of `map.html`, `map.json` and `map.svg`, and
    summarise the boxes in a few lines. If it reports line problems, follow the next section.
    If `check` or `render` notes boxes no doc covers, list them in your report and suggest
    where the repo's docs could describe or link them; don't change the map for it.
    If they note documented features that may be hard to find, judge each one as "Judging the
    grouping" says, and list in your report the ones you left as they are, with why.
12. Offer the quiz. Ask whether the user wants a quiz on this map too: repo-quiz writes a
    checked multiple-choice quiz from it, which takes another round of work. Skip the question
    when `docs/repo-quiz/quiz.json` exists already: say the quiz is there, and follow repo-quiz's
    "Rerunning" if this run changed boxes. For versioned links, follow "Finishing versioned
    links" below even if no question changed. Only after a yes, follow the repo-quiz skill
    (`$SKILL_DIR/../repo-quiz/SKILL.md`) from its step 1 now, then come back here. Steps 13 to
    15 then run once, with both pages in place.
13. Offer to publish the map, and the quiz if there is one, on Pages (D25), only when the repo is
    on GitHub or GitLab and the map is under `docs/`. Run `trailhead pages REPO --check` and show
    the user its output: the files it would write, its notes and the steps left to do by hand.
    Ask before writing. Only after a clear yes, run `trailhead pages REPO --yes`, then pass on the
    "by hand" steps (turning Pages on is a repo setting only the owner can change). If it reports
    a clash, show it and stop: never edit the repo's CI files yourself. For a self-hosted GitLab,
    ask for the server's host name and run `trailhead scan REPO --gitlab-host HOST` first, then
    `trailhead render REPO` again, since the page holds the host's links only once re-drawn.
    Pages stops if the page predates that scan. Follow "Finishing versioned links" again
    before retrying a versioned Pages preview. Never run `trailhead pages`
    without `--check` or `--yes`, and never `--yes` without the user's yes. Note the
    `pages address:` line it prints, for step 14. Don't turn on Pages yourself: that is the
    owner's choice.
14. Offer the links at the top of the README: two bold lines that send readers to the map and
    the quiz, and the map picture, between `<!-- trailhead:start -->` and
    `<!-- trailhead:end -->` markers. Run `trailhead readme REPO --check` and show the user the
    diff. If Pages is set up (step 13, or the README's map link already goes there), add
    `--site <address>`, the Pages address of the `docs/` folder: the `pages address:` line
    without its `repo-atlas/map.html` ending or any `?v=...` query. On GitLab, ask the user to
    confirm the address under Deploy > Pages first. If it's unknown, ask them for it. Without one, leave
    `--site` out. Only after a clear yes, run it again with `--yes` instead of `--check`. If it
    says there is nothing to write, skip this step. If it reports a problem (a lone marker, two
    map pictures), show it and leave the README to the user: never edit the README by hand
    for this step.
15. Offer a rule that keeps the map current. First read "Have agents update the map" in
    [docs/USAGE.md](../../docs/USAGE.md) (if a file tool can't open it, use `cat` with
    `$SKILL_DIR/../..`): it has the text, where it goes and when not to offer it. Show the user
    the file, the place and every edit. Only after a clear yes, make those edits and no others.
    On an update, don't stop to ask: offer it in one line of your report.

## When render reports line problems

`render` measures the arrows of every screen, wide and narrow, at every level, against fixed
limits: crossings, arrows with more than 2 bends, short jogs, lines closer than 14 px, labels off
their arrow or nearer another arrow. Before it reports anything, the layout step has already
tried the row orders and a column layout by itself. When a check still fails, it prints a
`lines:` line for each, naming the screen, width, level, measure, how far over the limit it is
and the arrows involved, and draws nothing (exit 1).

The map must stay true: never trade truth for tidy lines.

1. Never edit positions, routes or `layout.json`. Read each `lines:` line and ask whether the
   content is actually wrong. Change `map.json` only where it is. What is often wrong:
   - A box that several main-path boxes use (a shared check, helper or library) drawn as a step
     on the main path: it isn't one. Move it into the spanning group of rules and checks, or
     into the sub-map of the part that uses it most; keep its arrows.
   - A group of more than 4 boxes (outside boxes count: they share its row): split it, or move
     detail into a sub-map.
   - Rules, guides or tests on the main path: mark their group `"spans": "all"`.

   Never drop a real arrow, one the facts or a doc support, just to pass a check. If you drop an
   arrow, it is because it was wrong: say in your summary which one and why.
   Then run `trailhead check REPO` and `trailhead render REPO` again, once.
2. **On a rerun,** don't change boxes, groups or arrows the repo didn't change just to pass:
   if passing would need that, stop and ask the user, saying which checks fail and what you
   would change.
3. If the content is right and a check still fails, run `trailhead render REPO --draw-anyway`.
   It draws the page and warns. Tell the user plainly which checks failed and that the lines
   are untidy. Never leave a failure out of the report.

## Updating a map

Use this also after a new repo-trailhead version.

1. Run `trailhead refresh REPO` (with `--work` and `--out` if the map isn't in the default
   folders). It scans, upgrades an older format, re-draws the map and the quiz without changing
   their content, prints which version drew the map before and what changed since, and ends
   with a verdict.
2. **Up to date:** report the versions and the re-drawn files. For versioned links, still
   follow step 5 below to check the Pages redirect. Otherwise follow step 15, then stop.
3. **Boxes out of date, or new top-level parts with no box:** the content needs this skill. Do
   a rerun ("Rerunning" below) that changes only what the verdict names: rewrite the boxes it
   lists as out of date (their files changed), and place each new part: in an existing box's
   `sources`, in a new box or sub-map, or in `skipped` with a reason. Keep everything else as
   it is. When new parts change what the repo does (a new tool, a new main step), read the
   README again and judge the grouping as in steps 2 to 9. Then run steps 10 and 11.
4. **The quiz was built from another map**, or this update changed boxes that quiz questions
   are about (their `box_id`): follow repo-quiz's "Rerunning" for those questions only.
5. **Versioned links:** finish them as below, then follow steps 13 and 14 once. Otherwise,
   if the README's trailhead block is out of date, follow step 14. Then follow step 15.
6. **The map can't be re-drawn as it is** (refresh stops after render's problems): this is a
   full rerun. Follow the steps from step 1.

## Finishing versioned links

Before previewing Pages or the README, check which command last drew the map. If it was
`trailhead render` and this map has a quiz bank, run `trailhead quiz render REPO --version-links`.
Leave unchanged questions alone. The quiz needs the final map's version even if only the
commit changed. If the command fails, report the error and stop before publishing.
`refresh --version-links` already does this when the map and quiz are in their default folders.

## Rerunning

When the output folder already holds a `map.json`, `trailhead scan` saves it in the work folder
as `previous.json`: `map` is the last run's map, `commit` its commit and `changed` the paths
changed since, excluding generated output and links. If the old commit is missing, as after
a history rewrite, `scan` warns and sets `changed` to `null`. Read it first, and start from
that map, not from a blank page:

- Keep every group name, box id, order and wording for parts of the repo that haven't changed.
  Change only what the repo changed: add, remove or reword the boxes whose files are in
  `changed`, and their arrows. A small repo change gives a small diff; with nothing changed,
  write the same map with the new commit.
- `trailhead check` holds you to this: it refuses a map that drops, moves or rewords a box none
  of whose sources (or quote's doc) changed, renames or recolours its group, reorders such boxes,
  or drops or relabels an arrow between two of them.
- If the previous map broke a rule that `check` now enforces, the check's other problems say so;
  fix those (the check doesn't hold a field it finds wrong), and say in your report what
  changed and why.

## Writing map.json

The format, with an example, is `shared/schema/map.schema.md` (in `$SKILL_DIR/../..`). Read it
before writing the file. Points that are easy to miss:

- `repo.commit` is `facts.json`'s `repo.commit`; `generated_on` is today's date (`render`
  sets it to the day it draws the page). Leave out `repo.drawn_by`: `render` sets it.
- Ids are lower-case words joined by hyphens, unique across the whole map, sub-maps included.
- Groups are coloured bands of related boxes. Use 2 to 4 groups per screen, each with its own
  `tone` from 1 to 6. A group needs at least one box, and at most 4 (outside boxes included)
  keeps it to one row on wide screens.
- Add `"spans": "all"` to a group whose boxes apply to most of the repo rather than to one
  step: rules, guides for agents or contributors, tests, CI, shared settings. Every level
  draws it as a band on top, marked "applies to everything below", without its arrows, so the
  main path stays easy to follow. Still write its edges: each box's card lists them, and the
  map shows them while one of the group's boxes is hovered, focused or open. Leave `spans` off
  the groups on the main path; at least one group on a screen must have none.
- Icons: any name from `node_modules/lucide-static/icons/` without `.svg`. To find one, search
  `node_modules/lucide-static/tags.json`, which lists keywords for each icon.
- `sources` can name folders (`src/pipeline`) or files. Cite what the box really stands for.
- `kind` on edges: `flow` when data or work moves along it, `uses` when one part calls or reads
  the other, `optional` when it happens only sometimes.

## Judging the grouping

Before running the check, read your boxes as the newcomer would:

- Would they recognise each box from its label alone, without knowing the folder names?
- Does the first screen show the main path through the repo (what goes in, what happens, what
  comes out), with supporting parts (tests, docs, tooling) grouped apart from it?
- Is a helper that several main-path parts call (a shared check, a library, a config loader)
  drawn as a step on the main path? It isn't one: put it with the rules and checks in a spanning
  group, or in the sub-map of the part that uses it most.
- Is anything the repo's own docs call archived, old or superseded shown as a main part? Put it
  in `skipped`, or in one small "Archive" box if a newcomer needs to know it exists.
- Is every edge backed by a fact you can point to?
- Can the newcomer find each thing on your list from step 2? For each, name the box whose
  label, purpose or quote says it, or the sub-map that shows it. A path in `sources` alone
  doesn't count: nobody sees it until they open the card. When one is hidden, say it in the
  purpose of the box that holds it; give it its own box or a sub-map only when it is a separate
  part a user reaches on its own, and only within the box limits. Don't add a box for every
  section or doc. On a rerun, the rerun rules still hold: change the wording of a box whose
  files didn't change only if the user agrees.

## Structure, never values

The page may be shared more widely than the repo. Show what the parts are and how they connect,
never what they hold: no account numbers, balances, amounts, prices, tokens, keys, emails, names
of people or other personal details, even when the repo's docs contain them. When a quote would
carry a value, pick another sentence or write the purpose line instead. `trailhead check` catches
common patterns (emails, amounts, long digit runs, tokens), but not everything: you are the first
check.

If the check flags text that is not a value (for example a version string), add that exact text
as a line in the work folder's `allow.txt`, and say so in your report.
