# Gate05 G5A: read-only test of the accepted Gate04 P2B source, Windows PowerShell 5.1.
$ErrorActionPreference='Stop'
$Gates=(Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside STEP07_ACTIVE\_GATES' }
$Active=Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Wrong STEP07_ACTIVE root' }
$Project=Join-Path $Active 'AgriSense_Unified_Integration_V2'
$Kit=$PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'G5A_10_CASE_INPUT_OUTPUT') { throw 'Wrong G5A kit directory name' }
$P6=Join-Path $Gates 'GATE04_IMPLEMENTATION\P6_GATE04_CLOSURE_AUDIT\GATE04_P6_CLOSURE_WINDOWS_EVIDENCE.json'
$Python=Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
foreach($p in @($Project,$P6,$Python)) { if(-not(Test-Path -LiteralPath $p -PathType Leaf) -and $p -ne $Project){ throw "Missing precondition $p" } }
if(-not(Test-Path -LiteralPath $Project -PathType Container)){throw 'Missing Step07 project'}
$Out=Join-Path $Kit 'OUTPUT'
if(Test-Path -LiteralPath $Out){throw 'G5A OUTPUT exists: do not rerun or overwrite. Upload existing OUTPUT zip.'}
& $Python (Join-Path $Kit 'G5A_RUN_WINDOWS.py') --project $Project --p6-evidence $P6 --output-dir $Out
if($LASTEXITCODE -ne 0) {throw 'G5A test did not pass; send OUTPUT zip/evidence and PowerShell log without rerunning.'}
Write-Host 'GATE05 G5A REAL HTTP 10 CASE INPUT/OUTPUT: PASS' -ForegroundColor Green
Write-Host ("UPLOAD ZIP: " + (Join-Path $Out 'AgriSense_Gate05_G5A_TEN_CASES_INPUT_OUTPUT.zip'))
