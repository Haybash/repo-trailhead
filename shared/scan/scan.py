"""Collect plain facts about a git repository and write them as facts.json.

The scanner never guesses and never calls a model. It reads only the files
`git ls-files` lists, so git-ignored files such as secrets and data are never
opened. It never runs the target repo's code. The output format is described
in shared/schema/facts.schema.md. Run it with `trailhead scan <repo>`.
"""

from __future__ import annotations

import ast
import json
import posixpath
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote

SCHEMA_VERSION = 2
MAX_FILE_BYTES = 1_000_000
MAX_CODE_LINES = 200
MAIN_GUARD_TAIL_LINES = 40
MAX_SENTENCE_CHARS = 300
MAX_INTRO_CHARS = 600
MAX_COMMAND_CHARS = 200

# The map's own output and work folders are never part of the facts.
EXCLUDED_PREFIXES = (".trailhead/", "docs/repo-atlas/")

MARKDOWN_EXTS = {".md", ".markdown", ".mdx"}
PYTHON_EXTS = {".py"}
JS_EXTS = {".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".mts", ".cts"}
JS_RESOLVE_EXTS = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".mts", ".cts", ".json")

LANGUAGES = {
    ".py": "Python", ".ipynb": "Jupyter",
    ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript", ".jsx": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".mts": "TypeScript", ".cts": "TypeScript",
    ".md": "Markdown", ".markdown": "Markdown", ".mdx": "Markdown", ".rst": "reStructuredText",
    ".txt": "Text", ".json": "JSON", ".yml": "YAML", ".yaml": "YAML", ".toml": "TOML",
    ".ini": "INI", ".cfg": "INI", ".csv": "CSV", ".tsv": "CSV", ".xml": "XML",
    ".html": "HTML", ".htm": "HTML", ".css": "CSS", ".scss": "SCSS", ".svg": "SVG",
    ".sh": "Shell", ".bash": "Shell", ".zsh": "Shell", ".ps1": "PowerShell",
    ".sql": "SQL", ".go": "Go", ".rs": "Rust", ".java": "Java", ".kt": "Kotlin",
    ".rb": "Ruby", ".php": "PHP", ".c": "C", ".h": "C", ".cpp": "C++", ".hpp": "C++",
    ".cs": "C#", ".swift": "Swift", ".r": "R", ".lua": "Lua",
    ".png": "Image", ".jpg": "Image", ".jpeg": "Image", ".gif": "Image", ".webp": "Image",
    ".ico": "Image", ".pdf": "PDF", ".mp3": "Audio", ".wav": "Audio", ".mp4": "Video",
    ".mov": "Video",
}
LANGUAGES_BY_NAME = {
    "makefile": "Makefile", "gnumakefile": "Makefile", "dockerfile": "Dockerfile",
}


class ScanError(Exception):
    """The target can't be scanned, for example because it isn't a git repository."""


def scan_repo(repo: Path, gitlab_hosts: tuple[str, ...] = ()) -> dict:
    """Return the facts about the git repository at `repo`. `gitlab_hosts` names self-hosted
    GitLab servers (host names such as gitlab.example.com); gitlab.com is always known.

    Raises ScanError when `repo` isn't the root of a git work tree, or git fails.
    """
    root = _repo_root(repo)
    paths = [p for p in _tracked_paths(root) if not p.startswith(EXCLUDED_PREFIXES)]
    files = [_file_record(root, p) for p in paths]
    readable = {f["path"] for f in files if "skipped" not in f}
    tracked = {f["path"] for f in files}
    folders_all = _all_folders(tracked)

    docs = []
    code_links: list[dict] = []
    entry_points: list[dict] = []
    py_index = {p for p in readable if Path(p).suffix in PYTHON_EXTS}
    for path in sorted(readable):
        ext = Path(path).suffix.lower()
        name = Path(path).name.lower()
        if ext in MARKDOWN_EXTS:
            docs.append(_doc_record(root, path, tracked, folders_all))
        elif ext in PYTHON_EXTS:
            head, tail = _read_head_and_tail(root / path)
            code_links += _python_links(path, head, py_index)
            if _has_main_guard(head + tail):
                entry_points.append({"path": path, "kind": "python-main"})
        elif ext in JS_EXTS:
            head, _ = _read_head_and_tail(root / path)
            code_links += _js_links(path, head, tracked)
        if name == "package.json":
            entry_points += _package_entry_points(root, path)
        elif name in ("makefile", "gnumakefile"):
            entry_points += _make_targets(root, path)
        elif path.startswith(".github/workflows/") and ext in (".yml", ".yaml"):
            entry_points.append(_workflow_entry(root, path))

    return {
        "schema_version": SCHEMA_VERSION,
        "repo": _repo_info(root, tracked, gitlab_hosts),
        "files": files,
        "folders": _folder_summary(tracked),
        "docs": docs,
        "code_links": _unique_sorted(code_links, ("from", "to", "kind")),
        "entry_points": sorted(entry_points, key=lambda e: (e["path"], e["kind"], e.get("name", ""))),
    }


# --- git -------------------------------------------------------------------


def _git(root: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
        )
    except FileNotFoundError as err:
        raise ScanError("git is not installed or not on PATH") from err
    except subprocess.CalledProcessError as err:
        raise ScanError(f"git {' '.join(args)} failed: {err.stderr.strip()}") from err
    return result.stdout


COMMIT_ID = re.compile(r"[0-9a-f]{7,40}")


def changed_since(repo: Path, commit: str) -> list[str] | None:
    """The tracked paths that changed between `commit` and the working tree of `repo` (commits
    since, plus uncommitted changes), sorted; None when `commit` isn't a commit id this repo
    knows, so nothing can be said about what changed."""
    if not isinstance(commit, str) or not COMMIT_ID.fullmatch(commit):
        return None
    root = _repo_root(repo)
    try:
        since = _git(root, "diff", "--name-only", "-z", f"{commit}^{{commit}}", "--")
    except ScanError:
        return None
    return sorted({p for p in since.split("\0") if p})


def tracked_text_change(repo: Path, commit: str, path: str) -> tuple[str | None, str] | None:
    """Return the old and working text of a changed tracked file, or None if comparison is
    unsafe. A new file has no old text. Never follow a symlink or read a deleted file's replacement."""
    if not COMMIT_ID.fullmatch(commit):
        return None
    root = _repo_root(repo)
    current = root / path
    if not current.is_file() or current.resolve() != current:
        return None
    entry = _git(root, "--literal-pathspecs", "ls-files", "--stage", "-z", "--", path)
    if not entry.startswith("100") or entry.count("\0") != 1:
        return None
    old = _git(root, "--literal-pathspecs", "ls-tree", "-z", commit, "--", path)
    if old and not old.startswith("100"):
        return None
    before = _git(root, "cat-file", "blob", f"{commit}:{path}") if old else None
    if before and "\ufffd" in before:
        return None  # git output with undecodable bytes can't prove a generated-only change
    try:
        after = current.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    return (before, after) if before != after else None


def commit_standing(repo: Path, commit: object) -> str:
    """Where `commit` stands in `repo`'s history: "ancestor" when it is HEAD or an ancestor of
    HEAD; "elsewhere" when the repo holds it but HEAD's history doesn't (a rewritten history
    leaves the old commit behind until git prunes it, on this machine only); "missing" when the
    repo doesn't hold it or it isn't a commit id. Raises ScanError when `repo` isn't a git repo."""
    if not isinstance(commit, str) or not COMMIT_ID.fullmatch(commit):
        return "missing"
    root = _repo_root(repo)
    if not _git_succeeds(root, "cat-file", "-e", f"{commit}^{{commit}}"):
        return "missing"
    return "ancestor" if _git_succeeds(root, "merge-base", "--is-ancestor", commit, "HEAD") else "elsewhere"


def _git_succeeds(root: Path, *args: str) -> bool:
    """Run a git command that answers yes or no by its exit code (0 yes, 1 no; cat-file -e
    answers no with any failure). Raises ScanError when merge-base fails outright."""
    try:
        code = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=False).returncode
    except FileNotFoundError as err:
        raise ScanError("git is not installed or not on PATH") from err
    if code > 1 and args[0] == "merge-base":
        raise ScanError(f"git {' '.join(args)} failed with exit code {code}")
    return code == 0


def _repo_root(repo: Path) -> Path:
    if not repo.is_dir():
        raise ScanError(f"not a folder: {repo}")
    try:
        top = _git(repo, "rev-parse", "--show-toplevel").strip()
    except ScanError as err:
        raise ScanError(f"not a git repository: {repo}") from err
    return Path(top)


def tracked_paths(repo: Path) -> list[str]:
    """Every path `git ls-files` lists in `repo`, sorted, with none left out (unlike the facts,
    which skip EXCLUDED_PREFIXES). Raises ScanError when `repo` isn't a git repo."""
    return _tracked_paths(_repo_root(repo))


def _tracked_paths(root: Path) -> list[str]:
    output = _git(root, "ls-files", "-z")
    return sorted(p for p in output.split("\0") if p)


def _repo_info(root: Path, tracked: set[str], gitlab_hosts: tuple[str, ...] = ()) -> dict:
    try:
        commit = _git(root, "rev-parse", "HEAD").strip()
    except ScanError:
        commit = None
    try:
        status = _git(root, "status", "--porcelain", "--untracked-files=no").strip()
    except ScanError:
        status = ""
    forge = _forge(root, gitlab_hosts)
    readme = _find_readme(tracked, "")
    intro = None
    if readme and Path(readme).suffix.lower() in MARKDOWN_EXTS | {".txt", ""}:
        lines = _read_text(root / readme).splitlines()
        paragraph = _first_paragraph(_strip_front_matter(lines))
        intro = _truncate(paragraph, MAX_INTRO_CHARS) if paragraph else None
    return {
        "name": root.name,
        "commit": commit,
        "dirty": bool(status),
        "github_url": forge["url"] if forge and forge["kind"] == "github" else None,
        "forge": forge,
        "readme": readme,
        "readme_intro": intro,
    }


def _origin_url(root: Path) -> str | None:
    try:
        return _git(root, "remote", "get-url", "origin").strip()
    except ScanError:
        return None


# host and path of a remote URL: scheme://[user@]host[:port]/path or scp-like user@host:path
_REMOTE_URL = re.compile(r"^(?:[a-z][a-z0-9+.-]*://)?(?:[^@/]*@)?([^/:]+)(?::\d+)?[:/]+(.+?)(?:\.git)?/*$", re.I)


def _forge(root: Path, gitlab_hosts: tuple[str, ...]) -> dict | None:
    """Return {"kind": "github" or "gitlab", "url": "https://<host>/<path>"} for origin, without
    any credentials or port, or None when origin is on neither. GitHub means github.com; GitLab
    means gitlab.com or one of `gitlab_hosts`. A GitLab path may hold subgroups."""
    url = _origin_url(root)
    return forge_from_remote(url, gitlab_hosts) if url else None


def forge_from_remote(url: str, gitlab_hosts: tuple[str, ...] = ()) -> dict | None:
    """The forge record (see _forge) for one remote URL, or None."""
    match = _REMOTE_URL.match(url.strip())
    if not match:
        return None
    host, path = match.group(1).lower(), match.group(2)
    parts = path.split("/")
    if any(not re.fullmatch(r"[A-Za-z0-9_.-]+", part) or part in (".", "..") for part in parts):
        return None
    if host == "github.com" and len(parts) == 2:
        return {"kind": "github", "url": f"https://github.com/{path}"}
    known = {"gitlab.com", *(h.strip().lower() for h in gitlab_hosts if h.strip())}
    if host in known and len(parts) >= 2:
        return {"kind": "gitlab", "url": f"https://{host}/{path}"}
    return None


# --- files and folders -----------------------------------------------------


def _file_record(root: Path, path: str) -> dict:
    full = root / path
    ext = Path(path).suffix.lower()
    record: dict = {"path": path, "size": 0, "ext": ext, "language": _language(path)}
    try:
        info = full.lstat()
    except FileNotFoundError:
        record["skipped"] = "missing"
        return record
    if full.is_symlink():
        record["skipped"] = "symlink"
        return record
    if full.is_dir():
        record["skipped"] = "submodule"
        return record
    record["size"] = info.st_size
    if info.st_size > MAX_FILE_BYTES:
        record["skipped"] = "large"
    elif _is_binary(full):
        record["skipped"] = "binary"
    return record


def _language(path: str) -> str | None:
    name = Path(path).name.lower()
    if name in LANGUAGES_BY_NAME:
        return LANGUAGES_BY_NAME[name]
    return LANGUAGES.get(Path(path).suffix.lower())


def _is_binary(path: Path) -> bool:
    with path.open("rb") as handle:
        return b"\0" in handle.read(8192)


def _all_folders(tracked: set[str]) -> set[str]:
    folders = set()
    for path in tracked:
        parent = posixpath.dirname(path)
        while parent:
            folders.add(parent)
            parent = posixpath.dirname(parent)
    return folders


def _folder_summary(tracked: set[str]) -> list[dict]:
    counts: dict[str, int] = {}
    for path in tracked:
        parts = path.split("/")[:-1]
        for depth in (1, 2):
            if len(parts) >= depth:
                folder = "/".join(parts[:depth])
                counts[folder] = counts.get(folder, 0) + 1
    return [
        {"path": folder, "depth": folder.count("/") + 1, "file_count": counts[folder],
         "readme": _find_readme(tracked, folder)}
        for folder in sorted(counts)
    ]


def _find_readme(tracked: set[str], folder: str) -> str | None:
    prefix = f"{folder}/" if folder else ""
    candidates = sorted(
        p for p in tracked
        if p.startswith(prefix) and "/" not in p[len(prefix):]
        and Path(p).stem.lower() == "readme"
    )
    preferred = [p for p in candidates if Path(p).suffix.lower() in MARKDOWN_EXTS]
    return (preferred or candidates or [None])[0]


# --- reading ---------------------------------------------------------------


def _read_text(path: Path) -> str:
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def _read_head_and_tail(path: Path) -> tuple[str, str]:
    """Return the first MAX_CODE_LINES lines, and the last few lines when the file is longer.

    The tail is used only to spot a `__main__` guard, which usually sits at the end.
    """
    lines = _read_text(path).splitlines(keepends=True)
    head = "".join(lines[:MAX_CODE_LINES])
    tail = "".join(lines[max(MAX_CODE_LINES, len(lines) - MAIN_GUARD_TAIL_LINES):])
    return head, tail


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


# --- markdown --------------------------------------------------------------

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE_RE = re.compile(r"^\s{0,3}(```|~~~)")
INLINE_LINK_RE = re.compile(r"!?\[(?:[^\[\]]|\[[^\[\]]*\])*\]\(\s*(<[^>]*>|[^)\s]+)(?:\s+[\"'(][^)]*)?\)")
REF_LINK_RE = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(<[^>]*>|\S+)")
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def _doc_record(root: Path, path: str, tracked: set[str], folders: set[str]) -> dict:
    lines = _strip_front_matter(_read_text(root / path).splitlines())
    headings = []
    links = set()
    title = None
    title_index = None
    in_fence = False
    for index, line in enumerate(lines):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        heading = HEADING_RE.match(line)
        if heading:
            level = len(heading.group(1))
            text = _plain_inline(heading.group(2))
            if level == 1 and title is None:
                title, title_index = text, index
            if level <= 3:
                headings.append({"level": level, "text": text})
            continue
        for target in _link_targets(line):
            resolved = _resolve_doc_link(path, target, tracked, folders)
            if resolved and resolved != path:
                links.add(resolved)
    body = lines[title_index + 1:] if title_index is not None else lines
    paragraph = _first_paragraph(body)
    return {
        "path": path,
        "title": title,
        "headings": headings,
        "first_sentence": _first_sentence(paragraph) if paragraph else None,
        "links": sorted(links),
    }


def _strip_front_matter(lines: list[str]) -> list[str]:
    if lines and lines[0].strip() == "---":
        for index in range(1, len(lines)):
            if lines[index].strip() in ("---", "..."):
                return lines[index + 1:]
    return lines


def _link_targets(line: str) -> list[str]:
    targets = [m.group(1) for m in INLINE_LINK_RE.finditer(line)]
    ref = REF_LINK_RE.match(line)
    if ref:
        targets.append(ref.group(1))
    return [t[1:-1] if t.startswith("<") and t.endswith(">") else t for t in targets]


def _resolve_doc_link(doc: str, target: str, tracked: set[str], folders: set[str]) -> str | None:
    """Return the repo-relative file or folder a doc link points to, or None if it's not in the repo."""
    if not target or target.startswith("#") or target.startswith("//") or SCHEME_RE.match(target):
        return None
    target = unquote(target.split("#", 1)[0].split("?", 1)[0])
    if not target:
        return None
    if target.startswith("/"):
        joined = target.lstrip("/")
    else:
        joined = posixpath.join(posixpath.dirname(doc), target)
    normal = posixpath.normpath(joined)
    if normal.startswith("..") or normal == ".":
        return None
    if normal in tracked or normal in folders:
        return normal
    return None


def _first_paragraph(lines: list[str]) -> str | None:
    """Return the first plain-text paragraph, skipping headings, code, lists, tables, images and HTML."""
    paragraph: list[str] = []
    in_fence = False
    for line in lines:
        if FENCE_RE.match(line):
            in_fence = not in_fence
            if paragraph:
                break
            continue
        if in_fence:
            continue
        stripped = line.strip()
        if stripped.startswith(">"):
            stripped = stripped.lstrip("> ").strip()
        if not stripped:
            if paragraph:
                break
            continue
        if _is_non_prose(stripped):
            if paragraph:
                break
            continue
        paragraph.append(stripped)
    text = _plain_inline(" ".join(paragraph))
    return text or None


def _is_non_prose(line: str) -> bool:
    if line.startswith(("#", "|", "<", "![", "[![", "- ", "* ", "+ ", "[!")):
        return True
    if re.match(r"^\d+[.)]\s", line) or re.match(r"^(-{3,}|\*{3,}|_{3,}|={3,})$", line):
        return True
    return bool(REF_LINK_RE.match(line))


def _plain_inline(text: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\[[^\]]*\]", r"\1", text)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"(\*\*|__)(.+?)\1", r"\2", text)
    text = re.sub(r"(?<![\w*])([*_])(?!\s)(.+?)(?<!\s)\1(?![\w*])", r"\2", text)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _first_sentence(paragraph: str) -> str:
    match = re.match(r"(.+?[.!?])(?:\s|$)", paragraph)
    sentence = match.group(1) if match else paragraph
    return _truncate(sentence, MAX_SENTENCE_CHARS)


# --- code links ------------------------------------------------------------

PY_IMPORT_RE = re.compile(r"^\s*(?:from\s+(\.*[\w.]*)\s+import\s+([\w*, ()]+)|import\s+([\w., ]+))")
JS_IMPORT_RE = re.compile(
    r"""(?:^|[^\w.$])(?:import|export)\s+(?:[^'";]*?\s+from\s+)?['"]([^'"\n]+)['"]"""
    r"""|(?:^|[^\w.$])require\s*\(\s*['"]([^'"\n]+)['"]\s*\)"""
    r"""|(?:^|[^\w.$])import\s*\(\s*['"]([^'"\n]+)['"]\s*\)""",
    re.MULTILINE,
)


def _python_imports(source: str) -> list[tuple[int, str, list[str]]]:
    """Return (level, module, names) for each import; level counts leading dots."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return _python_imports_by_regex(source)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [(0, alias.name, []) for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            found.append((node.level, node.module or "", [a.name for a in node.names]))
    return found


def _python_imports_by_regex(source: str) -> list[tuple[int, str, list[str]]]:
    found = []
    for line in source.splitlines():
        match = PY_IMPORT_RE.match(line)
        if not match:
            continue
        if match.group(3):
            found += [(0, part.split()[0], []) for part in match.group(3).split(",") if part.strip()]
            continue
        dotted = match.group(1)
        level = len(dotted) - len(dotted.lstrip("."))
        names = [n.split()[0] for n in match.group(2).strip("() ").split(",") if n.strip()]
        found.append((level, dotted.lstrip("."), names))
    return found


def _python_links(path: str, source: str, py_files: set[str]) -> list[dict]:
    folder = posixpath.dirname(path)
    links = []
    for level, module, names in _python_imports(source):
        if level:
            base = folder
            for _ in range(level - 1):
                base = posixpath.dirname(base)
            bases = [base]
        else:
            bases = _unique([folder, "", "src"])
        target = _resolve_python_module(bases, module, names, py_files)
        for found in target:
            if found != path:
                links.append({"from": path, "to": found, "kind": "python-import"})
    return links


def _resolve_python_module(bases: list[str], module: str, names: list[str], py_files: set[str]) -> list[str]:
    module_path = module.replace(".", "/")
    for base in bases:
        stem = posixpath.join(base, module_path) if module_path else base
        submodules = [
            f"{posixpath.join(stem, n)}.py" for n in names
            if n != "*" and f"{posixpath.join(stem, n)}.py" in py_files
        ]
        if submodules:
            return submodules
        for candidate in (f"{stem}.py", f"{stem}/__init__.py"):
            if module_path and candidate in py_files:
                return [candidate]
    return []


def _js_links(path: str, source: str, tracked: set[str]) -> list[dict]:
    folder = posixpath.dirname(path)
    links = []
    for match in JS_IMPORT_RE.finditer(source):
        spec = next(g for g in match.groups() if g)
        if not spec.startswith((".", "/")):
            continue
        base = posixpath.normpath(posixpath.join(folder, spec) if spec.startswith(".") else spec.lstrip("/"))
        resolved = _resolve_js_path(base, tracked)
        if resolved and resolved != path:
            kind = "js-require" if match.group(2) else "js-import"
            links.append({"from": path, "to": resolved, "kind": kind})
    return links


def _resolve_js_path(base: str, tracked: set[str]) -> str | None:
    candidates = [base] + [base + ext for ext in JS_RESOLVE_EXTS]
    candidates += [f"{base}/index{ext}" for ext in JS_RESOLVE_EXTS]
    stem, ext = posixpath.splitext(base)
    if ext in (".js", ".mjs", ".cjs", ".jsx"):
        candidates += [stem + alt for alt in (".ts", ".tsx", ".mts", ".cts")]
    return next((c for c in candidates if c in tracked), None)


# --- entry points ----------------------------------------------------------

MAIN_GUARD_RE = re.compile(r"""^if\s+__name__\s*==\s*['"]__main__['"]\s*:""", re.MULTILINE)
MAKE_TARGET_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_./-]*)\s*:(?![=:])", re.MULTILINE)
WORKFLOW_NAME_RE = re.compile(r"""^name:\s*['"]?(.*?)['"]?\s*$""", re.MULTILINE)


def _has_main_guard(source: str) -> bool:
    return bool(MAIN_GUARD_RE.search(source))


def _package_entry_points(root: Path, path: str) -> list[dict]:
    try:
        data = json.loads(_read_text(root / path))
    except json.JSONDecodeError:
        return []
    if not isinstance(data, dict):
        return []
    entries = []
    bins = data.get("bin")
    if isinstance(bins, str):
        bins = {data.get("name", "bin"): bins}
    if isinstance(bins, dict):
        entries += [
            {"path": path, "kind": "npm-bin", "name": str(name), "command": _truncate(str(cmd), MAX_COMMAND_CHARS)}
            for name, cmd in bins.items()
        ]
    scripts = data.get("scripts")
    if isinstance(scripts, dict):
        entries += [
            {"path": path, "kind": "npm-script", "name": str(name), "command": _truncate(str(cmd), MAX_COMMAND_CHARS)}
            for name, cmd in scripts.items()
        ]
    return entries


def _make_targets(root: Path, path: str) -> list[dict]:
    names = sorted(set(MAKE_TARGET_RE.findall(_read_text(root / path))))
    return [{"path": path, "kind": "make-target", "name": name} for name in names]


def _workflow_entry(root: Path, path: str) -> dict:
    match = WORKFLOW_NAME_RE.search(_read_text(root / path))
    entry = {"path": path, "kind": "workflow"}
    if match and match.group(1):
        entry["name"] = match.group(1)
    return entry


# --- helpers ---------------------------------------------------------------


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _unique_sorted(records: list[dict], keys: tuple[str, ...]) -> list[dict]:
    seen = {tuple(r[k] for k in keys): r for r in records}
    return [seen[k] for k in sorted(seen)]


def write_facts(facts: dict, out_path: Path) -> None:
    """Write `facts` as UTF-8 JSON to `out_path`, creating its folder."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as handle:
        json.dump(facts, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
