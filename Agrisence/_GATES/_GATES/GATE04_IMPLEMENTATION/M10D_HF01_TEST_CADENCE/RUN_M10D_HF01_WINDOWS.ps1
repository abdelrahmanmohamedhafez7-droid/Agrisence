# M10D HF01 Windows PowerShell 5.1 - test-only hotfix. Run once, never rerun original M10D.
$ErrorActionPreference = 'Stop'
$Gates = (Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside STEP07_ACTIVE\_GATES' }
$Active = Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Wrong STEP07_ACTIVE directory' }
$Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
$HF = $PSScriptRoot
$M10D = Join-Path $Gates 'GATE04_IMPLEMENTATION\M10D_LIFECYCLE_PREVIEW'
$M10C = Join-Path $Gates 'GATE04_IMPLEMENTATION\M10C_VIRTUAL_NOOP'
$M10B = Join-Path $Gates 'GATE04_IMPLEMENTATION\M10B_NOOP_ACK'
$M10A = Join-Path $Gates 'GATE04_IMPLEMENTATION\M10A_SCOPED_HISTORY'
$M09E = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09E_COMPARABILITY_PREVIEW'
$M09D = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09D_PREPLANT_PREVIEW'
$M09C = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09C_RULE2_READINESS'
$M09B = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09B_FAO_RESEARCH'
$M09A = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09A_CROP_CATALOG_PREVIEW'
$M08 = Join-Path $Gates 'GATE04_IMPLEMENTATION\M08_HF01_REPAIR'
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$Failed = Join-Path $M10D 'GATE04_M10D_WINDOWS_EVIDENCE.json'
$Installer = Join-Path $HF 'GATE04_M10D_HF01_INSTALL.py'
$Verify = Join-Path $HF 'GATE04_M10D_HF01_VERIFY_WINDOWS.py'
$Smoke = Join-Path $M10D 'GATE04_M10D_SMOKE_REAL_MODELS.py'
$M10CSmoke = Join-Path $M10C 'GATE04_M10C_SMOKE_REAL_MODELS.py'
$M10BSmoke = Join-Path $M10B 'GATE04_M10B_SMOKE_REAL_MODELS.py'
$M10ASmoke = Join-Path $M10A 'GATE04_M10A_SMOKE_REAL_MODELS.py'
$M09ESmoke = Join-Path $M09E 'GATE04_M09E_SMOKE_REAL_MODELS.py'
$M09DSmoke = Join-Path $M09D 'GATE04_M09D_SMOKE_REAL_MODELS.py'
$M09CSmoke = Join-Path $M09C 'GATE04_M09C_SMOKE_REAL_MODELS.py'
$M09BSmoke = Join-Path $M09B 'GATE04_M09B_SMOKE_REAL_MODELS.py'
$M09ASmoke = Join-Path $M09A 'GATE04_M09A_SMOKE_REAL_MODELS.py'
$M08Smoke = Join-Path $M08 'GATE04_M08_HF01_SMOKE_REAL_MODELS.py'
$WinOut = Join-Path $HF 'GATE04_M10D_HF01_WINDOWS_EVIDENCE.json'
$RealOut = Join-Path $HF 'GATE04_M10D_HF01_REAL_MODELS_WINDOWS_EVIDENCE.json'
foreach ($Path in @($Python,$Failed,$Installer,$Verify,$Smoke,$M10CSmoke,$M10BSmoke,$M10ASmoke,$M09ESmoke,$M09DSmoke,$M09CSmoke,$M09BSmoke,$M09ASmoke,$M08Smoke)) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Missing prerequisite: $Path" }
}
if ((Test-Path -LiteralPath $WinOut) -or (Test-Path -LiteralPath $RealOut)) {
    throw 'HF01 evidence already exists; DO NOT reinstall or overwrite'
}
Write-Host '[1/4] HF01 verify failed M10D evidence and installed source SHA (read-only)'
& $Python $Installer --project $Project --failed-evidence $Failed --dry-run
if ($LASTEXITCODE -ne 0) { throw 'HF01 preflight failed; STOP' }
Write-Host '[2/4] HF01 install repaired test and manifest; production untouched'
& $Python $Installer --project $Project --failed-evidence $Failed
if ($LASTEXITCODE -ne 0) { throw 'HF01 install failed; STOP' }
Write-Host '[3/4] Full Windows regression with corrected cadence tests'
& $Python $Verify --project $Project --output $WinOut
if ($LASTEXITCODE -ne 0) { throw 'HF01 Windows regression failed. STOP; do not reinstall.' }
Write-Host '[4/4] Original M10D lifecycle and real-model chain (no reinstall)'
& $Python $Smoke --project $Project --m10c-smoke-script $M10CSmoke --m10b-smoke-script $M10BSmoke --m10a-smoke-script $M10ASmoke --m09e-smoke-script $M09ESmoke --m09d-smoke-script $M09DSmoke --m09c-smoke-script $M09CSmoke --m09b-smoke-script $M09BSmoke --m09a-smoke-script $M09ASmoke --m08-smoke-script $M08Smoke --output $RealOut
if ($LASTEXITCODE -ne 0) { throw 'HF01 real models/lifecycle smoke failed. STOP; do not reinstall.' }
Write-Host ''
Write-Host 'M10D HF01 WINDOWS + REAL MODELS + LIFECYCLE: PASS' -ForegroundColor Green
Write-Host "REGRESSION: $WinOut"
Write-Host "REAL MODELS + LIFECYCLE: $RealOut"
