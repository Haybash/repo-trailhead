# Repository layout

## Current paths

The [repository index](../docs/REPO_INDEX.md) lists the folders, and
[docs/ROADMAP.md](../docs/ROADMAP.md) holds the roadmap. Update the index in the
same change that adds, moves, renames, removes or repurposes a folder. The
[index test](../tests/test_repo_index.py) checks its links and coverage, and
that the roadmap is only in `docs/`. Check by hand that each description is
still true. Single files and commands are in the
[orientation](navigation.md#orientation).

Folder changes can also leave the [visual map](../docs/repo-atlas/map.html) and
[quiz](../docs/repo-quiz/quiz.html) out of date. Never edit either by hand.
After committing a folder change, update the map on the same branch with the
repo-atlas skill. It also says which quiz questions to update. If the change is
not committed yet or you cannot run the skill, say in your handoff that the map
still needs updating.

GitHub Pages publishes `docs/`, so every file there is public on the site too.

## Placement

### R21 — Repository layout

When proposing a layout or placing files, follow the project's package
boundaries and discovery rules. Get separate approval for moves.
In the owning guide, record each exception to these locations, the affected
path, why it must differ and how to verify it. Skip unused categories and
avoid empty directories and placeholder documents.

- **Grouping.** At every depth, let the hierarchy and names show where to
  find an item and where to put a related one. Group the children of each
  parent on one coherent basis, such as feature, component or layer. Other
  levels can use another. Give siblings distinct responsibilities and
  descriptive names. Place matching responsibilities consistently across
  comparable components. Add a level only where it clarifies purpose or
  ownership, and keep simple areas simple. Propose regrouping overlapping
  siblings, catch-alls and scattered responsibilities where they leave a real
  lookup or placement ambiguous. A name, depth or number of children alone
  is no defect. Preserve established package boundaries, public paths and
  framework conventions (R04).
- **Documentation.** Use root `README.md` to link to the main command or
  package, source, tests, project guides and root `AGENTS.md` where present.
  Link through component READMEs for local detail. Keep project guides in
  `docs/`, including `docs/ROADMAP.md` if there is a roadmap. Keep a project
  `CHANGELOG.md` at the root when used. Keep supplemental READMEs, package
  changelogs and shipped documents beside what they describe.
- **Repository index.** Keep one Markdown index of the directories, by default
  `docs/REPO_INDEX.md`. Reuse an equivalent index at its existing path. If
  there is none, propose one and get approval before creating it. Link root
  `README.md` and root `AGENTS.md` straight to the index instead of repeating
  its inventory there. Keep rules and required reads where agents must see
  them. A link to the index never replaces one.
  - Use a table with Group, Directory and Contents. Group rows by purpose.
    Show each repository-relative path as a link that resolves from the index
    and briefly say what the directory holds.
  - Cover every functional area so readers can find related source, tests and
    guides without a list of every file. Choose depth by purpose in each
    branch. Include deeper paths that distinguish components, tasks or
    ownership, and give a simple area one row. Combine repeated structures
    whose differences do not affect navigation. Split a large table by group.
  - Name the maintained input for generated output. Leave out caches,
    dependencies, temporary files and other directories missing from a fresh
    checkout.
  - Describe the actual tree. Link each layout exception to its recorded
    reason.
  - Update the index in the same change that adds, moves, renames, removes or
    repurposes a relevant directory.
  - Keep the index usable on its own. If the project also has a visual map,
    label the two links by what each shows and keep the directory inventory
    in the index alone.
- **Source and tests.** Keep source with its package and tests where the
  runner finds them. Prefer `tests/` when there is no convention. Link each
  component to its tests, including those in a shared suite.
- **Inputs and outputs.** Keep scripts, tools and assets with their owners.
  Separate generated output from maintained inputs and identify what to edit.
  Preserve paths that tools or frameworks require for configuration,
  manifests, documents and other files.
- **Agent guidance.** Follow the required reads in root `AGENTS.md` for
  shared topics in `.agent-rules/` and folder rules in nested `AGENTS.md`
  files. Link to these owners instead of copying their instructions.
- **Agent skills.** Follow the [Agent Skills specification](https://agentskills.io/specification).
  Keep `SKILL.md` at the skill root. Prefer `scripts/` for executable code,
  `references/` for supporting documentation read on demand and `assets/` for
  templates and static resources. Create only the directories needed. Allow
  additional files and directories and preserve paths required by the skill
  or its clients. Only `SKILL.md` is required, and it can stand alone at any
  length. The three directories are preferences for existing standalone
  files. Another location inside a skill needs no exception record. These
  preferences never justify extracting, splitting or rewriting skill content.
