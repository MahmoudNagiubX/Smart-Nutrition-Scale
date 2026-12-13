[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$envPath = Join-Path $repositoryRoot 'outputs\lan-demo-backend.env'
$headerPath = Join-Path $repositoryRoot 'firmware\esp32-scale\esp32_scale\scale_secrets.h'
$networkConfigPath = Join-Path $repositoryRoot 'outputs\smartnutri-local-network.json'

if (Test-Path -LiteralPath $headerPath) {
    throw 'Private firmware configuration already exists. Preserve it and edit it locally instead of overwriting it.'
}
if (-not (Test-Path -LiteralPath $envPath)) {
    throw 'The ignored outputs\lan-demo-backend.env file is missing; configure the backend HMAC key first.'
}

$secretLine = Get-Content -LiteralPath $envPath | Where-Object { $_ -match '^SMARTNUTRI_SCALE_SECRET=' } | Select-Object -First 1
if (-not $secretLine) { throw 'The local backend HMAC key is missing.' }
$hmacSecret = $secretLine.Substring('SMARTNUTRI_SCALE_SECRET='.Length).Trim().Trim('"')
if ($hmacSecret -notmatch '^[0-9a-fA-F]{64}$') { throw 'The local backend HMAC key must be 64 hexadecimal characters.' }

function ConvertTo-CppStringLiteral([string]$value) {
    $escaped = $value.Replace('\', '\\').Replace('"', '\"').Replace("`r", '\r').Replace("`n", '\n')
    return '"' + $escaped + '"'
}

function Read-WifiCredential([string]$label) {
    $ssid = (Read-Host "$label SSID (2.4 GHz)").Trim()
    if ([string]::IsNullOrWhiteSpace($ssid)) { throw "$label SSID is required." }
    $securePassword = Read-Host "$label Wi-Fi password" -AsSecureString
    $passwordPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
    try {
        $password = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordPointer)
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordPointer)
    }
    if ([string]::IsNullOrEmpty($password)) { throw "$label password cannot be empty." }
    return [pscustomobject]@{ Ssid = $ssid; Password = $password }
}

$hotspot = Read-WifiCredential 'A54 hotspot'
$homeSsid = (Read-Host 'Optional trusted home 2.4 GHz SSID (leave blank to add later)').Trim()
$networks = @($hotspot)
if (-not [string]::IsNullOrWhiteSpace($homeSsid)) {
    $secureHomePassword = Read-Host 'Home Wi-Fi password' -AsSecureString
    $passwordPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureHomePassword)
    try {
        $homePassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordPointer)
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordPointer)
    }
    if ([string]::IsNullOrEmpty($homePassword)) { throw 'Home Wi-Fi password cannot be empty.' }
    $networks += [pscustomobject]@{ Ssid = $homeSsid; Password = $homePassword }
}

$fallbackIp = ''
$wifiConfig = Get-NetIPConfiguration -InterfaceAlias 'Wi-Fi' -ErrorAction SilentlyContinue
if ($wifiConfig -and $wifiConfig.IPv4Address) {
    $fallbackIp = [string]$wifiConfig.IPv4Address[0].IPAddress
}
$backendHost = [string]$env:COMPUTERNAME
if ([string]::IsNullOrWhiteSpace($backendHost)) { throw 'The Windows laptop hostname is unavailable.' }

$networkLines = foreach ($network in $networks) {
    '    {' + (ConvertTo-CppStringLiteral $network.Ssid) + ', ' + (ConvertTo-CppStringLiteral $network.Password) + '},'
}
$header = @(
    '#pragma once',
    '',
    '// Generated locally by scripts/configure-scale-wifi.ps1. This file is ignored by Git.',
    'static constexpr ScaleWifiNetwork kWifiNetworks[] = {',
    $networkLines,
    '};',
    'static constexpr size_t kWifiNetworkCount = sizeof(kWifiNetworks) / sizeof(kWifiNetworks[0]);',
    "static constexpr const char* kBackendHost = $(ConvertTo-CppStringLiteral $backendHost);",
    "static constexpr const char* kBackendFallbackIp = $(ConvertTo-CppStringLiteral $fallbackIp);",
    'static constexpr uint16_t kBackendPort = 8000;',
    "static constexpr const char* kScaleHmacSecretHex = $(ConvertTo-CppStringLiteral $hmacSecret);",
    ''
) -join [Environment]::NewLine
[System.IO.File]::WriteAllText($headerPath, $header, [System.Text.UTF8Encoding]::new($false))

$networkConfig = [ordered]@{
    schema_version = 1
    approved_ssids = @($networks | ForEach-Object { $_.Ssid })
    backend_hostname = $backendHost
    backend_fallback_ip = $fallbackIp
}
$json = $networkConfig | ConvertTo-Json -Depth 4
[System.IO.File]::WriteAllText($networkConfigPath, $json + [Environment]::NewLine, [System.Text.UTF8Encoding]::new($false))

foreach ($network in $networks) {
    $network.Password = $null
}
$homePassword = $null
$hotspot.Password = $null
$hmacSecret = $null

Write-Host 'Generated ignored local ESP32 Wi-Fi/HMAC configuration and SSID allowlist.'
Write-Host 'Credentials were not printed. Compile/upload the existing sketch manually in Arduino IDE.'
Write-Host "Hostname discovery target: $backendHost.local; current IP fallback: $(if ($fallbackIp) { $fallbackIp } else { 'not available' })."
