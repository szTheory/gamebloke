#if defined(__APPLE__) && !defined(_DARWIN_C_SOURCE)
#define _DARWIN_C_SOURCE 1
#endif
#define _POSIX_C_SOURCE 200809L

#include "gamebloke/gamebloke.h"
#include "audio_internal.h"
#include "libretro.h"
#include "sha256.h"

#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define PHASE35_ROM_MAX ((size_t)UINT32_C(0x02000000))
#define PHASE35_AUDIO_MAX ((size_t)UINT32_C(0x00100000))
#define PHASE35_NEUTRAL_MASK UINT16_C(0)
#define PHASE35_RIGHT_MASK UINT16_C(16)
#define PHASE35_START_DEADLINE UINT64_C(197120)
#define PHASE35_SLACK_MAX UINT64_C(512)
#define PHASE35_WARMUP_FRAMES 24u
#define PHASE35_MEASURED_FRAMES 120u
#define PHASE35_FIXTURE_SHA \
    "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48"

typedef enum phase35_mode {
    PHASE35_MODE_CORE = 0,
    PHASE35_MODE_CORE_PCM,
    PHASE35_MODE_RETRO_MIN,
    PHASE35_MODE_RETRO_VIDEO_HASH,
    PHASE35_MODE_RETRO_AUDIO
} phase35_mode;

typedef enum phase35_scenario {
    PHASE35_SCENARIO_NEUTRAL = 0,
    PHASE35_SCENARIO_RIGHT,
    PHASE35_SCENARIO_NO_RIGHT,
    PHASE35_SCENARIO_SHORT_WORK
} phase35_scenario;

typedef struct phase35_observation {
    unsigned operation;
    uint64_t cycle;
    uint16_t pressed_mask;
    uint16_t keyinput;
} phase35_observation;

typedef struct phase35_output {
    size_t video_calls;
    size_t video_frames;
    size_t audio_calls;
    size_t audio_frames;
    size_t audio_bytes;
    uint8_t *audio;
    char callback_video_sha[GBL_SHA256_HEX_CAPACITY];
    bool callback_video_valid;
    bool callback_video_nonblack;
    bool callback_error;
    bool audio_overflow;
    unsigned input_operation;
    uint16_t active_input;
} phase35_output;

static phase35_output phase35_retro_context;
static phase35_mode phase35_current_mode;

extern gbl_machine *gbl_phase35_retro_machine(void);
extern bool gbl_phase35_retro_stopped(void);

static void phase35_fail(const char *message)
{
    fprintf(stderr, "phase35: %s\n", message);
}

static bool phase35_monotonic(uint64_t *nanoseconds)
{
    struct timespec value;
    if (clock_gettime(CLOCK_MONOTONIC, &value) != 0 || value.tv_sec < 0 ||
        value.tv_nsec < 0 || value.tv_nsec >= 1000000000L) {
        return false;
    }
    *nanoseconds = (uint64_t)value.tv_sec * UINT64_C(1000000000) +
                   (uint64_t)value.tv_nsec;
    return true;
}

static bool phase35_read_rom(const char *path, uint8_t **bytes_out,
                             size_t *length_out, char digest_out[65])
{
    struct stat info;
    uint8_t *bytes;
    size_t length;
    size_t offset = 0u;
    int fd;

    if (path == NULL || bytes_out == NULL || length_out == NULL ||
        digest_out == NULL ||
        strcmp(strrchr(path, '/') == NULL ? path : strrchr(path, '/') + 1,
               "rkanoid-fast-smoke.bin") != 0) {
        phase35_fail("fixture-path-refused");
        return false;
    }
    fd = open(path, O_RDONLY | O_NONBLOCK | O_NOFOLLOW);
    if (fd < 0) {
        phase35_fail("fixture-open-refused");
        return false;
    }
    if (fstat(fd, &info) != 0 || !S_ISREG(info.st_mode) || info.st_size < 0 ||
        (uintmax_t)info.st_size < UINTMAX_C(0xC0) ||
        (uintmax_t)info.st_size > (uintmax_t)PHASE35_ROM_MAX ||
        (info.st_size & 1) != 0) {
        (void)close(fd);
        phase35_fail("fixture-file-shape-refused");
        return false;
    }
    length = (size_t)info.st_size;
    bytes = malloc(length);
    if (bytes == NULL) {
        (void)close(fd);
        phase35_fail("fixture-allocation-failed");
        return false;
    }
    while (offset < length) {
        const ssize_t count = read(fd, bytes + offset, length - offset);
        if (count <= 0) {
            free(bytes);
            (void)close(fd);
            phase35_fail("fixture-read-failed");
            return false;
        }
        offset += (size_t)count;
    }
    if (close(fd) != 0 ||
        !gbl_sha256_span(bytes, length, digest_out) ||
        strcmp(digest_out, PHASE35_FIXTURE_SHA) != 0) {
        free(bytes);
        phase35_fail("fixture-digest-refused");
        return false;
    }
    *bytes_out = bytes;
    *length_out = length;
    return true;
}

static bool phase35_mode_parse(const char *value, phase35_mode *mode)
{
    if (strcmp(value, "core") == 0) *mode = PHASE35_MODE_CORE;
    else if (strcmp(value, "core-pcm") == 0) *mode = PHASE35_MODE_CORE_PCM;
    else if (strcmp(value, "retro-min") == 0) *mode = PHASE35_MODE_RETRO_MIN;
    else if (strcmp(value, "retro-video-hash") == 0)
        *mode = PHASE35_MODE_RETRO_VIDEO_HASH;
    else if (strcmp(value, "retro-audio") == 0)
        *mode = PHASE35_MODE_RETRO_AUDIO;
    else return false;
    return true;
}

static const char *phase35_mode_name(phase35_mode mode)
{
    switch (mode) {
    case PHASE35_MODE_CORE: return "core";
    case PHASE35_MODE_CORE_PCM: return "core-pcm";
    case PHASE35_MODE_RETRO_MIN: return "retro-min";
    case PHASE35_MODE_RETRO_VIDEO_HASH: return "retro-video-hash";
    case PHASE35_MODE_RETRO_AUDIO: return "retro-audio";
    }
    return "invalid";
}

static bool phase35_scenario_parse(const char *value,
                                  phase35_scenario *scenario)
{
    if (strcmp(value, "neutral") == 0) *scenario = PHASE35_SCENARIO_NEUTRAL;
    else if (strcmp(value, "right") == 0) *scenario = PHASE35_SCENARIO_RIGHT;
    else if (strcmp(value, "no-right") == 0)
        *scenario = PHASE35_SCENARIO_NO_RIGHT;
    else if (strcmp(value, "short-work") == 0)
        *scenario = PHASE35_SCENARIO_SHORT_WORK;
    else return false;
    return true;
}

static const char *phase35_scenario_name(phase35_scenario scenario)
{
    switch (scenario) {
    case PHASE35_SCENARIO_NEUTRAL: return "neutral";
    case PHASE35_SCENARIO_RIGHT: return "right";
    case PHASE35_SCENARIO_NO_RIGHT: return "no-right";
    case PHASE35_SCENARIO_SHORT_WORK: return "short-work";
    }
    return "invalid";
}

static bool phase35_environment(unsigned command, void *data)
{
    if (command == RETRO_ENVIRONMENT_GET_CAN_DUPE && data != NULL) {
        *(bool *)data = false;
        return true;
    }
    if (command == RETRO_ENVIRONMENT_SET_PIXEL_FORMAT && data != NULL) {
        return *(enum retro_pixel_format *)data == RETRO_PIXEL_FORMAT_XRGB8888;
    }
    if (command == RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS) return true;
    return false;
}

static void phase35_input_poll(void)
{
}

static int16_t phase35_input_state(unsigned port, unsigned device,
                                   unsigned index, unsigned id)
{
    static const unsigned ids[10] = {
        RETRO_DEVICE_ID_JOYPAD_A, RETRO_DEVICE_ID_JOYPAD_B,
        RETRO_DEVICE_ID_JOYPAD_SELECT, RETRO_DEVICE_ID_JOYPAD_START,
        RETRO_DEVICE_ID_JOYPAD_RIGHT, RETRO_DEVICE_ID_JOYPAD_LEFT,
        RETRO_DEVICE_ID_JOYPAD_UP, RETRO_DEVICE_ID_JOYPAD_DOWN,
        RETRO_DEVICE_ID_JOYPAD_R, RETRO_DEVICE_ID_JOYPAD_L
    };
    unsigned position;
    if (port != 0u || device != RETRO_DEVICE_JOYPAD || index != 0u) return 0;
    for (position = 0u; position < 10u; ++position) {
        if (ids[position] == id) {
            return (phase35_retro_context.active_input &
                    (uint16_t)(UINT16_C(1) << position)) != 0u ? 1 : 0;
        }
    }
    return 0;
}

static void phase35_video_sink(const void *data, unsigned width,
                               unsigned height, size_t pitch)
{
    phase35_output *output = &phase35_retro_context;
    ++output->video_calls;
    if (data == NULL || width != GBL_PPU_WIDTH ||
        height != GBL_PPU_VISIBLE_LINES || pitch < (size_t)width * 4u ||
        height > SIZE_MAX / pitch) {
        output->callback_error = true;
        return;
    }
    ++output->video_frames;
    if (phase35_current_mode == PHASE35_MODE_RETRO_VIDEO_HASH) {
        const size_t bytes = (size_t)height * pitch;
        size_t index;
        if (!gbl_sha256_span((const uint8_t *)data, bytes,
                             output->callback_video_sha)) {
            output->callback_error = true;
        } else {
            output->callback_video_valid = true;
        }
        for (index = 0u; index < bytes; ++index) {
            if (((const uint8_t *)data)[index] != 0u) {
                output->callback_video_nonblack = true;
                break;
            }
        }
    }
}

static size_t phase35_audio_sink(const int16_t *data, size_t frames)
{
    phase35_output *output = &phase35_retro_context;
    size_t bytes;
    ++output->audio_calls;
    if (frames > SIZE_MAX / GBL_AUDIO_FRAME_BYTES) {
        output->audio_overflow = true;
        return 0u;
    }
    bytes = frames * GBL_AUDIO_FRAME_BYTES;
    if (data == NULL || bytes > PHASE35_AUDIO_MAX - output->audio_bytes) {
        output->audio_overflow = true;
        return 0u;
    }
    memcpy(output->audio + output->audio_bytes, data, bytes);
    output->audio_bytes += bytes;
    output->audio_frames += frames;
    return frames;
}

static uint16_t phase35_mask_for(phase35_scenario scenario,
                                 unsigned operation)
{
    if (scenario == PHASE35_SCENARIO_RIGHT && operation == 15u) {
        return PHASE35_RIGHT_MASK;
    }
    return PHASE35_NEUTRAL_MASK;
}

static bool phase35_retro_initialize(const uint8_t *rom, size_t rom_length,
                                     phase35_mode mode)
{
    struct retro_game_info game = { 0 };
    phase35_current_mode = mode;
    phase35_retro_context = (phase35_output){ 0 };
    phase35_retro_context.audio = malloc(PHASE35_AUDIO_MAX);
    if (phase35_retro_context.audio == NULL) return false;
    retro_set_environment(phase35_environment);
    retro_set_video_refresh(phase35_video_sink);
    retro_set_audio_sample(NULL);
    retro_set_audio_sample_batch(mode == PHASE35_MODE_RETRO_AUDIO
                                     ? phase35_audio_sink : NULL);
    retro_set_input_poll(phase35_input_poll);
    retro_set_input_state(phase35_input_state);
    retro_init();
    game.data = rom;
    game.size = rom_length;
    if (!retro_load_game(&game)) {
        phase35_fail("libretro-fixture-load-failed");
        retro_deinit();
        free(phase35_retro_context.audio);
        phase35_retro_context.audio = NULL;
        return false;
    }
    return true;
}

static void *phase35_machine_allocate(void *context, size_t size)
{
    (void)context;
    return malloc(size);
}

static void phase35_machine_release(void *context, void *pointer, size_t size)
{
    (void)context;
    (void)size;
    free(pointer);
}

static bool phase35_direct_initialize(const uint8_t *rom, size_t rom_length,
                                      gbl_machine **machine_out)
{
    const gbl_allocator allocator = {
        NULL, phase35_machine_allocate, phase35_machine_release
    };
    gbl_machine *machine = calloc(1u, sizeof(*machine));
    gbl_load_result loaded;
    gbl_bus_status initialized;
    if (machine == NULL) return false;
    initialized = gbl_machine_init(machine, &allocator);
    if (initialized != GBL_BUS_STATUS_OK) {
        free(machine);
        return false;
    }
    loaded = gbl_load_rom(machine, rom, rom_length);
    if (loaded.status != GBL_LOAD_STATUS_OK) {
        fprintf(stderr, "phase35: ROM loader refused status=%u reason=%u\n",
                (unsigned)loaded.status, (unsigned)loaded.reason);
        gbl_machine_dispose(machine);
        free(machine);
        return false;
    }
    *machine_out = machine;
    return true;
}

static bool phase35_direct_frame(gbl_machine *machine, phase35_mode mode,
                                 uint64_t deadline, uint16_t mask,
                                 uint8_t *pcm, size_t *pcm_length,
                                 gbl_run_status *run_status,
                                 gbl_run_result *last_result)
{
    uint64_t slack = 0u;
    gbl_input_event input = { machine->master_cycles, mask };
    gbl_audio_capture capture = { 0 };
    uint8_t staging[GBL_AUDIO_MAX_CAPTURE_BYTES];
    uint64_t audio_end = deadline;

    if (gbl_machine_set_input_timeline(machine, &input, 1u) !=
        GBL_TIME_STATUS_OK) return false;
    if (mode == PHASE35_MODE_CORE_PCM) {
        if (deadline > UINT64_MAX - PHASE35_SLACK_MAX ||
            gbl_audio_capture_begin(machine, &capture, pcm,
                                    GBL_AUDIO_MAX_CAPTURE_BYTES) !=
                GBL_TIME_STATUS_OK) return false;
        audio_end = deadline + PHASE35_SLACK_MAX;
    }
    while (machine->master_cycles < deadline) {
        gbl_run_options options = { 0 };
        const uint64_t remaining = deadline - machine->master_cycles;
        if (remaining > UINT64_MAX - slack) return false;
        options.cycle_budget = remaining + slack;
        if (mode == PHASE35_MODE_CORE_PCM) {
            *run_status = gbl_cpu_run_audio(
                machine, &options, last_result, &capture, staging,
                sizeof(staging), audio_end);
        } else {
            *run_status = gbl_cpu_run(machine, &options, last_result);
        }
        if (*run_status != GBL_RUN_STATUS_OK ||
            last_result->termination == GBL_RUN_STOPPED ||
            last_result->termination == GBL_RUN_TRACE_OUTPUT_FULL) return false;
        if (last_result->cycles == 0u) {
            if (slack >= PHASE35_SLACK_MAX) return false;
            ++slack;
        }
    }
    if (machine->master_cycles - deadline > PHASE35_SLACK_MAX) return false;
    if (mode == PHASE35_MODE_CORE_PCM) *pcm_length = capture.bytes_written;
    return true;
}

static bool phase35_audio_append(phase35_output *output, const uint8_t *bytes,
                                 size_t length)
{
    if (length > PHASE35_AUDIO_MAX - output->audio_bytes) return false;
    memcpy(output->audio + output->audio_bytes, bytes, length);
    output->audio_bytes += length;
    return true;
}

static bool phase35_direct_run(gbl_machine *machine, phase35_mode mode,
                               phase35_scenario scenario,
                               uint64_t deadline, phase35_output *output,
                               phase35_observation observations[144],
                               unsigned operations, unsigned operation_base,
                               gbl_run_result *last_result, uint8_t *pcm)
{
    gbl_run_status run_status = GBL_RUN_STATUS_INVALID_ARGUMENT;
    unsigned operation;
    if (mode == PHASE35_MODE_CORE_PCM) {
        if (pcm == NULL || output->audio == NULL) return false;
    }
    for (operation = 0u; operation < operations; ++operation) {
        const uint16_t mask = phase35_mask_for(scenario, operation);
        size_t pcm_length = 0u;
        if (!phase35_direct_frame(machine, mode, deadline, mask, pcm,
                                  &pcm_length, &run_status, last_result)) {
            return false;
        }
        if (mode == PHASE35_MODE_CORE_PCM &&
            !phase35_audio_append(output, pcm, pcm_length)) return false;
        if (machine->input_event_cursor != 1u ||
            machine->pressed_keys != mask) return false;
        observations[operation] = (phase35_observation){
            operation_base + operation, machine->input_events[0].cycle, mask,
            (uint16_t)(UINT16_C(0x03FF) & (uint16_t)~machine->pressed_keys)
        };
        deadline += GBL_PPU_FRAME_CYCLES;
    }
    if (mode == PHASE35_MODE_CORE_PCM) {
        output->audio_frames = output->audio_bytes / GBL_AUDIO_FRAME_BYTES;
    }
    return true;
}

static bool phase35_retro_run(phase35_scenario scenario,
                              uint64_t deadline, phase35_output *output,
                              phase35_observation observations[144],
                              unsigned operations, unsigned operation_base)
{
    gbl_machine *machine = gbl_phase35_retro_machine();
    unsigned operation;
    if (machine == NULL) return false;
    for (operation = 0u; operation < operations; ++operation) {
        const uint64_t prior = machine->master_cycles;
        phase35_retro_context.input_operation = operation;
        phase35_retro_context.active_input =
            phase35_mask_for(scenario, operation);
        retro_run();
        if (gbl_phase35_retro_stopped()) return false;
        machine = gbl_phase35_retro_machine();
        if (machine == NULL || machine->master_cycles < prior ||
            machine->master_cycles > deadline + PHASE35_SLACK_MAX ||
            machine->input_event_cursor != 1u ||
            machine->pressed_keys != phase35_retro_context.active_input)
            return false;
        observations[operation] = (phase35_observation){
            operation_base + operation, machine->input_events[0].cycle,
            phase35_retro_context.active_input,
            (uint16_t)(UINT16_C(0x03FF) & (uint16_t)~machine->pressed_keys)
        };
        deadline += GBL_PPU_FRAME_CYCLES;
    }
    *output = phase35_retro_context;
    return !output->callback_error && !output->audio_overflow;
}

static bool phase35_video_observe(const gbl_machine *machine,
                                  char digest[GBL_SHA256_HEX_CAPACITY],
                                  bool *nonblack)
{
    size_t index;
    *nonblack = false;
    if (machine == NULL || machine->ppu.capture_state != GBL_VIDEO_CAPTURE_VALID ||
        machine->ppu.captured_rows != GBL_PPU_VISIBLE_LINES) return false;
    for (index = 0u; index < GBL_PPU_ROW_COVERAGE_BYTES; ++index) {
        const unsigned remainder = GBL_PPU_VISIBLE_LINES % 8u;
        const uint8_t expected = index + 1u == GBL_PPU_ROW_COVERAGE_BYTES &&
                                 remainder != 0u
            ? (uint8_t)((1u << remainder) - 1u) : UINT8_MAX;
        if (machine->ppu.row_coverage[index] != expected) return false;
    }
    for (index = 0u; index < sizeof(machine->video_frame); ++index) {
        if (machine->video_frame[index] != 0u) {
            *nonblack = true;
            break;
        }
    }
    return gbl_sha256_span(machine->video_frame, sizeof(machine->video_frame),
                           digest);
}

static void phase35_print_record(phase35_mode mode, phase35_scenario scenario,
                                 bool untimed, const char *fixture_sha,
                                 uint64_t start_ns, uint64_t end_ns,
                                 uint64_t start_cycle, uint64_t end_cycle,
                                 uint64_t start_epoch, uint64_t end_epoch,
                                 uint64_t start_instructions,
                                 uint64_t end_instructions,
                                 uint16_t start_pressed, uint16_t end_pressed,
                                 uint16_t start_keyinput,
                                 uint16_t end_keyinput,
                                 unsigned warmup, unsigned measured,
                                 const gbl_machine *machine,
                                 const phase35_output *output,
                                 const phase35_observation *observations,
                                 unsigned observation_count,
                                 const char *video_sha, bool video_nonblack,
                                 bool run_ok)
{
    const uint64_t elapsed = untimed ? 0u : end_ns - start_ns;
    unsigned index;
    printf("{\"schema\":\"gamebloke.phase35-sample/1\",\"id\":\"%s-%s-%ld\","
           "\"mode\":\"%s\",\"scenario\":\"%s\",\"status\":\"%s\","
           "\"fixture_sha256\":\"%s\",\"window\":{\"clock\":\"CLOCK_MONOTONIC\","
           "\"start_ns\":%" PRIu64 ",\"end_ns\":%" PRIu64
           ",",
           phase35_mode_name(mode), phase35_scenario_name(scenario),
           (long)getpid(), phase35_mode_name(mode),
           phase35_scenario_name(scenario),
           scenario == PHASE35_SCENARIO_SHORT_WORK ? "attempt" :
               (run_ok ? "candidate" : "refused"),
           fixture_sha, start_ns, end_ns);
    if (untimed) printf("\"elapsed_ns\":null},");
    else printf("\"elapsed_ns\":%" PRIu64 "},", elapsed);
    printf("\"work\":{\"warmup_frames\":%u,"
           "\"measured_frames\":%u,\"start_epoch\":%" PRIu64
           ",\"end_epoch\":%" PRIu64 ",\"epoch_delta\":%" PRIu64
           ",\"start_cycles\":%" PRIu64 ",\"end_cycles\":%" PRIu64
           ",\"cycle_delta\":%" PRIu64 ",\"start_instructions\":%" PRIu64
           ",\"end_instructions\":%" PRIu64 ",\"instruction_delta\":%" PRIu64
           ",\"start_pressed_mask\":%u,\"end_pressed_mask\":%u,"
           "\"start_keyinput\":%u,\"end_keyinput\":%u,\"mask\":0,"
           "\"keyinput\":%u,\"applied_input\":[",
           warmup, measured, start_epoch, end_epoch,
           end_epoch >= start_epoch ? end_epoch - start_epoch : 0u,
           start_cycle, end_cycle,
           end_cycle >= start_cycle ? end_cycle - start_cycle : 0u,
           start_instructions, end_instructions,
           end_instructions >= start_instructions
               ? end_instructions - start_instructions : 0u,
           (unsigned)start_pressed, (unsigned)end_pressed,
           (unsigned)start_keyinput, (unsigned)end_keyinput,
           (unsigned)end_keyinput);
    for (index = 0u; index < observation_count; ++index) {
        if (index != 0u) putchar(',');
        printf("{\"operation\":%u,\"cycle\":%" PRIu64
               ",\"pressed_mask\":%u,\"keyinput\":%u}",
               observations[index].operation, observations[index].cycle,
               (unsigned)observations[index].pressed_mask,
               (unsigned)observations[index].keyinput);
    }
    printf("]},\"video\":{\"state\":\"%s\",\"coverage_rows\":%u,"
           "\"byte_length\":%zu,\"sha256\":\"%s\",\"nonblack\":%s},"
           "\"audio\":{\"applicable\":%s,\"reason\":\"%s\",\"bytes\":%zu,"
           "\"sha256\":",
           machine != NULL && machine->ppu.capture_state == GBL_VIDEO_CAPTURE_VALID
               ? "valid" : "invalid",
           machine == NULL ? 0u : machine->ppu.captured_rows,
           machine == NULL ? 0u : sizeof(machine->video_frame), video_sha,
           video_nonblack ? "true" : "false",
           (mode == PHASE35_MODE_CORE_PCM || mode == PHASE35_MODE_RETRO_AUDIO)
               ? "true" : "false",
           (mode == PHASE35_MODE_CORE_PCM || mode == PHASE35_MODE_RETRO_AUDIO)
               ? "capture-enabled" : "mode-does-not-capture-audio",
           output->audio_bytes);
    if (output->audio_bytes != 0u) {
        char audio_sha[GBL_SHA256_HEX_CAPACITY] = { 0 };
        if (output->audio != NULL &&
            gbl_sha256_span(output->audio, output->audio_bytes, audio_sha)) {
            printf("\"%s\"", audio_sha);
        } else {
            printf("null");
        }
    } else {
        printf("null");
    }
    printf("},\"callbacks\":{\"video_calls\":%zu,\"video_frames\":%zu,"
           "\"audio_calls\":%zu,\"audio_frames\":%zu,"
           "\"video_sink\":\"%s\",\"video_sha256\":\"%s\","
           "\"video_valid\":%s,\"video_nonblack\":%s,"
           "\"adapter_stopped\":%s},"
           "\"termination\":\"%s\",\"reason\":\"%s\","
           "\"throughput_fps\":",
           output->video_calls, output->video_frames, output->audio_calls,
           output->audio_frames,
           mode == PHASE35_MODE_RETRO_VIDEO_HASH ? "sha256" : "count",
           output->callback_video_valid ? output->callback_video_sha : "",
           output->callback_video_valid ? "true" : "false",
           output->callback_video_nonblack ? "true" : "false",
           machine != NULL && machine->cpu.stopped ? "true" : "false",
           machine != NULL && machine->cpu.stopped ? "stopped" : "progress",
           machine != NULL && machine->cpu.stopped ? "guest-stop" : "cycle-budget");
    if (!untimed && elapsed > 0u) {
        const double fps = (double)(end_epoch - start_epoch) * 1.0e9 /
                           (double)elapsed;
        printf("%.9f", fps);
    } else {
        printf("null");
    }
    printf("}\n");
}

static void phase35_usage(void)
{
    fprintf(stderr, "usage: phase35_rkanoid --rom PATH --mode MODE --scenario neutral|right|no-right|short-work [--untimed] [--window-markers]\n");
}

int main(int argc, char **argv)
{
    const char *rom_path = NULL;
    const char *mode_text = NULL;
    const char *scenario_text = NULL;
    phase35_mode mode = PHASE35_MODE_CORE;
    phase35_scenario scenario = PHASE35_SCENARIO_NEUTRAL;
    bool untimed = false;
    bool window_markers = false;
    uint8_t *rom = NULL;
    size_t rom_length = 0u;
    char fixture_sha[GBL_SHA256_HEX_CAPACITY] = { 0 };
    gbl_machine *machine = NULL;
    phase35_output output = { 0 };
    phase35_observation observations[144] = { { 0u, 0u, 0u, 0u } };
    gbl_run_result *last_result = NULL;
    uint8_t *pcm_chunk = NULL;
    unsigned operation;
    unsigned warmup = 0u;
    unsigned measured = 0u;
    unsigned operations = 0u;
    unsigned run_operations = 0u;
    uint64_t deadline = PHASE35_START_DEADLINE;
    uint64_t start_ns = 0u, end_ns = 0u;
    uint64_t start_cycle = 0u, end_cycle = 0u;
    uint64_t start_epoch = 0u, end_epoch = 0u;
    uint64_t start_instructions = 0u, end_instructions = 0u;
    uint16_t start_pressed = 0u, end_pressed = 0u;
    uint16_t start_keyinput = UINT16_C(0x03FF), end_keyinput = UINT16_C(0x03FF);
    char video_sha[GBL_SHA256_HEX_CAPACITY] = { 0 };
    bool video_nonblack = false;
    bool run_ok = false;
    bool retro_mode = false;

    for (operation = 1u; operation < (unsigned)argc; ++operation) {
        if (strcmp(argv[operation], "--rom") == 0 && operation + 1u < (unsigned)argc)
            rom_path = argv[++operation];
        else if (strcmp(argv[operation], "--mode") == 0 && operation + 1u < (unsigned)argc)
            mode_text = argv[++operation];
        else if (strcmp(argv[operation], "--scenario") == 0 && operation + 1u < (unsigned)argc)
            scenario_text = argv[++operation];
        else if (strcmp(argv[operation], "--untimed") == 0) untimed = true;
        else if (strcmp(argv[operation], "--window-markers") == 0) window_markers = true;
        else { phase35_usage(); return 2; }
    }
    if (rom_path == NULL || mode_text == NULL || scenario_text == NULL ||
        !phase35_mode_parse(mode_text, &mode) ||
        !phase35_scenario_parse(scenario_text, &scenario) ||
        ((scenario == PHASE35_SCENARIO_RIGHT ||
          scenario == PHASE35_SCENARIO_NO_RIGHT) && !untimed) ||
        (window_markers && untimed)) {
        phase35_usage();
        return 2;
    }
    if (!phase35_read_rom(rom_path, &rom, &rom_length, fixture_sha)) return 2;
    retro_mode = mode >= PHASE35_MODE_RETRO_MIN;
    if (retro_mode) {
        if (!phase35_retro_initialize(rom, rom_length, mode)) goto cleanup;
        machine = gbl_phase35_retro_machine();
    } else if (!phase35_direct_initialize(rom, rom_length, &machine)) {
        phase35_fail("machine-initialize-or-load-failed");
        goto cleanup;
    }
    if (machine == NULL) goto cleanup;
    output.audio = retro_mode ? phase35_retro_context.audio : NULL;
    if (!retro_mode) {
        last_result = calloc(1u, sizeof(*last_result));
        if (last_result == NULL) goto cleanup;
        if (mode == PHASE35_MODE_CORE_PCM) {
            pcm_chunk = malloc(GBL_AUDIO_MAX_CAPTURE_BYTES);
            output.audio = malloc(PHASE35_AUDIO_MAX);
            if (pcm_chunk == NULL || output.audio == NULL) goto cleanup;
        }
    }

    if (scenario == PHASE35_SCENARIO_NEUTRAL ||
        scenario == PHASE35_SCENARIO_SHORT_WORK) {
        warmup = PHASE35_WARMUP_FRAMES;
        measured = scenario == PHASE35_SCENARIO_SHORT_WORK ? 1u :
                   PHASE35_MEASURED_FRAMES;
        operations = warmup + measured;
    } else {
        warmup = 0u;
        measured = 0u;
        operations = 16u;
    }
    run_operations = (scenario == PHASE35_SCENARIO_RIGHT ||
                      scenario == PHASE35_SCENARIO_NO_RIGHT)
        ? operations : measured;

    if (retro_mode) {
        phase35_output warm_output = phase35_retro_context;
        if (!phase35_retro_run(PHASE35_SCENARIO_NEUTRAL, deadline,
                               &warm_output, observations, warmup, 0u)) {
            phase35_fail("libretro-warmup-failed");
            goto cleanup;
        }
        phase35_retro_context = warm_output;
        machine = gbl_phase35_retro_machine();
    } else if (!phase35_direct_run(machine, mode, PHASE35_SCENARIO_NEUTRAL,
                                   deadline, &output, observations, warmup,
                                   0u, last_result, pcm_chunk)) {
        phase35_fail("direct-warmup-failed");
        goto cleanup;
    }
    deadline += (uint64_t)warmup * GBL_PPU_FRAME_CYCLES;
    machine = retro_mode ? gbl_phase35_retro_machine() : machine;
    start_cycle = machine->master_cycles;
    start_epoch = machine->ppu.frame_epoch;
    start_instructions = machine->cpu.retired_instructions;
    start_pressed = machine->pressed_keys;
    start_keyinput = (uint16_t)(UINT16_C(0x03FF) &
                                (uint16_t)~machine->pressed_keys);
    if (retro_mode) {
        phase35_retro_context.video_calls = 0u;
        phase35_retro_context.video_frames = 0u;
        phase35_retro_context.audio_calls = 0u;
        phase35_retro_context.audio_frames = 0u;
        phase35_retro_context.audio_bytes = 0u;
        phase35_retro_context.callback_video_valid = false;
        phase35_retro_context.callback_video_nonblack = false;
        phase35_retro_context.callback_error = false;
        phase35_retro_context.audio_overflow = false;
    }
    if (mode == PHASE35_MODE_CORE_PCM) {
        output.audio_bytes = 0u;
        output.audio_frames = 0u;
    }

    if (window_markers) {
        if (!phase35_monotonic(&start_ns)) { phase35_fail("clock-failed"); goto cleanup; }
        fprintf(stderr, "phase35-window begin pid=%ld mono_ns=%" PRIu64 " mode=%s scenario=%s\n",
                (long)getpid(), start_ns, phase35_mode_name(mode), phase35_scenario_name(scenario));
    }
    if (!untimed && !phase35_monotonic(&start_ns)) {
        phase35_fail("clock-failed");
        goto cleanup;
    }
    if (retro_mode) {
        if (!phase35_retro_run(scenario, deadline, &output,
                               observations + warmup, run_operations,
                               warmup)) {
            phase35_fail("libretro-measured-run-failed");
            goto cleanup;
        }
        machine = gbl_phase35_retro_machine();
    } else {
        if (!phase35_direct_run(machine, mode, scenario, deadline, &output,
                                 observations + warmup, run_operations,
                                 warmup,
                                 last_result, pcm_chunk)) {
            phase35_fail("direct-measured-run-failed");
            goto cleanup;
        }
    }
    if (!untimed && !phase35_monotonic(&end_ns)) {
        phase35_fail("clock-failed");
        goto cleanup;
    }
    if (window_markers) {
        uint64_t marker_end = end_ns;
        if (untimed && !phase35_monotonic(&marker_end)) { phase35_fail("clock-failed"); goto cleanup; }
        fprintf(stderr, "phase35-window end pid=%ld mono_ns=%" PRIu64 " mode=%s scenario=%s\n",
                (long)getpid(), marker_end, phase35_mode_name(mode), phase35_scenario_name(scenario));
    }
    if (scenario == PHASE35_SCENARIO_RIGHT ||
        scenario == PHASE35_SCENARIO_NO_RIGHT) {
        /* The correctness checkpoint is after input operation 15. */
        machine = retro_mode ? gbl_phase35_retro_machine() : machine;
        measured = 0u;
    }
    end_cycle = machine->master_cycles;
    end_epoch = machine->ppu.frame_epoch;
    end_instructions = machine->cpu.retired_instructions;
    end_pressed = machine->pressed_keys;
    end_keyinput = (uint16_t)(UINT16_C(0x03FF) & (uint16_t)~machine->pressed_keys);
    if (!phase35_video_observe(machine, video_sha, &video_nonblack)) {
        phase35_fail("raw-video-observation-invalid");
    }
    if (!untimed && end_ns <= start_ns) {
        phase35_fail("clock-not-increasing");
        goto cleanup;
    }
    run_ok = true;
    phase35_print_record(mode, scenario, untimed, fixture_sha, start_ns,
                         end_ns, start_cycle, end_cycle, start_epoch, end_epoch,
                         start_instructions, end_instructions, start_pressed,
                         end_pressed, start_keyinput, end_keyinput, warmup,
                         measured, machine, &output, observations, operations,
                         video_sha, video_nonblack, run_ok);

cleanup:
    if (retro_mode) {
        retro_unload_game();
        retro_deinit();
        free(phase35_retro_context.audio);
        phase35_retro_context.audio = NULL;
    } else if (machine != NULL) {
        gbl_machine_dispose(machine);
        free(machine);
    }
    free(last_result);
    free(pcm_chunk);
    if (!retro_mode) free(output.audio);
    free(rom);
    if (!run_ok) return 1;
    return 0;
}
