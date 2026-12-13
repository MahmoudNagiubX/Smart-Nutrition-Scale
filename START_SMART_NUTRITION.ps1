[CmdletBinding()]
param(
    [ValidateSet('yolo26s-fixed14', 'yolov8m-oiv7')]
    [string]$DetectorProfile = 'yolo26s-fixed14'
)

$ErrorActionPreference = 'Stop'
$repositoryRoot = (Resolve-Path $PSScriptRoot).Path
$python = Join-Path $repositoryRoot 'venv\Scripts\python.exe'
$database = Join-Path $repositoryRoot 'outputs\smartnutri-live-assisted-demo.sqlite3'
if ($DetectorProfile -eq 'yolov8m-oiv7') {
    $checkpoint = Join-Path $repositoryRoot '.cache\models\yolov8m-oiv7.pt'
    $checkpointSha256 = '21ffa3718c577ac23e708e4c0544c49a20682efa03914d5f816166b54e8fd3fe'
    $checkpointBytes = 52732835L
} else {
    $checkpoint = Join-Path $repositoryRoot '.cache\training-recovery\demo-preserved-20261212-222110\baseline-v24\best.pt'
    $checkpointSha256 = '9540319da1e8085eca66eb5e7c66b460fc9986f718e88c955d39f485739e8a71'
    $checkpointBytes = $null
}
$privateEnv = Join-Path $repositoryRoot 'outputs\lan-demo-backend.env'
$networkConfigPath = Join-Path $repositoryRoot 'outputs\smartnutri-local-network.json'
$liveConfigPath = Join-Path $repositoryRoot 'outputs\smartnutri-live-config.json'
$firmwareSecrets = Join-Path $repositoryRoot 'firmware\esp32-scale\esp32_scale\scale_secrets.h'
$firewallDisplayName = 'SmartNutri FastAPI LAN - WiFi LocalSubnet'
$port = 8000

function Stop-WithAction([string]$message) {
    throw $message
}

function Stop-LocalBackend {
    if ($backendProcess -and -not $backendProcess.HasExited) {
        Stop-Process -Id $backendProcess.Id -Force -ErrorAction SilentlyContinue
        try { Wait-Process -Id $backendProcess.Id -Timeout 10 -ErrorAction SilentlyContinue } catch { }
    }
}

function Quote-ProcessArgument([string]$value) {
    return '"' + $value.Replace('"', '\"') + '"'
}

function Read-FirstRunConfiguration {
    $deviceId = (Read-Host 'ESP32 device ID from firmware STATUS').Trim()
    if ($deviceId -notmatch '^scale-[0-9a-fA-F]{12}$') {
        Stop-WithAction 'Device ID must match the scale- plus 12 hexadecimal characters shown by STATUS.'
    }
    $cameraIndexText = (Read-Host 'Explicit AW615 OpenCV index [0]').Trim()
    if (-not $cameraIndexText) { $cameraIndexText = '0' }
    $cameraIndex = 0
    if (-not [int]::TryParse($cameraIndexText, [ref]$cameraIndex) -or $cameraIndex -lt 0) {
        Stop-WithAction 'Camera index must be a nonnegative integer.'
    }
    $cameraBackend = (Read-Host 'Explicit camera backend, dshow or msmf [dshow]').Trim().ToLowerInvariant()
    if (-not $cameraBackend) { $cameraBackend = 'dshow' }
    if ($cameraBackend -notin @('dshow', 'msmf')) {
        Stop-WithAction 'Camera backend must be dshow or msmf.'
    }
    $cameraSize = (Read-Host 'Requested camera size, 720p or 1080p [720p]').Trim().ToLowerInvariant()
    if (-not $cameraSize) { $cameraSize = '720p' }
    if ($cameraSize -notin @('720p', '1080p')) {
        Stop-WithAction 'Camera size must be 720p or 1080p.'
    }
    $settings = [ordered]@{
        schema_version = 1
        device_id = $deviceId
        camera_index = $cameraIndex
        camera_backend = $cameraBackend
        camera_size = $cameraSize
    }
    $json = $settings | ConvertTo-Json -Depth 4
    [System.IO.File]::WriteAllText($liveConfigPath, $json + [Environment]::NewLine, [System.Text.UTF8Encoding]::new($false))
    return [pscustomobject]$settings
}

function Get-CurrentWifiConfiguration {
    $profiles = @(Get-NetConnectionProfile -ErrorAction Stop | Where-Object { $_.InterfaceAlias -eq 'Wi-Fi' })
    if ($profiles.Count -ne 1) {
        Stop-WithAction 'Connect the laptop to exactly one Wi-Fi network, then run this script again.'
    }
    $profile = $profiles[0]
    $ipConfig = Get-NetIPConfiguration -InterfaceIndex $profile.InterfaceIndex -ErrorAction Stop
    $address = @($ipConfig.IPv4Address | Where-Object {
        $_.IPAddress -notlike '169.254.*' -and $_.IPAddress -ne '127.0.0.1'
    } | Select-Object -First 1)
    if ($address.Count -ne 1) {
        Stop-WithAction 'The active Wi-Fi interface has no usable IPv4 address.'
    }
    $gateway = @($ipConfig.IPv4DefaultGateway | Select-Object -First 1)
    if ($gateway.Count -eq 0) {
        Stop-WithAction 'The active Wi-Fi interface has no IPv4 gateway.'
    }
    return [pscustomobject]@{
        InterfaceAlias = $profile.InterfaceAlias
        InterfaceIndex = $profile.InterfaceIndex
        Profile = [string]$profile.NetworkCategory
        Ssid = ([string]$profile.Name).Trim()
        IPv4 = [string]$address[0].IPAddress
        PrefixLength = [int]$address[0].PrefixLength
        Gateway = [string]$gateway[0].NextHop
    }
}

function Assert-FirewallRule([string]$programPath) {
    $rules = @(Get-NetFirewallRule -DisplayName $firewallDisplayName -ErrorAction SilentlyContinue)
    if ($rules.Count -lt 1) {
        Stop-WithAction "The owner-approved firewall rule is absent or differs from its approved scope. Run the exact command below in Administrator PowerShell, then rerun this script:`n`nNew-NetFirewallRule -DisplayName '$firewallDisplayName' -Direction Inbound -Action Allow -Enabled True -Profile Public,Private -Program '$programPath' -Protocol TCP -LocalPort 8000 -LocalAddress Any -RemoteAddress LocalSubnet -InterfaceAlias 'Wi-Fi' -Description 'Owner-approved SmartNutri local demo API access from current Wi-Fi subnet only'"
    }
    $expectedProfiles = @('Private', 'Public')
    foreach ($rule in $rules) {
        $profiles = @(([string]$rule.Profile).Split(',') | ForEach-Object { $_.Trim() } | Sort-Object)
        if ($rule.Enabled -ne 'True' -or $rule.Action -ne 'Allow' -or
            $rule.Direction -ne 'Inbound' -or ($profiles -join ',') -ne ($expectedProfiles -join ',')) {
            Stop-WithAction 'A SmartNutri firewall entry is disabled or does not use exactly the approved Public/Private inbound allow profiles.'
        }
        $application = $rule | Get-NetFirewallApplicationFilter
        $ports = $rule | Get-NetFirewallPortFilter
        $addresses = $rule | Get-NetFirewallAddressFilter
        $interfaces = $rule | Get-NetFirewallInterfaceFilter
        $localPorts = @($ports.LocalPort | ForEach-Object { [string]$_ })
        $remotePorts = @($ports.RemotePort | ForEach-Object { [string]$_ })
        $remoteAddresses = @($addresses.RemoteAddress | ForEach-Object { [string]$_ })
        $localAddresses = @($addresses.LocalAddress | ForEach-Object { [string]$_ })
        $interfaceAliases = @($interfaces.InterfaceAlias | ForEach-Object { [string]$_ })
        $scopeOk = $application.Program -eq $programPath -and $ports.Protocol -eq 'TCP' -and
            $localPorts.Count -eq 1 -and $localPorts[0] -eq '8000' -and
            $remotePorts.Count -eq 1 -and $remotePorts[0] -eq 'Any' -and
            $remoteAddresses.Count -eq 1 -and $remoteAddresses[0] -eq 'LocalSubnet' -and
            $localAddresses.Count -eq 1 -and $localAddresses[0] -eq 'Any' -and
            $interfaceAliases.Count -eq 1 -and $interfaceAliases[0] -eq 'Wi-Fi'
        if (-not $scopeOk) {
            Stop-WithAction 'An existing SmartNutri firewall entry does not match the approved program, Wi-Fi interface, TCP 8000 and LocalSubnet scope. No firewall changes were made.'
        }
    }
}

function Assert-NoAdbReverse {
    $adb = Join-Path $env:LOCALAPPDATA 'Android\Sdk\platform-tools\adb.exe'
    if (-not (Test-Path -LiteralPath $adb)) { return }
    $devices = @(& $adb devices 2>$null | Select-String "`tdevice$")
    if ($devices.Count -eq 0) { return }
    $mappings = @(& $adb reverse --list 2>$null | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
    if ($mappings.Count -gt 0) {
        Stop-WithAction 'An adb reverse mapping exists. Remove it manually before wireless acceptance; this script will not alter adb mappings.'
    }
}

Push-Location $repositoryRoot
$previousSecret = $env:SMARTNUTRI_SCALE_SECRET
$offlineVariableNames = @('HF_HUB_OFFLINE', 'TRANSFORMERS_OFFLINE', 'ULTRALYTICS_OFFLINE', 'WANDB_DISABLED')
$previousOfflineValues = @{}
foreach ($name in $offlineVariableNames) { $previousOfflineValues[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
$backendProcess = $null
try {
    if (-not (Test-Path -LiteralPath $python)) { Stop-WithAction 'The verified repository venv is missing.' }
    if (-not (Test-Path -LiteralPath $privateEnv)) { Stop-WithAction 'Local HMAC configuration is missing at outputs\lan-demo-backend.env.' }

    if (-not (Test-Path -LiteralPath $firmwareSecrets)) {
        & (Join-Path $repositoryRoot 'scripts\configure-scale-wifi.ps1')
        if (-not (Test-Path -LiteralPath $firmwareSecrets)) {
            Stop-WithAction 'Local Wi-Fi configuration was not generated. No firmware was compiled or uploaded.'
        }
    }
    if (-not (Test-Path -LiteralPath $networkConfigPath)) {
        Stop-WithAction 'The local SSID allowlist is missing. Preserve the existing private firmware header and configure the local network allowlist before starting.'
    }
    if (-not (Test-Path -LiteralPath $liveConfigPath)) {
        $config = Read-FirstRunConfiguration
    } else {
        $config = Get-Content -LiteralPath $liveConfigPath -Raw | ConvertFrom-Json
        if ($config.schema_version -ne 1 -or $config.device_id -notmatch '^scale-[0-9a-fA-F]{12}$' -or
            [int]$config.camera_index -lt 0 -or $config.camera_backend -notin @('dshow', 'msmf') -or
            $config.camera_size -notin @('720p', '1080p')) {
            Stop-WithAction 'outputs\smartnutri-live-config.json is malformed; correct the local device and explicit camera settings.'
        }
    }

    $network = Get-Content -LiteralPath $networkConfigPath -Raw | ConvertFrom-Json
    if ($network.schema_version -ne 1 -or @($network.approved_ssids).Count -eq 0) {
        Stop-WithAction 'The local approved Wi-Fi SSID list is missing or malformed.'
    }
    $wifi = Get-CurrentWifiConfiguration
    if (@($network.approved_ssids) -notcontains $wifi.Ssid) {
        Stop-WithAction "The active Wi-Fi name '$($wifi.Ssid)' is not locally approved. Run scripts\configure-scale-wifi.ps1 to add the trusted network; no network settings were changed."
    }
    $subnetText = & $python -B -c "import ipaddress,sys; x=ipaddress.ip_interface(sys.argv[1]); print(x.network)" "$($wifi.IPv4)/$($wifi.PrefixLength)"
    if ($LASTEXITCODE -ne 0 -or -not $subnetText) { Stop-WithAction 'Could not derive the current Wi-Fi subnet.' }
    $subnet = [string]$subnetText | Select-Object -First 1
    if ($subnet -notmatch '^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)') {
        Stop-WithAction 'The Wi-Fi IPv4 subnet is not a private LAN accepted by the explicit demo runner.'
    }

    $expectedHash = $checkpointSha256.ToLowerInvariant()
    if (-not (Test-Path -LiteralPath $checkpoint)) { Stop-WithAction "The approved local $DetectorProfile checkpoint is missing." }
    if ($null -ne $checkpointBytes -and (Get-Item -LiteralPath $checkpoint).Length -ne $checkpointBytes) {
        Stop-WithAction 'The downloaded YOLOv8m OIV7 checkpoint size does not match its verified release asset.'
    }
    $actualHash = (Get-FileHash -LiteralPath $checkpoint -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualHash -ne $expectedHash) { Stop-WithAction "The approved $DetectorProfile checkpoint SHA-256 does not match." }
    if (-not (Test-Path -LiteralPath $database)) { Stop-WithAction 'The reviewed production nutrition database is missing; startup will not create a fixture database.' }

    $nutritionCheck = @'
import sqlite3, sys
from pathlib import Path
from backend.nutrition.fixed14_catalog import load_fixed14_catalog
db = Path(sys.argv[1]).resolve()
catalog = load_fixed14_catalog()
expected = {item["food_id"] for item in catalog["foods"]}
if len(expected) != 14:
    raise SystemExit("fixed-14 catalog integrity check failed")
connection = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)
try:
    integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        raise SystemExit("runtime database integrity check failed")
    covered = {row[0] for row in connection.execute(
        "SELECT DISTINCT f.food_id FROM taxonomy_foods f "
        "JOIN taxonomies t ON f.version=t.version AND f.source_mode=t.source_mode "
        "JOIN nutrition_records n ON n.food_id=f.food_id AND n.source_mode=f.source_mode "
        "WHERE f.source_mode='production' AND f.version='myfoodrepo-v2.1-83-supported-r1' "
        "AND t.reviewed_by IS NOT NULL AND n.verified=1 AND n.is_current=1")}
    missing = expected - covered
    if missing:
        raise SystemExit("runtime nutrition coverage incomplete")
finally:
    connection.close()
print("14/14 verified fixed-14 nutrition records and database integrity: PASS")
'@
    $nutritionCheck64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($nutritionCheck))
    & $python -B -c "exec(__import__('base64').b64decode('$nutritionCheck64'))" $database
    if ($LASTEXITCODE -ne 0) { Stop-WithAction 'Runtime nutrition or database verification failed.' }

    $environmentText = Get-Content -LiteralPath $privateEnv -Raw
    $secretMatch = [regex]::Match($environmentText, '(?m)^SMARTNUTRI_SCALE_SECRET\s*=\s*([0-9a-fA-F]{64})\s*$')
    if (-not $secretMatch.Success) { Stop-WithAction 'The local backend HMAC key is absent or malformed.' }
    $secretValue = $secretMatch.Groups[1].Value
    $firmwareText = Get-Content -LiteralPath $firmwareSecrets -Raw
    $firmwareSecretMatch = [regex]::Match($firmwareText, 'kScaleHmacSecretHex\s*=\s*"([0-9a-fA-F]{64})"')
    if (-not $firmwareSecretMatch.Success -or $firmwareSecretMatch.Groups[1].Value -cne $secretValue) {
        Stop-WithAction 'The local firmware and backend HMAC keys do not match. Secrets were not printed.'
    }
    $firmwareIpMatch = [regex]::Match($firmwareText, 'kBackendFallbackIp\s*=\s*"([0-9.]+)"')
    if (-not $firmwareIpMatch.Success -or $firmwareIpMatch.Groups[1].Value -ne $wifi.IPv4) {
        Stop-WithAction "Firmware backend IP does not match laptop Wi-Fi IPv4 $($wifi.IPv4). Rerun scripts\configure-scale-wifi.ps1 and upload the sketch again."
    }
    $environmentText = $null
    $firmwareText = $null

    $camera = @(Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object {
        $_.InstanceId -match 'VID_1BCF&PID_2284' -and $_.Status -eq 'OK'
    })
    if ($camera.Count -eq 0) {
        Stop-WithAction 'The previously identified external UVC webcam is not present. Connect the AW615 and rerun; camera capture remains explicit and session-scoped.'
    }

    Assert-FirewallRule $python
    Assert-NoAdbReverse

    $listener = @(Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue)
    if ($listener.Count -gt 0) {
        $pids = @($listener | Select-Object -ExpandProperty OwningProcess -Unique)
        Stop-WithAction "TCP 8000 already has a listener (PID $($pids -join ', ')). No process was stopped; inspect it before retrying to prevent duplicate backends."
    }

    $logStamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $stdoutLog = Join-Path $repositoryRoot "outputs\smartnutri-live-$logStamp.stdout.log"
    $stderrLog = Join-Path $repositoryRoot "outputs\smartnutri-live-$logStamp.stderr.log"
    $argumentValues = @(
        '-B', '-m', 'backend.api.live_runner',
        '--database', (Quote-ProcessArgument $database),
        '--scale-transport', 'wifi',
        '--device-id', [string]$config.device_id,
        '--lan-demo-http',
        '--lan-bind-host', $wifi.IPv4,
        '--lan-subnet', $subnet,
        '--http-port', [string]$port,
        '--camera-index', [string]$config.camera_index,
        '--camera-size', [string]$config.camera_size,
        '--backend', [string]$config.camera_backend,
        '--detector-profile', $DetectorProfile,
        '--change-threshold-g', '5',
        '--stability-tolerance-g', '2',
        '--stability-window-seconds', '7',
        '--stabilization-timeout-seconds', '30',
        '--assisted-demo', '--approve-assisted-demo-model'
    )
    $argumentLine = $argumentValues -join ' '
    $env:SMARTNUTRI_SCALE_SECRET = $secretValue
    $env:HF_HUB_OFFLINE = '1'
    $env:TRANSFORMERS_OFFLINE = '1'
    $env:ULTRALYTICS_OFFLINE = 'true'
    $env:WANDB_DISABLED = 'true'
    try {
        $backendProcess = Start-Process -FilePath $python -ArgumentList $argumentLine -WorkingDirectory $repositoryRoot `
            -PassThru -WindowStyle Hidden -RedirectStandardOutput $stdoutLog -RedirectStandardError $stderrLog
    } finally {
        $env:SMARTNUTRI_SCALE_SECRET = $previousSecret
        foreach ($name in $offlineVariableNames) {
            if ($null -eq $previousOfflineValues[$name]) { Remove-Item "Env:$name" -ErrorAction SilentlyContinue }
            else { [Environment]::SetEnvironmentVariable($name, $previousOfflineValues[$name], 'Process') }
        }
        $secretValue = $null
        $secretMatch = $null
        $firmwareSecretMatch = $null
    }

    $baseUrl = "http://$($wifi.IPv4):$port"
    $healthUrl = "$baseUrl/api/v1/health"
    $deadline = (Get-Date).AddSeconds(90)
    $health = $null
    while ((Get-Date) -lt $deadline) {
        if ($backendProcess.HasExited) {
            Stop-WithAction "Backend process exited during startup. Review its local logs: $stderrLog"
        }
        try {
            $health = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 2
            if ($health.api -eq 'available') { break }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    if (-not $health -or $health.api -ne 'available') {
        Stop-WithAction "Backend health did not become available within 90 seconds. Review local logs: $stderrLog"
    }

    $networkState = [ordered]@{
        schema_version = 1
        approved_ssids = @($network.approved_ssids)
        active_ssid = $wifi.Ssid
        interface = $wifi.InterfaceAlias
        interface_index = $wifi.InterfaceIndex
        profile = $wifi.Profile
        ipv4 = $wifi.IPv4
        subnet = $subnet
        gateway = $wifi.Gateway
        api_url = $baseUrl
        updated_at = [DateTimeOffset]::Now.ToString('o')
    }
    [System.IO.File]::WriteAllText($networkConfigPath, (($networkState | ConvertTo-Json -Depth 4) + [Environment]::NewLine), [System.Text.UTF8Encoding]::new($false))

    Write-Host "Backend: ready at $healthUrl (process $($backendProcess.Id))."
    Write-Host "Network: $($wifi.Ssid), $($wifi.InterfaceAlias), IPv4 $($wifi.IPv4)/$($wifi.PrefixLength), subnet $subnet, gateway $($wifi.Gateway), Windows profile $($wifi.Profile)."
    Write-Host "Model: $DetectorProfile checkpoint hash verified; detector state $($health.detector)."
    Write-Host 'Nutrition: all 14 existing sourced records and database integrity verified; the active model emits only its mapped subset.'
    Write-Host "Camera: explicit index $($config.camera_index), $($config.camera_backend), $($config.camera_size); UVC device present. Capture starts only when a scan session is explicitly started. Confirm the live frame covers the plate before food scans."
    Write-Host "Scale: $($health.scale). Wi-Fi transport only; no serial fallback was configured."
    Write-Host "Flutter endpoint for this session: $baseUrl (the app stores a configured origin securely)."
    Write-Host "Logs: $stdoutLog ; $stderrLog"
    if ($health.scale -ne 'ready') {
        Write-Warning 'Backend services are running, but scale readiness is not verified. Do not tare or scan until authenticated fresh calibrated telemetry reports ready.'
    }
    if ($health.detector -ne 'ready' -or $health.camera -ne 'configured') {
        Write-Warning 'The API is reachable, but model or camera readiness is incomplete.'
    }

    Write-Host 'Network guard: active. Keep this PowerShell window open while the demo runs.'
    Write-Host 'The backend will stop if Wi-Fi disconnects, the approved SSID changes, or its address changes.'
    while (-not $backendProcess.HasExited) {
        Start-Sleep -Milliseconds 500
        try {
            $currentWifi = Get-CurrentWifiConfiguration
        } catch {
            Stop-WithAction 'Wi-Fi is no longer available. The local backend will be stopped.'
        }
        if (@($network.approved_ssids) -notcontains $currentWifi.Ssid) {
            Stop-WithAction "Wi-Fi changed to an unapproved SSID '$($currentWifi.Ssid)'. The local backend will be stopped."
        }
        if ($currentWifi.InterfaceIndex -ne $wifi.InterfaceIndex -or
            $currentWifi.IPv4 -ne $wifi.IPv4 -or $currentWifi.Gateway -ne $wifi.Gateway) {
            Stop-WithAction 'The approved Wi-Fi address or gateway changed. The local backend will be stopped; rerun this script to bind to the current address.'
        }
    }
    Stop-WithAction 'The FastAPI process exited; the monitored demo has stopped.'
} catch {
    Stop-LocalBackend
    Write-Error $_
    exit 1
} finally {
    Stop-LocalBackend
    if ($previousSecret) { $env:SMARTNUTRI_SCALE_SECRET = $previousSecret }
    else { Remove-Item Env:SMARTNUTRI_SCALE_SECRET -ErrorAction SilentlyContinue }
    foreach ($name in $offlineVariableNames) {
        if ($null -eq $previousOfflineValues[$name]) { Remove-Item "Env:$name" -ErrorAction SilentlyContinue }
        else { [Environment]::SetEnvironmentVariable($name, $previousOfflineValues[$name], 'Process') }
    }
    Pop-Location
}
