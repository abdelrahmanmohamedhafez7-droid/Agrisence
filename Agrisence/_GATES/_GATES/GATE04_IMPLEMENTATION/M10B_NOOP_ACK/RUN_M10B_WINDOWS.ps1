# M10B: run ONCE from STEP07_ACTIVE\_GATES, PowerShell 5.1.
# Never re-run the original M10A / HF01 installers.
$ErrorActionPreference = 'Stop'
$Gates = (Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell in STEP07_ACTIVE\_GATES' }
$Active = Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Wrong STEP07_ACTIVE folder' }
$Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
$M10B = $PSScriptRoot
$M10AFix = Join-Path $Gates 'GATE04_IMPLEMENTATION\M10A_HF01_SQLITE_CLOSE'
$M10A = Join-Path $Gates 'GATE04_IMPLEMENTATION\M10A_SCOPED_HISTORY'
$M09E = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09E_COMPARABILITY_PREVIEW'
$M09D = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09D_PREPLANT_PREVIEW'
$M09C = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09C_RULE2_READINESS'
$M09B = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09B_FAO_RESEARCH'
$M09A = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09A_CROP_CATALOG_PREVIEW'
$M08 = Join-Path $Gates 'GATE04_IMPLEMENTATION\M08_HF01_REPAIR'
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$WinPrior = Join-Path $M10AFix 'GATE04_M10A_HF01_WINDOWS_EVIDENCE.json'
$RealPrior = Join-Path $M10AFix 'GATE04_M10A_HF01_REAL_MODELS_WINDOWS_EVIDENCE.json'
$Installer = Join-Path $M10B 'GATE04_M10B_INSTALL.py'
$Verifier = Join-Path $M10B 'GATE04_M10B_VERIFY_WINDOWS.py'
$Smoke = Join-Path $M10B 'GATE04_M10B_SMOKE_REAL_MODELS.py'
$PrevSmoke = Join-Path $M10A 'GATE04_M10A_SMOKE_REAL_MODELS.py'
$M09ESmoke = Join-Path $M09E 'GATE04_M09E_SMOKE_REAL_MODELS.py'
$M09DSmoke = Join-Path $M09D 'GATE04_M09D_SMOKE_REAL_MODELS.py'
$M09CSmoke = Join-Path $M09C 'GATE04_M09C_SMOKE_REAL_MODELS.py'
$M09BSmoke = Join-Path $M09B 'GATE04_M09B_SMOKE_REAL_MODELS.py'
$M09ASmoke = Join-Path $M09A 'GATE04_M09A_SMOKE_REAL_MODELS.py'
$M08Smoke = Join-Path $M08 'GATE04_M08_HF01_SMOKE_REAL_MODELS.py'
$WinOut = Join-Path $M10B 'GATE04_M10B_WINDOWS_EVIDENCE.json'
$RealOut = Join-Path $M10B 'GATE04_M10B_REAL_MODELS_WINDOWS_EVIDENCE.json'
foreach($Path in @($Python,$WinPrior,$RealPrior,$Installer,$Verifier,$Smoke,$PrevSmoke,$M09ESmoke,$M09DSmoke,$M09CSmoke,$M09BSmoke,$M09ASmoke,$M08Smoke)) {
    if(-not(Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Missing file: $Path" }
}
if ((Test-Path -LiteralPath $WinOut) -or (Test-Path -LiteralPath $RealOut)) {
    throw 'M10B evidence already exists. Do not re-run installer.'
}
Write-Host '[1/4] M10B read-only pre-install SHA and evidence validation'
& $Python $Installer --project $Project --prior-evidence $WinPrior --real-model-evidence $RealPrior --dry-run
if($LASTEXITCODE -ne 0) { throw 'M10B PRE-INSTALL FAILED. STOP.' }
Write-Host '[2/4] M10B controlled install with backup'
& $Python $Installer --project $Project --prior-evidence $WinPrior --real-model-evidence $RealPrior
if($LASTEXITCODE -ne 0) { throw 'M10B INSTALL FAILED. STOP.' }
Write-Host '[3/4] M10B complete Windows regression'
& $Python $Verifier --project $Project --output $WinOut
if($LASTEXITCODE -ne 0) { throw 'M10B REGRESSION FAILED. STOP; do not reinstall.' }
Write-Host '[4/4] M10B no-op ACK plus preserved cucumber/tomato and M10A history smoke'
& $Python $Smoke --project $Project --m10a-smoke-script $PrevSmoke --m09e-smoke-script $M09ESmoke --m09d-smoke-script $M09DSmoke --m09c-smoke-script $M09CSmoke --m09b-smoke-script $M09BSmoke --m09a-smoke-script $M09ASmoke --m08-smoke-script $M08Smoke --output $RealOut
if($LASTEXITCODE -ne 0) { throw 'M10B MODEL/ACK SMOKE FAILED. STOP; do not reinstall.' }
Write-Host ''
Write-Host 'M10B WINDOWS + MODELS + NOOP ACK: PASS' -ForegroundColor Green
Write-Host "REGRESSION: $WinOut"
Write-Host "REAL MODELS AND ACK: $RealOut"
