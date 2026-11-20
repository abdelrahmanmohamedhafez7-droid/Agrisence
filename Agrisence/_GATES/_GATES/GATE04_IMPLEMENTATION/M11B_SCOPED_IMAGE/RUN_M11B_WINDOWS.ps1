# Run exactly once from STEP07_ACTIVE\_GATES using Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
$Gates = (Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside STEP07_ACTIVE\_GATES' }
$Active = Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Wrong STEP07_ACTIVE root' }
$Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
$Kit = $PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'M11B_SCOPED_IMAGE') { throw 'Wrong M11B kit folder' }
$E = Join-Path $Gates 'GATE04_IMPLEMENTATION'
$M11A = Join-Path $E 'M11A_SCOPED_JOURNEY'
$M10E = Join-Path $E 'M10E_LIFECYCLE_AUDIT'
$M10D = Join-Path $E 'M10D_LIFECYCLE_PREVIEW'
$M10C = Join-Path $E 'M10C_VIRTUAL_NOOP'
$M10B = Join-Path $E 'M10B_NOOP_ACK'
$M10A = Join-Path $E 'M10A_SCOPED_HISTORY'
$M09E = Join-Path $E 'M09E_COMPARABILITY_PREVIEW'
$M09D = Join-Path $E 'M09D_PREPLANT_PREVIEW'
$M09C = Join-Path $E 'M09C_RULE2_READINESS'
$M09B = Join-Path $E 'M09B_FAO_RESEARCH'
$M09A = Join-Path $E 'M09A_CROP_CATALOG_PREVIEW'
$M08 = Join-Path $E 'M08_HF01_REPAIR'
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$PriorWin = Join-Path $M11A 'GATE04_M11A_WINDOWS_EVIDENCE.json'
$PriorReal = Join-Path $M11A 'GATE04_M11A_REAL_MODELS_WINDOWS_EVIDENCE.json'
$Installer = Join-Path $Kit 'GATE04_M11B_INSTALL.py'
$Verify = Join-Path $Kit 'GATE04_M11B_VERIFY_WINDOWS.py'
$Smoke = Join-Path $Kit 'GATE04_M11B_SMOKE_REAL_MODELS.py'
$WinOut = Join-Path $Kit 'GATE04_M11B_WINDOWS_EVIDENCE.json'
$RealOut = Join-Path $Kit 'GATE04_M11B_REAL_MODELS_WINDOWS_EVIDENCE.json'
$M11ASmoke = Join-Path $M11A 'GATE04_M11A_SMOKE_REAL_MODELS.py'
$M10ESmoke = Join-Path $M10E 'GATE04_M10E_SMOKE_REAL_MODELS.py'
$M10DSmoke = Join-Path $M10D 'GATE04_M10D_SMOKE_REAL_MODELS.py'
$M10CSmoke = Join-Path $M10C 'GATE04_M10C_SMOKE_REAL_MODELS.py'
$M10BSmoke = Join-Path $M10B 'GATE04_M10B_SMOKE_REAL_MODELS.py'
$M10ASmoke = Join-Path $M10A 'GATE04_M10A_SMOKE_REAL_MODELS.py'
$M09ESmoke = Join-Path $M09E 'GATE04_M09E_SMOKE_REAL_MODELS.py'
$M09DSmoke = Join-Path $M09D 'GATE04_M09D_SMOKE_REAL_MODELS.py'
$M09CSmoke = Join-Path $M09C 'GATE04_M09C_SMOKE_REAL_MODELS.py'
$M09BSmoke = Join-Path $M09B 'GATE04_M09B_SMOKE_REAL_MODELS.py'
$M09ASmoke = Join-Path $M09A 'GATE04_M09A_SMOKE_REAL_MODELS.py'
$M08Smoke = Join-Path $M08 'GATE04_M08_HF01_SMOKE_REAL_MODELS.py'
foreach ($F in @($Python,$PriorWin,$PriorReal,$Installer,$Verify,$Smoke,$M11ASmoke,$M10ESmoke,$M10DSmoke,$M10CSmoke,$M10BSmoke,$M10ASmoke,$M09ESmoke,$M09DSmoke,$M09CSmoke,$M09BSmoke,$M09ASmoke,$M08Smoke)) {
    if (-not (Test-Path -LiteralPath $F -PathType Leaf)) { throw "Missing prerequisite: $F" }
}
if ((Test-Path -LiteralPath $WinOut) -or (Test-Path -LiteralPath $RealOut)) {
    throw 'M11B evidence already exists. Do not repeat the installer.'
}
Write-Host '[1/4] M11B read-only accepted M11A evidence and SHA preflight'
& $Python $Installer --project $Project --prior-evidence $PriorWin --real-model-evidence $PriorReal --dry-run
if ($LASTEXITCODE -ne 0) { throw 'M11B PRE-INSTALL FAILED. STOP.' }
Write-Host '[2/4] M11B protected install and backup'
& $Python $Installer --project $Project --prior-evidence $PriorWin --real-model-evidence $PriorReal
if ($LASTEXITCODE -ne 0) { throw 'M11B INSTALL FAILED. STOP.' }
Write-Host '[3/4] M11B full Windows regression'
& $Python $Verify --project $Project --output $WinOut
if ($LASTEXITCODE -ne 0) { throw 'M11B WINDOWS REGRESSION FAILED. STOP, no reinstall.' }
Write-Host '[4/4] M11B Rule5/image HTTP plus preserved real climate models'
& $Python $Smoke --project $Project --m11a-smoke-script $M11ASmoke --m10e-smoke-script $M10ESmoke --m10d-smoke-script $M10DSmoke --m10c-smoke-script $M10CSmoke --m10b-smoke-script $M10BSmoke --m10a-smoke-script $M10ASmoke --m09e-smoke-script $M09ESmoke --m09d-smoke-script $M09DSmoke --m09c-smoke-script $M09CSmoke --m09b-smoke-script $M09BSmoke --m09a-smoke-script $M09ASmoke --m08-smoke-script $M08Smoke --output $RealOut
if ($LASTEXITCODE -ne 0) { throw 'M11B IMAGE/RULE5 SMOKE FAILED. STOP, no reinstall.' }
Write-Host ''
Write-Host 'M11B WINDOWS + IMAGE RULE5 + PRESERVED CLIMATE: PASS' -ForegroundColor Green
Write-Host "REGRESSION: $WinOut"
Write-Host "MODELS + IMAGE: $RealOut"
