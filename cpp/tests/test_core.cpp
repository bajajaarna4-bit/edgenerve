#include <cassert>
#include <cstdint>
#include <iostream>
#include <vector>

#include "edgenerve/frame.hpp"
#include "edgenerve/governor.hpp"
#include "edgenerve/ring_buffer.hpp"
#include "edgenerve/scheduler.hpp"

int main() {
    // 1. SPSC Ring Buffer
    edgenerve::SpscRingBuffer<int, 4> rb;
    assert(rb.empty());
    assert(rb.try_push(10));
    assert(rb.try_push(20));
    assert(rb.try_push(30));
    assert(!rb.try_push(40));  // 1 slot sentinel in SPSC
    assert(rb.dropped_count() == 1);
    assert(rb.try_pop().value() == 10);
    assert(rb.try_pop().value() == 20);
    assert(rb.try_pop().value() == 30);
    assert(!rb.try_pop().has_value());

    // 2. Thermal Governor with hysteresis
    edgenerve::ThermalGovernor gov(80.0, 3.0);
    assert(gov.update({50.0, 90.0}).mode == edgenerve::PowerMode::Nominal);
    assert(gov.update({81.0, 90.0}).mode == edgenerve::PowerMode::Throttled);
    // Hysteresis keeps Throttled until temp drops below 77.0C
    assert(gov.update({78.5, 90.0}).mode == edgenerve::PowerMode::Throttled);
    assert(gov.update({60.0, 90.0}).mode == edgenerve::PowerMode::Nominal);

    // 3. Deterministic Scheduler ordering (priority desc, deadline asc)
    edgenerve::DeadlineScheduler sched;
    std::vector<int> order;
    sched.register_task("low", 1'000'000, 1, [&] { order.push_back(1); });
    sched.register_task("high_tight", 500'000, 10, [&] { order.push_back(2); });
    sched.register_task("high_loose", 2'000'000, 10, [&] { order.push_back(3); });
    const auto stats = sched.step();
    assert(stats.total_runs == 3);
    assert((order == std::vector<int>{2, 3, 1}));

    std::cout << "edgenerve C++20 tests passed.\n";
    return 0;
}
