# Run once from STEP07_ACTIVE\_GATES (Windows PowerShell 5.1).
$ErrorActionPreference='Stop'
$Gates=(Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside STEP07_ACTIVE\_GATES' }
$Active=Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Wrong Step07 root' }
$Project=Join-Path $Active 'AgriSense_Unified_Integration_V2'
$Kit=$PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'P2B_SIMPLE_SENSOR') { throw 'Unexpected kit folder; use P2B_SIMPLE_SENSOR' }
$Root=Join-Path $Gates 'GATE04_IMPLEMENTATION'
$P1A=Join-Path (Join-Path $Root 'P1A_WEATHER_CONTRACT') 'GATE04_P1A_WINDOWS_EVIDENCE.json'
$P1B=Join-Path (Join-Path $Root 'P1B_LIVE_WEATHER') 'GATE04_P1B_LIVE_WEATHER_WINDOWS_EVIDENCE.json'
$Python=Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$Install=Join-Path $Kit 'GATE04_P2B_INSTALL.py'
$Verify=Join-Path $Kit 'GATE04_P2B_VERIFY_WINDOWS.py'
$Smoke=Join-Path $Kit 'GATE04_P2B_SMOKE_WINDOWS.py'
$Evidence=Join-Path $Kit 'GATE04_P2B_WINDOWS_EVIDENCE.json'
$SmokeEvidence=Join-Path $Kit 'GATE04_P2B_SENSOR_SMOKE_WINDOWS_EVIDENCE.json'
foreach ($f in @($Python,$P1A,$P1B,$Install,$Verify,$Smoke)) {
  if (-not (Test-Path -LiteralPath $f -PathType Leaf)) { throw "Missing prerequisite: $f" }
}
if ((Test-Path -LiteralPath $Evidence) -or (Test-Path -LiteralPath $SmokeEvidence)) { throw 'P2B evidence exists; do not reinstall' }
Write-Host '[1/4] P2B accepted P1A/P1B evidence and 290 source hashes (read-only)'
& $Python $Install --project $Project --p1a-evidence $P1A --p1b-evidence $P1B --dry-run
if ($LASTEXITCODE -ne 0) { throw 'P2B PRE-INSTALL FAILED. STOP.' }
Write-Host '[2/4] P2B one-time protected installation with backup'
& $Python $Install --project $Project --p1a-evidence $P1A --p1b-evidence $P1B
if ($LASTEXITCODE -ne 0) { throw 'P2B INSTALL FAILED. STOP.' }
Write-Host '[3/4] P2B full Windows regression'
& $Python $Verify --project $Project --output $Evidence
if ($LASTEXITCODE -ne 0) { throw 'P2B REGRESSION FAILED. Do not rerun installer.' }
Write-Host '[4/4] P2B sensor-only + M11A scoped HTTP regression'
& $Python $Smoke --project $Project --output $SmokeEvidence
if ($LASTEXITCODE -ne 0) { throw 'P2B SMOKE FAILED. Do not rerun installer.' }
Write-Host 'GATE04 P2B SIMPLE SENSOR SCREEN + WINDOWS: PASS' -ForegroundColor Green
Write-Host "REGRESSION: $Evidence"
Write-Host "HTTP SMOKE: $SmokeEvidence"
