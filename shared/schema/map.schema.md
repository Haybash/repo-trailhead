# map.json format

`map.json` is the map of one repository: its boxes, how they group and how they connect. The
agent writes it by following `skills/repo-atlas/SKILL.md`, or a person edits it by hand.
`trailhead check` validates it against `facts.json`, and `trailhead render` turns it into the
page. It lives with the page in `<repo>/docs/repo-atlas/map.json`, and later tools (the quiz) read
it too.

The map shows structure, never values: no account numbers, amounts, tokens, emails or personal
details, even when the repo holds them.

## Example

```json
{
  "schema_version": 3,
  "repo": {
    "name": "weather-digest",
    "purpose": "Turns daily station readings into a one-page summary",
    "commit": "3f2a…",
    "generated_on": "2026-12-15"
  },
  "layout_type": "layered",
  "groups": [{"id": "run", "label": "Run it", "tone": 1},
             {"id": "checks", "label": "Checks", "tone": 6, "spans": "all"}],
  "nodes": [{
    "id": "pipeline",
    "label": "Cleaning pipeline",
    "folder": "src/pipeline",
    "icon": "workflow",
    "group": "run",
    "purpose": "Loads, cleans and summarises the readings",
    "quote": {"text": "The pipeline has three steps: load, clean and report.", "source": "docs/pipeline.md#pipeline-overview"},
    "sources": ["src/pipeline", "docs/pipeline.md"],
    "children": {"groups": [], "nodes": [], "edges": []}
  }],
  "edges": [{"from": "runner", "to": "pipeline", "label": "runs", "kind": "flow"}],
  "skipped": [{"path": ".gitignore", "reason": "Git housekeeping"}]
}
```

## Fields

### Top level

| Field | Required | Meaning |
|---|---|---|
| `schema_version` | yes | Format version, currently `3` (version 2 added `outside`, version 3 added `spans`). Every older map is valid in version 3 unchanged, so `trailhead upgrade <repo>` only sets the number. |
| `repo` | yes | `name`, `purpose` (one line, in the README's own words where possible), `commit` (the `facts.json` commit the map was made from) and `generated_on` (`YYYY-MM-DD`; `trailhead render` sets it to the day it draws the page). |
| `layout_type` | yes | `"layered"`, the only layout in this version. |
| `groups`, `nodes`, `edges` | yes | The top-level screen (below). |
| `skipped` | yes | Parts left off the map on purpose: `{"path": "", "reason": ""}`. Can be empty. |

### A screen: `groups`, `nodes`, `edges`

The top level is one screen. A node's `children` is another screen with the same three lists
and the same rules.

**`groups[]`**: `{"id", "label", "tone"}`, plus `"spans"` when it applies. A group is a
coloured band that holds related boxes. Group ids follow the same pattern as node ids and are
unique among all groups in the map; a group and a node may share an id.
`tone` is a whole number from 1 to 6 that picks one of the template's six group colours.
`spans` is optional and only ever `"all"`: it marks a group whose boxes apply to most of the
repo rather than to one step, such as rules, guides for agents or contributors, tests or CI.
The Overview draws such a group as a band on top, marked "applies to everything below", and
leaves out the arrows to and from its boxes; those arrows still show in each box's card and at
Details. At least one group on a screen has no `spans`.

**`nodes[]`**: one box.

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | Lower-case letters, digits and hyphens, starting with a letter or digit. Unique across the whole map, sub-maps included, because it appears in page links such as `map.html#pipeline/details`. |
| `label` | yes | What the part is for, in plain words, at most 8 words. "Weekly dashboard", not `scripts/`. |
| `folder` | no | The main folder or file, shown as small text under the label. Not on an outside box. |
| `icon` | yes | A Lucide icon name, such as `workflow` or `book-open` (any file name in `node_modules/lucide-static/icons/`, without `.svg`). |
| `group` | yes | The `id` of a group on the same screen. |
| `purpose` | yes | One line saying what the part does. |
| `quote` | no | `{"text", "source"}`: one or two whole sentences (at most 160 characters) copied word for word from the prose of the Markdown doc that owns this part, and that doc's path with an optional `#heading`. Use a quote when a doc says something about the part that the purpose line doesn't; leave it out when it would only repeat the purpose. |
| `sources` | yes | At least one repo-relative path, file or folder, of what this box stands for. |
| `children` | no | A sub-map: `{"groups", "nodes", "edges"}`. The box then shows "Open map". Not on an outside box. |
| `outside` | no | `true` for something outside the repo that its parts depend on or deliver to, such as a data source, a host or a platform. The page draws it as a dashed box marked "outside this repo". Its `sources` are the repo's Markdown docs that describe it. |

**`edges[]`**: an arrow between two boxes on the same screen.

| Field | Required | Meaning |
|---|---|---|
| `from`, `to` | yes | Node ids on the same screen. |
| `label` | yes | A short verb phrase, at most 4 words: "builds", "feeds", "documents". |
| `kind` | yes | `flow` (data or work moves along it), `uses` (one part calls or reads the other) or `optional` (only sometimes). |

## What `trailhead check` enforces

It reports every problem, one per line, and fails if there is any:

- every `sources` path and `quote.source` path is a tracked file, or a folder holding one, in
  `facts.json`;
- every node has at least one source;
- a screen has at most 9 nodes, not counting outside boxes, and at most 3 outside boxes; a node
  label has at most 8 words; an edge label at most 4 words; a quote at most 2 sentences;
- an outside box has no `folder` and no `children`, and every one of its `sources` is a Markdown
  doc listed in `facts.json`'s `docs`;
- a quote ends a sentence (`.`, `!` or `?`), holds no `…` or `...`, has at most 160 characters,
  and doesn't repeat its box's purpose (most of the shorter text's words in the other). Its
  source is a Markdown doc in `facts.json`'s `docs`, and its text appears word for word in that
  doc outside code blocks, once Markdown marks, line breaks and letter case are set aside;
- every edge joins two nodes on its screen; every node's group exists on its screen;
- a group's `spans`, when present, is `"all"`, and at least one group on each screen has none;
- every icon is a Lucide icon name;
- every top-level folder and top-level doc (a Markdown file at the repo root) is covered: the
  path, or a path inside the folder, appears in some node's `sources` or in `skipped`;
- no text written for readers (`repo.purpose`, group and node labels, purposes, quote texts, edge
  labels, skip reasons) contains an email address, a currency amount, a run of 6 or more digits,
  or something shaped like a token or key. `repo.commit`, ids, icons and paths are not scanned.
  To allow a false positive, add the exact matched text as a line in `<work>/allow.txt`
  (`.trailhead/allow.txt` by default);
- the fields above are present with the right types, node ids and group ids are each unique and
  well formed,
  `repo.commit` matches the `facts.json` commit, and `generated_on` is a real date.
