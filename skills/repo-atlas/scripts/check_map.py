"""Check a map.json against the facts.json it was made from.

`check_map(map_data, facts, icons, allowed)` returns a list of problems, one readable line each;
an empty list means the map passes. The rules are listed in shared/schema/map.schema.md, under
"What trailhead check enforces". Run it with `trailhead check <repo>`.
"""

from __future__ import annotations

import datetime
import posixpath
import re
from pathlib import Path

SCHEMA_VERSION = 2
MAX_NODES_PER_SCREEN = 9  # boxes for parts of the repo; outside boxes are counted apart
MAX_OUTSIDE_PER_SCREEN = 3
MAX_LABEL_WORDS = 8
MAX_EDGE_LABEL_WORDS = 4
MAX_QUOTE_SENTENCES = 2
TONES = range(1, 7)
EDGE_KINDS = ("flow", "uses", "optional")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")

VALUE_PATTERNS = (
    ("an email address", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("a currency amount", re.compile(
        r"[$€£¥₹]\s?\d[\d,]*(?:\.\d+)?"
        r"|\b\d[\d,]*(?:\.\d+)?\s?(?:USD|EUR|GBP|CAD|AUD|JPY|CHF|dollars?|euros?|pounds?)\b",
        re.IGNORECASE)),
    ("a run of 6 or more digits", re.compile(r"\d{6,}")),
    ("a token or key", re.compile(
        r"\b(?:sk|pk|rk|ghp|gho|ghs|github_pat|xox[abposr]|AKIA|AIza)[-_A-Za-z0-9]{8,}"
        r"|\b(?=[A-Za-z0-9_-]*[0-9])(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9_-]{24,}\b")),
)


def check_map(map_data: object, facts: dict, icons: set[str], allowed: set[str]) -> list[str]:
    """Return every problem found in `map_data`; an empty list means it passes.

    `facts` is the parsed facts.json, `icons` the valid Lucide icon names and `allowed` the
    exact strings that may match a value pattern (the allow list).
    """
    if not isinstance(map_data, dict):
        return ["map: the file must hold a JSON object"]
    checker = _Checker(facts, icons, allowed)
    checker.check_top(map_data)
    return checker.problems


class _Checker:
    def __init__(self, facts: dict, icons: set[str], allowed: set[str]) -> None:
        self.facts = facts
        self.icons = icons
        self.allowed = allowed
        self.problems: list[str] = []
        self.tracked = {f["path"] for f in facts.get("files", [])}
        self.folders = _parent_folders(self.tracked)
        self.docs = {d["path"] for d in facts.get("docs", [])}
        self.ids_seen: dict[str, dict[str, str]] = {"group": {}, "node": {}}
        self.covered: list[str] = []

    def add(self, where: str, message: str) -> None:
        self.problems.append(f"{where}: {message}")

    # --- top level ---------------------------------------------------------

    def check_top(self, data: dict) -> None:
        if data.get("schema_version") != SCHEMA_VERSION:
            self.add("schema_version", f"must be {SCHEMA_VERSION}, found {data.get('schema_version')!r}")
        if data.get("layout_type") != "layered":
            self.add("layout_type", f"must be \"layered\", found {data.get('layout_type')!r}")
        self.check_repo(data.get("repo"))
        self.check_screen(data, "map")
        self.check_skipped(data.get("skipped"))
        self.check_coverage()

    def check_repo(self, repo: object) -> None:
        if not isinstance(repo, dict):
            self.add("repo", "missing or not an object")
            return
        for field in ("name", "purpose", "commit", "generated_on"):
            if not _is_text(repo.get(field)):
                self.add(f"repo.{field}", "missing or empty")
        self.check_one_line("repo.purpose", repo.get("purpose"))
        self.check_values("repo.purpose", repo.get("purpose"))
        commit = self.facts.get("repo", {}).get("commit")
        if _is_text(repo.get("commit")) and commit and repo["commit"] != commit:
            self.add("repo.commit", f"{repo['commit']} doesn't match facts.json ({commit}); rescan or update the map")
        generated = repo.get("generated_on")
        if _is_text(generated) and not _is_date(generated):
            self.add("repo.generated_on", f"{generated!r} is not a YYYY-MM-DD date")

    def check_skipped(self, skipped: object) -> None:
        if not isinstance(skipped, list):
            self.add("skipped", "missing or not a list")
            return
        for index, item in enumerate(skipped):
            where = f"skipped[{index}]"
            if not isinstance(item, dict) or not _is_text(item.get("path")) or not _is_text(item.get("reason")):
                self.add(where, "needs a \"path\" and a \"reason\"")
                continue
            self.check_path(f"{where}.path", item["path"])
            self.check_values(f"{where}.reason", item["reason"])
            self.covered.append(_clean_path(item["path"]))

    def check_coverage(self) -> None:
        top_folders = sorted(f for f in self.folders if "/" not in f)
        top_docs = sorted(
            d["path"] for d in self.facts.get("docs", []) if "/" not in d["path"]
        )
        for folder in top_folders:
            if not any(c == folder or c.startswith(folder + "/") for c in self.covered):
                self.add("coverage", f"top-level folder \"{folder}\" is in no node's sources and not in skipped")
        for doc in top_docs:
            if doc not in self.covered:
                self.add("coverage", f"top-level doc \"{doc}\" is in no node's sources and not in skipped")

    # --- screens -----------------------------------------------------------

    def check_screen(self, screen: dict, where: str) -> None:
        groups = screen.get("groups")
        nodes = screen.get("nodes")
        edges = screen.get("edges")
        for name, value in (("groups", groups), ("nodes", nodes), ("edges", edges)):
            if not isinstance(value, list):
                self.add(f"{where}.{name}", "missing or not a list")
        groups = groups if isinstance(groups, list) else []
        nodes = nodes if isinstance(nodes, list) else []
        edges = edges if isinstance(edges, list) else []

        outside = [n for n in nodes if isinstance(n, dict) and n.get("outside") is True]
        inside = len(nodes) - len(outside)
        if inside > MAX_NODES_PER_SCREEN:
            self.add(where, f"has {inside} nodes; a screen holds at most {MAX_NODES_PER_SCREEN}, outside boxes aside. "
                            "Nest some under a parent node")
        if len(outside) > MAX_OUTSIDE_PER_SCREEN:
            self.add(where, f"has {len(outside)} outside boxes; a screen holds at most {MAX_OUTSIDE_PER_SCREEN}")
        if not nodes:
            self.add(where, "has no nodes")

        group_ids = set()
        for index, group in enumerate(groups):
            group_where = f"{where}.groups[{index}]"
            if not isinstance(group, dict):
                self.add(group_where, "not an object")
                continue
            group_where = f"{where}.groups[{group.get('id', index)}]"
            if self.check_id(group_where, group.get("id"), "group"):
                group_ids.add(group["id"])
            self.check_label(f"{group_where}.label", group.get("label"), MAX_LABEL_WORDS)
            tone = group.get("tone")
            if not isinstance(tone, int) or isinstance(tone, bool) or tone not in TONES:
                self.add(f"{group_where}.tone", f"must be a whole number from 1 to 6, found {tone!r}")

        node_ids = set()
        for index, node in enumerate(nodes):
            if not isinstance(node, dict):
                self.add(f"{where}.nodes[{index}]", "not an object")
                continue
            node_where = f"{where}.nodes[{node.get('id', index)}]"
            if self.check_id(node_where, node.get("id"), "node"):
                node_ids.add(node["id"])
            self.check_node(node, node_where, group_ids)

        for index, edge in enumerate(edges):
            self.check_edge(edge, f"{where}.edges[{index}]", node_ids)

    def check_node(self, node: dict, where: str, group_ids: set[str]) -> None:
        self.check_label(f"{where}.label", node.get("label"), MAX_LABEL_WORDS)
        if "folder" in node and node["folder"] is not None and not isinstance(node["folder"], str):
            self.add(f"{where}.folder", "must be text")
        icon = node.get("icon")
        if not _is_text(icon):
            self.add(f"{where}.icon", "missing or empty")
        elif icon not in self.icons:
            self.add(f"{where}.icon", f"\"{icon}\" is not a Lucide icon name")
        group = node.get("group")
        if group not in group_ids:
            self.add(f"{where}.group", f"\"{group}\" is not a group on this screen")
        purpose = node.get("purpose")
        if not _is_text(purpose):
            self.add(f"{where}.purpose", "missing or empty")
        self.check_one_line(f"{where}.purpose", purpose)
        self.check_values(f"{where}.purpose", purpose)

        sources = node.get("sources")
        if not isinstance(sources, list) or not sources:
            self.add(f"{where}.sources", "a node needs at least one source path")
        else:
            for index, path in enumerate(sources):
                if self.check_path(f"{where}.sources[{index}]", path):
                    self.covered.append(_clean_path(path))

        if "outside" in node and not isinstance(node["outside"], bool):
            self.add(f"{where}.outside", f"must be true or false, found {node['outside']!r}")
        elif node.get("outside"):
            self.check_outside(node, where)

        if "quote" in node and node["quote"] is not None:
            self.check_quote(node["quote"], f"{where}.quote")
        if "children" in node and node["children"] is not None:
            if isinstance(node["children"], dict):
                self.check_screen(node["children"], f"{where}.children")
            else:
                self.add(f"{where}.children", "must be an object with groups, nodes and edges")

    def check_outside(self, node: dict, where: str) -> None:
        """An outside box stands for something beyond the repo, described by the repo's docs."""
        if node.get("folder"):
            self.add(f"{where}.folder", "an outside box has no folder; what it stands for isn't in the repo")
        if node.get("children"):
            self.add(f"{where}.children", "an outside box can't have a sub-map")
        for index, path in enumerate(node.get("sources") or []):
            known = _is_text(path) and (_clean_path(path) in self.tracked or _clean_path(path) in self.folders)
            if known and _clean_path(path) not in self.docs:
                self.add(f"{where}.sources[{index}]",
                         f"\"{path}\" is not a Markdown doc; an outside box's sources are the docs that describe it")

    def check_quote(self, quote: object, where: str) -> None:
        if not isinstance(quote, dict) or not _is_text(quote.get("text")) or not _is_text(quote.get("source")):
            self.add(where, "needs a \"text\" and a \"source\"")
            return
        sentences = len(re.findall(r"[.!?](?:\s|$)", quote["text"].strip()))
        if sentences > MAX_QUOTE_SENTENCES:
            self.add(f"{where}.text", f"has {sentences} sentences; quote at most {MAX_QUOTE_SENTENCES}")
        self.check_values(f"{where}.text", quote["text"])
        self.check_path(f"{where}.source", quote["source"].split("#", 1)[0])

    def check_edge(self, edge: object, where: str, node_ids: set[str]) -> None:
        if not isinstance(edge, dict):
            self.add(where, "not an object")
            return
        for end in ("from", "to"):
            if edge.get(end) not in node_ids:
                self.add(f"{where}.{end}", f"\"{edge.get(end)}\" is not a node on this screen")
        self.check_label(f"{where}.label", edge.get("label"), MAX_EDGE_LABEL_WORDS)
        if edge.get("kind") not in EDGE_KINDS:
            self.add(f"{where}.kind", f"must be one of {', '.join(EDGE_KINDS)}, found {edge.get('kind')!r}")

    # --- fields ------------------------------------------------------------

    def check_id(self, where: str, value: object, kind: str) -> bool:
        """Report a malformed or repeated id; return True when it's well formed (even if repeated)."""
        if not isinstance(value, str) or not ID_RE.match(value):
            self.add(f"{where}.id", f"{value!r} must be lower-case letters, digits and hyphens")
            return False
        seen = self.ids_seen[kind]
        if value in seen:
            self.add(f"{where}.id", f"\"{value}\" is already used at {seen[value]}; {kind} ids are unique across the whole map")
        else:
            seen[value] = where
        return True

    def check_label(self, where: str, value: object, max_words: int) -> None:
        if not _is_text(value):
            self.add(where, "missing or empty")
            return
        words = len(value.split())
        if words > max_words:
            self.add(where, f"has {words} words; use at most {max_words}")
        self.check_one_line(where, value)
        self.check_values(where, value)

    def check_one_line(self, where: str, value: object) -> None:
        if isinstance(value, str) and "\n" in value:
            self.add(where, "must be one line")

    def check_path(self, where: str, value: object) -> bool:
        if not _is_text(value):
            self.add(where, "missing or empty path")
            return False
        path = _clean_path(value)
        if path not in self.tracked and path not in self.folders:
            self.add(where, f"\"{value}\" is not a tracked file or folder in facts.json")
            return False
        return True

    def check_values(self, where: str, value: object) -> None:
        if not isinstance(value, str):
            return
        for name, pattern in VALUE_PATTERNS:
            for match in pattern.finditer(value):
                if match.group(0) not in self.allowed:
                    self.add(where, f"contains {name} (\"{match.group(0)}\"); the map shows structure, never values")


def _is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_date(value: str) -> bool:
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", value))


def _clean_path(value: str) -> str:
    return posixpath.normpath(value.strip()).rstrip("/") if value.strip() else value


def _parent_folders(paths: set[str]) -> set[str]:
    folders = set()
    for path in paths:
        parent = posixpath.dirname(path)
        while parent:
            folders.add(parent)
            parent = posixpath.dirname(parent)
    return folders


def lucide_icon_names(lucide_dir: Path) -> set[str]:
    """Return the icon names in an installed lucide-static package (`<dir>/icons/*.svg`)."""
    icons_dir = lucide_dir / "icons"
    if not icons_dir.is_dir():
        raise FileNotFoundError(f"{icons_dir} not found; run `npm ci` in the repo-trailhead folder")
    return {p.stem for p in icons_dir.glob("*.svg")}


def read_allow_list(path: Path) -> set[str]:
    """Return the exact strings allowed by an allow list file; none if the file doesn't exist.

    One entry per line; blank lines and lines starting with `#` are ignored.
    """
    if not path.is_file():
        return set()
    with path.open(encoding="utf-8") as handle:
        lines = [line.strip() for line in handle]
    return {line for line in lines if line and not line.startswith("#")}
