# ppt-maker launcher (Windows PowerShell). Creates %USERPROFILE%\.ppt-maker\.venv on
# first run, reinstalls dependencies when requirements.txt changes, then runs ppt.py.
$ErrorActionPreference = "Stop"
$Dir = Split-Path -Parent (Get-Item $MyInvocation.MyCommand.Path).FullName
$HomeDir = if ($env:PPT_MAKER_HOME) { $env:PPT_MAKER_HOME } else { Join-Path $HOME ".ppt-maker" }
$Venv = Join-Path $HomeDir ".venv"
$Py = Join-Path $Venv "Scripts\python.exe"
$Req = Join-Path $Dir "requirements.txt"
$Stamp = Join-Path $Venv ".requirements.sha"

function Find-Python {
  foreach ($c in @("py -3", "python", "python3")) {
    $parts = $c.Split(" ")
    try {
      & $parts[0] $parts[1..9] -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" 2>$null
      if ($LASTEXITCODE -eq 0) { return $parts }
    } catch {}
  }
  return $null
}

if (-not (Test-Path $Py)) {
  $base = Find-Python
  if (-not $base) { Write-Error "Python 3.9+ is required. Install it: winget install Python.Python.3.12"; exit 1 }
  Write-Host "ppt-maker: first run, creating Python environment in $Venv ..."
  New-Item -ItemType Directory -Force -Path $HomeDir | Out-Null
  & $base[0] $base[1..9] -m venv $Venv
}

$hash = (Get-FileHash $Req -Algorithm SHA1).Hash
if (-not (Test-Path $Stamp) -or ((Get-Content $Stamp -Raw).Trim() -ne $hash)) {
  Write-Host "ppt-maker: installing dependencies ..."
  & $Py -m pip install --quiet --disable-pip-version-check --upgrade pip | Out-Null
  & $Py -m pip install --quiet --disable-pip-version-check -r $Req
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  Set-Content -Path $Stamp -Value $hash
}

& $Py (Join-Path $Dir "ppt.py") @args
exit $LASTEXITCODE
