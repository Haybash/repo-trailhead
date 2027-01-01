---
name: repo-quiz
description: Builds a checked multiple-choice quiz about a repository's structure from its repo-atlas map, as a static offline page that shows the map with each answer. Use when asked to quiz someone on a repo, test their knowledge of its layout, or "quiz this repo". Needs the repo's atlas first.
---

# repo-quiz

Make a short quiz that teaches a newcomer how a repository fits together. The questions come
from the repo's atlas (the map the repo-atlas skill makes). Scripts check every answer and draw
the page. Your job is the judgment in the middle: choosing good questions and writing them, in
`quiz.json`. Run every step yourself, from the atlas check to the finished page.

## Setup

- **The command.** Let `SKILL_DIR` be the folder that holds this file. Every scripted step runs
  through `python3 "$SKILL_DIR/../../trailhead"` (below, just `trailhead`). Passed to a program,
  that path works when this folder is a symlink. A shell's `cd` doesn't follow it: use
  `cd -P "$SKILL_DIR/../.."` to work in the tool's folder.
- **Needs** Python 3.10+ and git.
- **The repo** is the root of the git repo the user wants quizzed (`REPO` below), usually the
  current workspace.
- **Versioned Pages links.** Only if requested, add `--version-links` to `quiz render` and both
  `readme` calls. See [Version Pages links](../../docs/USAGE.md#version-pages-links).
- **Folders.** The atlas is read from `REPO/docs/repo-atlas/` and the quiz goes to
  `REPO/docs/repo-quiz/`. If the atlas or the quiz lives somewhere else, add `--atlas <folder>`
  and `--out <folder>` to both `trailhead quiz` commands, and write `quiz.json` into the
  `--out` folder. The same rules as the atlas apply: render where the page will live, and check
  the repo's contributor rules allow `docs/repo-quiz/` before writing there; if they don't, or
  you can't tell, ask the user and use a scratch folder until they answer.

## The quiz is an output

`quiz.json` and `quiz.html` come only from running this skill. Never edit them by hand
afterwards, and never ask the user to. Never edit the atlas (`map.json`, `map.html`,
`map.svg`) either: if a question needs a fact the map doesn't hold, leave the question out. If
the map itself looks wrong, tell the user to rerun repo-atlas. Every `quiz.json` starts with the
`note` field from the format, word for word.

## Steps

1. **Check the atlas.** `REPO/docs/repo-atlas/map.json` and `map.svg` must exist. If either is
   missing, stop: tell the user to make the atlas first with the repo-atlas skill. Don't make it
   yourself unless they ask. Then run `trailhead scan REPO` (with `--out` naming the atlas
   folder, if it isn't the default): the last step re-draws the atlas, which needs fresh facts.
2. Read the format, `shared/schema/quiz.schema.md` (in `$SKILL_DIR/../..`), then `map.json`:
   every box, sub-map, arrow, quote and source. Open the docs and files the boxes cite when you
   need them to write a prompt or an explanation. Get the tracked files with
   `git -C REPO ls-files`; every path you use must be in that list or a folder holding one.
3. Write `REPO/docs/repo-quiz/quiz.json` (rules below). Set `atlas.commit` to the map's
   `repo.commit`. For `atlas.structure_hash`, write any placeholder: the first check prints the
   map's real hash in its warning; copy it in.
4. Run `trailhead quiz check REPO`. It prints each problem on its own line. Fix every problem
   **once**, in one pass, then run it again.
5. Run `trailhead quiz render REPO`. If it refuses because the bank as a whole is broken
   (`note`, `schema_version`, `atlas` or the questions list), it writes nothing: fix those
   once and run it again. Questions that still fail are dropped and listed; that is
   expected (a wrong answer must never reach the page), so don't loop on fixes. If a level is
   left with no questions, render writes no page and says which level: tell the user, and
   suggest which parts of the map are too thin for that level. Don't pad the bank to get past it.
   After writing the page, render re-draws the atlas so its page gets a "Quiz me" link; this
   never changes the map's content. The link appears only for a quiz in `docs/repo-quiz/`. If
   the re-draw fails, the quiz page is still written: report what render printed.
6. Report the path of `quiz.html`, the number of questions per level, and every dropped
   question with its reason. Mention any level with fewer than 10 questions (the check notes
   them): a session then asks all of them.
7. If you came here from the repo-atlas run, stop here: its last steps offer Pages and the
   README links once, for both pages. Otherwise offer the README links: run `trailhead readme
   REPO --check`, which adds a "take the quiz" line to the links at the top of the README, or
   adds the links when there are none. Show the user the diff. Only after a clear yes, run it
   with `--yes` instead of `--check`. If it says there is nothing to write, skip this. If the
   README's map link goes to a Pages site, the quiz link goes there too.

## Writing questions

Each question has a `kind`, and a `claim` the check proves from the map and the tracked files.
The kinds are a closed list; the format's table says exactly when each claim holds:

- `file-owner`: which box owns this file or folder? Options are box ids.
- `arrow`: which box feeds this one, or which box does it feed? Options are box ids.
- `output-path`: where does this box's output go? Options are paths.
- `doc-for`: which doc covers this box? Options are Markdown doc paths.
- `sub-map`: which box opens the sub-map that holds this one? Options are box ids.

Levels (the check enforces them):

- `newcomer`: `arrow`, `output-path` and `doc-for` about top-screen boxes only. This is the
  main audience: give it the most care and the main path through the repo.
- `contributor`: `file-owner` and `sub-map` at any depth, and the other kinds when one of their
  boxes is in a sub-map.
- `maintainer`: anything, at any depth. Use it for the finer points: rules, checks, tests,
  less obvious arrows.

Good questions:

- **Teach something useful.** Ask what a person joining the repo needs: where work starts, what
  feeds what, where output lands, which doc to read. Skip trivia, such as a file nobody opens.
- **Never pad.** The bank's size follows the repo. A small repo gets a small bank. Write no two
  questions that test the same fact. Aim for up to about 15 per level when the map supports it.
- **Wrong options must be plausible and really wrong.** Pick boxes, paths or docs a reader could
  mix up: neighbours in the same group, a sibling folder, another doc on a nearby topic. The
  check refuses an option that is also right; read its message and choose another.
- **Prompt in plain words.** Name boxes by their label, as the page shows them, not by id. One
  short question, no "which of the following". Don't give the answer away in the wording.
- **Explain in one or two sentences** why the answer is right, in words a newcomer follows. Say
  where to look, not just that the answer is right.
- **Cite real sources.** `sources` lists the tracked files or folders that back the answer: the
  box's sources, the doc, the file in question. The page links to them.
- `box_id` is the box the question is about; the answer view highlights it on the map.
- Ids are short and readable: `q-` plus a few words, such as `q-scan-output`.

## Structure, never values

The page may be shared more widely than the repo. Ask about what the parts are and how they
connect, never what they hold: no account numbers, balances, amounts, prices, tokens, keys,
emails, names of people or other personal details, even when the repo's docs contain them.
`trailhead quiz check` catches common patterns, but you are the first check. If it flags text
that is not a value (for example a version string), add that exact text as a line in
`REPO/.trailhead/allow.txt` (or the `--work` folder's), and say so in your report.

## Rerunning

When `quiz.json` already exists, the check may warn that the atlas changed since the bank was
built (`trailhead refresh` says so in its verdict too). Rewrite the questions about boxes,
arrows and paths that changed, keep the rest as they are, and set the new `structure_hash`.
After a repo-atlas update, the boxes it rewrote are the ones to look at: rewrite or drop the
questions whose `box_id`, options or sources are on them, and add questions only for new boxes
worth asking about. With no change to the map, leave the bank alone and only re-render.
