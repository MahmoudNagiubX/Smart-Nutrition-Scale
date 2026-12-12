[CmdletBinding()]
param(
    [string]$RunDir,
    [string]$ConfigPath,
    [string]$StageName = 'Stage 1 - baseline v24',
    [int]$CumulativeEpochStart = 0,
    [int]$CumulativeBudget = 80,
    [int]$RefreshSeconds = 15,
    [int]$MaxIterations = 0
)

$ErrorActionPreference = 'Stop'
$workspace = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if ([string]::IsNullOrWhiteSpace($RunDir)) {
    $RunDir = Join-Path $workspace 'runs/food-detection/baseline-v24'
} elseif (-not [IO.Path]::IsPathRooted($RunDir)) {
    $RunDir = Join-Path $workspace $RunDir
}
if ([string]::IsNullOrWhiteSpace($ConfigPath)) {
    $ConfigPath = Join-Path $workspace 'training/configs/myfoodrepo-v24-training.json'
} elseif (-not [IO.Path]::IsPathRooted($ConfigPath)) {
    $ConfigPath = Join-Path $workspace $ConfigPath
}
$RunDir = [IO.Path]::GetFullPath($RunDir)
$ConfigPath = [IO.Path]::GetFullPath($ConfigPath)
$csvPath = Join-Path $RunDir 'results.csv'
$progressPath = Join-Path $RunDir 'training-progress.json'

try { $Host.UI.RawUI.WindowTitle = "SmartNutri - $StageName" } catch { }

function Format-RunTime([object]$Seconds) {
    if ($null -eq $Seconds -or [double]$Seconds -lt 0) { return 'pending' }
    return ([TimeSpan]::FromSeconds([double]$Seconds)).ToString()
}

function Read-JsonWithRetry([string]$Path) {
    for ($attempt = 0; $attempt -lt 5; $attempt++) {
        try {
            return (Get-Content -LiteralPath $Path -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop)
        } catch {
            if ($attempt -eq 4) { return $null }
            Start-Sleep -Milliseconds (25 * ($attempt + 1))
        }
    }
    return $null
}

function Read-CsvWithRetry([string]$Path) {
    for ($attempt = 0; $attempt -lt 5; $attempt++) {
        try {
            if (Test-Path -LiteralPath $Path) { return @(Import-Csv -LiteralPath $Path -ErrorAction Stop) }
            return @()
        } catch {
            if ($attempt -eq 4) { return @() }
            Start-Sleep -Milliseconds (25 * ($attempt + 1))
        }
    }
    return @()
}

$iteration = 0
while ($true) {
    $iteration++
    Clear-Host
    $config = Read-JsonWithRetry -Path $ConfigPath
    $progress = Read-JsonWithRetry -Path $progressPath
    $rows = Read-CsvWithRetry -Path $csvPath

    $stageEpochs = if ($config -and $config.epochs) { [int]$config.epochs } elseif ($progress.target_epochs) { [int]$progress.target_epochs } else { 60 }
    $activePatience = if ($progress -and $null -ne $progress.patience) { [int]$progress.patience } elseif ($config -and $null -ne $config.patience) { [int]$config.patience } else { 0 }
    $completedEpochs = if ($progress -and $null -ne $progress.completed_epochs) { [int]$progress.completed_epochs } elseif ($rows.Count) { [int]$rows[-1].epoch } else { 0 }
    $currentEpoch = if ($progress -and $null -ne $progress.current_epoch) { [int]$progress.current_epoch } else { [Math]::Min($completedEpochs + 1, $stageEpochs) }
    $currentBatch = if ($progress -and $progress.current_batch) { [int]$progress.current_batch } else { 0 }
    $batchesPerEpoch = if ($progress -and $progress.batches_per_epoch) { [int]$progress.batches_per_epoch } else { 0 }
    $actualBatch = if ($progress -and $progress.batch_size) { $progress.batch_size } elseif ($config) { $config.batch } else { 'unknown' }
    $batchFraction = if ($batchesPerEpoch -gt 0) { [Math]::Min(1.0, [double]$currentBatch / $batchesPerEpoch) } else { 0 }
    $stageProgressEpochs = $completedEpochs + $batchFraction
    $stagePercent = if ($stageEpochs -gt 0) { 100.0 * $stageProgressEpochs / $stageEpochs } else { 0 }
    $cumulativeCompleted = $CumulativeEpochStart + $completedEpochs
    $currentCumulativeEpoch = $CumulativeEpochStart + $currentEpoch
    $cumulativeProgressEpochs = $CumulativeEpochStart + $stageProgressEpochs
    $cumulativePercent = if ($CumulativeBudget -gt 0) { 100.0 * $cumulativeProgressEpochs / $CumulativeBudget } else { 0 }

    Write-Host 'SMARTNUTRI MYFOODREPO - LIVE TRAINING' -ForegroundColor Cyan
    Write-Host (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
    Write-Host "Stage: $StageName"
    Write-Host "Run: $RunDir"
    Write-Host ("Stage progress: epoch {0}/{1}; {2}/{3} batches; {4:N1}%" -f $currentEpoch, $stageEpochs, $currentBatch, $batchesPerEpoch, $stagePercent)
    Write-Host ("Cumulative budget: epoch {0}/{1} ({2} complete); {3:N1}%" -f $currentCumulativeEpoch, $CumulativeBudget, $cumulativeCompleted, $cumulativePercent)
    Write-Host ("Batch size {0}; image size {1}; AMP {2}; active patience {3}" -f $actualBatch, $(if ($progress.image_size) { $progress.image_size } elseif ($config.image_size) { $config.image_size } else { 'unknown' }), $(if ($config.amp) { 'on' } else { 'unknown' }), $activePatience)
    Write-Host ("Elapsed {0}; ETA {1}; average epoch {2}" -f (Format-RunTime $(if ($progress) { $progress.elapsed_seconds } else { $null })), (Format-RunTime $(if ($progress) { $progress.estimated_remaining_seconds } else { $null })), (Format-RunTime $(if ($progress) { $progress.average_epoch_seconds } else { $null })))

    $configFileName = [IO.Path]::GetFileName($ConfigPath)
    $runName = Split-Path -Path $RunDir -Leaf
    $trainingProcesses = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        $_.Name -match 'python' -and (
            ($_.CommandLine -match 'training\.train' -and $_.CommandLine -match [Regex]::Escape($configFileName)) -or
            ($_.CommandLine -match 'training\.demo_pilot' -and $_.CommandLine -match [Regex]::Escape($runName))
        )
    })
    $processInfo = $trainingProcesses | Select-Object -Last 1
    if ($processInfo) {
        $process = Get-Process -Id $processInfo.ProcessId -ErrorAction SilentlyContinue
        if ($process) {
            Write-Host ("Training process: active (PID {0}); CPU time {1:N0}s; RAM {2:N0} MiB" -f $process.Id, $process.CPU, ($process.WorkingSet64 / 1MB)) -ForegroundColor Green
        } else {
            Write-Host 'Training process: launching or not queryable.' -ForegroundColor Yellow
        }
    } else {
        Write-Host 'Training process: not detected; check the saved status and log.' -ForegroundColor Yellow
    }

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
        $latestEpoch = [int]$latest.epoch
        $bestEpoch = [int]$best.epoch
        $patienceUsed = [Math]::Max(0, $latestEpoch - $bestEpoch)
        $latestImagesPerSecond = if ($progress -and $progress.current_epoch_seconds -gt 0 -and $progress.current_batch -gt 0) { [double]$progress.current_batch * [double]$actualBatch / [double]$progress.current_epoch_seconds } else { 0 }
        Write-Host ("Latest validation (epoch {0}): P {1:N4} | R {2:N4} | mAP50 {3:N4} | mAP50-95 {4:N4}" -f $latest.epoch, [double]$latest.'metrics/precision(B)', [double]$latest.'metrics/recall(B)', [double]$latest.'metrics/mAP50(B)', [double]$latest.'metrics/mAP50-95(B)') -ForegroundColor Cyan
        Write-Host ("Best CSV fitness (epoch {0}, mAP50-95): P {1:N4} | R {2:N4} | mAP50 {3:N4} | mAP50-95 {4:N4}" -f $best.epoch, [double]$best.'metrics/precision(B)', [double]$best.'metrics/recall(B)', [double]$best.'metrics/mAP50(B)', [double]$best.'metrics/mAP50-95(B)') -ForegroundColor Green
        Write-Host ("Patience used since best: {0}/{1}; estimated throughput this epoch {2:N2} images/s" -f $patienceUsed, $activePatience, $latestImagesPerSecond)
        Write-Host ("Losses - train box {0:N4}, cls {1:N4}, L1 {2:N4}; validation box {3:N4}, cls {4:N4}, L1 {5:N4}" -f [double]$latest.'train/box_loss', [double]$latest.'train/cls_loss', [double]$latest.'train/l1_loss', [double]$latest.'val/box_loss', [double]$latest.'val/cls_loss', [double]$latest.'val/l1_loss')
        Write-Host ("Learning rates: pg0 {0}; pg1 {1}" -f $latest.'lr/pg0', $latest.'lr/pg1')
        if ($progress.best_validation_metrics -and [int]$progress.best_validation_metrics.epoch -ne $bestEpoch) {
            Write-Host ("Warning: progress JSON best epoch {0} differs from CSV best epoch {1}; using CSV metrics for display." -f $progress.best_validation_metrics.epoch, $bestEpoch) -ForegroundColor Yellow
        }
    } else {
        Write-Host 'Waiting for the next completed validation row.' -ForegroundColor Yellow
    }

    if ($progress.status) { Write-Host "Run status: $($progress.status)" }
    if ($progress.error) { Write-Host "Last error: $($progress.error)" -ForegroundColor Red }
    Write-Host 'Refreshes every 15 seconds. Ctrl+C closes this monitor only.' -ForegroundColor DarkGray

    if ($MaxIterations -gt 0 -and $iteration -ge $MaxIterations) { break }
    Start-Sleep -Seconds $RefreshSeconds
}
