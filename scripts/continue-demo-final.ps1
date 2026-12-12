$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Resolve-Path (Join-Path $PSScriptRoot '..'))
$env:PYTHONPATH=Join-Path $env:APPDATA 'Python/Python312/site-packages'
$env:OMP_NUM_THREADS='2'
$pilot='runs/food-detection/demo-final-pilot'
while ($true) {
    $worker=@(Get-CimInstance Win32_Process|Where-Object {
        $_.Name -match '^python' -and $_.CommandLine -match 'training\.demo_pilot'
    })
    if(-not $worker.Count){break}
    Start-Sleep -Seconds 15
}
$progress=Get-Content "$pilot/training-progress.json" -Raw|ConvertFrom-Json
if($progress.status -ne 'COMPLETED'){throw 'Pilot exited without completing; see demo-final-pilot.err'}
& .\venv\Scripts\python.exe -B -u -m training.demo_workflow --backup '.cache/training-recovery/demo-preserved-20261212-222110' --output 'runs/food-detection/demo-final-comparison' --pilot-dataset 'data/processed/myfoodrepo-v2.1-demo20' --completed-pilot $pilot
exit $LASTEXITCODE
