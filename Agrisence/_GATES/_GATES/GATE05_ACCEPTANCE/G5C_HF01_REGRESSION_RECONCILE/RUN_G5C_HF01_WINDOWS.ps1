$ErrorActionPreference = 'Stop'
$Gates = (Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside STEP07_ACTIVE\_GATES' }
$Active = Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Unexpected project workspace' }
$Kit = $PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'G5C_HF01_REGRESSION_RECONCILE') { throw 'Unexpected HF01 folder' }
$Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
$P5 = Join-Path $Gates 'GATE04_IMPLEMENTATION\P5_COMPONENT_LIFECYCLE\GATE04_P5_COMPONENT_LIFECYCLE_WINDOWS_EVIDENCE.json'
$G5COutput = Join-Path $Gates 'GATE05_ACCEPTANCE\G5C_FAILURE_INTEGRATION_IO\OUTPUT'
$G5C = Join-Path $G5COutput 'GATE05_G5C_WINDOWS_EVIDENCE.json'
$G5CZip = Join-Path $G5COutput 'AgriSense_Gate05_G5C_FULL_INPUT_OUTPUT.zip'
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
foreach ($p in @($Project,$P5,$G5C,$G5CZip,$Python)) {
    if (-not (Test-Path -LiteralPath $p)) { throw "Required existing reference missing: $p" }
}
$Output = Join-Path $Kit 'OUTPUT'
if (Test-Path -LiteralPath $Output) { throw 'HF01 OUTPUT already exists; do not rerun or overwrite.' }
& $Python (Join-Path $Kit 'G5C_HF01_VERIFY.py') --project $Project --p5-evidence $P5 --g5c-evidence $G5C --g5c-archive $G5CZip --output $Output
if ($LASTEXITCODE -ne 0) { throw 'HF01 needs review. Upload original HF01 OUTPUT, do not rerun.' }
Write-Host 'GATE05 G5C HF01 RECONCILIATION: PASS' -ForegroundColor Green
Write-Host ('UPLOAD EVIDENCE: ' + (Join-Path $Output 'G5C_HF01_WINDOWS_EVIDENCE.json'))
Write-Host ('UPLOAD REPORT: ' + (Join-Path $Output 'G5C_HF01_REPORT_AR.md'))
