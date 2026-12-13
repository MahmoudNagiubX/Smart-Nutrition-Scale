#include "../../firmware/esp32-scale/esp32_scale/scale_controller.hpp"

#include <cassert>
#include <cmath>
#include <limits>

using namespace scale_logic;

struct MemoryStore {
    ReferenceSet record;
    bool writable = true;
    size_t getBytesLength(const char*) { return sizeof(record); }
    size_t getBytes(const char*, ReferenceSet* out, size_t size) {
        *out = record;
        return size;
    }
    size_t putBytes(const char*, ReferenceSet* in, size_t size) {
        if (!writable) return 0;
        record = *in;
        return size;
    }
};

#ifdef SCALE_PORTABLE_TEST
#undef assert
#define assert(condition) do { if (!(condition)) return __LINE__; } while (false)
extern "C" int scale_test() {
#else
int main() {
#endif
    assert(sign_extend_hx711(0x000000u) == 0);
    assert(sign_extend_hx711(0x7FFFFFu) == 8388607);
    assert(sign_extend_hx711(0x800000u) == -8388608);
    assert(sign_extend_hx711(0xFFFFFFu) == -1);
    assert(median5({1, 2, 10000, 3, 4}) == 3);
    assert(median5({-7, -3, -100, 0, 8}) == -3);

    Median5EmaFilter filter(0.5);
    assert(filter.valid());
    double filtered = 0.0;
    assert(!filter.update(1, filtered));
    assert(!filter.update(2, filtered));
    assert(!filter.update(1000, filtered));
    assert(!filter.update(3, filtered));
    assert(filter.update(4, filtered));
    assert(filtered == 3.0);
    assert(filter.update(5, filtered));
    assert(filtered == 3.5);
    assert(!Median5EmaFilter(0.0).valid());
    assert(!Median5EmaFilter(1.01).valid());

    Calibration calibration;
    assert(make_calibration(250, 750, 250.0, calibration));
    assert(calibration.valid && calibration.counts_per_gram == 2.0);
    double grams = 0.0;
    assert(grams_from_counts(calibration, 0, grams));
    assert(grams == -125.0);
    assert(!make_calibration(250, 250, 100.0, calibration));
    assert(!calibration.valid);
    assert(!make_calibration(0, 500, 0.0, calibration));
    assert(!make_calibration(0, 500, std::numeric_limits<double>::infinity(), calibration));
    assert(make_calibration(1000, 800, 100.0, calibration));
    assert(calibration.counts_per_gram == -2.0);
    assert(grams_from_counts(calibration, 600, grams) && grams == 200.0);
    assert(!grams_from_counts(calibration, 8388608, grams));

    static_assert(ReferenceSet::validDate(20280229));
    static_assert(!ReferenceSet::validDate(20270229));
    static_assert(!ReferenceSet::validDate(20261301));
    static_assert(CALIBRATION_FACTOR == 395.401978f);
    Calibration configuredFactor{0, CALIBRATION_FACTOR, true};
    assert(grams_from_counts(
        configuredFactor,
        static_cast<int32_t>(100.0 * CALIBRATION_FACTOR),
        grams));
    assert(std::fabs(grams - 100.0) < 0.01);
    assert(grams_from_counts(
        configuredFactor,
        -static_cast<int32_t>(100.0 * CALIBRATION_FACTOR),
        grams));
    assert(std::fabs(grams + 100.0) < 0.01);
    ReferenceSet refs;
    const int32_t simulatedZeroCounts = 50000;
    const int32_t simulated100gCounts = simulatedZeroCounts + static_cast<int32_t>(
        100.0 * CALIBRATION_FACTOR);
    const int32_t simulated200gCounts = simulatedZeroCounts + static_cast<int32_t>(
        200.0 * CALIBRATION_FACTOR);
    refs.chipLow = 17;
    refs.date = 20261212;
    refs.version = 1;
    refs.zero = simulatedZeroCounts;
    refs.span = simulated100gCounts;
    refs.spanGrams = 100;
    refs.check = simulated200gCounts;
    refs.checkGrams = 200;
    refs.checksum = refs.digest();
    assert(refs.restore(17, calibration));
    assert(calibration.counts_per_gram == CALIBRATION_FACTOR);
    assert(calibration.zero_reference_counts == refs.zero);
    assert(grams_from_counts(calibration, refs.span, grams) && std::fabs(grams - 100.0) < 0.01);
    assert(grams_from_counts(calibration, refs.check, grams) && std::fabs(grams - 200.0) < 0.01);
    assert(!refs.restore(18, calibration));
    ReferenceSet previousFactorRecord = refs;
    previousFactorRecord.span = previousFactorRecord.zero + static_cast<int32_t>(100.0 * 432.413452);
    previousFactorRecord.check = previousFactorRecord.zero + static_cast<int32_t>(200.0 * 432.413452);
    previousFactorRecord.checksum = previousFactorRecord.digest();
    assert(!previousFactorRecord.restore(17, calibration));
    ReferenceSet invalidZero = refs;
    invalidZero.zero = -8388609;
    invalidZero.span = invalidZero.zero + (simulated100gCounts - simulatedZeroCounts);
    invalidZero.check = invalidZero.zero + (simulated200gCounts - simulatedZeroCounts);
    invalidZero.checksum = invalidZero.digest();
    assert(!invalidZero.restore(17, calibration));
    refs.check += 2000;
    assert(!refs.restore(17, calibration));
    refs.checksum = refs.digest();
    assert(!refs.restore(17, calibration));

    SessionTare tare;
    assert(!tare.set_explicitly(42.0, false, true));
    assert(!tare.set_explicitly(42.0, true, false));
    assert(tare.set_explicitly(42.0, true, true));
    assert(tare.apply(50.0) == 8.0);
    tare.clear();
    assert(!tare.valid && tare.apply(50.0) == 50.0);

    const StabilityConfig config{0.25, 0.25, 500, 1500};
    StabilityTracker stability(config);
    assert(stability.valid_config());
    assert(stability.state_at(0) == StabilityState::Unknown);
    assert(stability.update(10.0, 0) == StabilityState::Warming);
    assert(stability.update(10.1, 100) == StabilityState::Warming);
    assert(stability.update(10.0, 300) == StabilityState::Warming);
    assert(stability.update(10.1, 600) == StabilityState::Stable);
    assert(stability.update(11.0, 700) == StabilityState::Unstable);
    assert(stability.state_at(2301) == StabilityState::Stale);
    assert(!StabilityTracker(StabilityConfig{-1.0, 0.0, 1, 1}).valid_config());

    assert(stability.update(11, 2400) == StabilityState::Warming);
    for (int i = 1; i <= 20; ++i)
        assert(stability.update(11 + i * 0.1, 2400 + i * 100) != StabilityState::Stable);
    assert(stability.update(13, 4400) == StabilityState::Unknown);
    assert(stability.update(13, 4500) == StabilityState::Warming);
    assert(stability.update(13, 5000) == StabilityState::Stable);
    assert(stability.update(13, 7000) == StabilityState::Warming);
    MemoryStore store;
    ScaleController<MemoryStore> scale(store);
    assert(!strcmp(scale.command("CAL BEGIN", 0, 42), "storage_unavailable"));
    scale.storageReady = true;
    scale.chip = 17;
    uint64_t now = 0;
    auto settle = [&](int raw) {
        for (int i = 0; i < 60; ++i) {
            now += 100;
            if (!scale.sample(raw, now)) return false;
        }
        return true;
    };
    auto send = [&](const char* line, const char* reply) {
        return !strcmp(scale.command(line, now, 42), reply);
    };
    assert(send("CAL BEGIN", "remove_all_loads"));
    assert(settle(50000));
    assert(send("CAL ZERO EMPTY 020261212", "invalid_command_or_stage"));
    assert(send("CAL ZERO EMPTY 20261212", "zero_recorded"));
    assert(send("CAL SPAN 100", "need_fresh_sample"));
    assert(settle(simulated100gCounts));
    assert(send("CAL SPAN 100", "span_recorded"));
    assert(settle(simulated200gCounts));
    assert(send("CAL CHECK 100", "reference_mismatch"));
    assert(send("CAL CHECK 200", "check_passed"));
    store.writable = false;
    assert(send("CAL SAVE", "write_failed"));
    assert(!scale.calibration.valid);
    store.writable = true;
    assert(send("CAL SAVE", "saved"));
    assert(scale.calibration.valid);
    assert(scale.calibration.counts_per_gram == CALIBRATION_FACTOR);
    assert(scale.calibration.zero_reference_counts == 50000);
    ScaleController<MemoryStore> restored(store);
    restored.storageReady = true;
    restored.chip = 17;
    assert(restored.readRecord(restored.saved, restored.calibration));
    assert(restored.calibration.counts_per_gram == CALIBRATION_FACTOR);
    assert(restored.calibration.zero_reference_counts == 50000);
    assert(settle(simulated100gCounts));
    assert(send("TARE EMPTY", "tare_pending_zero"));
    const double measuredFactorBeforeTare = scale.calibration.counts_per_gram;
    const int32_t calibrationZeroBeforeTare = scale.calibration.zero_reference_counts;
    const uint32_t calibrationVersionBeforeTare = scale.saved.version;
    assert(scale.pendingZero && settle(simulated100gCounts) && !scale.pendingZero);
    assert(scale.calibration.counts_per_gram == measuredFactorBeforeTare);
    assert(scale.calibration.zero_reference_counts == calibrationZeroBeforeTare);
    assert(scale.saved.version == calibrationVersionBeforeTare);
    assert(settle(simulated200gCounts));
    assert(std::fabs(scale.tare.apply(scale.gross) - 100) < 0.01);
    assert(send("TARE EMPTY", "reset_session_first"));
    assert(!scale.sample(50000, now + 100));
    assert(!scale.tare.valid && scale.calibration.valid);
    assert(settle(simulated100gCounts));
    assert(send("TARE EMPTY", "tare_pending_zero"));
    assert(!settle(30000));
    assert(!scale.tare.valid);
    assert(settle(simulated100gCounts));
    assert(send("TARE EMPTY", "tare_pending_zero"));
    scale.tick(now + 401);
    assert(!scale.pendingZero && !scale.filteredReady);
    assert(!scale.tare.valid);

    MemoryStore saturatedStore;
    ScaleController<MemoryStore> saturated(saturatedStore);
    assert(!saturated.sample(8388607, 100));
    assert(!saturated.filteredReady);

    MemoryStore timeoutStore;
    ScaleController<MemoryStore> timeout(timeoutStore);
    for (uint64_t sampleTime = 100; sampleTime <= 500; sampleTime += 100)
        assert(timeout.sample(50000, sampleTime));
    assert(timeout.filteredReady);
    timeout.tick(2001);
    assert(!timeout.filteredReady);
    return 0;
}
