# Developing repo-trailhead

For people and agents changing repo-trailhead itself. The rules are in [AGENTS.md](../AGENTS.md),
and the plan and its settled decisions in [PLAN.md](PLAN.md). Using the tools is in
[USAGE.md](USAGE.md).

## Tests and checks

Run the tests from the repo root:

```sh
python3 -m unittest discover -s tests
```

After a change to the page template, layout or renderer, take browser screenshots of a rendered
map and look at them. This needs Playwright, installed for your user (not a repo dependency):

```sh
python3 -m pip install --user playwright && python3 -m playwright install chromium
python3 tools/screenshots.py path/to/map.html --out <scratch folder>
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
python3 tools/fixture_maps.py <scratch folder> --shots [--extra path/to/map.html]
```

The line checks themselves live in `skills/repo-atlas/scripts/line_checks.py`, with every limit
and its reason in one table; `trailhead render` runs them on every map.

## Releasing a version

The version lives in the `VERSION` file at the repo root; `trailhead render` stamps it into
every map's `repo.drawn_by` and footer, and `trailhead refresh` compares it with the version
that drew a map. When a change is one a mapped repo would notice (a page feature, a link
change, a format version):

1. Raise the number in `VERSION`, and the same number as `version` in
   `.claude-plugin/plugin.json` (a test checks they match).
2. Add a `## X.Y.Z (date)` section at the top of [CHANGELOG.md](../CHANGELOG.md), with one line
   per change, written for the owner of a mapped repo. `refresh` prints these lines.
3. Commit, then tag the commit `vX.Y.Z`.

## Agent guidance

Start with [AGENTS.md](../AGENTS.md) and follow its required reads.
The [adoption ledger](../.agent-rules/ai-guidance/ledger.md) records decisions and earlier assessments.
The [lock](../.agent-rules/ai-guidance/ai-guidance.lock.json) records the verified release and rule owners.

For Copilot CLI, start with “First open only the full root AGENTS.md. Finish every unconditional read. Then list and open all matching guidance in full, including documentation for a README review. Only after those reads finish may you inspect task files. Never batch task files with instructions. Use consecutive view_range calls if truncated.” Check the tool log before accepting changes.
