# Run once from STEP07_ACTIVE\_GATES using Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
$Gates = (Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Run from STEP07_ACTIVE\_GATES' }
$Active = Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Wrong Step07 root' }
$Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
$Kit = $PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'P1A_WEATHER_CONTRACT') { throw 'Wrong P1A kit location' }
$Root = Join-Path $Gates 'GATE04_IMPLEMENTATION'
$M11C = Join-Path $Root 'M11C_DECISION_HISTORY'
$M11D = Join-Path $Root 'M11D_REAL_DISEASE_SMOKE'
$M11CWin = Join-Path $M11C 'GATE04_M11C_WINDOWS_EVIDENCE.json'
$M11DReal = Join-Path $M11D 'GATE04_M11D_REAL_DISEASE_WINDOWS_EVIDENCE.json'
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$Install = Join-Path $Kit 'GATE04_P1A_INSTALL.py'
$Verify = Join-Path $Kit 'GATE04_P1A_VERIFY_WINDOWS.py'
$Smoke = Join-Path $Kit 'GATE04_P1A_WEATHER_SMOKE_WINDOWS.py'
$WinOut = Join-Path $Kit 'GATE04_P1A_WINDOWS_EVIDENCE.json'
$SmokeOut = Join-Path $Kit 'GATE04_P1A_WEATHER_SMOKE_WINDOWS_EVIDENCE.json'
foreach ($F in @($Python,$M11CWin,$M11DReal,$Install,$Verify,$Smoke)) {
  if (-not (Test-Path -LiteralPath $F -PathType Leaf)) { throw "Missing prerequisite: $F" }
}
if ((Test-Path -LiteralPath $WinOut) -or (Test-Path -LiteralPath $SmokeOut)) { throw 'P1A evidence exists. Do not reinstall.' }
Write-Host '[1/4] P1A validating M11C/M11D evidence and 289 source SHA256 (read-only)'
& $Python $Install --project $Project --m11c-evidence $M11CWin --m11d-evidence $M11DReal --dry-run
if ($LASTEXITCODE -ne 0) { throw 'P1A PRE-INSTALL FAILED. STOP.' }
Write-Host '[2/4] P1A protected one-time install + SHA256SUMS backup'
& $Python $Install --project $Project --m11c-evidence $M11CWin --m11d-evidence $M11DReal
if ($LASTEXITCODE -ne 0) { throw 'P1A INSTALL FAILED. STOP.' }
Write-Host '[3/4] P1A full Windows regression'
& $Python $Verify --project $Project --output $WinOut
if ($LASTEXITCODE -ne 0) { throw 'P1A REGRESSION FAILED. STOP; do not reinstall.' }
Write-Host '[4/4] P1A six-journey deterministic weather workflow smoke'
& $Python $Smoke --project $Project --output $SmokeOut
if ($LASTEXITCODE -ne 0) { throw 'P1A WEATHER CONTRACT SMOKE FAILED. STOP; do not reinstall.' }
Write-Host 'GATE04 P1A WEATHER GRAPH + CONTRACT + WINDOWS: PASS' -ForegroundColor Green
Write-Host "REGRESSION: $WinOut"
Write-Host "WEATHER CONTRACT: $SmokeOut"
