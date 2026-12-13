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

constexpr uint32_t kReferenceSetFormat = 2;
constexpr uint64_t kCalibrationFactorScale = 1000000ULL;
constexpr double kMaximumCountsPerGram = 16777215.0;

constexpr double reference_tolerance_grams(double reference_grams) {
    return 0.5 + reference_grams * 0.005;
}

inline bool encode_calibration_factor(double factor, uint64_t& scaled_factor) {
    scaled_factor = 0;
    if (!std::isfinite(factor) || factor <= 0.0 || factor > kMaximumCountsPerGram)
        return false;
    const double scaled = factor * static_cast<double>(kCalibrationFactorScale) + 0.5;
    if (!std::isfinite(scaled) || scaled < 1.0 ||
        scaled > kMaximumCountsPerGram * static_cast<double>(kCalibrationFactorScale))
        return false;
    scaled_factor = static_cast<uint64_t>(scaled);
    return scaled_factor != 0;
}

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
    if (!std::isfinite(factor) || factor <= 0.0 || factor > kMaximumCountsPerGram) {
        return false;
    }
    output = Calibration{zero_reference_counts, factor, true};
    return true;
}

inline bool grams_from_counts(const Calibration& calibration, int32_t raw_counts, double& grams) {
    if (raw_counts < -8388608 || raw_counts > 8388607 || !calibration.valid || !std::isfinite(calibration.counts_per_gram) ||
        calibration.counts_per_gram <= 0.0) {
        return false;
    }
    grams = (static_cast<double>(raw_counts) - calibration.zero_reference_counts) /
        calibration.counts_per_gram;
    return std::isfinite(grams);
}

// Format 2 stores the factor derived only from the first span in micro-counts/g.
// Format 1 omitted that factor and is rejected rather than reinterpreted.
struct ReferenceSet {
    uint32_t format = kReferenceSetFormat;
    uint32_t chipHigh = 0, chipLow = 0;
    uint32_t date = 0, version = 0;
    int32_t zero = 0, span = 0, check = 0;
    uint32_t spanGrams = 0, checkGrams = 0;
    uint64_t countsPerGramMicro = 0;
    uint32_t checksum = 0;

    uint32_t digest() const {
        const auto* bytes = reinterpret_cast<const unsigned char*>(this);
        uint32_t hash = 2166136261u;
        for (std::size_t i = 0; i < offsetof(ReferenceSet, checksum); ++i)
            hash = (hash ^ bytes[i]) * 16777619u;
        return hash;
    }

    static constexpr bool validDate(uint32_t stamp) {
        const unsigned year = stamp / 10000, month = stamp / 100 % 100, day = stamp % 100;
        if (year < 2020 || year > 2099 || month < 1 || month > 12 || !day) return false;
        const unsigned days = month == 2 ? 28 + (year % 4 == 0) :
            (month == 4 || month == 6 || month == 9 || month == 11 ? 30 : 31);
        return day <= days;
    }

    bool restore(uint64_t chip, Calibration& out) const {
        out = Calibration{};
        if (format != kReferenceSetFormat) return false;
        Calibration firstReference;
        uint64_t derivedFactorMicro = 0;
        if (!make_calibration(zero, span, spanGrams, firstReference) ||
            !encode_calibration_factor(firstReference.counts_per_gram, derivedFactorMicro) ||
            derivedFactorMicro != countsPerGramMicro)
            return false;
        Calibration candidate{
            zero,
            static_cast<double>(countsPerGramMicro) /
                static_cast<double>(kCalibrationFactorScale),
            true,
        };
        double spanMeasuredGrams = 0;
        double checkMeasuredGrams = 0;
        if (checksum != digest() || !version || !validDate(date) ||
            chipHigh != (chip >> 32) || chipLow != static_cast<uint32_t>(chip) ||
            zero < -8388608 || zero > 8388607 || span < -8388608 || span > 8388607 ||
            check < -8388608 || check > 8388607 ||
            spanGrams < 1 || spanGrams > 5000 || checkGrams < 1 || checkGrams > 5000 ||
            std::fabs(double(span) - zero) <= 1000 ||
            checkGrams == spanGrams || check == span || check == zero ||
            !grams_from_counts(candidate, span, spanMeasuredGrams) || spanMeasuredGrams <= 0 ||
            std::fabs(spanMeasuredGrams - spanGrams) > reference_tolerance_grams(spanGrams) ||
            !grams_from_counts(candidate, check, checkMeasuredGrams) || checkMeasuredGrams <= 0 ||
            std::fabs(checkMeasuredGrams - checkGrams) > reference_tolerance_grams(checkGrams)) return false;
        out = candidate;
        return true;
    }
};

static_assert(offsetof(ReferenceSet, countsPerGramMicro) == 40);
static_assert(offsetof(ReferenceSet, checksum) == 48);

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
        if (!valid_config() || !std::isfinite(grams) ||
            (has_sample_ && now_ms <= last_sample_ms_)) {
            has_sample_ = false;
            return state_ = StabilityState::Unknown;
        }
        if (!has_sample_ || now_ms - last_sample_ms_ > config_.stale_after_ms) {
            low_ = high_ = grams;
            stable_since_ms_ = last_sample_ms_ = now_ms;
            has_sample_ = true;
            return state_ = StabilityState::Warming;
        }
        last_sample_ms_ = now_ms;
        if (grams < low_) low_ = grams;
        if (grams > high_) high_ = grams;
        // Bound the entire excursion. Small successive steps can hide a ramp.
        const double limit = config_.stable_delta_grams +
            (state_ == StabilityState::Stable ? config_.hysteresis_grams : 0.0);
        if (high_ - low_ > limit) {
            low_ = high_ = grams;
            stable_since_ms_ = now_ms;
            return state_ = StabilityState::Unstable;
        }
        if (now_ms - stable_since_ms_ >= config_.stable_duration_ms)
            state_ = StabilityState::Stable;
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
    double low_ = 0.0;
    double high_ = 0.0;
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
