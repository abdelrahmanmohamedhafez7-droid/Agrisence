# Read-only live weather acceptance. Open PowerShell inside STEP07_ACTIVE\_GATES.
$ErrorActionPreference = 'Stop'
$env:PYTHONDONTWRITEBYTECODE = '1'
$Gates = (Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Run from STEP07_ACTIVE\_GATES' }
$Active = Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Wrong Step07 root' }
$Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
$Kit = $PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'P1B_LIVE_WEATHER') { throw 'Wrong P1B kit folder' }
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$P1A = Join-Path $Gates 'GATE04_IMPLEMENTATION\P1A_WEATHER_CONTRACT'
$WinEvidence = Join-Path $P1A 'GATE04_P1A_WINDOWS_EVIDENCE.json'
$SmokeEvidence = Join-Path $P1A 'GATE04_P1A_WEATHER_SMOKE_WINDOWS_EVIDENCE.json'
$Diagnostic = Join-Path $Kit 'GATE04_P1B_LIVE_WEATHER.py'
$KitCheck = Join-Path $Kit 'GATE04_P1B_VERIFY_KIT.py'
$Output = Join-Path $Kit 'GATE04_P1B_LIVE_WEATHER_WINDOWS_EVIDENCE.json'
foreach ($F in @($Python,$WinEvidence,$SmokeEvidence,$Diagnostic,$KitCheck)) {
    if (-not (Test-Path -LiteralPath $F -PathType Leaf)) { throw "Missing prerequisite: $F" }
}
if (Test-Path -LiteralPath $Output) { throw 'P1B evidence already exists; do not overwrite' }
Write-Host '[1/3] Checking read-only P1B kit integrity'
& $Python $KitCheck
if ($LASTEXITCODE -ne 0) { throw 'P1B KIT SHA FAILED. STOP.' }
Write-Host '[2/3] Checking P1A accepted evidence and critical project source hashes'
Write-Host '[3/3] Checking LIVE Open-Meteo via 6 scoped HTTP journeys (demo Cairo center only)'
& $Python $Diagnostic --project $Project --p1a-windows $WinEvidence --p1a-smoke $SmokeEvidence --output $Output
if ($LASTEXITCODE -ne 0) { throw 'P1B LIVE WEATHER NOT ACCEPTED. Check evidence. No project code was installed.' }
Write-Host 'GATE04 P1B LIVE WEATHER + SIX SCOPED JOURNEYS: PASS' -ForegroundColor Green
Write-Host "EVIDENCE: $Output"
