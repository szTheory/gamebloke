#include "convert.h"

/* Same 5-to-8 bit expansion as adapters/libretro/gamebloke_libretro.c. */
static uint8_t expand5(uint16_t component)
{
    return (uint8_t)((component << 3u) | (component >> 2u));
}

void gbl_rgb24_from_bgr555(const uint8_t *src, size_t src_bytes,
                           uint8_t *dst, size_t dst_capacity,
                           size_t *dst_extent)
{
    size_t pixel;

    if (src_bytes < (size_t)GBL_BGR555_BYTES ||
        dst_capacity < (size_t)GBL_RGB24_BYTES) {
        *dst_extent = 0u;
        return;
    }

    for (pixel = 0u; pixel < (size_t)GBL_RGB24_PIXELS; ++pixel) {
        /* Bit 15 is never read: only the low five bits of each channel are
         * extracted, so a set high bit cannot affect the output. */
        const uint16_t bgr555 = (uint16_t)(src[pixel * 2u] |
            ((uint16_t)src[pixel * 2u + 1u] << 8u));

        dst[pixel * 3u + 0u] = expand5((uint16_t)(bgr555 & 31u));
        dst[pixel * 3u + 1u] = expand5((uint16_t)((bgr555 >> 5u) & 31u));
        dst[pixel * 3u + 2u] = expand5((uint16_t)((bgr555 >> 10u) & 31u));
    }

    *dst_extent = (size_t)GBL_RGB24_BYTES;
}
