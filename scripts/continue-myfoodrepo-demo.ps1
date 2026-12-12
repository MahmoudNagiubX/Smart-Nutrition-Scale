param(
    [Parameter(Mandatory)][string]$Backup,
    [Parameter(Mandatory)][string]$Output,
    [Parameter(Mandatory)][string]$PilotDataset
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Resolve-Path (Join-Path $PSScriptRoot '..'))
$statePath = '.cache/training-recovery/refinement-continuation-status.json'
$python = (Resolve-Path 'venv/Scripts/python.exe').Path
$env:PYTHONPATH = Join-Path $env:APPDATA 'Python/Python312/site-packages'
$env:OMP_NUM_THREADS = '2'
$env:MKL_NUM_THREADS = '2'
$env:PYTHONUNBUFFERED = '1'
while ($true) {
    $state = $null
    try { $state = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json } catch { }
    $active = @(Get-CimInstance Win32_Process | Where-Object {
        $_.Name -match '^python' -and $_.CommandLine -match 'training\.train|run-myfoodrepo-posttrain-evaluation'
    })
    if ($state.status -in @('STAGE2_COMPLETED', 'STAGE2_FAILED') -and $active.Count -eq 0) { break }
    Start-Sleep -Seconds 15
}
& $python -B -u -m training.demo_workflow --backup $Backup --output $Output --pilot-dataset $PilotDataset
exit $LASTEXITCODE
