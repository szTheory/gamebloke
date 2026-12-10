#if defined(__APPLE__)
#define _DARWIN_C_SOURCE
#endif
#define _POSIX_C_SOURCE 200809L

#include <gamebloke/gamebloke_v1.h>

#include "convert.h"

#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

/* Archived Phase 21 literals (see the restored archive fixture-manifest.json
 * and LIBFUTURO-FIT.md; the raw digests stay in the archive, not here). */
enum {
    ADAPTER_REQUESTED_UNITS = 200000,
    ADAPTER_CYCLE_BUDGET = 300000,
    ADAPTER_TERMINAL_CYCLE = 197285,
    ADAPTER_RETIRED_INSTRUCTIONS = 17957
};

static bool adapter_failure(const char *category, const char *format, ...)
{
    va_list arguments;

    (void)fprintf(stderr, "libfuturo-adapter: %s: ", category);
    va_start(arguments, format);
    (void)vfprintf(stderr, format, arguments);
    va_end(arguments);
    (void)fputc('\n', stderr);
    return false;
}

static void *adapter_allocate(void *context, size_t size)
{
    (void)context;
    return malloc(size);
}

static void adapter_release(void *context, void *pointer, size_t size)
{
    (void)context;
    (void)size;
    free(pointer);
}

static bool read_rom_file(const char *path, uint8_t **bytes_out,
                          size_t *length_out)
{
    FILE *file;
    struct stat path_status;
    int file_fd;
    long file_length;
    size_t length;
    uint8_t *bytes;
    bool okay;

    if (path == NULL || bytes_out == NULL || length_out == NULL) {
        return false;
    }
    *bytes_out = NULL;
    *length_out = 0u;
    file_fd = open(path, O_RDONLY | O_NONBLOCK);
    if (file_fd < 0) {
        return false;
    }
    if (fstat(file_fd, &path_status) != 0 || !S_ISREG(path_status.st_mode)) {
        (void)close(file_fd);
        return false;
    }
    file = fdopen(file_fd, "rb");
    if (file == NULL) {
        (void)close(file_fd);
        return false;
    }
    okay = fseek(file, 0L, SEEK_END) == 0;
    file_length = okay ? ftell(file) : -1L;
    if (!okay || file_length < (long)0xC0 ||
        file_length > (long)GBL_V1_MAX_ROM_BYTES ||
        (file_length & 1L) != 0L || fseek(file, 0L, SEEK_SET) != 0) {
        (void)fclose(file);
        return false;
    }
    length = (size_t)file_length;
    bytes = malloc(length);
    if (bytes == NULL) {
        (void)fclose(file);
        return false;
    }
    okay = fread(bytes, 1u, length, file) == length &&
           fgetc(file) == EOF && ferror(file) == 0;
    if (fclose(file) != 0) {
        okay = false;
    }
    if (!okay) {
        free(bytes);
        return false;
    }
    *bytes_out = bytes;
    *length_out = length;
    return true;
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

static bool check_rgb24_mid_value(void)
{
    uint8_t source[GBL_BGR555_BYTES];
    uint8_t destination[GBL_RGB24_BYTES];
    size_t extent = 0u;

    memset(source, 0, sizeof source);
    memset(destination, 0, sizeof destination);
    /* BGR555 0x0010 (red channel 16) expands to 0x84. */
    source[0] = UINT8_C(0x10);
    source[1] = UINT8_C(0x00);
    gbl_rgb24_from_bgr555(source, sizeof source, destination, sizeof destination,
                          &extent);
    if (extent != (size_t)GBL_RGB24_BYTES || destination[0] != UINT8_C(0x84) ||
        destination[1] != UINT8_C(0x00) ||
        destination[2] != UINT8_C(0x00)) {
        return adapter_failure("conversion-mid-value",
                               "BGR555 0x0010 must expand to RGB24 84 00 00");
    }
    return true;
}

static bool run_adapter(const char *rom_path)
{
    uint8_t *rom_bytes = NULL;
    size_t rom_length = 0u;
    gbl_v1_config config = { 0 };
    gbl_v1_rom rom = { 0 };
    gbl_v1_input_event events[3];
    gbl_v1_input_timeline timeline = { 0 };
    gbl_v1_advance_options options = { 0 };
    gbl_v1_advance_result result = { 0 };
    gbl_v1_video video_request = { 0 };
    gbl_v1_machine *machine = NULL;
    uint8_t video_bytes[GBL_V1_VIDEO_BYTES + 4u];
    uint8_t rgb24_bytes[GBL_RGB24_BYTES + 4u];
    size_t rgb24_extent = 0u;
    bool okay = false;

    if (!read_rom_file(rom_path, &rom_bytes, &rom_length)) {
        return adapter_failure("fixture-input",
                               "could not read a regular, even-length ROM file");
    }

    config.struct_size = sizeof config;
    config.profile = GBL_V1_PROFILE_AGB;
    config.start_mode = GBL_V1_START_DIRECT;
    config.cartridge_mode = GBL_V1_CARTRIDGE_ROM_ONLY;
    config.allocator_context = NULL;
    config.allocate = adapter_allocate;
    config.release = adapter_release;
    if (gbl_v1_create(&config, &machine) != GBL_V1_OK || machine == NULL) {
        free(rom_bytes);
        return adapter_failure("api-create", "public API create failed");
    }

    rom.struct_size = sizeof rom;
    rom.bytes = rom_bytes;
    rom.length = rom_length;
    if (gbl_v1_load_rom(machine, &rom) != GBL_V1_OK) {
        free(rom_bytes);
        gbl_v1_destroy(machine);
        return adapter_failure("api-load", "public API refused the fixture");
    }
    free(rom_bytes);

    events[0] = (gbl_v1_input_event){ UINT64_C(0), UINT16_C(0), UINT16_C(0) };
    events[1] = (gbl_v1_input_event){ UINT64_C(1024),
                                      (uint16_t)GBL_V1_KEY_A, UINT16_C(0) };
    events[2] = (gbl_v1_input_event){ UINT64_C(2048),
                                      (uint16_t)GBL_V1_KEY_B, UINT16_C(0) };
    timeline.struct_size = sizeof timeline;
    timeline.events = events;
    timeline.count = sizeof events / sizeof events[0];
    if (gbl_v1_set_input(machine, &timeline) != GBL_V1_OK) {
        gbl_v1_destroy(machine);
        return adapter_failure("api-input",
                               "public API refused the ordered input timeline");
    }

    options.struct_size = sizeof options;
    options.units = (uint32_t)ADAPTER_REQUESTED_UNITS;
    options.cycle_budget = (uint64_t)ADAPTER_CYCLE_BUDGET;
    result.struct_size = sizeof result;
    if (gbl_v1_advance(machine, &options, &result) != GBL_V1_OK) {
        gbl_v1_destroy(machine);
        return adapter_failure("api-advance", "bounded advance refused");
    }
    if (result.outcome != GBL_V1_ADVANCE_GUEST_TERMINAL ||
        result.end_cycle != (uint64_t)ADAPTER_TERMINAL_CYCLE ||
        result.retired_instructions != (uint64_t)ADAPTER_RETIRED_INSTRUCTIONS) {
        (void)adapter_failure("guest-terminal",
                              "expected terminal at cycle 197285 with 17957 "
                              "instructions; got cycle=%llu instructions=%llu",
                              (unsigned long long)result.end_cycle,
                              (unsigned long long)result.retired_instructions);
        gbl_v1_destroy(machine);
        return false;
    }

    memset(video_bytes, 0xA5, sizeof video_bytes);
    video_request.struct_size = sizeof video_request;
    video_request.bytes = video_bytes;
    video_request.capacity = sizeof video_bytes;
    if (gbl_v1_read_video(machine, &video_request) != GBL_V1_OK) {
        gbl_v1_destroy(machine);
        return adapter_failure("video-read",
                               "public API did not return one complete frame");
    }
    if (!all_bytes_equal(video_bytes + GBL_V1_VIDEO_BYTES, 4u, UINT8_C(0xA5))) {
        (void)adapter_failure("video-tail",
                              "read_video changed bytes past 76,800");
        gbl_v1_destroy(machine);
        return false;
    }
    if (video_bytes[480u] != UINT8_C(0x1F) || video_bytes[481u] != UINT8_C(0x00) ||
        video_bytes[482u] != UINT8_C(0xE0) || video_bytes[483u] != UINT8_C(0x03) ||
        video_bytes[484u] != UINT8_C(0x00) ||
        video_bytes[485u] != UINT8_C(0x00)) {
        (void)adapter_failure("bgr555-row1",
                              "row 1 at byte 480 must be 1f 00 e0 03 00 00");
        gbl_v1_destroy(machine);
        return false;
    }

    memset(rgb24_bytes, 0xA5, sizeof rgb24_bytes);
    gbl_rgb24_from_bgr555(video_bytes, (size_t)GBL_V1_VIDEO_BYTES, rgb24_bytes,
                          sizeof rgb24_bytes, &rgb24_extent);
    if (rgb24_extent != (size_t)GBL_RGB24_BYTES ||
        (size_t)GBL_RGB24_STRIDE != 720u ||
        (size_t)GBL_RGB24_BYTES != (size_t)GBL_RGB24_STRIDE * 160u) {
        (void)adapter_failure("rgb24-extent",
                              "expected extent 115200 at stride 720");
        gbl_v1_destroy(machine);
        return false;
    }
    if (!all_bytes_equal(rgb24_bytes + GBL_RGB24_BYTES, 4u, UINT8_C(0xA5))) {
        (void)adapter_failure("rgb24-tail",
                              "conversion changed bytes past 115,200");
        gbl_v1_destroy(machine);
        return false;
    }
    if (rgb24_bytes[720u] != UINT8_C(0xFF) || rgb24_bytes[721u] != UINT8_C(0x00) ||
        rgb24_bytes[722u] != UINT8_C(0x00) ||
        rgb24_bytes[723u] != UINT8_C(0x00) ||
        rgb24_bytes[724u] != UINT8_C(0xFF) ||
        rgb24_bytes[725u] != UINT8_C(0x00) ||
        rgb24_bytes[726u] != UINT8_C(0x00) ||
        rgb24_bytes[727u] != UINT8_C(0x00) ||
        rgb24_bytes[728u] != UINT8_C(0x00)) {
        (void)adapter_failure("rgb24-row1",
                              "row 1 at byte 720 must be "
                              "ff 00 00 00 ff 00 00 00 00");
        gbl_v1_destroy(machine);
        return false;
    }

    if (!check_rgb24_mid_value()) {
        gbl_v1_destroy(machine);
        return false;
    }

    okay = true;
    gbl_v1_destroy(machine);
    return okay;
}

int main(int argc, char **argv)
{
    if (argc != 2 || argv[1] == NULL || argv[1][0] == '\0') {
        (void)fprintf(stderr,
                      "usage: gamebloke-libfuturo-adapter <phase21-diagnostic.gba>\n");
        return EXIT_FAILURE;
    }
    if (!run_adapter(argv[1])) {
        return EXIT_FAILURE;
    }
    (void)printf("libfuturo-adapter: pass\n");
    return EXIT_SUCCESS;
}
