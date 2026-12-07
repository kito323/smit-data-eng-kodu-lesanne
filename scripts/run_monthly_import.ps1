$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $Python = "python"
}

& $Python -m london_police import
$importCode = $LASTEXITCODE
$month = Get-Date -Format "yyyy-MM"
& $Python -m london_police report --month $month
if ($importCode -ne 0) {
    exit $importCode
}
exit $LASTEXITCODE
