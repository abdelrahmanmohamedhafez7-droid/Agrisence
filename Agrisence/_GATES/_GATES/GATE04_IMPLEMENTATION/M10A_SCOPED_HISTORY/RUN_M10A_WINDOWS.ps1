# M10A: Windows PowerShell 5.1, run ONCE from _GATES after extracting the ZIP.
$ErrorActionPreference = 'Stop'
$Gates = (Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside STEP07_ACTIVE\_GATES' }
$Active = Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Wrong STEP07_ACTIVE parent' }
$Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
$M10A = $PSScriptRoot
$M09E = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09E_COMPARABILITY_PREVIEW'
$M09D = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09D_PREPLANT_PREVIEW'
$M09C = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09C_RULE2_READINESS'
$M09B = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09B_FAO_RESEARCH'
$M09A = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09A_CROP_CATALOG_PREVIEW'
$M08 = Join-Path $Gates 'GATE04_IMPLEMENTATION\M08_HF01_REPAIR'
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$Prior = Join-Path $M09E 'GATE04_M09E_WINDOWS_EVIDENCE.json'
$RealPrior = Join-Path $M09E 'GATE04_M09E_REAL_MODELS_WINDOWS_EVIDENCE.json'
$Installer = Join-Path $M10A 'GATE04_M10A_INSTALL.py'
$Verifier = Join-Path $M10A 'GATE04_M10A_VERIFY_WINDOWS.py'
$Smoke = Join-Path $M10A 'GATE04_M10A_SMOKE_REAL_MODELS.py'
$M09ESmoke = Join-Path $M09E 'GATE04_M09E_SMOKE_REAL_MODELS.py'
$M09DSmoke = Join-Path $M09D 'GATE04_M09D_SMOKE_REAL_MODELS.py'
$M09CSmoke = Join-Path $M09C 'GATE04_M09C_SMOKE_REAL_MODELS.py'
$M09BSmoke = Join-Path $M09B 'GATE04_M09B_SMOKE_REAL_MODELS.py'
$M09ASmoke = Join-Path $M09A 'GATE04_M09A_SMOKE_REAL_MODELS.py'
$M08Smoke = Join-Path $M08 'GATE04_M08_HF01_SMOKE_REAL_MODELS.py'
foreach ($Path in @($Python,$Prior,$RealPrior,$Installer,$Verifier,$Smoke,$M09ESmoke,$M09DSmoke,$M09CSmoke,$M09BSmoke,$M09ASmoke,$M08Smoke)) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Missing required file: $Path" }
}
Write-Host '[1/4] M10A read-only pre-install check'
& $Python $Installer --project $Project --prior-evidence $Prior --real-model-evidence $RealPrior --dry-run
if ($LASTEXITCODE -ne 0) { throw 'M10A PRE-INSTALL FAILED. STOP.' }
Write-Host '[2/4] M10A controlled install + backup'
& $Python $Installer --project $Project --prior-evidence $Prior --real-model-evidence $RealPrior
if ($LASTEXITCODE -ne 0) { throw 'M10A INSTALL FAILED. STOP.' }
Write-Host '[3/4] M10A complete Windows regression'
$Evidence = Join-Path $M10A 'GATE04_M10A_WINDOWS_EVIDENCE.json'
& $Python $Verifier --project $Project --output $Evidence
if ($LASTEXITCODE -ne 0) { throw 'M10A WINDOWS REGRESSION FAILED. STOP; do not reinstall.' }
Write-Host '[4/4] M10A history isolation + preserved real models'
$RealEvidence = Join-Path $M10A 'GATE04_M10A_REAL_MODELS_WINDOWS_EVIDENCE.json'
& $Python $Smoke --project $Project --m09e-smoke-script $M09ESmoke --m09d-smoke-script $M09DSmoke --m09c-smoke-script $M09CSmoke --m09b-smoke-script $M09BSmoke --m09a-smoke-script $M09ASmoke --m08-smoke-script $M08Smoke --output $RealEvidence
if ($LASTEXITCODE -ne 0) { throw 'M10A REAL MODEL/HISTORY SMOKE FAILED. STOP; do not reinstall.' }
Write-Host ''
Write-Host 'M10A WINDOWS + REAL MODELS + HISTORY: PASS' -ForegroundColor Green
Write-Host "REGRESSION: $Evidence"
Write-Host "REAL MODELS/HISTORY: $RealEvidence"
