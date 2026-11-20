$ErrorActionPreference='Stop'
$Gates=(Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell in STEP07_ACTIVE\_GATES' }
$Active=Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Unexpected Step07 folder' }
$Kit=$PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'G5C_FAILURE_INTEGRATION_IO') { throw 'Unexpected G5C folder' }
$Project=Join-Path $Active 'AgriSense_Unified_Integration_V2'
$P6=Join-Path $Gates 'GATE04_IMPLEMENTATION\P6_GATE04_CLOSURE_AUDIT\GATE04_P6_CLOSURE_WINDOWS_EVIDENCE.json'
$G5A=Join-Path $Gates 'GATE05_ACCEPTANCE\G5A_10_CASE_INPUT_OUTPUT\OUTPUT\GATE05_G5A_WINDOWS_EVIDENCE.json'
$G5BDir=Join-Path $Gates 'GATE05_ACCEPTANCE\G5B_REAL_AI_INPUT_OUTPUT\OUTPUT'
$G5B=Join-Path $G5BDir 'GATE05_G5B_WINDOWS_EVIDENCE.json'
$G5BZip=Join-Path $G5BDir 'AgriSense_Gate05_G5B_REAL_MODELS_INPUT_OUTPUT.zip'
$Python=Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
foreach($p in @($P6,$G5A,$G5B,$G5BZip,$Python)){if(-not(Test-Path -LiteralPath $p -PathType Leaf)){throw "Required accepted file missing: $p"}}
if(-not(Test-Path -LiteralPath $Project -PathType Container)){throw 'Step07 project missing'}
$Out=Join-Path $Kit 'OUTPUT'
if(Test-Path -LiteralPath $Out){throw 'G5C OUTPUT already exists. Upload it; do not rerun or overwrite.'}
& $Python (Join-Path $Kit 'G5C_RUN_WINDOWS.py') --project $Project --p6-evidence $P6 --g5a-evidence $G5A --g5b-evidence $G5B --g5b-archive $G5BZip --out $Out
if($LASTEXITCODE -ne 0){throw 'G5C needs review; upload existing OUTPUT evidence and ZIP; do NOT rerun.'}
Write-Host 'GATE05 G5C WINDOWS ACCEPTANCE: PASS' -ForegroundColor Green
Write-Host ('UPLOAD EVIDENCE: '+(Join-Path $Out 'GATE05_G5C_WINDOWS_EVIDENCE.json'))
Write-Host ('UPLOAD I/O ZIP: '+(Join-Path $Out 'AgriSense_Gate05_G5C_FULL_INPUT_OUTPUT.zip'))
