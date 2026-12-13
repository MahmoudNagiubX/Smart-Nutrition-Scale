#pragma once

// Copy this file to scale_secrets.h and fill it on the scale workstation.
// scale_secrets.h is ignored by Git. Never commit Wi-Fi or HMAC credentials.
static constexpr ScaleWifiNetwork kWifiNetworks[] = {
    {"YOUR_A54_HOTSPOT_2_4_GHZ_NAME", "YOUR_A54_HOTSPOT_PASSWORD"},
    {"YOUR_HOME_2_4_GHZ_WIFI_NAME", "YOUR_HOME_WIFI_PASSWORD"},
};
static constexpr size_t kWifiNetworkCount = sizeof(kWifiNetworks) / sizeof(kWifiNetworks[0]);
static constexpr const char* kBackendHost = "NIGHTFURY";  // Laptop hostname; queried through mDNS.
static constexpr const char* kBackendFallbackIp = "";  // Optional current laptop IPv4 fallback.
static constexpr uint16_t kBackendPort = 8000;
static constexpr const char* kScaleHmacSecretHex = "REPLACE_WITH_64_HEX_CHARACTERS";
