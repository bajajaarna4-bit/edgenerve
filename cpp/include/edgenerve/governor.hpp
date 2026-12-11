#pragma once

#include <cstdint>

namespace edgenerve {

enum class PowerMode : std::uint8_t {
    Nominal = 0,
    Balanced = 1,
    Throttled = 2,
    Emergency = 3,
};

struct ThermalState {
    double soc_temp_c{45.0};
    double battery_pct{100.0};
};

struct GovernorPolicy {
    PowerMode mode{PowerMode::Nominal};
    double fps_scale{1.0};
    std::uint8_t model_tier{2};  // 2 = full, 1 = distilled, 0 = tiny/fallback
};

/// Closed-loop thermal and battery governor with hysteresis to prevent mode flapping.
class ThermalGovernor {
public:
    explicit ThermalGovernor(double max_temp_c = 80.0, double hysteresis_c = 3.0) noexcept
        : max_temp_c_(max_temp_c), hysteresis_c_(hysteresis_c) {}

    GovernorPolicy update(const ThermalState& state) noexcept {
        const double emergency_temp = max_temp_c_ + 8.0;
        const double balanced_temp = max_temp_c_ - 10.0;

        if (state.soc_temp_c >= emergency_temp || state.battery_pct <= 5.0) {
            mode_ = PowerMode::Emergency;
        } else if (state.soc_temp_c >= max_temp_c_ || state.battery_pct <= 15.0) {
            if (mode_ != PowerMode::Emergency || state.soc_temp_c <= emergency_temp - hysteresis_c_) {
                mode_ = PowerMode::Throttled;
            }
        } else if (state.soc_temp_c >= balanced_temp || state.battery_pct <= 35.0) {
            if (mode_ == PowerMode::Throttled && state.soc_temp_c > max_temp_c_ - hysteresis_c_) {
                mode_ = PowerMode::Throttled;
            } else if (mode_ == PowerMode::Emergency &&
                       state.soc_temp_c > emergency_temp - hysteresis_c_) {
                mode_ = PowerMode::Emergency;
            } else {
                mode_ = PowerMode::Balanced;
            }
        } else {
            if (mode_ == PowerMode::Nominal || state.soc_temp_c <= balanced_temp - hysteresis_c_) {
                mode_ = PowerMode::Nominal;
            }
        }

        return current_policy();
    }

    [[nodiscard]] GovernorPolicy current_policy() const noexcept {
        switch (mode_) {
            case PowerMode::Nominal:
                return GovernorPolicy{PowerMode::Nominal, 1.0, 2};
            case PowerMode::Balanced:
                return GovernorPolicy{PowerMode::Balanced, 0.75, 1};
            case PowerMode::Throttled:
                return GovernorPolicy{PowerMode::Throttled, 0.5, 1};
            case PowerMode::Emergency:
                return GovernorPolicy{PowerMode::Emergency, 0.25, 0};
        }
        return GovernorPolicy{PowerMode::Nominal, 1.0, 2};
    }

    [[nodiscard]] PowerMode mode() const noexcept { return mode_; }

private:
    double max_temp_c_;
    double hysteresis_c_;
    PowerMode mode_{PowerMode::Nominal};
};

}  // namespace edgenerve
