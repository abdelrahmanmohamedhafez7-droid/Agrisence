# P6 Gate04 closure audit: read-only project/source/evidence. PowerShell 5.1.
$ErrorActionPreference='Stop'
$Gates=(Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell in STEP07_ACTIVE\_GATES' }
$Active=Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Unexpected Step07 workspace' }
$Project=Join-Path $Active 'AgriSense_Unified_Integration_V2'
$Kit=$PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'P6_GATE04_CLOSURE_AUDIT') { throw 'Wrong P6 kit folder' }
$Python=Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$Evidence=Join-Path $Kit 'GATE04_P6_CLOSURE_WINDOWS_EVIDENCE.json'
$Report=Join-Path $Kit 'GATE04_P6_CLOSURE_REPORT_AR.md'
foreach ($p in @($Project,$Python)) {
  if (-not (Test-Path -LiteralPath $p)) { throw "Missing required prerequisite: $p" }
}
if ((Test-Path -LiteralPath $Evidence) -or (Test-Path -LiteralPath $Report)) {
  throw 'P6 output exists: do not rerun or overwrite. Send existing evidence.'
}
& $Python (Join-Path $Kit 'P6_CLOSURE_VERIFY.py') --project $Project --gates $Gates --output-json $Evidence --output-md $Report
if ($LASTEXITCODE -ne 0) {
  throw 'P6 FORMAL CLOSURE BLOCKED. Send full PowerShell output; do not reinstall previous patches.'
}
Write-Host 'P6 ACCEPTED WITH OPEN LIMITATIONS (NOT FULL GATE04 COMPLETE)' -ForegroundColor Yellow
Write-Host "EVIDENCE: $Evidence"
Write-Host "REPORT: $Report"
