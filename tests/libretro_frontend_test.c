#define _DEFAULT_SOURCE
#define _DARWIN_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#include "libretro.h"
#include "sha256.h"

#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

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
typedef bool (*retro_load_game_fn)(const struct retro_game_info *);
typedef void (*retro_unload_game_fn)(void);
typedef void (*retro_run_fn)(void);
typedef void (*retro_reset_fn)(void);
typedef size_t (*retro_serialize_size_fn)(void);
typedef bool (*retro_serialize_fn)(void *, size_t);
typedef bool (*retro_unserialize_fn)(const void *, size_t);
typedef void (*retro_cheat_reset_fn)(void);
typedef void (*retro_cheat_set_fn)(unsigned, bool, const char *);
typedef unsigned (*retro_get_region_fn)(void);
typedef void *(*retro_get_memory_data_fn)(unsigned);
typedef size_t (*retro_get_memory_size_fn)(unsigned);
typedef bool (*retro_load_game_special_fn)(unsigned,
                                           const struct retro_game_info *,
                                           size_t);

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
    retro_load_game_fn load_game;
    retro_unload_game_fn unload_game;
    retro_run_fn run;
    retro_reset_fn reset;
    retro_serialize_size_fn serialize_size;
    retro_serialize_fn serialize;
    retro_unserialize_fn unserialize;
    retro_cheat_reset_fn cheat_reset;
    retro_cheat_set_fn cheat_set;
    retro_get_region_fn get_region;
    retro_get_memory_data_fn get_memory_data;
    retro_get_memory_size_fn get_memory_size;
    retro_load_game_special_fn load_game_special;
} core_api;

typedef struct frontend_state {
    retro_log_printf_t log;
    bool allow_pixel_format;
    bool offer_log_interface;
    bool progress_option;
    unsigned progress_lines;
    unsigned no_start_lines;
    unsigned format_negotiations;
    uint16_t buttons;
    unsigned polls;
    unsigned state_queries;
    unsigned queries_per_key[10];
    unsigned frames;
    unsigned complete_callbacks;
    unsigned nonzero_pixels;
    uint32_t sampled_pixel;
    uint32_t neutral_marker_pixel;
    uint32_t background_pixel;
    uint32_t right_marker_pixel;
    uint64_t frame_digest;
    unsigned duplicate_callbacks;
    unsigned can_dupe_queries;
    unsigned last_video_width;
    unsigned last_video_height;
    size_t last_video_pitch;
    bool last_video_was_null;
    bool callback_shape_ok;
    bool poll_preceded_queries;
    bool input_descriptors_ok;
    bool inside_video_callback;
    bool marker_inside_video_callback;
    unsigned delivery_markers;
    unsigned fresh_delivery_markers;
    unsigned duplicate_delivery_markers;
    unsigned incomplete_delivery_markers;
    unsigned complete_frame_markers;
    unsigned message_notices;
    char captured_message[128];
    unsigned captured_message_frames;
    unsigned telemetry_window_lines;
    unsigned telemetry_session_lines;
    uint64_t telemetry_window_frames;
    uint64_t telemetry_window_cycles;
    uint64_t telemetry_session_frames;
    uint64_t telemetry_hle_mask;
    uint64_t telemetry_guest_cycles;
    uint64_t telemetry_guest_instructions;
    char telemetry_semantic_digest[65];
    uint64_t telemetry_window_wall_ns;
    uint64_t telemetry_session_wall_ns;
    uint64_t telemetry_run_mean_ns;
    uint64_t telemetry_fps_milli;
    char telemetry_audio_sink[16];
    char telemetry_audio_status[16];
    uint64_t telemetry_audio_offered;
    uint64_t telemetry_audio_accepted;
    uint64_t telemetry_audio_shortfall;
    uint64_t telemetry_audio_dropped;
    bool telemetry_underrun_null;
    uint64_t telemetry_audio_underrun;
    bool telemetry_occupancy_null;
    uint64_t telemetry_audio_occupancy_min;
    bool telemetry_truncated;
} frontend_state;

typedef enum can_dupe_reply {
    CAN_DUPE_UNAVAILABLE,
    CAN_DUPE_FALSE,
    CAN_DUPE_TRUE,
    CAN_DUPE_REJECT_AFTER_TRUE
} can_dupe_reply;

#define AUDIO_TEST_CAPACITY 40000u
#define AUDIO_QUEUE_CAPACITY 8192u

typedef enum audio_batch_behavior {
    AUDIO_BATCH_FULL,
    AUDIO_BATCH_ZERO,
    AUDIO_BATCH_HALF,
    AUDIO_BATCH_OVERCONSUME
} audio_batch_behavior;

typedef struct audio_test_state {
    int16_t samples[AUDIO_TEST_CAPACITY * 2u];
    size_t frames;
    size_t offered_frames;
    unsigned batch_calls;
    unsigned single_calls;
    bool overflow;
} audio_test_state;

static frontend_state frontend;
static audio_test_state audio_output;
static audio_batch_behavior audio_batch_mode = AUDIO_BATCH_FULL;
static unsigned audio_overflow_notices;
static unsigned guest_stop_notices;
static bool guest_stop_reason_observed;
static char captured_stop_line[512];
static bool captured_stop_line_valid;
static char captured_time_operation_line[512];
static unsigned audio_load_notices;
typedef enum audio_status_reply {
    AUDIO_STATUS_REFUSE,
    AUDIO_STATUS_ACCEPT
} audio_status_reply;

static can_dupe_reply can_dupe_answer = CAN_DUPE_UNAVAILABLE;
static audio_status_reply audio_status_answer = AUDIO_STATUS_REFUSE;
static retro_audio_buffer_status_callback_t frontend_audio_status_callback;

static bool telemetry_value(const char *line, const char *key, uint64_t *out)
{
    char needle[48];
    const char *found;
    char *end = NULL;
    unsigned long long value;

    (void)snprintf(needle, sizeof(needle), " %s=", key);
    found = strstr(line, needle);
    if (found == NULL) return false;
    found += strlen(needle);
    errno = 0;
    value = strtoull(found, &end, 10);
    if (end == found || errno != 0) return false;
    *out = (uint64_t)value;
    return true;
}

static bool telemetry_word(const char *line, const char *key, char *out,
                           size_t capacity)
{
    char needle[48];
    const char *found;
    size_t length = 0u;

    if (capacity == 0u) return false;
    (void)snprintf(needle, sizeof(needle), " %s=", key);
    found = strstr(line, needle);
    if (found == NULL) return false;
    found += strlen(needle);
    while (found[length] != '\0' && found[length] != '\n' &&
           found[length] != ' ' && length + 1u < capacity) {
        out[length] = found[length];
        ++length;
    }
    out[length] = '\0';
    return length != 0u;
}

/* The session digest is a 64-character lowercase hex word or the literal null. */
static bool telemetry_hex64_or_null(const char *line, const char *key)
{
    char text[80];
    size_t index;

    if (!telemetry_word(line, key, text, sizeof(text))) return false;
    if (strcmp(text, "null") == 0) return true;
    if (strlen(text) != 64u) return false;
    for (index = 0u; index < 64u; ++index) {
        const char c = text[index];
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    }
    return true;
}

/* The session line echoes the qualification option's two enumerated values. */
static bool telemetry_qualification(const char *line)
{
    char text[24];

    if (!telemetry_word(line, "qualification", text, sizeof(text))) return false;
    return strcmp(text, "off") == 0 || strcmp(text, "canonical-v1") == 0;
}

/* The build id is one non-empty token; the line parser splits on whitespace,
 * so a present value cannot contain an embedded space. */
static bool telemetry_build_id(const char *line)
{
    char text[96];

    return telemetry_word(line, "build_id", text, sizeof(text));
}

/* The run nonce is the literal null or exactly 32 lowercase hex characters. */
static bool telemetry_run_nonce(const char *line)
{
    char text[40];
    size_t index;

    if (!telemetry_word(line, "run_nonce", text, sizeof(text))) return false;
    if (strcmp(text, "null") == 0) return true;
    if (strlen(text) != 32u) return false;
    for (index = 0u; index < 32u; ++index) {
        const char c = text[index];
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    }
    return true;
}

/* The line must end with the named key's value (decimal digits or the literal
 * null) before the newline, so a truncated record that lost its tail fails. */
static bool telemetry_ends_with_value(const char *line, const char *key)
{
    char needle[48];
    const char *found;
    size_t index;

    (void)snprintf(needle, sizeof(needle), " %s=", key);
    found = strstr(line, needle);
    if (found == NULL) return false;
    found += strlen(needle);
    if (strncmp(found, "null\n", 5u) == 0) return true;
    for (index = 0u; found[index] != '\0'; ++index) {
        if (found[index] == '\n') return index != 0u;
        if (found[index] < '0' || found[index] > '9') return false;
    }
    return false;
}

static void telemetry_parse_audio(const char *message)
{
    char text[24];

    frontend.telemetry_audio_sink[0] = '\0';
    frontend.telemetry_audio_status[0] = '\0';
    (void)telemetry_word(message, "audio_sink", frontend.telemetry_audio_sink,
                         sizeof(frontend.telemetry_audio_sink));
    (void)telemetry_word(message, "audio_status",
                         frontend.telemetry_audio_status,
                         sizeof(frontend.telemetry_audio_status));
    (void)telemetry_value(message, "audio_offered",
                          &frontend.telemetry_audio_offered);
    (void)telemetry_value(message, "audio_accepted",
                          &frontend.telemetry_audio_accepted);
    (void)telemetry_value(message, "audio_shortfall",
                          &frontend.telemetry_audio_shortfall);
    (void)telemetry_value(message, "audio_dropped",
                          &frontend.telemetry_audio_dropped);
    if (telemetry_word(message, "audio_underrun_likely", text, sizeof(text))) {
        frontend.telemetry_underrun_null = strcmp(text, "null") == 0;
        frontend.telemetry_audio_underrun =
            frontend.telemetry_underrun_null ? 0u : strtoull(text, NULL, 10);
    }
    if (telemetry_word(message, "audio_occupancy_min", text, sizeof(text))) {
        frontend.telemetry_occupancy_null = strcmp(text, "null") == 0;
        frontend.telemetry_audio_occupancy_min =
            frontend.telemetry_occupancy_null ? 0u : strtoull(text, NULL, 10);
    }
}

static void test_log(enum retro_log_level level, const char *format, ...)
{
    char message[1024];
    va_list arguments;
    va_start(arguments, format);
    (void)vsnprintf(message, sizeof(message), format, arguments);
    va_end(arguments);
    if (strncmp(message, "Gamebloke telemetry", 19) == 0) {
        uint64_t schema = 0u;

        if (strlen(message) >= 1023u) frontend.telemetry_truncated = true;
        /* schema=2 is the current contract; a schema=1 line is a failure here
         * rather than a silently accepted older shape. */
        if (!telemetry_value(message, "schema", &schema) || schema != 2u) {
            frontend.telemetry_truncated = true;
        }
        telemetry_parse_audio(message);
        if (strstr(message, "kind=window") != NULL) {
            ++frontend.telemetry_window_lines;
            if (!telemetry_value(message, "window_frames",
                                 &frontend.telemetry_window_frames) ||
                !telemetry_value(message, "window_cycles",
                                 &frontend.telemetry_window_cycles) ||
                !telemetry_value(message, "window_wall_ns",
                                 &frontend.telemetry_window_wall_ns) ||
                !telemetry_value(message, "run_mean_ns",
                                 &frontend.telemetry_run_mean_ns) ||
                !telemetry_value(message, "fps_milli",
                                 &frontend.telemetry_fps_milli) ||
                !telemetry_ends_with_value(message, "audio_occupancy_min")) {
                frontend.telemetry_truncated = true;
            }
        } else if (strstr(message, "kind=session") != NULL) {
            ++frontend.telemetry_session_lines;
            (void)telemetry_word(message, "semantic_digest",
                                 frontend.telemetry_semantic_digest,
                                 sizeof(frontend.telemetry_semantic_digest));
            if (!telemetry_value(message, "session_frames",
                                 &frontend.telemetry_session_frames) ||
                !telemetry_value(message, "session_wall_ns",
                                 &frontend.telemetry_session_wall_ns) ||
                !telemetry_value(message, "run_mean_ns",
                                 &frontend.telemetry_run_mean_ns) ||
                !telemetry_value(message, "fps_milli",
                                 &frontend.telemetry_fps_milli) ||
                !telemetry_hex64_or_null(message, "input_timeline_sha256") ||
                !telemetry_qualification(message) ||
                !telemetry_build_id(message) ||
                !telemetry_hex64_or_null(message, "rom_sha256") ||
                !telemetry_value(message, "hle_mask",
                                 &frontend.telemetry_hle_mask) ||
                !telemetry_run_nonce(message) ||
                !telemetry_value(message, "guest_cycles",
                                 &frontend.telemetry_guest_cycles) ||
                !telemetry_value(message, "guest_instructions",
                                 &frontend.telemetry_guest_instructions) ||
                !telemetry_hex64_or_null(message, "semantic_digest") ||
                !telemetry_ends_with_value(message, "audio_occupancy_min")) {
                frontend.telemetry_truncated = true;
            }
        }
    }
    if (strncmp(message, "Gamebloke progress:", 19) == 0) {
        ++frontend.progress_lines;
        if (strstr(message, "class=null reason=no-start scope=within-bound"
                            " window_frames=0 ") != NULL &&
            strlen(message) < 254u) {
            ++frontend.no_start_lines;
        }
    }
    if (strstr(message, "Gamebloke marker video-delivery") != NULL) {
        ++frontend.delivery_markers;
        if (frontend.inside_video_callback) {
            frontend.marker_inside_video_callback = true;
        }
        if (strstr(message, "type=fresh") != NULL) {
            ++frontend.fresh_delivery_markers;
        } else if (strstr(message, "type=duplicate") != NULL) {
            ++frontend.duplicate_delivery_markers;
        } else if (strstr(message, "type=incomplete") != NULL) {
            ++frontend.incomplete_delivery_markers;
        }
    }
    if (strstr(message, "Gamebloke marker complete-frame type=fresh") != NULL) {
        ++frontend.complete_frame_markers;
        if (frontend.inside_video_callback) {
            frontend.marker_inside_video_callback = true;
        }
    }
    if (level == RETRO_LOG_WARN &&
        strstr(message, "audio queue full") != NULL) {
        ++audio_overflow_notices;
    }
    if (level == RETRO_LOG_INFO &&
        strstr(message, "audio output is available") != NULL &&
        strstr(message, "cartridge saves are unsupported") != NULL) {
        ++audio_load_notices;
    }
    if (level == RETRO_LOG_ERROR) {
        if (strstr(message, "Gamebloke guest stopped") != NULL) {
            ++guest_stop_notices;
            (void)snprintf(captured_stop_line, sizeof(captured_stop_line),
                           "%s", message);
            captured_stop_line_valid = true;
            if (strstr(message, "termination=2") != NULL &&
                strstr(message, "reason=8") != NULL &&
                strstr(message, " stop=") != NULL &&
                strstr(message, " mode=") != NULL &&
                strstr(message, " pc=0x") != NULL &&
                strstr(message, " instruction=0x") != NULL) {
                guest_stop_reason_observed = true;
            }
        }
        if (strncmp(message, "Gamebloke time operation",
                    strlen("Gamebloke time operation")) == 0) {
            (void)snprintf(captured_time_operation_line,
                           sizeof(captured_time_operation_line), "%s", message);
        }
        fprintf(stderr, "libretro-core: %s\n", message);
    }
}

static void audio_test_reset(void)
{
    memset(&audio_output, 0, sizeof(audio_output));
}

static bool audio_test_append(int16_t left, int16_t right)
{
    if (audio_output.frames >= AUDIO_TEST_CAPACITY) {
        audio_output.overflow = true;
        return false;
    }
    audio_output.samples[audio_output.frames * 2u] = left;
    audio_output.samples[audio_output.frames * 2u + 1u] = right;
    ++audio_output.frames;
    return true;
}

static void test_audio_sample(int16_t left, int16_t right)
{
    ++audio_output.single_calls;
    (void)audio_test_append(left, right);
}

static size_t test_audio_batch(const int16_t *samples, size_t frames)
{
    size_t accepted = frames;
    size_t index;

    ++audio_output.batch_calls;
    audio_output.offered_frames += frames;
    if (frames != 0u && samples == NULL) {
        audio_output.overflow = true;
        return 0u;
    }
    if (audio_batch_mode == AUDIO_BATCH_OVERCONSUME) return frames + 1u;
    if (audio_batch_mode == AUDIO_BATCH_ZERO) accepted = 0u;
    if (audio_batch_mode == AUDIO_BATCH_HALF) accepted = frames / 2u;
    if (accepted > AUDIO_TEST_CAPACITY - audio_output.frames) {
        audio_output.overflow = true;
        return 0u;
    }
    for (index = 0u; index < accepted; ++index) {
        if (!audio_test_append(samples[index * 2u], samples[index * 2u + 1u]))
            break;
    }
    return accepted;
}

static bool audio_pair_matches_model(int16_t left, int16_t right)
{
    return right == 0 && (left == INT16_C(7680) ||
                          left == -INT16_C(7680));
}

static bool audio_stream_matches_model(const int16_t *samples, size_t frames)
{
    bool started = false;
    bool saw_positive = false;
    bool saw_negative = false;
    size_t index;

    if (samples == NULL) return false;
    for (index = 0u; index < frames; ++index) {
        const int16_t left = samples[index * 2u];
        const int16_t right = samples[index * 2u + 1u];
        if (!started && left == 0 && right == 0) continue;
        started = true;
        if (!audio_pair_matches_model(left, right)) return false;
        saw_positive = saw_positive || left == INT16_C(7680);
        saw_negative = saw_negative || left == -INT16_C(7680);
    }
    return started && saw_positive && saw_negative;
}

/* Test-only FNV-1a digest over the captured PCM, distinct from the production
 * runner's SHA-256. Each frame contributes its left then right sample as two
 * little-endian bytes, in frame order. */
static uint64_t audio_pcm_digest(const int16_t *samples, size_t frames)
{
    uint64_t digest = UINT64_C(14695981039346656037);
    size_t index;

    if (samples == NULL) return digest;
    for (index = 0u; index < frames; ++index) {
        const uint16_t left = (uint16_t)samples[index * 2u];
        const uint16_t right = (uint16_t)samples[index * 2u + 1u];
        const uint8_t bytes[4] = {
            (uint8_t)(left & UINT16_C(0x00FF)),
            (uint8_t)(left >> 8u),
            (uint8_t)(right & UINT16_C(0x00FF)),
            (uint8_t)(right >> 8u),
        };
        size_t byte;

        for (byte = 0u; byte < 4u; ++byte) {
            digest ^= (uint64_t)bytes[byte];
            digest *= UINT64_C(1099511628211);
        }
    }
    return digest;
}

static bool audio_cadence_matches(unsigned run_frames, size_t sample_frames)
{
    const uint64_t initial_visible_cycles = UINT64_C(160) * UINT64_C(1232);
    const uint64_t frame_cycles = UINT64_C(280896);
    const uint64_t sample_cycles = UINT64_C(512);
    const uint64_t cycle_bound = initial_visible_cycles +
        (uint64_t)(run_frames - 1u) * frame_cycles;
    const uint64_t minimum = cycle_bound / sample_cycles;
    const uint64_t maximum = (cycle_bound + sample_cycles) / sample_cycles;

    return run_frames != 0u && (uint64_t)sample_frames >= minimum &&
           (uint64_t)sample_frames <= maximum;
}

static bool audio_prefix_matches(const int16_t *actual, size_t actual_frames,
                                 const int16_t *expected,
                                 size_t expected_frames)
{
    if (actual == NULL || expected == NULL || actual_frames < expected_frames)
        return false;
    return memcmp(actual, expected,
                  expected_frames * 2u * sizeof(int16_t)) == 0;
}

static bool stop_record_no_hle;

static bool test_environment(unsigned command, void *data)
{
    if (command == RETRO_ENVIRONMENT_GET_VARIABLE) {
        struct retro_variable *variable = data;

        /* The stop-record cross-surface check compares against the runner's
         * no-profile path, so force the byte-identical mask-0 delivery path
         * instead of the core's HLE default. */
        if (stop_record_no_hle && variable != NULL &&
            strcmp(variable->key, "gamebloke_hle") == 0) {
            variable->value = "none";
            return true;
        }
        if (frontend.progress_option && variable != NULL &&
            strcmp(variable->key, "gamebloke_progress") == 0) {
            variable->value = "enabled";
            return true;
        }
        return false;
    }
    if (command == RETRO_ENVIRONMENT_GET_CAN_DUPE) {
        bool *can_dupe = data;
        ++frontend.can_dupe_queries;
        if (can_dupe == NULL) return false;
        if (can_dupe_answer == CAN_DUPE_UNAVAILABLE) return false;
        if (can_dupe_answer == CAN_DUPE_FALSE) {
            *can_dupe = false;
            return true;
        }
        *can_dupe = true;
        return can_dupe_answer == CAN_DUPE_TRUE;
    }
    if (command == RETRO_ENVIRONMENT_SET_PIXEL_FORMAT) {
        enum retro_pixel_format format;
        if (data == NULL) return false;
        format = *(const enum retro_pixel_format *)data;
        ++frontend.format_negotiations;
        return frontend.allow_pixel_format &&
               format == RETRO_PIXEL_FORMAT_XRGB8888;
    }
    if (command == RETRO_ENVIRONMENT_GET_LOG_INTERFACE) {
        struct retro_log_callback *callback = data;
        if (callback == NULL || !frontend.offer_log_interface) return false;
        callback->log = test_log;
        return true;
    }
    if (command == RETRO_ENVIRONMENT_GET_INPUT_BITMASKS) return true;
    if (command == RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS) {
        static const char *const expected_labels[10] = {
            "GBA A", "GBA B", "Select", "Start", "Right", "Left",
            "Up", "Down", "GBA R", "GBA L"
        };
        static const unsigned expected_ids[10] = {
            RETRO_DEVICE_ID_JOYPAD_A, RETRO_DEVICE_ID_JOYPAD_B,
            RETRO_DEVICE_ID_JOYPAD_SELECT, RETRO_DEVICE_ID_JOYPAD_START,
            RETRO_DEVICE_ID_JOYPAD_RIGHT, RETRO_DEVICE_ID_JOYPAD_LEFT,
            RETRO_DEVICE_ID_JOYPAD_UP, RETRO_DEVICE_ID_JOYPAD_DOWN,
            RETRO_DEVICE_ID_JOYPAD_R, RETRO_DEVICE_ID_JOYPAD_L
        };
        const struct retro_input_descriptor *descriptors = data;
        unsigned index;
        frontend.input_descriptors_ok = descriptors != NULL;
        for (index = 0u; index < 10u && frontend.input_descriptors_ok; ++index) {
            frontend.input_descriptors_ok = descriptors[index].port == 0u &&
                descriptors[index].device == RETRO_DEVICE_JOYPAD &&
                descriptors[index].index == 0u &&
                descriptors[index].id == expected_ids[index] &&
                descriptors[index].description != NULL &&
                strcmp(descriptors[index].description, expected_labels[index]) == 0;
        }
        return frontend.input_descriptors_ok;
    }
    if (command == RETRO_ENVIRONMENT_SET_MESSAGE) {
        const struct retro_message *message = data;
        if (message == NULL || message->msg == NULL) return false;
        (void)snprintf(frontend.captured_message,
                       sizeof(frontend.captured_message), "%s", message->msg);
        frontend.captured_message_frames = message->frames;
        ++frontend.message_notices;
        return true;
    }
    if (command == RETRO_ENVIRONMENT_SET_AUDIO_BUFFER_STATUS_CALLBACK) {
        struct retro_audio_buffer_status_callback *status = data;
        if (status == NULL || audio_status_answer == AUDIO_STATUS_REFUSE)
            return false;
        frontend_audio_status_callback = status->callback;
        return true;
    }
    if (command == RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME) return true;
    return false;
}

static void test_video_refresh(const void *data, unsigned width,
                               unsigned height, size_t pitch)
{
    const uint32_t *pixels = data;
    size_t count;
    size_t index;
    frontend.callback_shape_ok = width == 240u && height == 160u &&
                                 pitch == 240u * sizeof(uint32_t);
    frontend.last_video_width = width;
    frontend.last_video_height = height;
    frontend.last_video_pitch = pitch;
    frontend.last_video_was_null = data == NULL;
    ++frontend.frames;
    frontend.inside_video_callback = true;
    if (!frontend.callback_shape_ok) {
        frontend.inside_video_callback = false;
        return;
    }
    if (data == NULL) {
        ++frontend.duplicate_callbacks;
        frontend.inside_video_callback = false;
        return;
    }
    ++frontend.complete_callbacks;
    count = (size_t)width * (size_t)height;
    frontend.nonzero_pixels = 0u;
    frontend.frame_digest = UINT64_C(1469598103934665603);
    for (index = 0u; index < count; ++index) {
        if (pixels[index] != 0u) ++frontend.nonzero_pixels;
        frontend.frame_digest ^= pixels[index];
        frontend.frame_digest *= UINT64_C(1099511628211);
    }
    frontend.sampled_pixel = pixels[(size_t)80u * width + 64u];
    frontend.background_pixel = pixels[0];
    frontend.neutral_marker_pixel = frontend.sampled_pixel;
    frontend.right_marker_pixel = pixels[(size_t)80u * width + 128u];
    frontend.inside_video_callback = false;
}

static void test_input_poll(void);
static int16_t test_input_state(unsigned port, unsigned device,
                                unsigned index, unsigned id);

static uint32_t read_le32(const uint8_t *bytes)
{
    return (uint32_t)bytes[0] | ((uint32_t)bytes[1] << 8u) |
           ((uint32_t)bytes[2] << 16u) | ((uint32_t)bytes[3] << 24u);
}

static void write_le32(uint8_t *bytes, uint32_t value)
{
    bytes[0] = (uint8_t)value;
    bytes[1] = (uint8_t)(value >> 8u);
    bytes[2] = (uint8_t)(value >> 16u);
    bytes[3] = (uint8_t)(value >> 24u);
}

static bool make_post_frame_stop_control(const struct retro_game_info *game,
                                         uint8_t *control,
                                         size_t *branch_offset_out)
{
    const size_t code_begin = 0x100u;
    const size_t code_end = 0x300u;
    size_t offset;
    size_t matches = 0u;
    size_t branch_offset = 0u;

    if (game == NULL || game->data == NULL || control == NULL ||
        branch_offset_out == NULL || game->size != 0x400u) {
        return false;
    }
    memcpy(control, game->data, game->size);
    for (offset = code_begin; offset + 8u <= code_end; offset += 4u) {
        if (read_le32(control + offset) == UINT32_C(0xE3150010) &&
            read_le32(control + offset + 4u) == UINT32_C(0x0A000001)) {
            ++matches;
            branch_offset = offset + 4u;
        }
    }
    if (matches != 1u) return false;
    write_le32(control + branch_offset, UINT32_C(0x07F000F0));
    *branch_offset_out = branch_offset;
    return true;
}

static bool duplicate_case_failure(const char *name, const char *reason)
{
    fprintf(stderr, "libretro-test: duplicate case %s failed: %s\n", name,
            reason);
    return false;
}

static bool run_duplicate_case(core_api *api,
                               const struct retro_game_info *game,
                               uint8_t *control,
                               uint64_t neutral_digest,
                               can_dupe_reply answer,
                               bool expect_duplicate,
                               bool reinitialize,
                               const char *name)
{
    struct retro_game_info stopped_game = *game;
    const unsigned query_count_before = frontend.can_dupe_queries;
    unsigned frame_count_before;
    unsigned complete_count_before;
    unsigned frame;
    unsigned delivery_markers_before;
    unsigned fresh_markers_before;
    unsigned complete_markers_before;

    api->unload_game();
    if (reinitialize) {
        api->deinit();
        api->init();
        api->set_video_refresh(test_video_refresh);
        api->set_audio_sample(NULL);
        api->set_audio_sample_batch(NULL);
        api->set_input_poll(test_input_poll);
        api->set_input_state(test_input_state);
    }
    can_dupe_answer = answer;
    api->set_environment(test_environment);

    stopped_game.data = control;
    frontend.buttons = 0u;
    guest_stop_notices = 0u;
    guest_stop_reason_observed = false;
    frame_count_before = frontend.frames;
    complete_count_before = frontend.complete_callbacks;
    delivery_markers_before = frontend.delivery_markers;
    fresh_markers_before = frontend.fresh_delivery_markers;
    complete_markers_before = frontend.complete_frame_markers;
    if (!api->load_game(&stopped_game)) {
        return duplicate_case_failure(name,
                                      "post-frame control was refused at load");
    }
    for (frame = 0u; frame < 3u; ++frame) {
        api->run();
        if (frontend.complete_callbacks > complete_count_before &&
            frontend.frame_digest == neutral_digest &&
            frontend.neutral_marker_pixel == UINT32_C(0x0000FF00) &&
            frontend.background_pixel == UINT32_C(0x00101010)) {
            break;
        }
    }
    if (frontend.complete_callbacks == complete_count_before ||
        frontend.frames == frame_count_before ||
        frontend.frame_digest != neutral_digest ||
        frontend.neutral_marker_pixel != UINT32_C(0x0000FF00) ||
        frontend.background_pixel != UINT32_C(0x00101010) ||
        frontend.last_video_was_null || !frontend.callback_shape_ok) {
        return duplicate_case_failure(name,
                                      "neutral precursor frame was not complete and expected");
    }
    if (frontend.delivery_markers != delivery_markers_before + 1u ||
        frontend.fresh_delivery_markers != fresh_markers_before + 1u ||
        frontend.complete_frame_markers != complete_markers_before + 1u ||
        frontend.marker_inside_video_callback) {
        return duplicate_case_failure(name,
            "fresh frame markers did not follow the callback exactly once");
    }

    frontend.buttons = (uint16_t)(1u << 4u);
    for (frame = 0u; frame < 2u; ++frame) {
        const unsigned callbacks_before = frontend.frames;
        const unsigned complete_before = frontend.complete_callbacks;
        const unsigned duplicate_before = frontend.duplicate_callbacks;
        api->run();
        if (frontend.frames != callbacks_before + 1u ||
            frontend.last_video_width != 240u ||
            frontend.last_video_height != 160u ||
            frontend.last_video_pitch != 240u * sizeof(uint32_t) ||
            !frontend.callback_shape_ok) {
            return duplicate_case_failure(name,
                                          "terminal callback count or shape was wrong");
        }
        if (expect_duplicate) {
            if (!frontend.last_video_was_null ||
                frontend.duplicate_callbacks != duplicate_before + 1u ||
                frontend.complete_callbacks != complete_before ||
                frontend.frame_digest != neutral_digest) {
                return duplicate_case_failure(name,
                                              "affirmative reply did not send a NULL duplicate");
            }
        } else if (frontend.last_video_was_null ||
                   frontend.duplicate_callbacks != duplicate_before ||
                   frontend.complete_callbacks != complete_before + 1u ||
                   frontend.frame_digest != neutral_digest) {
            return duplicate_case_failure(name,
                                          "declined or unavailable reply did not resend cached pixels");
        }
        if (guest_stop_notices != 1u || !guest_stop_reason_observed) {
            return duplicate_case_failure(name,
                                          "guest stop was not logged once with no-BIOS reason");
        }
    }
    if (frontend.can_dupe_queries != query_count_before + 1u) {
        return duplicate_case_failure(name,
                                      "capability query was not observed once");
    }
    puts(expect_duplicate
        ? "PASS libretro.frontend.duplicate capability=true callback=NULL"
        : (answer == CAN_DUPE_FALSE
            ? "PASS libretro.frontend.duplicate capability=false callback=complete"
            : "PASS libretro.frontend.duplicate capability=unavailable callback=complete"));
    return true;
}

static bool run_duplicate_contract(core_api *api,
                                   const struct retro_game_info *game)
{
    uint8_t *control;
    size_t patched_branch = 0u;
    uint64_t neutral_digest = 0u;
    unsigned frame;
    unsigned callbacks_before;
    unsigned complete_before;
    unsigned duplicate_before;
    unsigned query_count_before;
    unsigned delivery_before;
    unsigned complete_marker_before;

    if (game == NULL || game->data == NULL || game->size != 0x400u) {
        return duplicate_case_failure("setup", "fixture is not the verified 1 KiB diagnostic");
    }

    /* A missing callback produces no marker; installing one mid-session does. */
    api->unload_game();
    frontend.offer_log_interface = true;
    api->set_environment(test_environment);
    api->set_video_refresh(NULL);
    if (!api->load_game(game)) {
        return duplicate_case_failure("no-callback", "valid content was refused");
    }
    delivery_before = frontend.delivery_markers;
    complete_marker_before = frontend.complete_frame_markers;
    api->run();
    if (frontend.delivery_markers != delivery_before ||
        frontend.complete_frame_markers != complete_marker_before) {
        return duplicate_case_failure("no-callback", "marker emitted without video callback");
    }
    api->set_video_refresh(test_video_refresh);
    api->run();
    if (frontend.delivery_markers != delivery_before + 1u ||
        frontend.marker_inside_video_callback) {
        return duplicate_case_failure("callback-order", "delivery marker did not follow callback return");
    }

    /* A missing logger does not create markers or claim later observations. */
    api->unload_game();
    frontend.offer_log_interface = false;
    api->set_environment(test_environment);
    if (!api->load_game(game)) {
        return duplicate_case_failure("no-logger", "valid content was refused");
    }
    delivery_before = frontend.delivery_markers;
    complete_marker_before = frontend.complete_frame_markers;
    api->run();
    if (frontend.delivery_markers != delivery_before ||
        frontend.complete_frame_markers != complete_marker_before) {
        return duplicate_case_failure("no-logger", "marker emitted without logger interface");
    }
    api->unload_game();
    frontend.offer_log_interface = true;
    api->set_environment(test_environment);
    if (!api->load_game(game)) {
        return duplicate_case_failure("logger-reload", "valid content was refused");
    }

    frontend.buttons = 0u;
    callbacks_before = frontend.frames;
    complete_before = frontend.complete_callbacks;
    for (frame = 0u; frame < 3u; ++frame) {
        api->run();
        if (frontend.complete_callbacks > complete_before &&
            frontend.neutral_marker_pixel == UINT32_C(0x0000FF00) &&
            frontend.background_pixel == UINT32_C(0x00101010)) {
            break;
        }
    }
    if (frontend.frames == callbacks_before ||
        frontend.complete_callbacks == complete_before ||
        frontend.neutral_marker_pixel != UINT32_C(0x0000FF00) ||
        frontend.background_pixel != UINT32_C(0x00101010) ||
        frontend.last_video_was_null || !frontend.callback_shape_ok) {
        fprintf(stderr,
            "libretro-test: duplicate setup state frames=%u complete=%u marker=%08" PRIx32 " background=%08" PRIx32 " null=%s shape=%s digest=%016" PRIx64 "\n",
            frontend.frames - callbacks_before,
            frontend.complete_callbacks - complete_before,
            frontend.neutral_marker_pixel, frontend.background_pixel,
            frontend.last_video_was_null ? "yes" : "no",
            frontend.callback_shape_ok ? "ok" : "bad",
            frontend.frame_digest);
        return duplicate_case_failure("setup", "original neutral frame was not valid");
    }
    neutral_digest = frontend.frame_digest;
    control = malloc(game->size);
    if (control == NULL) {
        return duplicate_case_failure("setup", "post-frame control allocation failed");
    }
    if (!make_post_frame_stop_control(game, control, &patched_branch)) {
        memset(control, 0, game->size);
        free(control);
        return duplicate_case_failure("setup", "unique aligned stop signature was not found");
    }
    printf("INFO libretro.frontend.duplicate patched_branch_offset=0x%zx neutral_digest=%016" PRIx64 "\n",
           patched_branch, neutral_digest);
    if (!run_duplicate_case(api, game, control, neutral_digest,
                            CAN_DUPE_FALSE, false, false, "false") ||
        !run_duplicate_case(api, game, control, neutral_digest,
                            CAN_DUPE_TRUE, true, false, "true") ||
        !run_duplicate_case(api, game, control, neutral_digest,
                            CAN_DUPE_REJECT_AFTER_TRUE, false, true,
                            "unavailable")) {
        api->unload_game();
        memset(control, 0, game->size);
        free(control);
        return false;
    }

    api->unload_game();
    can_dupe_answer = CAN_DUPE_FALSE;
    query_count_before = frontend.can_dupe_queries;
    api->set_environment(test_environment);
    if (frontend.can_dupe_queries != query_count_before + 1u) {
        memset(control, 0, game->size);
        free(control);
        return duplicate_case_failure("reload", "capability was not queried for the valid reload");
    }
    frontend.buttons = 0u;
    callbacks_before = frontend.frames;
    complete_before = frontend.complete_callbacks;
    duplicate_before = frontend.duplicate_callbacks;
    if (!api->load_game(game)) {
        memset(control, 0, game->size);
        free(control);
        return duplicate_case_failure("reload", "valid original guest was refused after controls");
    }
    for (frame = 0u; frame < 3u; ++frame) {
        api->run();
        if (frontend.complete_callbacks > complete_before &&
            frontend.neutral_marker_pixel == UINT32_C(0x0000FF00) &&
            frontend.frame_digest == neutral_digest) {
            break;
        }
    }
    if (frontend.frames == callbacks_before ||
        frontend.complete_callbacks == complete_before ||
        frontend.frame_digest != neutral_digest || frontend.last_video_was_null ||
        frontend.duplicate_callbacks != duplicate_before ||
        !frontend.callback_shape_ok) {
        fprintf(stderr,
            "libretro-test: duplicate reload state callbacks=%u complete=%u duplicates=%u null=%s shape=%s digest=%016" PRIx64 " expected=%016" PRIx64 "\n",
            frontend.frames - callbacks_before,
            frontend.complete_callbacks - complete_before,
            frontend.duplicate_callbacks,
            frontend.last_video_was_null ? "yes" : "no",
            frontend.callback_shape_ok ? "ok" : "bad",
            frontend.frame_digest, neutral_digest);
        memset(control, 0, game->size);
        free(control);
        return duplicate_case_failure("reload", "valid guest inherited stale frame or capability state");
    }
    memset(control, 0, game->size);
    free(control);
    puts("PASS libretro.frontend.duplicate cases=false,true,unavailable fresh_reload=valid");
    return true;
}

static uint64_t monotonic_nanoseconds(void)
{
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) return 0u;
    return (uint64_t)now.tv_sec * UINT64_C(1000000000) +
           (uint64_t)now.tv_nsec;
}

static void run_frames(core_api *api, unsigned count)
{
    unsigned index;
    for (index = 0u; index < count; ++index) api->run();
}

static bool wait_for_marker(core_api *api, bool right, uint32_t color,
                            unsigned *frames_waited)
{
    unsigned index;
    for (index = 1u; index <= 30u; ++index) {
        api->run();
        if (right) {
            if (frontend.right_marker_pixel == color &&
                frontend.neutral_marker_pixel != color) {
                *frames_waited = index;
                return true;
            }
        } else if (frontend.neutral_marker_pixel == color &&
                   frontend.right_marker_pixel != color) {
            *frames_waited = index;
            return true;
        }
    }
    *frames_waited = 30u;
    return false;
}

static void test_input_poll(void)
{
    ++frontend.polls;
}

static int16_t test_input_state(unsigned port, unsigned device,
                                unsigned index, unsigned id)
{
    static const unsigned key_ids[10] = {
        RETRO_DEVICE_ID_JOYPAD_A, RETRO_DEVICE_ID_JOYPAD_B,
        RETRO_DEVICE_ID_JOYPAD_SELECT, RETRO_DEVICE_ID_JOYPAD_START,
        RETRO_DEVICE_ID_JOYPAD_RIGHT, RETRO_DEVICE_ID_JOYPAD_LEFT,
        RETRO_DEVICE_ID_JOYPAD_UP, RETRO_DEVICE_ID_JOYPAD_DOWN,
        RETRO_DEVICE_ID_JOYPAD_R, RETRO_DEVICE_ID_JOYPAD_L
    };
    unsigned bit;
    ++frontend.state_queries;
    if (frontend.polls != frontend.frames + 1u) {
        frontend.poll_preceded_queries = false;
    }
    if (port != 0u || device != RETRO_DEVICE_JOYPAD || index != 0u) return 0;
    for (bit = 0u; bit < 10u; ++bit) {
        if (key_ids[bit] == id) {
            ++frontend.queries_per_key[bit];
            return (frontend.buttons & (uint16_t)(1u << bit)) != 0u ? 1 : 0;
        }
    }
    return 0;
}

static bool load_symbol(void *library, const char *name, void *function,
                        size_t function_size)
{
    void *symbol = dlsym(library, name);
    if (symbol == NULL || function_size != sizeof(symbol)) {
        fprintf(stderr, "libretro-test: missing or incompatible ABI symbol %s\n",
                name);
        return false;
    }
    memcpy(function, &symbol, function_size);
    return true;
}

#define LOAD(api, library, member, symbol) \
    load_symbol((library), (symbol), &(api)->member, sizeof((api)->member))

static bool load_api(void *library, core_api *api)
{
    bool okay = true;
    memset(api, 0, sizeof(*api));
    okay = LOAD(api, library, set_environment, "retro_set_environment") && okay;
    okay = LOAD(api, library, set_video_refresh, "retro_set_video_refresh") && okay;
    okay = LOAD(api, library, set_audio_sample, "retro_set_audio_sample") && okay;
    okay = LOAD(api, library, set_audio_sample_batch, "retro_set_audio_sample_batch") && okay;
    okay = LOAD(api, library, set_input_poll, "retro_set_input_poll") && okay;
    okay = LOAD(api, library, set_input_state, "retro_set_input_state") && okay;
    okay = LOAD(api, library, api_version, "retro_api_version") && okay;
    okay = LOAD(api, library, get_system_info, "retro_get_system_info") && okay;
    okay = LOAD(api, library, get_system_av_info, "retro_get_system_av_info") && okay;
    okay = LOAD(api, library, init, "retro_init") && okay;
    okay = LOAD(api, library, deinit, "retro_deinit") && okay;
    okay = LOAD(api, library, load_game, "retro_load_game") && okay;
    okay = LOAD(api, library, unload_game, "retro_unload_game") && okay;
    okay = LOAD(api, library, run, "retro_run") && okay;
    okay = LOAD(api, library, reset, "retro_reset") && okay;
    okay = LOAD(api, library, serialize_size, "retro_serialize_size") && okay;
    okay = LOAD(api, library, serialize, "retro_serialize") && okay;
    okay = LOAD(api, library, unserialize, "retro_unserialize") && okay;
    okay = LOAD(api, library, cheat_reset, "retro_cheat_reset") && okay;
    okay = LOAD(api, library, cheat_set, "retro_cheat_set") && okay;
    okay = LOAD(api, library, get_region, "retro_get_region") && okay;
    okay = LOAD(api, library, get_memory_data, "retro_get_memory_data") && okay;
    okay = LOAD(api, library, get_memory_size, "retro_get_memory_size") && okay;
    okay = LOAD(api, library, load_game_special, "retro_load_game_special") && okay;
    return okay;
}

static uint8_t *read_content(const char *path, size_t *size_out)
{
    FILE *file = fopen(path, "rb");
    long length;
    uint8_t *bytes;
    if (file == NULL) return NULL;
    if (fseek(file, 0L, SEEK_END) != 0 || (length = ftell(file)) <= 0 ||
        (uintmax_t)length > UINT32_C(0x02000000) || fseek(file, 0L, SEEK_SET) != 0) {
        (void)fclose(file);
        return NULL;
    }
    bytes = malloc((size_t)length);
    if (bytes == NULL || fread(bytes, 1u, (size_t)length, file) != (size_t)length) {
        free(bytes);
        (void)fclose(file);
        return NULL;
    }
    (void)fclose(file);
    *size_out = (size_t)length;
    return bytes;
}

#if defined(GBL_LIBRETRO_AUDIO_EXPECTED_SHA256)
static uint8_t *read_content_with_expected_sha256(const char *path,
                                                  size_t *size_out,
                                                  const char *expected_sha256)
{
    int file_fd;
    struct stat before;
    struct stat after;
    uint8_t *bytes;
    char actual_sha256[GBL_SHA256_HEX_CAPACITY];
    size_t offset = 0u;
    const size_t expected_size = 0x400u;
    uint8_t extra;
    ssize_t extra_read;
    bool okay = true;

    if (path == NULL || size_out == NULL || expected_sha256 == NULL ||
        strlen(expected_sha256) != GBL_SHA256_HEX_CAPACITY - 1u) {
        return NULL;
    }
    file_fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (file_fd < 0) return NULL;
    if (fstat(file_fd, &before) != 0 || !S_ISREG(before.st_mode) ||
        before.st_size != (off_t)expected_size) {
        (void)close(file_fd);
        return NULL;
    }
    bytes = malloc(expected_size);
    if (bytes == NULL) {
        (void)close(file_fd);
        return NULL;
    }
    while (offset < expected_size) {
        const ssize_t amount = read(file_fd, bytes + offset,
                                    expected_size - offset);
        if (amount < 0 && errno == EINTR) continue;
        if (amount <= 0) {
            okay = false;
            break;
        }
        offset += (size_t)amount;
    }
    extra_read = -1;
    if (okay) {
        do {
            extra_read = read(file_fd, &extra, sizeof(extra));
        } while (extra_read < 0 && errno == EINTR);
        if (extra_read != 0) okay = false;
    }
    if (fstat(file_fd, &after) != 0 ||
        before.st_dev != after.st_dev || before.st_ino != after.st_ino ||
        !S_ISREG(after.st_mode) || after.st_size != (off_t)expected_size) {
        okay = false;
    }
    if (close(file_fd) != 0) okay = false;
    if (!okay || !gbl_sha256_span(bytes, expected_size, actual_sha256) ||
        strcmp(actual_sha256, expected_sha256) != 0) {
        memset(bytes, 0, expected_size);
        free(bytes);
        memset(actual_sha256, 0, sizeof(actual_sha256));
        return NULL;
    }
    memset(actual_sha256, 0, sizeof(actual_sha256));
    *size_out = expected_size;
    return bytes;
}

static bool read_content_rejects_wrong_sha256(const char *path)
{
    char wrong_sha256[GBL_SHA256_HEX_CAPACITY] =
        GBL_LIBRETRO_AUDIO_EXPECTED_SHA256;
    size_t rejected_size = 0u;
    uint8_t *rejected_content;

    wrong_sha256[0] = wrong_sha256[0] == '0' ? '1' : '0';
    rejected_content = read_content_with_expected_sha256(path, &rejected_size,
                                                          wrong_sha256);
    memset(wrong_sha256, 0, sizeof(wrong_sha256));
    if (rejected_content != NULL) {
        memset(rejected_content, 0, rejected_size);
        free(rejected_content);
        return false;
    }
    return rejected_size == 0u;
}
#endif

static bool copy_file(const char *source_path, const char *destination_path)
{
    FILE *source = fopen(source_path, "rb");
    FILE *destination;
    unsigned char buffer[16384];
    size_t count;
    bool okay = source != NULL;
    if (!okay) return false;
    destination = fopen(destination_path, "wb");
    if (destination == NULL) {
        (void)fclose(source);
        return false;
    }
    while ((count = fread(buffer, 1u, sizeof(buffer), source)) != 0u) {
        if (fwrite(buffer, 1u, count, destination) != count) {
            okay = false;
            break;
        }
    }
    if (ferror(source) != 0) okay = false;
    if (fclose(source) != 0) okay = false;
    if (fclose(destination) != 0) okay = false;
    if (!okay) (void)remove(destination_path);
    return okay;
}

static void remove_peer_copy(const char *peer_path,
                             const char *peer_directory)
{
    if (peer_path[0] != '\0') (void)remove(peer_path);
    (void)rmdir(peer_directory);
}

static bool run_interleaved(core_api *first, const char *module_path,
                            const struct retro_game_info *game,
                            uint64_t expected_digest)
{
    char peer_directory[2048];
    char peer_path[2048];
    void *peer_library = NULL;
    core_api peer;
    bool okay = false;
    int path_length;
    unsigned frame;
    uint64_t first_digest = 0u;
    uint64_t peer_digest = 0u;
    bool independent_input = false;

    path_length = snprintf(peer_directory, sizeof(peer_directory),
                           "%s.peer.XXXXXX", module_path);
    if (path_length < 0 || (size_t)path_length >= sizeof(peer_directory) ||
        mkdtemp(peer_directory) == NULL) {
        fputs("libretro-test: could not prepare isolated peer directory\n", stderr);
        return false;
    }
    peer_path[0] = '\0';
    path_length = snprintf(peer_path, sizeof(peer_path), "%s/module.peer",
                           peer_directory);
    if (path_length < 0 || (size_t)path_length >= sizeof(peer_path)) {
        fputs("libretro-test: isolated peer path is too long\n", stderr);
        remove_peer_copy(peer_path, peer_directory);
        return false;
    }
    if (!copy_file(module_path, peer_path)) {
        fputs("libretro-test: could not prepare isolated peer module\n", stderr);
        remove_peer_copy(peer_path, peer_directory);
        return false;
    }
    peer_library = dlopen(peer_path, RTLD_NOW | RTLD_LOCAL);
    if (peer_library == NULL || !load_api(peer_library, &peer)) {
        fprintf(stderr, "libretro-test: peer module load failed: %s\n", dlerror());
        if (peer_library != NULL) (void)dlclose(peer_library);
        remove_peer_copy(peer_path, peer_directory);
        return false;
    }
    peer.set_environment(test_environment);
    peer.set_video_refresh(test_video_refresh);
    peer.set_audio_sample(NULL);
    peer.set_audio_sample_batch(NULL);
    peer.set_input_poll(test_input_poll);
    peer.set_input_state(test_input_state);
    peer.init();
    first->reset();
    if (!peer.load_game(game)) {
        fputs("libretro-test: isolated peer refused the continuous guest\n", stderr);
        peer.deinit();
        (void)dlclose(peer_library);
        remove_peer_copy(peer_path, peer_directory);
        return false;
    }

    for (frame = 0u; frame < 20u; ++frame) {
        frontend.buttons = 0u;
        first->run();
        first_digest = frontend.frame_digest;
        frontend.buttons = 0u;
        peer.run();
        peer_digest = frontend.frame_digest;
    }
    if (first_digest != expected_digest || peer_digest != expected_digest) {
        fputs("libretro-test: fresh/interleaved neutral instances differ\n", stderr);
        goto cleanup;
    }

    for (frame = 0u; frame < 30u; ++frame) {
        uint32_t first_x64;
        uint32_t first_x128;
        uint32_t peer_x64;
        uint32_t peer_x128;
        frontend.buttons = (uint16_t)(1u << 4u);
        first->run();
        first_x64 = frontend.neutral_marker_pixel;
        first_x128 = frontend.right_marker_pixel;
        frontend.buttons = 0u;
        peer.run();
        peer_x64 = frontend.neutral_marker_pixel;
        peer_x128 = frontend.right_marker_pixel;
        if (first_x128 == UINT32_C(0x0000FF00) &&
            first_x64 != UINT32_C(0x0000FF00) &&
            peer_x64 == UINT32_C(0x0000FF00) &&
            peer_x128 != UINT32_C(0x0000FF00)) {
            independent_input = true;
            break;
        }
    }
    if (!independent_input) {
        fputs("libretro-test: interleaved input contaminated the independent peer\n",
              stderr);
        goto cleanup;
    }

    first->reset();
    for (frame = 0u; frame < 20u; ++frame) {
        frontend.buttons = 0u;
        first->run();
        first_digest = frontend.frame_digest;
        frontend.buttons = 0u;
        peer.run();
        peer_digest = frontend.frame_digest;
    }
    okay = first_digest == expected_digest && peer_digest == expected_digest;
    if (okay) {
        puts("PASS libretro.interleaved fresh_reset_input_isolation=yes");
    } else {
        fputs("libretro-test: reset after an interleaved input did not replay\n",
              stderr);
    }

cleanup:
    peer.unload_game();
    peer.deinit();
    (void)dlclose(peer_library);
    remove_peer_copy(peer_path, peer_directory);
    return okay;
}

static bool audio_contract_failure(const char *message)
{
    fprintf(stderr, "libretro-test: audio contract failed: %s\n", message);
    return false;
}

static bool run_timed_input_contract(core_api *api,
                                     uint64_t neutral_frame_digest)
{
    unsigned frames_waited;

    /* Neutral input must leave the authored guest in its initial state. */
    run_frames(api, 8u);
    if (frontend.frame_digest != neutral_frame_digest ||
        frontend.neutral_marker_pixel != UINT32_C(0x0000FF00) ||
        frontend.right_marker_pixel == UINT32_C(0x0000FF00)) {
        fputs("libretro-test: neutral input caused spontaneous guest progress\n",
              stderr);
        return false;
    }

    frontend.buttons = (uint16_t)(1u << 4u);
    if (!wait_for_marker(api, true, UINT32_C(0x0000FF00), &frames_waited)) {
        fputs("libretro-test: timed RIGHT press did not move the guest marker\n",
              stderr);
        return false;
    }
    if (frontend.frame_digest == neutral_frame_digest) {
        fputs("libretro-test: RIGHT input did not deliver a changed complete frame\n",
              stderr);
        return false;
    }

    /* Keep RIGHT held while A is pressed, then release each input in turn. */
    frontend.buttons = (uint16_t)((1u << 4u) | 1u);
    if (!wait_for_marker(api, true, UINT32_C(0x00FF0000), &frames_waited)) {
        fputs("libretro-test: holding RIGHT while pressing A failed\n", stderr);
        return false;
    }
    frontend.buttons = 1u;
    if (!wait_for_marker(api, false, UINT32_C(0x00FF0000), &frames_waited)) {
        fputs("libretro-test: releasing RIGHT while holding A failed\n", stderr);
        return false;
    }
    frontend.buttons = 0u;
    if (!wait_for_marker(api, false, UINT32_C(0x0000FF00), &frames_waited)) {
        fputs("libretro-test: releasing A did not restore the neutral marker\n",
              stderr);
        return false;
    }

    api->reset();
    run_frames(api, 20u);
    if (frontend.frame_digest != neutral_frame_digest ||
        frontend.neutral_marker_pixel != UINT32_C(0x0000FF00) ||
        frontend.duplicate_callbacks != 0u || !frontend.callback_shape_ok) {
        fputs("libretro-test: reset did not restore complete non-duplicate frames\n",
              stderr);
        return false;
    }
    puts("PASS libretro.input timed_right_hold_a_release neutral_control=yes");
    return true;
}

static bool run_guest_stop_contract(core_api *api,
                                    const struct retro_game_info *game,
                                    uint64_t neutral_frame_digest)
{
    uint8_t *stopped_content;
    struct retro_game_info stopped_game;

    if (game == NULL || game->data == NULL || game->size < 4u) {
        fputs("libretro-test: guest-stop control has no source content\n", stderr);
        return false;
    }
    stopped_content = malloc(game->size);
    if (stopped_content == NULL) {
        fputs("libretro-test: guest-stop control allocation failed\n", stderr);
        return false;
    }
    memcpy(stopped_content, game->data, game->size);
    /* ARM undefined-space encoding; the no-BIOS guest must stop at entry. */
    stopped_content[0] = UINT8_C(0xF0);
    stopped_content[1] = UINT8_C(0x00);
    stopped_content[2] = UINT8_C(0xF0);
    stopped_content[3] = UINT8_C(0xE7);
    stopped_game = *game;
    stopped_game.data = stopped_content;

    api->unload_game();
    guest_stop_notices = 0u;
    guest_stop_reason_observed = false;
    if (!api->load_game(&stopped_game)) {
        fputs("libretro-test: early-stop diagnostic was refused at load\n", stderr);
        memset(stopped_content, 0, game->size);
        free(stopped_content);
        return false;
    }
    api->run();
    api->run();
    if (guest_stop_notices != 1u || !guest_stop_reason_observed) {
        fprintf(stderr,
                "libretro-test: early guest stop was not distinguished once (notices=%u reason=%s)\n",
                guest_stop_notices,
                guest_stop_reason_observed ? "guest-stop" : "unknown");
        memset(stopped_content, 0, game->size);
        free(stopped_content);
        return false;
    }

    api->unload_game();
    memset(stopped_content, 0, game->size);
    free(stopped_content);
    if (!api->load_game(game)) {
        fputs("libretro-test: teardown after guest stop blocked a valid reload\n",
              stderr);
        return false;
    }
    api->reset();
    run_frames(api, 20u);
    if (frontend.frame_digest != neutral_frame_digest ||
        frontend.neutral_marker_pixel != UINT32_C(0x0000FF00) ||
        frontend.duplicate_callbacks != 0u || !frontend.callback_shape_ok) {
        fputs("libretro-test: valid reload after guest stop was not fresh\n",
              stderr);
        return false;
    }
    puts("PASS libretro.lifecycle early_guest_stop=reported_once teardown_reload=fresh");
    return true;
}

static bool run_audio_contract(core_api *api,
                               const struct retro_game_info *game)
{
    static int16_t baseline_one[AUDIO_TEST_CAPACITY * 2u];
    static int16_t baseline_three[AUDIO_TEST_CAPACITY * 2u];
    static int16_t baseline_nine[AUDIO_TEST_CAPACITY * 2u];
    static int16_t baseline_sixteen[AUDIO_TEST_CAPACITY * 2u];
    static int16_t negative_samples[AUDIO_TEST_CAPACITY * 2u + 2u];
    struct retro_system_av_info av = { 0 };
    size_t baseline_one_frames;
    size_t baseline_three_frames;
    size_t baseline_nine_frames;
    size_t baseline_sixteen_frames;
    size_t first_signal;
    uint64_t baseline_video_digest;
    uint64_t digest_three = UINT64_C(0);
    uint64_t digest_nine = UINT64_C(0);
    uint64_t digest_null = UINT64_C(0);

    api->get_system_av_info(&av);
    if (av.geometry.base_width != 240u || av.geometry.base_height != 160u ||
        av.geometry.max_width != 240u || av.geometry.max_height != 160u ||
        av.geometry.aspect_ratio != 1.5f ||
        av.timing.fps != 16777216.0 / 280896.0 ||
        av.timing.sample_rate != 32768.0) {
        return audio_contract_failure(
            "post-load geometry or advertised A/V timing is wrong");
    }
    api->set_audio_sample(test_audio_sample);
    api->set_audio_sample_batch(test_audio_batch);
    audio_batch_mode = AUDIO_BATCH_FULL;

    audio_test_reset();
    api->reset();
    api->run();
    baseline_one_frames = audio_output.frames;
    if (audio_output.overflow || audio_output.batch_calls != 1u ||
        audio_output.single_calls != 0u || baseline_one_frames == 0u ||
        !audio_cadence_matches(1u, baseline_one_frames)) {
        return audio_contract_failure(
            "batch callback selection or first-run sample cadence is wrong");
    }
    memcpy(baseline_one, audio_output.samples,
           baseline_one_frames * 2u * sizeof(int16_t));

    audio_test_reset();
    api->reset();
    run_frames(api, 3u);
    baseline_three_frames = audio_output.frames;
    if (audio_output.overflow || audio_output.batch_calls != 3u ||
        audio_output.single_calls != 0u ||
        !audio_cadence_matches(3u, baseline_three_frames) ||
        !audio_stream_matches_model(audio_output.samples,
                                    baseline_three_frames)) {
        return audio_contract_failure(
            "batch samples, stereo values, or cumulative cadence are wrong");
    }
    memcpy(baseline_three, audio_output.samples,
           baseline_three_frames * 2u * sizeof(int16_t));
    digest_three = audio_pcm_digest(baseline_three, baseline_three_frames);
    if (digest_three == UINT64_C(0)) {
        return audio_contract_failure("the non-silent PCM digest was zero");
    }
    baseline_video_digest = frontend.frame_digest;

    first_signal = 0u;
    while (first_signal < baseline_three_frames &&
           baseline_three[first_signal * 2u] == 0) {
        ++first_signal;
    }
    if (first_signal == baseline_three_frames ||
        audio_pair_matches_model(baseline_three[first_signal * 2u + 1u],
                                 baseline_three[first_signal * 2u])) {
        return audio_contract_failure(
            "the channel-order negative control was vacuous");
    }
    negative_samples[0] = INT16_C(1234);
    negative_samples[1] = 0;
    memcpy(negative_samples + 2u, baseline_three,
           baseline_three_frames * 2u * sizeof(int16_t));
    if (audio_prefix_matches(negative_samples, baseline_three_frames + 1u,
                             baseline_three, baseline_three_frames)) {
        return audio_contract_failure(
            "the stale-prefix negative control was vacuous");
    }
    puts("PASS libretro.audio.negative_controls swapped_stereo_and_stale_prefix=yes");

    api->set_audio_sample(test_audio_sample);
    api->set_audio_sample_batch(NULL);
    audio_test_reset();
    api->reset();
    run_frames(api, 3u);
    if (audio_output.overflow || audio_output.batch_calls != 0u ||
        audio_output.single_calls == 0u ||
        audio_output.frames != baseline_three_frames ||
        memcmp(audio_output.samples, baseline_three,
               baseline_three_frames * 2u * sizeof(int16_t)) != 0) {
        return audio_contract_failure(
            "single-sample and batch callbacks delivered different streams");
    }

    api->set_audio_sample(NULL);
    api->set_audio_sample_batch(NULL);
    audio_test_reset();
    api->reset();
    run_frames(api, 3u);
    if (audio_output.frames != 0u || audio_output.batch_calls != 0u ||
        audio_output.single_calls != 0u ||
        frontend.frame_digest != baseline_video_digest) {
        return audio_contract_failure(
            "missing callbacks changed guest output or retained samples");
    }
    digest_null = audio_pcm_digest(audio_output.samples, audio_output.frames);
    if (digest_null == digest_three) {
        return audio_contract_failure(
            "the null-audio PCM digest matched the non-silent digest");
    }
    api->set_audio_sample_batch(test_audio_batch);
    audio_batch_mode = AUDIO_BATCH_FULL;
    audio_test_reset();
    api->run();
    if (audio_output.frames < 547u || audio_output.frames > 550u ||
        !audio_stream_matches_model(audio_output.samples, audio_output.frames)) {
        return audio_contract_failure(
            "audio accumulated while callbacks were absent");
    }

    api->set_audio_sample(test_audio_sample);
    api->set_audio_sample_batch(test_audio_batch);
    audio_batch_mode = AUDIO_BATCH_FULL;
    audio_test_reset();
    api->reset();
    run_frames(api, 9u);
    baseline_nine_frames = audio_output.frames;
    if (audio_output.overflow ||
        !audio_cadence_matches(9u, baseline_nine_frames) ||
        !audio_stream_matches_model(audio_output.samples,
                                    baseline_nine_frames)) {
        return audio_contract_failure("nine-run baseline is invalid");
    }
    memcpy(baseline_nine, audio_output.samples,
           baseline_nine_frames * 2u * sizeof(int16_t));
    digest_nine = audio_pcm_digest(baseline_nine, baseline_nine_frames);
    if (digest_nine == digest_three) {
        return audio_contract_failure(
            "the nine-run PCM digest matched the three-run digest");
    }
    if (audio_pcm_digest(baseline_three, baseline_three_frames) != digest_three) {
        return audio_contract_failure(
            "the three-run PCM digest was not stable across recomputation");
    }

    audio_batch_mode = AUDIO_BATCH_ZERO;
    audio_test_reset();
    api->reset();
    api->run();
    if (audio_output.frames != 0u || audio_output.offered_frames == 0u) {
        return audio_contract_failure("zero batch acceptance was not exercised");
    }
    audio_batch_mode = AUDIO_BATCH_HALF;
    run_frames(api, 7u);
    audio_batch_mode = AUDIO_BATCH_FULL;
    api->run();
    if (audio_output.overflow ||
        audio_output.frames != baseline_nine_frames ||
        !audio_cadence_matches(9u, audio_output.frames) ||
        !audio_stream_matches_model(audio_output.samples, audio_output.frames) ||
        memcmp(audio_output.samples, baseline_nine,
               baseline_nine_frames * 2u * sizeof(int16_t)) != 0) {
        return audio_contract_failure(
            "partial batch acceptance lost, duplicated, reordered, or omitted the final run");
    }

    audio_test_reset();
    audio_batch_mode = AUDIO_BATCH_OVERCONSUME;
    api->reset();
    api->run();
    if (audio_output.frames != 0u || audio_output.offered_frames == 0u) {
        return audio_contract_failure("over-consumption control was not exercised");
    }
    audio_batch_mode = AUDIO_BATCH_FULL;
    api->run();
    if (audio_output.overflow ||
        !audio_cadence_matches(2u, audio_output.frames) ||
        !audio_prefix_matches(audio_output.samples, audio_output.frames,
                              baseline_nine,
                              audio_output.frames)) {
        return audio_contract_failure(
            "over-consumption corrupted or discarded queued samples");
    }

    audio_test_reset();
    audio_batch_mode = AUDIO_BATCH_FULL;
    api->reset();
    run_frames(api, 16u);
    baseline_sixteen_frames = audio_output.frames;
    if (audio_output.overflow || baseline_sixteen_frames <= AUDIO_QUEUE_CAPACITY ||
        baseline_sixteen_frames > AUDIO_TEST_CAPACITY ||
        !audio_cadence_matches(16u, baseline_sixteen_frames)) {
        return audio_contract_failure("queue-capacity audio baseline is invalid");
    }
    memcpy(baseline_sixteen, audio_output.samples,
           baseline_sixteen_frames * 2u * sizeof(int16_t));

    audio_overflow_notices = 0u;
    audio_test_reset();
    audio_batch_mode = AUDIO_BATCH_ZERO;
    api->reset();
    run_frames(api, 15u);
    if (audio_output.frames != 0u || audio_overflow_notices != 0u) {
        return audio_contract_failure(
            "the queue overflowed before its configured 250 ms bound");
    }
    audio_batch_mode = AUDIO_BATCH_FULL;
    audio_output.offered_frames = 0u;
    api->run();
    if (audio_output.overflow || audio_output.frames != AUDIO_QUEUE_CAPACITY ||
        audio_output.offered_frames != AUDIO_QUEUE_CAPACITY ||
        audio_overflow_notices != 1u ||
        memcmp(audio_output.samples,
               baseline_sixteen +
                   (baseline_sixteen_frames - AUDIO_QUEUE_CAPACITY) * 2u,
               AUDIO_QUEUE_CAPACITY * 2u * sizeof(int16_t)) != 0) {
        return audio_contract_failure(
            "overflow did not retain exactly the newest bounded audio suffix");
    }

    audio_batch_mode = AUDIO_BATCH_ZERO;
    audio_test_reset();
    api->reset();
    api->run();
    audio_test_reset();
    audio_batch_mode = AUDIO_BATCH_FULL;
    api->reset();
    api->run();
    if (audio_output.frames != baseline_one_frames ||
        memcmp(audio_output.samples, baseline_one,
               baseline_one_frames * 2u * sizeof(int16_t)) != 0) {
        return audio_contract_failure("reset leaked queued samples");
    }

    audio_batch_mode = AUDIO_BATCH_ZERO;
    api->reset();
    api->run();
    api->unload_game();
    audio_batch_mode = AUDIO_BATCH_FULL;
    audio_test_reset();
    if (!api->load_game(game)) {
        return audio_contract_failure("reload failed after queued audio");
    }
    api->run();
    if (audio_output.frames != baseline_one_frames ||
        memcmp(audio_output.samples, baseline_one,
               baseline_one_frames * 2u * sizeof(int16_t)) != 0) {
        return audio_contract_failure("unload/reload leaked queued samples");
    }

    audio_batch_mode = AUDIO_BATCH_ZERO;
    api->reset();
    api->run();
    {
        struct retro_game_info invalid = *game;
        invalid.size = 0u;
        if (api->load_game(&invalid)) {
            return audio_contract_failure("invalid replacement was accepted");
        }
    }
    audio_batch_mode = AUDIO_BATCH_FULL;
    audio_test_reset();
    api->run();
    if (audio_output.frames != 0u || !api->load_game(game)) {
        return audio_contract_failure(
            "invalid replacement retained audio or blocked a valid retry");
    }
    api->run();
    if (audio_output.frames != baseline_one_frames ||
        memcmp(audio_output.samples, baseline_one,
               baseline_one_frames * 2u * sizeof(int16_t)) != 0) {
        return audio_contract_failure(
            "recovery after replacement refusal leaked samples");
    }

    audio_batch_mode = AUDIO_BATCH_ZERO;
    api->reset();
    api->run();
    api->deinit();
    api->init();
    frontend.allow_pixel_format = true;
    api->set_environment(test_environment);
    api->set_video_refresh(test_video_refresh);
    api->set_audio_sample(test_audio_sample);
    api->set_audio_sample_batch(test_audio_batch);
    api->set_input_poll(test_input_poll);
    api->set_input_state(test_input_state);
    audio_batch_mode = AUDIO_BATCH_FULL;
    audio_test_reset();
    if (!api->load_game(game)) {
        return audio_contract_failure("load failed after deinit/reinit");
    }
    api->run();
    if (audio_output.frames != baseline_one_frames ||
        memcmp(audio_output.samples, baseline_one,
               baseline_one_frames * 2u * sizeof(int16_t)) != 0) {
        return audio_contract_failure("deinit/reinit leaked queued samples");
    }
    api->set_audio_sample(NULL);
    api->set_audio_sample_batch(NULL);
    if (frontend.duplicate_callbacks != 0u) {
        return audio_contract_failure(
            "frontend received a duplicate-frame callback instead of a complete frame");
    }
    printf("PASS libretro.audio.pcm_digest digest3=%016llx digest9=%016llx null=%016llx\n",
           (unsigned long long)digest_three,
           (unsigned long long)digest_nine,
           (unsigned long long)digest_null);
    printf("PASS libretro.audio frames=%zu sample_rate=32768 stereo=distinct cadence=512-cycle queue_cap=8192 callbacks=batch+single\n",
           baseline_three_frames);
    return true;
}

typedef struct stop_message_case {
    const char *fixture;
    const char *expected;
    const char *label;
} stop_message_case;

static void reset_stop_message_observation(void)
{
    guest_stop_notices = 0u;
    guest_stop_reason_observed = false;
    captured_stop_line[0] = '\0';
    captured_time_operation_line[0] = '\0';
    captured_stop_line_valid = false;
    frontend.message_notices = 0u;
    frontend.captured_message[0] = '\0';
    frontend.captured_message_frames = 0u;
}

/* The on-screen text must be a fixed class string: no path separator, no
 * commercial filename, no percent escape, and no hex address. */
static bool stop_message_text_is_safe(const char *text)
{
    return text != NULL && strpbrk(text, "/\\%") == NULL &&
           strstr(text, ".gba") == NULL && strstr(text, "0x") == NULL;
}

static bool run_stop_message_case(core_api *api, const char *directory,
                                  const stop_message_case *test)
{
    char path[4096];
    struct retro_game_info game = { 0 };
    uint8_t *content;
    size_t content_size = 0u;
    unsigned frame;

    (void)snprintf(path, sizeof(path), "%s/%s", directory, test->fixture);
    reset_stop_message_observation();
    content = read_content(path, &content_size);
    if (content == NULL) {
        fprintf(stderr, "libretro-test: cannot read stop-message fixture %s\n",
                path);
        return false;
    }
    game.path = path;
    game.data = content;
    game.size = content_size;
    if (!api->load_game(&game)) {
        fprintf(stderr, "libretro-test: stop-message load refused %s\n",
                test->fixture);
        memset(content, 0, content_size);
        free(content);
        return false;
    }
    for (frame = 0u; frame < 20u && frontend.message_notices == 0u; ++frame) {
        api->run();
    }
    run_frames(api, 3u);
    api->unload_game();
    memset(content, 0, content_size);
    free(content);
    if (frontend.message_notices != 1u) {
        fprintf(stderr,
                "libretro-test: %s emitted %u notices, expected one\n",
                test->fixture, frontend.message_notices);
        return false;
    }
    if (guest_stop_notices != 1u || !captured_stop_line_valid) {
        fprintf(stderr,
                "libretro-test: %s did not log one guest stop line\n",
                test->fixture);
        return false;
    }
    if (strcmp(frontend.captured_message, test->expected) != 0) {
        fprintf(stderr,
                "libretro-test: %s notice text \"%s\" != \"%s\"\n",
                test->fixture, frontend.captured_message, test->expected);
        return false;
    }
    if (frontend.captured_message_frames == 0u) {
        fprintf(stderr, "libretro-test: %s notice had zero frames\n",
                test->fixture);
        return false;
    }
    if (!stop_message_text_is_safe(frontend.captured_message)) {
        fprintf(stderr, "libretro-test: %s notice leaked a path or address\n",
                test->fixture);
        return false;
    }
    printf("PASS libretro.frontend.stop-message class=%s text=\"%s\"\n",
           test->label, frontend.captured_message);
    return true;
}

static bool run_stop_message_control(core_api *api, const char *directory,
                                     const char *fixture)
{
    char path[4096];
    struct retro_game_info game = { 0 };
    uint8_t *content;
    size_t content_size = 0u;

    (void)snprintf(path, sizeof(path), "%s/%s", directory, fixture);
    reset_stop_message_observation();
    content = read_content(path, &content_size);
    if (content == NULL) {
        fprintf(stderr, "libretro-test: cannot read stop-message control %s\n",
                path);
        return false;
    }
    game.path = path;
    game.data = content;
    game.size = content_size;
    if (!api->load_game(&game)) {
        fprintf(stderr, "libretro-test: stop-message control refused %s\n",
                fixture);
        memset(content, 0, content_size);
        free(content);
        return false;
    }
    run_frames(api, 3u);
    api->unload_game();
    memset(content, 0, content_size);
    free(content);
    if (frontend.message_notices != 0u || guest_stop_notices != 0u) {
        fprintf(stderr,
                "libretro-test: non-stopping control emitted notices=%u stops=%u\n",
                frontend.message_notices, guest_stop_notices);
        return false;
    }
    printf("PASS libretro.frontend.stop-message class=control text=none\n");
    return true;
}

static bool run_stop_message(core_api *api, const char *directory)
{
    static const stop_message_case cases[] = {
        { "owned-arm-swi.gba", "Gamebloke stopped: unsupported SWI",
          "unsupported-swi" },
        { "owned-dma-unit-refusal.gba",
          "Gamebloke stopped: time refusal (DMA)", "time-refusal-dma" },
        { "owned-arm-coprocessor.gba",
          "Gamebloke stopped: unsupported coprocessor",
          "unsupported-coprocessor" },
        { "owned-arm-undefined.gba", "Gamebloke stopped: see the log",
          "generic" }
    };
    size_t index;

    frontend.allow_pixel_format = true;
    frontend.offer_log_interface = true;
    stop_record_no_hle = true;
    api->set_environment(test_environment);
    api->set_video_refresh(test_video_refresh);
    api->set_audio_sample(NULL);
    api->set_audio_sample_batch(NULL);
    api->set_input_poll(test_input_poll);
    api->set_input_state(test_input_state);
    api->init();
    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        if (!run_stop_message_case(api, directory, &cases[index])) {
            api->deinit();
            return false;
        }
    }
    if (!run_stop_message_control(api, directory, "owned-arm-loop.gba")) {
        api->deinit();
        return false;
    }
    /* RetroArch calls retro_set_environment again after load, and that late
     * call refuses the log interface and format queries. The earlier handles
     * must survive: a named stop and a progress run still reach the log. */
    frontend.offer_log_interface = false;
    frontend.allow_pixel_format = false;
    frontend.progress_option = true;
    frontend.progress_lines = 0u;
    api->set_environment(test_environment);
    if (!run_stop_message_case(api, directory, &cases[0])) {
        fputs("libretro-test: late environment call lost the log handle or "
              "pixel format\n", stderr);
        api->deinit();
        return false;
    }
    if (frontend.progress_lines == 0u) {
        fputs("libretro-test: late environment call lost progress lines\n",
              stderr);
        api->deinit();
        return false;
    }
    printf("PASS libretro.frontend.late-environment stop_logged=yes "
           "progress_lines=%u\n", frontend.progress_lines);
    /* Enabled, but no Start press and no stop: exactly one no-start line at
     * unload. Disabled: nothing. */
    frontend.progress_lines = 0u;
    frontend.no_start_lines = 0u;
    if (!run_stop_message_control(api, directory, "owned-arm-loop.gba") ||
        frontend.progress_lines != 1u || frontend.no_start_lines != 1u) {
        fprintf(stderr, "libretro-test: no-start report lines=%u match=%u,"
                " expected one\n", frontend.progress_lines,
                frontend.no_start_lines);
        api->deinit();
        return false;
    }
    frontend.progress_option = false;
    frontend.progress_lines = 0u;
    if (!run_stop_message_control(api, directory, "owned-arm-loop.gba") ||
        frontend.progress_lines != 0u) {
        fputs("libretro-test: disabled option still wrote progress lines\n",
              stderr);
        api->deinit();
        return false;
    }
    printf("PASS libretro.frontend.no-start-report lines=1 disabled=silent\n");
    api->deinit();
    return true;
}

static const core_api *checkpoint_callback_api;
static uint8_t *checkpoint_callback_output;
static const uint8_t *checkpoint_callback_input;
static size_t checkpoint_callback_size;
static bool checkpoint_callback_refused;

static void checkpoint_poll(void)
{
    test_input_poll();
    checkpoint_callback_refused =
        checkpoint_callback_api->serialize_size() == checkpoint_callback_size &&
        !checkpoint_callback_api->serialize(checkpoint_callback_output,
                                            checkpoint_callback_size) &&
        !checkpoint_callback_api->unserialize(checkpoint_callback_input,
                                              checkpoint_callback_size);
}

static bool checkpoint_mutations(const core_api *api, const uint8_t *baseline,
                                 uint8_t *mutation, uint8_t *observed,
                                 size_t size, const void *ram)
{
    /* The v1 envelope uses a 192-byte header and a 64-byte ASCII SHA-256
     * footer. The first machine enum is the power state at payload + 16. */
    const size_t header_size = 192u;
    const size_t footer_size = 64u;
    char digest[GBL_SHA256_HEX_CAPACITY];
    const size_t callback_count = frontend.frames;
    const size_t audio_callback_count = audio_output.batch_calls;

    const size_t first_pixel_high = 40u + 151u + 3u;
    if (size <= header_size + footer_size + first_pixel_high) return false;
    memcpy(mutation, baseline, size);
    mutation[size] = 0u;
    if (api->unserialize(NULL, size) ||
        api->unserialize(baseline, size - 1u) ||
        api->unserialize(mutation, size + 1u)) {
        return false;
    }
    const size_t machine_size = (size_t)baseline[168u] |
        ((size_t)baseline[169u] << 8u) | ((size_t)baseline[170u] << 16u) |
        ((size_t)baseline[171u] << 24u);
    if (machine_size >= size - header_size - footer_size - first_pixel_high) {
        return false;
    }
    const size_t adapter_offset = header_size + machine_size;
    /* Keep independently targeted version, build, ROM, profile, reserved
     * bytes, and digest controls. Recompute the digest for semantic mutations
     * of the machine power enum and the adapter's have-frame flag. */
    const struct {
        size_t offset;
        uint8_t mask;
    } mutations[] = {
        { 0u, 0x80u }, { 8u, 0x80u }, { 16u, 0x80u }, { 24u, 0x80u },
        { 88u, 0x80u }, { 152u, 0x80u }, { 176u, 0x80u }, { size - 1u, 0x80u },
        { header_size + 16u, 0x80u }, { adapter_offset + 24u, 0x80u },
        { adapter_offset + first_pixel_high, 0x80u },
        { adapter_offset + 24u, 1u }
    };
    if (baseline[adapter_offset + 24u] != 1u) return false;
    for (size_t index = 0; index < sizeof mutations / sizeof mutations[0]; ++index) {
        const size_t offset = mutations[index].offset;
        memcpy(mutation, baseline, size);
        mutation[offset] ^= mutations[index].mask;
        if (offset < size - footer_size) {
            if (!gbl_sha256_span(mutation, size - footer_size, digest)) {
                return false;
            }
            memcpy(mutation + size - footer_size, digest, footer_size);
        }
        if (api->unserialize(mutation, size) ||
            api->get_memory_data(RETRO_MEMORY_SYSTEM_RAM) != ram ||
            frontend.frames != callback_count ||
            audio_output.batch_calls != audio_callback_count ||
            !api->serialize(observed, size) ||
            memcmp(observed, baseline, size) != 0) {
            fprintf(stderr, "libretro-test: checkpoint refusal control failed at byte %zu\n",
                    offset);
            return false;
        }
    }
    return true;
}

static bool exercise_checkpoint_callbacks(const core_api *api,
                                          const struct retro_game_info *game,
                                          bool refusals)
{
    bool okay = false;
    const char *step = "initial load";
    uint8_t *baseline = NULL;
    uint8_t *observed = NULL;
    uint8_t *reference = NULL;
    uint8_t *content_twin = NULL;
    int16_t *reference_samples = NULL;
    struct retro_game_info different = *game;
    const void *ram;
    size_t size;
    size_t audio_frames;
    size_t offered_frames;
    uint64_t frame_digest;

    api->set_audio_sample_batch(test_audio_batch);
    can_dupe_answer = CAN_DUPE_TRUE;
    api->set_environment(test_environment);
    if (api->serialize_size() != 0u || !api->load_game(game)) goto done;
    size = api->serialize_size();
    if (size == 0u || size > 1024u * 1024u) goto done;
    baseline = malloc(size);
    observed = malloc(size + 1u);
    reference = malloc(size);
    if (baseline == NULL || observed == NULL || reference == NULL) goto done;
    step = "initial video, audio and memory observations";
    audio_batch_mode = AUDIO_BATCH_ZERO;
    for (unsigned run = 0u; run < 8u; ++run) api->run();
    ram = api->get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
    observed[0] = UINT8_C(0xBD);
    observed[size] = UINT8_C(0xDA);
    if (ram == NULL || frontend.nonzero_pixels == 0u ||
        audio_output.offered_frames == 0u ||
        api->get_memory_size(RETRO_MEMORY_SAVE_RAM) != 0u ||
        api->get_memory_data(RETRO_MEMORY_SAVE_RAM) != NULL) {
        fprintf(stderr, "libretro-test: frame pixels=%u audio offered=%zu RAM exposed=%u\n",
                frontend.nonzero_pixels, audio_output.offered_frames,
                ram != NULL ? 1u : 0u);
        goto done;
    }
    step = "serialization capacity and short buffers";
    if (api->serialize_size() != size || api->serialize(NULL, size) ||
        api->serialize(observed, size - 1u) || observed[0] != UINT8_C(0xBD)) {
        goto done;
    }
    step = "valid serialization";
    if (!api->serialize(baseline, size)) goto done;
    step = "larger caller output allocation";
    if (!api->serialize(observed, size + 1u) ||
        observed[size] != UINT8_C(0xDA) ||
        memcmp(baseline, observed, size) != 0) goto done;

    step = "reentrant callback refusal";
    checkpoint_callback_api = api;
    checkpoint_callback_output = observed;
    checkpoint_callback_input = baseline;
    checkpoint_callback_size = size;
    checkpoint_callback_refused = false;
    observed[0] = UINT8_C(0xBD);
    api->set_input_poll(checkpoint_poll);
    api->run();
    api->set_input_poll(test_input_poll);
    if (!checkpoint_callback_refused || observed[0] != UINT8_C(0xBD) ||
        !api->serialize(observed, size) ||
        memcmp(baseline, observed, size) == 0 ||
        !api->unserialize(baseline, size) ||
        api->get_memory_data(RETRO_MEMORY_SYSTEM_RAM) != ram) goto done;

    step = "reference continuation and refusal postconditions";
    audio_batch_mode = AUDIO_BATCH_FULL;
    audio_test_reset();
    api->run();
    frame_digest = frontend.frame_digest;
    audio_frames = audio_output.frames;
    offered_frames = audio_output.offered_frames;
    reference_samples = malloc(audio_frames * 2u * sizeof(*reference_samples));
    if (audio_frames == 0u || reference_samples == NULL ||
        !api->serialize(reference, size) ||
        !api->unserialize(baseline, size)) goto done;
    memcpy(reference_samples, audio_output.samples,
           audio_frames * 2u * sizeof(*reference_samples));
    if (refusals) {
        uint8_t *mutation = malloc(size + 1u);
        const bool safely_refused = mutation != NULL &&
            checkpoint_mutations(api, baseline, mutation, observed, size, ram);
        free(mutation);
        if (!safely_refused) goto done;
    }
    audio_test_reset();
    api->run();
    if (frontend.frame_digest != frame_digest ||
        audio_output.frames != audio_frames ||
        audio_output.offered_frames != offered_frames ||
        memcmp(audio_output.samples, reference_samples,
               audio_frames * 2u * sizeof(*reference_samples)) != 0 ||
        !api->serialize(observed, size) ||
        memcmp(observed, reference, size) != 0) goto done;

    step = "profile and exact content identity";
    if (refusals) {
        content_twin = malloc(game->size);
        if (content_twin == NULL || game->size <= 0xC0u) goto done;
        memcpy(content_twin, game->data, game->size);
        content_twin[game->size - 1u] ^= UINT8_C(1);
        different.data = content_twin;
        api->unload_game();
        if (!api->load_game(&different) || api->serialize_size() != size ||
            api->unserialize(baseline, size)) goto done;
    }
    api->unload_game();
    stop_record_no_hle = true;
    if (!api->load_game(game) || api->serialize_size() != 0u ||
        api->serialize(observed, size) ||
        api->unserialize(baseline, size)) goto done;
    okay = true;
done:
    api->unload_game();
    stop_record_no_hle = false;
    free(reference_samples);
    free(content_twin);
    free(reference);
    free(observed);
    free(baseline);
    if (!okay) {
        fprintf(stderr, "libretro-test: checkpoint failed at %s\n", step);
    }
    return okay;
}

static bool exercise_checkpoint_budget_lag(const core_api *api)
{
    /* A 512 Ki-halfword CpuSet fill runs past the frame's normal allowance.
     * The adapter retains its aligned next deadline and catches up over
     * subsequent retro_run calls. Exercise that state through a real guest. */
    uint8_t image[0x100u] = { 0 };
    const uint32_t program[] = {
        UINT32_C(0xE59F0010), UINT32_C(0xE59F1010), UINT32_C(0xE59F2010),
        UINT32_C(0xEF0B0000), UINT32_C(0xEAFFFFFE), 0u,
        UINT32_C(0x080000E4), UINT32_C(0x02000000), UINT32_C(0x01080000),
        UINT32_C(0x00001234)
    };
    struct retro_game_info game = { 0 };
    uint8_t *snapshot = NULL;
    bool okay = false;

    write_le32(image, UINT32_C(0xEA00002E));
    for (size_t index = 0u; index < sizeof program / sizeof program[0]; ++index) {
        write_le32(image + 0xC0u + index * 4u, program[index]);
    }
    game.data = image;
    game.size = sizeof image;
    api->set_audio_sample_batch(NULL);
    if (!api->load_game(&game)) goto done;
    api->run();
    const size_t size = api->serialize_size();
    if (size < 256u || size > 1024u * 1024u) goto done;
    snapshot = malloc(size);
    if (snapshot == NULL || !api->serialize(snapshot, size)) goto done;
    const size_t adapter = 192u + (size_t)read_le32(snapshot + 168u);
    if (adapter > size - 26u) goto done;
    const uint32_t cycles = read_le32(snapshot + 192u);
    const uint32_t deadline = read_le32(snapshot + adapter + 8u);
    if (snapshot[adapter + 25u] != 0u || cycles <= deadline) {
        fprintf(stderr, "libretro-test: overrun fixture did not reach live checkpoint (%" PRIu32
                        " cycles and %" PRIu32 " deadline)\n", cycles, deadline);
        goto done;
    }
    if (!api->unserialize(snapshot, size)) {
        fputs("libretro-test: checkpoint rejected a produced frame overrun\n", stderr);
        goto done;
    }
    okay = true;
done:
    api->unload_game();
    free(snapshot);
    return okay;
}

static bool exercise_checkpoint_progress_without_capture(const core_api *api)
{
    /* DISPCNT mode 6 yields no valid video capture, so the PPU frame epoch
     * advances past the capture epoch while progress observation runs. */
    uint8_t image[0x100u] = { 0 };
    const uint32_t program[] = {
        UINT32_C(0xE3A00301), UINT32_C(0xE3A01006), UINT32_C(0xE1C010B0),
        UINT32_C(0xEAFFFFFE)
    };
    struct retro_game_info game = { 0 };
    const bool progress_option = frontend.progress_option;
    uint8_t *snapshot = NULL;
    bool okay = false;

    write_le32(image, UINT32_C(0xEA00002E));
    for (size_t index = 0u; index < sizeof program / sizeof program[0]; ++index) {
        write_le32(image + 0xC0u + index * 4u, program[index]);
    }
    game.data = image;
    game.size = sizeof image;
    frontend.progress_option = true;
    api->set_audio_sample_batch(NULL);
    if (!api->load_game(&game)) goto done;
    for (unsigned frame = 0u; frame < 5u; ++frame) api->run();
    const size_t size = api->serialize_size();
    if (size < 256u || size > 1024u * 1024u) goto done;
    snapshot = malloc(size);
    if (snapshot == NULL || !api->serialize(snapshot, size) ||
        !api->unserialize(snapshot, size)) {
        fputs("libretro-test: progress checkpoint refused without video capture\n",
              stderr);
        goto done;
    }
    okay = true;
done:
    api->unload_game();
    frontend.progress_option = progress_option;
    free(snapshot);
    return okay;
}

static bool telemetry_fail(const char *reason)
{
    fprintf(stderr, "libretro-test: telemetry mode failed: %s\n", reason);
    return false;
}

static void telemetry_status_reset(void)
{
    frontend.telemetry_window_lines = 0u;
    frontend.telemetry_session_lines = 0u;
    frontend.telemetry_window_cycles = 0u;
    frontend.telemetry_hle_mask = 0u;
    frontend.telemetry_guest_cycles = 0u;
    frontend.telemetry_guest_instructions = 0u;
    frontend.telemetry_semantic_digest[0] = '\0';
    frontend.telemetry_truncated = false;
    frontend.telemetry_audio_sink[0] = '\0';
    frontend.telemetry_audio_status[0] = '\0';
    frontend.telemetry_audio_offered = 0u;
    frontend.telemetry_audio_accepted = 0u;
    frontend.telemetry_audio_shortfall = 0u;
    frontend.telemetry_audio_dropped = 0u;
    frontend.telemetry_underrun_null = true;
    frontend.telemetry_audio_underrun = 0u;
    frontend.telemetry_occupancy_null = true;
    frontend.telemetry_audio_occupancy_min = 0u;
}

static void telemetry_status_invoke(bool active, unsigned occupancy,
                                    bool underrun_likely)
{
    if (frontend_audio_status_callback != NULL) {
        frontend_audio_status_callback(active, occupancy, underrun_likely);
    }
}

/* A frontend may keep calling retro_run after a named stop. The core must stop
 * counting and must not emit a window line for those duplicate-frame runs: the
 * session line already closed the session. The undefined-space encoding stops
 * the no-BIOS guest on its first run. */
static bool run_post_stop_telemetry(core_api *api,
                                    const struct retro_game_info *game)
{
    uint8_t *stopped_content;
    struct retro_game_info stopped_game;
    unsigned frame;

    if (game == NULL || game->data == NULL || game->size < 4u) {
        return telemetry_fail("post-stop control has no source content");
    }
    stopped_content = malloc(game->size);
    if (stopped_content == NULL) {
        return telemetry_fail("post-stop control allocation failed");
    }
    memcpy(stopped_content, game->data, game->size);
    stopped_content[0] = UINT8_C(0xF0);
    stopped_content[1] = UINT8_C(0x00);
    stopped_content[2] = UINT8_C(0xF0);
    stopped_content[3] = UINT8_C(0xE7);
    stopped_game = *game;
    stopped_game.data = stopped_content;
    telemetry_status_reset();
    frontend.telemetry_session_frames = 0u;
    if (!api->load_game(&stopped_game)) {
        memset(stopped_content, 0, game->size);
        free(stopped_content);
        return telemetry_fail("post-stop load refused");
    }
    /* Run far past the 300-run window so an unfixed counter would emit one. */
    for (frame = 0u; frame < 400u; ++frame) api->run();
    api->unload_game();
    memset(stopped_content, 0, game->size);
    free(stopped_content);
    if (frontend.telemetry_window_lines != 0u) {
        return telemetry_fail("window line after a terminal stop");
    }
    if (frontend.telemetry_session_lines != 1u) {
        return telemetry_fail("session line count after a terminal stop");
    }
    if (frontend.telemetry_session_frames != 1u) {
        return telemetry_fail("session frames counted after a terminal stop");
    }
    printf("PASS libretro.telemetry.post-stop window_lines=0 session_frames=1\n");
    return true;
}

/* Run one fresh load/unload cycle and capture its single session line. A
 * window line is expected only when the cycle reaches the 300-run boundary. */
static bool run_telemetry_cycle(core_api *api,
                                const struct retro_game_info *game,
                                unsigned frames, bool expect_window,
                                char digest[65], uint64_t *guest_cycles,
                                uint64_t *guest_instructions)
{
    unsigned frame;

    telemetry_status_reset();
    if (!api->load_game(game)) return telemetry_fail("cycle load refused");
    for (frame = 1u; frame <= frames; ++frame) {
        api->run();
        if (expect_window && frame < frames &&
            frontend.telemetry_window_lines != 0u) {
            api->unload_game();
            return telemetry_fail("window line before the window boundary");
        }
    }
    if (expect_window && frontend.telemetry_window_lines != 1u) {
        api->unload_game();
        return telemetry_fail("window line missing at the window boundary");
    }
    if (!expect_window && frontend.telemetry_window_lines != 0u) {
        api->unload_game();
        return telemetry_fail("unexpected window line in a short cycle");
    }
    api->unload_game();
    if (frontend.telemetry_session_lines != 1u) {
        return telemetry_fail("cycle session line missing or repeated");
    }
    if (frontend.telemetry_truncated) {
        return telemetry_fail("telemetry line truncated");
    }
    if (strlen(frontend.telemetry_semantic_digest) != 64u) {
        return telemetry_fail("cycle semantic digest is not 64 hex");
    }
    memcpy(digest, frontend.telemetry_semantic_digest, 65u);
    *guest_cycles = frontend.telemetry_guest_cycles;
    *guest_instructions = frontend.telemetry_guest_instructions;
    return true;
}

static bool run_telemetry_mode(core_api *api,
                               const struct retro_game_info *game,
                               const char *mode)
{
    const bool cadence = strcmp(mode, "telemetry") == 0;
    const bool available = strcmp(mode, "audio-status-available") == 0;
    const bool inactive = strcmp(mode, "audio-status-inactive") == 0;
    const bool unavailable = strcmp(mode, "audio-status-unavailable") == 0;
    const bool registration = strcmp(mode, "audio-status-registration") == 0;
    unsigned frame;
    unsigned notices_before;
    char digest_300_a[65];
    char digest_150[65];
    char digest_300_b[65];
    uint64_t cycles_300 = 0u;
    uint64_t cycles_150 = 0u;
    uint64_t cycles_300_b = 0u;
    uint64_t instructions_300 = 0u;
    uint64_t instructions_150 = 0u;
    uint64_t instructions_300_b = 0u;
    uint64_t window_frames_300 = 0u;
    uint64_t window_wall_300 = 0u;
    uint64_t session_wall_300 = 0u;

    audio_test_reset();
    audio_batch_mode = AUDIO_BATCH_FULL;
    frontend_audio_status_callback = NULL;
    api->set_audio_sample(NULL);
    api->set_audio_sample_batch(test_audio_batch);
    telemetry_status_reset();
    notices_before = frontend.message_notices;
    audio_status_answer =
        (available || inactive || registration) ? AUDIO_STATUS_ACCEPT
                                                : AUDIO_STATUS_REFUSE;
    api->set_environment(test_environment);
    if (registration) {
        /* A second, refusing environment must not erase the registration. */
        audio_status_answer = AUDIO_STATUS_REFUSE;
        api->set_environment(test_environment);
    }
    if (!api->load_game(game)) return telemetry_fail("load refused");

    for (frame = 1u; frame <= 300u; ++frame) {
        if (available || registration) {
            const bool low = frame == 7u;
            telemetry_status_invoke(true, low ? 10u : 100u, low);
        } else if (inactive) {
            telemetry_status_invoke(false, 0u, false);
        }
        api->run();
        if (cadence && frame < 300u && frontend.telemetry_window_lines != 0u) {
            api->unload_game();
            return telemetry_fail("window line before 300 runs");
        }
    }
    if (cadence) {
        if (frontend.telemetry_window_lines != 1u) {
            api->unload_game();
            return telemetry_fail("window line missing after 300 runs");
        }
        if (frontend.telemetry_window_frames != 300u ||
            frontend.telemetry_window_cycles == 0u ||
            frontend.telemetry_window_wall_ns == 0u ||
            frontend.telemetry_fps_milli == 0u ||
            frontend.telemetry_run_mean_ns !=
                frontend.telemetry_window_wall_ns / 300u) {
            api->unload_game();
            return telemetry_fail("window values disagree");
        }
    }
    if (frontend.message_notices != notices_before) {
        api->unload_game();
        return telemetry_fail("telemetry painted a SET_MESSAGE notice");
    }
    api->unload_game();
    if (frontend.telemetry_session_lines != 1u) {
        return telemetry_fail("session line missing or repeated");
    }
    if (cadence) {
        if (frontend.telemetry_session_frames != 300u ||
            frontend.telemetry_session_wall_ns <
                frontend.telemetry_window_wall_ns ||
            frontend.telemetry_fps_milli == 0u ||
            frontend.telemetry_run_mean_ns !=
                frontend.telemetry_session_wall_ns / 300u) {
            return telemetry_fail("session values disagree");
        }
        if (strlen(frontend.telemetry_semantic_digest) != 64u) {
            return telemetry_fail("first semantic digest is not 64 hex");
        }
        memcpy(digest_300_a, frontend.telemetry_semantic_digest,
               sizeof(digest_300_a));
        cycles_300 = frontend.telemetry_guest_cycles;
        instructions_300 = frontend.telemetry_guest_instructions;
        window_frames_300 = frontend.telemetry_window_frames;
        window_wall_300 = frontend.telemetry_window_wall_ns;
        session_wall_300 = frontend.telemetry_session_wall_ns;
    } else if (available || registration) {
        if (strcmp(frontend.telemetry_audio_status, "available") != 0 ||
            frontend.telemetry_underrun_null ||
            frontend.telemetry_audio_underrun != 1u ||
            frontend.telemetry_occupancy_null ||
            frontend.telemetry_audio_occupancy_min != 10u) {
            return telemetry_fail("available audio status disagrees");
        }
    } else if (inactive) {
        if (strcmp(frontend.telemetry_audio_status, "inactive") != 0 ||
            !frontend.telemetry_underrun_null ||
            !frontend.telemetry_occupancy_null) {
            return telemetry_fail("inactive audio status disagrees");
        }
    } else if (unavailable) {
        if (strcmp(frontend.telemetry_audio_status, "unavailable") != 0 ||
            !frontend.telemetry_underrun_null ||
            !frontend.telemetry_occupancy_null) {
            return telemetry_fail("unavailable audio status disagrees");
        }
    }
    if (frontend.telemetry_truncated) {
        return telemetry_fail("telemetry line truncated");
    }
    if (cadence) {
        /* The semantic digest must be non-vacuous: two runs at the same frame
         * count agree, and a 150-frame run differs from the 300-frame run. */
        if (!run_telemetry_cycle(api, game, 150u, false, digest_150,
                                 &cycles_150, &instructions_150)) {
            return false;
        }
        if (!run_telemetry_cycle(api, game, 300u, true, digest_300_b,
                                 &cycles_300_b, &instructions_300_b)) {
            return false;
        }
        if (strcmp(digest_300_a, digest_300_b) != 0) {
            return telemetry_fail(
                "two 300-frame runs produced different semantic digests");
        }
        if (strcmp(digest_150, digest_300_a) == 0) {
            return telemetry_fail(
                "the 150-frame semantic digest matches the 300-frame digest");
        }
        if (cycles_300 <= cycles_150) {
            return telemetry_fail(
                "300-frame guest_cycles does not exceed the 150-frame total");
        }
        if (instructions_300 == 0u || instructions_150 == 0u) {
            return telemetry_fail("guest_instructions is not positive");
        }
        printf("PASS libretro.telemetry.digest digest_300=%.8s "
               "cycles_300=%" PRIu64 " cycles_150=%" PRIu64 "\n",
               digest_300_a, cycles_300, cycles_150);
        printf("PASS libretro.telemetry.cadence window_frames=%" PRIu64
               " window_wall_ns=%" PRIu64 " session_wall_ns=%" PRIu64 "\n",
               window_frames_300, window_wall_300, session_wall_300);
        if (!run_post_stop_telemetry(api, game)) return false;
    } else {
        printf("PASS %s audio_status=%s underrun_likely=%s occupancy_min=%s"
               " sink=%s\n", mode, frontend.telemetry_audio_status,
               frontend.telemetry_underrun_null
                   ? "null" : "measured",
               frontend.telemetry_occupancy_null
                   ? "null" : "measured",
               frontend.telemetry_audio_sink);
    }
    return true;
}

static int run_tracer(const char *module_path, const char *content_path,
                      const char *mode)
{
    void *library = dlopen(module_path, RTLD_NOW | RTLD_LOCAL);
    core_api api;
    struct retro_system_info system = { 0 };
    struct retro_system_av_info av = { 0 };
    struct retro_game_info game = { 0 };
    struct retro_game_info rejected = { 0 };
    uint8_t *content;
    size_t content_size = 0u;
    unsigned frame;
    uint64_t expected_digest;
    if (library == NULL) {
        fprintf(stderr, "libretro-test: dlopen failed: %s\n", dlerror());
        return 1;
    }
    if (!load_api(library, &api)) {
        (void)dlclose(library);
        return 1;
    }
    if (api.api_version() != RETRO_API_VERSION) {
        fputs("libretro-test: API version mismatch\n", stderr);
        (void)dlclose(library);
        return 1;
    }
    frontend.allow_pixel_format = true;
    frontend.offer_log_interface = true;
    api.set_environment(test_environment);
    api.set_video_refresh(test_video_refresh);
    api.set_audio_sample(NULL);
    api.set_audio_sample_batch(NULL);
    api.set_input_poll(test_input_poll);
    api.set_input_state(test_input_state);
    api.get_system_info(&system);
    api.get_system_av_info(&av);
    if (system.library_name == NULL || strcmp(system.library_name, "Gamebloke") != 0 ||
        system.need_fullpath || system.valid_extensions == NULL ||
        strcmp(system.valid_extensions, "gba") != 0 ||
        av.geometry.base_width != 240u || av.geometry.base_height != 160u ||
        av.geometry.max_width != 240u || av.geometry.max_height != 160u ||
        av.geometry.aspect_ratio != 1.5f ||
        av.timing.fps != 16777216.0 / 280896.0 ||
        av.timing.sample_rate != 32768.0) {
        fputs("libretro-test: system identity/geometry/timing mismatch\n", stderr);
        (void)dlclose(library);
        return 1;
    }
    if (strcmp(mode, "stop-message") == 0) {
        /* The third argument is an owned-fixture directory, not a content
         * file, so this mode branches before the bounded content read. */
        bool stop_message_ok = run_stop_message(&api, content_path);
        (void)dlclose(library);
        return stop_message_ok ? 0 : 1;
    }
    if (strcmp(mode, "audio") == 0 || strcmp(mode, "duplicate") == 0) {
#if defined(GBL_LIBRETRO_AUDIO_EXPECTED_SHA256)
        content = read_content_with_expected_sha256(content_path,
            &content_size, GBL_LIBRETRO_AUDIO_EXPECTED_SHA256);
#else
        content = NULL;
#endif
    } else {
        content = read_content(content_path, &content_size);
    }
    if (content == NULL) {
        fprintf(stderr, "libretro-test: cannot read bounded local guest %s\n", content_path);
        (void)dlclose(library);
        return 1;
    }
    if (strcmp(mode, "audio") == 0 || strcmp(mode, "duplicate") == 0) {
#if defined(GBL_LIBRETRO_AUDIO_EXPECTED_SHA256)
        if (!read_content_rejects_wrong_sha256(content_path)) {
            fputs("libretro-test: fixture digest negative control failed\n",
                  stderr);
            memset(content, 0, content_size);
            free(content);
            (void)dlclose(library);
            return 1;
        }
#endif
    }
    game.path = content_path;
    game.data = content;
    game.size = content_size;
    if (strcmp(mode, "audio") == 0) {
        /* The audio diagnostic executes no HLE service, so run the
         * byte-identical mask-0 path; the generic tracer's checkpoint-unsupported
         * control assumes no checkpoint support, and the PCM digest covers the
         * same audio path either way. */
        stop_record_no_hle = true;
    }
    api.init();
    if (strcmp(mode, "telemetry") == 0 ||
        strncmp(mode, "audio-status-", 13u) == 0) {
        const bool okay = run_telemetry_mode(&api, &game, mode);
        api.deinit();
        free(content);
        (void)dlclose(library);
        return okay ? 0 : 1;
    }
    if (strncmp(mode, "checkpoint-", 11u) == 0) {
        const bool refusals = strcmp(mode, "checkpoint-refusals") == 0;
        const bool okay = exercise_checkpoint_callbacks(&api, &game, refusals) &&
            (refusals || (exercise_checkpoint_budget_lag(&api) &&
                          exercise_checkpoint_progress_without_capture(&api)));
        api.deinit();
        free(content);
        (void)dlclose(library);
        return okay ? 0 : 1;
    }
    if (strcmp(mode, "stop-record") == 0) {
        bool stop_record_ok = false;
        captured_stop_line[0] = '\0';
        captured_time_operation_line[0] = '\0';
        captured_stop_line_valid = false;
        stop_record_no_hle = true;
        frontend.allow_pixel_format = true;
        api.set_environment(test_environment);
        if (!api.load_game(&game)) {
            fputs("libretro-test: stop-record mode could not load the diagnostic\n",
                  stderr);
            api.deinit();
            memset(content, 0, content_size);
            free(content);
            (void)dlclose(library);
            return 1;
        }
        for (frame = 0u; frame < 20u && !captured_stop_line_valid; ++frame) {
            api.run();
        }
        if (captured_stop_line_valid) {
            printf("libretro-stop-record: %s\n", captured_stop_line);
            if (captured_time_operation_line[0] != '\0') {
                printf("libretro-time-operation: %s\n",
                       captured_time_operation_line);
            }
            stop_record_ok = true;
        } else {
            fputs("libretro-test: stop-record mode observed no guest stop line\n",
                  stderr);
        }
        api.unload_game();
        api.deinit();
        memset(content, 0, content_size);
        free(content);
        (void)dlclose(library);
        return stop_record_ok ? 0 : 1;
    }
    if (strcmp(mode, "duplicate") == 0) {
        bool duplicate_ok;
        frontend.allow_pixel_format = true;
        api.set_environment(test_environment);
        if (!api.load_game(&game)) {
            fputs("libretro-test: duplicate mode could not load the diagnostic\n",
                  stderr);
            api.deinit();
            memset(content, 0, content_size);
            free(content);
            (void)dlclose(library);
            return 1;
        }
        duplicate_ok = run_duplicate_contract(&api, &game);
        api.unload_game();
        api.deinit();
        memset(content, 0, content_size);
        free(content);
        (void)dlclose(library);
        return duplicate_ok ? 0 : 1;
    }
    /* A late refusal must not erase an early acceptance (the documented
     * RetroArch re-query rule), so reset the adapter's readiness before
     * proving that a refused XRGB8888 negotiation blocks the load. */
    api.set_environment(NULL);
    frontend.poll_preceded_queries = true;
    frontend.allow_pixel_format = false;
    api.set_environment(test_environment);
    if (api.load_game(&game)) {
        fputs("libretro-test: accepted rejected XRGB8888 negotiation\n", stderr);
        api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
        return 1;
    }
    frontend.allow_pixel_format = true;
    api.set_environment(test_environment);
    rejected = game;
    if (api.load_game(NULL) || api.load_game(&(struct retro_game_info){0})) {
        fputs("libretro-test: accepted missing content metadata\n", stderr);
        api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
        return 1;
    }
    rejected.size = 0u;
    if (api.load_game(&rejected)) {
        fputs("libretro-test: accepted zero-length content\n", stderr);
        api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
        return 1;
    }
    rejected = game;
    rejected.size = 0xBFu;
    if (api.load_game(&rejected)) {
        fputs("libretro-test: accepted short content\n", stderr);
        api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
        return 1;
    }
    rejected = game;
    rejected.data = NULL;
    if (api.load_game(&rejected)) {
        fputs("libretro-test: accepted missing content bytes\n", stderr);
        api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
        return 1;
    }
    rejected = game;
    rejected.size = content_size - 1u;
    if (api.load_game(&rejected)) {
        fputs("libretro-test: accepted odd content size\n", stderr);
        api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
        return 1;
    }
    rejected = game;
    rejected.size = (size_t)UINT32_C(0x02000001);
    if (api.load_game(&rejected)) {
        fputs("libretro-test: accepted over-limit content size\n", stderr);
        api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
        return 1;
    }
    if (!api.load_game(&game)) {
        fputs("libretro-test: module refused project-authored GBA content\n", stderr);
        api.deinit();
        free(content);
        (void)dlclose(library);
        return 1;
    }
    if (strcmp(mode, "audio") == 0 && audio_load_notices == 0u) {
        fputs("libretro-test: successful load omitted the audio/save support notice\n",
              stderr);
        api.unload_game();
        api.deinit();
        free(content);
        (void)dlclose(library);
        return 1;
    }
    for (frame = 0u; frame < 20u; ++frame) api.run();
    if (frontend.frames != 20u || frontend.polls != 20u ||
        frontend.state_queries == 0u || !frontend.callback_shape_ok ||
        frontend.nonzero_pixels == 0u ||
        frontend.neutral_marker_pixel !=
            (strcmp(mode, "negative-color") == 0
                ? UINT32_C(0x00FF0000) : UINT32_C(0x0000FF00)) ||
        frontend.background_pixel != UINT32_C(0x00101010)) {
        fprintf(stderr, "libretro-test: tracer failed frames=%u polls=%u queries=%u nonzero=%u x64=%08" PRIx32 " background=%08" PRIx32 "\n",
                frontend.frames, frontend.polls, frontend.state_queries,
                frontend.nonzero_pixels, frontend.neutral_marker_pixel,
                frontend.background_pixel);
        api.unload_game();
        api.deinit();
        free(content);
        (void)dlclose(library);
        return 1;
    }
    for (frame = 0u; frame < 10u; ++frame) {
        if (frontend.queries_per_key[frame] != 20u) {
            fprintf(stderr, "libretro-test: input mapping query missing for GBA bit %u\n",
                    frame);
            api.unload_game();
            api.deinit();
            free(content);
            (void)dlclose(library);
            return 1;
        }
    }
    if (!frontend.poll_preceded_queries || api.serialize_size() != 0u ||
        api.serialize(NULL, 0u) || api.unserialize(NULL, 0u) ||
        api.get_memory_data(RETRO_MEMORY_SAVE_RAM) != NULL ||
        api.get_memory_size(RETRO_MEMORY_SAVE_RAM) != 0u ||
        api.get_region() != RETRO_REGION_NTSC ||
        !frontend.input_descriptors_ok || frontend.format_negotiations < 3u) {
        fputs("libretro-test: unsupported feature or input callback contract mismatch\n",
              stderr);
        api.unload_game();
        api.deinit();
        free(content);
        (void)dlclose(library);
        return 1;
    }

    if (strcmp(mode, "negative-input") == 0) {
        unsigned frames_waited;
        frontend.buttons = (uint16_t)(1u << 4u);
        run_frames(&api, 8u);
        if (frontend.neutral_marker_pixel != UINT32_C(0x0000FF00) ||
            frontend.right_marker_pixel == UINT32_C(0x0000FF00)) {
            fputs("libretro-test: input-disabled negative control did not catch the fault\n",
                  stderr);
            api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
            return 1;
        }
        frames_waited = 8u;
        printf("PASS libretro.negative.input-disabled caught_after_frames=%u\n",
               frames_waited);
        api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
        return 0;
    }
    if (strcmp(mode, "negative-color") == 0) {
        unsigned frames_waited;
        frontend.buttons = 1u;
        run_frames(&api, 8u);
        if (frontend.neutral_marker_pixel == UINT32_C(0x000000FF)) {
            fputs("libretro-test: wrong-color negative control did not catch the fault\n",
                  stderr);
            api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
            return 1;
        }
        frames_waited = 8u;
        printf("PASS libretro.negative.wrong-color caught_after_frames=%u\n",
               frames_waited);
        api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
        return 0;
    }
    expected_digest = frontend.frame_digest;
    api.reset();
    for (frame = 0u; frame < 20u; ++frame) api.run();
    if (frontend.frame_digest != expected_digest) {
        fputs("libretro-test: reset/replay changed completed frame pixels\n", stderr);
        api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
        return 1;
    }

    if (strcmp(mode, "audio") == 0 && !run_audio_contract(&api, &game)) {
        api.unload_game();
        api.deinit();
        free(content);
        (void)dlclose(library);
        return 1;
    }

    if (strcmp(mode, "audio") == 0 &&
        !run_timed_input_contract(&api, expected_digest)) {
        api.unload_game();
        api.deinit();
        free(content);
        (void)dlclose(library);
        return 1;
    }

    if (strcmp(mode, "audio") == 0 &&
        !run_guest_stop_contract(&api, &game, expected_digest)) {
        api.unload_game();
        api.deinit();
        free(content);
        (void)dlclose(library);
        return 1;
    }

    if (strcmp(mode, "live") == 0) {
        uint64_t started;
        uint64_t finished;
        uint64_t input_started;
        uint64_t input_finished;
        uint64_t baseline_digest;
        unsigned input_frames;
        double elapsed_seconds;
        double cadence;
        run_frames(&api, 60u);
        finished = monotonic_nanoseconds();
        baseline_digest = frontend.frame_digest;
        started = finished;
        /* A second bounded run gives a separate steady-state cadence sample. */
        run_frames(&api, 60u);
        finished = monotonic_nanoseconds();
        if (finished <= started) {
            fputs("libretro-test: monotonic cadence clock failed\n", stderr);
            api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
            return 1;
        }
        elapsed_seconds = (double)(finished - started) / 1000000000.0;
        cadence = 60.0 / elapsed_seconds;
        if (frontend.frame_digest != baseline_digest) {
            fputs("libretro-test: neutral steady-state pixels changed unexpectedly\n",
                  stderr);
            api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
            return 1;
        }
        frontend.buttons = (uint16_t)(1u << 4u);
        input_started = monotonic_nanoseconds();
        if (!wait_for_marker(&api, true, UINT32_C(0x0000FF00), &input_frames)) {
            fputs("libretro-test: RIGHT input did not move the live marker\n", stderr);
            api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
            return 1;
        }
        input_finished = monotonic_nanoseconds();
        if (frontend.frame_digest == baseline_digest) {
            fputs("libretro-test: stale-frame control detected unchanged frame bytes\n",
                  stderr);
            api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
            return 1;
        }
        printf("PASS libretro.negative.stale-frame changed_after_right=yes\n");
        printf("PASS libretro.live.right position=128 held=visible\n");
        printf("METRIC libretro.release_cadence frames=60 elapsed_ms=%.3f fps=%.2f\n",
               elapsed_seconds * 1000.0, cadence);
        printf("METRIC libretro.input_to_visible right_frames=%u elapsed_ms=%.3f\n",
               input_frames, (double)(input_finished - input_started) / 1000000.0);

        frontend.buttons = (uint16_t)((1u << 4u) | 1u);
        if (!wait_for_marker(&api, true, UINT32_C(0x00FF0000), &input_frames)) {
            fputs("libretro-test: A did not change marker color while RIGHT was held\n",
                  stderr);
            api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
            return 1;
        }
        frontend.buttons = 1u;
        if (!wait_for_marker(&api, false, UINT32_C(0x00FF0000), &input_frames)) {
            fputs("libretro-test: releasing RIGHT while holding A did not move marker\n",
                  stderr);
            api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
            return 1;
        }
        frontend.buttons = 0u;
        if (!wait_for_marker(&api, false, UINT32_C(0x0000FF00), &input_frames)) {
            fputs("libretro-test: releasing A did not restore the neutral marker\n",
                  stderr);
            api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
            return 1;
        }
        printf("PASS libretro.live.right_a_release_reset input_bits=0x0011 marker_restored=yes\n");
        if (!run_interleaved(&api, module_path, &game, expected_digest)) {
            api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
            return 1;
        }
    }
    rejected = game;
    rejected.size = 0u;
    if (api.load_game(&rejected)) {
        fputs("libretro-test: failed replacement load left prior game accepted\n",
              stderr);
        api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
        return 1;
    }
    api.run();
    if (frontend.nonzero_pixels != 0u) {
        fputs("libretro-test: failed replacement load exposed stale prior pixels\n",
              stderr);
        api.deinit(); free(content); (void)dlclose(library);
        return 1;
    }
    if (!api.load_game(&game)) {
        fputs("libretro-test: recovery load failed after replacement refusal\n",
              stderr);
        api.deinit(); free(content); (void)dlclose(library);
        return 1;
    }
    api.unload_game();
    if (!api.load_game(&game)) {
        fputs("libretro-test: reload failed after unload\n", stderr);
        api.deinit(); free(content); (void)dlclose(library);
        return 1;
    }
    for (frame = 0u; frame < 20u; ++frame) api.run();
    if (frontend.frame_digest != expected_digest) {
        fputs("libretro-test: fresh reload changed completed frame pixels\n", stderr);
        api.unload_game(); api.deinit(); free(content); (void)dlclose(library);
        return 1;
    }
    printf("PASS libretro.tracer frames=%u nonzero_pixels=%u sample=%08" PRIx32
           " digest=%016" PRIx64 "\n", frontend.frames,
           frontend.nonzero_pixels, frontend.sampled_pixel,
           frontend.frame_digest);
    api.unload_game();
    api.deinit();
    free(content);
    (void)dlclose(library);
    return 0;
}

static int run_identity(const char *module_path, const char *expected_version)
{
    void *library = dlopen(module_path, RTLD_NOW | RTLD_LOCAL);
    core_api api;
    struct retro_system_info system = { 0 };
    if (library == NULL) {
        fprintf(stderr, "libretro-test: dlopen failed: %s\n", dlerror());
        return 1;
    }
    if (!load_api(library, &api)) {
        (void)dlclose(library);
        return 1;
    }
    api.get_system_info(&system);
    if (system.library_name == NULL ||
        strcmp(system.library_name, "Gamebloke") != 0 ||
        system.library_version == NULL ||
        strcmp(system.library_version, expected_version) != 0) {
        fprintf(stderr,
                "libretro-test: core identity mismatch name=%s version=%s expected=%s\n",
                system.library_name != NULL ? system.library_name : "(null)",
                system.library_version != NULL ? system.library_version : "(null)",
                expected_version);
        (void)dlclose(library);
        return 1;
    }
    printf("PASS libretro.core.identity version=%s\n", system.library_version);
    (void)dlclose(library);
    return 0;
}

static void *open_checkpoint_core(const char *path, core_api *api,
                                  const struct retro_game_info *game)
{
    void *library = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (library == NULL) {
        fprintf(stderr, "libretro-test: dlopen failed: %s\n", dlerror());
        return NULL;
    }
    if (!load_api(library, api)) {
        (void)dlclose(library);
        return NULL;
    }
    frontend.allow_pixel_format = true;
    api->set_environment(test_environment);
    api->init();
    if (!api->load_game(game)) {
        api->deinit();
        (void)dlclose(library);
        return NULL;
    }
    return library;
}

static int run_checkpoint_build(const char *source_path,
                                const char *receiving_path,
                                const char *fixture, bool expect_success)
{
    struct retro_game_info game = { 0 };
    core_api api;
    size_t checkpoint_size = 0u;
    uint8_t *checkpoint = NULL;
    uint8_t *content = read_content(fixture, &game.size);
    void *library;
    bool okay = false;

    if (content == NULL) return 1;
    game.data = content;
    library = open_checkpoint_core(source_path, &api, &game);
    if (library != NULL) {
        api.run();
        checkpoint_size = api.serialize_size();
        if (checkpoint_size != 0u && checkpoint_size <= 1024u * 1024u) {
            checkpoint = malloc(checkpoint_size);
        }
        if (checkpoint != NULL && !api.serialize(checkpoint, checkpoint_size)) {
            free(checkpoint);
            checkpoint = NULL;
        }
        api.unload_game();
        api.deinit();
        (void)dlclose(library);
    }
    if (checkpoint != NULL) {
        library = open_checkpoint_core(receiving_path, &api, &game);
        if (library != NULL) {
            okay = api.serialize_size() == checkpoint_size &&
                api.unserialize(checkpoint, checkpoint_size) == expect_success;
            api.unload_game();
            api.deinit();
            (void)dlclose(library);
        }
    }
    free(checkpoint);
    free(content);
    if (!okay) fputs("libretro-test: checkpoint build comparison failed\n", stderr);
    return okay ? 0 : 1;
}

int main(int argc, char **argv)
{
    if (argc == 4 && strcmp(argv[1], "identity") == 0) {
        return run_identity(argv[2], argv[3]);
    }
    if (argc == 6 && strcmp(argv[1], "checkpoint-build") == 0 &&
        (strcmp(argv[2], "accept") == 0 || strcmp(argv[2], "refuse") == 0)) {
        return run_checkpoint_build(argv[3], argv[4], argv[5],
                                    strcmp(argv[2], "accept") == 0);
    }
    if (argc == 4 &&
        (strcmp(argv[1], "tracer") == 0 || strcmp(argv[1], "live") == 0 ||
         strcmp(argv[1], "audio") == 0 ||
         strcmp(argv[1], "duplicate") == 0 ||
         strcmp(argv[1], "stop-record") == 0 ||
         strcmp(argv[1], "stop-message") == 0 ||
         strcmp(argv[1], "negative-input") == 0 ||
         strcmp(argv[1], "negative-color") == 0 ||
         strcmp(argv[1], "checkpoint-contract") == 0 ||
         strcmp(argv[1], "checkpoint-refusals") == 0 ||
         strcmp(argv[1], "telemetry") == 0 ||
         strcmp(argv[1], "audio-status-available") == 0 ||
         strcmp(argv[1], "audio-status-inactive") == 0 ||
         strcmp(argv[1], "audio-status-unavailable") == 0 ||
         strcmp(argv[1], "audio-status-registration") == 0)) {
        return run_tracer(argv[2], argv[3], argv[1]);
    }
    fprintf(stderr, "usage: %s identity MODULE EXPECTED_VERSION | checkpoint-build {accept|refuse} SOURCE_MODULE RECEIVING_MODULE CONTENT.gba | {tracer|live|audio|duplicate|stop-record|stop-message|negative-input|negative-color|checkpoint-contract|checkpoint-refusals|telemetry|audio-status-available|audio-status-inactive|audio-status-unavailable|audio-status-registration} MODULE CONTENT.gba\n",
            argv[0]);
    return 2;
}
