#pragma once

#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace scale_logic {

constexpr int32_t sign_extend_hx711(uint32_t wire_value) {
    const uint32_t value = wire_value & 0x00FFFFFFu;
    return (value & 0x00800000u) != 0u
        ? static_cast<int32_t>(value) - 0x01000000
        : static_cast<int32_t>(value);
}

constexpr int32_t median5(std::array<int32_t, 5> values) {
    for (std::size_t i = 1; i < values.size(); ++i) {
        const int32_t item = values[i];
        std::size_t j = i;
        while (j > 0 && values[j - 1] > item) {
            values[j] = values[j - 1];
            --j;
        }
        values[j] = item;
    }
    return values[2];
}

constexpr double grams_equation(int32_t raw_counts, int32_t zero_reference_counts, double counts_per_gram) {
    return (static_cast<double>(raw_counts) - zero_reference_counts) / counts_per_gram;
}

constexpr double ema_equation(double alpha, double current, double previous) {
    return alpha * current + (1.0 - alpha) * previous;
}

struct Calibration {
    int32_t zero_reference_counts = 0;
    double counts_per_gram = 0.0;
    bool valid = false;
};

inline bool make_calibration(
    int32_t zero_reference_counts,
    int32_t known_mass_counts,
    double known_mass_grams,
    Calibration& output) {
    output = Calibration{};
    if (zero_reference_counts < -8388608 || zero_reference_counts > 8388607 ||
        known_mass_counts < -8388608 || known_mass_counts > 8388607) {
        return false;
    }
    if (!std::isfinite(known_mass_grams) || known_mass_grams <= 0.0) {
        return false;
    }
    const double difference = static_cast<double>(known_mass_counts) - zero_reference_counts;
    const double factor = difference / known_mass_grams;
    if (!std::isfinite(factor) || factor == 0.0) {
        return false;
    }
    output = Calibration{zero_reference_counts, factor, true};
    return true;
}

inline bool grams_from_counts(const Calibration& calibration, int32_t raw_counts, double& grams) {
    if (raw_counts < -8388608 || raw_counts > 8388607 || !calibration.valid || !std::isfinite(calibration.counts_per_gram) ||
        calibration.counts_per_gram == 0.0) {
        return false;
    }
    grams = (static_cast<double>(raw_counts) - calibration.zero_reference_counts) /
        calibration.counts_per_gram;
    return std::isfinite(grams);
}

struct SessionTare {
    bool valid = false;
    double grams_at_tare = 0.0;

    bool set_explicitly(double stable_current_grams, bool reading_is_stable, bool plate_confirmed_empty) {
        if (!reading_is_stable || !plate_confirmed_empty || !std::isfinite(stable_current_grams)) {
            return false;
        }
        grams_at_tare = stable_current_grams;
        valid = true;
        return true;
    }

    double apply(double calibrated_grams) const {
        return calibrated_grams - (valid ? grams_at_tare : 0.0);
    }

    void clear() {
        valid = false;
        grams_at_tare = 0.0;
    }
};

class EmaFilter {
public:
    explicit EmaFilter(double alpha) : alpha_(alpha), valid_(std::isfinite(alpha) && alpha > 0.0 && alpha <= 1.0) {}

    bool valid() const { return valid_; }

    bool update(double value, double& output) {
        if (!valid_ || !std::isfinite(value)) {
            return false;
        }
        value_ = primed_ ? alpha_ * value + (1.0 - alpha_) * value_ : value;
        primed_ = true;
        output = value_;
        return true;
    }

    bool primed() const { return primed_; }

private:
    double alpha_;
    bool valid_;
    bool primed_ = false;
    double value_ = 0.0;
};

class Median5EmaFilter {
public:
    explicit Median5EmaFilter(double alpha) : ema_(alpha) {}

    bool valid() const { return ema_.valid(); }

    bool update(int32_t raw_counts, double& filtered_counts) {
        values_[next_] = raw_counts;
        next_ = (next_ + 1) % values_.size();
        if (size_ < values_.size()) {
            ++size_;
        }
        if (size_ < values_.size() || !ema_.valid()) {
            return false;
        }
        return ema_.update(static_cast<double>(median5(values_)), filtered_counts);
    }

private:
    std::array<int32_t, 5> values_{};
    std::size_t next_ = 0;
    std::size_t size_ = 0;
    EmaFilter ema_;
};

enum class StabilityState : uint8_t { Unknown, Warming, Unstable, Stable, Stale };

struct StabilityConfig {
    double stable_delta_grams;
    double hysteresis_grams;
    uint32_t stable_duration_ms;
    uint32_t stale_after_ms;
};

class StabilityTracker {
public:
    explicit StabilityTracker(StabilityConfig config) : config_(config) {}

    bool valid_config() const {
        return std::isfinite(config_.stable_delta_grams) && config_.stable_delta_grams >= 0.0 &&
            std::isfinite(config_.hysteresis_grams) && config_.hysteresis_grams >= 0.0 &&
            config_.stable_duration_ms > 0 && config_.stale_after_ms > 0;
    }

    StabilityState update(double grams, uint64_t now_ms) {
        if (!valid_config() || !std::isfinite(grams)) {
            return StabilityState::Unknown;
        }
        if (!has_sample_) {
            previous_grams_ = grams;
            last_sample_ms_ = now_ms;
            stable_since_ms_ = now_ms;
            has_sample_ = true;
            return StabilityState::Warming;
        }
        if (now_ms <= last_sample_ms_) {
            return StabilityState::Unknown;
        }
        const double delta = std::fabs(grams - previous_grams_);
        previous_grams_ = grams;
        last_sample_ms_ = now_ms;
        if (delta > config_.stable_delta_grams + config_.hysteresis_grams) {
            candidate_stable_ = false;
            state_ = StabilityState::Unstable;
            return state_;
        }
        if (delta <= config_.stable_delta_grams) {
            if (!candidate_stable_) {
                candidate_stable_ = true;
                stable_since_ms_ = now_ms;
            }
            if (now_ms - stable_since_ms_ >= config_.stable_duration_ms) {
                state_ = StabilityState::Stable;
            } else if (state_ != StabilityState::Unstable) {
                state_ = StabilityState::Warming;
            }
        }
        return state_;
    }

    StabilityState state_at(uint64_t now_ms) const {
        if (!valid_config()) {
            return StabilityState::Unknown;
        }
        if (!has_sample_) {
            return StabilityState::Unknown;
        }
        if (now_ms < last_sample_ms_ || now_ms - last_sample_ms_ > config_.stale_after_ms) {
            return StabilityState::Stale;
        }
        return state_;
    }

private:
    StabilityConfig config_;
    bool has_sample_ = false;
    bool candidate_stable_ = false;
    double previous_grams_ = 0.0;
    uint64_t last_sample_ms_ = 0;
    uint64_t stable_since_ms_ = 0;
    StabilityState state_ = StabilityState::Unknown;
};

}  // namespace scale_logic

static_assert(scale_logic::sign_extend_hx711(0x000000u) == 0);
static_assert(scale_logic::sign_extend_hx711(0x7FFFFFu) == 8388607);
static_assert(scale_logic::sign_extend_hx711(0x800000u) == -8388608);
static_assert(scale_logic::sign_extend_hx711(0xFFFFFFu) == -1);
static_assert(scale_logic::median5({1, 2, 10000, 3, 4}) == 3);
static_assert(scale_logic::median5({-7, -3, -100, 0, 8}) == -3);
static_assert(scale_logic::grams_equation(750, 250, 250.0) == 2.0);
static_assert(scale_logic::grams_equation(0, 250, 250.0) == -1.0);
static_assert(scale_logic::ema_equation(0.25, 8.0, 4.0) == 5.0);
