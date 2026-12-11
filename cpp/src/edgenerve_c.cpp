#include "edgenerve/edgenerve_c.h"

#include "edgenerve/frame.hpp"
#include "edgenerve/governor.hpp"

struct en_ring_t {
    edgenerve::DynamicFrameRing impl;
    explicit en_ring_t(size_t cap) : impl(cap) {}
};

struct en_governor_t {
    edgenerve::ThermalGovernor impl;
    en_governor_t(double max_temp, double hyst) : impl(max_temp, hyst) {}
};

extern "C" {

en_ring_t* en_ring_create(size_t capacity_pow2) {
    return new en_ring_t(capacity_pow2);
}

void en_ring_destroy(en_ring_t* ring) {
    delete ring;
}

int en_ring_push(en_ring_t* ring, const en_frame_c* frame) {
    if (!ring || !frame) {
        return 0;
    }
    edgenerve::MediaFrame mf{
        frame->seq,
        frame->pts_ns,
        static_cast<edgenerve::Modality>(frame->modality),
        frame->data,
        frame->byte_len,
        frame->width,
        frame->height,
        frame->sample_rate_hz,
    };
    return ring->impl.try_push(mf) ? 1 : 0;
}

int en_ring_pop(en_ring_t* ring, en_frame_c* out_frame) {
    if (!ring || !out_frame) {
        return 0;
    }
    auto popped = ring->impl.try_pop();
    if (!popped.has_value()) {
        return 0;
    }
    out_frame->seq = popped->seq;
    out_frame->pts_ns = popped->pts_ns;
    out_frame->modality = static_cast<uint8_t>(popped->modality);
    out_frame->data = popped->data;
    out_frame->byte_len = popped->byte_len;
    out_frame->width = popped->width;
    out_frame->height = popped->height;
    out_frame->sample_rate_hz = popped->sample_rate_hz;
    return 1;
}

size_t en_ring_size(const en_ring_t* ring) {
    return ring ? ring->impl.size() : 0;
}

uint64_t en_ring_dropped(const en_ring_t* ring) {
    return ring ? ring->impl.dropped_count() : 0;
}

en_governor_t* en_governor_create(double max_temp_c, double hysteresis_c) {
    return new en_governor_t(max_temp_c, hysteresis_c);
}

void en_governor_destroy(en_governor_t* gov) {
    delete gov;
}

en_policy_c en_governor_update(en_governor_t* gov, double soc_temp_c, double battery_pct) {
    if (!gov) {
        return en_policy_c{0, 1.0, 2};
    }
    const auto policy = gov->impl.update(edgenerve::ThermalState{soc_temp_c, battery_pct});
    return en_policy_c{static_cast<uint8_t>(policy.mode), policy.fps_scale, policy.model_tier};
}

}  // extern "C"
