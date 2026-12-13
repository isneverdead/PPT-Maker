#!/usr/bin/env bash
# ppt-maker installer for macOS / Linux.
#
#   curl -fsSL https://ppt.stepphanie.com/install.sh | bash
#
# Clones the repo to ~/.ppt-maker (one copy), then links the skill into every AI
# agent found on this machine. Updating that one copy updates all agents.
#
# Options:
#   --only claude,codex,antigravity,gemini,agents   link only these
#   --project DIR    also link into a project (DIR/.claude/skills, DIR/.agents/skills)
#   --no-setup       skip creating the Python environment now
set -euo pipefail

REPO_URL="${PPT_MAKER_REPO:-https://github.com/isneverdead/PPT-Maker.git}"
BRANCH="${PPT_MAKER_BRANCH:-main}"
HOME_DIR="${PPT_MAKER_HOME:-$HOME/.ppt-maker}"
SKILL_NAME="ppt-maker"
ONLY=""; PROJECT=""; SETUP=1

while [ $# -gt 0 ]; do
  case "$1" in
    --only) ONLY="$2"; shift 2 ;;
    --project) PROJECT="$2"; shift 2 ;;
    --no-setup) SETUP=0; shift ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 1 ;;
  esac
done

say() { printf '\033[1m%s\033[0m\n' "$*"; }

# 1. get / refresh the single copy ------------------------------------------
if [ -d "$HOME_DIR/.git" ]; then
  say "Updating $HOME_DIR"
  git -C "$HOME_DIR" pull --ff-only --quiet origin "$BRANCH" || echo "  (could not pull; keeping current version)"
elif command -v git >/dev/null 2>&1; then
  say "Cloning $REPO_URL -> $HOME_DIR"
  if [ -d "$HOME_DIR" ]; then
    tmp="$(mktemp -d)"; git clone --quiet --branch "$BRANCH" "$REPO_URL" "$tmp/repo"
    cp -R "$tmp/repo/." "$HOME_DIR/"; rm -rf "$tmp"
  else
    git clone --quiet --branch "$BRANCH" "$REPO_URL" "$HOME_DIR"
  fi
else
  say "git not found; downloading zip -> $HOME_DIR"
  slug="$(echo "$REPO_URL" | sed -E 's#(https://github.com/|\.git$)##g')"
  tmp="$(mktemp -d)"
  curl -fsSL "https://codeload.github.com/$slug/zip/refs/heads/$BRANCH" -o "$tmp/r.zip"
  unzip -q "$tmp/r.zip" -d "$tmp"
  mkdir -p "$HOME_DIR"; cp -R "$tmp"/*-"$BRANCH"/. "$HOME_DIR/"; rm -rf "$tmp"
fi

SRC="$HOME_DIR/skills/$SKILL_NAME"
chmod +x "$SRC/scripts/ppt"
[ -f "$SRC/SKILL.md" ] || { echo "ERROR: $SRC/SKILL.md missing" >&2; exit 1; }

# 2. link into each agent ----------------------------------------------------
# name | agent home (must exist) | skills folder
TARGETS="claude|$HOME/.claude|$HOME/.claude/skills
codex|$HOME/.codex|$HOME/.codex/skills
antigravity|$HOME/.gemini/antigravity|$HOME/.gemini/config/skills
gemini|$HOME/.gemini|$HOME/.gemini/skills
agents|$HOME/.agents|$HOME/.agents/skills"

link() {  # $1 = skills folder
  local dir="$1" dest="$1/$SKILL_NAME"
  mkdir -p "$dir"
  if [ -L "$dest" ]; then rm "$dest"
  elif [ -e "$dest" ]; then mv "$dest" "$dest.backup-$(date +%Y%m%d%H%M%S)"; echo "  (old copy backed up)"
  fi
  ln -s "$SRC" "$dest"
  echo "  linked -> $dest"
}

LINKED=0
while IFS='|' read -r name agent_home skills_dir; do
  if [ -n "$ONLY" ]; then
    case ",$ONLY," in *",$name,"*) ;; *) continue ;; esac
  elif [ ! -d "$agent_home" ]; then
    continue
  fi
  # Gemini CLI and Antigravity share ~/.gemini: link gemini only if asked or the CLI is installed
  if [ "$name" = "gemini" ] && [ -z "$ONLY" ] && ! command -v gemini >/dev/null 2>&1; then continue; fi
  say "$name"; link "$skills_dir"; LINKED=$((LINKED + 1))
done <<EOF
$TARGETS
EOF

if [ -n "$PROJECT" ]; then
  say "project $PROJECT"
  link "$PROJECT/.claude/skills"
  link "$PROJECT/.agents/skills"
  LINKED=$((LINKED + 2))
fi

if [ "$LINKED" -eq 0 ]; then
  say "No agent folder found. Linking into ~/.claude/skills and ~/.agents/skills."
  link "$HOME/.claude/skills"; link "$HOME/.agents/skills"
fi

# 3. python environment + check ----------------------------------------------
if [ "$SETUP" -eq 1 ]; then
  say "Setting up Python environment (first time takes ~1 minute)"
  "$SRC/scripts/ppt" doctor
fi

say "Done. ppt-maker $(cat "$SRC/VERSION") installed."
echo "Restart your agent (or open a new chat), then ask: \"buatkan PPT dari file ini\"."
echo "Updates install themselves (checked once a day when the skill runs)."
