# facts.json format

`facts.json` holds plain facts about one git repository. `trailhead scan <repo>` writes it to
`<repo>/.trailhead/facts.json`, or to `--work <folder>`. The agent reads it to choose the map's
boxes, and `trailhead check` uses it to confirm every box cites real files.

Every fact comes from git or from reading tracked files. Nothing is guessed and no model is
called. Lists are sorted, so the same commit always gives the same file.

## What the scanner reads

- **Only tracked files**, as `git ls-files` lists them. Git-ignored and untracked files are never
  opened or listed. Files under `.trailhead/` and `docs/repo-atlas/` (the map's own work and output
  folders) are left out too.
- **Not** files over 1 MB, binary files (a zero byte in the first 8 KB), symlinks or submodules.
  They are listed in `files` with a `skipped` reason, but never read.
- **Code:** only the first 200 lines of a Python or JavaScript/TypeScript file are parsed for
  imports. The last 40 lines are also searched for an `if __name__ == "__main__":` guard, since it
  usually sits at the end of a file.
- **Config and data files:** paths only, never their values. The exceptions are `package.json`
  (its `bin` and `scripts` entries), Makefiles (target names) and workflow files (the `name:` line).

## Top level

```json
{
  "schema_version": 2,
  "repo": {},
  "files": [],
  "folders": [],
  "docs": [],
  "code_links": [],
  "entry_points": []
}
```

| Field | Meaning |
|---|---|
| `schema_version` | Format version, currently 2. It changes only when the format does. Version 2 added `repo.forge`. |
| `repo` | Facts about the repository as a whole. |
| `files` | Every tracked file, sorted by path. |
| `folders` | Top-level and second-level folders, sorted by path. |
| `docs` | Every readable Markdown file (`.md`, `.markdown`, `.mdx`), sorted by path. |
| `code_links` | Imports between files inside the repo. |
| `entry_points` | Ways the repo is run. |

## `repo`

| Field | Type | Meaning |
|---|---|---|
| `name` | string | Folder name of the repo root. |
| `commit` | string or null | Full id of `HEAD`; null when the repo has no commit yet. |
| `dirty` | bool | True when tracked files have uncommitted changes. The facts then describe the working tree, not exactly `commit`. |
| `github_url` | string or null | `https://github.com/<owner>/<repo>` when the `origin` remote is on GitHub, with any credentials dropped; otherwise null. Kept for older readers; `forge` replaces it. |
| `forge` | object or null | `{"kind": "github" or "gitlab", "url": "https://<host>/<path>"}` for the `origin` remote, with any credentials and port dropped; null when origin is on neither. GitHub is github.com; GitLab is gitlab.com or a self-hosted server named with `trailhead scan --gitlab-host`. A GitLab path may hold subgroups. Used for the footer's commit link and the file links a page uses on Pages (D24, D25), and by `trailhead pages`. |
| `readme` | string or null | Path of the top-level README (Markdown preferred). |
| `readme_intro` | string or null | The README's first plain-text paragraph, inline Markdown removed, at most 600 characters. |

## `files[]`

| Field | Type | Meaning |
|---|---|---|
| `path` | string | Repo-relative path with `/` separators. |
| `size` | int | Size in bytes (0 when skipped as missing, symlink or submodule). |
| `ext` | string | Lower-case extension with its dot, or `""`. |
| `language` | string or null | A name guessed from the extension or file name, such as `Python` or `Makefile`. |
| `skipped` | string, optional | Why the file wasn't read: `large`, `binary`, `symlink`, `submodule` or `missing` (tracked but deleted from the working tree). Absent for files that were read. |

Folders below the second level aren't listed in `folders`, but any folder that holds a tracked
file counts as a real folder: take every parent of every `files[].path`.

## `folders[]`

| Field | Type | Meaning |
|---|---|---|
| `path` | string | Folder path. |
| `depth` | int | 1 for top-level, 2 for one level down. |
| `file_count` | int | Tracked files anywhere inside the folder. |
| `readme` | string or null | Path of a README directly in the folder. |

## `docs[]`

| Field | Type | Meaning |
|---|---|---|
| `path` | string | The Markdown file. |
| `title` | string or null | Text of the first level-1 heading. |
| `headings` | list | `{"level": 1-3, "text": ""}` for each heading of level 1 to 3, in order. Headings inside code blocks are ignored. |
| `first_sentence` | string or null | The first sentence of the first plain-text paragraph after the title (or of the file, with no title). Lists, tables, images, badges, HTML and code are skipped; block quotes count. At most 300 characters. |
| `links` | list of strings | Tracked files and folders this doc links to, resolved to repo-relative paths, without `#anchors`. Links to outside sites, to missing files and inside code blocks are dropped. Inline links (`[text](path)`) and reference definitions (`[id]: path`) are read; HTML links are not. |

## `code_links[]`

`{"from": "", "to": "", "kind": ""}`, one per pair of files and kind, sorted.

| `kind` | Found by |
|---|---|
| `python-import` | `import` and `from ... import` statements, parsed with `ast` (or matched line by line when the file doesn't parse). A module is looked up next to the importing file, then at the repo root, then under `src/`; relative imports from the importing file's package. Imports of modules outside the repo are dropped. |
| `js-import` | `import ... from "./x"`, `import "./x"`, `export ... from "./x"` and `import("./x")` with a relative path. The path is tried as given, with each JS/TS extension, and as a folder with `index`; a `.js` path also matches a `.ts` file. |
| `js-require` | `require("./x")` with a relative path, resolved the same way. |

Imports made at run time (for example through `importlib` or a changed `sys.path` in a test
helper) can't be seen without running the code, so they don't appear.

## `entry_points[]`

| `kind` | Fields | Found in |
|---|---|---|
| `python-main` | `path` | A Python file with an `if __name__ == "__main__":` guard. |
| `npm-bin` | `path`, `name`, `command` | Each `bin` entry of a `package.json`. |
| `npm-script` | `path`, `name`, `command` | Each `scripts` entry of a `package.json`. `command` is cut to 200 characters. |
| `make-target` | `path`, `name` | Each target in a `Makefile` or `GNUmakefile`, except special targets such as `.PHONY` and variable assignments. |
| `workflow` | `path`, `name` (optional) | Each `.yml` or `.yaml` file under `.github/workflows/`, with its `name:` line. |
