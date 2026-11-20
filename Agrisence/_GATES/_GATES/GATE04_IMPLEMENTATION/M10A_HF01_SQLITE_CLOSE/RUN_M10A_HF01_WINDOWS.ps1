# Run only once. Never re-run the original M10A installer.
$ErrorActionPreference = 'Stop'
$Gates = (Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell in STEP07_ACTIVE\_GATES' }
$Active = Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Wrong project folder' }
$Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
$HF = $PSScriptRoot
$M10A = Join-Path $Gates 'GATE04_IMPLEMENTATION\M10A_SCOPED_HISTORY'
$M09E = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09E_COMPARABILITY_PREVIEW'
$M09D = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09D_PREPLANT_PREVIEW'
$M09C = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09C_RULE2_READINESS'
$M09B = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09B_FAO_RESEARCH'
$M09A = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09A_CROP_CATALOG_PREVIEW'
$M08  = Join-Path $Gates 'GATE04_IMPLEMENTATION\M08_HF01_REPAIR'
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$PrevEvidence = Join-Path $M10A 'GATE04_M10A_WINDOWS_EVIDENCE.json'
$Installer = Join-Path $HF 'GATE04_M10A_HF01_INSTALL.py'
$Verifier = Join-Path $HF 'GATE04_M10A_HF01_VERIFY_WINDOWS.py'
$Smoke = Join-Path $M10A 'GATE04_M10A_SMOKE_REAL_MODELS.py'
$M09ESmoke = Join-Path $M09E 'GATE04_M09E_SMOKE_REAL_MODELS.py'
$M09DSmoke = Join-Path $M09D 'GATE04_M09D_SMOKE_REAL_MODELS.py'
$M09CSmoke = Join-Path $M09C 'GATE04_M09C_SMOKE_REAL_MODELS.py'
$M09BSmoke = Join-Path $M09B 'GATE04_M09B_SMOKE_REAL_MODELS.py'
$M09ASmoke = Join-Path $M09A 'GATE04_M09A_SMOKE_REAL_MODELS.py'
$M08Smoke = Join-Path $M08 'GATE04_M08_HF01_SMOKE_REAL_MODELS.py'
$OutWindows = Join-Path $HF 'GATE04_M10A_HF01_WINDOWS_EVIDENCE.json'
$OutModels = Join-Path $HF 'GATE04_M10A_HF01_REAL_MODELS_WINDOWS_EVIDENCE.json'
foreach($Path in @($Python,$PrevEvidence,$Installer,$Verifier,$Smoke,$M09ESmoke,$M09DSmoke,$M09CSmoke,$M09BSmoke,$M09ASmoke,$M08Smoke)) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Missing: $Path" }
}
if ((Test-Path -LiteralPath $OutWindows) -or (Test-Path -LiteralPath $OutModels)) {
    throw 'HF01 evidence already exists. Do not re-run the installer.'
}
Write-Host '[1/4] HF01 pre-install integrity (read-only)'
& $Python $Installer --project $Project --prior-evidence $PrevEvidence --dry-run
if ($LASTEXITCODE -ne 0) { throw 'HF01 PRE-INSTALL FAILED; STOP' }
Write-Host '[2/4] HF01 controlled patch, backup and hash update'
& $Python $Installer --project $Project --prior-evidence $PrevEvidence
if ($LASTEXITCODE -ne 0) { throw 'HF01 INSTALL FAILED; STOP' }
Write-Host '[3/4] Full Windows regression with closed-handle tests'
& $Python $Verifier --project $Project --output $OutWindows
if ($LASTEXITCODE -ne 0) { throw 'HF01 WINDOWS REGRESSION FAILED; STOP. Do not reinstall.' }
Write-Host '[4/4] Original M10A real-model + SQLite temp history smoke (no reinstall)'
& $Python $Smoke --project $Project --m09e-smoke-script $M09ESmoke --m09d-smoke-script $M09DSmoke --m09c-smoke-script $M09CSmoke --m09b-smoke-script $M09BSmoke --m09a-smoke-script $M09ASmoke --m08-smoke-script $M08Smoke --output $OutModels
if ($LASTEXITCODE -ne 0) { throw 'HF01 REAL MODEL/HISTORY SMOKE FAILED; STOP. Do not reinstall.' }
Write-Host ''
Write-Host 'M10A HF01 WINDOWS + REAL MODELS + SQLITE HISTORY: PASS' -ForegroundColor Green
Write-Host "REGRESSION: $OutWindows"
Write-Host "REAL MODELS AND HISTORY: $OutModels"
