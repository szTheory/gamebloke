#define _DEFAULT_SOURCE
#define _DARWIN_C_SOURCE
#define _POSIX_C_SOURCE 200809L

/*
 * Headless Libretro HLE session consumer for owned synthetic GBA fixtures.
 *
 * It dlopens the built gamebloke_libretro module, admits only a pinned fixture
 * by SHA-256 before the core sees any byte, supplies a real frontend
 * environment for the gamebloke_hle core option (v2 SET_CORE_OPTIONS_V2 or the
 * v0 SET_VARIABLES fallback), parses the adapter's stable markers, reads
 * RETRO_MEMORY_SYSTEM_RAM for the guest mailbox, hashes every delivered
 * XRGB8888 frame, and prints one gamebloke.libretro-hle-session/1 JSON report.
 *
 * The consumer includes no gamebloke header by design: every machine constant
 * it needs is defined locally below. It never evaluates report text; the gate
 * reads the JSON only through string(JSON ... ERROR_VARIABLE).
 */

#include "libretro.h"
#include "sha256.h"

#include <dlfcn.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define HLE_SESSION_ROM_MAX ((size_t)UINT32_C(0x02000000))
#define HLE_SESSION_ROM_MIN ((size_t)UINT32_C(0xC0))
#define HLE_SESSION_WIDTH 240u
#define HLE_SESSION_HEIGHT 160u
#define HLE_SESSION_PITCH 960u
#define HLE_SESSION_RUNS_MAX 64u
#define HLE_SESSION_IWRAM_SIZE 0x8000u
#define HLE_SESSION_IWRAM_BASE UINT32_C(0x03000000)
#define HLE_SESSION_MAILBOX_ADDRESS UINT32_C(0x03007FC0)
#define HLE_SESSION_MAILBOX_MAGIC UINT32_C(0x47424C4B)
#define HLE_SESSION_KEYINPUT_OFFSET 0x18u
#define HLE_SESSION_BOOT_SP_OFFSET 0x24u
#define HLE_SESSION_OPTION_KEY "gamebloke_hle"
#define HLE_SESSION_PROGRESS_KEY "gamebloke_progress"
#define HLE_SESSION_PROGRESS_PREFIX "Gamebloke progress"
#define HLE_SESSION_PROGRESS_LINES_MAX 16u
#define HLE_SESSION_OPTION_VALUES_MAX 8u

typedef void (*retro_set_environment_fn)(retro_environment_t);
typedef void (*retro_set_video_refresh_fn)(retro_video_refresh_t);
typedef void (*retro_set_audio_sample_fn)(retro_audio_sample_t);
typedef void (*retro_set_audio_sample_batch_fn)(retro_audio_sample_batch_t);
typedef void (*retro_set_input_poll_fn)(retro_input_poll_t);
typedef void (*retro_set_input_state_fn)(retro_input_state_t);
typedef unsigned (*retro_api_version_fn)(void);
typedef void (*retro_get_system_info_fn)(struct retro_system_info *);
typedef void (*retro_get_system_av_info_fn)(struct retro_system_av_info *);
typedef void (*retro_init_fn)(void);
typedef void (*retro_deinit_fn)(void);
typedef void (*retro_reset_fn)(void);
typedef bool (*retro_load_game_fn)(const struct retro_game_info *);
typedef void (*retro_unload_game_fn)(void);
typedef void (*retro_run_fn)(void);
typedef void *(*retro_get_memory_data_fn)(unsigned);
typedef size_t (*retro_get_memory_size_fn)(unsigned);

typedef struct core_api {
    retro_set_environment_fn set_environment;
    retro_set_video_refresh_fn set_video_refresh;
    retro_set_audio_sample_fn set_audio_sample;
    retro_set_audio_sample_batch_fn set_audio_sample_batch;
    retro_set_input_poll_fn set_input_poll;
    retro_set_input_state_fn set_input_state;
    retro_api_version_fn api_version;
    retro_get_system_info_fn get_system_info;
    retro_get_system_av_info_fn get_system_av_info;
    retro_init_fn init;
    retro_deinit_fn deinit;
    retro_reset_fn reset;
    retro_load_game_fn load_game;
    retro_unload_game_fn unload_game;
    retro_run_fn run;
    retro_get_memory_data_fn get_memory_data;
    retro_get_memory_size_fn get_memory_size;
} core_api;

typedef struct hle_args {
    const char *module;
    const char *rom;
    const char *expect_sha;
    const char *option;
    const char *label;
    unsigned option_version;
    unsigned runs;
    unsigned reset_after;
    bool hold_a;
    bool progress;
    unsigned start_at;
} hle_args;

typedef struct hle_run_marker {
    bool seen;
    uint64_t epoch_start;
    uint64_t epoch_end;
    unsigned capture_state;
    unsigned captured_rows;
    unsigned fresh;
} hle_run_marker;

typedef struct hle_run_result {
    bool frame_seen;
    char frame_sha256[GBL_SHA256_HEX_CAPACITY];
} hle_run_result;

typedef struct hle_report {
    unsigned runs_count;
    hle_run_result runs[HLE_SESSION_RUNS_MAX];
    bool load_accepted;
    char refusal_reason[256];
    unsigned hle_mask;
    char hle_boot_state[16];
    bool hle_marker_seen;
    bool reset_performed;
    bool reset_marker_seen;
    bool reset_mask_reapplied;
    bool reset_boot_state_reapplied;
    bool reset_post_pass;
    bool mailbox_present;
    uint32_t mailbox_magic;
    uint32_t mailbox_version;
    uint32_t mailbox_state;
    uint32_t mailbox_case;
    uint16_t mailbox_keyinput;
    uint32_t mailbox_boot_sp;
    size_t system_ram_size;
    size_t save_ram_size;
} hle_report;

/*
 * Callback state. Libretro callbacks carry no user pointer, so observations
 * live in one file-scope record.
 */
typedef struct hle_state {
    unsigned option_version;
    const char *option_value;
    bool registered_v2;
    bool registered_v0;
    char option_default[64];
    char option_values[HLE_SESSION_OPTION_VALUES_MAX][64];
    unsigned option_value_count;
    bool hle_option_seen;
    unsigned hle_option_mask;
    char hle_option_boot[16];
    bool hle_reset_seen;
    unsigned hle_reset_mask;
    char hle_reset_boot[16];
    hle_run_marker markers[HLE_SESSION_RUNS_MAX];
    bool run_frame_seen;
    char run_frame_sha256[GBL_SHA256_HEX_CAPACITY];
    char last_error[256];
    bool hold_a;
    bool progress;
    unsigned start_at;
    unsigned current_run;
    /* Lines beyond the stored ones are still counted. */
    unsigned progress_line_count;
    char progress_lines[HLE_SESSION_PROGRESS_LINES_MAX][256];
    uint64_t frames_delivered;
} hle_state;

static hle_state g_state;

/* --------------------------------------------------------------- helpers */

static int hle_usage(const char *name)
{
    fprintf(stderr, "libretro-hle-session: arguments-invalid: %s\n", name);
    return 2;
}

static int hle_refuse(const char *reason)
{
    fprintf(stderr, "libretro-hle-session: %s\n", reason);
    return 1;
}

static bool hle_decimal(const char *text, uint64_t maximum, uint64_t *out)
{
    uint64_t value = 0u;
    size_t index;
    if (text == NULL || text[0] == '\0') return false;
    for (index = 0u; text[index] != '\0'; ++index) {
        const unsigned digit = (unsigned)(text[index] - '0');
        if (text[index] < '0' || text[index] > '9') return false;
        if (value > (UINT64_MAX - digit) / 10u) return false;
        value = value * 10u + digit;
        if (value > maximum) return false;
    }
    *out = value;
    return true;
}

static bool hle_lower_hex64(const char *text)
{
    size_t index;
    if (text == NULL || strlen(text) != 64u) return false;
    for (index = 0u; index < 64u; ++index) {
        const char c = text[index];
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    }
    return true;
}

static bool hle_label_valid(const char *text)
{
    size_t index;
    const size_t length = text == NULL ? 0u : strlen(text);
    if (length < 1u || length > 32u) return false;
    for (index = 0u; index < length; ++index) {
        const char c = text[index];
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-')) {
            return false;
        }
    }
    return true;
}

/* Returns NULL when valid, otherwise the offending argument name. */
static const char *hle_parse(int argc, char **argv, hle_args *args)
{
    static const char *const names[11] = {
        "--module", "--rom", "--expect-sha", "--option", "--option-version",
        "--runs", "--reset-after", "--label", "--hold-a", "--progress",
        "--start-at"
    };
    bool seen[11] = { false };
    int index = 1;
    unsigned n;
    uint64_t number = 0u;

    memset(args, 0, sizeof(*args));
    args->option = "none";
    args->label = "session";
    args->option_version = 2u;
    args->runs = 4u;
    while (index < argc) {
        unsigned which = 11u;
        const char *value;
        for (n = 0u; n < 11u; ++n) {
            if (strcmp(argv[index], names[n]) == 0) which = n;
        }
        if (which == 11u) return "unknown";
        if (seen[which]) return names[which];
        seen[which] = true;
        if (which == 8u || which == 9u) {
            if (which == 8u) args->hold_a = true;
            if (which == 9u) args->progress = true;
            ++index;
            continue;
        }
        if (index + 1 >= argc) return names[which];
        value = argv[index + 1];
        index += 2;
        switch (which) {
        case 0:
            if (value[0] == '\0') return names[which];
            args->module = value;
            break;
        case 1:
            if (value[0] == '\0') return names[which];
            args->rom = value;
            break;
        case 2:
            if (!hle_lower_hex64(value)) return names[which];
            args->expect_sha = value;
            break;
        case 3:
            if (value[0] == '\0' || strlen(value) >= 64u) return names[which];
            args->option = value;
            break;
        case 4:
            if (!hle_decimal(value, 2u, &number)) return names[which];
            args->option_version = (unsigned)number;
            break;
        case 5:
            if (!hle_decimal(value, HLE_SESSION_RUNS_MAX, &number) ||
                number < 1u) {
                return names[which];
            }
            args->runs = (unsigned)number;
            break;
        case 6:
            if (!hle_decimal(value, HLE_SESSION_RUNS_MAX, &number)) {
                return names[which];
            }
            args->reset_after = (unsigned)number;
            break;
        case 10:
            if (!hle_decimal(value, HLE_SESSION_RUNS_MAX, &number) ||
                number < 1u) {
                return names[which];
            }
            args->start_at = (unsigned)number;
            break;
        default:
            if (!hle_label_valid(value)) return names[which];
            args->label = value;
            break;
        }
    }
    if (!seen[0]) return names[0];
    if (!seen[1]) return names[1];
    if (!seen[2]) return names[2];
    if (args->reset_after > args->runs) return names[6];
    return NULL;
}

static uint16_t hle_read_u16(const uint8_t *bytes)
{
    return (uint16_t)((uint16_t)bytes[0] | ((uint16_t)bytes[1] << 8u));
}

static uint32_t hle_read_u32(const uint8_t *bytes)
{
    return (uint32_t)bytes[0] | ((uint32_t)bytes[1] << 8u) |
           ((uint32_t)bytes[2] << 16u) | ((uint32_t)bytes[3] << 24u);
}

static bool hle_read_rom(const char *path, uint8_t **bytes_out,
                         size_t *length_out, int *refusal)
{
    struct stat info;
    uint8_t *bytes;
    size_t length;
    size_t offset = 0u;
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_NOFOLLOW);
    if (fd < 0) {
        *refusal = 1;
        return false;
    }
    if (fstat(fd, &info) != 0 || !S_ISREG(info.st_mode) || info.st_size < 0 ||
        (uintmax_t)info.st_size < (uintmax_t)HLE_SESSION_ROM_MIN ||
        (uintmax_t)info.st_size > (uintmax_t)HLE_SESSION_ROM_MAX ||
        (info.st_size & 1) != 0) {
        (void)close(fd);
        *refusal = 2;
        return false;
    }
    length = (size_t)info.st_size;
    bytes = malloc(length);
    if (bytes == NULL) {
        (void)close(fd);
        *refusal = 2;
        return false;
    }
    while (offset < length) {
        const ssize_t count = read(fd, bytes + offset, length - offset);
        if (count <= 0) {
            free(bytes);
            (void)close(fd);
            *refusal = 2;
            return false;
        }
        offset += (size_t)count;
    }
    (void)close(fd);
    *bytes_out = bytes;
    *length_out = length;
    return true;
}

/* ------------------------------------------------------------- callbacks */

static void hle_parse_marker(const char *message)
{
    unsigned run = 0u;
    unsigned capture_state = 0u;
    unsigned captured_rows = 0u;
    unsigned fresh = 0u;
    unsigned mask = 0u;
    unsigned long long start_epoch = 0u;
    unsigned long long end_epoch = 0u;
    char value[64];
    char boot[16];

    value[0] = '\0';
    boot[0] = '\0';
    if (sscanf(message,
               "Gamebloke marker hle-option value=%63s mask=0x%8x"
               " boot_state=%15s",
               value, &mask, boot) == 3) {
        g_state.hle_option_seen = true;
        g_state.hle_option_mask = mask;
        snprintf(g_state.hle_option_boot, sizeof(g_state.hle_option_boot), "%s",
                 boot);
        return;
    }
    if (sscanf(message, "Gamebloke marker hle-reset mask=0x%8x boot_state=%15s",
               &mask, boot) == 2) {
        g_state.hle_reset_seen = true;
        g_state.hle_reset_mask = mask;
        snprintf(g_state.hle_reset_boot, sizeof(g_state.hle_reset_boot), "%s",
                 boot);
        return;
    }
    if (sscanf(message,
               "Gamebloke marker frame-observation run=%u start_epoch=%llu"
               " end_epoch=%llu capture_state=%u captured_rows=%u fresh=%u",
               &run, &start_epoch, &end_epoch, &capture_state, &captured_rows,
               &fresh) == 6) {
        if (run >= 1u && run <= HLE_SESSION_RUNS_MAX) {
            hle_run_marker *marker = &g_state.markers[run - 1u];
            marker->seen = true;
            marker->epoch_start = (uint64_t)start_epoch;
            marker->epoch_end = (uint64_t)end_epoch;
            marker->capture_state = capture_state;
            marker->captured_rows = captured_rows;
            marker->fresh = fresh;
        }
    }
}

static void RETRO_CALLCONV hle_log(enum retro_log_level level,
                                   const char *format, ...)
    __attribute__((format(printf, 2, 3)));

static void RETRO_CALLCONV hle_log(enum retro_log_level level,
                                   const char *format, ...)
{
    char message[512];
    va_list arguments;
    va_start(arguments, format);
    (void)vsnprintf(message, sizeof(message), format, arguments);
    va_end(arguments);
    if (level == RETRO_LOG_ERROR) {
        snprintf(g_state.last_error, sizeof(g_state.last_error), "%.*s",
                 (int)(sizeof(g_state.last_error) - 1u), message);
    }
    if (strncmp(message, HLE_SESSION_PROGRESS_PREFIX,
                sizeof(HLE_SESSION_PROGRESS_PREFIX) - 1u) == 0) {
        if (g_state.progress_line_count < HLE_SESSION_PROGRESS_LINES_MAX) {
            snprintf(g_state.progress_lines[g_state.progress_line_count],
                     sizeof(g_state.progress_lines[0]), "%.*s",
                     (int)strcspn(message, "\n"), message);
        }
        ++g_state.progress_line_count;
    }
    hle_parse_marker(message);
}

static void RETRO_CALLCONV hle_video(const void *data, unsigned width,
                                     unsigned height, size_t pitch)
{
    g_state.frames_delivered += 1u;
    if (data == NULL) return;
    if (width != HLE_SESSION_WIDTH || height != HLE_SESSION_HEIGHT ||
        pitch != HLE_SESSION_PITCH) {
        return;
    }
    if (!gbl_sha256_span((const uint8_t *)data,
                         (size_t)HLE_SESSION_PITCH * HLE_SESSION_HEIGHT,
                         g_state.run_frame_sha256)) {
        return;
    }
    g_state.run_frame_seen = true;
}

static void RETRO_CALLCONV hle_audio_sample(int16_t left, int16_t right)
{
    (void)left;
    (void)right;
}

static size_t RETRO_CALLCONV hle_audio_batch(const int16_t *data, size_t frames)
{
    (void)data;
    return frames;
}

static void RETRO_CALLCONV hle_input_poll(void) {}

static int16_t RETRO_CALLCONV hle_input_state(unsigned port, unsigned device,
                                              unsigned index, unsigned id)
{
    if (g_state.hold_a && port == 0u && device == RETRO_DEVICE_JOYPAD &&
        index == 0u && id == RETRO_DEVICE_ID_JOYPAD_A) {
        return 1;
    }
    /* Start is held for runs N and N+1. */
    if (g_state.start_at != 0u && port == 0u && device == RETRO_DEVICE_JOYPAD &&
        index == 0u && id == RETRO_DEVICE_ID_JOYPAD_START &&
        (g_state.current_run == g_state.start_at ||
         g_state.current_run == g_state.start_at + 1u)) {
        return 1;
    }
    return 0;
}

static void hle_parse_v0_value(const char *text)
{
    const char *cursor;
    const char *semicolon;

    g_state.option_value_count = 0u;
    g_state.option_default[0] = '\0';
    if (text == NULL) return;
    semicolon = strchr(text, ';');
    cursor = semicolon == NULL ? text : semicolon + 1;
    while (*cursor != '\0' &&
           g_state.option_value_count < HLE_SESSION_OPTION_VALUES_MAX) {
        const char *bar;
        size_t length;
        while (*cursor == ' ') ++cursor;
        bar = strchr(cursor, '|');
        length = bar == NULL ? strlen(cursor) : (size_t)(bar - cursor);
        while (length > 0u && cursor[length - 1u] == ' ') --length;
        if (length >= 64u) length = 63u;
        memcpy(g_state.option_values[g_state.option_value_count], cursor,
               length);
        g_state.option_values[g_state.option_value_count][length] = '\0';
        ++g_state.option_value_count;
        if (bar == NULL) break;
        cursor = bar + 1;
    }
    if (g_state.option_value_count > 0u) {
        snprintf(g_state.option_default, sizeof(g_state.option_default), "%s",
                 g_state.option_values[0]);
    }
}

static bool RETRO_CALLCONV hle_environment(unsigned command, void *data)
{
    switch (command) {
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
        return data != NULL &&
               *(const enum retro_pixel_format *)data ==
                   RETRO_PIXEL_FORMAT_XRGB8888;
    case RETRO_ENVIRONMENT_GET_CAN_DUPE:
        if (data == NULL) return false;
        *(bool *)data = true;
        return true;
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
        if (data == NULL) return false;
        ((struct retro_log_callback *)data)->log = hle_log;
        return true;
    case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS:
        return true;
    case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION:
        if (data == NULL) return false;
        *(unsigned *)data = g_state.option_version;
        return true;
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2: {
        const struct retro_core_options_v2 *options =
            (const struct retro_core_options_v2 *)data;
        const struct retro_core_option_v2_definition *definition;
        unsigned index;
        if (options == NULL || options->definitions == NULL) return false;
        definition = &options->definitions[0];
        g_state.registered_v2 = true;
        g_state.option_value_count = 0u;
        g_state.option_default[0] = '\0';
        if (definition->default_value != NULL) {
            snprintf(g_state.option_default, sizeof(g_state.option_default),
                     "%s", definition->default_value);
        }
        for (index = 0u;
             index < RETRO_NUM_CORE_OPTION_VALUES_MAX &&
             definition->values[index].value != NULL &&
             g_state.option_value_count < HLE_SESSION_OPTION_VALUES_MAX;
             ++index) {
            snprintf(g_state.option_values[g_state.option_value_count],
                     sizeof(g_state.option_values[0]), "%s",
                     definition->values[index].value);
            ++g_state.option_value_count;
        }
        return true;
    }
    case RETRO_ENVIRONMENT_SET_VARIABLES: {
        const struct retro_variable *variables =
            (const struct retro_variable *)data;
        unsigned index;
        if (variables == NULL) return false;
        g_state.registered_v0 = true;
        for (index = 0u; variables[index].key != NULL; ++index) {
            if (strcmp(variables[index].key, HLE_SESSION_OPTION_KEY) != 0) {
                continue;
            }
            hle_parse_v0_value(variables[index].value);
            break;
        }
        return true;
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        struct retro_variable *variable = (struct retro_variable *)data;
        if (variable == NULL || variable->key == NULL) return false;
        if (g_state.progress &&
            strcmp(variable->key, HLE_SESSION_PROGRESS_KEY) == 0) {
            variable->value = "enabled";
            return true;
        }
        if (strcmp(variable->key, HLE_SESSION_OPTION_KEY) != 0) return false;
        variable->value = g_state.option_value;
        return true;
    }
    default:
        return false;
    }
}

/* ------------------------------------------------------------- dlopen ABI */

static bool hle_load_symbol(void *library, const char *name, void *function,
                            size_t function_size)
{
    void *symbol = dlsym(library, name);
    if (symbol == NULL || function_size != sizeof(symbol)) return false;
    memcpy(function, &symbol, function_size);
    return true;
}

#define LOAD(api, library, member, symbol) \
    hle_load_symbol((library), (symbol), &(api)->member, sizeof((api)->member))

static bool hle_load_api(void *library, core_api *api)
{
    bool okay = true;
    memset(api, 0, sizeof(*api));
    okay = LOAD(api, library, set_environment, "retro_set_environment") && okay;
    okay = LOAD(api, library, set_video_refresh, "retro_set_video_refresh") &&
           okay;
    okay = LOAD(api, library, set_audio_sample, "retro_set_audio_sample") &&
           okay;
    okay = LOAD(api, library, set_audio_sample_batch,
                "retro_set_audio_sample_batch") && okay;
    okay = LOAD(api, library, set_input_poll, "retro_set_input_poll") && okay;
    okay = LOAD(api, library, set_input_state, "retro_set_input_state") && okay;
    okay = LOAD(api, library, api_version, "retro_api_version") && okay;
    okay = LOAD(api, library, get_system_info, "retro_get_system_info") && okay;
    okay = LOAD(api, library, get_system_av_info, "retro_get_system_av_info") &&
           okay;
    okay = LOAD(api, library, init, "retro_init") && okay;
    okay = LOAD(api, library, deinit, "retro_deinit") && okay;
    okay = LOAD(api, library, reset, "retro_reset") && okay;
    okay = LOAD(api, library, load_game, "retro_load_game") && okay;
    okay = LOAD(api, library, unload_game, "retro_unload_game") && okay;
    okay = LOAD(api, library, run, "retro_run") && okay;
    okay = LOAD(api, library, get_memory_data, "retro_get_memory_data") && okay;
    okay = LOAD(api, library, get_memory_size, "retro_get_memory_size") && okay;
    return okay;
}

static const char *hle_basename(const char *path)
{
    const char *slash = strrchr(path, '/');
    return slash == NULL ? path : slash + 1;
}

/* -------------------------------------------------------------- schedule */

static void hle_read_mailbox(const core_api *api, hle_report *report)
{
    const uint8_t *ram =
        (const uint8_t *)api->get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
    const size_t size = api->get_memory_size(RETRO_MEMORY_SYSTEM_RAM);
    const size_t offset =
        (size_t)(HLE_SESSION_MAILBOX_ADDRESS - HLE_SESSION_IWRAM_BASE);

    report->system_ram_size = size;
    if (ram == NULL || size != HLE_SESSION_IWRAM_SIZE) return;
    report->mailbox_magic = hle_read_u32(ram + offset);
    report->mailbox_version = hle_read_u32(ram + offset + 4u);
    report->mailbox_state = hle_read_u32(ram + offset + 8u);
    report->mailbox_case = hle_read_u32(ram + offset + 12u);
    report->mailbox_keyinput =
        hle_read_u16(ram + offset + HLE_SESSION_KEYINPUT_OFFSET);
    report->mailbox_boot_sp =
        hle_read_u32(ram + offset + HLE_SESSION_BOOT_SP_OFFSET);
    report->mailbox_present =
        report->mailbox_magic == HLE_SESSION_MAILBOX_MAGIC;
}

static void hle_run_schedule(const core_api *api, const hle_args *args,
                             hle_report *report)
{
    unsigned run;

    report->runs_count = args->runs;
    for (run = 1u; run <= args->runs; ++run) {
        hle_run_result *result = &report->runs[run - 1u];
        g_state.current_run = run;
        g_state.run_frame_seen = false;
        memset(g_state.run_frame_sha256, 0, sizeof(g_state.run_frame_sha256));
        api->run();
        result->frame_seen = g_state.run_frame_seen;
        if (g_state.run_frame_seen) {
            memcpy(result->frame_sha256, g_state.run_frame_sha256,
                   sizeof(result->frame_sha256));
        }
        if (args->reset_after != 0u && run == args->reset_after) {
            api->reset();
            report->reset_performed = true;
        }
    }
    hle_read_mailbox(api, report);
    report->reset_marker_seen = g_state.hle_reset_seen;
    report->reset_mask_reapplied =
        g_state.hle_reset_seen && strcmp(g_state.hle_reset_boot, "applied") == 0 &&
        g_state.hle_reset_mask == report->hle_mask;
    report->reset_boot_state_reapplied =
        g_state.hle_reset_seen && strcmp(g_state.hle_reset_boot, "applied") == 0;
    report->reset_post_pass =
        report->reset_performed && report->mailbox_state == 2u;
}

/* ---------------------------------------------------------------- report */

static void hle_json_string(const char *text)
{
    const unsigned char *cursor = (const unsigned char *)text;
    putchar('"');
    for (; *cursor != '\0'; ++cursor) {
        if (*cursor == '"' || *cursor == '\\') {
            putchar('\\');
            putchar((int)*cursor);
        } else if (*cursor < 0x20u) {
            printf("\\u%04x", (unsigned)*cursor);
        } else {
            putchar((int)*cursor);
        }
    }
    putchar('"');
}

static void hle_print_report(const hle_args *args, const hle_report *report,
                             const char *core_version, const char *module,
                             const char *rom_sha, size_t rom_length)
{
    const char *registration = "none";
    unsigned index;

    if (g_state.registered_v2) {
        registration = "v2";
    } else if (g_state.registered_v0) {
        registration = "v0";
    }
    printf("{\"schema_version\":\"gamebloke.libretro-hle-session/1\","
           "\"label\":");
    hle_json_string(args->label);
    printf(",\"build\":{\"core_version\":");
    hle_json_string(core_version);
    printf(",\"module\":");
    hle_json_string(module);
    printf("},\"fixture\":{\"image_sha256\":\"%s\",\"bytes\":%zu}", rom_sha,
           rom_length);
    printf(",\"core_option\":{\"key\":\"%s\",\"value\":",
           HLE_SESSION_OPTION_KEY);
    hle_json_string(args->option);
    printf(",\"api_version\":%u,\"registration\":", g_state.option_version);
    hle_json_string(registration);
    printf(",\"default_value\":");
    hle_json_string(g_state.option_default);
    printf(",\"values\":[");
    for (index = 0u; index < g_state.option_value_count; ++index) {
        if (index != 0u) putchar(',');
        hle_json_string(g_state.option_values[index]);
    }
    printf("]}");
    printf(",\"load\":{\"accepted\":%s,\"refusal_reason\":",
           report->load_accepted ? "true" : "false");
    hle_json_string(report->refusal_reason);
    printf("}");
    printf(",\"hle\":{\"mask\":\"0x%08x\",\"boot_state\":",
           report->hle_mask);
    hle_json_string(report->hle_boot_state);
    printf(",\"marker_seen\":%s}", report->hle_marker_seen ? "true" : "false");
    printf(",\"runs\":[");
    for (index = 0u; index < report->runs_count; ++index) {
        const hle_run_result *result = &report->runs[index];
        const hle_run_marker *marker = &g_state.markers[index];
        if (index != 0u) putchar(',');
        printf("{\"run\":%u,\"epoch_start\":%" PRIu64 ",\"epoch_end\":%" PRIu64
               ",\"capture_state\":%u,\"captured_rows\":%u,\"fresh\":%s,"
               "\"frame_sha256\":\"%s\"}",
               index + 1u, marker->epoch_start, marker->epoch_end,
               marker->capture_state, marker->captured_rows,
               marker->fresh != 0u ? "true" : "false",
               result->frame_seen ? result->frame_sha256 : "");
    }
    printf("]");
    printf(",\"reset\":{\"performed\":%s,\"marker_seen\":%s,"
           "\"mask_reapplied\":%s,\"boot_state_reapplied\":%s,"
           "\"post_reset_pass\":%s}",
           report->reset_performed ? "true" : "false",
           report->reset_marker_seen ? "true" : "false",
           report->reset_mask_reapplied ? "true" : "false",
           report->reset_boot_state_reapplied ? "true" : "false",
           report->reset_post_pass ? "true" : "false");
    printf(",\"mailbox\":{\"present\":%s,\"magic\":\"0x%08x\",\"version\":%u,"
           "\"state\":%u,\"case_id\":%u,\"keyinput\":\"0x%04x\","
           "\"boot_sp_usr\":\"0x%08x\"}",
           report->mailbox_present ? "true" : "false", report->mailbox_magic,
           report->mailbox_version, report->mailbox_state, report->mailbox_case,
           (unsigned)report->mailbox_keyinput, report->mailbox_boot_sp);
    printf(",\"memory\":{\"system_ram_size\":%zu,\"save_ram_size\":%zu}",
           report->system_ram_size, report->save_ram_size);
    printf(",\"progress\":{\"line_count\":%u,\"lines\":[",
           g_state.progress_line_count);
    for (index = 0u; index < g_state.progress_line_count &&
                     index < HLE_SESSION_PROGRESS_LINES_MAX; ++index) {
        if (index != 0u) putchar(',');
        hle_json_string(g_state.progress_lines[index]);
    }
    printf("]}}\n");
}

/* ------------------------------------------------------------------- main */

int main(int argc, char **argv)
{
    hle_args args;
    core_api api;
    hle_report report;
    struct retro_system_info info;
    struct retro_game_info game;
    char core_version[64];
    char rom_sha[GBL_SHA256_HEX_CAPACITY];
    uint8_t *rom = NULL;
    size_t rom_length = 0u;
    int refusal = 0;
    void *library;
    const char *bad;
    const void *system_ram;
    size_t system_ram_size;

    if (argc < 2) return hle_usage("usage");
    bad = hle_parse(argc, argv, &args);
    if (bad != NULL) return hle_usage(bad);
    memset(&report, 0, sizeof(report));
    memset(&g_state, 0, sizeof(g_state));
    g_state.option_version = args.option_version;
    g_state.option_value = args.option;
    g_state.hold_a = args.hold_a;
    g_state.progress = args.progress;
    g_state.start_at = args.start_at;
    snprintf(report.hle_boot_state, sizeof(report.hle_boot_state),
             "not-applied");

    if (!hle_read_rom(args.rom, &rom, &rom_length, &refusal)) {
        return hle_refuse(refusal == 1 ? "rom-open-refused" : "rom-shape-refused");
    }
    if (!gbl_sha256_span(rom, rom_length, rom_sha) ||
        strcmp(rom_sha, args.expect_sha) != 0) {
        free(rom);
        return hle_refuse("image-sha-mismatch");
    }

    library = dlopen(args.module, RTLD_NOW | RTLD_LOCAL);
    if (library == NULL) {
        free(rom);
        return hle_refuse("module-open-refused");
    }
    if (!hle_load_api(library, &api) || api.api_version() != RETRO_API_VERSION) {
        (void)dlclose(library);
        free(rom);
        return hle_refuse("abi-symbol-missing");
    }
    memset(&info, 0, sizeof(info));
    api.get_system_info(&info);
    /* Copy before dlclose: the module owns the returned string storage. */
    snprintf(core_version, sizeof(core_version), "%s",
             info.library_version != NULL ? info.library_version : "");

    api.set_environment(hle_environment);
    if (!g_state.registered_v2 && !g_state.registered_v0) {
        (void)dlclose(library);
        free(rom);
        return hle_refuse("option-unregistered");
    }
    api.set_video_refresh(hle_video);
    api.set_audio_sample(hle_audio_sample);
    api.set_audio_sample_batch(hle_audio_batch);
    api.set_input_poll(hle_input_poll);
    api.set_input_state(hle_input_state);
    api.init();

    if (api.get_memory_data(RETRO_MEMORY_SYSTEM_RAM) != NULL ||
        api.get_memory_size(RETRO_MEMORY_SYSTEM_RAM) != 0u) {
        api.deinit();
        (void)dlclose(library);
        free(rom);
        return hle_refuse("system-ram-unexpected");
    }

    memset(&game, 0, sizeof(game));
    game.data = rom;
    game.size = rom_length;
    report.load_accepted = api.load_game(&game);
    if (!report.load_accepted) {
        snprintf(report.refusal_reason, sizeof(report.refusal_reason), "%s",
                 g_state.last_error);
        report.hle_mask = 0u;
        snprintf(report.hle_boot_state, sizeof(report.hle_boot_state),
                 "not-applied");
        report.hle_marker_seen = g_state.hle_option_seen;
        api.deinit();
        (void)dlclose(library);
        free(rom);
        hle_print_report(&args, &report, core_version,
                         hle_basename(args.module), rom_sha, rom_length);
        return 0;
    }

    system_ram = api.get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
    system_ram_size = api.get_memory_size(RETRO_MEMORY_SYSTEM_RAM);
    if (system_ram == NULL || system_ram_size != HLE_SESSION_IWRAM_SIZE) {
        api.unload_game();
        api.deinit();
        (void)dlclose(library);
        free(rom);
        return hle_refuse("system-ram-unexpected");
    }
    report.system_ram_size = system_ram_size;
    report.save_ram_size = api.get_memory_size(RETRO_MEMORY_SAVE_RAM);
    if (api.get_memory_data(RETRO_MEMORY_SAVE_RAM) != NULL ||
        report.save_ram_size != 0u) {
        api.unload_game();
        api.deinit();
        (void)dlclose(library);
        free(rom);
        return hle_refuse("system-ram-unexpected");
    }

    report.hle_marker_seen = g_state.hle_option_seen;
    report.hle_mask = g_state.hle_option_seen ? g_state.hle_option_mask : 0u;
    if (g_state.hle_option_seen) {
        snprintf(report.hle_boot_state, sizeof(report.hle_boot_state), "%s",
                 g_state.hle_option_boot);
    }

    hle_run_schedule(&api, &args, &report);
    api.unload_game();
    if (api.get_memory_data(RETRO_MEMORY_SYSTEM_RAM) != NULL ||
        api.get_memory_size(RETRO_MEMORY_SYSTEM_RAM) != 0u) {
        api.deinit();
        (void)dlclose(library);
        free(rom);
        return hle_refuse("system-ram-unexpected");
    }
    api.deinit();
    (void)dlclose(library);
    free(rom);

    hle_print_report(&args, &report, core_version,
                     hle_basename(args.module), rom_sha, rom_length);
    return 0;
}
