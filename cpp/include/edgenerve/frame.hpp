#pragma once

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <vector>

#include "edgenerve/ring_buffer.hpp"

namespace edgenerve {

enum class Modality : std::uint8_t {
    Vision = 0,
    Audio = 1,
    Imu = 2,
    Text = 3,
    Custom = 255,
};

/// Zero-copy multimodal frame descriptor.
/// Points into caller-owned or arena-backed memory with monotonic presentation timestamp.
struct MediaFrame {
    std::uint64_t seq{0};
    std::int64_t pts_ns{0};
    Modality modality{Modality::Custom};
    const std::uint8_t* data{nullptr};
    std::size_t byte_len{0};
    std::uint32_t width{0};
    std::uint32_t height{0};
    std::uint32_t sample_rate_hz{0};
};

/// Runtime-sized SPSC ring buffer for MediaFrame descriptors (used by C ABI).
class DynamicFrameRing {
public:
    explicit DynamicFrameRing(std::size_t capacity_pow2)
        : capacity_(next_pow2(capacity_pow2)),
          mask_(capacity_ - 1),
          buffer_(capacity_) {}

    bool try_push(const MediaFrame& frame) noexcept {
        const std::size_t tail = tail_.load(std::memory_order_relaxed);
        const std::size_t next_tail = (tail + 1) & mask_;
        if (next_tail == head_.load(std::memory_order_acquire)) {
            dropped_.fetch_add(1, std::memory_order_relaxed);
            return false;
        }
        buffer_[tail] = frame;
        tail_.store(next_tail, std::memory_order_release);
        return true;
    }

    std::optional<MediaFrame> try_pop() noexcept {
        const std::size_t head = head_.load(std::memory_order_relaxed);
        if (head == tail_.load(std::memory_order_acquire)) {
            return std::nullopt;
        }
        MediaFrame frame = buffer_[head];
        head_.store((head + 1) & mask_, std::memory_order_release);
        return frame;
    }

    [[nodiscard]] std::size_t size() const noexcept {
        const std::size_t tail = tail_.load(std::memory_order_acquire);
        const std::size_t head = head_.load(std::memory_order_acquire);
        return (tail - head) & mask_;
    }

    [[nodiscard]] std::size_t capacity() const noexcept { return capacity_; }
    [[nodiscard]] std::uint64_t dropped_count() const noexcept {
        return dropped_.load(std::memory_order_relaxed);
    }

private:
    static std::size_t next_pow2(std::size_t n) noexcept {
        std::size_t p = 2;
        while (p < n) {
            p <<= 1;
        }
        return p;
    }

    std::size_t capacity_;
    std::size_t mask_;
    alignas(kCacheLineSize) std::atomic<std::size_t> head_{0};
    alignas(kCacheLineSize) std::atomic<std::size_t> tail_{0};
    alignas(kCacheLineSize) std::atomic<std::uint64_t> dropped_{0};
    std::vector<MediaFrame> buffer_;
};

}  // namespace edgenerve
