#pragma once

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace edgenerve {

struct DeadlineStats {
    std::uint64_t total_runs{0};
    std::uint64_t deadline_misses{0};
    std::int64_t max_latency_ns{0};
    std::int64_t max_jitter_ns{0};
};

struct ScheduledTask {
    std::string name;
    std::int64_t deadline_ns{0};
    std::int32_t priority{0};
    std::function<void()> fn;
    std::int64_t last_latency_ns{0};
};

/// Deterministic priority + earliest-deadline-first task scheduler.
class DeadlineScheduler {
public:
    void register_task(std::string name, std::int64_t deadline_ns, std::int32_t priority,
                       std::function<void()> fn) {
        tasks_.push_back(ScheduledTask{
            std::move(name),
            deadline_ns,
            priority,
            std::move(fn),
            0,
        });
    }

    /// Execute one deterministic tick across all registered tasks, ordered by
    /// highest priority first, then tightest deadline.
    DeadlineStats step() {
        std::sort(tasks_.begin(), tasks_.end(),
                  [](const ScheduledTask& a, const ScheduledTask& b) {
                      if (a.priority != b.priority) {
                          return a.priority > b.priority;
                      }
                      return a.deadline_ns < b.deadline_ns;
                  });

        for (auto& task : tasks_) {
            const auto t0 = std::chrono::steady_clock::now();
            task.fn();
            const auto t1 = std::chrono::steady_clock::now();
            const auto elapsed_ns =
                std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count();

            ++stats_.total_runs;
            if (task.deadline_ns > 0 && elapsed_ns > task.deadline_ns) {
                ++stats_.deadline_misses;
            }
            if (elapsed_ns > stats_.max_latency_ns) {
                stats_.max_latency_ns = elapsed_ns;
            }
            if (task.last_latency_ns > 0) {
                const std::int64_t jitter =
                    elapsed_ns > task.last_latency_ns
                        ? (elapsed_ns - task.last_latency_ns)
                        : (task.last_latency_ns - elapsed_ns);
                if (jitter > stats_.max_jitter_ns) {
                    stats_.max_jitter_ns = jitter;
                }
            }
            task.last_latency_ns = elapsed_ns;
        }
        return stats_;
    }

    [[nodiscard]] const DeadlineStats& stats() const noexcept { return stats_; }
    [[nodiscard]] std::size_t task_count() const noexcept { return tasks_.size(); }

private:
    std::vector<ScheduledTask> tasks_;
    DeadlineStats stats_{};
};

}  // namespace edgenerve
