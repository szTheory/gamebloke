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
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <limits.h>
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
#define HLE_SESSION_QUALIFICATION_KEY "gamebloke_qualification"
#define HLE_SESSION_PROGRESS_PREFIX "Gamebloke progress"
#define HLE_SESSION_PROGRESS_LINES_MAX 16u
#define HLE_SESSION_OPTION_VALUES_MAX 8u
#define HLE_SESSION_AUDIO_PENDING_MAX 65536u
#define HLE_SESSION_AUDIO_RUN_BYTES_MAX (HLE_SESSION_AUDIO_PENDING_MAX * 4u)
#define HLE_SESSION_AUDIO_PREFIX_MAX 16u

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
typedef size_t (*retro_serialize_size_fn)(void);
typedef bool (*retro_serialize_fn)(void *, size_t);
typedef bool (*retro_unserialize_fn)(const void *, size_t);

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
    retro_serialize_size_fn serialize_size;
    retro_serialize_fn serialize;
    retro_unserialize_fn unserialize;
} core_api;

typedef enum hle_checkpoint_mode {
    HLE_CHECKPOINT_NONE = 0,
    HLE_CHECKPOINT_CAPTURE,
    HLE_CHECKPOINT_RESTORE,
    HLE_CHECKPOINT_FRESH
} hle_checkpoint_mode;

typedef struct hle_args {
    const char *module;
    const char *rom;
    const char *expect_sha;
    const char *option;
    const char *qualification;
    const char *label;
    unsigned option_version;
    unsigned runs;
    unsigned reset_after;
    bool hold_a;
    bool progress;
    unsigned start_at;
    hle_checkpoint_mode checkpoint_mode;
    const char *checkpoint_path;
    unsigned checkpoint_after;
    unsigned checkpoint_prime;
    unsigned run_offset;
    unsigned audio_accept;
    bool audio_accept_limited;
} hle_args;

typedef struct hle_run_marker {
    bool seen;
    uint64_t epoch_start;
    uint64_t epoch_end;
    unsigned capture_state;
    unsigned captured_rows;
    unsigned fresh;
    uint64_t guest_cycles;
} hle_run_marker;

typedef struct hle_run_result {
    bool frame_seen;
    char frame_sha256[GBL_SHA256_HEX_CAPACITY];
    unsigned run;
    unsigned marker_run;
    bool marker_seen;
    uint64_t guest_cycles;
    bool mailbox_present;
    uint32_t mailbox_state;
    uint32_t mailbox_case;
    uint16_t mailbox_keyinput;
    unsigned video_callbacks;
    unsigned video_null_callbacks;
    unsigned video_pixel_callbacks;
    unsigned video_fresh;
    uint64_t audio_offered_frames;
    uint64_t audio_accepted_frames;
    size_t audio_byte_count;
    char audio_sha256[GBL_SHA256_HEX_CAPACITY];
    unsigned audio_prefix_count;
    int16_t audio_prefix[HLE_SESSION_AUDIO_PREFIX_MAX * 2u];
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
    unsigned checkpoint_prime_runs;
    size_t checkpoint_state_bytes;
    bool checkpoint_restored;
    bool checkpoint_serialized;
    unsigned checkpoint_after;
    uint64_t pending_audio_frames;
    char pending_audio_sha256[GBL_SHA256_HEX_CAPACITY];
    unsigned pending_audio_prefix_count;
    int16_t pending_audio_prefix[HLE_SESSION_AUDIO_PREFIX_MAX * 2u];
} hle_report;

/*
 * Callback state. Libretro callbacks carry no user pointer, so observations
 * live in one file-scope record.
 */
typedef struct hle_state {
    unsigned option_version;
    const char *option_value;
    const char *qualification_value;
    bool registered_v2;
    bool registered_v0;
    char option_default[64];
    char option_values[HLE_SESSION_OPTION_VALUES_MAX][64];
    unsigned option_value_count;
    char qualification_default[64];
    char qualification_values[HLE_SESSION_OPTION_VALUES_MAX][64];
    unsigned qualification_value_count;
    bool session_line_seen;
    char session_qualification[16];
    char session_timeline_sha256[GBL_SHA256_HEX_CAPACITY];
    char session_build_id[96];
    char session_rom_sha256[GBL_SHA256_HEX_CAPACITY];
    char session_hle_mask[16];
    char session_run_nonce[40];
    char session_guest_cycles[24];
    char session_guest_instructions[24];
    char session_semantic_digest[GBL_SHA256_HEX_CAPACITY];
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
    unsigned current_result;
    unsigned audio_accept;
    bool audio_accept_limited;
    bool checkpoint_mode;
    bool checkpoint_audio_error;
    hle_run_result *results;
    size_t audio_run_byte_count;
    uint8_t audio_run_bytes[HLE_SESSION_AUDIO_RUN_BYTES_MAX];
    size_t pending_audio_count;
    int16_t pending_audio[HLE_SESSION_AUDIO_PENDING_MAX * 2u];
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
    static const char *const names[19] = {
        "--module", "--rom", "--expect-sha", "--option", "--option-version",
        "--runs", "--reset-after", "--label", "--hold-a", "--progress",
        "--start-at", "--checkpoint-capture", "--checkpoint-after",
        "--checkpoint-restore", "--checkpoint-no-restore", "--run-offset",
        "--audio-accept", "--checkpoint-prime", "--qualification"
    };
    bool seen[19] = { false };
    int index = 1;
    unsigned n;
    uint64_t number = 0u;

    memset(args, 0, sizeof(*args));
    args->option = "none";
    args->qualification = "off";
    args->label = "session";
    args->option_version = 2u;
    args->runs = 4u;
    args->audio_accept = UINT_MAX;
    while (index < argc) {
        unsigned which = 19u;
        const char *value;
        for (n = 0u; n < 19u; ++n) {
            if (strcmp(argv[index], names[n]) == 0) which = n;
        }
        if (which == 19u) return "unknown";
        if (seen[which]) return names[which];
        seen[which] = true;
        if (which == 8u || which == 9u || which == 14u) {
            if (which == 8u) args->hold_a = true;
            if (which == 9u) args->progress = true;
            if (which == 14u) args->checkpoint_mode = HLE_CHECKPOINT_FRESH;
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
        case 11:
            if (value[0] == '\0') return names[which];
            args->checkpoint_mode = HLE_CHECKPOINT_CAPTURE;
            args->checkpoint_path = value;
            break;
        case 12:
            if (!hle_decimal(value, HLE_SESSION_RUNS_MAX, &number) ||
                number < 1u) {
                return names[which];
            }
            args->checkpoint_after = (unsigned)number;
            break;
        case 13:
            if (value[0] == '\0') return names[which];
            args->checkpoint_mode = HLE_CHECKPOINT_RESTORE;
            args->checkpoint_path = value;
            break;
        case 15:
            if (!hle_decimal(value, HLE_SESSION_RUNS_MAX, &number)) {
                return names[which];
            }
            args->run_offset = (unsigned)number;
            break;
        case 16:
            if (!hle_decimal(value, HLE_SESSION_AUDIO_PENDING_MAX, &number)) {
                return names[which];
            }
            args->audio_accept = (unsigned)number;
            args->audio_accept_limited = true;
            break;
        case 17:
            if (!hle_decimal(value, HLE_SESSION_RUNS_MAX, &number)) {
                return names[which];
            }
            args->checkpoint_prime = (unsigned)number;
            break;
        case 18:
            /* The core owns the value vocabulary; a bogus value must reach it
             * so its refusal is exercised. Only the length is bounded here. */
            if (value[0] == '\0' || strlen(value) >= 16u) {
                return names[which];
            }
            args->qualification = value;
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
    if (args->run_offset + args->runs > HLE_SESSION_RUNS_MAX ||
        args->checkpoint_prime + args->run_offset + args->runs >
            HLE_SESSION_RUNS_MAX) {
        return "--runs";
    }
    if (args->checkpoint_mode == HLE_CHECKPOINT_CAPTURE) {
        if (!seen[12] || args->checkpoint_after >= args->runs ||
            args->checkpoint_prime != 0u || args->run_offset != 0u) {
            return "--checkpoint-after";
        }
    } else if (args->checkpoint_mode == HLE_CHECKPOINT_RESTORE) {
        if (args->checkpoint_after != 0u || args->run_offset == 0u) {
            return "--run-offset";
        }
    } else if (args->checkpoint_mode == HLE_CHECKPOINT_FRESH) {
        if (args->checkpoint_after != 0u || args->checkpoint_prime != 0u ||
            args->run_offset == 0u) {
            return "--run-offset";
        }
    } else if (args->checkpoint_after != 0u || args->checkpoint_prime != 0u ||
               args->run_offset != 0u) {
        return "--checkpoint-no-restore";
    }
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

/* Copy one space-delimited `key=value` field out of a telemetry line. */
static bool hle_line_field(const char *line, const char *key, char *out,
                           size_t capacity)
{
    char needle[64];
    const char *found;
    size_t length = 0u;

    if (capacity == 0u) return false;
    (void)snprintf(needle, sizeof(needle), " %s=", key);
    found = strstr(line, needle);
    if (found == NULL) return false;
    found += strlen(needle);
    while (found[length] != '\0' && found[length] != ' ' &&
           found[length] != '\n' && length + 1u < capacity) {
        out[length] = found[length];
        ++length;
    }
    out[length] = '\0';
    return length != 0u;
}

static void hle_parse_marker(const char *message)
{
    unsigned run = 0u;
    unsigned capture_state = 0u;
    unsigned captured_rows = 0u;
    unsigned fresh = 0u;
    unsigned mask = 0u;
    unsigned long long start_epoch = 0u;
    unsigned long long end_epoch = 0u;
    unsigned long long guest_cycles = 0u;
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
               " end_epoch=%llu capture_state=%u captured_rows=%u fresh=%u"
               " guest_cycles=%llu",
               &run, &start_epoch, &end_epoch, &capture_state, &captured_rows,
               &fresh, &guest_cycles) == 7) {
        if (run >= 1u && run <= HLE_SESSION_RUNS_MAX) {
            hle_run_marker *marker = &g_state.markers[run - 1u];
            marker->seen = true;
            marker->epoch_start = (uint64_t)start_epoch;
            marker->epoch_end = (uint64_t)end_epoch;
            marker->capture_state = capture_state;
            marker->captured_rows = captured_rows;
            marker->fresh = fresh;
            marker->guest_cycles = (uint64_t)guest_cycles;
        }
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
    char message[1024];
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
    if (strncmp(message, "Gamebloke telemetry", 19) == 0 &&
        strstr(message, "kind=session") != NULL) {
        g_state.session_line_seen = true;
        (void)hle_line_field(message, "input_timeline_sha256",
                             g_state.session_timeline_sha256,
                             sizeof(g_state.session_timeline_sha256));
        (void)hle_line_field(message, "qualification",
                             g_state.session_qualification,
                             sizeof(g_state.session_qualification));
        (void)hle_line_field(message, "build_id", g_state.session_build_id,
                             sizeof(g_state.session_build_id));
        (void)hle_line_field(message, "rom_sha256",
                             g_state.session_rom_sha256,
                             sizeof(g_state.session_rom_sha256));
        (void)hle_line_field(message, "hle_mask", g_state.session_hle_mask,
                             sizeof(g_state.session_hle_mask));
        (void)hle_line_field(message, "run_nonce",
                             g_state.session_run_nonce,
                             sizeof(g_state.session_run_nonce));
        (void)hle_line_field(message, "guest_cycles",
                             g_state.session_guest_cycles,
                             sizeof(g_state.session_guest_cycles));
        (void)hle_line_field(message, "guest_instructions",
                             g_state.session_guest_instructions,
                             sizeof(g_state.session_guest_instructions));
        (void)hle_line_field(message, "semantic_digest",
                             g_state.session_semantic_digest,
                             sizeof(g_state.session_semantic_digest));
    }
    hle_parse_marker(message);
}

static void RETRO_CALLCONV hle_video(const void *data, unsigned width,
                                     unsigned height, size_t pitch)
{
    hle_run_result *result = g_state.results == NULL
        ? NULL : &g_state.results[g_state.current_result];
    if (result != NULL) {
        ++result->video_callbacks;
        if (data == NULL) ++result->video_null_callbacks;
    }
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
    if (result != NULL) ++result->video_pixel_callbacks;
}

static bool hle_audio_record(const int16_t *data, size_t frames,
                             size_t accepted, bool update_pending)
{
    hle_run_result *result = g_state.results == NULL
        ? NULL : &g_state.results[g_state.current_result];
    size_t frame;
    size_t sample_index;
    size_t byte_count;

    if (frames > HLE_SESSION_AUDIO_PENDING_MAX || frames > SIZE_MAX / 4u) {
        return false;
    }
    byte_count = frames * 4u;
    if (byte_count > sizeof(g_state.audio_run_bytes) -
                         g_state.audio_run_byte_count) {
        return false;
    }
    if (result != NULL) {
        result->audio_offered_frames += (uint64_t)frames;
        result->audio_accepted_frames += (uint64_t)accepted;
        if (result->audio_prefix_count < HLE_SESSION_AUDIO_PREFIX_MAX) {
            const size_t remaining = HLE_SESSION_AUDIO_PREFIX_MAX -
                                     result->audio_prefix_count;
            const size_t copy_frames = frames < remaining ? frames : remaining;
            for (frame = 0u; frame < copy_frames; ++frame) {
                result->audio_prefix[(result->audio_prefix_count + frame) * 2u] =
                    data[frame * 2u];
                result->audio_prefix[(result->audio_prefix_count + frame) * 2u + 1u] =
                    data[frame * 2u + 1u];
            }
            result->audio_prefix_count += (unsigned)copy_frames;
        }
    }
    for (sample_index = 0u; sample_index < frames * 2u; ++sample_index) {
        const uint16_t sample = (uint16_t)data[sample_index];
        g_state.audio_run_bytes[g_state.audio_run_byte_count++] =
            (uint8_t)(sample & UINT16_C(0x00FF));
        g_state.audio_run_bytes[g_state.audio_run_byte_count++] =
            (uint8_t)(sample >> 8u);
    }
    if (update_pending && frames > 0u) {
        g_state.pending_audio_count = frames - accepted;
    }
    if (update_pending && g_state.pending_audio_count > 0u) {
        memmove(g_state.pending_audio, data + accepted * 2u,
                g_state.pending_audio_count * 2u * sizeof(int16_t));
    }
    return true;
}

static void RETRO_CALLCONV hle_audio_sample(int16_t left, int16_t right)
{
    const int16_t pair[2] = { left, right };
    if (!hle_audio_record(pair, 1u, 1u, false)) {
        g_state.checkpoint_audio_error = true;
    }
}

static size_t RETRO_CALLCONV hle_audio_batch(const int16_t *data, size_t frames)
{
    size_t accepted = frames;
    if (data == NULL && frames != 0u) {
        g_state.checkpoint_audio_error = true;
        return 0u;
    }
    if (g_state.audio_accept_limited && accepted > g_state.audio_accept) {
        accepted = g_state.audio_accept;
    }
    if (!hle_audio_record(data, frames, accepted, true)) {
        g_state.checkpoint_audio_error = true;
        return 0u;
    }
    return accepted;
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

/* Parse one legacy "Description; value|value" row into a default and a bounded
 * value list. Used for both the HLE option and the qualification option. */
static void hle_parse_v0_value(const char *text, char default_out[64],
                               char values[HLE_SESSION_OPTION_VALUES_MAX][64],
                               unsigned *count_out)
{
    const char *cursor;
    const char *semicolon;

    *count_out = 0u;
    default_out[0] = '\0';
    if (text == NULL) return;
    semicolon = strchr(text, ';');
    cursor = semicolon == NULL ? text : semicolon + 1;
    while (*cursor != '\0' &&
           *count_out < HLE_SESSION_OPTION_VALUES_MAX) {
        const char *bar;
        size_t length;
        while (*cursor == ' ') ++cursor;
        bar = strchr(cursor, '|');
        length = bar == NULL ? strlen(cursor) : (size_t)(bar - cursor);
        while (length > 0u && cursor[length - 1u] == ' ') --length;
        if (length >= 64u) length = 63u;
        memcpy(values[*count_out], cursor, length);
        values[*count_out][length] = '\0';
        ++*count_out;
        if (bar == NULL) break;
        cursor = bar + 1;
    }
    if (*count_out > 0u) {
        snprintf(default_out, 64, "%s", values[0]);
    }
}

/* Record one v2 definition's default and values into the matching option. */
static void hle_record_v2_definition(
    const struct retro_core_option_v2_definition *definition,
    char default_out[64], char values[HLE_SESSION_OPTION_VALUES_MAX][64],
    unsigned *count_out)
{
    unsigned index;

    *count_out = 0u;
    default_out[0] = '\0';
    if (definition->default_value != NULL) {
        snprintf(default_out, 64, "%s", definition->default_value);
    }
    for (index = 0u;
         index < RETRO_NUM_CORE_OPTION_VALUES_MAX &&
         definition->values[index].value != NULL &&
         *count_out < HLE_SESSION_OPTION_VALUES_MAX;
         ++index) {
        snprintf(values[*count_out], 64, "%s",
                 definition->values[index].value);
        ++*count_out;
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
        unsigned index;
        if (options == NULL || options->definitions == NULL) return false;
        g_state.registered_v2 = true;
        g_state.option_value_count = 0u;
        g_state.option_default[0] = '\0';
        g_state.qualification_value_count = 0u;
        g_state.qualification_default[0] = '\0';
        /* Inspect every definition by key: the qualification option is not
         * definitions[0]. */
        for (index = 0u; options->definitions[index].key != NULL; ++index) {
            const struct retro_core_option_v2_definition *definition =
                &options->definitions[index];
            if (strcmp(definition->key, HLE_SESSION_OPTION_KEY) == 0) {
                hle_record_v2_definition(definition, g_state.option_default,
                                         g_state.option_values,
                                         &g_state.option_value_count);
            } else if (strcmp(definition->key,
                              HLE_SESSION_QUALIFICATION_KEY) == 0) {
                hle_record_v2_definition(
                    definition, g_state.qualification_default,
                    g_state.qualification_values,
                    &g_state.qualification_value_count);
            }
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
            if (strcmp(variables[index].key, HLE_SESSION_OPTION_KEY) == 0) {
                hle_parse_v0_value(variables[index].value,
                                   g_state.option_default,
                                   g_state.option_values,
                                   &g_state.option_value_count);
            } else if (strcmp(variables[index].key,
                              HLE_SESSION_QUALIFICATION_KEY) == 0) {
                hle_parse_v0_value(variables[index].value,
                                   g_state.qualification_default,
                                   g_state.qualification_values,
                                   &g_state.qualification_value_count);
            }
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
        if (strcmp(variable->key, HLE_SESSION_QUALIFICATION_KEY) == 0) {
            variable->value = g_state.qualification_value;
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
    okay = LOAD(api, library, serialize_size, "retro_serialize_size") && okay;
    okay = LOAD(api, library, serialize, "retro_serialize") && okay;
    okay = LOAD(api, library, unserialize, "retro_unserialize") && okay;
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

static bool hle_write_all(int fd, const uint8_t *bytes, size_t length)
{
    size_t offset = 0u;
    while (offset < length) {
        const ssize_t count = write(fd, bytes + offset, length - offset);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) return false;
        offset += (size_t)count;
    }
    return true;
}

static bool hle_read_all(int fd, uint8_t *bytes, size_t length)
{
    size_t offset = 0u;
    while (offset < length) {
        const ssize_t count = read(fd, bytes + offset, length - offset);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) return false;
        offset += (size_t)count;
    }
    return true;
}

static bool hle_checkpoint_write(const core_api *api, const hle_args *args,
                                hle_report *report)
{
    const size_t size = api->serialize_size();
    uint8_t *bytes;
    int fd;
    bool okay;

    if (size == 0u || size > (size_t)(32u * 1024u * 1024u)) return false;
    bytes = malloc(size);
    if (bytes == NULL) return false;
    if (!api->serialize(bytes, size)) {
        free(bytes);
        return false;
    }
    fd = open(args->checkpoint_path,
              O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW,
              S_IRUSR | S_IWUSR);
    if (fd < 0) {
        free(bytes);
        return false;
    }
    okay = hle_write_all(fd, bytes, size);
    if (close(fd) != 0) okay = false;
    if (!okay) (void)unlink(args->checkpoint_path);
    free(bytes);
    if (!okay) return false;

    report->checkpoint_state_bytes = size;
    report->checkpoint_serialized = true;
    report->checkpoint_after = args->checkpoint_after;
    report->pending_audio_frames = (uint64_t)g_state.pending_audio_count;
    report->pending_audio_prefix_count = (unsigned)(
        g_state.pending_audio_count < HLE_SESSION_AUDIO_PREFIX_MAX
            ? g_state.pending_audio_count : HLE_SESSION_AUDIO_PREFIX_MAX);
    if (report->pending_audio_frames > 0u) {
        size_t index;
        for (index = 0u; index < report->pending_audio_prefix_count; ++index) {
            report->pending_audio_prefix[index * 2u] =
                g_state.pending_audio[index * 2u];
            report->pending_audio_prefix[index * 2u + 1u] =
                g_state.pending_audio[index * 2u + 1u];
        }
        for (index = 0u; index < (size_t)report->pending_audio_frames * 2u;
             ++index) {
            const uint16_t sample = (uint16_t)g_state.pending_audio[index];
            g_state.audio_run_bytes[index * 2u] =
                (uint8_t)(sample & UINT16_C(0x00FF));
            g_state.audio_run_bytes[index * 2u + 1u] = (uint8_t)(sample >> 8u);
        }
        if (!gbl_sha256_span(g_state.audio_run_bytes,
                             (size_t)report->pending_audio_frames * 4u,
                             report->pending_audio_sha256)) {
            return false;
        }
    } else if (!gbl_sha256_span(NULL, 0u, report->pending_audio_sha256)) {
        return false;
    }
    return true;
}

static bool hle_checkpoint_restore(const core_api *api, const hle_args *args,
                                   hle_report *report)
{
    struct stat info;
    const size_t expected = api->serialize_size();
    uint8_t *bytes;
    int fd;
    bool okay;

    if (expected == 0u || expected > (size_t)(32u * 1024u * 1024u)) {
        return false;
    }
    fd = open(args->checkpoint_path, O_RDONLY | O_NOFOLLOW);
    if (fd < 0) return false;
    if (fstat(fd, &info) != 0 || !S_ISREG(info.st_mode) || info.st_size < 0 ||
        (uintmax_t)info.st_size != (uintmax_t)expected) {
        (void)close(fd);
        return false;
    }
    bytes = malloc(expected);
    if (bytes == NULL) {
        (void)close(fd);
        return false;
    }
    okay = hle_read_all(fd, bytes, expected);
    if (close(fd) != 0) okay = false;
    if (okay) okay = api->unserialize(bytes, expected);
    free(bytes);
    if (!okay) return false;
    report->checkpoint_state_bytes = expected;
    report->checkpoint_restored = true;
    return true;
}

static bool hle_checkpoint_audio_hash(hle_run_result *result)
{
    result->audio_byte_count = g_state.audio_run_byte_count;
    return gbl_sha256_span(g_state.audio_run_bytes,
                           g_state.audio_run_byte_count,
                           result->audio_sha256);
}

static void hle_observe_mailbox(const core_api *api, hle_run_result *result)
{
    const uint8_t *ram =
        (const uint8_t *)api->get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
    const size_t size = api->get_memory_size(RETRO_MEMORY_SYSTEM_RAM);
    const size_t offset =
        (size_t)(HLE_SESSION_MAILBOX_ADDRESS - HLE_SESSION_IWRAM_BASE);
    if (ram == NULL || size != HLE_SESSION_IWRAM_SIZE) return;
    result->mailbox_present =
        hle_read_u32(ram + offset) == HLE_SESSION_MAILBOX_MAGIC;
    result->mailbox_state = hle_read_u32(ram + offset + 8u);
    result->mailbox_case = hle_read_u32(ram + offset + 12u);
    result->mailbox_keyinput =
        hle_read_u16(ram + offset + HLE_SESSION_KEYINPUT_OFFSET);
}

static bool hle_run_one(const core_api *api, unsigned run_number,
                        unsigned marker_number, unsigned result_index,
                        hle_report *report)
{
    hle_run_result *result = &report->runs[result_index];
    const hle_run_marker *marker;

    memset(result, 0, sizeof(*result));
    result->run = run_number;
    result->marker_run = marker_number;
    g_state.current_run = run_number;
    g_state.current_result = result_index;
    g_state.audio_run_byte_count = 0u;
    g_state.run_frame_seen = false;
    memset(g_state.run_frame_sha256, 0, sizeof(g_state.run_frame_sha256));
    api->run();
    result->frame_seen = g_state.run_frame_seen;
    if (g_state.run_frame_seen) {
        memcpy(result->frame_sha256, g_state.run_frame_sha256,
               sizeof(result->frame_sha256));
    }
    if (!hle_checkpoint_audio_hash(result)) return false;
    marker = marker_number >= 1u && marker_number <= HLE_SESSION_RUNS_MAX
        ? &g_state.markers[marker_number - 1u] : NULL;
    if (marker != NULL) {
        result->marker_seen = marker->seen;
        result->guest_cycles = marker->guest_cycles;
        result->video_fresh = marker->fresh;
    }
    hle_observe_mailbox(api, result);
    return !g_state.checkpoint_audio_error;
}

static bool hle_run_schedule(const core_api *api, const hle_args *args,
                             hle_report *report)
{
    unsigned run;
    unsigned result_index = 0u;

    report->checkpoint_prime_runs = args->checkpoint_prime;
    report->checkpoint_after = args->checkpoint_after;
    if (args->checkpoint_mode == HLE_CHECKPOINT_RESTORE &&
        args->checkpoint_prime > 0u) {
        for (run = 1u; run <= args->checkpoint_prime; ++run) {
            if (!hle_run_one(api, run, run, result_index++, report)) return false;
        }
    }
    if (args->checkpoint_mode == HLE_CHECKPOINT_RESTORE &&
        !hle_checkpoint_restore(api, args, report)) {
        return false;
    }
    report->runs_count = args->runs + args->checkpoint_prime;
    for (run = 1u; run <= args->runs; ++run) {
        const unsigned global_run = args->run_offset + run;
        const unsigned marker_run = args->checkpoint_mode == HLE_CHECKPOINT_FRESH
            ? run : global_run;
        if (!hle_run_one(api, global_run, marker_run, result_index++, report)) {
            return false;
        }
        if (args->checkpoint_mode == HLE_CHECKPOINT_CAPTURE &&
            run == args->checkpoint_after &&
            !hle_checkpoint_write(api, args, report)) {
            return false;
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
    return true;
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

static void hle_print_audio_prefix(const int16_t *samples, unsigned frames)
{
    unsigned index;
    putchar('[');
    for (index = 0u; index < frames; ++index) {
        if (index != 0u) putchar(',');
        printf("[%d,%d]", (int)samples[index * 2u],
               (int)samples[index * 2u + 1u]);
    }
    putchar(']');
}

static const char *hle_checkpoint_mode_name(hle_checkpoint_mode mode)
{
    switch (mode) {
    case HLE_CHECKPOINT_CAPTURE: return "capture";
    case HLE_CHECKPOINT_RESTORE: return "restore";
    case HLE_CHECKPOINT_FRESH: return "fresh";
    default: return "none";
    }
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
    printf(",\"qualification\":{\"key\":\"%s\",\"value\":",
           HLE_SESSION_QUALIFICATION_KEY);
    hle_json_string(args->qualification);
    printf(",\"default\":");
    hle_json_string(g_state.qualification_default);
    printf(",\"values\":[");
    for (index = 0u; index < g_state.qualification_value_count; ++index) {
        if (index != 0u) putchar(',');
        hle_json_string(g_state.qualification_values[index]);
    }
    printf("],\"session\":{\"qualification\":");
    hle_json_string(g_state.session_qualification);
    printf(",\"input_timeline_sha256\":");
    hle_json_string(g_state.session_timeline_sha256);
    printf(",\"build_id\":");
    hle_json_string(g_state.session_build_id);
    printf(",\"rom_sha256\":");
    hle_json_string(g_state.session_rom_sha256);
    printf(",\"hle_mask\":");
    hle_json_string(g_state.session_hle_mask);
    printf(",\"run_nonce\":");
    hle_json_string(g_state.session_run_nonce);
    printf(",\"guest_cycles\":");
    hle_json_string(g_state.session_guest_cycles);
    printf(",\"guest_instructions\":");
    hle_json_string(g_state.session_guest_instructions);
    printf(",\"semantic_digest\":");
    hle_json_string(g_state.session_semantic_digest);
    printf("},\"run_keyinput\":[");
    for (index = 0u; index < report->runs_count; ++index) {
        if (index != 0u) putchar(',');
        printf("\"0x%04x\"", (unsigned)report->runs[index].mailbox_keyinput);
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
        const unsigned marker_run = result->marker_run != 0u
            ? result->marker_run : index + 1u;
        const hle_run_marker *marker = marker_run <= HLE_SESSION_RUNS_MAX
            ? &g_state.markers[marker_run - 1u] : &g_state.markers[0];
        if (index != 0u) putchar(',');
        printf("{\"run\":%u,\"epoch_start\":%" PRIu64 ",\"epoch_end\":%" PRIu64
               ",\"capture_state\":%u,\"captured_rows\":%u,\"fresh\":%s,"
               "\"frame_sha256\":\"%s\"}",
               result->run != 0u ? result->run : index + 1u,
               marker->epoch_start, marker->epoch_end,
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
    printf("]}");
    if (args->checkpoint_mode != HLE_CHECKPOINT_NONE) {
        printf(",\"checkpoint\":{\"mode\":\"");
        fputs(hle_checkpoint_mode_name(args->checkpoint_mode), stdout);
        printf("\",\"restored\":%s,\"state_bytes\":%zu,"
               "\"serialized\":%s,\"capture_after\":%u,"
               "\"primed_runs\":%u,\"pending_audio\":{"
               "\"frames\":%" PRIu64 ",\"sha256\":\"%s\","
               "\"prefix_count\":%u,\"prefix\":",
               report->checkpoint_restored ? "true" : "false",
               report->checkpoint_state_bytes,
               report->checkpoint_serialized ? "true" : "false",
               report->checkpoint_after, report->checkpoint_prime_runs,
               report->pending_audio_frames,
               report->pending_audio_sha256,
               report->pending_audio_prefix_count);
        hle_print_audio_prefix(report->pending_audio_prefix,
                               report->pending_audio_prefix_count);
        printf("},\"runs\":[");
        for (index = 0u; index < report->runs_count; ++index) {
            const hle_run_result *result = &report->runs[index];
            if (index != 0u) putchar(',');
            printf("{\"run\":%u,\"marker_seen\":%s,"
                   "\"guest_cycles\":%" PRIu64 ",\"mailbox\":{"
                   "\"present\":%s,\"state\":%u,\"case_id\":%u,"
                   "\"keyinput\":\"0x%04x\"},\"video\":{"
                   "\"callbacks\":%u,\"null_callbacks\":%u,"
                   "\"pixel_callbacks\":%u,\"fresh\":%s,"
                   "\"frame_sha256\":\"%s\"},\"audio\":{"
                   "\"offered_frames\":%" PRIu64 ","
                   "\"accepted_frames\":%" PRIu64 ","
                   "\"sample_sha256\":\"%s\",\"first_samples\":",
                   result->run, result->marker_seen ? "true" : "false",
                   result->guest_cycles,
                   result->mailbox_present ? "true" : "false",
                   result->mailbox_state, result->mailbox_case,
                   (unsigned)result->mailbox_keyinput,
                   result->video_callbacks, result->video_null_callbacks,
                   result->video_pixel_callbacks,
                   result->video_fresh != 0u ? "true" : "false",
                   result->frame_seen ? result->frame_sha256 : "",
                   result->audio_offered_frames,
                   result->audio_accepted_frames,
                   result->audio_sha256);
            hle_print_audio_prefix(result->audio_prefix,
                                   result->audio_prefix_count);
            printf("}}");
        }
        printf("]}");
    }
    printf("}\n");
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
    g_state.qualification_value = args.qualification;
    g_state.hold_a = args.hold_a;
    g_state.progress = args.progress;
    g_state.start_at = args.start_at;
    g_state.audio_accept = args.audio_accept;
    g_state.audio_accept_limited = args.audio_accept_limited;
    g_state.checkpoint_mode = args.checkpoint_mode != HLE_CHECKPOINT_NONE;
    g_state.results = report.runs;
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

    if (!hle_run_schedule(&api, &args, &report)) {
        api.unload_game();
        api.deinit();
        (void)dlclose(library);
        free(rom);
        return hle_refuse(g_state.checkpoint_audio_error
                              ? "audio-observation-overflow"
                              : "checkpoint-operation-failed");
    }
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
