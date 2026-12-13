# ppt-maker installer for Windows (PowerShell).
#
#   irm https://ppt.stepphanie.com/install.ps1 | iex
#
# Clones the repo to %USERPROFILE%\.ppt-maker (one copy), then links the skill
# (directory junction, no admin needed) into every AI agent found.
param(
  [string]$Only = "",
  [string]$Project = "",
  [switch]$NoSetup
)
$ErrorActionPreference = "Stop"
$RepoUrl = if ($env:PPT_MAKER_REPO) { $env:PPT_MAKER_REPO } else { "https://github.com/isneverdead/PPT-Maker.git" }
$Branch = if ($env:PPT_MAKER_BRANCH) { $env:PPT_MAKER_BRANCH } else { "main" }
$HomeDir = if ($env:PPT_MAKER_HOME) { $env:PPT_MAKER_HOME } else { Join-Path $HOME ".ppt-maker" }
$SkillName = "ppt-maker"

if (Test-Path (Join-Path $HomeDir ".git")) {
  Write-Host "Updating $HomeDir"
  git -C $HomeDir pull --ff-only --quiet origin $Branch
} elseif (Get-Command git -ErrorAction SilentlyContinue) {
  Write-Host "Cloning $RepoUrl -> $HomeDir"
  git clone --quiet --branch $Branch $RepoUrl $HomeDir
} else {
  Write-Host "git not found; downloading zip"
  $slug = $RepoUrl -replace "https://github.com/", "" -replace "\.git$", ""
  $tmp = Join-Path $env:TEMP ("pptmaker-" + [guid]::NewGuid())
  New-Item -ItemType Directory $tmp | Out-Null
  Invoke-WebRequest "https://codeload.github.com/$slug/zip/refs/heads/$Branch" -OutFile "$tmp\r.zip"
  Expand-Archive "$tmp\r.zip" $tmp
  New-Item -ItemType Directory -Force $HomeDir | Out-Null
  $top = (Get-ChildItem $tmp -Directory | Select-Object -First 1).FullName
  Copy-Item -Recurse -Force "$top\*" $HomeDir
  Remove-Item -Recurse -Force $tmp
}

$Src = Join-Path $HomeDir "skills\$SkillName"
if (-not (Test-Path (Join-Path $Src "SKILL.md"))) { throw "SKILL.md missing in $Src" }

function Link-Skill($dir) {
  New-Item -ItemType Directory -Force $dir | Out-Null
  $dest = Join-Path $dir $SkillName
  if (Test-Path $dest) {
    $item = Get-Item $dest -Force
    if ($item.LinkType) { $item.Delete() }
    else { Rename-Item $dest "$dest.backup-$(Get-Date -Format yyyyMMddHHmmss)"; Write-Host "  (old copy backed up)" }
  }
  New-Item -ItemType Junction -Path $dest -Target $Src | Out-Null
  Write-Host "  linked -> $dest"
}

$targets = @(
  @{ n = "claude";      home = "$HOME\.claude";              dir = "$HOME\.claude\skills" },
  @{ n = "codex";       home = "$HOME\.codex";               dir = "$HOME\.codex\skills" },
  @{ n = "antigravity"; home = "$HOME\.gemini\antigravity";  dir = "$HOME\.gemini\config\skills" },
  @{ n = "gemini";      home = "$HOME\.gemini";              dir = "$HOME\.gemini\skills" },
  @{ n = "agents";      home = "$HOME\.agents";              dir = "$HOME\.agents\skills" }
)
$onlyList = if ($Only) { $Only.Split(",") } else { @() }
$linked = 0
foreach ($t in $targets) {
  if ($onlyList.Count -gt 0) { if ($onlyList -notcontains $t.n) { continue } }
  elseif (-not (Test-Path $t.home)) { continue }
  if ($t.n -eq "gemini" -and $onlyList.Count -eq 0 -and -not (Get-Command gemini -ErrorAction SilentlyContinue)) { continue }
  Write-Host $t.n; Link-Skill $t.dir; $linked++
}
if ($Project) { Link-Skill "$Project\.claude\skills"; Link-Skill "$Project\.agents\skills"; $linked += 2 }
if ($linked -eq 0) { Link-Skill "$HOME\.claude\skills"; Link-Skill "$HOME\.agents\skills" }

if (-not $NoSetup) {
  Write-Host "Setting up Python environment (first time takes ~1 minute)"
  powershell -ExecutionPolicy Bypass -File (Join-Path $Src "scripts\ppt.ps1") doctor
}
Write-Host "Done. ppt-maker $(Get-Content (Join-Path $Src 'VERSION')) installed. Restart your agent, then ask: 'buatkan PPT dari file ini'."
