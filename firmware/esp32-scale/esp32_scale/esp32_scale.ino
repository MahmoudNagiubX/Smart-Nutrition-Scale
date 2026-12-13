#include <Arduino.h>
#include <HTTPClient.h>
#include <Preferences.h>
#include <WiFi.h>
#include <WiFiMulti.h>
#include <cstring>

#include <cinttypes>
#include <cstdio>
#include <esp_system.h>
#include <psa/crypto.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>

#include "scale_controller.hpp"

struct ScaleWifiNetwork {
    const char* ssid;
    const char* password;
};

#if __has_include("scale_secrets.h")
#include "scale_secrets.h"
#define SN_SCALE_HAS_PRIVATE_WIFI_CONFIG 1
#else
#define SN_SCALE_HAS_PRIVATE_WIFI_CONFIG 0
static constexpr const char* kWifiSsid = "";
static constexpr const char* kWifiPassword = "";
static constexpr ScaleWifiNetwork kWifiNetworks[] = {{kWifiSsid, kWifiPassword}};
static constexpr size_t kWifiNetworkCount = 0;
static constexpr const char* kBackendFallbackIp = "";
static constexpr uint16_t kBackendPort = 8000;
static constexpr const char* kScaleHmacSecretHex = "";
#endif

// Owner reports a 38-pin ESP32-WROOM-32 and selects GPIO32/33 for HX711 DOUT/SCK.
// Carrier routing, voltage levels, and physical wiring have not been inspected.
constexpr uint8_t kHx711DoutPin = 32;
constexpr uint8_t kHx711SckPin = 33;
constexpr uint32_t kNoReadyTimeoutMs = 1500;  // provisional; adjust after bench characterization
constexpr uint32_t kTelemetryPollMs = 100;  // up to 10 fresh Wi-Fi sends per second
uint64_t bootId = 0;
uint64_t sequenceNumber = 0;
uint32_t lastMillis = 0;
uint64_t millisHighWord = 0;
uint64_t lastReport = 0;
bool emittedTimeout = false;
char device[32];
char latestTelemetry[512] = {};
uint64_t latestTelemetrySequence = UINT64_MAX;
portMUX_TYPE networkStateLock = portMUX_INITIALIZER_UNLOCKED;
char tareAckRequestId[33] = {};
char tareAckResult[49] = {};
char queuedTareRequestId[33] = {};

struct TareNetworkCommand {
    char requestId[33];
    char bootId[17];
};
QueueHandle_t tareCommandQueue = nullptr;
TaskHandle_t wifiTaskHandle = nullptr;
WiFiMulti wifiMulti;
IPAddress backendAddress;
bool backendAddressResolved = false;

String backendUrl(const char* path) {
    String value("http://");
    if (backendAddressResolved) value += backendAddress.toString();
    else value += kBackendFallbackIp;
    value += ':';
    value += String(kBackendPort);
    value += path;
    return value;
}

bool configureBackendAddress() {
    IPAddress configured;
    if (strlen(kBackendFallbackIp) > 0 && configured.fromString(kBackendFallbackIp) &&
        configured != IPAddress(0, 0, 0, 0)) {
        backendAddress = configured;
        backendAddressResolved = true;
        return true;
    }
    backendAddressResolved = false;
    return false;
}

bool validHex(const char* value, size_t expectedLength) {
    if (value == nullptr || strlen(value) != expectedLength) return false;
    for (size_t index = 0; index < expectedLength; ++index) {
        const char c = value[index];
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') ||
              (c >= 'A' && c <= 'F'))) return false;
    }
    return true;
}

bool secretBytes(uint8_t output[32]) {
    if (!validHex(kScaleHmacSecretHex, 64)) return false;
    for (size_t index = 0; index < 32; ++index) {
        const char high = kScaleHmacSecretHex[index * 2];
        const char low = kScaleHmacSecretHex[index * 2 + 1];
        const auto digit = [](char c) -> uint8_t {
            if (c >= '0' && c <= '9') return c - '0';
            if (c >= 'a' && c <= 'f') return c - 'a' + 10;
            return c - 'A' + 10;
        };
        output[index] = (digit(high) << 4) | digit(low);
    }
    return true;
}

bool hmacHex(const String& message, char output[65]) {
    uint8_t key[32];
    if (!secretBytes(key)) return false;
    if (psa_crypto_init() != PSA_SUCCESS) {
        memset(key, 0, sizeof(key));
        return false;
    }
    psa_key_attributes_t attributes = PSA_KEY_ATTRIBUTES_INIT;
    psa_set_key_type(&attributes, PSA_KEY_TYPE_HMAC);
    psa_set_key_bits(&attributes, sizeof(key) * 8);
    psa_set_key_usage_flags(&attributes, PSA_KEY_USAGE_SIGN_MESSAGE);
    psa_set_key_algorithm(&attributes, PSA_ALG_HMAC(PSA_ALG_SHA_256));
    psa_key_id_t keyId = 0;
    psa_status_t status = psa_import_key(&attributes, key, sizeof(key), &keyId);
    psa_reset_key_attributes(&attributes);
    uint8_t result[32];
    size_t resultLength = 0;
    if (status == PSA_SUCCESS) {
        status = psa_mac_compute(keyId, PSA_ALG_HMAC(PSA_ALG_SHA_256),
            reinterpret_cast<const uint8_t*>(message.c_str()), message.length(),
            result, sizeof(result), &resultLength);
        psa_destroy_key(keyId);
    }
    if (status != PSA_SUCCESS || resultLength != sizeof(result)) {
        memset(key, 0, sizeof(key));
        return false;
    }
    memset(key, 0, sizeof(key));
    for (size_t index = 0; index < sizeof(result); ++index)
        snprintf(output + index * 2, 3, "%02x", result[index]);
    output[64] = 0;
    memset(result, 0, sizeof(result));
    return true;
}

bool jsonStringValue(const String& json, const char* key, char* output, size_t capacity) {
    String marker("\"");
    marker += key;
    marker += "\":\"";
    const int start = json.indexOf(marker);
    if (start < 0 || capacity < 2) return false;
    const int valueStart = start + marker.length();
    const int end = json.indexOf('"', valueStart);
    if (end < valueStart || static_cast<size_t>(end - valueStart) >= capacity) return false;
    const size_t length = static_cast<size_t>(end - valueStart);
    memcpy(output, json.c_str() + valueStart, length);
    output[length] = 0;
    return true;
}

bool fetchChallenge(char nonce[65]) {
    String url = backendUrl("/api/v1/scale/challenge?device_id=");
    url += device;
    HTTPClient http;
    if (!http.begin(url)) return false;
    http.setConnectTimeout(800);
    http.setTimeout(800);
    const int status = http.GET();
    const String body = status == HTTP_CODE_OK ? http.getString() : String();
    http.end();
    return status == HTTP_CODE_OK && body.length() <= 256 &&
        jsonStringValue(body, "nonce", nonce, 65) && validHex(nonce, 64);
}

void copyLatestTelemetry(char output[sizeof(latestTelemetry)], uint64_t& sequence) {
    portENTER_CRITICAL(&networkStateLock);
    memcpy(output, latestTelemetry, sizeof(latestTelemetry));
    sequence = latestTelemetrySequence;
    portEXIT_CRITICAL(&networkStateLock);
}

void copyTareAcknowledgement(char requestId[33], char result[49]) {
    portENTER_CRITICAL(&networkStateLock);
    memcpy(requestId, tareAckRequestId, sizeof(tareAckRequestId));
    memcpy(result, tareAckResult, sizeof(tareAckResult));
    portEXIT_CRITICAL(&networkStateLock);
}

bool verifyResponse(const String& nonce, const String& body, const String& signature) {
    if (!validHex(signature.c_str(), 64)) return false;
    String canonical("SN-SCALE-V1\nRESPONSE\n");
    canonical += nonce;
    canonical += '\n';
    canonical += body;
    char expected[65];
    return hmacHex(canonical, expected) && signature.equalsIgnoreCase(expected);
}

bool postTelemetry(const char* payload, uint64_t sequence, char nonce[65], uint64_t& postedSequence) {
    if (!nonce[0]) return false;
    const char* bodyDeviceId = device;
    char ackId[33] = {};
    char ackResult[49] = {};
    copyTareAcknowledgement(ackId, ackResult);
    String canonical("SN-SCALE-V1\nPOST\n/api/v1/scale/telemetry\n");
    canonical += nonce;
    canonical += '\n';
    canonical += bodyDeviceId;
    canonical += '\n';
    canonical += ackId;
    canonical += '\n';
    canonical += ackResult;
    canonical += '\n';
    canonical += payload;
    char signature[65];
    if (!hmacHex(canonical, signature)) return false;

    HTTPClient http;
    if (!http.begin(backendUrl("/api/v1/scale/telemetry"))) return false;
    const char* responseHeaders[] = {"X-SN-Response-Signature"};
    http.collectHeaders(responseHeaders, 1);
    http.setConnectTimeout(800);
    http.setTimeout(800);
    http.addHeader("Content-Type", "application/json");
    http.addHeader("X-SN-Device-Id", device);
    http.addHeader("X-SN-Nonce", nonce);
    http.addHeader("X-SN-Signature", signature);
    if (ackId[0]) {
        http.addHeader("X-SN-Ack-Id", ackId);
        http.addHeader("X-SN-Ack-Result", ackResult);
    }
    const int status = http.POST(reinterpret_cast<uint8_t*>(const_cast<char*>(payload)), strlen(payload));
    const String response = status == HTTP_CODE_OK ? http.getString() : String();
    const String responseHmac = status == HTTP_CODE_OK ? http.header("X-SN-Response-Signature") : String();
    http.end();
    postedSequence = sequence;
    if (status != HTTP_CODE_OK || response.length() > 1024 ||
        !verifyResponse(String(nonce), response, responseHmac)) {
        nonce[0] = 0;
        return false;
    }

    char nextNonce[65] = {};
    if (!jsonStringValue(response, "next_nonce", nextNonce, sizeof(nextNonce)) || !validHex(nextNonce, 64)) {
        nonce[0] = 0;
        return false;
    }
    memcpy(nonce, nextNonce, sizeof(nextNonce));
    if (ackId[0]) {
        char acceptedAck[33] = {};
        if (jsonStringValue(response, "acknowledged_tare_request_id", acceptedAck, sizeof(acceptedAck)) &&
            strcmp(acceptedAck, ackId) == 0) {
            portENTER_CRITICAL(&networkStateLock);
            if (strcmp(tareAckRequestId, ackId) == 0) {
                memset(tareAckRequestId, 0, sizeof(tareAckRequestId));
                memset(tareAckResult, 0, sizeof(tareAckResult));
            }
            portEXIT_CRITICAL(&networkStateLock);
        }
    }

    if (response.indexOf("\"name\":\"TARE EMPTY\"") >= 0) {
        TareNetworkCommand command{};
        char commandName[32] = {};
        char commandBoot[17] = {};
        char currentBoot[17] = {};
        snprintf(currentBoot, sizeof(currentBoot), "%016" PRIx64, bootId);
        if (jsonStringValue(response, "name", commandName, sizeof(commandName)) &&
            strcmp(commandName, "TARE EMPTY") == 0 &&
            jsonStringValue(response, "request_id", command.requestId, sizeof(command.requestId)) &&
            validHex(command.requestId, 32) &&
            jsonStringValue(response, "boot_id", commandBoot, sizeof(commandBoot)) &&
            strcmp(commandBoot, currentBoot) == 0) {
            memcpy(command.bootId, commandBoot, sizeof(command.bootId));
            portENTER_CRITICAL(&networkStateLock);
            const bool duplicate = strcmp(queuedTareRequestId, command.requestId) == 0;
            portEXIT_CRITICAL(&networkStateLock);
            if (!duplicate && tareCommandQueue != nullptr && xQueueSend(tareCommandQueue, &command, 0) == pdTRUE) {
                portENTER_CRITICAL(&networkStateLock);
                memcpy(queuedTareRequestId, command.requestId, sizeof(queuedTareRequestId));
                portEXIT_CRITICAL(&networkStateLock);
            }
        }
    }
    return true;
}

void wifiWorker(void*) {
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    uint32_t reconnectDelay = 1000;
    uint32_t nextReconnectAt = 0;
    uint32_t backendRetryDelay = 500;
    uint32_t nextBackendAttemptAt = 0;
    uint64_t lastAttemptedSequence = UINT64_MAX;
    char nonce[65] = {};
    for (size_t index = 0; index < kWifiNetworkCount; ++index) {
        if (kWifiNetworks[index].ssid[0] && kWifiNetworks[index].password[0])
            wifiMulti.addAP(kWifiNetworks[index].ssid, kWifiNetworks[index].password);
    }
    for (;;) {
        if (WiFi.status() != WL_CONNECTED) {
            nonce[0] = 0;
            backendAddressResolved = false;
            const uint32_t now = millis();
            if (static_cast<int32_t>(now - nextReconnectAt) >= 0) {
                wifiMulti.run();
                nextReconnectAt = now + reconnectDelay;
                reconnectDelay = reconnectDelay < 16000 ? reconnectDelay * 2 : 30000;
            }
            vTaskDelay(pdMS_TO_TICKS(250));
            continue;
        }
        reconnectDelay = 1000;
        if (static_cast<int32_t>(millis() - nextBackendAttemptAt) < 0) {
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }
        if (!backendAddressResolved && !configureBackendAddress()) {
            nextBackendAttemptAt = millis() + backendRetryDelay;
            backendRetryDelay = backendRetryDelay < 4000 ? backendRetryDelay * 2 : 5000;
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }
        if (!nonce[0] && !fetchChallenge(nonce)) {
            backendAddressResolved = false;
            nextBackendAttemptAt = millis() + backendRetryDelay;
            backendRetryDelay = backendRetryDelay < 4000 ? backendRetryDelay * 2 : 5000;
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }
        char payload[sizeof(latestTelemetry)] = {};
        uint64_t sequence = UINT64_MAX;
        copyLatestTelemetry(payload, sequence);
        if (!payload[0] || sequence == UINT64_MAX || sequence == lastAttemptedSequence) {
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }
        uint64_t attempted = sequence;
        const bool accepted = postTelemetry(payload, sequence, nonce, attempted);
        lastAttemptedSequence = attempted;
        if (accepted) {
            backendRetryDelay = 500;
            nextBackendAttemptAt = millis();
        } else {
            backendAddressResolved = false;
            nextBackendAttemptAt = millis() + backendRetryDelay;
            backendRetryDelay = backendRetryDelay < 4000 ? backendRetryDelay * 2 : 5000;
        }
        vTaskDelay(pdMS_TO_TICKS(kTelemetryPollMs));
    }
}

uint64_t monotonicMillis() {
    const uint32_t now = millis();
    if (now < lastMillis) {
        millisHighWord += (static_cast<uint64_t>(1) << 32);
    }
    lastMillis = now;
    return millisHighWord | now;
}

using namespace scale_logic;
Preferences storage;
ScaleController<Preferences> scale(storage);
portMUX_TYPE clockLock = portMUX_INITIALIZER_UNLOCKED;

bool tryReadHx711(int32_t& signedCounts) {
    if (digitalRead(kHx711DoutPin) != LOW) {
        return false;
    }
    uint32_t raw = 0;
    portENTER_CRITICAL(&clockLock);
    for (uint8_t bit = 0; bit < 24; ++bit) {
        digitalWrite(kHx711SckPin, HIGH);
        delayMicroseconds(1);
        raw = (raw << 1) | (digitalRead(kHx711DoutPin) == HIGH ? 1u : 0u);
        digitalWrite(kHx711SckPin, LOW);
        delayMicroseconds(1);
    }
    // 25th pulse selects channel A, gain 128 for the next conversion.
    digitalWrite(kHx711SckPin, HIGH);
    delayMicroseconds(1);
    digitalWrite(kHx711SckPin, LOW);
    delayMicroseconds(1);
    portEXIT_CRITICAL(&clockLock);
    signedCounts = scale_logic::sign_extend_hx711(raw);
    return true;
}

void fault(const char* code, uint64_t now) {
    scale.invalidateSession();
    if (emittedTimeout) return;
    emittedTimeout = true;
    Serial.printf("{\"schema_version\":1,\"device_id\":\"%s\",\"boot_id\":\"%016" PRIx64
                  "\",\"sequence\":%" PRIu64 ",\"device_monotonic_ms\":%" PRIu64
                  ",\"status\":\"error\",\"error\":{\"code\":\"%s\",\"message\":\"Check scale and restart session\"}}\n",
                  device, bootId, sequenceNumber++, now, code);
}

void serviceCommands(uint64_t now) {
    static char line[64];
    static size_t used = 0;
    static bool discard = false;
    static uint64_t started = 0;
    if (used && now - started > 2000) discard = true;
    for (unsigned n = 0; n < 64 && Serial.available(); ++n) {
        const int c = Serial.read();
        if (c == '\n' || c == '\r') {
            if (!used && !discard) continue;
            line[used] = 0;
            const char* result = discard ? "invalid_line" : scale.command(line, now, esp_random());
            if (!discard && scale.calibrationDiagnosticAvailable) {
                const int32_t measuredMilligrams = static_cast<int32_t>(
                    scale.lastCheckMeasuredGrams * 1000.0 + 0.5);
                const int32_t errorMilligrams = static_cast<int32_t>(
                    scale.lastCheckErrorGrams >= 0.0
                        ? scale.lastCheckErrorGrams * 1000.0 + 0.5
                        : scale.lastCheckErrorGrams * 1000.0 - 0.5);
                Serial.printf("{\"reply\":\"%s\",\"device_id\":\"%s\",\"stage\":%u,\"date\":%u,\"version\":%u,"
                              "\"factor_microcounts_per_gram\":%" PRIu64 ",\"reference_mass_g\":%u,"
                              "\"measured_mass_mg\":%" PRId32 ",\"error_mg\":%" PRId32 "}\n",
                              result, device, unsigned(scale.stage), unsigned(scale.saved.date),
                              unsigned(scale.saved.version), scale.lastCalibrationFactorMicro,
                              unsigned(scale.lastCheckReferenceGrams), measuredMilligrams, errorMilligrams);
            } else {
                Serial.printf("{\"reply\":\"%s\",\"device_id\":\"%s\",\"stage\":%u,\"date\":%u,\"version\":%u}\n",
                              result, device, unsigned(scale.stage), unsigned(scale.saved.date),
                              unsigned(scale.saved.version));
            }
            used = 0;
            discard = false;
            break;
        }
        if (!used) started = now;
        if (c < 32 || c > 126 || used >= sizeof(line) - 1) discard = true;
        else if (!discard) line[used++] = char(c);
    }
}

void publishSample(uint64_t now) {
    if (now - lastReport < 100) return;
    lastReport = now;
    char counts[32] = "null", grams[40] = "null", version[32] = "null";
    const char* state = "unknown";
    const char* status = scale.invalidRecord ? "invalid" : "missing";
    if (scale.filteredReady) snprintf(counts, sizeof(counts), "%.3f", scale.filtered);
    if (scale.calibration.valid && scale.filteredReady && !scale.stage) {
        status = "valid";
        snprintf(version, sizeof(version), "\"cal-%08x\"", unsigned(scale.saved.version));
        // During session-tare verification, keep reporting the real calibrated
        // net value and calibration version. It is not yet a stable tare result.
        snprintf(grams, sizeof(grams), "%.3f", scale.tare.apply(scale.gross));
        const auto stability = scale.pendingZero ? StabilityState::Warming : scale.massWindow.state_at(now);
        state = stability == StabilityState::Stable ? "stable" :
                stability == StabilityState::Unstable ? "unstable" : "warming";
    }
    char payload[sizeof(latestTelemetry)] = {};
    const uint64_t sequence = sequenceNumber++;
    snprintf(payload, sizeof(payload), "{\"schema_version\":1,\"device_id\":\"%s\",\"boot_id\":\"%016" PRIx64
             "\",\"sequence\":%" PRIu64 ",\"device_monotonic_ms\":%" PRIu64
             ",\"raw_counts\":%" PRId32 ",\"filtered_counts\":%s,\"calibrated_grams\":%s,"
             "\"stability_state\":\"%s\",\"calibration_status\":\"%s\",\"calibration_version\":%s,"
             "\"tare_status\":\"%s\",\"status\":\"ok\",\"error\":null}",
             device, bootId, sequence, now, scale.latestRaw, counts, grams, state,
             status, version, scale.tare.valid && !scale.pendingZero && scale.filteredReady ? "tared" : "not_tared");
    Serial.println(payload);
    portENTER_CRITICAL(&networkStateLock);
    strncpy(latestTelemetry, payload, sizeof(latestTelemetry) - 1);
    latestTelemetrySequence = sequence;
    portEXIT_CRITICAL(&networkStateLock);
}

void serviceNetworkTare(uint64_t now) {
    if (tareCommandQueue == nullptr) return;
    TareNetworkCommand command{};
    if (xQueueReceive(tareCommandQueue, &command, 0) != pdTRUE) return;
    char currentBoot[17] = {};
    snprintf(currentBoot, sizeof(currentBoot), "%016" PRIx64, bootId);
    if (strcmp(command.bootId, currentBoot) != 0 || !validHex(command.requestId, 32)) return;
    const char* result = scale.command("TARE EMPTY", now, esp_random());
    portENTER_CRITICAL(&networkStateLock);
    strncpy(tareAckRequestId, command.requestId, sizeof(tareAckRequestId) - 1);
    strncpy(tareAckResult, result, sizeof(tareAckResult) - 1);
    portEXIT_CRITICAL(&networkStateLock);
}

void setup() {
    Serial.begin(115200);
    pinMode(kHx711DoutPin, INPUT_PULLUP);
    pinMode(kHx711SckPin, OUTPUT);
    digitalWrite(kHx711SckPin, LOW);
    scale.chip = ESP.getEfuseMac();
    snprintf(device, sizeof(device), "scale-%012" PRIx64, scale.chip);
    bootId = (static_cast<uint64_t>(esp_random()) << 32) | esp_random();
    scale.storageReady = storage.begin("sn-scale", false);
    scale.invalidRecord = !scale.storageReady || (storage.isKey("refs") && !scale.readRecord(scale.saved, scale.calibration));
    scale.lastSampleExtendedMs = monotonicMillis();
#if SN_SCALE_HAS_PRIVATE_WIFI_CONFIG
    uint8_t hmacKeyCheck[32];
    bool wifiNetworksValid = false;
    for (size_t index = 0; index < kWifiNetworkCount; ++index) {
        if (kWifiNetworks[index].ssid != nullptr && kWifiNetworks[index].password != nullptr &&
            strlen(kWifiNetworks[index].ssid) > 0 && strlen(kWifiNetworks[index].password) > 0)
            wifiNetworksValid = true;
    }
    IPAddress configuredBackendAddress;
    const bool backendIpValid = strlen(kBackendFallbackIp) > 0 &&
        configuredBackendAddress.fromString(kBackendFallbackIp) &&
        configuredBackendAddress != IPAddress(0, 0, 0, 0);
    const bool wifiConfigValid = wifiNetworksValid && backendIpValid && secretBytes(hmacKeyCheck);
    memset(hmacKeyCheck, 0, sizeof(hmacKeyCheck));
    if (wifiConfigValid) {
        tareCommandQueue = xQueueCreate(1, sizeof(TareNetworkCommand));
        if (tareCommandQueue != nullptr && xTaskCreatePinnedToCore(
                wifiWorker, "smartnutri_wifi", 8192, nullptr, 1, &wifiTaskHandle, 0) == pdPASS) {
            Serial.println("{\"transport\":\"wifi_lan_demo\",\"state\":\"starting\"}");
        } else {
            Serial.println("{\"transport\":\"wifi_lan_demo\",\"state\":\"task_unavailable\"}");
        }
    } else {
        Serial.println("{\"transport\":\"wifi_lan_demo\",\"state\":\"private_config_required\"}");
    }
#else
    Serial.println("{\"transport\":\"wifi_lan_demo\",\"state\":\"create_ignored_scale_secrets_h\"}");
#endif
}

void loop() {
    const uint64_t now = monotonicMillis();
    scale.tick(now);
    if (now - scale.lastSampleExtendedMs >= kNoReadyTimeoutMs) fault("hx711_timeout", now);
    int32_t raw;
    if (tryReadHx711(raw)) {
        if (digitalRead(kHx711DoutPin) == LOW || raw <= -8388608 || raw >= 8388607) {
            fault("hx711_invalid", now);
            serviceNetworkTare(now);
            serviceCommands(now);
            delay(2);
            return;
        }
        if (!scale.sample(raw, now)) {
            fault("load_or_zero_invalid", now);
            serviceNetworkTare(now);
            serviceCommands(now);
            return;
        }
        if (scale.filteredReady) emittedTimeout = false;
        if (!emittedTimeout) publishSample(now);
    }
    serviceNetworkTare(now);
    serviceCommands(now);
    delay(1);
}
