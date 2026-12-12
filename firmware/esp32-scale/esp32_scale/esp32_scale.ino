#include <Arduino.h>
#include <Preferences.h>
#include <cstring>

#include <cinttypes>
#include <cstdio>
#include <esp_system.h>

#include "scale_controller.hpp"

// Conditional ESP32-WROOM candidate only. These plan-provided GPIO candidates
// have not been checked against a physical board or HX711 carrier; do not flash
// or wire this build until the owner confirms the exact revisions and setup.
constexpr uint8_t kHx711DoutPin = 32;
constexpr uint8_t kHx711SckPin = 33;
constexpr uint32_t kNoReadyTimeoutMs = 1500;  // provisional; adjust after bench characterization
uint64_t bootId = 0;
uint64_t sequenceNumber = 0;
uint32_t lastMillis = 0;
uint64_t millisHighWord = 0;
uint64_t lastReport = 0;
bool emittedTimeout = false;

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
char device[32];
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
            Serial.printf("{\"reply\":\"%s\",\"device_id\":\"%s\",\"stage\":%u,\"date\":%u,\"version\":%u}\n",
                          result, device, unsigned(scale.stage), unsigned(scale.saved.date), unsigned(scale.saved.version));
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
    if (scale.calibration.valid && scale.filteredReady && !scale.stage && !scale.pendingZero) {
        status = "valid";
        snprintf(grams, sizeof(grams), "%.3f", scale.tare.apply(scale.gross));
        snprintf(version, sizeof(version), "\"cal-%08x\"", unsigned(scale.saved.version));
        const auto stability = scale.massWindow.state_at(now);
        state = stability == StabilityState::Stable ? "stable" :
                stability == StabilityState::Unstable ? "unstable" : "warming";
    }
    Serial.printf("{\"schema_version\":1,\"device_id\":\"%s\",\"boot_id\":\"%016" PRIx64
                  "\",\"sequence\":%" PRIu64 ",\"device_monotonic_ms\":%" PRIu64
                  ",\"raw_counts\":%" PRId32 ",\"filtered_counts\":%s,\"calibrated_grams\":%s,"
                  "\"stability_state\":\"%s\",\"calibration_status\":\"%s\",\"calibration_version\":%s,"
                  "\"tare_status\":\"%s\",\"status\":\"ok\",\"error\":null}\n",
                  device, bootId, sequenceNumber++, now, scale.latestRaw, counts, grams, state,
                  status, version, scale.tare.valid && !scale.pendingZero && scale.filteredReady ? "tared" : "not_tared");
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
}

void loop() {
    const uint64_t now = monotonicMillis();
    scale.tick(now);
    if (now - scale.lastSampleExtendedMs >= kNoReadyTimeoutMs) fault("hx711_timeout", now);
    int32_t raw;
    if (tryReadHx711(raw)) {
        if (digitalRead(kHx711DoutPin) == LOW || raw <= -8388608 || raw >= 8388607) {
            fault("hx711_invalid", now);
            serviceCommands(now);
            delay(2);
            return;
        }
        if (!scale.sample(raw, now)) {
            fault("load_or_zero_invalid", now);
            serviceCommands(now);
            return;
        }
        if (scale.filteredReady) emittedTimeout = false;
        if (!emittedTimeout) publishSample(now);
    }
    serviceCommands(now);
    delay(1);
}
