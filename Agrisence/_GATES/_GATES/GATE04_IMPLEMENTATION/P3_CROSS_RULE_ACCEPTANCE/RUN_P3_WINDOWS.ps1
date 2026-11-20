# P3 read-only acceptance. Run once from STEP07_ACTIVE\_GATES in PowerShell 5.1.
$ErrorActionPreference='Stop'
$Gates=(Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell in STEP07_ACTIVE\_GATES' }
$Active=Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Unexpected Step07 root' }
$Project=Join-Path $Active 'AgriSense_Unified_Integration_V2'
$Kit=$PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'P3_CROSS_RULE_ACCEPTANCE') { throw 'Wrong kit folder' }
$Root=Join-Path $Gates 'GATE04_IMPLEMENTATION'
$P2B=Join-Path (Join-Path $Root 'P2B_SIMPLE_SENSOR') 'GATE04_P2B_WINDOWS_EVIDENCE.json'
$P2BHttp=Join-Path (Join-Path $Root 'P2B_SIMPLE_SENSOR') 'GATE04_P2B_SENSOR_SMOKE_WINDOWS_EVIDENCE.json'
$P1B=Join-Path (Join-Path $Root 'P1B_LIVE_WEATHER') 'GATE04_P1B_LIVE_WEATHER_WINDOWS_EVIDENCE.json'
$Python=Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$Evidence=Join-Path $Kit 'GATE04_P3_CROSS_RULE_WINDOWS_EVIDENCE.json'
foreach ($Path in @($Project,$P2B,$P2BHttp,$P1B,$Python)) {
  if (-not (Test-Path -LiteralPath $Path)) { throw "Missing required file/directory: $Path" }
}
if (Test-Path -LiteralPath $Evidence) { throw 'P3 evidence already exists; no need to run again' }
& $Python (Join-Path $Kit 'P3_CROSS_RULE_VERIFY.py') --project $Project --p2b-evidence $P2B --p2b-smoke $P2BHttp --p1b-evidence $P1B --output $Evidence
if ($LASTEXITCODE -ne 0) { throw 'P3 CROSS-RULE ACCEPTANCE FAILED. Send evidence and full output; do not reinstall P2B.' }
Write-Host 'GATE04 P3 READ-ONLY CROSS-RULE: PASS' -ForegroundColor Green
Write-Host "EVIDENCE: $Evidence"
