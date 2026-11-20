# M09E: single command after extraction, Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
$Gates = (Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside STEP07_ACTIVE\_GATES' }
$Active = Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Incorrect STEP07_ACTIVE parent' }
$Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
$M09E = $PSScriptRoot
$M09D = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09D_PREPLANT_PREVIEW'
$M09C = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09C_RULE2_READINESS'
$M09B = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09B_FAO_RESEARCH'
$M09A = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09A_CROP_CATALOG_PREVIEW'
$M08 = Join-Path $Gates 'GATE04_IMPLEMENTATION\M08_HF01_REPAIR'
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$Previous = Join-Path $M09D 'GATE04_M09D_WINDOWS_EVIDENCE.json'
$RealPrevious = Join-Path $M09D 'GATE04_M09D_REAL_MODELS_WINDOWS_EVIDENCE.json'
$Installer = Join-Path $M09E 'GATE04_M09E_INSTALL.py'
$Regression = Join-Path $M09E 'GATE04_M09E_VERIFY_WINDOWS.py'
$Smoke = Join-Path $M09E 'GATE04_M09E_SMOKE_REAL_MODELS.py'
$M09DSmoke = Join-Path $M09D 'GATE04_M09D_SMOKE_REAL_MODELS.py'
$M09CSmoke = Join-Path $M09C 'GATE04_M09C_SMOKE_REAL_MODELS.py'
$M09BSmoke = Join-Path $M09B 'GATE04_M09B_SMOKE_REAL_MODELS.py'
$M09ASmoke = Join-Path $M09A 'GATE04_M09A_SMOKE_REAL_MODELS.py'
$M08Smoke = Join-Path $M08 'GATE04_M08_HF01_SMOKE_REAL_MODELS.py'
foreach ($Path in @($Python,$Previous,$RealPrevious,$Installer,$Regression,$Smoke,$M09DSmoke,$M09CSmoke,$M09BSmoke,$M09ASmoke,$M08Smoke)) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Missing required path: $Path" }
}
Write-Host '[1/4] M09E read-only pre-install check'
& $Python $Installer --project $Project --prior-evidence $Previous --real-model-evidence $RealPrevious --dry-run
if ($LASTEXITCODE -ne 0) { throw 'M09E DRY-RUN FAILED (stopped)' }
Write-Host '[2/4] M09E controlled install with backup'
& $Python $Installer --project $Project --prior-evidence $Previous --real-model-evidence $RealPrevious
if ($LASTEXITCODE -ne 0) { throw 'M09E INSTALL FAILED (stopped)' }
Write-Host '[3/4] M09E full Windows regression'
$Evidence = Join-Path $M09E 'GATE04_M09E_WINDOWS_EVIDENCE.json'
& $Python $Regression --project $Project --output $Evidence
if ($LASTEXITCODE -ne 0) { throw 'M09E WINDOWS REGRESSION FAILED (stopped)' }
Write-Host '[4/4] M09E preserved real-model smoke'
$RealEvidence = Join-Path $M09E 'GATE04_M09E_REAL_MODELS_WINDOWS_EVIDENCE.json'
& $Python $Smoke --project $Project --m09d-smoke-script $M09DSmoke --m09c-smoke-script $M09CSmoke --m09b-smoke-script $M09BSmoke --m09a-smoke-script $M09ASmoke --m08-smoke-script $M08Smoke --output $RealEvidence
if ($LASTEXITCODE -ne 0) { throw 'M09E REAL MODELS SMOKE FAILED (stopped)' }
Write-Host 'M09E WINDOWS + REAL MODELS: PASS' -ForegroundColor Green
Write-Host "REGRESSION: $Evidence"
Write-Host "REAL MODELS: $RealEvidence"
