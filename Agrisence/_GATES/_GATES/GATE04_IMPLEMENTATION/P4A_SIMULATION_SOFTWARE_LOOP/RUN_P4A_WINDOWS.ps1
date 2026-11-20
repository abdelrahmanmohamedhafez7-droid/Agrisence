# Read-only P4A. Run one time from STEP07_ACTIVE\_GATES in PowerShell 5.1.
$ErrorActionPreference='Stop'
$Gates=(Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell in STEP07_ACTIVE\_GATES' }
$Active=Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Wrong Step07 root' }
$Project=Join-Path $Active 'AgriSense_Unified_Integration_V2'
$Kit=$PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'P4A_SIMULATION_SOFTWARE_LOOP') { throw 'Wrong P4A kit folder' }
$P3=Join-Path (Join-Path $Gates 'GATE04_IMPLEMENTATION\P3_CROSS_RULE_ACCEPTANCE') 'GATE04_P3_CROSS_RULE_WINDOWS_EVIDENCE.json'
$Python=Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$Evidence=Join-Path $Kit 'GATE04_P4A_SIMULATION_SOFTWARE_LOOP_WINDOWS_EVIDENCE.json'
foreach ($p in @($Project,$P3,$Python)) {
  if (-not (Test-Path -LiteralPath $p)) { throw "Missing prerequisite: $p" }
}
if (Test-Path -LiteralPath $Evidence) { throw 'P4A evidence exists; do not rerun' }
& $Python (Join-Path $Kit 'P4A_SOFTWARE_LOOP_VERIFY.py') --project $Project --p3-evidence $P3 --output $Evidence
if ($LASTEXITCODE -ne 0) { throw 'P4A SOFTWARE LOOP FAILED. Send evidence and PowerShell output; do not reinstall anything.' }
Write-Host 'GATE04 P4A READ-ONLY SIMULATION SOFTWARE LOOP: PASS' -ForegroundColor Green
Write-Host "EVIDENCE: $Evidence"
