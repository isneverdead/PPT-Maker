#!/usr/bin/env bash
# Remove ppt-maker links from all agents. Add --purge to also delete ~/.ppt-maker.
set -euo pipefail
HOME_DIR="${PPT_MAKER_HOME:-$HOME/.ppt-maker}"
for d in "$HOME/.claude/skills" "$HOME/.codex/skills" "$HOME/.gemini/config/skills" "$HOME/.gemini/skills" "$HOME/.agents/skills"; do
  if [ -L "$d/ppt-maker" ]; then rm "$d/ppt-maker"; echo "removed $d/ppt-maker"; fi
done
if [ "${1:-}" = "--purge" ]; then rm -rf "$HOME_DIR"; echo "deleted $HOME_DIR"; fi
echo "ppt-maker uninstalled."
