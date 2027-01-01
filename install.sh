#!/usr/bin/env bash
# Set up repo-trailhead's skills for Claude Code and GitHub Copilot, from any clone location,
# on macOS (bash 3.2, BSD tools) and Linux.
#
#   ./install.sh           link the skills and install the pinned Node packages
#   ./install.sh --check   report anything missing or stale; change nothing (exit 1 if so)
#
# What it sets up:
#   ~/.claude/skills/<skill>    a link per skill in skills/ (Claude Code)
#   ~/.copilot/skills/<skill>   the same links for GitHub Copilot (VS Code agent mode, Copilot CLI)
#   node_modules/               `npm ci` here, once, for the page's icons (lucide-static)
# It never overwrites a real folder, or a link it didn't make; it reports them instead.
# --check also lists links into this repo whose target is gone (say, a renamed skill), and how to
# remove each one. It never removes them itself.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
CLAUDE_SKILLS="${TRAILHEAD_CLAUDE_SKILLS:-$HOME/.claude/skills}"
COPILOT_SKILLS="${TRAILHEAD_COPILOT_SKILLS:-$HOME/.copilot/skills}"
PACKAGES="lucide-static"

check=0
case "${1:-}" in
  --check) check=1 ;;
  -h|--help) sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  "") ;;
  *) echo "unknown option: $1 (try --help)" >&2; exit 2 ;;
esac

status=0
problem() { echo "$1"; status=1; }

# ---- requirements -------------------------------------------------------------------------
echo "requirements"
if command -v python3 >/dev/null 2>&1 && python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
  echo "✓ python3 $(python3 -c 'import platform; print(platform.python_version())')"
else
  problem "! python3 3.10 or newer is needed"
fi
if command -v node >/dev/null 2>&1 && node -e 'process.exit(Number(process.versions.node.split(".")[0]) < 18 ? 1 : 0)'; then
  echo "✓ node $(node --version)"
else
  problem "! node 18 or newer is needed (only for the layout step)"
fi
if command -v git >/dev/null 2>&1; then echo "✓ git"; else problem "! git is needed"; fi

# ---- Node packages ------------------------------------------------------------------------
# Installed when the version in node_modules differs from package-lock.json.
locked() { node -e 'const l = require(process.argv[1]); console.log(l.packages["node_modules/" + process.argv[2]].version)' "$REPO/package-lock.json" "$1"; }
installed() { node -e 'try { console.log(require(process.argv[1]).version) } catch { console.log("none") }' "$REPO/node_modules/$1/package.json"; }

echo "node_modules"
if command -v node >/dev/null 2>&1; then
  stale=""
  for p in $PACKAGES; do
    want="$(locked "$p")"; have="$(installed "$p")"
    if [ "$want" = "$have" ]; then echo "✓ $p $have"; else stale="$stale $p"; fi
  done
  if [ -n "$stale" ]; then
    if [ "$check" = 1 ]; then
      problem "+$stale: missing or not the locked version (run ./install.sh)"
    elif command -v npm >/dev/null 2>&1; then
      (cd "$REPO" && npm ci --ignore-scripts --no-audit --no-fund)
      for p in $stale; do echo "+ $p $(installed "$p") installed"; done
    else
      problem "! npm is needed to install:$stale"
    fi
  fi
fi

# ---- skill links --------------------------------------------------------------------------
# True when path $1 is a dead link that ends up inside this repo. It walks the path one part at a
# time from the link's real folder, following every link on the way, so a relative target, a linked
# folder or ".." can't make a target elsewhere look like ours, or ours look foreign. Parts that are
# missing count by name. It runs in a subshell: its cd and variables don't leak.
dead_repo_link() (
  [ -L "$1" ] && [ ! -e "$1" ] || exit 1
  CDPATH='' cd -P -- "${1%/*}/" 2>/dev/null || exit 1
  at="${PWD%/}"; rest="${1##*/}/"; hops=0
  while [ -n "$rest" ]; do
    part="${rest%%/*}"; rest="${rest#*/}"
    case "$part" in
      ""|.) ;;
      ..) at="${at%/*}" ;;
      *)
        if [ -L "$at/$part" ]; then
          hops=$((hops + 1)); [ "$hops" -le 40 ] || exit 1  # links that go round in a circle
          to="$(readlink -n "$at/$part"; echo x)"; to="${to%x}"  # the x keeps newlines that end it
          case "$to" in /*) at="" ;; esac
          rest="$to/$rest"
        else
          at="$at/$part"
        fi ;;
    esac
  done
  # Compare folders, not text: a disk that ignores letter case has several spellings of one path.
  while [ -n "$at" ]; do
    if [ "$at" -ef "$REPO" ]; then exit 0; fi
    at="${at%/*}"
  done
  exit 1
)

report_dead_links() {  # target folder
  for entry in "$1"/* "$1"/.[!.]* "$1"/..?*; do
    dead_repo_link "$entry" || continue
    # %q quotes odd names, so the printed command is safe to paste.
    problem "$(printf '! %q: dead link into this repo, %q is gone (remove the link with: rm -- %q)' \
      "${entry##*/}" "$(readlink "$entry")" "$entry")"
  done
}

link_skills() {  # target folder, label
  echo "$2"
  for skill in "$REPO"/skills/*/; do
    [ -f "$skill/SKILL.md" ] || continue
    name="$(basename "$skill")"; target="$1/$name"; want="$REPO/skills/$name"
    if [ -L "$target" ] && [ "$(readlink "$target")" = "$want" ]; then
      echo "✓ $name"
    elif [ "$check" = 1 ] && dead_repo_link "$target"; then
      :  # report_dead_links lists it
    elif [ -L "$target" ]; then
      problem "! $name: $target links to $(readlink "$target"), left alone (if that is an old clone, remove it with: rm \"$target\")"
    elif [ -e "$target" ]; then
      problem "! $name: $target is a real folder, left alone"
    elif [ "$check" = 1 ]; then
      problem "+ $name: not linked yet (run ./install.sh)"
    else
      mkdir -p "$1"; ln -s "$want" "$target"; echo "+ $name: linked"
    fi
  done
  if [ "$check" = 1 ]; then report_dead_links "$1"; fi
}
link_skills "$CLAUDE_SKILLS" "Claude Code skills ($CLAUDE_SKILLS)"
link_skills "$COPILOT_SKILLS" "Copilot skills ($COPILOT_SKILLS)"

exit "$status"
