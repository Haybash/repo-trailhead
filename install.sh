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
#   node_modules/               `npm ci` here, once, for the layout (elkjs) and icons (lucide-static)
# It never overwrites a real folder, or a link it didn't make; it reports them instead.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
CLAUDE_SKILLS="${TRAILHEAD_CLAUDE_SKILLS:-$HOME/.claude/skills}"
COPILOT_SKILLS="${TRAILHEAD_COPILOT_SKILLS:-$HOME/.copilot/skills}"
PACKAGES="elkjs lucide-static"

check=0
case "${1:-}" in
  --check) check=1 ;;
  -h|--help) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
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
link_skills() {  # target folder, label
  echo "$2"
  for skill in "$REPO"/skills/*/; do
    [ -f "$skill/SKILL.md" ] || continue
    name="$(basename "$skill")"; target="$1/$name"; want="$REPO/skills/$name"
    if [ -L "$target" ] && [ "$(readlink "$target")" = "$want" ]; then
      echo "✓ $name"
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
}
link_skills "$CLAUDE_SKILLS" "Claude Code skills ($CLAUDE_SKILLS)"
link_skills "$COPILOT_SKILLS" "Copilot skills ($COPILOT_SKILLS)"

exit "$status"
