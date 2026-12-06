#include <Arduino.h>

#include <cinttypes>
#include <cstdio>
#include <esp_system.h>

#include "scale_logic.hpp"

// Conditional ESP32-WROOM candidate only. These plan-provided GPIO candidates
// have not been checked against a physical board or HX711 carrier; do not flash
// or wire this build until the owner confirms the exact revisions and setup.
constexpr uint8_t kHx711DoutPin = 32;
constexpr uint8_t kHx711SckPin = 33;
constexpr uint32_t kNoReadyTimeoutMs = 1500;  // provisional; adjust after bench characterization
constexpr double kEmaAlpha = 0.25;  // Provisional diagnostic filter setting; not bench-characterized.
scale_logic::Median5EmaFilter scaleFilter(kEmaAlpha);

uint64_t bootId = 0;
uint64_t sequenceNumber = 0;
uint32_t lastMillis = 0;
uint64_t millisHighWord = 0;
uint64_t lastSampleExtendedMs = 0;
bool emittedTimeout = false;

uint64_t monotonicMillis() {
    const uint32_t now = millis();
    if (now < lastMillis) {
        millisHighWord += (static_cast<uint64_t>(1) << 32);
    }
    lastMillis = now;
    return millisHighWord | now;
}

bool tryReadHx711(int32_t& signedCounts) {
    if (digitalRead(kHx711DoutPin) != LOW) {
        return false;
    }
    uint32_t raw = 0;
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
    signedCounts = scale_logic::sign_extend_hx711(raw);
    return true;
}

void emitWeight(int32_t rawCounts, bool hasFilteredCounts, double filteredCounts, uint64_t deviceMs) {
    char line[384];
    char filteredValue[32];
    if (hasFilteredCounts) {
        std::snprintf(filteredValue, sizeof(filteredValue), "%.3f", filteredCounts);
    } else {
        std::snprintf(filteredValue, sizeof(filteredValue), "null");
    }
    const int length = std::snprintf(
        line, sizeof(line),
        "{\"schema_version\":1,\"device_id\":\"scale-generic-conditional\","
        "\"boot_id\":\"%016" PRIx64 "\",\"sequence\":%" PRIu64 ","
        "\"device_monotonic_ms\":%" PRIu64 ",\"raw_counts\":%" PRId32 ","
        "\"filtered_counts\":%s,"
        "\"calibrated_grams\":null,\"stability_state\":\"unknown\","
        "\"calibration_status\":\"missing\",\"calibration_version\":null,"
        "\"tare_status\":\"not_tared\",\"status\":\"ok\",\"error\":null}",
        bootId, sequenceNumber++, deviceMs, rawCounts, filteredValue);
    if (length > 0 && static_cast<size_t>(length) < sizeof(line)) {
        Serial.println(line);
    }
}

void emitTimeout(uint64_t deviceMs) {
    char line[320];
    const int length = std::snprintf(
        line, sizeof(line),
        "{\"schema_version\":1,\"device_id\":\"scale-generic-conditional\","
        "\"boot_id\":\"%016" PRIx64 "\",\"sequence\":%" PRIu64 ","
        "\"device_monotonic_ms\":%" PRIu64 ",\"status\":\"error\","
        "\"error\":{\"code\":\"hx711_timeout\",\"message\":\"no ready conversion\"}}",
        bootId, sequenceNumber++, deviceMs);
    if (length > 0 && static_cast<size_t>(length) < sizeof(line)) {
        Serial.println(line);
    }
}

void setup() {
    Serial.begin(115200);
    pinMode(kHx711DoutPin, INPUT);
    pinMode(kHx711SckPin, OUTPUT);
    digitalWrite(kHx711SckPin, LOW);
    bootId = (static_cast<uint64_t>(esp_random()) << 32) | esp_random();
    lastMillis = millis();
    lastSampleExtendedMs = monotonicMillis();
}

void loop() {
    int32_t rawCounts = 0;
    if (tryReadHx711(rawCounts)) {
        lastSampleExtendedMs = monotonicMillis();
        emittedTimeout = false;
        double filteredCounts = 0.0;
        const bool hasFilteredCounts = scaleFilter.update(rawCounts, filteredCounts);
        emitWeight(rawCounts, hasFilteredCounts, filteredCounts, lastSampleExtendedMs);
        return;
    }
    const uint64_t now = monotonicMillis();
    if (!emittedTimeout && now - lastSampleExtendedMs >= kNoReadyTimeoutMs) {
        emitTimeout(now);
        emittedTimeout = true;
    }
    yield();
}
