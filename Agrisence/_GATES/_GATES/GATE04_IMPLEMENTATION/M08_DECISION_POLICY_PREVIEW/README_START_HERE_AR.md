# AgriSense Step07 — Gate04 M08 Read-only Decision Policy Preview

**Package type:** guarded, opt-in development **PREVIEW**. Not the final agronomic conflict engine, not a released controller.  
**Built against:** `AgriSense_M08_SOURCE_ONLY_FOR_REVIEW.zip`, SHA256 `5f5adabae595cec1d33ff61f0d6ee74b775a53f54566d13b27113ae4adeb106a`, all 102 source entries verified.  
**Prerequisite:** M07 accepted Windows + real-model evidence. **NEVER apply to Step06.**

## What changes

- Updated: `api/scoped_v2.py` and `services/decision_fusion.py`.
- Created: `services/decision_policy_m08.py` and `tests/test_gate04_decision_policy_m08.py`.
- Updated automatically: project `SHA256SUMS.txt`. Backup made **before** modifications.
- Existing `/api/v1/workflow/evaluate` and `/monitor` have **unchanged default behavior**; an additive `decision_bundle_m08_preview` appears only when `AGRISENSE_ENABLE_M08_DECISION_PREVIEW=1` is explicitly set for a development process.
- Added `POST /api/v2/readings/scoped/decision-policy-preview`, requiring **both** `AGRISENSE_ENABLE_DEV_SCOPED_V2=1` and `AGRISENSE_ENABLE_M08_DECISION_PREVIEW=1`, and a **loopback** client. Route uses M07 snapshot and independent simulation-only irrigation data. M07 endpoints unchanged.
- Normalized evidence statuses, ordered safety blockers ahead of advisories, reconciled six v1 journeys and scoped M07, exposed missing data/required reviews, blocked unverified irrigation thresholds in the Decision Bundle. All outputs **read-only**, non-executable, and **non-persistent**. M08 does **not** create an additional model run on its own; the scoped endpoint invokes M07 inference **once** for the same request.

## Not implemented in M08

- Agronomic threshold-based conflict detection, verified crop weather scoring, expanded Crop Catalog, durable decision history, simulation ACK/replay loop, hardware/ESP32 drivers, field actuation, or production authentication. These remain later slices/Gates; do not claim them complete.
- M08 does **not** fix the legacy v1 shared climate buffer. The new bundle clearly reports it as unscoped. Multi-farm inference must use scoped v2.
- The model artifacts are **not included** in this ZIP. Real model test must run on the user's configured Step07 environment.

## Where to save/extract on Windows

1. Put `AgriSense_STEP07_GATE04_M08_DECISION_POLICY_PATCH.zip` in:

   `C:\Users\Abdelrahman Mohamed\OneDrive - Ahram Canadian University\Desktop\system\AgriSense_WORKSPACE\STEP07_ACTIVE\_GATES`

2. Open File Explorer in `_GATES`, type `powershell` into the address bar and press Enter.
3. Run:

```powershell
$ErrorActionPreference = 'Stop'
$Gates = (Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside _GATES' }
$Zip = Join-Path $Gates 'AgriSense_STEP07_GATE04_M08_DECISION_POLICY_PATCH.zip'
$M08 = Join-Path $Gates 'GATE04_IMPLEMENTATION\M08_DECISION_POLICY_PREVIEW'
if (-not (Test-Path -LiteralPath $Zip -PathType Leaf)) { throw 'M08 ZIP missing in _GATES' }
if (Test-Path -LiteralPath $M08) { throw 'M08 folder already exists; do not overwrite' }
Expand-Archive -LiteralPath $Zip -DestinationPath $M08 -ErrorAction Stop
Write-Host 'M08 EXTRACTION: PASS' -ForegroundColor Green
```

## Pre-install check and guarded install (same PowerShell window)

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $Gates = (Get-Location).Path
    if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside _GATES' }
    $Project = Join-Path (Split-Path $Gates -Parent) 'AgriSense_Unified_Integration_V2'
    $M07 = Join-Path $Gates 'GATE04_IMPLEMENTATION\M07_COORDINATION_PREVIEW'
    $M08 = Join-Path $Gates 'GATE04_IMPLEMENTATION\M08_DECISION_POLICY_PREVIEW'
    $Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
    $Installer = Join-Path $M08 'GATE04_M08_INSTALL.py'
    $Previous = Join-Path $M07 'GATE04_M07_WINDOWS_EVIDENCE.json'
    $RealPrevious = Join-Path $M07 'GATE04_M07_REAL_MODELS_WINDOWS_EVIDENCE.json'
    foreach ($Path in @($Python, $Installer, $Previous, $RealPrevious)) {
        if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Missing: $Path" }
    }
    & $Python $Installer --project $Project --prior-evidence $Previous --real-model-evidence $RealPrevious --dry-run
    if ($LASTEXITCODE -ne 0) { throw 'M08 PRE-INSTALL CHECK FAILED' }
    & $Python $Installer --project $Project --prior-evidence $Previous --real-model-evidence $RealPrevious
    if ($LASTEXITCODE -ne 0) { throw 'M08 INSTALL FAILED' }
    Write-Host 'M08 INSTALLATION: PASS' -ForegroundColor Green
}
```

## Windows regression + real cucumber/tomato smoke (same window)

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $Gates = (Get-Location).Path
    if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell inside _GATES' }
    $Project = Join-Path (Split-Path $Gates -Parent) 'AgriSense_Unified_Integration_V2'
    $M08 = Join-Path $Gates 'GATE04_IMPLEMENTATION\M08_DECISION_POLICY_PREVIEW'
    $Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
    $Evidence = Join-Path $M08 'GATE04_M08_WINDOWS_EVIDENCE.json'
    $RealSmoke = Join-Path $M08 'GATE04_M08_REAL_MODELS_WINDOWS_EVIDENCE.json'
    & $Python (Join-Path $M08 'GATE04_M08_VERIFY_WINDOWS.py') --project $Project --output $Evidence
    if ($LASTEXITCODE -ne 0) { throw 'M08 WINDOWS REGRESSION FAILED: do not advance' }
    & $Python (Join-Path $M08 'GATE04_M08_SMOKE_REAL_MODELS.py') --project $Project --output $RealSmoke
    if ($LASTEXITCODE -ne 0) { throw 'M08 REAL MODEL SMOKE FAILED: do not advance' }
    Write-Host 'M08 WINDOWS + REAL MODELS: PASS' -ForegroundColor Green
    Write-Host "REGRESSION: $Evidence"
    Write-Host "REAL MODELS: $RealSmoke"
}
```

**Send back exactly two JSON evidence files:** `GATE04_M08_WINDOWS_EVIDENCE.json` and `GATE04_M08_REAL_MODELS_WINDOWS_EVIDENCE.json` (plus complete PowerShell error text if a step fails). Do not send model weights or project ZIP again.

## Optional rollback only if something fails

Use `GATE04_M08_ROLLBACK.py` with `--project <Step07 project>` and `--backup <full BACKUP_BEFORE_M08_... path printed by installer>`. Run with `--dry-run` first. Rollback verifies hashes of current M08 files and backup before touching the project. **Do not try rollback before discussing an unexpected error; never overwrite a changed file blindly.**

## Engineering status

Local offline self-test: policy semantics, installer dry-run/apply, duplicate-install guard and rollback pass on a **synthetic** Step07 fixture. Does **not** prove the original Windows 489-test regression or real TensorFlow artifacts; the provided Windows scripts produce that acceptance evidence.
