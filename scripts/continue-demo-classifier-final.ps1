$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Resolve-Path (Join-Path $PSScriptRoot '..'))
$env:PYTHONPATH=Join-Path $env:APPDATA 'Python/Python312/site-packages'
$env:OMP_NUM_THREADS='2'
while (@(Get-CimInstance Win32_Process|Where-Object {
  $_.Name -match '^python' -and $_.CommandLine -match 'training\.demo_classifier\s'
}).Count) { Start-Sleep -Seconds 15 }
& .\venv\Scripts\python.exe -B -m training.demo_classifier_final
exit $LASTEXITCODE
