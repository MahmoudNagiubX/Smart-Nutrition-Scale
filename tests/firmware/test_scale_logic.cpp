#include "../../firmware/esp32-scale/esp32_scale/scale_logic.hpp"

#include <cassert>
#include <cmath>
#include <limits>

using namespace scale_logic;

int main() {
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

    return 0;
}
