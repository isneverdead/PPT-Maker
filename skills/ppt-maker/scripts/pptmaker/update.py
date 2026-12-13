"""Self-update from GitHub: `git pull` for git installs, zip download otherwise."""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[2]
HOME = Path(os.environ.get("PPT_MAKER_HOME", Path.home() / ".ppt-maker"))
STATE = HOME / "state.json"
CHECK_EVERY = 24 * 3600


def source():
    return json.loads((SKILL_DIR / "source.json").read_text(encoding="utf-8"))


def version(path=SKILL_DIR):
    try:
        return (path / "VERSION").read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return "0.0.0"


def vtuple(v):
    out = []
    for part in v.strip().lstrip("v").split("."):
        num = "".join(ch for ch in part if ch.isdigit())
        out.append(int(num or 0))
    return tuple(out)


def git_root():
    """The ppt-maker clone itself (never some other repo the skill was copied into)."""
    root = SKILL_DIR.parents[1]
    if not (root / ".git").exists() or not shutil.which("git"):
        return None
    url = git(root, "remote", "get-url", "origin").stdout.strip().lower()
    repo_name = source()["repo"].split("/")[-1].lower()
    return root if repo_name in url else None


def git(root, *args, timeout=30):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=timeout)


def _state():
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {}


def _save_state(**kw):
    HOME.mkdir(parents=True, exist_ok=True)
    s = _state()
    s.update(kw)
    STATE.write_text(json.dumps(s))


def changelog_since(old):
    for cand in (SKILL_DIR / "CHANGELOG.md", SKILL_DIR.parents[1] / "CHANGELOG.md"):
        if cand.exists():
            lines, out = cand.read_text(encoding="utf-8").splitlines(), []
            started = False
            for line in lines:
                if line.startswith("## "):
                    if old in line:
                        break
                    started = True
                if started:
                    out.append(line)
            return "\n".join(out[:40]).strip()
    return ""


def update(force=False, quiet=False, check_only=False):
    say = (lambda *a: None) if quiet else print
    if os.environ.get("PPT_MAKER_NO_UPDATE"):
        say("Updates disabled (PPT_MAKER_NO_UPDATE).")
        return 0
    if "/plugins/cache/" in SKILL_DIR.as_posix():
        say("Installed as a Claude Code plugin: update with `/plugin update ppt-maker` (or enable auto-update).")
        return 0
    now = time.time()
    if not force and now - _state().get("last_check", 0) < CHECK_EVERY:
        say(f"ppt-maker {version()} (checked for updates in the last 24h)")
        return 0
    old = version()
    try:
        root = git_root()
        if root:
            rc = _update_git(root, old, check_only, say)
        else:
            rc = _update_zip(old, check_only, say)
    except Exception as e:
        print(f"Update check failed ({type(e).__name__}: {e}); continuing with {old}.")
        return 0
    _save_state(last_check=now)
    return rc


def _report(old, say_always=print):
    new = version()
    say_always(f"UPDATED ppt-maker {old} -> {new}")
    notes = changelog_since(old)
    if notes:
        say_always(notes)
    say_always("Re-read SKILL.md before continuing.")


def _update_git(root, old, check_only, say):
    src = source()
    branch = src.get("branch", "main")
    r = git(root, "fetch", "--quiet", "origin", branch)
    if r.returncode != 0:
        print(f"Update check failed (git fetch: {r.stderr.strip()[:200]}); continuing with {old}.")
        return 0
    behind = int(git(root, "rev-list", "--count", f"HEAD..origin/{branch}").stdout.strip() or 0)
    if behind == 0:
        say(f"ppt-maker {old} is up to date.")
        return 0
    if check_only:
        print(f"Update available: {behind} new commit(s). Run `ppt update --force` to install.")
        return 0
    if git(root, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        print(f"Update available but {root} has local changes; not touching it. "
              "Commit/stash them or reinstall to update.")
        return 0
    r = git(root, "pull", "--ff-only", "--quiet", "origin", branch, timeout=120)
    if r.returncode != 0:
        print(f"Update failed (git pull: {r.stderr.strip()[:200]}); continuing with {old}.")
        return 0
    _report(old)
    return 0


def _update_zip(old, check_only, say):
    src = source()
    repo, branch = src["repo"], src.get("branch", "main")
    sub = src.get("skill_path", "skills/ppt-maker")
    raw = f"https://raw.githubusercontent.com/{repo}/{branch}/{sub}/VERSION"
    with urllib.request.urlopen(raw, timeout=10) as resp:
        latest = resp.read().decode().strip()
    if vtuple(latest) <= vtuple(old):
        say(f"ppt-maker {old} is up to date.")
        return 0
    if check_only:
        print(f"Update available: {old} -> {latest}. Run `ppt update --force` to install.")
        return 0
    url = f"https://codeload.github.com/{repo}/zip/refs/heads/{branch}"
    with urllib.request.urlopen(url, timeout=60) as resp:
        data = resp.read()
    with tempfile.TemporaryDirectory() as tmp:
        zipfile.ZipFile(io.BytesIO(data)).extractall(tmp)
        top = next(Path(tmp).iterdir())
        new_skill = top / sub
        if not (new_skill / "SKILL.md").exists():
            print("Update failed: downloaded archive has no SKILL.md; continuing.")
            return 0
        for child in SKILL_DIR.iterdir():
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
        for child in new_skill.iterdir():
            dest = SKILL_DIR / child.name
            (shutil.copytree if child.is_dir() else shutil.copy2)(child, dest)
        if (top / "CHANGELOG.md").exists():
            shutil.copy2(top / "CHANGELOG.md", SKILL_DIR / "CHANGELOG.md")
    for f in (SKILL_DIR / "scripts").glob("ppt"):
        f.chmod(0o755)
    _report(old)
    return 0
