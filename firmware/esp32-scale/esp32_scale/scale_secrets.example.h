#pragma once

// Copy this file to scale_secrets.h and fill it on the scale workstation.
// scale_secrets.h is ignored by Git. Never commit Wi-Fi or HMAC credentials.
static constexpr const char* kWifiSsid = "YOUR_2_4_GHZ_WIFI_NAME";
static constexpr const char* kWifiPassword = "YOUR_WIFI_PASSWORD";
static constexpr const char* kBackendHost = "192.168.1.20";  // Laptop's private Wi-Fi IPv4 address.
static constexpr uint16_t kBackendPort = 8000;
static constexpr const char* kScaleHmacSecretHex = "REPLACE_WITH_64_HEX_CHARACTERS";
