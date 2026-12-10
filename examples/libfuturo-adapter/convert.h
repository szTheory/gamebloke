#ifndef GAMEBLOKE_LIBFUTURO_CONVERT_H
#define GAMEBLOKE_LIBFUTURO_CONVERT_H

#include <stddef.h>
#include <stdint.h>

/* The Gamebloke frame is 240x160 BGR555 little-endian: 76,800 source bytes.
 * The libfuturo RGB24 target is 240x160 RGB888: stride 720, extent 115,200. */
#define GBL_BGR555_BYTES 76800u
#define GBL_RGB24_BYTES 115200u
#define GBL_RGB24_STRIDE 720u
#define GBL_RGB24_PIXELS 38400u

/* Converts one complete BGR555LE frame to RGB24.
 *
 * Writes exactly GBL_RGB24_BYTES destination bytes on success and sets
 * *dst_extent to GBL_RGB24_BYTES; any caller tail past that extent is left
 * untouched. Refuses a short source or short destination by writing nothing
 * and setting *dst_extent to 0. */
void gbl_rgb24_from_bgr555(const uint8_t *src, size_t src_bytes,
                           uint8_t *dst, size_t dst_capacity,
                           size_t *dst_extent);

#endif /* GAMEBLOKE_LIBFUTURO_CONVERT_H */
