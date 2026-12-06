#if defined(__APPLE__) && !defined(_DARWIN_C_SOURCE)
#define _DARWIN_C_SOURCE 1
#endif
#define _POSIX_C_SOURCE 200809L

/*
 * Headless in-game measurement driver for the patched Arkanoid image.
 *
 * It runs the witness schedule from fresh machine state to a last-epoch
 * deadline and times only the window that starts after the input timeline is
 * set and ends at that deadline (or at a recorded guest stop), using a
 * monotonic clock. Three variants share one deadline loop so segmentation
 * cannot differ: core (no capture), core-pcm (bounded audio capture per
 * epoch) and core-video-hash (SHA-256 of the video frame per epoch). A guest
 * stop is recorded and reported, never refused. The elapsed time is a host
 * observation; every other field is a function of the arguments, so
 * identical arguments give identical guest fields.
 */

#include "gamebloke/gamebloke.h"
#include "audio_internal.h"
#include "sha256.h"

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

#define MEASURE_ROM_MAX ((size_t)UINT32_C(0x02000000))
#define MEASURE_ROM_MIN ((size_t)UINT32_C(0xC0))
/* The PPU frame-completion offset (line 160 start) plus the sample margin the
 * witness uses; identical to the witness so the schedules agree. */
#define MEASURE_COMPLETION_OFFSET UINT64_C(197120)
#define MEASURE_SAMPLE_MARGIN UINT64_C(264)
#define MEASURE_SLACK_MAX UINT64_C(512)
#define MEASURE_IWRAM_BASE UINT32_C(0x03000000)
#define MEASURE_IWRAM_END UINT32_C(0x03008000)
#define MEASURE_BLOCKS_MAX UINT32_C(0x2000)
#define MEASURE_STACK_MAX UINT32_C(1024)
#define MEASURE_EPOCH_MAX 255u
#define MEASURE_MASK_MAX UINT16_C(0x3FF)
#define MEASURE_EVENTS_MAX (GBL_INPUT_EVENT_CAPACITY - 1u)
#define MEASURE_ARGUMENT_COUNT 10u

typedef enum measure_variant {
    MEASURE_VARIANT_CORE = 0,
    MEASURE_VARIANT_PCM = 1,
    MEASURE_VARIANT_VIDEO_HASH = 2
} measure_variant;

typedef struct measure_args {
    const char *rom;
    const char *image_sha;
    const char *events_text;
    const char *label;
    const char *variant_text;
    measure_variant variant;
    unsigned last_epoch;
    uint32_t blocks_address;
    uint32_t blocks_size;
    uint32_t stack_address;
    uint32_t stack_length;
} measure_args;

static int measure_usage(const char *name)
{
    fprintf(stderr, "rkanoid-measure: arguments-invalid: %s\n", name);
    return 2;
}

static int measure_refuse(const char *reason)
{
    fprintf(stderr, "rkanoid-measure: %s\n", reason);
    return 1;
}

static bool measure_decimal(const char *text, uint64_t maximum, uint64_t *out)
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

static bool measure_hex(const char *text, uint32_t *out)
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

static bool measure_number(const char *text, uint32_t maximum, uint32_t *out)
{
    uint64_t value;
    if (!measure_decimal(text, maximum, &value)) return false;
    *out = (uint32_t)value;
    return true;
}

static bool measure_lower_hex64(const char *text)
{
    size_t index;
    if (text == NULL || strlen(text) != 64u) return false;
    for (index = 0u; index < 64u; ++index) {
        const char c = text[index];
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    }
    return true;
}

static bool measure_label_valid(const char *text)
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

static bool measure_iwram_span(uint32_t address, uint32_t length)
{
    return address >= MEASURE_IWRAM_BASE && address < MEASURE_IWRAM_END &&
           length <= MEASURE_IWRAM_END - address;
}

/* Returns NULL when valid, otherwise the offending argument name. */
static const char *measure_parse(int argc, char **argv, measure_args *args)
{
    bool seen[MEASURE_ARGUMENT_COUNT] = { false };
    static const char *const names[MEASURE_ARGUMENT_COUNT] = {
        "--rom", "--image-sha256", "--events", "--last-epoch", "--variant",
        "--blocks-address", "--blocks-size", "--stack-address",
        "--stack-length", "--label"
    };
    int index;
    unsigned n;
    memset(args, 0, sizeof(*args));
    for (index = 1; index < argc; index += 2) {
        unsigned which = MEASURE_ARGUMENT_COUNT;
        const char *value;
        uint32_t number = 0u;
        for (n = 0u; n < MEASURE_ARGUMENT_COUNT; ++n) {
            if (strcmp(argv[index], names[n]) == 0) which = n;
        }
        if (which == MEASURE_ARGUMENT_COUNT) return "unknown";
        if (seen[which] || index + 1 >= argc) return names[which];
        seen[which] = true;
        value = argv[index + 1];
        switch (which) {
        case 0: args->rom = value; if (value[0] == '\0') return names[which]; break;
        case 1:
            if (!measure_lower_hex64(value)) return names[which];
            args->image_sha = value;
            break;
        case 2: args->events_text = value; break;
        case 3:
            if (!measure_number(value, MEASURE_EPOCH_MAX, &number) || number < 1u) {
                return names[which];
            }
            args->last_epoch = number;
            break;
        case 4:
            args->variant_text = value;
            if (strcmp(value, "core") == 0) args->variant = MEASURE_VARIANT_CORE;
            else if (strcmp(value, "core-pcm") == 0) args->variant = MEASURE_VARIANT_PCM;
            else if (strcmp(value, "core-video-hash") == 0) {
                args->variant = MEASURE_VARIANT_VIDEO_HASH;
            } else return names[which];
            break;
        case 5: if (!measure_hex(value, &args->blocks_address)) return names[which]; break;
        case 6: if (!measure_hex(value, &args->blocks_size)) return names[which]; break;
        case 7: if (!measure_hex(value, &args->stack_address)) return names[which]; break;
        case 8:
            if (!measure_number(value, MEASURE_STACK_MAX, &number)) return names[which];
            args->stack_length = number;
            break;
        default:
            if (!measure_label_valid(value)) return names[which];
            args->label = value;
            break;
        }
    }
    for (n = 0u; n < MEASURE_ARGUMENT_COUNT; ++n) {
        if (!seen[n]) return names[n];
    }
    if (!measure_iwram_span(args->blocks_address, args->blocks_size) ||
        args->blocks_size == 0u || args->blocks_size > MEASURE_BLOCKS_MAX) {
        return "--blocks-size";
    }
    if ((args->stack_address & 3u) != 0u ||
        !measure_iwram_span(args->stack_address, args->stack_length) ||
        args->stack_length == 0u || (args->stack_length & 3u) != 0u) {
        return "--stack-length";
    }
    return NULL;
}

/* Parses the events text into a timeline and the canonical digest text. */
static const char *measure_events(const char *text, gbl_input_event *events,
                                  size_t *count_out, char *canonical,
                                  size_t canonical_size)
{
    size_t count = 0u;
    size_t used = 0u;
    uint64_t previous = 0u;
    const char *cursor = text;
    size_t index;
    if (text[0] == '\0') return "--events";
    for (index = 0u; text[index] != '\0'; ++index) {
        const char c = text[index];
        if (!((c >= '0' && c <= '9') || c == ':' || c == ',')) return "--events";
    }
    for (;;) {
        char cycle_text[24];
        char mask_text[8];
        size_t length;
        uint64_t cycle;
        uint64_t mask;
        int written;
        const char *colon = strchr(cursor, ':');
        const char *comma;
        if (colon == NULL || colon == cursor) return "--events";
        length = (size_t)(colon - cursor);
        if (length >= sizeof(cycle_text)) return "--events";
        memcpy(cycle_text, cursor, length);
        cycle_text[length] = '\0';
        comma = strchr(colon + 1, ',');
        length = comma == NULL ? strlen(colon + 1) : (size_t)(comma - (colon + 1));
        if (length == 0u || length >= sizeof(mask_text)) return "--events";
        memcpy(mask_text, colon + 1, length);
        mask_text[length] = '\0';
        if (!measure_decimal(cycle_text, UINT64_MAX, &cycle) ||
            !measure_decimal(mask_text, MEASURE_MASK_MAX, &mask)) return "--events";
        if (count >= MEASURE_EVENTS_MAX) return "--events";
        if ((count == 0u && cycle != 0u) || cycle < previous) return "--events";
        events[count].cycle = cycle;
        events[count].pressed_mask = (uint16_t)mask;
        previous = cycle;
        written = snprintf(canonical + used, canonical_size - used,
                           "%" PRIu64 " %" PRIu64 "\n", cycle, mask);
        if (written < 0 || (size_t)written >= canonical_size - used) return "--events";
        used += (size_t)written;
        ++count;
        if (comma == NULL) break;
        cursor = comma + 1;
    }
    *count_out = count;
    return NULL;
}

static bool measure_read_rom(const char *path, uint8_t **bytes_out,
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
        (uintmax_t)info.st_size < (uintmax_t)MEASURE_ROM_MIN ||
        (uintmax_t)info.st_size > (uintmax_t)MEASURE_ROM_MAX ||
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

static void *measure_allocate(void *context, size_t size)
{
    (void)context;
    return malloc(size);
}

static void measure_release(void *context, void *pointer, size_t size)
{
    (void)context;
    (void)size;
    free(pointer);
}

static void measure_json_string(const char *text)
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

/* A clock failure is a refusal: a zero timestamp would be indistinguishable
 * from a real one and would wrap elapsed_ns. */
static bool measure_now_ns(uint64_t *out)
{
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) return false;
    *out = (uint64_t)now.tv_sec * UINT64_C(1000000000) + (uint64_t)now.tv_nsec;
    return true;
}

static void measure_finish(gbl_machine *machine, uint8_t *pcm)
{
    gbl_machine_dispose(machine);
    free(machine);
    free(pcm);
}

int main(int argc, char **argv)
{
    measure_args args;
    const char *bad;
    gbl_input_event events[GBL_INPUT_EVENT_CAPACITY];
    size_t event_count = 0u;
    char canonical[GBL_INPUT_EVENT_CAPACITY * 40u];
    char events_sha[GBL_SHA256_HEX_CAPACITY];
    char rom_sha[GBL_SHA256_HEX_CAPACITY];
    char ram_sha[GBL_SHA256_HEX_CAPACITY];
    char frame_sha[GBL_SHA256_HEX_CAPACITY];
    char pcm_sha[GBL_SHA256_HEX_CAPACITY];
    char scratch_sha[GBL_SHA256_HEX_CAPACITY];
    uint8_t *rom = NULL;
    uint8_t *pcm = NULL;
    uint8_t *staging = NULL;
    size_t rom_length = 0u;
    size_t pcm_length = 0u;
    size_t pcm_capacity = 0u;
    int refusal = 0;
    const gbl_allocator allocator = { NULL, measure_allocate, measure_release };
    gbl_machine *machine;
    gbl_load_result loaded;
    uint8_t blocks[MEASURE_BLOCKS_MAX];
    uint8_t stack[MEASURE_STACK_MAX];
    uint8_t combined[MEASURE_BLOCKS_MAX + MEASURE_STACK_MAX];
    gbl_run_result last_result;
    uint64_t start_ns;
    uint64_t end_ns;
    uint64_t deadline = 0u;
    uint64_t last_deadline;
    unsigned epoch;
    unsigned epoch_reached = 0u;
    unsigned video_hashes = 0u;
    bool stopped = false;
    bool refused = false;
    unsigned run_status = 0u;
    unsigned capture_status = 0u;
    bool output_failed = false;

    pcm_sha[0] = '\0';
    memset(&last_result, 0, sizeof(last_result));
    if (argc < 2) return measure_usage("usage");
    if ((argc - 1) % 2 != 0) return measure_usage("usage");
    bad = measure_parse(argc, argv, &args);
    if (bad != NULL) return measure_usage(bad);
    bad = measure_events(args.events_text, events, &event_count, canonical,
                         sizeof(canonical));
    if (bad != NULL) return measure_usage(bad);
    if (!gbl_sha256_span((const uint8_t *)canonical, strlen(canonical), events_sha)) {
        return measure_refuse("run-failed");
    }

    if (!measure_read_rom(args.rom, &rom, &rom_length, &refusal)) {
        return measure_refuse(refusal == 1 ? "rom-open-refused" : "rom-shape-refused");
    }
    if (!gbl_sha256_span(rom, rom_length, rom_sha) ||
        strcmp(rom_sha, args.image_sha) != 0) {
        free(rom);
        return measure_refuse("image-sha-mismatch");
    }
    machine = calloc(1u, sizeof(*machine));
    if (machine == NULL) {
        free(rom);
        return measure_refuse("machine-initialize-or-load-failed");
    }
    if (gbl_machine_init(machine, &allocator) != GBL_BUS_STATUS_OK) {
        free(machine);
        free(rom);
        return measure_refuse("machine-initialize-or-load-failed");
    }
    loaded = gbl_load_rom(machine, rom, rom_length);
    free(rom);
    if (loaded.status != GBL_LOAD_STATUS_OK) {
        gbl_machine_dispose(machine);
        free(machine);
        return measure_refuse("machine-initialize-or-load-failed");
    }
    if (args.variant == MEASURE_VARIANT_PCM) {
        pcm_capacity = ((size_t)args.last_epoch + 1u) * GBL_AUDIO_MAX_CAPTURE_BYTES;
        pcm = malloc(pcm_capacity);
        staging = malloc(GBL_AUDIO_MAX_CAPTURE_BYTES);
        if (pcm == NULL || staging == NULL) {
            free(staging);
            gbl_machine_dispose(machine);
            free(machine);
            free(pcm);
            return measure_refuse("machine-initialize-or-load-failed");
        }
    }
    if (gbl_machine_set_input_timeline(machine, events, event_count) !=
        GBL_TIME_STATUS_OK) {
        free(staging);
        measure_finish(machine, pcm);
        return measure_refuse("input-timeline-refused");
    }

    last_deadline = (uint64_t)args.last_epoch * GBL_PPU_FRAME_CYCLES +
                    MEASURE_COMPLETION_OFFSET + MEASURE_SAMPLE_MARGIN;
    /* The timed window starts here: the input timeline is set. */
    if (!measure_now_ns(&start_ns)) {
        free(staging);
        measure_finish(machine, pcm);
        return measure_refuse("clock-failed");
    }
    for (epoch = 0u; epoch <= args.last_epoch && !stopped && !refused; ++epoch) {
        uint64_t slack = 0u;
        gbl_audio_capture capture = { 0 };
        uint64_t audio_end;
        const char *failure = NULL;
        deadline = (uint64_t)epoch * GBL_PPU_FRAME_CYCLES +
                   MEASURE_COMPLETION_OFFSET + MEASURE_SAMPLE_MARGIN;
        audio_end = deadline + MEASURE_SLACK_MAX;
        epoch_reached = epoch;
        if (args.variant == MEASURE_VARIANT_PCM) {
            const gbl_time_status begun =
                gbl_audio_capture_begin(machine, &capture, pcm + pcm_length,
                                        GBL_AUDIO_MAX_CAPTURE_BYTES);
            if (begun != GBL_TIME_STATUS_OK) {
                /* A capture refusal is not a guest stop. */
                capture_status = (unsigned)begun;
                refused = true;
                break;
            }
        }
        while (machine->master_cycles < deadline) {
            gbl_run_options options = { 0 };
            gbl_run_status status;
            options.cycle_budget = deadline - machine->master_cycles + slack;
            /* No stale result may survive a call that reports a refusal. */
            memset(&last_result, 0, sizeof(last_result));
            if (args.variant == MEASURE_VARIANT_PCM) {
                status = gbl_cpu_run_audio(machine, &options, &last_result,
                                           &capture, staging,
                                           GBL_AUDIO_MAX_CAPTURE_BYTES, audio_end);
            } else {
                status = gbl_cpu_run(machine, &options, &last_result);
            }
            if (status != GBL_RUN_STATUS_OK) {
                /* A non-OK run status is a refusal of the call, not a guest stop. */
                run_status = (unsigned)status;
                refused = true;
                break;
            }
            if (last_result.termination == GBL_RUN_STOPPED) {
                stopped = true;
                break;
            }
            if (last_result.termination == GBL_RUN_TRACE_OUTPUT_FULL) {
                failure = "run-failed";
                break;
            }
            if (last_result.cycles == 0u) {
                /* A budget below the next unit consumes nothing: widen it. */
                if (slack >= MEASURE_SLACK_MAX) {
                    failure = "run-failed";
                    break;
                }
                ++slack;
            }
        }
        if (failure != NULL) {
            free(staging);
            measure_finish(machine, pcm);
            return measure_refuse(failure);
        }
        if (args.variant == MEASURE_VARIANT_PCM && !refused) {
            pcm_length += capture.bytes_written;
        }
        if (!stopped && !refused && args.variant == MEASURE_VARIANT_VIDEO_HASH) {
            if (!gbl_sha256_span(machine->video_frame,
                                 sizeof(machine->video_frame), scratch_sha)) {
                free(staging);
                measure_finish(machine, pcm);
                return measure_refuse("run-failed");
            }
            ++video_hashes;
        }
    }
    if (!measure_now_ns(&end_ns)) {
        free(staging);
        measure_finish(machine, pcm);
        return measure_refuse("clock-failed");
    }

    if (gbl_machine_peek(machine, args.blocks_address, blocks,
                         args.blocks_size) != GBL_PEEK_STATUS_OK ||
        gbl_machine_peek(machine, args.stack_address, stack,
                         args.stack_length) != GBL_PEEK_STATUS_OK) {
        free(staging);
        measure_finish(machine, pcm);
        return measure_refuse("peek-failed");
    }
    memcpy(combined, blocks, args.blocks_size);
    memcpy(combined + args.blocks_size, stack, args.stack_length);
    if (!gbl_sha256_span(combined, args.blocks_size + args.stack_length, ram_sha) ||
        !gbl_sha256_span(machine->video_frame, sizeof(machine->video_frame),
                         frame_sha) ||
        (args.variant == MEASURE_VARIANT_PCM &&
         !gbl_sha256_span(pcm, pcm_length, pcm_sha))) {
        free(staging);
        measure_finish(machine, pcm);
        return measure_refuse("run-failed");
    }

    if (printf("{\"schema\":\"gamebloke.rkanoid-measure-run/1\",\"label\":\"%s\","
           "\"variant\":\"%s\",\"image_sha256\":\"%s\",\"events_sha256\":\"%s\","
           "\"last_epoch\":%u,\"epoch_reached\":%u,\"deadline_cycle\":%" PRIu64
           ",\"stop\":\"%s\",\"final_cycles\":%" PRIu64
           ",\"retired_instructions\":%" PRIu64
           ",\"frame_sha256\":\"%s\",\"ram_sha256\":\"%s\","
           "\"cpu_stopped\":%u,\"cpu_stop_reason\":%u,"
           "\"last_termination\":%u,\"last_reason\":%u,"
           "\"run_status\":%u,\"capture_status\":%u,"
           "\"clock\":\"CLOCK_MONOTONIC\",\"start_ns\":%" PRIu64
           ",\"end_ns\":%" PRIu64 ",\"elapsed_ns\":%" PRIu64
           ",\"pcm_bytes\":%zu,\"pcm_sha256\":",
           args.label, args.variant_text, rom_sha, events_sha, args.last_epoch,
           epoch_reached, last_deadline,
           refused ? "run-refused" : (stopped ? "guest-stopped" : "window-complete"),
           machine->master_cycles, machine->cpu.retired_instructions, frame_sha,
           ram_sha, machine->cpu.stopped ? 1u : 0u,
           (unsigned)machine->cpu.stop_reason,
           (unsigned)last_result.termination, (unsigned)last_result.reason,
           run_status, capture_status,
           start_ns, end_ns, end_ns - start_ns, pcm_length) < 0) {
        output_failed = true;
    }
    if (args.variant == MEASURE_VARIANT_PCM) {
        measure_json_string(pcm_sha);
    } else if (fputs("null", stdout) < 0) {
        output_failed = true;
    }
    if (printf(",\"video_hashes\":%u}\n", video_hashes) < 0) output_failed = true;
    if (fflush(stdout) != 0 || ferror(stdout)) output_failed = true;
    free(staging);
    measure_finish(machine, pcm);
    return output_failed ? measure_refuse("output-failed") : 0;
}
