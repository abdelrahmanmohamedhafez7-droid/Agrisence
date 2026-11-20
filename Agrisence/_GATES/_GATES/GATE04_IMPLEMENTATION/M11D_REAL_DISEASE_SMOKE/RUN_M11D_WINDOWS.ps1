# Read-only M11D acceptance diagnostic. Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
$env:PYTHONDONTWRITEBYTECODE = '1'
$Gates = (Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside STEP07_ACTIVE\_GATES' }
$Active = Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Wrong Step07 root' }
$Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
$Kit = $PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'M11D_REAL_DISEASE_SMOKE') { throw 'Wrong M11D kit directory' }
$Prior = Join-Path $Gates 'GATE04_IMPLEMENTATION\M11C_DECISION_HISTORY'
$PreviousWindows = Join-Path $Prior 'GATE04_M11C_WINDOWS_EVIDENCE.json'
$PreviousModels = Join-Path $Prior 'GATE04_M11C_REAL_MODELS_WINDOWS_EVIDENCE.json'
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$Diagnostic = Join-Path $Kit 'GATE04_M11D_VERIFY_DISEASE_WEIGHTS.py'
$KitCheck = Join-Path $Kit 'GATE04_M11D_VERIFY_KIT.py'
$Output = Join-Path $Kit 'GATE04_M11D_REAL_DISEASE_WINDOWS_EVIDENCE.json'
foreach ($F in @($Python,$PreviousWindows,$PreviousModels,$Diagnostic,$KitCheck)) {
    if (-not (Test-Path -LiteralPath $F -PathType Leaf)) { throw "Missing prerequisite: $F" }
}
if (Test-Path -LiteralPath $Output) { throw 'M11D evidence already exists; do not overwrite' }
Write-Host '[1/3] Checking downloaded kit SHA256 (read-only)'
& $Python $KitCheck
if ($LASTEXITCODE -ne 0) { throw 'M11D kit integrity failure. STOP.' }
Write-Host '[2/3] Checking M11C accepted evidence and project SHA256 (read-only)'
Write-Host '[3/3] Testing installed disease weights and Rule5 via local HTTP TestClient'
& $Python $Diagnostic --project $Project --prior-windows $PreviousWindows --prior-real $PreviousModels --output $Output
if ($LASTEXITCODE -ne 0) { throw 'M11D REAL DISEASE SMOKE NOT ACCEPTED. No source was installed; inspect evidence.' }
Write-Host 'M11D REAL DISEASE WEIGHTS + RULE5: PASS (not diagnostic accuracy validation)' -ForegroundColor Green
Write-Host "EVIDENCE: $Output"
