# Run once from STEP07_ACTIVE\_GATES in Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
$Gates = (Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside STEP07_ACTIVE\_GATES' }
$Active = Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Wrong Step07 root' }
$Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
$Kit = $PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'M11C_DECISION_HISTORY') { throw 'Wrong M11C kit directory' }
$E = Join-Path $Gates 'GATE04_IMPLEMENTATION'
$M11B = Join-Path $E 'M11B_SCOPED_IMAGE'
$PriorWin = Join-Path $M11B 'GATE04_M11B_WINDOWS_EVIDENCE.json'
$PriorReal = Join-Path $M11B 'GATE04_M11B_REAL_MODELS_WINDOWS_EVIDENCE.json'
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$Installer = Join-Path $Kit 'GATE04_M11C_INSTALL.py'
$Verify = Join-Path $Kit 'GATE04_M11C_VERIFY_WINDOWS.py'
$Smoke = Join-Path $Kit 'GATE04_M11C_SMOKE_REAL_MODELS.py'
$WinOut = Join-Path $Kit 'GATE04_M11C_WINDOWS_EVIDENCE.json'
$RealOut = Join-Path $Kit 'GATE04_M11C_REAL_MODELS_WINDOWS_EVIDENCE.json'
$PreviousSmoke = Join-Path $M11B 'GATE04_M11B_SMOKE_REAL_MODELS.py'
$M11ASmoke = Join-Path (Join-Path $E 'M11A_SCOPED_JOURNEY') 'GATE04_M11A_SMOKE_REAL_MODELS.py'
$M10ESmoke = Join-Path (Join-Path $E 'M10E_LIFECYCLE_AUDIT') 'GATE04_M10E_SMOKE_REAL_MODELS.py'
$M10DSmoke = Join-Path (Join-Path $E 'M10D_LIFECYCLE_PREVIEW') 'GATE04_M10D_SMOKE_REAL_MODELS.py'
$M10CSmoke = Join-Path (Join-Path $E 'M10C_VIRTUAL_NOOP') 'GATE04_M10C_SMOKE_REAL_MODELS.py'
$M10BSmoke = Join-Path (Join-Path $E 'M10B_NOOP_ACK') 'GATE04_M10B_SMOKE_REAL_MODELS.py'
$M10ASmoke = Join-Path (Join-Path $E 'M10A_SCOPED_HISTORY') 'GATE04_M10A_SMOKE_REAL_MODELS.py'
$M09ESmoke = Join-Path (Join-Path $E 'M09E_COMPARABILITY_PREVIEW') 'GATE04_M09E_SMOKE_REAL_MODELS.py'
$M09DSmoke = Join-Path (Join-Path $E 'M09D_PREPLANT_PREVIEW') 'GATE04_M09D_SMOKE_REAL_MODELS.py'
$M09CSmoke = Join-Path (Join-Path $E 'M09C_RULE2_READINESS') 'GATE04_M09C_SMOKE_REAL_MODELS.py'
$M09BSmoke = Join-Path (Join-Path $E 'M09B_FAO_RESEARCH') 'GATE04_M09B_SMOKE_REAL_MODELS.py'
$M09ASmoke = Join-Path (Join-Path $E 'M09A_CROP_CATALOG_PREVIEW') 'GATE04_M09A_SMOKE_REAL_MODELS.py'
$M08Smoke = Join-Path (Join-Path $E 'M08_HF01_REPAIR') 'GATE04_M08_HF01_SMOKE_REAL_MODELS.py'
foreach ($F in @($Python,$PriorWin,$PriorReal,$Installer,$Verify,$Smoke,$PreviousSmoke,$M11ASmoke,$M10ESmoke,$M10DSmoke,$M10CSmoke,$M10BSmoke,$M10ASmoke,$M09ESmoke,$M09DSmoke,$M09CSmoke,$M09BSmoke,$M09ASmoke,$M08Smoke)) {
    if (-not (Test-Path -LiteralPath $F -PathType Leaf)) { throw "Missing prerequisite: $F" }
}
if ((Test-Path -LiteralPath $WinOut) -or (Test-Path -LiteralPath $RealOut)) {
    throw 'M11C evidence already exists. Do not reinstall.'
}
Write-Host '[1/4] M11C accepted M11B evidence + SHA dry-run'
& $Python $Installer --project $Project --prior-evidence $PriorWin --real-model-evidence $PriorReal --dry-run
if ($LASTEXITCODE -ne 0) { throw 'M11C PRE-INSTALL FAILED. STOP.' }
Write-Host '[2/4] M11C controlled install + rollback backup'
& $Python $Installer --project $Project --prior-evidence $PriorWin --real-model-evidence $PriorReal
if ($LASTEXITCODE -ne 0) { throw 'M11C INSTALL FAILED. STOP.' }
Write-Host '[3/4] M11C complete Step07 Windows regression'
& $Python $Verify --project $Project --output $WinOut
if ($LASTEXITCODE -ne 0) { throw 'M11C WINDOWS REGRESSION FAILED. STOP; do not reinstall.' }
Write-Host '[4/4] M11C temp decision SQLite + preserved M11B models and Rule5'
& $Python $Smoke --project $Project --m11b-smoke-script $PreviousSmoke --m11a-smoke-script $M11ASmoke --m10e-smoke-script $M10ESmoke --m10d-smoke-script $M10DSmoke --m10c-smoke-script $M10CSmoke --m10b-smoke-script $M10BSmoke --m10a-smoke-script $M10ASmoke --m09e-smoke-script $M09ESmoke --m09d-smoke-script $M09DSmoke --m09c-smoke-script $M09CSmoke --m09b-smoke-script $M09BSmoke --m09a-smoke-script $M09ASmoke --m08-smoke-script $M08Smoke --output $RealOut
if ($LASTEXITCODE -ne 0) { throw 'M11C MODELS/DECISION HISTORY SMOKE FAILED. STOP; do not reinstall.' }
Write-Host ''
Write-Host 'M11C WINDOWS + REAL CLIMATE + MOCKED-DISEASE INTEGRATION + DECISION HISTORY: PASS' -ForegroundColor Green
Write-Host "REGRESSION: $WinOut"
Write-Host "MODELS + DECISION HISTORY: $RealOut"
