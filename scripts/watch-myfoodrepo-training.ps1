$workspace = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$configPath = Join-Path $workspace 'training/configs/myfoodrepo-v24-training.json'
$runDir = Join-Path $workspace 'runs/food-detection/baseline-v24'
$csvPath = Join-Path $runDir 'results.csv'
$progressPath = Join-Path $runDir 'training-progress.json'

function Format-RunTime([object]$Seconds) {
    if ($null -eq $Seconds -or [double]$Seconds -lt 0) { return 'pending' }
    return ([TimeSpan]::FromSeconds([double]$Seconds)).ToString()
}

function Read-ProgressFile([string]$Path) {
    for ($attempt = 0; $attempt -lt 5; $attempt++) {
        try {
            $content = Get-Content -LiteralPath $Path -Raw -ErrorAction Stop
            return ($content | ConvertFrom-Json -ErrorAction Stop)
        } catch {
            if ($attempt -eq 4) { return $null }
            Start-Sleep -Milliseconds (25 * ($attempt + 1))
        }
    }
    return $null
}

while ($true) {
    Clear-Host
    $config = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
    $progress = $null
    if (Test-Path -LiteralPath $progressPath) {
        $progress = Read-ProgressFile -Path $progressPath
    }

    Write-Host 'SmartNutri MyFoodRepo v24 - live continuation monitor' -ForegroundColor Cyan
    Write-Host (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
    Write-Host "Run: $runDir"
    Write-Host ("Target: {0} epochs; patience {1}; batch {2}; image size {3}; AMP on; device 0" -f $config.epochs, $config.patience, $config.batch, $config.image_size)

    $trainingProcesses = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        $_.Name -match 'python' -and $_.CommandLine -match 'training\.train' -and $_.CommandLine -match 'myfoodrepo-v24-training\.json'
    })
    $processInfo = $trainingProcesses | Select-Object -Last 1
    $process = if ($processInfo) { Get-Process -Id $processInfo.ProcessId -ErrorAction SilentlyContinue }
    if ($process) {
        Write-Host ("Training process: active (PID {0}), CPU time {1:N0}s, RAM {2:N0} MiB" -f $process.Id, $process.CPU, ($process.WorkingSet64 / 1MB)) -ForegroundColor Green
    } else {
        Write-Host 'Training process: not detected; check the saved status and log.' -ForegroundColor Yellow
    }

    $rows = @()
    for ($attempt = 0; $attempt -lt 5; $attempt++) {
        try {
            if (Test-Path -LiteralPath $csvPath) { $rows = @(Import-Csv -LiteralPath $csvPath -ErrorAction Stop) }
            break
        } catch {
            if ($attempt -lt 4) { Start-Sleep -Milliseconds (25 * ($attempt + 1)) }
        }
    }
    $fallbackCompleted = if ($rows.Count) { [int]$rows[-1].epoch } else { 0 }
    $currentEpoch = if ($progress -and $progress.current_epoch) { [int]$progress.current_epoch } else { [Math]::Min($fallbackCompleted + 1, [int]$config.epochs) }
    $completedEpochs = if ($progress -and $null -ne $progress.completed_epochs) { [int]$progress.completed_epochs } else { $fallbackCompleted }
    $percent = if ($progress -and $null -ne $progress.completion_percent) { [double]$progress.completion_percent } else { [Math]::Round(100.0 * $completedEpochs / [int]$config.epochs, 2) }
    $currentBatch = if ($progress -and $progress.current_batch) { [int]$progress.current_batch } else { 0 }
    $batchesPerEpoch = if ($progress -and $progress.batches_per_epoch) { [int]$progress.batches_per_epoch } else { 0 }
    $actualBatch = if ($progress -and $progress.batch_size) { $progress.batch_size } else { $config.batch }
    $batchText = if ($batchesPerEpoch) { "$currentBatch/$batchesPerEpoch" } else { "$currentBatch/batches pending" }
    Write-Host ("Progress: epoch {0}/{1}; {2}; {3:N1}% overall; batch size {4}" -f $currentEpoch, $config.epochs, $batchText, $percent, $actualBatch)
    Write-Host ("Elapsed: {0}; estimated remaining: {1}; average epoch: {2}" -f (Format-RunTime $(if($progress){$progress.elapsed_seconds}else{$null})), (Format-RunTime $(if($progress){$progress.estimated_remaining_seconds}else{$null})), (Format-RunTime $(if($progress){$progress.average_epoch_seconds}else{$null})))
    if ($progress -and $progress.status) { Write-Host "Run status: $($progress.status)" }
    if ($progress -and $progress.error) { Write-Host "Last error: $($progress.error)" -ForegroundColor Red }

    $nvidiaSmi = Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue
    if ($nvidiaSmi) {
        $gpuLine = & $nvidiaSmi.Source --query-gpu=name,utilization.gpu,memory.used,memory.total --format=csv,noheader 2>$null | Select-Object -First 1
        if ($gpuLine) {
            $parts = @($gpuLine -split ',')
            $used = [double](($parts[2] -replace '[^0-9.]', '').Trim())
            $total = [double](($parts[3] -replace '[^0-9.]', '').Trim())
            $vramPercent = if ($total -gt 0) { 100.0 * $used / $total } else { 0 }
            Write-Host ("GPU: {0}; utilization {1}; VRAM {2:N0}/{3:N0} MiB ({4:N1}%)" -f $parts[0].Trim(), $parts[1].Trim(), $used, $total, $vramPercent)
        }
    }

    if ($rows.Count) {
        $latest = $rows[-1]
        $best = $rows | Sort-Object { [double]$_.'metrics/mAP50-95(B)' } -Descending | Select-Object -First 1
        $latestPrecision = [double]($latest.'metrics/precision(B)')
        $latestRecall = [double]($latest.'metrics/recall(B)')
        $latestMap50 = [double]($latest.'metrics/mAP50(B)')
        $latestMap = [double]($latest.'metrics/mAP50-95(B)')
        $latestTrainBox = [double]($latest.'train/box_loss')
        $latestTrainCls = [double]($latest.'train/cls_loss')
        $latestTrainL1 = [double]($latest.'train/l1_loss')
        $latestValBox = [double]($latest.'val/box_loss')
        $latestValCls = [double]($latest.'val/cls_loss')
        $latestValL1 = [double]($latest.'val/l1_loss')
        $bestPrecision = [double]($best.'metrics/precision(B)')
        $bestRecall = [double]($best.'metrics/recall(B)')
        $bestMap50 = [double]($best.'metrics/mAP50(B)')
        $bestMap = [double]($best.'metrics/mAP50-95(B)')
        Write-Host 'Latest validation metrics:' -ForegroundColor Cyan
        Write-Host ("P {0:N4} | R {1:N4} | mAP50 {2:N4} | mAP50-95 {3:N4}" -f $latestPrecision, $latestRecall, $latestMap50, $latestMap)
        Write-Host ("Train losses - box {0:N4}, cls {1:N4}, L1 {2:N4}; validation losses - box {3:N4}, cls {4:N4}, L1 {5:N4}" -f $latestTrainBox, $latestTrainCls, $latestTrainL1, $latestValBox, $latestValCls, $latestValL1)
        Write-Host ("Best epoch {0}: P {1:N4} | R {2:N4} | mAP50 {3:N4} | mAP50-95 {4:N4}" -f $best.epoch, $bestPrecision, $bestRecall, $bestMap50, $bestMap) -ForegroundColor Green
        Write-Host ("Learning rates: pg0 {0}; pg1 {1}" -f $latest.'lr/pg0', $latest.'lr/pg1')
    } else {
        Write-Host 'Waiting for the next completed validation row.'
    }

    Write-Host 'Refreshing every 15 seconds. Close this window with Ctrl+C.'
    Start-Sleep -Seconds 15
}
