#define _DEFAULT_SOURCE
#define _DARWIN_C_SOURCE
#define _POSIX_C_SOURCE 200809L

/*
 * Headless Libretro session consumer for the Phase 60 audio characterization.
 *
 * It dlopens the built gamebloke_libretro module, admits only the pinned owned
 * fixture by SHA-256 before the core sees any byte, installs the audio batch
 * callback that counts offered and accepted frames, and runs a bounded
 * schedule. Around each retro_run it reads CLOCK_MONOTONIC; --throttle-k adds
 * a slow-motion sleep of K times the measured core time that is counted only
 * in wall time.
 *
 * The consumer includes no gamebloke header, so every machine constant it
 * needs is defined locally below. It prints one JSON line and makes no
 * audio-quality, real-time, presentation, speed-verdict, or threshold claim.
 */

#include "libretro.h"
#include "sha256.h"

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

#define P60_SCHEMA "gamebloke.phase60-session/1"
#define P60_ROM_MAX ((size_t)UINT32_C(0x02000000))
#define P60_ROM_MIN ((size_t)UINT32_C(0xC0))
#define P60_WIDTH 240u
#define P60_HEIGHT 160u
#define P60_PITCH 960u
#define P60_FRAME_CYCLES UINT64_C(280896)
#define P60_FIRST_RUN_CYCLES UINT64_C(197120)
#define P60_CPU_HZ UINT64_C(16777216)
#define P60_QUEUE_FRAMES UINT64_C(8192)
#define P60_CYCLES_PER_AUDIO_FRAME UINT64_C(512)
#define P60_RUNS_MAX 64u
#define P60_THROTTLE_MAX 16u
#define P60_SLEEP_MAX_NS UINT64_C(10000000000)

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

typedef struct p60_args {
    const char *module;
    const char *rom;
    const char *expect_sha;
    const char *label;
    unsigned runs;
    bool sink_none;
    unsigned throttle_k;
} p60_args;

typedef struct p60_sample {
    char frame_sha256[GBL_SHA256_HEX_CAPACITY];
    uint64_t audio_offered;
    uint64_t audio_accepted;
    uint64_t wall_ns;
    uint64_t core_ns;
} p60_sample;

typedef struct p60_report {
    char core_version[64];
    p60_sample samples[P60_RUNS_MAX];
    uint64_t wall_ns;
    uint64_t core_run_ns;
} p60_report;

/*
 * Callback state. Libretro callbacks carry no user pointer, so the per-run
 * observations live in one file-scope record.
 */
typedef struct p60_state {
    uint64_t frames_delivered;
    uint64_t offered_total;
    uint64_t consumed;
    uint64_t backlog;
    uint64_t run_offered;
    uint64_t run_accepted;
    uint64_t single_sample_calls;
    bool sink_none;
    bool overrun_warning_seen;
    bool run_frame_seen;
    char run_frame_sha256[GBL_SHA256_HEX_CAPACITY];
} p60_state;

static p60_state g_state;

static int p60_usage(const char *name)
{
    fprintf(stderr, "phase60-session: arguments-invalid: %s\n", name);
    return 2;
}

static int p60_refuse(const char *reason)
{
    fprintf(stderr, "phase60-session: %s\n", reason);
    return 1;
}

/* ---------------------------------------------------------------- parsing */

static bool p60_decimal(const char *text, uint64_t maximum, uint64_t *out)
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

static bool p60_lower_hex64(const char *text)
{
    size_t index;

    if (text == NULL || strlen(text) != 64u) return false;
    for (index = 0u; index < 64u; ++index) {
        const char c = text[index];

        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    }
    return true;
}

static bool p60_label_valid(const char *text)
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
static const char *p60_parse(int argc, char **argv, p60_args *args)
{
    static const char *const names[7] = {
        "--module", "--rom", "--expect-sha", "--label", "--runs",
        "--sink-accept", "--throttle-k"
    };
    bool seen[7] = { false };
    int index = 1;
    unsigned n;
    uint64_t number = 0u;

    memset(args, 0, sizeof(*args));
    args->label = "phase60";
    args->runs = 20u;
    while (index < argc) {
        unsigned which = 7u;
        const char *value;

        for (n = 0u; n < 7u; ++n) {
            if (strcmp(argv[index], names[n]) == 0) which = n;
        }
        if (which == 7u) return "unknown";
        if (seen[which]) return names[which];
        seen[which] = true;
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
            if (!p60_lower_hex64(value)) return names[which];
            args->expect_sha = value;
            break;
        case 3:
            if (!p60_label_valid(value)) return names[which];
            args->label = value;
            break;
        case 4:
            if (!p60_decimal(value, P60_RUNS_MAX, &number) || number < 1u) {
                return names[which];
            }
            args->runs = (unsigned)number;
            break;
        case 5:
            if (strcmp(value, "all") == 0) {
                args->sink_none = false;
            } else if (strcmp(value, "none") == 0) {
                args->sink_none = true;
            } else {
                return names[which];
            }
            break;
        default:
            if (!p60_decimal(value, P60_THROTTLE_MAX, &number)) {
                return names[which];
            }
            args->throttle_k = (unsigned)number;
            break;
        }
    }
    if (!seen[0]) return names[0];
    if (!seen[1]) return names[1];
    if (!seen[2]) return names[2];
    return NULL;
}

/* ------------------------------------------------------------------- ROM */

static bool p60_read_rom(const char *path, uint8_t **bytes_out,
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
        (uintmax_t)info.st_size < (uintmax_t)P60_ROM_MIN ||
        (uintmax_t)info.st_size > (uintmax_t)P60_ROM_MAX ||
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

static void RETRO_CALLCONV p60_video(const void *data, unsigned width,
                                     unsigned height, size_t pitch)
{
    g_state.frames_delivered += 1u;
    if (data == NULL) return;
    if (width != P60_WIDTH || height != P60_HEIGHT || pitch != P60_PITCH) {
        return;
    }
    if (!gbl_sha256_span((const uint8_t *)data,
                         (size_t)P60_PITCH * P60_HEIGHT,
                         g_state.run_frame_sha256)) {
        return;
    }
    g_state.run_frame_seen = true;
}

static void RETRO_CALLCONV p60_audio_sample(int16_t left, int16_t right)
{
    (void)left;
    (void)right;
    g_state.single_sample_calls += 1u;
}

/*
 * The adapter offers its whole queue on every batch call, so a frame that was
 * not accepted is offered again next time. offered_total counts frames offered
 * for the first time (batch length minus the backlog carried from the previous
 * call), so queued_end = offered_total - consumed is the queue backlog.
 * sink_accept "all" accepts everything (backlog stays 0); "none" is the
 * starved-sink control and accepts nothing.
 */
static size_t RETRO_CALLCONV p60_audio_batch(const int16_t *data, size_t frames)
{
    const uint64_t offered = (uint64_t)frames;
    const uint64_t fresh =
        offered > g_state.backlog ? offered - g_state.backlog : 0u;
    const uint64_t accepted = g_state.sink_none ? 0u : offered;

    (void)data;
    g_state.run_offered += offered;
    g_state.run_accepted += accepted;
    g_state.offered_total += fresh;
    g_state.consumed += accepted;
    g_state.backlog = offered - accepted;
    return (size_t)accepted;
}

static void RETRO_CALLCONV p60_input_poll(void) {}

static int16_t RETRO_CALLCONV p60_input_state(unsigned port, unsigned device,
                                              unsigned index, unsigned id)
{
    (void)port;
    (void)device;
    (void)index;
    (void)id;
    return 0;
}

static void RETRO_CALLCONV p60_log(enum retro_log_level level,
                                   const char *format, ...)
    __attribute__((format(printf, 2, 3)));

static void RETRO_CALLCONV p60_log(enum retro_log_level level,
                                   const char *format, ...)
{
    char message[256];
    va_list arguments;

    (void)level;
    va_start(arguments, format);
    (void)vsnprintf(message, sizeof(message), format, arguments);
    va_end(arguments);
    if (strstr(message, "audio queue full") != NULL) {
        g_state.overrun_warning_seen = true;
    }
}

static bool RETRO_CALLCONV p60_environment(unsigned command, void *data)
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
        ((struct retro_log_callback *)data)->log = p60_log;
        return true;
    case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS:
        return true;
    default:
        return false;
    }
}

/* ------------------------------------------------------------- dlopen ABI */

static bool p60_load_symbol(void *library, const char *name, void *function,
                            size_t function_size)
{
    void *symbol = dlsym(library, name);

    if (symbol == NULL || function_size != sizeof(symbol)) return false;
    memcpy(function, &symbol, function_size);
    return true;
}

#define LOAD(api, library, member, symbol) \
    p60_load_symbol((library), (symbol), &(api)->member, sizeof((api)->member))

static bool p60_load_api(void *library, core_api *api)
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
    okay = LOAD(api, library, load_game, "retro_load_game") && okay;
    okay = LOAD(api, library, unload_game, "retro_unload_game") && okay;
    okay = LOAD(api, library, run, "retro_run") && okay;
    okay = LOAD(api, library, get_memory_data, "retro_get_memory_data") && okay;
    okay = LOAD(api, library, get_memory_size, "retro_get_memory_size") && okay;
    return okay;
}

/* ------------------------------------------------------- schedule/report */

static uint64_t p60_now_ns(void)
{
    struct timespec now;

    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) return 0u;
    return (uint64_t)now.tv_sec * UINT64_C(1000000000) +
           (uint64_t)now.tv_nsec;
}

/* Runs the schedule; returns NULL on success or a refusal reason. */
static const char *p60_run_schedule(const core_api *api, const p60_args *args,
                                    p60_report *report)
{
    unsigned run;
    uint64_t wall_start = 0u;
    uint64_t wall_end = 0u;

    memset(report, 0, sizeof(*report));
    for (run = 1u; run <= args->runs; ++run) {
        p60_sample *sample = &report->samples[run - 1u];
        uint64_t before;
        uint64_t after;

        g_state.run_offered = 0u;
        g_state.run_accepted = 0u;
        g_state.run_frame_seen = false;
        memset(g_state.run_frame_sha256, 0, sizeof(g_state.run_frame_sha256));
        before = p60_now_ns();
        if (run == 1u) wall_start = before;
        api->run();
        after = p60_now_ns();
        report->core_run_ns += after - before;
        wall_end = after;
        if (args->throttle_k != 0u) {
            /* Control only: proportional sleep, counted in wall time and never
             * in core_run_ns. The normal configuration (K = 0) never sleeps. */
            uint64_t pause = (after - before) * (uint64_t)args->throttle_k;
            struct timespec request;

            if (pause > P60_SLEEP_MAX_NS) pause = P60_SLEEP_MAX_NS;
            request.tv_sec = (time_t)(pause / UINT64_C(1000000000));
            request.tv_nsec = (long)(pause % UINT64_C(1000000000));
            while (nanosleep(&request, &request) != 0 && errno == EINTR) {
            }
            wall_end = p60_now_ns();
        }
        sample->audio_offered = g_state.run_offered;
        sample->audio_accepted = g_state.run_accepted;
        sample->core_ns = after - before;
        sample->wall_ns = wall_end - before;
        if (g_state.run_frame_seen) {
            memcpy(sample->frame_sha256, g_state.run_frame_sha256,
                   sizeof(sample->frame_sha256));
        }
    }
    report->wall_ns = wall_end - wall_start;
    if (g_state.frames_delivered == 0u) return "missing-frame";
    if (report->wall_ns == 0u) return "clock-failed";
    return NULL;
}

static void p60_json_string(const char *text)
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

static void p60_print_report(const p60_args *args, const p60_report *report,
                             const char *rom_sha, size_t rom_length)
{
    const uint64_t frames = g_state.frames_delivered;
    const uint64_t cycles = P60_FIRST_RUN_CYCLES +
                            (uint64_t)(args->runs - 1u) * P60_FRAME_CYCLES;
    const uint64_t wall = report->wall_ns;
    uint64_t duty = report->core_run_ns * UINT64_C(1000) / wall;
    const double guest_ns = (double)cycles * 1e9 / (double)P60_CPU_HZ;
    const uint64_t ratio_ppm = (uint64_t)(guest_ns / (double)wall * 1e6);
    uint64_t overrun_runs = 0u;
    uint64_t queued_end = g_state.offered_total - g_state.consumed;
    unsigned run;

    if (duty > UINT64_C(1000)) duty = UINT64_C(1000);
    for (run = 1u; run <= args->runs; ++run) {
        if (report->samples[run - 1u].audio_offered == P60_QUEUE_FRAMES) {
            overrun_runs += 1u;
        }
    }
    printf("{\"schema\":\"%s\",\"label\":", P60_SCHEMA);
    p60_json_string(args->label);
    printf(",\"build\":{\"core_version\":");
    p60_json_string(report->core_version);
    printf("},\"fixture\":{\"image_sha256\":\"%s\",\"bytes\":%zu}", rom_sha,
           rom_length);
    printf(",\"profile\":{\"machine\":\"agb\",\"boot\":\"direct-start\","
           "\"bios\":\"none\"}");
    printf(",\"schedule\":{\"runs\":%u,\"sink_accept\":\"%s\","
           "\"throttle_k\":%u}",
           args->runs, args->sink_none ? "none" : "all", args->throttle_k);
    printf(",\"deterministic\":{\"frames_delivered\":%" PRIu64
           ",\"guest_cycles_derived\":%" PRIu64 "}",
           frames, cycles);
    printf(",\"audio\":{\"produced_derived\":%" PRIu64
           ",\"offered_total\":%" PRIu64 ",\"consumed\":%" PRIu64
           ",\"queued_end\":%" PRIu64 ",\"overrun_runs\":%" PRIu64
           ",\"overrun_warning_seen\":%s,\"single_sample_calls\":%" PRIu64 "}",
           cycles / P60_CYCLES_PER_AUDIO_FRAME, g_state.offered_total,
           g_state.consumed, queued_end, overrun_runs,
           g_state.overrun_warning_seen ? "true" : "false",
           g_state.single_sample_calls);
    printf(",\"observation\":{\"clock\":\"CLOCK_MONOTONIC\",\"wall_ns\":%" PRIu64
           ",\"core_run_ns\":%" PRIu64 ",\"core_duty_permille\":%" PRIu64
           ",\"ratio_ppm\":%" PRIu64 "}",
           report->wall_ns, report->core_run_ns, duty, ratio_ppm);
    printf(",\"samples\":[");
    for (run = 1u; run <= args->runs; ++run) {
        const p60_sample *sample = &report->samples[run - 1u];

        printf("%s{\"run\":%u,\"frame_sha256\":\"%s\",\"audio_offered\":%" PRIu64
               ",\"audio_accepted\":%" PRIu64 ",\"wall_ns\":%" PRIu64
               ",\"core_ns\":%" PRIu64 "}",
               run == 1u ? "" : ",", run, sample->frame_sha256,
               sample->audio_offered, sample->audio_accepted, sample->wall_ns,
               sample->core_ns);
    }
    printf("]}\n");
    fprintf(stderr,
            "phase60-session: label=%s runs=%u frames=%" PRIu64
            " ratio_ppm=%" PRIu64 " core_duty_permille=%" PRIu64
            " offered=%" PRIu64 " consumed=%" PRIu64 "\n",
            args->label, args->runs, frames, ratio_ppm, duty,
            g_state.offered_total, g_state.consumed);
}

/* ------------------------------------------------------------------- main */

int main(int argc, char **argv)
{
    p60_args args;
    core_api api;
    p60_report report;
    struct retro_system_info info;
    struct retro_game_info game;
    char rom_sha[GBL_SHA256_HEX_CAPACITY];
    uint8_t *rom = NULL;
    size_t rom_length = 0u;
    int refusal = 0;
    void *library;
    const char *bad;
    const char *failure = NULL;

    if (argc < 2) return p60_usage("usage");
    bad = p60_parse(argc, argv, &args);
    if (bad != NULL) return p60_usage(bad);
    memset(&g_state, 0, sizeof(g_state));
    g_state.sink_none = args.sink_none;
    memset(&report, 0, sizeof(report));

    if (!p60_read_rom(args.rom, &rom, &rom_length, &refusal)) {
        return p60_refuse(refusal == 1 ? "rom-open-refused"
                                       : "rom-shape-refused");
    }
    if (!gbl_sha256_span(rom, rom_length, rom_sha) ||
        strcmp(rom_sha, args.expect_sha) != 0) {
        free(rom);
        return p60_refuse("image-sha-mismatch");
    }

    library = dlopen(args.module, RTLD_NOW | RTLD_LOCAL);
    if (library == NULL) {
        free(rom);
        return p60_refuse("module-open-refused");
    }
    if (!p60_load_api(library, &api) ||
        api.api_version() != RETRO_API_VERSION) {
        (void)dlclose(library);
        free(rom);
        return p60_refuse("abi-symbol-missing");
    }
    memset(&info, 0, sizeof(info));
    api.get_system_info(&info);
    /* Copy before dlclose: the module owns the returned string storage. */
    snprintf(report.core_version, sizeof(report.core_version), "%s",
             info.library_version != NULL ? info.library_version : "");

    api.set_environment(p60_environment);
    api.set_video_refresh(p60_video);
    api.set_audio_sample(p60_audio_sample);
    api.set_audio_sample_batch(p60_audio_batch);
    api.set_input_poll(p60_input_poll);
    api.set_input_state(p60_input_state);
    api.init();

    memset(&game, 0, sizeof(game));
    game.data = rom;
    game.size = rom_length;
    if (!api.load_game(&game)) {
        api.deinit();
        (void)dlclose(library);
        free(rom);
        return p60_refuse("load-refused");
    }

    failure = p60_run_schedule(&api, &args, &report);
    api.unload_game();
    api.deinit();
    (void)dlclose(library);
    free(rom);
    if (failure != NULL) return p60_refuse(failure);
    p60_print_report(&args, &report, rom_sha, rom_length);
    return 0;
}
