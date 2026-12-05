#if defined(__APPLE__) && !defined(_DARWIN_C_SOURCE)
#define _DARWIN_C_SOURCE 1
#endif
#define _POSIX_C_SOURCE 200809L

/*
 * Headless witness driver for the patched Arkanoid image.
 *
 * It loads one image, applies a timed keypad timeline, runs the machine from
 * cycle 0 and, at each requested frame-completion sample, reports raw IWRAM
 * facts and frame facts as one JSON object. It never classifies MENU or
 * IN_GAME: the gate owns the oracle. No wall clock, pointer or path is
 * printed, so identical arguments give byte-identical output.
 */

#include "gamebloke/gamebloke.h"
#include "sha256.h"

#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define WITNESS_ROM_MAX ((size_t)UINT32_C(0x02000000))
#define WITNESS_ROM_MIN ((size_t)UINT32_C(0xC0))
/* The PPU frame-completion offset inside a frame (line 160 start). */
#define WITNESS_COMPLETION_OFFSET UINT64_C(197120)
/* The existing route samples 264 cycles later: the capture is still
 * INCOMPLETE exactly at the completion offset. */
#define WITNESS_SAMPLE_MARGIN UINT64_C(264)
#define WITNESS_SLACK_MAX UINT64_C(512)
#define WITNESS_IWRAM_BASE UINT32_C(0x03000000)
#define WITNESS_IWRAM_END UINT32_C(0x03008000)
#define WITNESS_ROM_BASE UINT32_C(0x08000000)
#define WITNESS_ROM_END UINT32_C(0x0A000000)
#define WITNESS_BLOCKS_MAX UINT32_C(0x2000)
#define WITNESS_STACK_MAX UINT32_C(1024)
#define WITNESS_EPOCH_MAX 32u
#define WITNESS_MASK_MAX UINT16_C(0x3FF)
#define WITNESS_EVENTS_MAX (GBL_INPUT_EVENT_CAPACITY - 1u)

typedef struct witness_args {
    const char *rom;
    const char *image_sha;
    const char *events_text;
    const char *label;
    unsigned first_epoch;
    unsigned epochs;
    uint32_t blocks_address;
    uint32_t blocks_size;
    uint32_t block_size;
    uint32_t bonusx_offset;
    uint32_t ret_menu;
    uint32_t ret_game;
    uint32_t stack_address;
    uint32_t stack_length;
} witness_args;

typedef struct witness_sample {
    unsigned epoch;
    uint64_t deadline;
    uint64_t cycle;
    unsigned capture_state;
    unsigned menu_ret_count;
    unsigned game_ret_count;
    unsigned blocks_total;
    unsigned blocks_bonusx_nonzero;
    char ram_sha[GBL_SHA256_HEX_CAPACITY];
    char frame_sha[GBL_SHA256_HEX_CAPACITY];
} witness_sample;

static int witness_usage(const char *name)
{
    fprintf(stderr, "rkanoid-witness: arguments-invalid: %s\n", name);
    return 2;
}

static int witness_refuse(const char *reason)
{
    fprintf(stderr, "rkanoid-witness: %s\n", reason);
    return 1;
}

static bool witness_decimal(const char *text, uint64_t maximum, uint64_t *out)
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

static bool witness_hex(const char *text, uint32_t *out)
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

static bool witness_number(const char *text, uint32_t maximum, uint32_t *out)
{
    uint64_t value;
    if (!witness_decimal(text, maximum, &value)) return false;
    *out = (uint32_t)value;
    return true;
}

static bool witness_lower_hex64(const char *text)
{
    size_t index;
    if (text == NULL || strlen(text) != 64u) return false;
    for (index = 0u; index < 64u; ++index) {
        const char c = text[index];
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    }
    return true;
}

static bool witness_label_valid(const char *text)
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

static bool witness_iwram_span(uint32_t address, uint32_t length)
{
    return address >= WITNESS_IWRAM_BASE && address < WITNESS_IWRAM_END &&
           length <= WITNESS_IWRAM_END - address;
}

static bool witness_rom_word(uint32_t address)
{
    return (address & 3u) == 0u && address >= WITNESS_ROM_BASE &&
           address < WITNESS_ROM_END;
}

/* Returns NULL when valid, otherwise the offending argument name. */
static const char *witness_parse(int argc, char **argv, witness_args *args)
{
    bool seen[14] = { false };
    static const char *const names[14] = {
        "--rom", "--image-sha256", "--events", "--first-epoch", "--epochs",
        "--blocks-address", "--blocks-size", "--block-size", "--bonusx-offset",
        "--ret-menu", "--ret-game", "--stack-address", "--stack-length",
        "--label"
    };
    int index;
    unsigned n;
    memset(args, 0, sizeof(*args));
    for (index = 1; index < argc; index += 2) {
        unsigned which = 14u;
        const char *value;
        uint32_t number = 0u;
        for (n = 0u; n < 14u; ++n) {
            if (strcmp(argv[index], names[n]) == 0) which = n;
        }
        if (which == 14u) return "unknown";
        if (seen[which] || index + 1 >= argc) return names[which];
        seen[which] = true;
        value = argv[index + 1];
        switch (which) {
        case 0: args->rom = value; if (value[0] == '\0') return names[which]; break;
        case 1:
            if (!witness_lower_hex64(value)) return names[which];
            args->image_sha = value;
            break;
        case 2: args->events_text = value; break;
        case 3:
            if (!witness_number(value, WITNESS_EPOCH_MAX - 1u, &number)) return names[which];
            args->first_epoch = number;
            break;
        case 4:
            if (!witness_number(value, WITNESS_EPOCH_MAX, &number) || number < 1u) return names[which];
            args->epochs = number;
            break;
        case 5: if (!witness_hex(value, &args->blocks_address)) return names[which]; break;
        case 6: if (!witness_hex(value, &args->blocks_size)) return names[which]; break;
        case 7:
            if (!witness_number(value, 0x1000u, &number) || number < 1u) return names[which];
            args->block_size = number;
            break;
        case 8:
            if (!witness_number(value, 0x1000u, &number)) return names[which];
            args->bonusx_offset = number;
            break;
        case 9: if (!witness_hex(value, &args->ret_menu)) return names[which]; break;
        case 10: if (!witness_hex(value, &args->ret_game)) return names[which]; break;
        case 11: if (!witness_hex(value, &args->stack_address)) return names[which]; break;
        case 12:
            if (!witness_number(value, WITNESS_STACK_MAX, &number)) return names[which];
            args->stack_length = number;
            break;
        default:
            if (!witness_label_valid(value)) return names[which];
            args->label = value;
            break;
        }
    }
    for (n = 0u; n < 14u; ++n) {
        if (!seen[n]) return names[n];
    }
    if (args->first_epoch + args->epochs > WITNESS_EPOCH_MAX) return "--epochs";
    if (!witness_iwram_span(args->blocks_address, args->blocks_size) ||
        args->blocks_size == 0u || args->blocks_size > WITNESS_BLOCKS_MAX ||
        args->blocks_size % args->block_size != 0u) return "--blocks-size";
    if (args->bonusx_offset > args->block_size ||
        args->block_size - args->bonusx_offset < 2u) return "--bonusx-offset";
    if (!witness_rom_word(args->ret_menu)) return "--ret-menu";
    if (!witness_rom_word(args->ret_game)) return "--ret-game";
    if ((args->stack_address & 3u) != 0u ||
        !witness_iwram_span(args->stack_address, args->stack_length) ||
        args->stack_length == 0u || (args->stack_length & 3u) != 0u) {
        return "--stack-length";
    }
    return NULL;
}

/* Parses the events text into a timeline and the canonical digest text. */
static const char *witness_events(const char *text, gbl_input_event *events,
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
        if (!witness_decimal(cycle_text, UINT64_MAX, &cycle) ||
            !witness_decimal(mask_text, WITNESS_MASK_MAX, &mask)) return "--events";
        if (count >= WITNESS_EVENTS_MAX) return "--events";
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

static bool witness_read_rom(const char *path, uint8_t **bytes_out,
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
        (uintmax_t)info.st_size < (uintmax_t)WITNESS_ROM_MIN ||
        (uintmax_t)info.st_size > (uintmax_t)WITNESS_ROM_MAX ||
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

static void *witness_allocate(void *context, size_t size)
{
    (void)context;
    return malloc(size);
}

static void witness_release(void *context, void *pointer, size_t size)
{
    (void)context;
    (void)size;
    free(pointer);
}

static void witness_json_string(const char *text)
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

static unsigned witness_count_word(const uint8_t *window, uint32_t length,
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

int main(int argc, char **argv)
{
    witness_args args;
    const char *bad;
    gbl_input_event events[GBL_INPUT_EVENT_CAPACITY];
    size_t event_count = 0u;
    char canonical[GBL_INPUT_EVENT_CAPACITY * 40u];
    char events_sha[GBL_SHA256_HEX_CAPACITY];
    char rom_sha[GBL_SHA256_HEX_CAPACITY];
    uint8_t *rom = NULL;
    size_t rom_length = 0u;
    int refusal = 0;
    const gbl_allocator allocator = { NULL, witness_allocate, witness_release };
    gbl_machine *machine;
    gbl_load_result loaded;
    witness_sample samples[WITNESS_EPOCH_MAX];
    uint8_t blocks[WITNESS_BLOCKS_MAX];
    uint8_t stack[WITNESS_STACK_MAX];
    uint8_t combined[WITNESS_BLOCKS_MAX + WITNESS_STACK_MAX];
    gbl_run_result last_result;
    unsigned sample_index;
    unsigned epoch;

    memset(&last_result, 0, sizeof(last_result));
    if (argc < 2) return witness_usage("usage");
    if ((argc - 1) % 2 != 0) return witness_usage("usage");
    bad = witness_parse(argc, argv, &args);
    if (bad != NULL) return witness_usage(bad);
    bad = witness_events(args.events_text, events, &event_count, canonical,
                         sizeof(canonical));
    if (bad != NULL) return witness_usage(bad);
    if (!gbl_sha256_span((const uint8_t *)canonical, strlen(canonical), events_sha)) {
        return witness_refuse("run-failed");
    }

    if (!witness_read_rom(args.rom, &rom, &rom_length, &refusal)) {
        return witness_refuse(refusal == 1 ? "rom-open-refused" : "rom-shape-refused");
    }
    if (!gbl_sha256_span(rom, rom_length, rom_sha) ||
        strcmp(rom_sha, args.image_sha) != 0) {
        free(rom);
        return witness_refuse("image-sha-mismatch");
    }
    machine = calloc(1u, sizeof(*machine));
    if (machine == NULL) {
        free(rom);
        return witness_refuse("machine-initialize-or-load-failed");
    }
    if (gbl_machine_init(machine, &allocator) != GBL_BUS_STATUS_OK) {
        free(machine);
        free(rom);
        return witness_refuse("machine-initialize-or-load-failed");
    }
    loaded = gbl_load_rom(machine, rom, rom_length);
    free(rom);
    if (loaded.status != GBL_LOAD_STATUS_OK) {
        gbl_machine_dispose(machine);
        free(machine);
        return witness_refuse("machine-initialize-or-load-failed");
    }
    if (gbl_machine_set_input_timeline(machine, events, event_count) !=
        GBL_TIME_STATUS_OK) {
        gbl_machine_dispose(machine);
        free(machine);
        return witness_refuse("input-timeline-refused");
    }

    for (sample_index = 0u; sample_index < args.epochs; ++sample_index) {
        witness_sample *sample = &samples[sample_index];
        uint64_t deadline;
        uint64_t slack = 0u;
        const char *failure = NULL;
        uint32_t block;
        epoch = args.first_epoch + sample_index;
        deadline = (uint64_t)epoch * GBL_PPU_FRAME_CYCLES +
                   WITNESS_COMPLETION_OFFSET + WITNESS_SAMPLE_MARGIN;
        while (machine->master_cycles < deadline) {
            gbl_run_options options = { 0 };
            gbl_run_status status;
            options.cycle_budget = deadline - machine->master_cycles + slack;
            status = gbl_cpu_run(machine, &options, &last_result);
            if (status != GBL_RUN_STATUS_OK ||
                last_result.termination == GBL_RUN_STOPPED) {
                failure = "guest-stopped";
                break;
            }
            if (last_result.cycles == 0u) {
                /* A budget below the next unit consumes nothing: widen it. */
                if (slack >= WITNESS_SLACK_MAX) {
                    failure = "run-failed";
                    break;
                }
                ++slack;
            }
        }
        if (failure == NULL &&
            (gbl_machine_peek(machine, args.blocks_address, blocks,
                              args.blocks_size) != GBL_PEEK_STATUS_OK ||
             gbl_machine_peek(machine, args.stack_address, stack,
                              args.stack_length) != GBL_PEEK_STATUS_OK)) {
            failure = "peek-failed";
        }
        if (failure != NULL) {
            gbl_machine_dispose(machine);
            free(machine);
            return witness_refuse(failure);
        }
        memcpy(combined, blocks, args.blocks_size);
        memcpy(combined + args.blocks_size, stack, args.stack_length);
        sample->epoch = epoch;
        sample->deadline = deadline;
        sample->cycle = machine->master_cycles;
        sample->capture_state = (unsigned)machine->ppu.capture_state;
        sample->menu_ret_count = witness_count_word(stack, args.stack_length,
                                                    args.ret_menu);
        sample->game_ret_count = witness_count_word(stack, args.stack_length,
                                                    args.ret_game);
        sample->blocks_total = args.blocks_size / args.block_size;
        sample->blocks_bonusx_nonzero = 0u;
        for (block = 0u; block < sample->blocks_total; ++block) {
            const uint8_t *word = blocks + (size_t)block * args.block_size +
                                  args.bonusx_offset;
            if ((word[0] | word[1]) != 0u) ++sample->blocks_bonusx_nonzero;
        }
        if (!gbl_sha256_span(combined, args.blocks_size + args.stack_length,
                             sample->ram_sha) ||
            !gbl_sha256_span(machine->video_frame, sizeof(machine->video_frame),
                             sample->frame_sha)) {
            gbl_machine_dispose(machine);
            free(machine);
            return witness_refuse("run-failed");
        }
    }

    printf("{\"schema\":\"gamebloke.rkanoid-witness-run/1\",\"label\":\"%s\","
           "\"image_sha256\":\"%s\",\"first_epoch\":%u,\"epochs\":%u,"
           "\"events\":", args.label, rom_sha, args.first_epoch, args.epochs);
    witness_json_string(args.events_text);
    printf(",\"events_sha256\":\"%s\",\"final_cycles\":%" PRIu64
           ",\"last_termination\":%u,\"last_reason\":%u,"
           "\"stop\":\"samples-complete\",\"samples\":[",
           events_sha, machine->master_cycles,
           (unsigned)last_result.termination, (unsigned)last_result.reason);
    for (sample_index = 0u; sample_index < args.epochs; ++sample_index) {
        const witness_sample *sample = &samples[sample_index];
        printf("%s{\"epoch\":%u,\"deadline\":%" PRIu64 ",\"cycle\":%" PRIu64
               ",\"capture_state\":%u,\"menu_ret_count\":%u,"
               "\"game_ret_count\":%u,\"blocks_total\":%u,"
               "\"blocks_bonusx_nonzero\":%u,\"ram_sha256\":\"%s\","
               "\"frame_sha256\":\"%s\"}",
               sample_index == 0u ? "" : ",", sample->epoch, sample->deadline,
               sample->cycle, sample->capture_state, sample->menu_ret_count,
               sample->game_ret_count, sample->blocks_total,
               sample->blocks_bonusx_nonzero, sample->ram_sha, sample->frame_sha);
    }
    printf("]}\n");
    gbl_machine_dispose(machine);
    free(machine);
    return 0;
}
