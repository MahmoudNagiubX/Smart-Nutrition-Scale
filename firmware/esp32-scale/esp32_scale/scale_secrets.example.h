#pragma once

// Copy this file to scale_secrets.h and fill it on the scale workstation.
// scale_secrets.h is ignored by Git. Never commit Wi-Fi or HMAC credentials.
static constexpr ScaleWifiNetwork kWifiNetworks[] = {
    {"Galaxy", "REPLACE_WITH_LOCAL_GALAXY_PASSWORD"},
};
static constexpr size_t kWifiNetworkCount = sizeof(kWifiNetworks) / sizeof(kWifiNetworks[0]);
static constexpr const char* kBackendFallbackIp = "";  // Current laptop Wi-Fi IPv4, e.g. 10.0.0.10.
static constexpr uint16_t kBackendPort = 8000;
static constexpr const char* kScaleHmacSecretHex = "REPLACE_WITH_64_HEX_CHARACTERS";
