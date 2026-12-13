#!/usr/bin/env bash
# Maintainer helper: bump the version, add a changelog entry, commit, tag and push.
#   tools/release.sh 1.1.0 "Added timeline icons; new theme 'ocean'"
set -euo pipefail
cd "$(dirname "$0")/.."
NEW="$1"; NOTE="${2:-}"
[ -n "$NEW" ] || { echo "usage: tools/release.sh <version> \"<what changed>\""; exit 1; }
echo "$NEW" > skills/ppt-maker/VERSION
python3 - "$NEW" "$NOTE" <<'PY'
import json, sys, datetime, pathlib
new, note = sys.argv[1], sys.argv[2]
p = pathlib.Path(".claude-plugin/plugin.json"); d = json.loads(p.read_text()); d["version"] = new
p.write_text(json.dumps(d, indent=2) + "\n")
c = pathlib.Path("CHANGELOG.md"); text = c.read_text()
head, _, rest = text.partition("\n## ")
entry = f"## {new} — {datetime.date.today()}\n\n- {note or 'See commit log.'}\n\n"
c.write_text(head.rstrip() + "\n\n" + entry + ("## " + rest if rest else ""))
PY
git add -A
git commit -m "Release $NEW" -m "$NOTE"
git tag "v$NEW"
git push origin HEAD --tags
echo "Released $NEW. Users get it automatically within a day (or now with: ppt update --force)."
