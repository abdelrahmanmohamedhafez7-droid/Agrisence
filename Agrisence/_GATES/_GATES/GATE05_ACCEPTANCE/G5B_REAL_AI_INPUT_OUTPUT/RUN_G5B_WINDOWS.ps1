$ErrorActionPreference='Stop'
$Gates=(Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell in STEP07_ACTIVE\_GATES' }
$Active=Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Unexpected active folder' }
$Project=Join-Path $Active 'AgriSense_Unified_Integration_V2'
$Kit=$PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'G5B_REAL_AI_INPUT_OUTPUT') { throw 'Unexpected G5B folder name' }
$G5A=Join-Path $Gates 'GATE05_ACCEPTANCE\G5A_10_CASE_INPUT_OUTPUT\OUTPUT\GATE05_G5A_WINDOWS_EVIDENCE.json'
$Python=Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
if(-not(Test-Path -LiteralPath $Project -PathType Container)){throw 'Project missing'}
foreach($p in @($G5A,$Python)){if(-not(Test-Path -LiteralPath $p -PathType Leaf)){throw "Required file missing: $p"}}
$Out=Join-Path $Kit 'OUTPUT'
if(Test-Path -LiteralPath $Out){throw 'G5B OUTPUT already exists; upload existing results and do not rerun.'}
& $Python (Join-Path $Kit 'G5B_RUN_WINDOWS.py') --project $Project --g5a-evidence $G5A --output $Out
if($LASTEXITCODE -ne 0){throw 'G5B reported NEEDS_REVIEW. Upload generated evidence and I/O ZIP. Do NOT rerun.'}
Write-Host 'GATE05 G5B REAL MODEL OUTPUT CAPTURE: PASS' -ForegroundColor Green
Write-Host ('UPLOAD EVIDENCE: '+(Join-Path $Out 'GATE05_G5B_WINDOWS_EVIDENCE.json'))
Write-Host ('UPLOAD I/O ZIP: '+(Join-Path $Out 'AgriSense_Gate05_G5B_REAL_MODELS_INPUT_OUTPUT.zip'))
