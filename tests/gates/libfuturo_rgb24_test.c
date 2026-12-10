/*
 * Owned-synthetic known-answer test for the thin BGR555LE-to-RGB24 conversion.
 *
 * Vectors come from the archived Phase 21 libfuturo fit literals: a BGR555
 * word 0x001f is pure red (5-bit channel 31) and expands to RGB24 ff 00 00
 * with expand5 = (c << 3) | (c >> 2). No ROM, BIOS, save, network, or Docker
 * input is used; every byte here is owned synthetic data.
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

int main(void)
{
    uint8_t source[GBL_BGR555_BYTES];
    uint8_t destination[GBL_RGB24_BYTES];
    size_t extent = 0u;

    memset(source, 0, sizeof(source));
    source[0] = 0x1fu;
    source[1] = 0x00u;
    memset(destination, 0xA5, sizeof(destination));

    gbl_rgb24_from_bgr555(source, sizeof(source), destination,
                          sizeof(destination), &extent);

    test_case(extent == (size_t)GBL_RGB24_BYTES,
              "full extent reported");
    test_case(destination[0] == 0xffu && destination[1] == 0x00u &&
                  destination[2] == 0x00u,
              "BGR555 0x001f converts to ff 00 00");

    printf("# %u failure(s)\n", test_failures);
    return test_failures == 0u ? 0 : 1;
}
