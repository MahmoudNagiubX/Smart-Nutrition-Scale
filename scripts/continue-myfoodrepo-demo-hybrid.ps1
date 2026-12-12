param([Parameter(Mandatory)][string]$ClassifierRun)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Resolve-Path (Join-Path $PSScriptRoot '..'))
$env:PYTHONPATH=Join-Path $env:APPDATA 'Python/Python312/site-packages'
$env:OMP_NUM_THREADS='2'
$env:CUDA_VISIBLE_DEVICES='-1'
$head = Join-Path $ClassifierRun 'classifier-head.pt'
$reportPath = Join-Path $ClassifierRun 'classifier-report.json'
while (-not (Test-Path $reportPath)) {
    $worker = Get-CimInstance Win32_Process | Where-Object {
        $_.Name -match '^python' -and $_.CommandLine -match 'training\.demo_classifier'
    }
    if (-not $worker) { throw 'Classifier exited before writing its report' }
    Start-Sleep -Seconds 15
}
$report=Get-Content -LiteralPath $reportPath -Raw | ConvertFrom-Json
if ($report.'val-crops'.top1_accuracy -lt 0.65) {
    'Hybrid skipped because the classifier scored below 65% even on ground-truth crops.'
    exit 0
}
$weights=Join-Path $env:USERPROFILE '.cache/torch/hub/checkpoints/efficientnet_b2_rwightman-c35c1473.pth'
& .\venv\Scripts\python.exe -B -u -m training.demo_classifier --weights $weights --output 'runs/food-detection/demo-d-hybrid' --existing-head $head --detector-predictions 'runs/food-detection/demo-a-stage1-one-cpu/predictions.jsonl'
exit $LASTEXITCODE
