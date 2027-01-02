# Using repo-trailhead

How to install repo-trailhead, make a map and a quiz of a repo, keep them current, and publish
them. What the tools are, and the files they write, are in the [README](../README.md).

- [Install](#install)
- [Make a map and a quiz](#make-a-map-and-a-quiz)
- [Keep them current](#keep-them-current)
- [Commands](#commands)
- [Links at the top of the README](#links-at-the-top-of-the-readme)
- [Publish on Pages](#publish-on-pages)

## Install

You need:

- Python 3.10 or newer (standard library only)
- Node 18 or newer, used only to compute the layout
- git

1. Clone this repo anywhere.
2. From the repo root, run `./install.sh`. It links the `repo-atlas` and `repo-quiz` skills
   into `~/.claude/skills/` (Claude Code) and `~/.copilot/skills/` (GitHub Copilot), and runs
   `npm ci` once for its one pinned package, lucide-static, for the icons.
3. Run `./install.sh --check` at any time to see what is missing or stale. It changes nothing,
   and exits with code 1 if it finds a problem.

The installer never overwrites a folder or a link it didn't make; it reports them instead.

**Dead links.** When a skill is renamed or removed, its old link stays behind and leads nowhere.
`./install.sh --check` lists each link in the two skills folders that leads into this clone but
whose target is missing:

```text
! old-skill: dead link into this repo, /code/repo-trailhead/skills/old-skill is gone (remove the link with: rm -- /home/me/.claude/skills/old-skill)
```

To fix it, copy the `rm` command from that line, without the closing bracket, and run it in Bash.
It removes only the link. The check never removes anything itself, and it doesn't list dead links
that lead anywhere else.

**To update** to a new version, on each computer: run `git pull` in this repo, then
`./install.sh` and `./install.sh --check`. [CHANGELOG.md](../CHANGELOG.md) says what changed.
Maps you already have keep working; to give them the new version's changes, see
[Keep them current](#keep-them-current).

## Make a map and a quiz

Making a map always needs the agent: choosing and naming the boxes is the one step that takes
judgment. Everything around it is a script.

### Map a repo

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

At the end it offers four more steps, each only after your yes: a quiz on the map, Pages
setup, links at the top of the README, and a rule for the repo's agent instructions that
[keeps the map current](#have-agents-update-the-map). Say yes to the quiz there to make both in
one go: the other steps then come once, after both pages exist.

### Quiz a repo

The quiz needs the map first. Type `/repo-quiz` (in Copilot, as for the map above), or ask in
words:

> quiz this repo

The agent writes a question bank, `docs/repo-quiz/quiz.json`, from the map. `trailhead quiz
check` proves each right answer from `map.json` and the repo's tracked files; questions that
still fail after one fix are dropped and listed. `trailhead quiz render` then writes
`docs/repo-quiz/quiz.html`: one offline page that asks 10 questions of the level you pick (or
all of them, when the level has fewer) and shows the map with each answer. Nothing is kept
between visits. It then re-draws the map page, which gains a "Quiz me" link. The format is
[shared/schema/quiz.schema.md](../shared/schema/quiz.schema.md).

### Outputs are never edited by hand

`map.json`, `map.html`, `map.svg`, `quiz.json` and `quiz.html` are outputs: don't edit them by
hand. To change what the map or the quiz says, rerun the skill; when the repo's docs don't say
something the map needs, fix the docs. `map.json` is plain JSON (format:
[shared/schema/map.schema.md](../shared/schema/map.schema.md)).

To write the output somewhere else first, for example a scratch folder to review, ask the agent
to use one, or pass `--work <folder> --out <folder>` to the commands below.

## Keep them current

| What changed | What to do |
|---|---|
| repo-trailhead has a new version (you ran `git pull`) | `./trailhead refresh <repo>`, no AI. It re-draws the map and the quiz and says whether the next row applies too. |
| The mapped repo changed | Ask the agent: "update the map of this repo". It runs `refresh`, then rewrites only the boxes refresh names and places new top-level parts, and updates the quiz questions on those boxes. |
| `refresh` says the map can't be re-drawn as it is | Ask the agent to "map this repo" again: a full rerun, still held to the boxes that didn't change. |
| You want the README links or a Pages site | `trailhead readme` and `trailhead pages` (below), or the agent's offer at the end of a run. |

Then commit and push the mapped repo's changed files.

### Have agents update the map

A map goes out of date when folders are added, moved or removed, and nothing reminds the agent
that did it. So the repo-atlas skill offers to add this rule to the mapped repo's own agent
instructions, such as `AGENTS.md`:

> Adding, moving, renaming or removing a folder can leave the visual map
> (`docs/repo-atlas/map.html`), and any quiz made from it, out of date. Never edit either by
> hand. After committing such a change, update the map on the same branch with the repo-atlas
> skill (from repo-trailhead). If the change is not committed yet or you cannot run the skill,
> say in your handoff that the map still needs updating.

Where it goes:

- In the file agents read before they change folders: the one the repo's instructions name for
  that, else `AGENTS.md`, else `CLAUDE.md` or `.github/copilot-instructions.md`. If no single
  file reaches every agent the repo uses, the agent asks you which to use. The paths are those
  of the repo's own map.
- If that file is generated, or a lock file holds a checksum of it or of a section, the agent
  says so and follows the repo's own steps for changing it. It checks the recorded checksums
  again after the edit, since even a blank line can change one.
- If the repo has no agent instructions, the agent shows you the text. It creates a file only if
  you ask for one.
- If the repo squashes or rebases branches when it merges them, the last two sentences of the rule
  become: "After such a change is merged, update the map with the repo-atlas skill (from
  repo-trailhead). If it is not merged yet or you cannot run the skill, say in your handoff that
  the map still needs updating." The map records a commit that must stay in the history.

The agent shows you every edit first and writes only after your yes. If nobody can answer, it
puts the offer in its report. It doesn't offer the rule when the instructions already have one, in
any words, or when the map won't stay in the repo (a git-ignored or temporary folder).

If the file is new or is part of a box on the map, `refresh` lists it after the rule is added,
until the next update. For a repo mapped before version 0.4.0, ask for an update of its map to get
the offer, or paste the text in yourself. The rule is an instruction, not a check: `./trailhead
refresh --check <repo>` tells you whether the map is out of date.

### What refresh does

`./trailhead refresh <repo>` runs `scan`, then `upgrade` if the map's format is older, then
`render`, then re-draws the quiz page if the repo has `docs/repo-quiz/quiz.json` (only for a map
in the default `docs/repo-atlas`, the one that quiz belongs to). It never
changes what the map or the quiz says. It prints the version that drew the map before and the
[CHANGELOG.md](../CHANGELOG.md) lines since, then a verdict: "up to date", or a list of what is
left, each with its fix:

- boxes whose files changed or were removed since the map's commit: an agent update;
- top-level folders or docs that no box covers, so are new since the map was made: an agent
  update;
- the map's commit missing from the history of HEAD (after a history rewrite): an agent rerun,
  which records the current commit;
- a quiz built from another version of the map: a repo-quiz rerun;
- a README block that `trailhead readme` would change, such as a quiz line to add.

When checking boxes, the scan ignores the map output files and the default quiz files
(`docs/repo-quiz/quiz.html` and `docs/repo-quiz/quiz.json`). Quiz files in a custom folder
still count. The scan also ignores edits confined to Trailhead's generated README block or
its exact Pages redirect. Edits to other README text or a custom home page still count.

`refresh` exits 0 when everything was re-drawn, whatever the verdict says, 1 when the map or quiz has
problems, and 2 when it couldn't run. For a self-hosted GitLab, add `--gitlab-host <host>` the
first time in each clone (see [Publish on Pages](#publish-on-pages)).

To read the verdict without re-drawing anything, run `./trailhead refresh --check <repo>`. It
scans (the work folder is updated), runs render's checks and prints the version report and the
verdict, but writes nothing in the output folders, so map.json, map.html, map.svg and quiz.html
stay as they are. A map in an older format is named in the verdict instead, since the checks
need the upgraded map. It exits 1 when the map can't be re-drawn as it is, else 0.

Pages setup files are committed in the mapped repo, so another computer gets them with
`git pull` there; only a self-hosted GitLab host must be named again in each new clone.

## Commands

Run these from this repo's root. None of them uses AI, and none changes what a map says.

```sh
./trailhead scan    <repo>  # refresh facts.json, and save the current map as the previous one
./trailhead check   <repo>  # every box must cite real files; no values in the text
./trailhead render  <repo>  # check again, lay out, check the lines, write map.html and map.svg
./trailhead upgrade <repo>  # bring a map from an older format version up to the current one
./trailhead refresh <repo>  # all of the above that a new trailhead version needs, then a verdict
./trailhead refresh --check <repo>  # the version report and the verdict only; writes no output
./trailhead readme  <repo>  # show, ask, then write the map and quiz links at the top of the README
./trailhead pages   <repo>  # show, ask, then write the files that publish docs/ on GitHub or GitLab Pages
./trailhead quiz check  <repo>  # prove every quiz answer from map.json and the tracked files
./trailhead quiz render <repo>  # check again, drop failing questions, write quiz.html, re-draw the map
```

**render** draws nothing while `check` reports problems, and nothing while the layout's lines
break the line rules ([DESIGN.md](DESIGN.md), "Line rules"): it prints each failed check and how
far over its limit it is. Before that, the layout step has already searched the row orders and
tried a column fallback by itself. The skill then fixes the content only where it is wrong and
renders again; without it, `--fallback-layout` puts every screen in the column layout, and
`--draw-anyway` draws the page with a warning. Exit codes: 0 done, 1 the map or its lines have
problems, 2 the command couldn't run.

`render` sets `generated_on` in `map.json` to the day it draws, and `drawn_by` to the
repo-trailhead version and commit that drew it, such as `v0.2.0 (8e72e96)`, also shown in the
page footer. A map drawn before version 0.2.0 holds the commit alone. A map made at an older
commit is re-drawn as it is, with a note; `check` still asks for a skill rerun.

**Warnings and notes.** None of these fails a command; each points at something to judge:

- `scan`, `check` and `render` warn, once each, when the map's `repo.commit` isn't on the
  history of the repo's HEAD, or the repo doesn't hold it (after a history rewrite, say): the
  footer's link to that commit breaks, and a clone without that commit can't tell what changed
  since it, so a rerun holds nothing to the old map. Only a skill rerun records the current
  commit.
- `check` and `render` warn when the map was made at an older commit, naming the boxes whose
  files changed or were removed since then (uncommitted changes included): those boxes may now
  describe their part wrongly Changes to the map's and the quiz's own files don't count.
- `render` notes the top-level folders and docs that no box covers: they were added since the
  map was made, and only a skill run can place them. (`check`, run by the skill, fails on them.)
- `check` and `render` note the boxes no doc covers: no quote, no doc among their sources and no
  doc linking to their files. That shows where the mapped repo's docs could say more.
- They also note documented features that may be hard to find on the map: a section or
  subsection of the top README, or the title of a doc a box cites, that no box's label, purpose
  or quote names (setup, development, licence and archived sections, and the subsections under
  them, are left out). That asks the reader to check that a newcomer can find each one; naming
  it in a box is enough.

## Links at the top of the README

`./trailhead readme <repo>` puts this block at the top of the mapped repo's README, between two
markers, so a later run replaces it and nothing else:

```markdown
<!-- trailhead:start -->
**See how this repo's parts fit together: [open the repo map →](docs/repo-atlas/map.html)**

**Test what you know about this repo: [take the quiz →](docs/repo-quiz/quiz.html)**

[![Map of this repo](docs/repo-atlas/map.svg)](docs/repo-atlas/map.html)
<!-- trailhead:end -->
```

The quiz line appears only when `docs/repo-quiz/quiz.html` exists, so a run after the quiz is
made adds it. The block replaces the old block, or else the README's one map picture line,
wherever it is; with neither, it goes under the README's first heading. It shows the change as a
diff and asks before writing; `--check` only shows it, and `--yes` writes without asking (with
no terminal and no `--yes`, it writes nothing). It stops, writing nothing, when the map isn't
drawn yet, when a marker has no partner, or when the README has two map pictures.

The picture follows the reader's light or dark mode. GitHub and GitLab show a linked `map.html`
as source code, not as a page, so path links are most useful in a local clone. When the repo
publishes `docs/` on Pages, pass `--site <address of docs/>`, such as
`https://owner.github.io/repo/`, and the links go there; the picture stays a path. Without
`--site`, a Pages address the README's map link already uses is kept, as in this repo's README.
For links that change with the published HTML, see [Version Pages links](#version-pages-links).

Links inside the pages are paths from the page's folder to the files, so they work in a clone
and offline. Render the page where it will live: a page copied to another folder has broken
links (`trailhead render` checks every link from the folder it writes to).

## Publish on Pages

GitHub Pages and GitLab Pages can serve the repo's `docs/` folder, map and quiz included, as a
website. `./trailhead pages <repo>` writes the files that set this up. It shows each file as a
diff first and asks before writing; `--check` only shows them, and `--yes` writes without asking
(with no terminal and no `--yes`, it writes nothing). Through the agent, the repo-atlas skill
offers the same step and writes only after you say yes. It never changes repo settings.

- **GitHub:** writes `docs/.nojekyll`, so Pages serves `docs/` as it is, without Jekyll. Then turn
  Pages on yourself: Settings > Pages > "Deploy from a branch", the default branch, `/docs`.
- **GitLab** (gitlab.com or self-hosted): writes `.gitlab/trailhead-pages.yml`, a `pages` job that
  publishes `docs/`, and adds one `include:` line for it to `.gitlab-ci.yml` (creating that file
  if there is none). It never otherwise edits your CI file: if the line can't be added safely,
  it says what to add by hand.
- **Both:** adds `docs/index.html`, which sends the bare Pages address to the map. It leaves a
  custom home page alone. Pass `--no-index` to skip the redirect entirely. It also prints
  the map's likely Pages address
  (`https://<owner>.github.io/<repo>/...` or `https://<group>.gitlab.io/<project>/...`; on GitLab,
  check it under Deploy > Pages). Through the agent, the skill then offers the README links with
  that address.

It stops, writing nothing, when the setup would clash with what the repo has: a `pages` job
already, a GitHub workflow that deploys Pages, a Jekyll site in `docs/` (`docs/_config.yml`),
tracked files in `public/`, or a map outside `docs/`. It also stops when the map page has no
GitHub or GitLab link for a file outside `docs/`, or links to another host: the page was drawn
before the scan knew the host, and those links would be 404s on Pages. Run `trailhead render`
again, then `trailhead pages`. It warns when the map's commit isn't pushed: on Pages, links to
files outside `docs/` go to the forge at that commit, so they are 404s until it is.

For a self-hosted GitLab, name the server once per clone: `./trailhead scan <repo> --gitlab-host
gitlab.example.com` (or `refresh` with the same flag). It is saved in the work folder
(`.trailhead/gitlab-host.txt` by default), so later scans of that clone know it; a new
`--gitlab-host` replaces the saved list. gitlab.com and github.com are known already. Do this
before `trailhead render`: `facts.json`'s `repo.forge` should then name the server. When
`render` draws a page into `docs/` with no known host, it warns that the page's links outside
`docs/` would be 404s on Pages.

Before you commit and push, add `.trailhead/` to the mapped repo's `.gitignore`:

```sh
echo ".trailhead/" >> .gitignore
```

That folder holds working files (`facts.json`, `layout.json`, `previous.json` and, for a
self-hosted GitLab, `gitlab-host.txt`). Pages doesn't need them: the published map and quiz
are the files under `docs/`. Keep the folder in your clone, so later runs can use it.

After publishing, open the map on its Pages address and follow one folder link and one file
link: both should open the repo on GitHub or GitLab. GitLab's own access rules still apply.

After you publish an update, a normal visit may still show the old map or quiz for a while.
Pages lets browsers cache pages: for example, GitHub Pages sends `Cache-Control: max-age=600`,
so a browser can reuse its saved copy for up to 10 minutes from when it saved it. A deployment
doesn't clear that copy, and an open tab never updates by itself. A hard refresh (Ctrl+Shift+R,
or Cmd+Shift+R on a Mac) fetches the new page: if it shows the update, the deployment worked.
If you run the server or a proxy in front of it, you can serve the map and quiz HTML with
`Cache-Control: no-cache` and keep the `ETag` header. Browsers then check for a newer version
before using their saved copy. Test it with a normal reload after the next update. trailhead
never changes hosting settings.

On Pages, or any web address, the page's links to files outside `docs/` go to the file on GitHub
or GitLab at the map's commit. Opened as a file, or from this machine (`localhost`,
`*.localhost`, `127.x.x.x`, `0.0.0.0`), every link stays a path (D24, D25).

### Version Pages links

If readers see an old page after you publish, add `--version-links` to give each changed page
a new URL, such as `map.html?v=2ed98c652fe3f6b9`. A reader following the updated link gets a
separate [browser cache entry](https://www.rfc-editor.org/rfc/rfc9111.html#section-2).
The version is the first 16 digits of the linked HTML file's SHA-256 hash in hexadecimal.
It stays the same as long as the file's bytes stay the same.

Run these in order for each update. Use your repo path and the address that serves `docs/`.

```sh
./trailhead refresh <repo> --version-links
./trailhead pages <repo> --version-links --check
./trailhead readme <repo> --version-links --site https://owner.github.io/repo/ --check
```

Review both previews. Run each again without `--check` to approve the changes.

If you run `./trailhead render <repo>` again after refreshing, run
`./trailhead quiz render <repo> --version-links` for an existing quiz before either preview.
This updates the link back to the final map without editing the question bank.

- `refresh` and `quiz render` version the quiz's **Open the map** link on the web. Local links
  stay plain. The map's **Quiz me** link stays plain so the two files don't depend on each
  other's hashes. `refresh` checks the README and leaves both it and the redirect for you to approve.
- `pages` versions the printed map address when known. It creates or updates the redirect
  only if the file is missing or still matches Trailhead's redirect for that map. It leaves
  symbolic links alone.
- `readme` versions the map and quiz links separately, including the link around the picture.
  You can omit `--site` if the block already links to Pages. Local README paths and the
  picture itself stay unchanged.

The flag is off by default. Run the same commands without it to return to plain links.
Old bookmarks, open tabs and cached redirects can still show an older page. A host can
also reuse a cached response across versions. In checks on public HTML pages, GitHub Pages
reported cache hits for fresh `?v=` values. GitLab Pages sent `max-age=600` but gave no
indication whether its shared cache distinguished the versions. Neither host guarantees
an immediate update through this flag.
