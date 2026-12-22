#define _DEFAULT_SOURCE
#define _DARWIN_C_SOURCE
#define _POSIX_C_SOURCE 200809L

/*
 * Headless Libretro session consumer for the patched Arkanoid image.
 *
 * It dlopens the built gamebloke_libretro module, admits only the pinned image
 * by SHA-256 before the core sees any byte, proves the read-only IWRAM window
 * (RETRO_MEMORY_SYSTEM_RAM) and, outside --probe mode, runs the image through
 * retro_run and prints one JSON session report.
 *
 * The consumer exercises only the built module through its exported Libretro
 * entry points: it includes no gamebloke header, so every machine constant it
 * needs is defined locally below. It never classifies MENU or IN_GAME and
 * never compares the real-time ratio with anything; the validator owns both.
 */

#include "libretro.h"
#include "sha256.h"

#include <ctype.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define SESSION_ROM_MAX ((size_t)UINT32_C(0x02000000))
#define SESSION_ROM_MIN ((size_t)UINT32_C(0xC0))
#define SESSION_WIDTH 240u
#define SESSION_HEIGHT 160u
#define SESSION_PITCH 960u
#define SESSION_FRAME_CYCLES UINT64_C(280896)
#define SESSION_FIRST_RUN_CYCLES UINT64_C(197120)
#define SESSION_CPU_HZ UINT64_C(16777216)
#define SESSION_QUEUE_FRAMES 8192u
#define SESSION_NOMINAL_FRAMES 548u
#define SESSION_CYCLES_PER_AUDIO_FRAME UINT64_C(512)
#define SESSION_RUNS_MAX 1200u
#define SESSION_IWRAM_SIZE 0x8000u
#define SESSION_IWRAM_BASE UINT32_C(0x03000000)
#define SESSION_IWRAM_END UINT32_C(0x03008000)
#define SESSION_ROM_BASE UINT32_C(0x08000000)
#define SESSION_ROM_END UINT32_C(0x0A000000)
#define SESSION_BLOCKS_MAX UINT32_C(0x2000)
#define SESSION_STACK_MAX UINT32_C(1024)
#define SESSION_START_MASK 8u
#define SESSION_A_MASK 1u
#define SESSION_RIGHT_MASK 16u
#define SESSION_ACTION_HOLD_RUNS 2u
#define SESSION_UNDERRUN_RUN 7u
#define SESSION_FACTS_MAX 16384u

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
    retro_load_game_fn load_game;
    retro_unload_game_fn unload_game;
    retro_run_fn run;
    retro_get_memory_data_fn get_memory_data;
    retro_get_memory_size_fn get_memory_size;
} core_api;

typedef struct session_args {
    const char *module;
    const char *rom;
    const char *facts;
    const char *label;
    unsigned runs;
    unsigned press_run;
    unsigned hold_runs;
    unsigned a_run;
    unsigned right_run;
    bool audio_refuse;   /* control: the consumer refuses the audio-status callback */
    bool probe;
    bool sink_none;      /* control: the sink never consumes audio */
    unsigned throttle_k; /* control: sleep K x the measured retro_run time */
} session_args;

typedef struct session_facts {
    char image_sha256[GBL_SHA256_HEX_CAPACITY];
    uint32_t blocks_address;
    uint32_t blocks_size;
    uint32_t block_size;
    uint32_t bonusx_offset;
    uint32_t ret_menu;
    uint32_t ret_game;
    uint32_t stack_address;
    uint32_t stack_length;
    uint32_t start_mask;
} session_facts;

typedef struct session_sample {
    unsigned video_frame_ok;
    unsigned menu_ret_count;
    unsigned game_ret_count;
    unsigned blocks_total;
    unsigned blocks_bonusx_nonzero;
    char frame_sha256[GBL_SHA256_HEX_CAPACITY];
    uint64_t audio_offered;
    uint64_t audio_accepted;
} session_sample;

/*
 * The core writes one `Gamebloke telemetry` line per window and one session
 * line on unload. The consumer captures the session line so the report can
 * carry the core's own numbers; a literal `null` means the value is absent.
 */
typedef struct session_telemetry {
    unsigned window_lines;
    unsigned session_lines;
    uint64_t session_frames;
    uint64_t session_wall_ns;
    char audio_status[32];
    bool underrun_present;
    uint64_t underrun;
    bool occupancy_present;
    uint64_t occupancy;
} session_telemetry;

/*
 * Callback state. The Libretro callbacks carry no user pointer, so the
 * per-run observations live in one file-scope record.
 */
typedef struct session_state {
    unsigned current_run;
    uint16_t active_mask;
    /* Audio-buffer status: the core's callback, stored when the consumer
     * accepts the registration command. NULL when the consumer refuses it. */
    retro_audio_buffer_status_callback_t audio_status_callback;
    bool audio_refuse;
    session_telemetry telemetry;
    /* Video. frames_delivered counts every callback, NULL included. */
    uint64_t frames_delivered;
    uint64_t video_null_callbacks;
    uint64_t video_hash_duplicates;
    bool run_frame_seen;
    bool run_frame_shape_ok;
    char run_frame_sha256[GBL_SHA256_HEX_CAPACITY];
    char previous_frame_sha256[GBL_SHA256_HEX_CAPACITY];
    bool previous_frame_valid;
    /* Audio, per run and total. */
    uint64_t run_offered;
    uint64_t run_accepted;
    uint64_t offered_total;
    uint64_t backlog;
    bool sink_none;
    uint64_t consumed;
    uint64_t single_sample_calls;
    bool overrun_warning_seen;
    bool run_error_logged;
} session_state;

static session_state g_state;

static int session_usage(const char *name)
{
    fprintf(stderr, "libretro-session: arguments-invalid: %s\n", name);
    return 2;
}

static int session_refuse(const char *reason)
{
    fprintf(stderr, "libretro-session: %s\n", reason);
    return 1;
}

/* ---------------------------------------------------------------- parsing */

static bool session_decimal(const char *text, uint64_t maximum, uint64_t *out)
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

static bool session_hex(const char *text, uint32_t *out)
{
    uint32_t value = 0u;
    size_t index;
    if (text == NULL || text[0] != '0' || text[1] != 'x' || text[2] == '\0' ||
        strlen(text) > 10u) return false;
    for (index = 2u; text[index] != '\0'; ++index) {
        const char c = text[index];
        unsigned digit;
        if (c >= '0' && c <= '9') digit = (unsigned)(c - '0');
        else if (c >= 'a' && c <= 'f') digit = (unsigned)(c - 'a') + 10u;
        else return false;
        value = (value << 4) | digit;
    }
    *out = value;
    return true;
}

static bool session_lower_hex64(const char *text)
{
    size_t index;
    if (text == NULL || strlen(text) != 64u) return false;
    for (index = 0u; index < 64u; ++index) {
        const char c = text[index];
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    }
    return true;
}

static bool session_label_valid(const char *text)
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
static const char *session_parse(int argc, char **argv, session_args *args)
{
    static const char *const names[13] = {
        "--module", "--rom", "--facts", "--label", "--runs", "--press-run",
        "--hold-runs", "--probe", "--sink-accept", "--throttle-k", "--a-run",
        "--right-run", "--audio-status"
    };
    bool seen[13] = { false };
    int index = 1;
    unsigned n;
    uint64_t number = 0u;
    memset(args, 0, sizeof(*args));
    args->press_run = 5u;
    args->hold_runs = 3u;
    while (index < argc) {
        unsigned which = 13u;
        const char *value;
        for (n = 0u; n < 13u; ++n) {
            if (strcmp(argv[index], names[n]) == 0) which = n;
        }
        if (which == 13u) return "unknown";
        if (seen[which]) return names[which];
        seen[which] = true;
        if (which == 7u) {
            args->probe = true;
            ++index;
            continue;
        }
        if (index + 1 >= argc) return names[which];
        value = argv[index + 1];
        index += 2;
        switch (which) {
        case 0: if (value[0] == '\0') return names[which]; args->module = value; break;
        case 1: if (value[0] == '\0') return names[which]; args->rom = value; break;
        case 2: if (value[0] == '\0') return names[which]; args->facts = value; break;
        case 3:
            if (!session_label_valid(value)) return names[which];
            args->label = value;
            break;
        case 4:
            if (!session_decimal(value, SESSION_RUNS_MAX, &number) || number < 1u) {
                return names[which];
            }
            args->runs = (unsigned)number;
            break;
        case 5:
            if (!session_decimal(value, SESSION_RUNS_MAX, &number)) return names[which];
            args->press_run = (unsigned)number;
            break;
        case 6:
            if (!session_decimal(value, 8u, &number) || number < 1u) return names[which];
            args->hold_runs = (unsigned)number;
            break;
        case 8:
            if (strcmp(value, "all") == 0) {
                args->sink_none = false;
            } else if (strcmp(value, "none") == 0) {
                args->sink_none = true;
            } else {
                return names[which];
            }
            break;
        case 9:
            if (!session_decimal(value, 16u, &number)) return names[which];
            args->throttle_k = (unsigned)number;
            break;
        case 10:
            if (!session_decimal(value, SESSION_RUNS_MAX, &number)) return names[which];
            args->a_run = (unsigned)number;
            break;
        case 11:
            if (!session_decimal(value, SESSION_RUNS_MAX, &number)) return names[which];
            args->right_run = (unsigned)number;
            break;
        case 12:
            if (strcmp(value, "accept") == 0) {
                args->audio_refuse = false;
            } else if (strcmp(value, "refuse") == 0) {
                args->audio_refuse = true;
            } else {
                return names[which];
            }
            break;
        default:
            return names[which];
        }
    }
    if (!seen[0]) return names[0];
    if (!seen[1]) return names[1];
    if (!seen[2]) return names[2];
    if (!seen[3]) return names[3];
    if (!args->probe && !seen[4]) return names[4];
    if (args->probe && !seen[4]) args->runs = 0u;
    if (args->press_run > args->runs && args->runs != 0u) return names[5];
    if (args->a_run > args->runs && args->runs != 0u) return names[10];
    if (args->right_run > args->runs && args->runs != 0u) return names[11];
    return NULL;
}

static bool session_iwram_span(uint32_t address, uint32_t length)
{
    return address >= SESSION_IWRAM_BASE && address < SESSION_IWRAM_END &&
           length <= SESSION_IWRAM_END - address;
}

static bool session_rom_word(uint32_t address)
{
    return (address & 3u) == 0u && address >= SESSION_ROM_BASE &&
           address < SESSION_ROM_END;
}

static bool session_key_char(char c)
{
    return (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_';
}

static bool session_value_char(char c)
{
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
           (c >= '0' && c <= '9') || c == '_' || c == '.' || c == '-' ||
           c == '+';
}

typedef enum facts_key {
    FACT_IMAGE_SHA,
    FACT_BLOCKS_ADDRESS,
    FACT_BLOCKS_SIZE,
    FACT_BLOCK_SIZE,
    FACT_BONUSX_OFFSET,
    FACT_RET_MENU,
    FACT_RET_GAME,
    FACT_STACK_ADDRESS,
    FACT_STACK_LENGTH,
    FACT_START_MASK,
    FACT_COUNT
} facts_key;

static const char *const k_fact_names[FACT_COUNT] = {
    "image_sha256", "blocks_address", "blocks_size", "block_size",
    "bonusx_offset", "ret_menu", "ret_game", "stack_window_address",
    "stack_window_length", "start_mask"
};

/* Applies one required key; false on a malformed or out-of-range value. */
static bool session_fact_set(session_facts *facts, unsigned which,
                             const char *value)
{
    uint64_t number = 0u;
    switch ((facts_key)which) {
    case FACT_IMAGE_SHA:
        if (!session_lower_hex64(value)) return false;
        memcpy(facts->image_sha256, value, 64u);
        facts->image_sha256[64] = '\0';
        return true;
    case FACT_BLOCKS_ADDRESS: return session_hex(value, &facts->blocks_address);
    case FACT_BLOCKS_SIZE:
        if (!session_decimal(value, SESSION_BLOCKS_MAX, &number)) return false;
        facts->blocks_size = (uint32_t)number;
        return true;
    case FACT_BLOCK_SIZE:
        if (!session_decimal(value, 0x1000u, &number) || number < 1u) return false;
        facts->block_size = (uint32_t)number;
        return true;
    case FACT_BONUSX_OFFSET:
        if (!session_decimal(value, 0x1000u, &number)) return false;
        facts->bonusx_offset = (uint32_t)number;
        return true;
    case FACT_RET_MENU: return session_hex(value, &facts->ret_menu);
    case FACT_RET_GAME: return session_hex(value, &facts->ret_game);
    case FACT_STACK_ADDRESS: return session_hex(value, &facts->stack_address);
    case FACT_STACK_LENGTH:
        if (!session_decimal(value, SESSION_STACK_MAX, &number)) return false;
        facts->stack_length = (uint32_t)number;
        return true;
    case FACT_START_MASK:
        if (!session_decimal(value, 0x3FFu, &number)) return false;
        facts->start_mask = (uint32_t)number;
        return true;
    case FACT_COUNT: break;
    }
    return false;
}

static bool session_facts_load(const char *path, session_facts *facts)
{
    char text[SESSION_FACTS_MAX];
    bool seen[FACT_COUNT] = { false };
    size_t length;
    size_t cursor = 0u;
    unsigned n;
    FILE *file = fopen(path, "rb");
    memset(facts, 0, sizeof(*facts));
    if (file == NULL) return false;
    length = fread(text, 1u, sizeof(text) - 1u, file);
    if (ferror(file) != 0 || !feof(file)) {
        (void)fclose(file);
        return false;
    }
    (void)fclose(file);
    text[length] = '\0';
    if (strlen(text) != length) return false;
    while (cursor < length) {
        char line[256];
        size_t line_length = 0u;
        char *equals;
        size_t index;
        bool known = false;
        while (cursor < length && text[cursor] != '\n') {
            if (line_length + 1u >= sizeof(line)) return false;
            line[line_length++] = text[cursor++];
        }
        if (cursor < length) ++cursor;
        line[line_length] = '\0';
        if (line_length == 0u || line[0] == '#') continue;
        equals = strchr(line, '=');
        if (equals == NULL || equals == line || equals[1] == '\0') return false;
        *equals = '\0';
        for (index = 0u; line[index] != '\0'; ++index) {
            if (!session_key_char(line[index])) return false;
        }
        for (index = 0u; equals[1u + index] != '\0'; ++index) {
            if (!session_value_char(equals[1u + index])) return false;
        }
        for (n = 0u; n < (unsigned)FACT_COUNT; ++n) {
            if (strcmp(line, k_fact_names[n]) != 0) continue;
            known = true;
            if (seen[n] || !session_fact_set(facts, n, equals + 1)) return false;
            seen[n] = true;
        }
        /* Keys outside the required list are read and ignored. */
        (void)known;
    }
    for (n = 0u; n < (unsigned)FACT_COUNT; ++n) {
        if (!seen[n]) return false;
    }
    if (!session_iwram_span(facts->blocks_address, facts->blocks_size) ||
        facts->blocks_size == 0u || facts->blocks_size > SESSION_BLOCKS_MAX ||
        facts->blocks_size % facts->block_size != 0u) return false;
    if (facts->bonusx_offset > facts->block_size ||
        facts->block_size - facts->bonusx_offset < 2u) return false;
    if (!session_rom_word(facts->ret_menu) || !session_rom_word(facts->ret_game)) {
        return false;
    }
    if ((facts->stack_address & 3u) != 0u ||
        !session_iwram_span(facts->stack_address, facts->stack_length) ||
        facts->stack_length == 0u || (facts->stack_length & 3u) != 0u) {
        return false;
    }
    return facts->start_mask == SESSION_START_MASK;
}

/* ------------------------------------------------------------------- ROM */

static bool session_read_rom(const char *path, uint8_t **bytes_out,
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
        (uintmax_t)info.st_size < (uintmax_t)SESSION_ROM_MIN ||
        (uintmax_t)info.st_size > (uintmax_t)SESSION_ROM_MAX ||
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

/* -------------------------------------------------------------- callbacks */

/*
 * Video. frames_delivered counts every callback, NULL included. video_frame_ok
 * (computed per run in main) observes delivery of a non-NULL 240x160 frame
 * with pitch 960 and no ERROR log; it does NOT observe capture completeness,
 * because the adapter delivers stale pixels when capture is incomplete.
 */
static void RETRO_CALLCONV session_video(const void *data, unsigned width,
                                         unsigned height, size_t pitch)
{
    char digest[GBL_SHA256_HEX_CAPACITY];
    g_state.frames_delivered += 1u;
    if (data == NULL) {
        g_state.video_null_callbacks += 1u;
        return;
    }
    if (width != SESSION_WIDTH || height != SESSION_HEIGHT ||
        pitch != SESSION_PITCH) {
        g_state.run_frame_shape_ok = false;
        return;
    }
    if (!gbl_sha256_span((const uint8_t *)data, (size_t)SESSION_PITCH * SESSION_HEIGHT,
                         digest)) {
        g_state.run_frame_shape_ok = false;
        return;
    }
    if (g_state.previous_frame_valid &&
        strcmp(digest, g_state.previous_frame_sha256) == 0) {
        g_state.video_hash_duplicates += 1u;
    }
    memcpy(g_state.previous_frame_sha256, digest, sizeof(digest));
    memcpy(g_state.run_frame_sha256, digest, sizeof(digest));
    g_state.previous_frame_valid = true;
    g_state.run_frame_seen = true;
}

static void RETRO_CALLCONV session_audio_sample(int16_t left, int16_t right)
{
    (void)left;
    (void)right;
    g_state.single_sample_calls += 1u;
}

/*
 * The adapter offers its whole queue on every batch call, so a frame that was
 * not accepted is offered again next time. offered_total counts frames offered
 * for the first time (batch length minus the backlog carried from the previous
 * call), so queued_end = offered_total - consumed is the real queue backlog.
 * sink_accept "all" accepts everything (backlog stays 0); "none" is the
 * starved-sink control and accepts nothing.
 */
static size_t RETRO_CALLCONV session_audio_batch(const int16_t *data,
                                                 size_t frames)
{
    const uint64_t offered = (uint64_t)frames;
    const uint64_t fresh = offered > g_state.backlog ? offered - g_state.backlog : 0u;
    const uint64_t accepted = g_state.sink_none ? 0u : offered;
    (void)data;
    g_state.run_offered += offered;
    g_state.run_accepted += accepted;
    g_state.offered_total += fresh;
    g_state.consumed += accepted;
    g_state.backlog = offered - accepted;
    return (size_t)accepted;
}

static void RETRO_CALLCONV session_input_poll(void) {}

static int16_t RETRO_CALLCONV session_input_state(unsigned port, unsigned device,
                                                  unsigned index, unsigned id)
{
    uint16_t bit;
    if (port != 0u || device != RETRO_DEVICE_JOYPAD || index != 0u) return 0;
    switch (id) {
    case RETRO_DEVICE_ID_JOYPAD_A: bit = SESSION_A_MASK; break;
    case RETRO_DEVICE_ID_JOYPAD_B: bit = 2u; break;
    case RETRO_DEVICE_ID_JOYPAD_SELECT: bit = 4u; break;
    case RETRO_DEVICE_ID_JOYPAD_START: bit = SESSION_START_MASK; break;
    case RETRO_DEVICE_ID_JOYPAD_RIGHT: bit = SESSION_RIGHT_MASK; break;
    case RETRO_DEVICE_ID_JOYPAD_LEFT: bit = 32u; break;
    case RETRO_DEVICE_ID_JOYPAD_UP: bit = 64u; break;
    case RETRO_DEVICE_ID_JOYPAD_DOWN: bit = 128u; break;
    case RETRO_DEVICE_ID_JOYPAD_R: bit = 256u; break;
    case RETRO_DEVICE_ID_JOYPAD_L: bit = 512u; break;
    default: return 0;
    }
    return (g_state.active_mask & bit) != 0u ? 1 : 0;
}

/* Finds the value text of ` key=` inside one telemetry line. Every key after
 * the prefix is preceded by a space, so the leading space avoids matching a
 * shorter key that ends with the same word. */
static const char *session_field(const char *line, const char *key)
{
    char needle[64];
    const int written = snprintf(needle, sizeof(needle), " %s=", key);
    const char *at;
    if (written < 0 || (size_t)written >= sizeof(needle)) return NULL;
    at = strstr(line, needle);
    if (at == NULL) return NULL;
    return at + (size_t)written;
}

static bool session_field_word(const char *line, const char *key, char *out,
                               size_t capacity)
{
    const char *value = session_field(line, key);
    size_t length = 0u;
    if (value == NULL || capacity == 0u) return false;
    while (value[length] != '\0' && !isspace((unsigned char)value[length]) &&
           length + 1u < capacity) {
        out[length] = value[length];
        ++length;
    }
    out[length] = '\0';
    return length > 0u;
}

static bool session_field_u64(const char *line, const char *key, uint64_t *out)
{
    char word[32];
    uint64_t value = 0u;
    if (!session_field_word(line, key, word, sizeof(word))) return false;
    if (!session_decimal(word, UINT64_MAX, &value)) return false;
    *out = value;
    return true;
}

/* Captures the core's own telemetry: count window lines and parse the one
 * session line. A literal `null` underrun or occupancy is recorded as absent,
 * never as a measured zero. */
static void session_telemetry_observe(const char *message)
{
    uint64_t value = 0u;
    char word[32];
    if (strncmp(message, "Gamebloke telemetry", 19) != 0) return;
    if (strstr(message, " kind=window") != NULL) {
        ++g_state.telemetry.window_lines;
        return;
    }
    if (strstr(message, " kind=session") == NULL) return;
    ++g_state.telemetry.session_lines;
    if (session_field_u64(message, "session_frames", &value)) {
        g_state.telemetry.session_frames = value;
    }
    if (session_field_u64(message, "session_wall_ns", &value)) {
        g_state.telemetry.session_wall_ns = value;
    }
    if (session_field_word(message, "audio_status", word, sizeof(word))) {
        (void)snprintf(g_state.telemetry.audio_status,
                       sizeof(g_state.telemetry.audio_status), "%s", word);
    }
    if (session_field_word(message, "audio_underrun_likely", word, sizeof(word)) &&
        strcmp(word, "null") != 0 &&
        session_decimal(word, UINT64_MAX, &value)) {
        g_state.telemetry.underrun_present = true;
        g_state.telemetry.underrun = value;
    }
    if (session_field_word(message, "audio_occupancy_min", word, sizeof(word)) &&
        strcmp(word, "null") != 0 &&
        session_decimal(word, UINT64_MAX, &value)) {
        g_state.telemetry.occupancy_present = true;
        g_state.telemetry.occupancy = value;
    }
}

static void RETRO_CALLCONV session_log(enum retro_log_level level,
                                       const char *format, ...)
    __attribute__((format(printf, 2, 3)));

static void RETRO_CALLCONV session_log(enum retro_log_level level,
                                       const char *format, ...)
{
    char message[1024];
    va_list arguments;
    va_start(arguments, format);
    (void)vsnprintf(message, sizeof(message), format, arguments);
    va_end(arguments);
    session_telemetry_observe(message);
    if (strstr(message, "audio queue full") != NULL) {
        g_state.overrun_warning_seen = true;
    }
    if (level == RETRO_LOG_ERROR) g_state.run_error_logged = true;
}

static bool RETRO_CALLCONV session_environment(unsigned command, void *data)
{
    switch (command) {
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
        return data != NULL &&
               *(const enum retro_pixel_format *)data == RETRO_PIXEL_FORMAT_XRGB8888;
    case RETRO_ENVIRONMENT_GET_CAN_DUPE:
        if (data == NULL) return false;
        *(bool *)data = true;
        return true;
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
        if (data == NULL) return false;
        ((struct retro_log_callback *)data)->log = session_log;
        return true;
    case RETRO_ENVIRONMENT_SET_AUDIO_BUFFER_STATUS_CALLBACK:
        /* Refuse mode leaves the callback unset, so the core must report the
         * status as unavailable rather than as a measured zero. */
        if (g_state.audio_refuse) return false;
        if (data != NULL) {
            g_state.audio_status_callback =
                ((const struct retro_audio_buffer_status_callback *)data)->callback;
        }
        return true;
    case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS:
        return true;
    default:
        return false;
    }
}

/* ------------------------------------------------------------- dlopen ABI */

static bool session_load_symbol(void *library, const char *name, void *function,
                                size_t function_size)
{
    void *symbol = dlsym(library, name);
    if (symbol == NULL || function_size != sizeof(symbol)) return false;
    memcpy(function, &symbol, function_size);
    return true;
}

#define LOAD(api, library, member, symbol) \
    session_load_symbol((library), (symbol), &(api)->member, sizeof((api)->member))

static bool session_load_api(void *library, core_api *api)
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
    okay = LOAD(api, library, get_memory_data, "retro_get_memory_data") && okay;
    okay = LOAD(api, library, get_memory_size, "retro_get_memory_size") && okay;
    return okay;
}

static const char *session_basename(const char *path)
{
    const char *slash = strrchr(path, '/');
    return slash == NULL ? path : slash + 1;
}

/* ------------------------------------------------------- schedule/report */

typedef struct session_report {
    char core_version[64];
    session_sample samples[SESSION_RUNS_MAX];
    unsigned overrun_runs;
    unsigned underrun_runs;
    uint64_t wall_ns;
    uint64_t core_run_ns;
} session_report;

static uint64_t session_now_ns(void)
{
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) return 0u;
    return (uint64_t)now.tv_sec * UINT64_C(1000000000) + (uint64_t)now.tv_nsec;
}

static unsigned session_count_word(const uint8_t *window, uint32_t length,
                                   uint32_t expected)
{
    unsigned count = 0u;
    uint32_t offset;
    for (offset = 0u; offset + 4u <= length; offset += 4u) {
        const uint32_t word = (uint32_t)window[offset] |
                              ((uint32_t)window[offset + 1u] << 8) |
                              ((uint32_t)window[offset + 2u] << 16) |
                              ((uint32_t)window[offset + 3u] << 24);
        if (word == expected) ++count;
    }
    return count;
}

/* Only SYSTEM_RAM is exported: every other memory id is NULL/0. */
static bool session_other_memory_absent(const core_api *api)
{
    static const unsigned ids[] = {RETRO_MEMORY_SAVE_RAM, RETRO_MEMORY_RTC,
                                   RETRO_MEMORY_VIDEO_RAM, 4u, 5u, 6u, 7u, 0xFFFFu};
    size_t i;
    for (i = 0; i < sizeof(ids) / sizeof(ids[0]); i++) {
        if (api->get_memory_data(ids[i]) != NULL || api->get_memory_size(ids[i]) != 0u) {
            return false;
        }
    }
    return true;
}

/* Samples the IWRAM window the facts name; every span is range-checked. */
static bool session_sample_iwram(const core_api *api, const session_facts *facts,
                                 session_sample *sample)
{
    /* Re-fetched after every run: never cached across load or reset. */
    const uint8_t *ram = (const uint8_t *)api->get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
    const size_t size = api->get_memory_size(RETRO_MEMORY_SYSTEM_RAM);
    const uint32_t blocks_offset = facts->blocks_address - SESSION_IWRAM_BASE;
    const uint32_t stack_offset = facts->stack_address - SESSION_IWRAM_BASE;
    uint32_t block;
    if (ram == NULL || size != SESSION_IWRAM_SIZE) return false;
    if (blocks_offset > SESSION_IWRAM_SIZE ||
        facts->blocks_size > SESSION_IWRAM_SIZE - blocks_offset ||
        stack_offset > SESSION_IWRAM_SIZE ||
        facts->stack_length > SESSION_IWRAM_SIZE - stack_offset) return false;
    sample->menu_ret_count = session_count_word(ram + stack_offset,
                                                facts->stack_length, facts->ret_menu);
    sample->game_ret_count = session_count_word(ram + stack_offset,
                                                facts->stack_length, facts->ret_game);
    sample->blocks_total = facts->blocks_size / facts->block_size;
    sample->blocks_bonusx_nonzero = 0u;
    for (block = 0u; block < sample->blocks_total; ++block) {
        const uint8_t *word = ram + blocks_offset +
                              (size_t)block * facts->block_size + facts->bonusx_offset;
        if ((word[0] | word[1]) != 0u) ++sample->blocks_bonusx_nonzero;
    }
    return true;
}

/* Runs the schedule; returns NULL on success or a refusal reason. */
static const char *session_run_schedule(const core_api *api,
                                        const session_args *args,
                                        const session_facts *facts,
                                        session_report *report)
{
    unsigned run;
    uint64_t wall_start = 0u;
    uint64_t wall_end = 0u;
    uint64_t previous_offered = 0u;
    uint64_t previous_accepted = 0u;
    memset(report, 0, sizeof(*report));
    g_state.run_frame_shape_ok = true;
    for (run = 1u; run <= args->runs; ++run) {
        session_sample *sample = &report->samples[run - 1u];
        uint16_t mask = 0u;
        uint64_t before;
        uint64_t after;
        g_state.current_run = run;
        if (args->press_run != 0u && run >= args->press_run &&
            run < args->press_run + args->hold_runs) {
            mask |= SESSION_START_MASK;
        }
        if (args->a_run != 0u && run >= args->a_run &&
            run < args->a_run + SESSION_ACTION_HOLD_RUNS) {
            mask |= SESSION_A_MASK;
        }
        if (args->right_run != 0u && run >= args->right_run &&
            run < args->right_run + SESSION_ACTION_HOLD_RUNS) {
            mask |= SESSION_RIGHT_MASK;
        }
        g_state.active_mask = mask;
        g_state.run_offered = 0u;
        g_state.run_accepted = 0u;
        g_state.run_frame_seen = false;
        g_state.run_frame_shape_ok = true;
        g_state.run_error_logged = false;
        before = session_now_ns();
        if (run == 1u) wall_start = before;
        if (g_state.audio_status_callback != NULL) {
            /* The frontend calls this before retro_run. One run reports a
             * likely underrun at low occupancy so the core's session summary
             * has a measured underrun count to report. */
            const bool underrun = run == SESSION_UNDERRUN_RUN;
            g_state.audio_status_callback(true, underrun ? 10u : 100u, underrun);
        }
        api->run();
        after = session_now_ns();
        report->core_run_ns += after - before;
        wall_end = after;
        if (args->throttle_k != 0u) {
            /* Control only: proportional sleep, counted in wall time and never
             * in core_run_ns. The passing run (K = 0) never sleeps. */
            uint64_t pause = (after - before) * (uint64_t)args->throttle_k;
            struct timespec request;
            if (pause > UINT64_C(10000000000)) pause = UINT64_C(10000000000);
            request.tv_sec = (time_t)(pause / UINT64_C(1000000000));
            request.tv_nsec = (long)(pause % UINT64_C(1000000000));
            while (nanosleep(&request, &request) != 0 && errno == EINTR) {
            }
            wall_end = session_now_ns();
        }
        if (!session_sample_iwram(api, facts, sample)) return "run-failed";
        /*
         * Delivery of a frame, not capture completeness: the adapter delivers
         * stale pixels when capture is incomplete, and the PPU state itself is
         * not readable through Libretro.
         */
        sample->video_frame_ok = (g_state.run_frame_seen &&
                                  g_state.run_frame_shape_ok &&
                                  !g_state.run_error_logged) ? 1u : 0u;
        memcpy(sample->frame_sha256, g_state.run_frame_sha256,
               sizeof(sample->frame_sha256));
        sample->audio_offered = g_state.run_offered;
        sample->audio_accepted = g_state.run_accepted;
        /* Consumer-defined lower bounds. */
        if (g_state.run_offered == SESSION_QUEUE_FRAMES) ++report->overrun_runs;
        if (run >= 2u && previous_accepted == previous_offered &&
            g_state.run_offered < SESSION_NOMINAL_FRAMES) {
            ++report->underrun_runs;
        }
        previous_offered = g_state.run_offered;
        previous_accepted = g_state.run_accepted;
    }
    report->wall_ns = wall_end - wall_start;
    if (g_state.frames_delivered == 0u) return "run-failed";
    return NULL;
}

static void session_json_string(const char *text)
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

/*
 * frames_delivered counts every video callback (NULL included);
 * video_null_callbacks counts the core's NULL (dupe) callbacks;
 * video_hash_duplicates counts consecutive non-NULL frames with equal SHA-256
 * (expected during the static menu: reported, never gated). produced_derived
 * is guest_cycles_derived / 512 (integer division), computed from the frame
 * count alone and never from the audio counters. overrun_runs and
 * underrun_runs are consumer-defined lower bounds.
 */
static void session_print_report(const session_args *args,
                                 const session_report *report, const char *module,
                                 const char *rom_sha, size_t rom_length)
{
    const uint64_t frames = g_state.frames_delivered;
    const uint64_t cycles = SESSION_FIRST_RUN_CYCLES +
                            (frames - 1u) * SESSION_FRAME_CYCLES;
    const uint64_t wall = report->wall_ns == 0u ? 1u : report->wall_ns;
    uint64_t duty = report->core_run_ns * UINT64_C(1000) / wall;
    const double guest_ns = (double)cycles * 1e9 / (double)SESSION_CPU_HZ;
    const uint64_t ratio_ppm = (uint64_t)(guest_ns / (double)wall * 1e6);
    unsigned run;
    if (duty > UINT64_C(1000)) duty = UINT64_C(1000);
    printf("{\"schema_version\":\"gamebloke.libretro-session/1\",\"label\":");
    session_json_string(args->label);
    printf(",\"build\":{\"core_version\":");
    session_json_string(report->core_version);
    printf(",\"module\":");
    session_json_string(module);
    printf("},\"fixture\":{\"image_sha256\":\"%s\",\"bytes\":%zu}", rom_sha, rom_length);
    printf(",\"profile\":{\"machine\":\"agb\",\"boot\":\"direct-start\","
           "\"bios\":\"none\"}");
    printf(",\"schedule\":{\"runs\":%u,\"press_run\":%u,\"hold_runs\":%u,"
           "\"mask\":%u,\"sink_accept\":\"%s\",\"throttle_k\":%u,"
           "\"a_run\":%u,\"right_run\":%u,\"action_hold_runs\":%u,"
           "\"audio_status\":\"%s\"}",
           args->runs, args->press_run, args->hold_runs, SESSION_START_MASK,
           args->sink_none ? "none" : "all", args->throttle_k,
           args->a_run, args->right_run, SESSION_ACTION_HOLD_RUNS,
           args->audio_refuse ? "refuse" : "accept");
    printf(",\"deterministic\":{\"frames_delivered\":%" PRIu64
           ",\"video_null_callbacks\":%" PRIu64
           ",\"video_hash_duplicates\":%" PRIu64
           ",\"guest_cycles_derived\":%" PRIu64,
           frames, g_state.video_null_callbacks, g_state.video_hash_duplicates, cycles);
    printf(",\"memory\":{\"system_ram_before_load\":0,\"system_ram_size\":%u,"
           "\"save_ram_size\":0}", SESSION_IWRAM_SIZE);
    printf(",\"audio\":{\"offered_total\":%" PRIu64 ",\"consumed\":%" PRIu64
           ",\"queued_end\":%" PRIu64 ",\"produced_derived\":%" PRIu64
           ",\"produced_is_derived\":true,\"overrun_runs\":%u,\"underrun_runs\":%u,"
           "\"overrun_warning_seen\":%s,\"single_sample_calls\":%" PRIu64 "}",
           g_state.offered_total, g_state.consumed,
           g_state.offered_total - g_state.consumed,
           cycles / SESSION_CYCLES_PER_AUDIO_FRAME, report->overrun_runs,
           report->underrun_runs, g_state.overrun_warning_seen ? "true" : "false",
           g_state.single_sample_calls);
    printf(",\"samples\":[");
    for (run = 1u; run <= args->runs; ++run) {
        const session_sample *sample = &report->samples[run - 1u];
        printf("%s{\"run\":%u,\"video_frame_ok\":%u,\"menu_ret_count\":%u,"
               "\"game_ret_count\":%u,\"blocks_total\":%u,"
               "\"blocks_bonusx_nonzero\":%u,\"frame_sha256\":\"%s\","
               "\"audio_offered\":%" PRIu64 ",\"audio_accepted\":%" PRIu64 "}",
               run == 1u ? "" : ",", run, sample->video_frame_ok,
               sample->menu_ret_count, sample->game_ret_count, sample->blocks_total,
               sample->blocks_bonusx_nonzero, sample->frame_sha256,
               sample->audio_offered, sample->audio_accepted);
    }
    printf("]},\"telemetry\":{\"window_lines\":%u,\"session_lines\":%u,"
           "\"session_frames\":%" PRIu64 ",\"session_wall_ns\":%" PRIu64
           ",\"audio_status\":",
           g_state.telemetry.window_lines, g_state.telemetry.session_lines,
           g_state.telemetry.session_frames, g_state.telemetry.session_wall_ns);
    session_json_string(g_state.telemetry.audio_status);
    printf(",\"audio_underrun_likely\":");
    if (g_state.telemetry.underrun_present) {
        printf("%" PRIu64, g_state.telemetry.underrun);
    } else {
        printf("null");
    }
    printf(",\"audio_occupancy_min\":");
    if (g_state.telemetry.occupancy_present) {
        printf("%" PRIu64, g_state.telemetry.occupancy);
    } else {
        printf("null");
    }
    printf("},\"observation\":{\"clock\":\"CLOCK_MONOTONIC\",\"wall_ns\":%" PRIu64
           ",\"core_run_ns\":%" PRIu64 ",\"core_duty_permille\":%" PRIu64
           ",\"ratio_ppm\":%" PRIu64 "}}\n",
           report->wall_ns, report->core_run_ns, duty, ratio_ppm);
    fprintf(stderr, "libretro-session: label=%s runs=%u frames=%" PRIu64
                    " ratio_ppm=%" PRIu64 " core_duty_permille=%" PRIu64 "\n",
            args->label, args->runs, frames, ratio_ppm, duty);
}

/* ------------------------------------------------------------------- main */

int main(int argc, char **argv)
{
    session_args args;
    session_facts facts;
    core_api api;
    struct retro_system_info info;
    struct retro_game_info game;
    char rom_sha[GBL_SHA256_HEX_CAPACITY];
    uint8_t *rom = NULL;
    size_t rom_length = 0u;
    int refusal = 0;
    void *library;
    const char *bad;
    const char *failure = NULL;
    size_t before_load_size;
    const void *before_load_data;
    size_t system_ram_size;
    const void *system_ram;
    session_report report;

    if (argc < 2) return session_usage("usage");
    bad = session_parse(argc, argv, &args);
    if (bad != NULL) return session_usage(bad);
    g_state.sink_none = args.sink_none;
    g_state.audio_refuse = args.audio_refuse;
    if (!session_facts_load(args.facts, &facts)) return session_refuse("facts-invalid");
    if (!session_read_rom(args.rom, &rom, &rom_length, &refusal)) {
        return session_refuse(refusal == 1 ? "rom-open-refused" : "rom-shape-refused");
    }
    if (!gbl_sha256_span(rom, rom_length, rom_sha) ||
        strcmp(rom_sha, facts.image_sha256) != 0) {
        free(rom);
        return session_refuse("image-sha-mismatch");
    }

    library = dlopen(args.module, RTLD_NOW | RTLD_LOCAL);
    if (library == NULL) {
        free(rom);
        return session_refuse("module-open-refused");
    }
    if (!session_load_api(library, &api)) {
        (void)dlclose(library);
        free(rom);
        return session_refuse("abi-symbol-missing");
    }
    if (api.api_version() != RETRO_API_VERSION) {
        (void)dlclose(library);
        free(rom);
        return session_refuse("abi-symbol-missing");
    }
    memset(&info, 0, sizeof(info));
    api.get_system_info(&info);

    api.set_environment(session_environment);
    api.set_video_refresh(session_video);
    api.set_audio_sample(session_audio_sample);
    api.set_audio_sample_batch(session_audio_batch);
    api.set_input_poll(session_input_poll);
    api.set_input_state(session_input_state);
    api.init();

    before_load_data = api.get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
    before_load_size = api.get_memory_size(RETRO_MEMORY_SYSTEM_RAM);
    if (before_load_data != NULL || before_load_size != 0u) {
        api.deinit();
        (void)dlclose(library);
        free(rom);
        return session_refuse("system-ram-unexpected");
    }

    memset(&game, 0, sizeof(game));
    game.data = rom;
    game.size = rom_length;
    if (!api.load_game(&game)) {
        api.deinit();
        (void)dlclose(library);
        free(rom);
        return session_refuse("load-refused");
    }

    /* The pointer is re-fetched after every run and never cached over a load. */
    system_ram = api.get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
    system_ram_size = api.get_memory_size(RETRO_MEMORY_SYSTEM_RAM);
    if (system_ram == NULL || system_ram_size != SESSION_IWRAM_SIZE ||
        !session_other_memory_absent(&api)) {
        failure = "system-ram-unexpected";
    }

    if (failure == NULL && args.probe) {
        fprintf(stderr, "libretro-session: probe-ok system_ram_before_load=0 "
                        "system_ram_size=32768 save_ram_size=0\n");
    } else if (failure == NULL) {
        failure = session_run_schedule(&api, &args, &facts, &report);
        if (failure == NULL) {
            snprintf(report.core_version, sizeof(report.core_version), "%s",
                     info.library_version != NULL ? info.library_version : "");
        }
    }
    api.unload_game();
    if (failure == NULL && (api.get_memory_data(RETRO_MEMORY_SYSTEM_RAM) != NULL ||
                            api.get_memory_size(RETRO_MEMORY_SYSTEM_RAM) != 0u)) {
        failure = "system-ram-unexpected";
    }
    api.deinit();
    (void)dlclose(library);
    free(rom);
    if (failure != NULL) return session_refuse(failure);
    if (!args.probe) {
        session_print_report(&args, &report, session_basename(args.module), rom_sha,
                             rom_length);
    }
    return 0;
}
