[CmdletBinding()]
param(
    [switch]$ReplaceGeneratedConfig
)

$ErrorActionPreference = 'Stop'
$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$envPath = Join-Path $repositoryRoot 'outputs\lan-demo-backend.env'
$headerPath = Join-Path $repositoryRoot 'firmware\esp32-scale\esp32_scale\scale_secrets.h'
$networkConfigPath = Join-Path $repositoryRoot 'outputs\smartnutri-local-network.json'

if (Test-Path -LiteralPath $headerPath) {
    if (-not $ReplaceGeneratedConfig) {
        throw 'Private firmware configuration already exists. To repair or replace the helper-generated file, rerun with -ReplaceGeneratedConfig.'
    }
    $existingHeader = Get-Content -LiteralPath $headerPath -Raw
    if ($existingHeader -notmatch 'Generated locally by scripts/configure-scale-wifi\.ps1') {
        throw 'The existing firmware header is not recognized as helper-generated; it was preserved.'
    }
    $existingHeader = $null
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

function Read-WifiPassword([string]$label) {
    $securePassword = Read-Host "$label password" -AsSecureString
    $passwordPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
    try {
        $password = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordPointer)
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordPointer)
    }
    if ([string]::IsNullOrEmpty($password)) { throw "$label password cannot be empty." }
    return $password
}

$hotspotSsid = 'Galaxy'
$hotspotPassword = Read-WifiPassword 'Galaxy A54 hotspot Wi-Fi'
$networks = @([pscustomobject]@{ Ssid = $hotspotSsid; Password = $hotspotPassword })

$wifiConfig = Get-NetIPConfiguration -InterfaceAlias 'Wi-Fi' -ErrorAction SilentlyContinue
$fallbackIp = ''
if ($wifiConfig -and $wifiConfig.IPv4Address) {
    $fallbackIp = [string]$wifiConfig.IPv4Address[0].IPAddress
}
$parsedBackendIp = $null
if (-not [System.Net.IPAddress]::TryParse($fallbackIp, [ref]$parsedBackendIp) -or
    $parsedBackendIp.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork -or
    $parsedBackendIp.ToString().StartsWith('169.254.')) {
    throw 'Connect the laptop to the Galaxy hotspot and confirm it has a Wi-Fi IPv4 address before provisioning.'
}

$headerLines = [System.Collections.Generic.List[string]]::new()
$headerLines.Add('#pragma once')
$headerLines.Add('')
$headerLines.Add('// Generated locally by scripts/configure-scale-wifi.ps1. This file is ignored by Git.')
$headerLines.Add('static constexpr ScaleWifiNetwork kWifiNetworks[] = {')
foreach ($network in $networks) {
    $headerLines.Add('    {' + (ConvertTo-CppStringLiteral $network.Ssid) + ', ' + (ConvertTo-CppStringLiteral $network.Password) + '},')
}
$headerLines.Add('};')
$headerLines.Add('static constexpr size_t kWifiNetworkCount = sizeof(kWifiNetworks) / sizeof(kWifiNetworks[0]);')
$headerLines.Add("static constexpr const char* kBackendFallbackIp = $(ConvertTo-CppStringLiteral $fallbackIp);")
$headerLines.Add('static constexpr uint16_t kBackendPort = 8000;')
$headerLines.Add("static constexpr const char* kScaleHmacSecretHex = $(ConvertTo-CppStringLiteral $hmacSecret);")
$headerLines.Add('')
$header = [string]::Join([Environment]::NewLine, $headerLines)
[System.IO.File]::WriteAllText($headerPath, $header, [System.Text.UTF8Encoding]::new($false))

$networkConfig = [ordered]@{
    schema_version = 1
    approved_ssids = @('Galaxy')
    backend_ipv4 = $fallbackIp
}
$json = $networkConfig | ConvertTo-Json -Depth 4
[System.IO.File]::WriteAllText($networkConfigPath, $json + [Environment]::NewLine, [System.Text.UTF8Encoding]::new($false))

$hotspotPassword = $null
$hmacSecret = $null

Write-Host 'Generated ignored local ESP32 Wi-Fi/HMAC configuration for the Galaxy hotspot only.'
Write-Host 'Credentials were not printed. Compile/upload the existing sketch manually in Arduino IDE.'
Write-Host "Direct ESP32 backend: http://$($fallbackIp):8000. If this laptop IP changes, rerun this helper and upload the sketch again."
