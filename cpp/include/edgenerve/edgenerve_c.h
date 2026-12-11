#pragma once

#include <stddef.h>
#include <stdint.h>

#if defined(_WIN32)
#define EDGENERVE_API __declspec(dllexport)
#else
#define EDGENERVE_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

typedef struct en_ring_t en_ring_t;
typedef struct en_governor_t en_governor_t;

typedef struct en_frame_c {
    uint64_t seq;
    int64_t pts_ns;
    uint8_t modality;
    const uint8_t* data;
    size_t byte_len;
    uint32_t width;
    uint32_t height;
    uint32_t sample_rate_hz;
} en_frame_c;

typedef struct en_policy_c {
    uint8_t mode;
    double fps_scale;
    uint8_t model_tier;
} en_policy_c;

EDGENERVE_API en_ring_t* en_ring_create(size_t capacity_pow2);
EDGENERVE_API void en_ring_destroy(en_ring_t* ring);
EDGENERVE_API int en_ring_push(en_ring_t* ring, const en_frame_c* frame);
EDGENERVE_API int en_ring_pop(en_ring_t* ring, en_frame_c* out_frame);
EDGENERVE_API size_t en_ring_size(const en_ring_t* ring);
EDGENERVE_API uint64_t en_ring_dropped(const en_ring_t* ring);

EDGENERVE_API en_governor_t* en_governor_create(double max_temp_c, double hysteresis_c);
EDGENERVE_API void en_governor_destroy(en_governor_t* gov);
EDGENERVE_API en_policy_c en_governor_update(en_governor_t* gov, double soc_temp_c,
                                             double battery_pct);

#ifdef __cplusplus
}
#endif
