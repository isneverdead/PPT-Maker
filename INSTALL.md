# Installing ppt-maker (instructions for AI agents)

You are an AI coding agent (Claude Code, Codex, Antigravity, Gemini CLI, Cursor, …)
and the user asked you to install this skill. Do the following, then report back.

1. Detect the OS.
2. Run the installer. It clones this repo to `~/.ppt-maker` and links the skill
   into every agent it finds (`~/.claude/skills`, `~/.codex/skills`,
   `~/.gemini/config/skills` for Antigravity, `~/.gemini/skills` for Gemini CLI,
   `~/.agents/skills`). Existing folders named `ppt-maker` are backed up, not deleted.
   - macOS / Linux:
     ```bash
     curl -fsSL https://ppt.stepphanie.com/install.sh | bash
     ```
   - Windows (PowerShell):
     ```powershell
     irm https://ppt.stepphanie.com/install.ps1 | iex
     ```
   - If the user wants it only for the current project, add `--project "$(pwd)"`
     (bash) and say where it was linked.
3. The installer ends by running `ppt doctor`. Read its output. Tell the user which
   optional tools are missing and what each unlocks — do not install them without asking:
   - LibreOffice → visual preview of slides and PDF export
   - ffmpeg → video and audio input
   - yt-dlp → YouTube / video links
   - faster-whisper (`~/.ppt-maker/skills/ppt-maker/scripts/ppt setup --with-transcribe`) → transcripts of speech
4. Tell the user to restart the agent or open a new chat so the skill is loaded,
   and that they can then say e.g. "buatkan PPT dari file ini" with any file attached.
5. Updates: none needed. The skill checks GitHub once a day when it runs and pulls new
   versions itself. To force it: `~/.ppt-maker/skills/ppt-maker/scripts/ppt update --force`.

Uninstall: `bash ~/.ppt-maker/uninstall.sh` (add `--purge` to delete `~/.ppt-maker`).
