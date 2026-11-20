# AgriSense — Gate04 M09B: Source-backed FAO Crop Requirements (research only)

**Prerequisite:** Gate04 M09A Windows evidence PASS with `524 passed` and preserved real-model smoke for cucumber and tomato PASS.

**Strict safety:** Step06 baseline is immutable. This package only modifies `api/catalog_v2.py`, adds the research data/service/test files, and updates `SHA256SUMS.txt`. It does not enable candidate crops for Rule2 and does not alter hardware, climate models, disease models, or Rule4. The research API reuses M09A's environment flag (default OFF) and loopback-only access policy.

## 1 — Download and extract

Download `AgriSense_STEP07_GATE04_M09B_FAO_RESEARCH_PATCH.zip` into your existing `STEP07_ACTIVE\_GATES` folder. Close any running API first. Open that folder in File Explorer, type `powershell` in the address bar, and press Enter (Windows PowerShell 5.1).

```powershell
$ErrorActionPreference = 'Stop'
$Gates = (Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside _GATES' }
$Zip = Join-Path $Gates 'AgriSense_STEP07_GATE04_M09B_FAO_RESEARCH_PATCH.zip'
$M09B = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09B_FAO_RESEARCH'
if (-not (Test-Path -LiteralPath $Zip -PathType Leaf)) { throw 'M09B ZIP missing in _GATES' }
if (Test-Path -LiteralPath $M09B) { throw 'M09B folder already exists; do not overwrite' }
Expand-Archive -LiteralPath $Zip -DestinationPath $M09B -ErrorAction Stop
Write-Host 'M09B EXTRACTION: PASS' -ForegroundColor Green
```

## 2 — Dry-run and install (same PowerShell)

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $Gates = (Get-Location).Path
    $Project = Join-Path (Split-Path $Gates -Parent) 'AgriSense_Unified_Integration_V2'
    $M09B = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09B_FAO_RESEARCH'
    $M09A = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09A_CROP_CATALOG_PREVIEW'
    $Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
    $Script = Join-Path $M09B 'GATE04_M09B_INSTALL.py'
    $Win = Join-Path $M09A 'GATE04_M09A_WINDOWS_EVIDENCE.json'
    $Models = Join-Path $M09A 'GATE04_M09A_REAL_MODELS_WINDOWS_EVIDENCE.json'
    foreach ($Path in @($Python,$Script,$Win,$Models)) { if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Missing: $Path" } }
    & $Python $Script --project $Project --prior-evidence $Win --real-model-evidence $Models --dry-run
    if ($LASTEXITCODE -ne 0) { throw 'M09B DRY-RUN FAILED' }
    & $Python $Script --project $Project --prior-evidence $Win --real-model-evidence $Models
    if ($LASTEXITCODE -ne 0) { throw 'M09B INSTALL FAILED; STOP' }
    Write-Host 'M09B INSTALLATION: PASS' -ForegroundColor Green
}
```

## 3 — Full regression and real-model smoke (same PowerShell)

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $Gates = (Get-Location).Path
    $Project = Join-Path (Split-Path $Gates -Parent) 'AgriSense_Unified_Integration_V2'
    $M09B = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09B_FAO_RESEARCH'
    $M09A = Join-Path $Gates 'GATE04_IMPLEMENTATION\M09A_CROP_CATALOG_PREVIEW'
    $M08 = Join-Path $Gates 'GATE04_IMPLEMENTATION\M08_HF01_REPAIR'
    $Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
    $Win = Join-Path $M09B 'GATE04_M09B_WINDOWS_EVIDENCE.json'
    $Models = Join-Path $M09B 'GATE04_M09B_REAL_MODELS_WINDOWS_EVIDENCE.json'
    & $Python (Join-Path $M09B 'GATE04_M09B_VERIFY_WINDOWS.py') --project $Project --output $Win
    if ($LASTEXITCODE -ne 0) { throw 'M09B WINDOWS REGRESSION FAILED; STOP' }
    & $Python (Join-Path $M09B 'GATE04_M09B_SMOKE_REAL_MODELS.py') --project $Project --m09a-smoke-script (Join-Path $M09A 'GATE04_M09A_SMOKE_REAL_MODELS.py') --m08-smoke-script (Join-Path $M08 'GATE04_M08_HF01_SMOKE_REAL_MODELS.py') --output $Models
    if ($LASTEXITCODE -ne 0) { throw 'M09B REAL MODEL SMOKE FAILED; STOP' }
    Write-Host 'M09B WINDOWS + REAL MODELS: PASS' -ForegroundColor Green
    Write-Host "REGRESSION: $Win"
    Write-Host "REAL MODELS: $Models"
}
```

Expected test count if the baseline is unchanged: **538 passed, 1 skipped** (nonbinding; use actual evidence). An existing deprecation warning may remain.

When complete, upload `GATE04_M09B_WINDOWS_EVIDENCE.json` and `GATE04_M09B_REAL_MODELS_WINDOWS_EVIDENCE.json`, plus the PowerShell output. Do not rerun an already installed patch; do not rollback without examining the failure.

M09B `GET /api/v2/catalog/research/requirements` and `GET /api/v2/catalog/research/requirements/{crop_id}` are **research-only** routes protected by the same M09A local/dev access guard. They are not public API production commitments.
