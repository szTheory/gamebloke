/*
 * Owned-synthetic known-answer test for the thin BGR555LE-to-RGB24 conversion.
 *
 * Vectors come from the archived Phase 21 libfuturo fit literals. A BGR555
 * word carries red in bits 0-4, green in bits 5-9, and blue in bits 10-14;
 * bit 15 is not part of the color. Each 5-bit channel expands with
 * expand5 = (c << 3) | (c >> 2), so 31 -> 255 and 16 -> 132 (0x84).
 *
 *   0x001f -> ff 00 00 (pure red)
 *   0x03e0 -> 00 ff 00 (pure green)
 *   0x0000 -> 00 00 00 (black)
 *   0x0010 -> 84 00 00 (mid red)
 *   row 1 (source byte 480, pixels 31/992/0) -> RGB24 byte 720
 *     ff 00 00 00 ff 00 00 00 00
 *
 * No ROM, BIOS, save, network, or Docker input is used; every byte here is
 * owned synthetic data.
 */
#include "convert.h"

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static unsigned int test_number;
static unsigned int test_failures;

static void test_case(bool passed, const char *description)
{
    test_number++;
    printf("%s %u - %s\n", passed ? "ok" : "not ok", test_number,
           description);
    if (!passed) {
        test_failures++;
    }
}

static void put_word(uint8_t *bytes, size_t offset, uint16_t value)
{
    bytes[offset] = (uint8_t)(value & 0xffu);
    bytes[offset + 1u] = (uint8_t)(value >> 8u);
}

static bool all_bytes_equal(const uint8_t *bytes, size_t count, uint8_t value)
{
    size_t index;

    for (index = 0u; index < count; ++index) {
        if (bytes[index] != value) {
            return false;
        }
    }
    return true;
}

static void check_word(uint16_t word, uint8_t red, uint8_t green,
                       uint8_t blue, const char *description)
{
    uint8_t source[GBL_BGR555_BYTES];
    uint8_t destination[GBL_RGB24_BYTES];
    size_t extent = 0u;

    memset(source, 0, sizeof(source));
    put_word(source, 0u, word);
    memset(destination, 0xA5, sizeof(destination));

    gbl_rgb24_from_bgr555(source, sizeof(source), destination,
                          sizeof(destination), &extent);

    test_case(extent == (size_t)GBL_RGB24_BYTES && destination[0] == red &&
                  destination[1] == green && destination[2] == blue,
              description);
}

static void check_row_one(void)
{
    static const uint8_t expected[9] = {
        0xffu, 0x00u, 0x00u, 0x00u, 0xffu, 0x00u, 0x00u, 0x00u, 0x00u};
    uint8_t source[GBL_BGR555_BYTES];
    uint8_t destination[GBL_RGB24_BYTES + 4u];
    size_t extent = 0u;

    memset(source, 0, sizeof(source));
    put_word(source, 480u, UINT16_C(0x001f));
    put_word(source, 482u, UINT16_C(0x03e0));
    put_word(source, 484u, UINT16_C(0x0000));
    memset(destination, 0xA5, sizeof(destination));

    gbl_rgb24_from_bgr555(source, sizeof(source), destination,
                          sizeof(destination), &extent);

    test_case(extent == (size_t)GBL_RGB24_BYTES,
              "full extent is 115200 bytes");
    test_case(memcmp(destination + GBL_RGB24_STRIDE, expected,
                     sizeof(expected)) == 0,
              "row 1 at byte 720 is ff 00 00 00 ff 00 00 00 00");
    test_case(all_bytes_equal(destination + GBL_RGB24_BYTES, 4u, 0xA5u),
              "tail past 115200 is preserved");
}

static void check_bit_15(void)
{
    uint8_t source_plain[GBL_BGR555_BYTES];
    uint8_t source_high[GBL_BGR555_BYTES];
    uint8_t destination_plain[GBL_RGB24_BYTES];
    uint8_t destination_high[GBL_RGB24_BYTES];
    size_t extent_plain = 0u;
    size_t extent_high = 0u;

    memset(source_plain, 0, sizeof(source_plain));
    memset(source_high, 0, sizeof(source_high));
    put_word(source_plain, 0u, UINT16_C(0x001f));
    put_word(source_high, 0u, UINT16_C(0x801f));
    memset(destination_plain, 0, sizeof(destination_plain));
    memset(destination_high, 0, sizeof(destination_high));

    gbl_rgb24_from_bgr555(source_plain, sizeof(source_plain),
                          destination_plain, sizeof(destination_plain),
                          &extent_plain);
    gbl_rgb24_from_bgr555(source_high, sizeof(source_high),
                          destination_high, sizeof(destination_high),
                          &extent_high);

    test_case(extent_plain == (size_t)GBL_RGB24_BYTES &&
                  extent_high == (size_t)GBL_RGB24_BYTES &&
                  memcmp(destination_plain, destination_high,
                         sizeof(destination_plain)) == 0,
              "bit 15 does not affect the output");
}

static void check_refusals(void)
{
    uint8_t source[GBL_BGR555_BYTES];
    uint8_t destination[GBL_RGB24_BYTES];
    size_t extent = 12345u;

    memset(source, 0, sizeof(source));
    memset(destination, 0xA5, sizeof(destination));

    gbl_rgb24_from_bgr555(source, sizeof(source) - 1u, destination,
                          sizeof(destination), &extent);
    test_case(extent == 0u &&
                  all_bytes_equal(destination, sizeof(destination), 0xA5u),
              "short input refuses with a zero extent and no write");

    extent = 12345u;
    memset(destination, 0xA5, sizeof(destination));
    gbl_rgb24_from_bgr555(source, sizeof(source), destination,
                          sizeof(destination) - 1u, &extent);
    test_case(extent == 0u &&
                  all_bytes_equal(destination, sizeof(destination), 0xA5u),
              "short capacity refuses with a zero extent and no write");
}

int main(void)
{
    test_case(GBL_BGR555_BYTES == 76800u && GBL_RGB24_BYTES == 115200u &&
                  GBL_RGB24_STRIDE == 720u &&
                  GBL_RGB24_PIXELS * 3u == GBL_RGB24_BYTES,
              "fixed source/destination geometry is 76800/115200/720");

    check_word(UINT16_C(0x001f), 0xffu, 0x00u, 0x00u,
               "BGR555 0x001f converts to ff 00 00");
    check_word(UINT16_C(0x03e0), 0x00u, 0xffu, 0x00u,
               "BGR555 0x03e0 converts to 00 ff 00");
    check_word(UINT16_C(0x0000), 0x00u, 0x00u, 0x00u,
               "BGR555 0x0000 converts to 00 00 00");
    check_word(UINT16_C(0x0010), 0x84u, 0x00u, 0x00u,
               "BGR555 0x0010 converts to 84 00 00");
    check_word(UINT16_C(0x7c00), 0x00u, 0x00u, 0xffu,
               "BGR555 0x7c00 converts to 00 00 ff");
    check_word(UINT16_C(0x7fff), 0xffu, 0xffu, 0xffu,
               "BGR555 0x7fff converts to ff ff ff");
    check_row_one();
    check_bit_15();
    check_refusals();

    printf("# %u failure(s)\n", test_failures);
    return test_failures == 0u ? 0 : 1;
}
