# AgriSense Gate04 P0 capture (Windows PowerShell 5.1), read-only to project.
$ErrorActionPreference = 'Stop'
$env:PYTHONDONTWRITEBYTECODE = '1'
$Gates = (Get-Location).Path
if ((Split-Path $Gates -Leaf) -ne '_GATES') { throw 'Open PowerShell in STEP07_ACTIVE\_GATES before running' }
$Active = Split-Path $Gates -Parent
if ((Split-Path $Active -Leaf) -ne 'STEP07_ACTIVE') { throw 'Wrong Step07 root' }
$Project = Join-Path $Active 'AgriSense_Unified_Integration_V2'
$Kit = $PSScriptRoot
if ((Split-Path $Kit -Leaf) -ne 'P0_CURRENT_SOURCE_CAPTURE') { throw 'Unexpected P0 kit folder' }
$Python = Join-Path $env:USERPROFILE 'AgriSense_Envs\Step06\.venv\Scripts\python.exe'
$Collector = Join-Path $Kit 'COLLECT_P0_CURRENT_SOURCE.py'
$Expected = Join-Path $Kit 'EXPECTED_M11C_CRITICAL_SHA256.json'
$Sums = Join-Path $Kit 'KIT_SHA256SUMS.txt'
foreach ($F in @($Python,$Collector,$Expected,$Sums)) {
  if (-not (Test-Path -LiteralPath $F -PathType Leaf)) { throw "Missing prerequisite: $F" }
}
Write-Host '[1/3] Checking kit files SHA256 (no writes)'
foreach ($Line in (Get-Content -LiteralPath $Sums -Encoding UTF8)) {
  if ([string]::IsNullOrWhiteSpace($Line)) { continue }
  if ($Line -notmatch '^([a-f0-9]{64})\s+(.+)$') { throw 'Invalid kit SHA manifest line' }
  $ExpectedHash = $Matches[1]
  $Name = $Matches[2]
  if ($Name -notin @('COLLECT_P0_CURRENT_SOURCE.py','EXPECTED_M11C_CRITICAL_SHA256.json','README_START_HERE_AR.md')) {
     throw 'Unexpected kit manifest entry'
  }
  $ActualHash = (Get-FileHash -LiteralPath (Join-Path $Kit $Name) -Algorithm SHA256).Hash.ToLowerInvariant()
  if ($ActualHash -ne $ExpectedHash) { throw "Kit SHA mismatch: $Name" }
}
Write-Host '[2/3] Locating Step07 current project and evidence (read-only)'
if (-not (Test-Path -LiteralPath $Project -PathType Container)) { throw "Missing current project: $Project" }
Write-Host '[3/3] Capturing source/config/tests into a NEW ZIP outside project'
$Out = Join-Path $Kit 'OUTPUT'
& $Python -B $Collector --project $Project --gates $Gates --out $Out
if ($LASTEXITCODE -ne 0) { throw 'P0 source capture failed; project files were not changed' }
Write-Host 'UPLOAD THE OUTPUT_ZIP PRINTED ABOVE; DO NOT UPLOAD THE WHOLE PROJECT OR MODEL WEIGHTS.' -ForegroundColor Green
