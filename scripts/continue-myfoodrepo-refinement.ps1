[CmdletBinding()]
param(
    [int]$RefreshSeconds = 15
)

$ErrorActionPreference = 'Stop'
$workspace = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $workspace 'venv\Scripts\python.exe'
$baselineConfig = Join-Path $workspace 'training\configs\myfoodrepo-v24-training.json'
$baselineRun = Join-Path $workspace 'runs\food-detection\baseline-v24'
$progressPath = Join-Path $baselineRun 'training-progress.json'
$prepareScript = Join-Path $PSScriptRoot 'prepare-myfoodrepo-refinement.py'
$monitorScript = Join-Path $PSScriptRoot 'watch-myfoodrepo-training.ps1'
$stateDir = Join-Path $workspace '.cache\training-recovery'
$statePath = Join-Path $stateDir 'refinement-continuation-status.json'
$logDir = Join-Path $stateDir 'refinement-logs'
$baselineConfigName = [IO.Path]::GetFileName($baselineConfig)

New-Item -ItemType Directory -Force -Path $stateDir, $logDir | Out-Null

function Write-State([string]$Status, [hashtable]$Details = @{}) {
    $document = [ordered]@{
        status = $Status
        written_at = (Get-Date).ToString('o')
        baseline_run = $baselineRun
    }
    foreach ($key in $Details.Keys) { $document[$key] = $Details[$key] }
    $temporary = "$statePath.$PID.$([guid]::NewGuid().ToString('N')).tmp"
    $document | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $temporary -Encoding UTF8
    for ($attempt = 0; $attempt -lt 8; $attempt++) {
        try {
            Move-Item -LiteralPath $temporary -Destination $statePath -Force
            return
        } catch {
            if ($attempt -eq 7) { throw }
            Start-Sleep -Milliseconds (50 * ($attempt + 1))
        }
    }
}

function Get-BaselineProgress {
    for ($attempt = 0; $attempt -lt 5; $attempt++) {
        try {
            return Get-Content -LiteralPath $progressPath -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
        } catch {
            if ($attempt -eq 4) { return $null }
            Start-Sleep -Milliseconds (50 * ($attempt + 1))
        }
    }
    return $null
}

function Get-BaselineTrainer {
    return @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        $_.Name -match '^python(\.exe)?$' -and
        $_.CommandLine -match 'training\.train' -and
        $_.CommandLine -like "*$baselineConfigName*"
    })
}

Write-State 'WAITING_FOR_STAGE1' @{ supervisor_pid = $PID; stage1_config = $baselineConfig }
while ($true) {
    $progress = Get-BaselineProgress
    if ($null -eq $progress) {
        Write-State 'WAITING_FOR_STAGE1' @{ supervisor_pid = $PID; reason = 'progress JSON is temporarily unavailable' }
        Start-Sleep -Seconds $RefreshSeconds
        continue
    }
    $trainers = Get-BaselineTrainer
    if ($progress.status -eq 'FAILED') {
        Write-State 'ABORTED_STAGE1_FAILED' @{ supervisor_pid = $PID; stage1_error = $progress.error }
        exit 2
    }
    if ($progress.status -eq 'COMPLETED' -and $trainers.Count -eq 0) {
        Start-Sleep -Seconds 5
        $progress = Get-BaselineProgress
        if ($progress.status -eq 'COMPLETED' -and (Get-BaselineTrainer).Count -eq 0) { break }
    }
    Write-State 'WAITING_FOR_STAGE1' @{
        supervisor_pid = $PID
        stage1_status = $progress.status
        completed_epochs = $progress.completed_epochs
        target_epochs = $progress.target_epochs
        current_epoch = $progress.current_epoch
    }
    Start-Sleep -Seconds $RefreshSeconds
}

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    Write-State 'ABORTED_PREFLIGHT' @{ reason = 'pinned local venv Python is missing' }
    exit 2
}

Write-State 'VERIFYING_STAGE1' @{
    supervisor_pid = $PID
    completed_epochs = $progress.completed_epochs
    target_epochs = $progress.target_epochs
}
$prepareArgs = @(
    '-B', $prepareScript,
    '--base-config', $baselineConfig,
    '--run-dir', $baselineRun,
    '--config-out', (Join-Path $stateDir 'myfoodrepo-v24-refinement.json'),
    '--output-dir', (Join-Path $workspace 'runs\food-detection\myfoodrepo-v24-refinement'),
    '--max-stage-epochs', '20',
    '--cumulative-budget', '80'
)
$prepareOutput = @(& $python @prepareArgs 2>&1)
$prepareExit = $LASTEXITCODE
$prepareText = $prepareOutput -join [Environment]::NewLine
$prepareText | Set-Content -LiteralPath (Join-Path $logDir 'refinement-preflight.json') -Encoding UTF8
if ($prepareExit -ne 0) {
    Write-State 'ABORTED_PREFLIGHT' @{ exit_code = $prepareExit; output = $prepareText }
    exit $prepareExit
}
$decision = $prepareText | ConvertFrom-Json -ErrorAction Stop
if ($decision.decision -eq 'SKIP_PLATEAU_OR_BUDGET') {
    Write-State 'SKIPPED_PLATEAU_OR_BUDGET' @{ decision = $decision; supervisor_pid = $PID }
    exit 0
}
if ($decision.decision -ne 'RUN_REFINEMENT' -or -not $decision.stage2_config) {
    Write-State 'ABORTED_PREFLIGHT' @{ decision = $decision }
    exit 2
}

$stage2Config = [string]$decision.stage2_config
$stage2Run = [string]$decision.stage2_output_dir
$dryRunOutput = @(& $python -B -m training.train --config $stage2Config --dry-run 2>&1)
$dryRunExit = $LASTEXITCODE
$dryRunText = $dryRunOutput -join [Environment]::NewLine
$dryRunText | Set-Content -LiteralPath (Join-Path $logDir 'refinement-training-dry-run.txt') -Encoding UTF8
if ($dryRunExit -ne 0) {
    Write-State 'ABORTED_PREFLIGHT' @{ exit_code = $dryRunExit; output = $dryRunText; stage2_config = $stage2Config }
    exit $dryRunExit
}
$dryRun = $dryRunText | ConvertFrom-Json -ErrorAction Stop
if (-not $dryRun.execution_ready -or $dryRun.output_dir -ne $stage2Run) {
    Write-State 'ABORTED_PREFLIGHT' @{ dry_run = $dryRun; stage2_config = $stage2Config }
    exit 2
}

$stageStart = [int]$decision.stage1_completed_epochs
$monitorArgs = @(
    '-NoLogo', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"{0}"' -f $monitorScript),
    '-RunDir', ('"{0}"' -f $stage2Run),
    '-ConfigPath', ('"{0}"' -f $stage2Config),
    '-StageName', ('"{0}"' -f 'Stage 2 - low-rate refinement'),
    '-CumulativeEpochStart', [string]$stageStart,
    '-CumulativeBudget', '80'
)
$monitor = Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -ArgumentList $monitorArgs -PassThru -WindowStyle Normal

$stdoutPath = Join-Path $logDir 'refinement-training.stdout.log'
$stderrPath = Join-Path $logDir 'refinement-training.stderr.log'
$previousTrainingGate = $env:SMARTNUTRI_ALLOW_TRAINING
$env:SMARTNUTRI_ALLOW_TRAINING = '1'
try {
    Write-State 'STAGE2_RUNNING' @{
        supervisor_pid = $PID
        stage2_process_pending = $true
        stage2_monitor_pid = $monitor.Id
        stage2_run = $stage2Run
        stage2_config = $stage2Config
        stage1_completed_epochs = $stageStart
        stage2_epochs = $decision.stage2_epoch_budget
        stage2_overrides = $decision.training_overrides
    }
    $training = Start-Process -FilePath $python `
        -ArgumentList ('-B -m training.train --config "{0}" --run' -f $stage2Config) `
        -WorkingDirectory $workspace `
        -PassThru -Wait -WindowStyle Hidden `
        -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath
} finally {
    if ($null -eq $previousTrainingGate) { Remove-Item Env:\SMARTNUTRI_ALLOW_TRAINING -ErrorAction SilentlyContinue }
    else { $env:SMARTNUTRI_ALLOW_TRAINING = $previousTrainingGate }
}

$stage2ProgressPath = Join-Path $stage2Run 'training-progress.json'
$stage2Progress = if (Test-Path -LiteralPath $stage2ProgressPath) { Get-Content -LiteralPath $stage2ProgressPath -Raw | ConvertFrom-Json } else { $null }
if ($training.ExitCode -eq 0 -and $stage2Progress -and $stage2Progress.status -eq 'COMPLETED') {
    Write-State 'STAGE2_COMPLETED' @{
        supervisor_pid = $PID
        stage2_pid = $training.Id
        stage2_run = $stage2Run
        stage2_completed_epochs = $stage2Progress.completed_epochs
        cumulative_epochs = $stageStart + [int]$stage2Progress.completed_epochs
        best_validation_metrics = $stage2Progress.best_validation_metrics
        stage2_monitor_pid = $monitor.Id
    }
} else {
    Write-State 'STAGE2_FAILED' @{
        supervisor_pid = $PID
        exit_code = $training.ExitCode
        stage2_run = $stage2Run
        stage2_progress = $stage2Progress
        stdout = $stdoutPath
        stderr = $stderrPath
        stage2_monitor_pid = $monitor.Id
    }
    exit 2
}
