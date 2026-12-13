#pragma once

#include <cstring>
#include "scale_logic.hpp"

namespace scale_logic {

constexpr double kEmaAlpha = 0.25;
constexpr StabilityConfig kMassWindow{0.5, 0.25, 1500, 400};
constexpr StabilityConfig kCountWindow{200, 0, 1500, 400};

template<class Storage>
struct ScaleController {
    Storage& storage;
    explicit ScaleController(Storage& store) : storage(store) {}
    Median5EmaFilter scaleFilter{kEmaAlpha};
    StabilityTracker massWindow{kMassWindow}, countWindow{kCountWindow};
    ReferenceSet saved{}, pending{};
    Calibration calibration;
    SessionTare tare;
    uint64_t chip = 0, stageStart = 0, lastSampleExtendedMs = 0;
    uint8_t stage = 0;
    bool storageReady = false, invalidRecord = false, filteredReady = false;
    double filtered = 0, gross = 0;
    bool pendingZero = false;
    int32_t latestRaw = 0;
    bool calibrationDiagnosticAvailable = false;
    uint32_t lastCheckReferenceGrams = 0;
    uint64_t lastCalibrationFactorMicro = 0;
    double lastCheckMeasuredGrams = 0.0;
    double lastCheckErrorGrams = 0.0;

    void resetWindows() {
        scaleFilter = Median5EmaFilter(kEmaAlpha);
        massWindow = StabilityTracker(kMassWindow);
        countWindow = StabilityTracker(kCountWindow);
        filteredReady = false;
    }

    void invalidateSession() {
        resetWindows();
        tare.clear();
        pendingZero = false;
        stage = 0;
    }

    bool readRecord(ReferenceSet& record, Calibration& result) {
        // Exact-size and format checks reject legacy records without migrating or
        // reinterpreting their calibration using a new factor.
        return storageReady && storage.getBytesLength("refs") == sizeof(record) &&
            storage.getBytes("refs", &record, sizeof(record)) == sizeof(record) &&
            record.restore(chip, result);
    }

    bool number(const char* input, uint32_t& value) {
        value = 0;
        if (!*input) return false;
        for (; *input; ++input) {
            if (*input < '0' || *input > '9' || value > 9999999) return false;
            value = value * 10 + (*input - '0');
        }
        return true;
    }

    // USB retains the recovery/calibration path; authenticated LAN invokes only
    // the fixed TARE EMPTY command and never supplies a count or calibration factor.
    const char* command(const char* line, uint64_t now, uint32_t nonce) {
        calibrationDiagnosticAvailable = false;
        if (!strcmp(line, "STATUS")) return "status";
        if (!strcmp(line, "RESET SESSION")) {
            invalidateSession();
            return "session_cleared";
        }
        if (stage && !strcmp(line, "CAL CANCEL")) {
            stage = 0;
            resetWindows();
            return "cancelled";
        }
        if (tare.valid) return "reset_session_first";
        if (!strcmp(line, "CAL BEGIN")) {
            if (!storageReady) return "storage_unavailable";
            pending = ReferenceSet{};
            resetWindows();
            stageStart = now;
            stage = 4;
            return "remove_all_loads";
        }
        if (!filteredReady || now - lastSampleExtendedMs > 250) return "need_fresh_sample";
        if (!strcmp(line, "TARE EMPTY")) {
            if (stage || !calibration.valid || gross < 0 || gross >= 5000 ||
                massWindow.state_at(now) != StabilityState::Stable ||
                !tare.set_explicitly(gross, true, true)) return "need_stable_empty_plate";
            resetWindows();
            pendingZero = true;
            return "tare_pending_zero";
        }
        if (!storageReady) return "storage_unavailable";
        if (countWindow.state_at(now) != StabilityState::Stable ||
            std::fabs(latestRaw - filtered) > 200) return "wait_for_settling";
        if (stage == 2 && !strcmp(line, "CAL SAVE")) return "check_required";
        uint32_t value;
        const int32_t counts = static_cast<int32_t>(filtered + (filtered < 0 ? -0.5 : 0.5));
        if (stage == 4 && !strncmp(line, "CAL ZERO EMPTY ", 15) &&
            std::strlen(line + 15) == 8 && number(line + 15, value) && ReferenceSet::validDate(value)) {
            pending = ReferenceSet{};
            pending.chipHigh = chip >> 32;
            pending.chipLow = static_cast<uint32_t>(chip);
            pending.date = value;
            pending.zero = counts;
            pending.version = nonce ? nonce : 1u;
            stageStart = now;
            stage = 1;
            resetWindows();
            return "zero_recorded";
        }
        if (stage == 1 && !strncmp(line, "CAL SPAN ", 9)) {
            if (!number(line + 9, value) || value < 1 || value > 5000)
                return "invalid_span_mass";
            const int64_t countDelta = int64_t(counts) - pending.zero;
            if (countDelta <= 0) return "wrong_span_polarity";
            if (countDelta <= 1000) return "span_too_small";
            Calibration candidate;
            uint64_t factorMicro = 0;
            if (!make_calibration(pending.zero, counts, value, candidate) ||
                !encode_calibration_factor(candidate.counts_per_gram, factorMicro))
                return "invalid_span";
            pending.span = counts;
            pending.spanGrams = value;
            pending.countsPerGramMicro = factorMicro;
            double measuredGrams = 0.0;
            if (!grams_from_counts(candidate, counts, measuredGrams)) return "invalid_span";
            lastCalibrationFactorMicro = factorMicro;
            lastCheckReferenceGrams = value;
            lastCheckMeasuredGrams = measuredGrams;
            lastCheckErrorGrams = measuredGrams - value;
            calibrationDiagnosticAvailable = true;
            stage = 2;
            resetWindows();
            return "span_recorded";
        }
        if (stage == 2 && !strncmp(line, "CAL CHECK ", 10)) {
            if (!number(line + 10, value) || value < 1 || value > 5000)
                return "invalid_check_mass";
            if (value == pending.spanGrams) return "repeated_reference_mass";
            if (counts == pending.span || counts == pending.zero)
                return "repeated_reference_reading";
            Calibration candidate{
                pending.zero,
                static_cast<double>(pending.countsPerGramMicro) /
                    static_cast<double>(kCalibrationFactorScale),
                pending.countsPerGramMicro != 0,
            };
            double measuredGrams = 0.0;
            if (!grams_from_counts(candidate, counts, measuredGrams) || measuredGrams <= 0.0)
                return "wrong_check_polarity";
            const double errorGrams = measuredGrams - value;
            calibrationDiagnosticAvailable = true;
            lastCalibrationFactorMicro = pending.countsPerGramMicro;
            lastCheckReferenceGrams = value;
            lastCheckMeasuredGrams = measuredGrams;
            lastCheckErrorGrams = errorGrams;
            if (std::fabs(errorGrams) > reference_tolerance_grams(value))
                return "check_mismatch";
            pending.check = counts;
            pending.checkGrams = value;
            pending.checksum = pending.digest();
            Calibration restored;
            if (!pending.restore(chip, restored)) return "check_mismatch";
            stage = 3;
            return "check_passed";
        }
        if (stage == 3 && !strcmp(line, "CAL SAVE")) {
            if (storage.putBytes("refs", &pending, sizeof(pending)) != sizeof(pending))
                return "write_failed";
            calibration = Calibration{};
            invalidRecord = !readRecord(saved, calibration) || saved.checksum != pending.checksum;
            if (invalidRecord) calibration = Calibration{};
            invalidateSession();
            return invalidRecord ? "readback_failed" : "saved";
        }
        return "invalid_command_or_stage";
    }

    void tick(uint64_t now) {
        if ((stage && now - stageStart > 300000) ||
            now - lastSampleExtendedMs > kMassWindow.stale_after_ms) invalidateSession();
    }

    bool sample(int32_t raw, uint64_t now) {
        tick(now);
        latestRaw = raw;
        lastSampleExtendedMs = now;
        if (raw <= -8388608 || raw >= 8388607) {
            invalidateSession();
            return false;
        }
        filteredReady = scaleFilter.update(latestRaw, filtered);
        if (filteredReady) {
            countWindow.update(latestRaw, now);
            if (calibration.valid && !stage) {
                gross = (filtered - calibration.zero_reference_counts) / calibration.counts_per_gram;
                double instant;
                if (!grams_from_counts(calibration, latestRaw, instant) ||
                    instant > 5000 || gross > 5000 || instant < -2 || gross < -2 ||
                    (tare.valid && tare.apply(instant) < -2)) {
                    invalidateSession();
                    return false;
                }
                if (std::fabs(instant - gross) > kMassWindow.stable_delta_grams)
                    massWindow = StabilityTracker(kMassWindow);
                else
                    massWindow.update(gross, now);
                if (pendingZero && massWindow.state_at(now) == StabilityState::Stable) {
                    if (std::fabs(tare.apply(gross)) > 0.5) {
                        invalidateSession();
                        return false;
                    }
                    pendingZero = false;
                }
            }
        }
        return true;
    }
};
}  // namespace scale_logic
