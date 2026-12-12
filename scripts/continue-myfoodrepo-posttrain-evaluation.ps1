[CmdletBinding()]
param(
    [int]$RefreshSeconds = 15
)

$ErrorActionPreference = 'Stop'
$workspace = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $workspace 'venv\Scripts\python.exe'
$continuationPath = Join-Path $workspace '.cache\training-recovery\refinement-continuation-status.json'
$statusPath = Join-Path $workspace '.cache\training-recovery\posttrain-evaluation-status.json'
$runner = Join-Path $PSScriptRoot 'run-myfoodrepo-posttrain-evaluation.py'
$logPath = Join-Path $workspace '.cache\training-recovery\posttrain-evaluation-supervisor.log'
$outputRoot = Join-Path $workspace ('runs\food-detection\myfoodrepo-evaluation-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))

New-Item -ItemType Directory -Force -Path (Split-Path -Parent $statusPath), (Split-Path -Parent $logPath) | Out-Null

function Write-State([string]$State, [hashtable]$Details = @{}) {
    $document = [ordered]@{
        status = $State
        written_at = (Get-Date).ToString('o')
        supervisor_pid = $PID
    }
    foreach ($key in $Details.Keys) { $document[$key] = $Details[$key] }
    $temporary = "$statusPath.$PID.$([guid]::NewGuid().ToString('N')).tmp"
    $document | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath $temporary -Encoding UTF8
    for ($attempt = 0; $attempt -lt 12; $attempt++) {
        try {
            Move-Item -LiteralPath $temporary -Destination $statusPath -Force
            return
        } catch {
            if ($attempt -eq 11) { throw }
            Start-Sleep -Milliseconds (50 * ($attempt + 1))
        }
    }
}

function Read-Json([string]$Path) {
    for ($attempt = 0; $attempt -lt 5; $attempt++) {
        try { return Get-Content -LiteralPath $Path -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop }
        catch {
            if ($attempt -eq 4) { return $null }
            Start-Sleep -Milliseconds (50 * ($attempt + 1))
        }
    }
    return $null
}

function Get-TrainingProcesses {
    return @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        $_.Name -match '^python(\.exe)?$' -and $_.CommandLine -match 'training\.train'
    })
}

Write-State 'WAITING_FOR_TRAINING' @{ continuation_state = $continuationPath; output_root = $outputRoot }
$terminal = @('STAGE2_COMPLETED', 'SKIPPED_PLATEAU_OR_BUDGET', 'STAGE2_FAILED', 'ABORTED_STAGE1_FAILED', 'ABORTED_PREFLIGHT')
while ($true) {
    $continuation = Read-Json $continuationPath
    if ($continuation -and $terminal -contains [string]$continuation.status) {
        $trainers = Get-TrainingProcesses
        if ($trainers.Count -eq 0) {
            Start-Sleep -Seconds 10
            if ((Get-TrainingProcesses).Count -eq 0) { break }
        }
        Write-State 'WAITING_FOR_TRAINER_EXIT' @{
            continuation_status = $continuation.status
            active_training_pids = @($trainers | ForEach-Object { [int]$_.ProcessId })
        }
    } else {
        Write-State 'WAITING_FOR_TRAINING' @{
            continuation_status = if ($continuation) { $continuation.status } else { 'UNAVAILABLE' }
            stage1_completed_epochs = if ($continuation) { $continuation.completed_epochs } else { $null }
        }
    }
    Start-Sleep -Seconds $RefreshSeconds
}

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    Write-State 'FAILED_LOCAL_PYTHON_MISSING' @{ output_root = $outputRoot }
    exit 2
}
$continuation = Read-Json $continuationPath
Write-State 'STARTING_OFFLINE_EVALUATION' @{
    continuation_status = $continuation.status
    output_root = $outputRoot
    candidate_checkpoints = @('starting best checkpoint', 'stage 1 best checkpoint', 'stage 2 best checkpoint when present')
}

$previousEvaluationGate = $env:SMARTNUTRI_ALLOW_EVALUATION
$env:SMARTNUTRI_ALLOW_EVALUATION = '1'
try {
    $arguments = '-B "{0}" --continuation-state "{1}" --output-root "{2}"' -f $runner, $continuationPath, $outputRoot
    $process = Start-Process -FilePath $python `
        -ArgumentList $arguments `
        -WorkingDirectory $workspace `
        -PassThru -Wait -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path (Split-Path -Parent $logPath) 'posttrain-evaluation.stdout.log') `
        -RedirectStandardError (Join-Path (Split-Path -Parent $logPath) 'posttrain-evaluation.stderr.log')
} finally {
    if ($null -eq $previousEvaluationGate) { Remove-Item Env:\SMARTNUTRI_ALLOW_EVALUATION -ErrorAction SilentlyContinue }
    else { $env:SMARTNUTRI_ALLOW_EVALUATION = $previousEvaluationGate }
}

$finalStatus = Read-Json $statusPath
if ($process.ExitCode -eq 0 -and $finalStatus -and $finalStatus.status -eq 'COMPLETED') {
    Write-State 'COMPLETED' @{
        output_root = $outputRoot
        report = Join-Path $outputRoot 'final-evaluation-report.json'
        continuation_status = $continuation.status
    }
    exit 0
}
Write-State 'FAILED_OR_PARTIAL' @{
    output_root = $outputRoot
    exit_code = $process.ExitCode
    inner_status = if ($finalStatus) { $finalStatus.status } else { 'UNAVAILABLE' }
    stdout = Join-Path (Split-Path -Parent $logPath) 'posttrain-evaluation.stdout.log'
    stderr = Join-Path (Split-Path -Parent $logPath) 'posttrain-evaluation.stderr.log'
}
exit 2
