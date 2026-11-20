# P4A HF01: correct ONLY a test filename literal in memory; no installer.
$ErrorActionPreference = 'Stop'
$Gates = (Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside STEP07_ACTIVE\_GATES first' }
$Active = Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Wrong Step07 root' }
$Kit = $PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'P4A_HF01_TEST_FILENAME_FIX') { throw 'Wrong HF01 folder' }
$Original = Join-Path $Gates 'GATE04_IMPLEMENTATION\P4A_SIMULATION_SOFTWARE_LOOP'
$Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
$P3 = Join-Path $Gates 'GATE04_IMPLEMENTATION\P3_CROSS_RULE_ACCEPTANCE\GATE04_P3_CROSS_RULE_WINDOWS_EVIDENCE.json'
$OldEvidence = Join-Path $Original 'GATE04_P4A_SIMULATION_SOFTWARE_LOOP_WINDOWS_EVIDENCE.json'
$NewEvidence = Join-Path $Kit 'GATE04_P4A_HF01_SIMULATION_SOFTWARE_LOOP_WINDOWS_EVIDENCE.json'
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
foreach ($p in @($Original,$Project,$P3,$OldEvidence,$Python)) {
  if (-not (Test-Path -LiteralPath $p)) { throw "Missing prerequisite: $p" }
}
if (Test-Path -LiteralPath $NewEvidence) { throw 'HF01 evidence already exists; do NOT rerun' }
& $Python (Join-Path $Kit 'P4A_HF01_RUNNER.py') --original-kit $Original --project $Project --p3-evidence $P3 --original-evidence $OldEvidence --output $NewEvidence
if ($LASTEXITCODE -ne 0) { throw 'P4A HF01 FAILED. Upload HF01 evidence if generated and the PowerShell output. Do NOT rerun.' }
Write-Host 'GATE04 P4A HF01 VERIFIED: PASS' -ForegroundColor Green
Write-Host "HF01 EVIDENCE: $NewEvidence"
