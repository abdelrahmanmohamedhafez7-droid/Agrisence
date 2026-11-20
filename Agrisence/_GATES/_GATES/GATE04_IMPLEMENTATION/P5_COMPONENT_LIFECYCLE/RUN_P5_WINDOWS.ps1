# Gate04 P5, isolated read-only lifecycle acceptance. PowerShell 5.1.
$ErrorActionPreference='Stop'
$Gates=(Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell in STEP07_ACTIVE\_GATES' }
$Active=Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Unexpected Step07 workspace' }
$Project=Join-Path $Active 'AgriSense_Unified_Integration_V2'
$Kit=$PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'P5_COMPONENT_LIFECYCLE') { throw 'Wrong P5 kit folder' }
$Prior=Join-Path $Gates 'GATE04_IMPLEMENTATION\P4A_HF01_TEST_FILENAME_FIX\GATE04_P4A_HF01_SIMULATION_SOFTWARE_LOOP_WINDOWS_EVIDENCE.json'
$Python=Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$Evidence=Join-Path $Kit 'GATE04_P5_COMPONENT_LIFECYCLE_WINDOWS_EVIDENCE.json'
foreach ($p in @($Project,$Prior,$Python)) { if (-not (Test-Path -LiteralPath $p)) { throw "Missing prerequisite: $p" } }
if (Test-Path -LiteralPath $Evidence) { throw 'P5 evidence already exists. Do not re-run or overwrite.' }
& $Python (Join-Path $Kit 'P5_LIFECYCLE_VERIFY.py') --project $Project --p4a-evidence $Prior --output $Evidence
if ($LASTEXITCODE -ne 0) { throw 'P5 COMPONENT LIFECYCLE ACCEPTANCE: FAIL. Send evidence and output. Do not rerun.' }
Write-Host 'GATE04 P5 COMPONENT LIFECYCLE READ-ONLY ACCEPTANCE: PASS' -ForegroundColor Green
Write-Host "EVIDENCE: $Evidence"
