#include "gamebloke/gamebloke.h"
#include "audio_internal.h"
#include "libretro.h"
#include "progress_observer.h"
#include "stop_record.h"

#include <inttypes.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define GBL_RETRO_ROM_MAX ((size_t)UINT32_C(0x02000000))
#define GBL_RETRO_FRAME_PIXELS ((size_t)GBL_PPU_WIDTH * GBL_PPU_VISIBLE_LINES)
#define GBL_RETRO_AUDIO_QUEUE_FRAMES 8192u
#define GBL_RETRO_PROGRESS_REPORT_MAX 32u
#define GBL_RETRO_PRESSED_START UINT16_C(0x0008)

static retro_environment_t gbl_retro_environment;
static retro_video_refresh_t gbl_retro_video;
static retro_audio_sample_t gbl_retro_audio_sample;
static retro_audio_sample_batch_t gbl_retro_audio_batch;
static retro_input_poll_t gbl_retro_input_poll;
static retro_input_state_t gbl_retro_input_state;
static retro_log_printf_t gbl_retro_log;
static gbl_machine *gbl_retro_machine;
static uint32_t gbl_retro_pixels[GBL_RETRO_FRAME_PIXELS];
static uint64_t gbl_retro_next_deadline;
static bool gbl_retro_pixel_format_ready;
static bool gbl_retro_can_dupe;
static bool gbl_retro_loaded;
static bool gbl_retro_have_frame;
static bool gbl_retro_terminal_reported;
static bool gbl_retro_delivery_marker_reported;
static bool gbl_retro_complete_marker_reported;
static uint32_t gbl_retro_hle_mask;
static uint64_t gbl_retro_run_index;
static int16_t gbl_retro_audio_queue[GBL_RETRO_AUDIO_QUEUE_FRAMES * 2u];
static int16_t gbl_retro_audio_batch_buffer[
    GBL_RETRO_AUDIO_QUEUE_FRAMES * 2u];
static uint8_t gbl_retro_audio_capture_bytes[GBL_AUDIO_MAX_CAPTURE_BYTES];
static uint8_t gbl_retro_audio_staging[GBL_AUDIO_MAX_CAPTURE_BYTES];
static size_t gbl_retro_audio_queue_read;
static size_t gbl_retro_audio_queue_count;
static bool gbl_retro_audio_overflow_reported;
static bool gbl_retro_audio_invalid_batch_reported;
static bool gbl_retro_audio_capture_failure_reported;
/* Opt-in bounded progress report. Nothing below is read while it is off. */
static bool gbl_retro_progress_enabled;
static gbl_progress_observer gbl_retro_progress;
static bool gbl_retro_progress_window_open;
static bool gbl_retro_progress_window_seen;
static bool gbl_retro_progress_start_held;
static bool gbl_retro_progress_stopped;
static unsigned gbl_retro_progress_reports;

/* First-stop diagnostics: the stop-kind, mode, time-status, and SWI-decode
 * vocabulary lives in the shared stop headers so the log line and the runner
 * result cannot drift. The log's own exception rendering stays hyphenated. */
static const char *gbl_retro_exception_name(gbl_exception_kind kind)
{
    switch (kind) {
    case GBL_EXCEPTION_NONE: return "none";
    case GBL_EXCEPTION_RESET: return "reset";
    case GBL_EXCEPTION_UNDEFINED: return "undefined";
    case GBL_EXCEPTION_SWI: return "swi";
    case GBL_EXCEPTION_PREFETCH_ABORT: return "prefetch-abort";
    case GBL_EXCEPTION_DATA_ABORT: return "data-abort";
    case GBL_EXCEPTION_IRQ: return "irq";
    case GBL_EXCEPTION_FIQ: return "fiq";
    case GBL_EXCEPTION_COPROCESSOR: return "coprocessor";
    default: return "unknown";
    }
}

static void *gbl_retro_allocate(void *context, size_t size)
{
    (void)context;
    return malloc(size);
}

static void gbl_retro_release(void *context, void *pointer, size_t size)
{
    (void)context;
    (void)size;
    free(pointer);
}

static struct retro_input_descriptor gbl_retro_input_descriptors[] = {
    { 0u, RETRO_DEVICE_JOYPAD, 0u, RETRO_DEVICE_ID_JOYPAD_A, "GBA A" },
    { 0u, RETRO_DEVICE_JOYPAD, 0u, RETRO_DEVICE_ID_JOYPAD_B, "GBA B" },
    { 0u, RETRO_DEVICE_JOYPAD, 0u, RETRO_DEVICE_ID_JOYPAD_SELECT, "Select" },
    { 0u, RETRO_DEVICE_JOYPAD, 0u, RETRO_DEVICE_ID_JOYPAD_START, "Start" },
    { 0u, RETRO_DEVICE_JOYPAD, 0u, RETRO_DEVICE_ID_JOYPAD_RIGHT, "Right" },
    { 0u, RETRO_DEVICE_JOYPAD, 0u, RETRO_DEVICE_ID_JOYPAD_LEFT, "Left" },
    { 0u, RETRO_DEVICE_JOYPAD, 0u, RETRO_DEVICE_ID_JOYPAD_UP, "Up" },
    { 0u, RETRO_DEVICE_JOYPAD, 0u, RETRO_DEVICE_ID_JOYPAD_DOWN, "Down" },
    { 0u, RETRO_DEVICE_JOYPAD, 0u, RETRO_DEVICE_ID_JOYPAD_R, "GBA R" },
    { 0u, RETRO_DEVICE_JOYPAD, 0u, RETRO_DEVICE_ID_JOYPAD_L, "GBA L" },
    { 0u, 0u, 0u, 0u, NULL }
};

static struct retro_core_option_v2_definition gbl_retro_option_defs[] = {
    {
        "gamebloke_hle",
        "HLE services",
        "HLE services",
        "Install the project-selected HLE service mask after load; not Nintendo BIOS emulation. Restart content after changing.",
        "Install the project-selected HLE service mask after load; not Nintendo BIOS emulation. Restart content after changing.",
        NULL,
        {
            { "agb-hle", "agb-hle (HLE services)" },
            { "none", "None (BIOS-none)" },
            { NULL, NULL }
        },
        "agb-hle"
    },
    {
        "gamebloke_progress",
        "Progress report",
        "Progress report",
        "Log bounded guest progress and frame delivery for diagnosis. Restart content after changing.",
        "Log bounded guest progress and frame delivery for diagnosis. Restart content after changing.",
        NULL,
        {
            { "disabled", "Disabled" },
            { "enabled", "Enabled" },
            { NULL, NULL }
        },
        "disabled"
    },
    { 0 }
};

static struct retro_core_options_v2 gbl_retro_options = {
    NULL,
    gbl_retro_option_defs
};

static struct retro_variable gbl_retro_variables[] = {
    { "gamebloke_hle", "HLE services; agb-hle|none" },
    { "gamebloke_progress", "Progress report; disabled|enabled" },
    { NULL, NULL }
};

static void gbl_retro_register_hle_option(retro_environment_t callback)
{
    unsigned version = 0u;

    if (callback == NULL) return;
    if (!callback(RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION, &version)) {
        version = 0u;
    }
    if (version >= 2u) {
        (void)callback(RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2,
                       &gbl_retro_options);
    } else {
        (void)callback(RETRO_ENVIRONMENT_SET_VARIABLES,
                       gbl_retro_variables);
    }
}

static bool gbl_retro_hle_option_mask(uint32_t *mask_out)
{
    struct retro_variable variable = { "gamebloke_hle", NULL };
    const char *value = NULL;

    *mask_out = 0u;
    if (gbl_retro_environment == NULL) return true;
    if (gbl_retro_environment(RETRO_ENVIRONMENT_GET_VARIABLE, &variable)) {
        value = variable.value;
    }
    if (value == NULL || value[0] == '\0') {
        /* The release default is the HLE path; an explicit "none" still
         * selects the byte-identical mask-0 delivery path. */
        *mask_out = GBL_HLE_SERVICE_MASK_ALL;
        return true;
    }
    if (strcmp(value, "none") == 0) {
        *mask_out = 0u;
        return true;
    }
    if (strcmp(value, "agb-hle") == 0) {
        *mask_out = GBL_HLE_SERVICE_MASK_ALL;
        return true;
    }
    return false;
}

/* Any value but "enabled" means off; the option never refuses a load. */
static bool gbl_retro_progress_option(void)
{
    struct retro_variable variable = { "gamebloke_progress", NULL };

    return gbl_retro_environment != NULL &&
           gbl_retro_environment(RETRO_ENVIRONMENT_GET_VARIABLE, &variable) &&
           variable.value != NULL && strcmp(variable.value, "enabled") == 0;
}

static void gbl_retro_message(enum retro_log_level level, const char *format,
                              ...)
{
    char message[256];
    va_list arguments;
    va_start(arguments, format);
    (void)vsnprintf(message, sizeof(message), format, arguments);
    va_end(arguments);
    if (gbl_retro_log != NULL) {
        gbl_retro_log(level, "%s", message);
    } else if (gbl_retro_environment != NULL) {
        struct retro_message notice = { message, 120u };
        (void)gbl_retro_environment(RETRO_ENVIRONMENT_SET_MESSAGE, &notice);
    }
}

/* On-screen stop notice. It is a direct environment call, not routed through
 * gbl_retro_message, so the message is attempted even when a log interface is
 * installed: the player needs the on-screen copy in addition to the log line.
 * The text is always a constant selected by stop class; it never carries a
 * title, filename, path, digest, or address. */
static void gbl_retro_notice(const char *text)
{
    struct retro_message notice;

    if (text == NULL || gbl_retro_environment == NULL) return;
    notice.msg = text;
    notice.frames = 300u;
    (void)gbl_retro_environment(RETRO_ENVIRONMENT_SET_MESSAGE, &notice);
}

/* Fixed per-class text for the on-screen stop notice. The time status is
 * checked first so a DMA time refusal is named even when the CPU stop reason
 * is none. Every other value gets one generic fallback. */
static const char *gbl_retro_stop_notice(gbl_cpu_stop_reason reason,
                                         gbl_time_status time_status)
{
    switch (time_status) {
    case GBL_TIME_STATUS_DMA_UNIT_REFUSAL:
    case GBL_TIME_STATUS_DMA_UNSUPPORTED:
    case GBL_TIME_STATUS_DMA_EVENT_DISPATCH_LIMIT:
    case GBL_TIME_STATUS_DMA_INVALID_ARGUMENT:
    case GBL_TIME_STATUS_DMA_ALLOCATION:
        return "Gamebloke stopped: time refusal (DMA)";
    default:
        break;
    }
    switch (reason) {
    case GBL_CPU_STOP_SWI_NO_BIOS:
    case GBL_CPU_STOP_UNSUPPORTED_HLE_SWI:
        return "Gamebloke stopped: unsupported SWI";
    case GBL_CPU_STOP_COPROCESSOR_NO_BIOS:
        return "Gamebloke stopped: unsupported coprocessor";
    default:
        return "Gamebloke stopped: see the log";
    }
}

/* A new guest timeline: master cycles and capture epochs restart at zero. */
static void gbl_retro_progress_restart(void)
{
    gbl_progress_init(&gbl_retro_progress, 0u);
    gbl_retro_progress_window_open = false;
    gbl_retro_progress_stopped = false;
}

static void gbl_retro_progress_clear(void)
{
    gbl_retro_progress_restart();
    gbl_retro_progress_enabled = false;
    gbl_retro_progress_window_seen = false;
    gbl_retro_progress_start_held = false;
    gbl_retro_progress_reports = 0u;
}

/* A progress line goes to the log only, never to the screen. It is cut to
 * stay under 255 characters; frame counts of up to six digits fit. */
static void gbl_retro_progress_line(const char *format, ...)
{
    char line[255];
    va_list arguments;

    va_start(arguments, format);
    (void)vsnprintf(line, sizeof(line), format, arguments);
    va_end(arguments);
    gbl_retro_log(RETRO_LOG_INFO, "%s\n", line);
}

static const char *gbl_retro_progress_number(char (*text)[24], bool present,
                                             uint64_t value)
{
    if (!present) return "null";
    (void)snprintf(*text, sizeof(*text), "%" PRIu64, value);
    return *text;
}

/* Three lines of numbers and fixed words. The member meanings match the
 * runner's progress result; frame fields are relative to the anchor frame
 * unless named absolute. */
static void gbl_retro_progress_report(void)
{
    const gbl_progress_observer *progress = &gbl_retro_progress;
    const uint64_t anchor_frame = progress->anchor_frame_epoch;
    const uint64_t cycles =
        progress->last_cycle > progress->anchor_cycle
            ? progress->last_cycle - progress->anchor_cycle
            : UINT64_C(0);
    const bool uniform_at_end =
        progress->has_publication && progress->final_uniform;
    const gbl_progress_end end =
        gbl_retro_progress_stopped ? GBL_PROGRESS_END_NAMED_STOP
        : gbl_retro_terminal_reported ? GBL_PROGRESS_END_OTHER
                                      : GBL_PROGRESS_END_BOUND;
    const char *reason = NULL;
    const char *class_name = gbl_progress_class_name(gbl_progress_classify(
        progress, end, progress->last_cycle, &reason));
    char first[24];
    char second[24];

    if (gbl_retro_log == NULL ||
        gbl_retro_progress_reports >= GBL_RETRO_PROGRESS_REPORT_MAX) {
        return;
    }
    ++gbl_retro_progress_reports;
    gbl_retro_progress_line(
        "Gamebloke progress: class=%s%s%s scope=within-bound"
        " window_frames=%" PRIu64 " guest_frames=%" PRIu64
        " guest_cycles=%" PRIu64,
        class_name != NULL ? class_name : "null",
        reason != NULL ? " reason=" : "", reason != NULL ? reason : "",
        cycles / GBL_PROGRESS_FRAME_CYCLES,
        gbl_progress_frames_completed(progress), cycles);
    gbl_retro_progress_line(
        "Gamebloke progress: published=%" PRIu64 " unsampled=%" PRIu64
        " new_content=%" PRIu64 " black_onset=%s final_uniform=%s"
        " final_uniform_since=%s static_possible=%s"
        " long_load_not_excluded=%s bad_video_mode=%s invalid_mask=%" PRIu32
        " audio_tearing=unmeasured",
        progress->published, progress->unsampled,
        gbl_progress_new_content(progress),
        gbl_retro_progress_number(&first, progress->has_onset,
            progress->onset_frame_epoch - anchor_frame),
        !progress->has_publication ? "null"
            : progress->final_uniform ? "true" : "false",
        gbl_retro_progress_number(&second, uniform_at_end,
            progress->uniform_since_frame_epoch - anchor_frame),
        gbl_progress_static_screen_possible(progress) ? "true" : "false",
        gbl_progress_long_load_not_excluded(progress) ? "true" : "false",
        progress->invalid_reason_mask != 0u ? "true" : "false",
        progress->invalid_reason_mask);
    gbl_retro_progress_line(
        "Gamebloke progress: sustained_blank.min_frames=%" PRIu64
        " sustained_blank.reached=%s sustained_blank.onset_frame=%s"
        " sustained_blank.onset_frame_absolute=%s"
        " sustained_blank.new_content_after=%" PRIu64,
        progress->blank_min_frames,
        progress->sustained_reached ? "true" : "false",
        gbl_retro_progress_number(&first, progress->sustained_reached,
            progress->sustained_onset_frame_epoch - anchor_frame),
        gbl_retro_progress_number(&second, progress->sustained_reached,
            progress->sustained_onset_frame_epoch),
        progress->new_content_after);
}

/* A Start rising edge opens a new window at the current cycle. After a named
 * stop the guest cannot advance, so there is nothing for a window to observe. */
static void gbl_retro_progress_input(uint16_t pressed, uint64_t machine_cycle)
{
    const bool held = (pressed & GBL_RETRO_PRESSED_START) != 0u;

    if (!gbl_retro_progress_enabled) return;
    if (held && !gbl_retro_progress_start_held &&
        !gbl_retro_progress_stopped) {
        gbl_progress_set_anchor(&gbl_retro_progress, machine_cycle);
        gbl_retro_progress_window_open = true;
        gbl_retro_progress_window_seen = true;
    }
    gbl_retro_progress_start_held = held;
}

/* Once per retro_run. A named stop reports and closes the window; otherwise an
 * open window reports when the schedule is due. */
static void gbl_retro_progress_observe(bool named_stop)
{
    if (!gbl_retro_progress_enabled) return;
    gbl_progress_observe(&gbl_retro_progress, gbl_retro_machine);
    if (named_stop) {
        gbl_retro_progress_stopped = true;
        gbl_retro_progress_report();
        gbl_retro_progress_window_open = false;
    } else if (gbl_retro_progress_window_open &&
               gbl_progress_report_due(&gbl_retro_progress)) {
        gbl_retro_progress_report();
    }
}

/* Unload and reset close an open window over the cycles actually observed. */
static void gbl_retro_progress_close(void)
{
    if (gbl_retro_progress_window_open) {
        gbl_retro_progress_report();
        gbl_retro_progress_window_open = false;
    }
}

/* At unload only: the option was on but no Start press opened a window and no
 * stop reported, so say so once rather than leave the log silent. */
static void gbl_retro_progress_no_start(void)
{
    if (!gbl_retro_progress_enabled || gbl_retro_progress_window_seen ||
        gbl_retro_progress_stopped || gbl_retro_progress_reports != 0u ||
        gbl_retro_log == NULL) {
        return;
    }
    ++gbl_retro_progress_reports;
    gbl_retro_progress_line(
        "Gamebloke progress: class=null reason=no-start scope=within-bound"
        " window_frames=0 guest_frames=0 guest_cycles=0");
}

static void gbl_retro_audio_clear(bool new_session)
{
    gbl_retro_audio_queue_read = 0u;
    gbl_retro_audio_queue_count = 0u;
    memset(gbl_retro_audio_queue, 0, sizeof(gbl_retro_audio_queue));
    memset(gbl_retro_audio_batch_buffer, 0,
           sizeof(gbl_retro_audio_batch_buffer));
    memset(gbl_retro_audio_capture_bytes, 0,
           sizeof(gbl_retro_audio_capture_bytes));
    memset(gbl_retro_audio_staging, 0, sizeof(gbl_retro_audio_staging));
    if (new_session) {
        gbl_retro_audio_overflow_reported = false;
        gbl_retro_audio_invalid_batch_reported = false;
        gbl_retro_audio_capture_failure_reported = false;
    }
}

static int16_t gbl_retro_decode_s16le(const uint8_t *bytes)
{
    const uint16_t encoded = (uint16_t)((uint16_t)bytes[0] |
        ((uint16_t)bytes[1] << 8u));
    const int32_t signed_value = encoded <= (uint16_t)INT16_MAX
        ? (int32_t)encoded : (int32_t)encoded - INT32_C(65536);

    return (int16_t)signed_value;
}

static void gbl_retro_audio_queue_push(int16_t left, int16_t right)
{
    size_t write_index;
    if (gbl_retro_audio_queue_count >= GBL_RETRO_AUDIO_QUEUE_FRAMES) {
        gbl_retro_audio_queue_read =
            (gbl_retro_audio_queue_read + 1u) %
            (size_t)GBL_RETRO_AUDIO_QUEUE_FRAMES;
        --gbl_retro_audio_queue_count;
        if (!gbl_retro_audio_overflow_reported) {
            gbl_retro_message(RETRO_LOG_WARN,
                "Gamebloke audio queue full; dropping oldest samples.");
            gbl_retro_audio_overflow_reported = true;
        }
    }
    write_index = (gbl_retro_audio_queue_read +
                   gbl_retro_audio_queue_count) %
                  (size_t)GBL_RETRO_AUDIO_QUEUE_FRAMES;
    gbl_retro_audio_queue[write_index * 2u] = left;
    gbl_retro_audio_queue[write_index * 2u + 1u] = right;
    ++gbl_retro_audio_queue_count;
}

static void gbl_retro_audio_queue_capture(const gbl_audio_capture *capture)
{
    size_t offset;
    if (capture == NULL) return;
    for (offset = 0u; offset + GBL_AUDIO_FRAME_BYTES <= capture->bytes_written;
         offset += GBL_AUDIO_FRAME_BYTES) {
        const uint8_t *sample = gbl_retro_audio_capture_bytes + offset;
        gbl_retro_audio_queue_push(gbl_retro_decode_s16le(sample),
                                   gbl_retro_decode_s16le(sample + 2u));
    }
}

static void gbl_retro_audio_queue_consume(size_t frames)
{
    if (frames > gbl_retro_audio_queue_count) return;
    gbl_retro_audio_queue_read =
        (gbl_retro_audio_queue_read + frames) %
        (size_t)GBL_RETRO_AUDIO_QUEUE_FRAMES;
    gbl_retro_audio_queue_count -= frames;
    if (gbl_retro_audio_queue_count == 0u) gbl_retro_audio_queue_read = 0u;
}

static void gbl_retro_audio_deliver(void)
{
    size_t index;

    if (gbl_retro_audio_batch != NULL) {
        size_t accepted;
        for (index = 0u; index < gbl_retro_audio_queue_count; ++index) {
            const size_t queue_index =
                (gbl_retro_audio_queue_read + index) %
                (size_t)GBL_RETRO_AUDIO_QUEUE_FRAMES;
            gbl_retro_audio_batch_buffer[index * 2u] =
                gbl_retro_audio_queue[queue_index * 2u];
            gbl_retro_audio_batch_buffer[index * 2u + 1u] =
                gbl_retro_audio_queue[queue_index * 2u + 1u];
        }
        if (gbl_retro_audio_queue_count == 0u) return;
        accepted = gbl_retro_audio_batch(gbl_retro_audio_batch_buffer,
                                         gbl_retro_audio_queue_count);
        if (accepted > gbl_retro_audio_queue_count) {
            if (!gbl_retro_audio_invalid_batch_reported) {
                gbl_retro_message(RETRO_LOG_WARN,
                    "Gamebloke ignored an audio batch callback that over-consumed its input.");
                gbl_retro_audio_invalid_batch_reported = true;
            }
            return;
        }
        gbl_retro_audio_queue_consume(accepted);
        return;
    }
    if (gbl_retro_audio_sample != NULL) {
        while (gbl_retro_audio_queue_count != 0u) {
            const size_t read_index = gbl_retro_audio_queue_read;
            const int16_t left = gbl_retro_audio_queue[read_index * 2u];
            const int16_t right = gbl_retro_audio_queue[read_index * 2u + 1u];
            gbl_retro_audio_sample(left, right);
            gbl_retro_audio_queue_consume(1u);
        }
        return;
    }
    gbl_retro_audio_queue_read = 0u;
    gbl_retro_audio_queue_count = 0u;
}

static bool gbl_retro_machine_create(void)
{
    const gbl_allocator allocator = {
        NULL, gbl_retro_allocate, gbl_retro_release
    };
    if (gbl_retro_machine != NULL) return true;
    gbl_retro_machine = calloc(1u, sizeof(*gbl_retro_machine));
    if (gbl_retro_machine == NULL) return false;
    if (gbl_machine_init(gbl_retro_machine, &allocator) != GBL_BUS_STATUS_OK) {
        free(gbl_retro_machine);
        gbl_retro_machine = NULL;
        return false;
    }
    return true;
}

static void gbl_retro_machine_destroy(void)
{
    if (gbl_retro_machine != NULL) {
        gbl_machine_dispose(gbl_retro_machine);
        free(gbl_retro_machine);
        gbl_retro_machine = NULL;
    }
    gbl_retro_loaded = false;
    gbl_retro_next_deadline = (uint64_t)GBL_PPU_VISIBLE_LINES *
                              GBL_PPU_LINE_CYCLES;
    gbl_retro_have_frame = false;
    gbl_retro_terminal_reported = false;
    gbl_retro_hle_mask = 0u;
    gbl_retro_run_index = 0u;
    memset(gbl_retro_pixels, 0, sizeof(gbl_retro_pixels));
    gbl_retro_audio_clear(true);
    gbl_retro_progress_clear();
}

static uint8_t gbl_retro_expand_5(uint16_t component)
{
    return (uint8_t)((component << 3u) | (component >> 2u));
}

static bool gbl_retro_copy_completed_frame(void)
{
    size_t index;
    const uint8_t *source;

    if (gbl_retro_machine == NULL ||
        gbl_retro_machine->ppu.capture_state != GBL_VIDEO_CAPTURE_VALID ||
        gbl_retro_machine->ppu.captured_rows != GBL_PPU_VISIBLE_LINES) {
        return false;
    }
    source = gbl_retro_machine->video_frame;
    for (index = 0u; index < GBL_RETRO_FRAME_PIXELS; ++index) {
        const size_t byte_index = index * 2u;
        const uint16_t bgr555 = (uint16_t)(source[byte_index] |
            ((uint16_t)source[byte_index + 1u] << 8u));
        const uint8_t red = gbl_retro_expand_5((uint16_t)(bgr555 & 31u));
        const uint8_t green = gbl_retro_expand_5(
            (uint16_t)((bgr555 >> 5u) & 31u));
        const uint8_t blue = gbl_retro_expand_5(
            (uint16_t)((bgr555 >> 10u) & 31u));
        gbl_retro_pixels[index] = ((uint32_t)red << 16u) |
                                  ((uint32_t)green << 8u) | blue;
    }
    gbl_retro_have_frame = true;
    return true;
}

static void gbl_retro_record_video_delivery(bool copied_complete_frame,
                                           bool duplicate)
{
    if (gbl_retro_log == NULL || !gbl_retro_loaded) return;
    if (!gbl_retro_delivery_marker_reported) {
        gbl_retro_log(RETRO_LOG_DEBUG,
            "Gamebloke marker video-delivery type=%s\n",
            copied_complete_frame ? "fresh" :
            (duplicate ? "duplicate" : "incomplete"));
        gbl_retro_delivery_marker_reported = true;
    }
    if (copied_complete_frame && !gbl_retro_complete_marker_reported) {
        gbl_retro_log(RETRO_LOG_DEBUG,
            "Gamebloke marker complete-frame type=fresh\n");
        gbl_retro_complete_marker_reported = true;
    }
}

static uint16_t gbl_retro_sample_buttons(void)
{
    static const unsigned ids[10] = {
        RETRO_DEVICE_ID_JOYPAD_A, RETRO_DEVICE_ID_JOYPAD_B,
        RETRO_DEVICE_ID_JOYPAD_SELECT, RETRO_DEVICE_ID_JOYPAD_START,
        RETRO_DEVICE_ID_JOYPAD_RIGHT, RETRO_DEVICE_ID_JOYPAD_LEFT,
        RETRO_DEVICE_ID_JOYPAD_UP, RETRO_DEVICE_ID_JOYPAD_DOWN,
        RETRO_DEVICE_ID_JOYPAD_R, RETRO_DEVICE_ID_JOYPAD_L
    };
    uint16_t pressed = 0u;
    unsigned index;

    if (gbl_retro_input_state == NULL) return 0u;
    for (index = 0u; index < 10u; ++index) {
        if (gbl_retro_input_state(0u, RETRO_DEVICE_JOYPAD, 0u, ids[index]) != 0) {
            pressed |= (uint16_t)(1u << index);
        }
    }
    return pressed;
}

RETRO_API void retro_set_environment(retro_environment_t callback)
{
    struct retro_log_callback log_callback = { 0 };
    enum retro_pixel_format pixel_format = RETRO_PIXEL_FORMAT_XRGB8888;
    bool can_dupe = false;

    gbl_retro_can_dupe = false;
    gbl_retro_environment = callback;
    if (callback == NULL) {
        gbl_retro_log = NULL;
        gbl_retro_pixel_format_ready = false;
        return;
    }
    gbl_retro_can_dupe =
        callback(RETRO_ENVIRONMENT_GET_CAN_DUPE, &can_dupe) && can_dupe;
    if (callback(RETRO_ENVIRONMENT_GET_LOG_INTERFACE, &log_callback)) {
        gbl_retro_log = log_callback.log;
    }
    /* RetroArch calls this again after load and refuses both queries then.
     * A late refusal must not erase what the early call obtained. */
    if (callback(RETRO_ENVIRONMENT_SET_PIXEL_FORMAT, &pixel_format)) {
        gbl_retro_pixel_format_ready = true;
    }
    if (!gbl_retro_pixel_format_ready) {
        gbl_retro_message(RETRO_LOG_ERROR,
                          "Gamebloke requires frontend XRGB8888 support.");
    }
    (void)callback(RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS,
                   gbl_retro_input_descriptors);
    gbl_retro_register_hle_option(callback);
}

RETRO_API void retro_set_video_refresh(retro_video_refresh_t callback)
{
    gbl_retro_video = callback;
}

RETRO_API void retro_set_audio_sample(retro_audio_sample_t callback)
{
    gbl_retro_audio_sample = callback;
}

RETRO_API void retro_set_audio_sample_batch(retro_audio_sample_batch_t callback)
{
    gbl_retro_audio_batch = callback;
}

RETRO_API void retro_set_input_poll(retro_input_poll_t callback)
{
    gbl_retro_input_poll = callback;
}

RETRO_API void retro_set_input_state(retro_input_state_t callback)
{
    gbl_retro_input_state = callback;
}

RETRO_API unsigned retro_api_version(void)
{
    return RETRO_API_VERSION;
}

RETRO_API void retro_get_system_info(struct retro_system_info *info)
{
    if (info == NULL) return;
    info->library_name = "Gamebloke";
    info->library_version = GBL_LIBRETRO_BUILD_VERSION;
    info->valid_extensions = "gba";
    info->need_fullpath = false;
    info->block_extract = false;
}

RETRO_API void retro_get_system_av_info(struct retro_system_av_info *info)
{
    if (info == NULL) return;
    info->geometry.base_width = GBL_PPU_WIDTH;
    info->geometry.base_height = GBL_PPU_VISIBLE_LINES;
    info->geometry.max_width = GBL_PPU_WIDTH;
    info->geometry.max_height = GBL_PPU_VISIBLE_LINES;
    info->geometry.aspect_ratio = (float)GBL_PPU_WIDTH /
                                  (float)GBL_PPU_VISIBLE_LINES;
    info->timing.fps = 16777216.0 / (double)GBL_PPU_FRAME_CYCLES;
    info->timing.sample_rate = 32768.0;
}

RETRO_API void retro_set_controller_port_device(unsigned port, unsigned device)
{
    (void)port;
    (void)device;
}

RETRO_API void retro_init(void)
{
    if (!gbl_retro_machine_create()) {
        gbl_retro_message(RETRO_LOG_ERROR, "Gamebloke could not allocate machine state.");
    }
}

RETRO_API void retro_deinit(void)
{
    gbl_retro_machine_destroy();
    gbl_retro_environment = NULL;
    gbl_retro_video = NULL;
    gbl_retro_audio_sample = NULL;
    gbl_retro_audio_batch = NULL;
    gbl_retro_input_poll = NULL;
    gbl_retro_input_state = NULL;
    gbl_retro_log = NULL;
    gbl_retro_pixel_format_ready = false;
    gbl_retro_can_dupe = false;
}

RETRO_API void retro_reset(void)
{
    if (gbl_retro_loaded && gbl_retro_machine != NULL) {
        gbl_retro_progress_close();
        gbl_retro_progress_restart();
        gbl_machine_reset(gbl_retro_machine);
        gbl_retro_audio_clear(false);
        gbl_retro_next_deadline = (uint64_t)GBL_PPU_VISIBLE_LINES *
                                  GBL_PPU_LINE_CYCLES;
        gbl_retro_have_frame = false;
        gbl_retro_terminal_reported = false;
        memset(gbl_retro_pixels, 0, sizeof(gbl_retro_pixels));
        if (gbl_retro_hle_mask != 0u) {
            if (gbl_machine_set_hle_services(gbl_retro_machine,
                                             gbl_retro_hle_mask) !=
                    GBL_TIME_STATUS_OK ||
                gbl_machine_apply_hle_boot_state(gbl_retro_machine) !=
                    GBL_TIME_STATUS_OK) {
                gbl_retro_message(RETRO_LOG_ERROR,
                    "Gamebloke HLE reset re-apply was refused; session marked terminal.");
                gbl_retro_terminal_reported = true;
            } else {
                gbl_retro_message(RETRO_LOG_DEBUG,
                    "Gamebloke marker hle-reset mask=0x%08" PRIx32
                    " boot_state=applied", gbl_retro_hle_mask);
            }
        }
    }
}

RETRO_API void retro_run(void)
{
    gbl_input_event input_event;
    gbl_run_options options = { 0 };
    gbl_run_result result = { 0 };
    gbl_run_status run_status;
    gbl_audio_capture audio_capture = { 0 };
    uint64_t machine_cycle;
    uint64_t audio_capture_end_cycle = 0u;
    uint64_t budget_slack = 0u;
    bool audio_capture_active = false;
    bool copied_complete_frame = false;
    bool named_stop = false;

    if (gbl_retro_input_poll != NULL) gbl_retro_input_poll();
    if (!gbl_retro_loaded || gbl_retro_machine == NULL) {
        if (gbl_retro_video != NULL) {
            gbl_retro_video(gbl_retro_pixels, GBL_PPU_WIDTH,
                            GBL_PPU_VISIBLE_LINES,
                            (size_t)GBL_PPU_WIDTH * sizeof(uint32_t));
        }
        return;
    }
    const uint64_t run_start_epoch = gbl_retro_machine->ppu.capture_epoch;
    if (gbl_retro_audio_sample == NULL && gbl_retro_audio_batch == NULL) {
        gbl_retro_audio_queue_read = 0u;
        gbl_retro_audio_queue_count = 0u;
    }

    machine_cycle = gbl_retro_machine->master_cycles;
    input_event.cycle = machine_cycle;
    input_event.pressed_mask = gbl_retro_sample_buttons();
    gbl_retro_progress_input(input_event.pressed_mask, machine_cycle);
    if (gbl_machine_set_input_timeline(gbl_retro_machine, &input_event, 1u) !=
        GBL_TIME_STATUS_OK) {
        if (!gbl_retro_terminal_reported) {
            gbl_retro_message(RETRO_LOG_ERROR,
                              "Gamebloke could not install input at the current emulated cycle.");
            gbl_retro_terminal_reported = true;
        }
        goto deliver;
    }

    if (gbl_retro_next_deadline <= machine_cycle) {
        if (gbl_retro_next_deadline > UINT64_MAX - GBL_PPU_FRAME_CYCLES) {
            gbl_retro_terminal_reported = true;
            gbl_retro_message(RETRO_LOG_ERROR, "Gamebloke frame deadline overflow.");
            goto deliver;
        }
        gbl_retro_next_deadline += GBL_PPU_FRAME_CYCLES;
    }
    if (gbl_retro_audio_sample != NULL || gbl_retro_audio_batch != NULL) {
        if (gbl_retro_next_deadline <= UINT64_MAX - UINT64_C(512)) {
            audio_capture_end_cycle = gbl_retro_next_deadline + UINT64_C(512);
            if (audio_capture_end_cycle >= machine_cycle &&
                audio_capture_end_cycle - machine_cycle <=
                    GBL_AUDIO_MAX_CAPTURE_CYCLES &&
                gbl_audio_capture_begin(
                    gbl_retro_machine, &audio_capture,
                    gbl_retro_audio_capture_bytes,
                    sizeof(gbl_retro_audio_capture_bytes)) ==
                    GBL_TIME_STATUS_OK) {
                audio_capture_active = true;
            }
        }
        if (!audio_capture_active &&
            !gbl_retro_audio_capture_failure_reported) {
            gbl_retro_message(RETRO_LOG_WARN,
                "Gamebloke skipped audio capture because its bounded frame buffer could not be prepared.");
            gbl_retro_audio_capture_failure_reported = true;
        }
    }
    while (gbl_retro_machine->master_cycles < gbl_retro_next_deadline) {
        const uint64_t remaining = gbl_retro_next_deadline -
                                   gbl_retro_machine->master_cycles;
        if (remaining > UINT64_MAX - budget_slack) {
            gbl_retro_terminal_reported = true;
            gbl_retro_message(RETRO_LOG_ERROR,
                              "Gamebloke run budget overflow.");
            goto deliver;
        }
        options.cycle_budget = remaining + budget_slack;
        if (audio_capture_active) {
            run_status = gbl_cpu_run_audio(
                gbl_retro_machine, &options, &result, &audio_capture,
                gbl_retro_audio_staging, sizeof(gbl_retro_audio_staging),
                audio_capture_end_cycle);
        } else {
            run_status = gbl_cpu_run(gbl_retro_machine, &options, &result);
        }
        if (run_status != GBL_RUN_STATUS_OK ||
            result.termination == GBL_RUN_STOPPED) {
            if (!gbl_retro_terminal_reported) {
                const gbl_cpu_state *cpu = &gbl_retro_machine->cpu;
                gbl_stop_record stop_record;

                gbl_stop_capture(&stop_record, gbl_retro_machine,
                                 result.termination == GBL_RUN_STOPPED, NULL,
                                 result.time_refusal_status);
                gbl_retro_message(RETRO_LOG_ERROR,
                    "Gamebloke guest stopped (run=%u termination=%u reason=%u"
                    " stop=%u/%s mode=%s pc=0x%08" PRIX32
                    " instruction=0x%08" PRIX32 " width=%u cycles=%" PRIu64
                    " time_refusal=%s).",
                    (unsigned)run_status, (unsigned)result.termination,
                    (unsigned)result.reason, (unsigned)cpu->stop_reason,
                    stop_record.kind,
                    gbl_stop_mode_name(stop_record.cpsr_mode),
                    stop_record.pc, stop_record.opcode,
                    (unsigned int)stop_record.width, result.cycles,
                    gbl_stop_time_status_name(result.time_refusal_status));
                named_stop = result.termination == GBL_RUN_STOPPED ||
                    result.time_refusal_status != GBL_TIME_STATUS_OK;
                /* A second line: the stop line has little room left in the
                 * message buffer. */
                if (result.has_time_refusal_operation) {
                    const gbl_time_operation *operation =
                        &result.time_refusal_operation;

                    gbl_retro_message(RETRO_LOG_ERROR,
                        "Gamebloke time operation (kind=%s address=0x%08" PRIX32
                        " width=%u value=0x%08" PRIX32 " time_refusal=%s).",
                        gbl_stop_time_operation_kind_name(operation->kind),
                        operation->address, (unsigned)operation->width,
                        operation->value,
                        gbl_stop_time_status_name(result.time_refusal_status));
                }
                if (stop_record.last_exception.kind != GBL_EXCEPTION_NONE) {
                    gbl_retro_message(RETRO_LOG_ERROR,
                        "Gamebloke last exception (kind=%s current=0x%08" PRIX32
                        " next=0x%08" PRIX32 " fault=0x%08" PRIX32
                        " thumb=%u opcode=0x%08" PRIX32 " opcode_valid=%u"
                        " swi=0x%02" PRIX32 " swi_valid=%u).",
                        gbl_retro_exception_name(
                            stop_record.last_exception.kind),
                        stop_record.last_exception.current_address,
                        stop_record.last_exception.next_address,
                        stop_record.last_exception.fault_address,
                        stop_record.last_exception.thumb_state ? 1u : 0u,
                        stop_record.opcode, stop_record.opcode_valid ? 1u : 0u,
                        stop_record.swi, stop_record.swi_valid ? 1u : 0u);
                }
                gbl_retro_notice(gbl_retro_stop_notice(
                    cpu->stop_reason, result.time_refusal_status));
                gbl_retro_terminal_reported = true;
            }
            goto deliver;
        }
        if (result.cycles == 0u) {
            /* A single HLE unit (for example a large CpuSet) can cost more
             * than the rest of the frame budget. Grow the overrun allowance
             * geometrically so the unit can finish instead of stalling the
             * frame; the guest simply runs past the frame deadline, as on
             * hardware. The cap bounds a pathological guest. */
            if (budget_slack < UINT64_C(1) << 20) {
                budget_slack = budget_slack * 2u + 1u;
                if (budget_slack > (UINT64_C(1) << 20)) {
                    budget_slack = UINT64_C(1) << 20;
                }
                continue;
            }
            {
                if (!gbl_retro_terminal_reported) {
                    gbl_retro_notice(gbl_retro_stop_notice(
                        gbl_retro_machine->cpu.stop_reason,
                        GBL_TIME_STATUS_OK));
                    named_stop = true;
                }
                gbl_retro_terminal_reported = true;
                gbl_retro_message(RETRO_LOG_ERROR,
                    "Gamebloke CPU made no progress at the frame deadline"
                    " (stop=%u/%s mode=%s pc=0x%08" PRIX32
                    " instruction=0x%08" PRIX32 " width=%u).",
                    (unsigned)gbl_retro_machine->cpu.stop_reason,
                    gbl_stop_name(gbl_retro_machine->cpu.stop_reason),
                    gbl_stop_mode_name(gbl_retro_machine->cpu.cpsr),
                    gbl_retro_machine->cpu.execution_address,
                    gbl_retro_machine->cpu.pipeline[0].valid
                        ? gbl_retro_machine->cpu.pipeline[0].opcode
                        : UINT32_C(0),
                    gbl_retro_machine->cpu.pipeline[0].valid
                        ? (unsigned)gbl_retro_machine->cpu.pipeline[0].width
                        : 0u);
                goto deliver;
            }
        }
    }
    if (gbl_retro_next_deadline <= UINT64_MAX - GBL_PPU_FRAME_CYCLES) {
        gbl_retro_next_deadline += GBL_PPU_FRAME_CYCLES;
    } else {
        gbl_retro_message(RETRO_LOG_ERROR, "Gamebloke frame deadline exhausted.");
        gbl_retro_terminal_reported = true;
    }
    copied_complete_frame = gbl_retro_copy_completed_frame();

deliver:
    {
        const gbl_ppu_timing_state *ppu = &gbl_retro_machine->ppu;
        const bool fresh = ppu->capture_epoch > run_start_epoch &&
                           ppu->capture_state == GBL_VIDEO_CAPTURE_VALID &&
                           ppu->captured_rows == GBL_PPU_VISIBLE_LINES;

        ++gbl_retro_run_index;
        if (gbl_retro_log != NULL) {
            gbl_retro_message(RETRO_LOG_DEBUG,
                "Gamebloke marker frame-observation run=%u"
                " start_epoch=%" PRIu64 " end_epoch=%" PRIu64
                " capture_state=%u captured_rows=%u fresh=%u",
                (unsigned)gbl_retro_run_index, run_start_epoch,
                ppu->capture_epoch, (unsigned)ppu->capture_state,
                (unsigned)ppu->captured_rows, fresh ? 1u : 0u);
        }
    }
    gbl_retro_progress_observe(named_stop);
    if (gbl_retro_audio_sample == NULL && gbl_retro_audio_batch == NULL) {
        gbl_retro_audio_queue_read = 0u;
        gbl_retro_audio_queue_count = 0u;
    } else {
        if (audio_capture_active) {
            gbl_retro_audio_queue_capture(&audio_capture);
        }
        gbl_retro_audio_deliver();
    }
    if (gbl_retro_video != NULL) {
        if (gbl_retro_terminal_reported && gbl_retro_have_frame &&
            gbl_retro_can_dupe) {
            gbl_retro_video(NULL, GBL_PPU_WIDTH, GBL_PPU_VISIBLE_LINES,
                            (size_t)GBL_PPU_WIDTH * sizeof(uint32_t));
            gbl_retro_record_video_delivery(false, true);
        } else {
            gbl_retro_video(gbl_retro_pixels, GBL_PPU_WIDTH,
                            GBL_PPU_VISIBLE_LINES,
                            (size_t)GBL_PPU_WIDTH * sizeof(uint32_t));
            gbl_retro_record_video_delivery(copied_complete_frame, false);
        }
    }
}

RETRO_API size_t retro_serialize_size(void)
{
    return 0u;
}

RETRO_API bool retro_serialize(void *data, size_t size)
{
    (void)data;
    (void)size;
    return false;
}

RETRO_API bool retro_unserialize(const void *data, size_t size)
{
    (void)data;
    (void)size;
    return false;
}

RETRO_API void retro_cheat_reset(void)
{
}

RETRO_API void retro_cheat_set(unsigned index, bool enabled, const char *code)
{
    (void)index;
    (void)enabled;
    (void)code;
}

RETRO_API bool retro_load_game(const struct retro_game_info *game)
{
    gbl_load_result load;

    gbl_retro_delivery_marker_reported = false;
    gbl_retro_complete_marker_reported = false;
    gbl_retro_audio_clear(false);
    gbl_retro_progress_clear();

    if (game == NULL || game->data == NULL || game->size < 0xC0u ||
        game->size > GBL_RETRO_ROM_MAX || (game->size & 1u) != 0u ||
        !gbl_retro_pixel_format_ready) {
        gbl_retro_machine_destroy();
        return false;
    }
    if (!gbl_retro_machine_create()) {
        return false;
    }
    gbl_machine_reset(gbl_retro_machine);
    load = gbl_load_rom(gbl_retro_machine, game->data, game->size);
    if (load.status != GBL_LOAD_STATUS_OK) {
        gbl_retro_machine_destroy();
        return false;
    }
    {
        uint32_t hle_mask = 0u;

        if (!gbl_retro_hle_option_mask(&hle_mask)) {
            gbl_retro_message(RETRO_LOG_ERROR,
                "Gamebloke refused load: gamebloke_hle value is not none or agb-hle.");
            gbl_retro_machine_destroy();
            return false;
        }
        if (gbl_machine_set_hle_services(gbl_retro_machine, hle_mask) !=
            GBL_TIME_STATUS_OK) {
            gbl_retro_message(RETRO_LOG_ERROR,
                "Gamebloke refused load: HLE service mask was refused.");
            gbl_retro_machine_destroy();
            return false;
        }
        if (hle_mask != 0u &&
            gbl_machine_apply_hle_boot_state(gbl_retro_machine) !=
                GBL_TIME_STATUS_OK) {
            gbl_retro_message(RETRO_LOG_ERROR,
                "Gamebloke refused load: HLE boot state was refused.");
            gbl_retro_machine_destroy();
            return false;
        }
        gbl_retro_hle_mask = hle_mask;
        gbl_retro_progress_enabled = gbl_retro_progress_option();
        gbl_retro_message(RETRO_LOG_DEBUG,
            "Gamebloke marker hle-option value=%s mask=0x%08" PRIx32
            " boot_state=%s",
            hle_mask != 0u ? "agb-hle" : "none", hle_mask,
            hle_mask != 0u ? "applied" : "not-applied");
    }
    gbl_retro_loaded = true;
    gbl_retro_next_deadline = (uint64_t)GBL_PPU_VISIBLE_LINES *
                              GBL_PPU_LINE_CYCLES;
    gbl_retro_have_frame = false;
    gbl_retro_terminal_reported = false;
    gbl_retro_audio_clear(true);
    memset(gbl_retro_pixels, 0, sizeof(gbl_retro_pixels));
    gbl_retro_message(RETRO_LOG_INFO,
        "Gamebloke local BIOS-free .gba content loaded (%zu bytes); audio output is available, saves and serialization are unsupported.",
        game->size);
    return true;
}

RETRO_API bool retro_load_game_special(unsigned game_type,
                                       const struct retro_game_info *info,
                                       size_t num_info)
{
    (void)game_type;
    (void)info;
    (void)num_info;
    return false;
}

RETRO_API void retro_unload_game(void)
{
    gbl_retro_progress_close();
    if (gbl_retro_loaded) gbl_retro_progress_no_start();
    gbl_retro_machine_destroy();
    gbl_retro_delivery_marker_reported = false;
    gbl_retro_complete_marker_reported = false;
}

RETRO_API unsigned retro_get_region(void)
{
    return RETRO_REGION_NTSC;
}

/*
 * Read-only diagnostic window onto IWRAM through RETRO_MEMORY_SYSTEM_RAM.
 * It is not save memory. EWRAM, VRAM and save RAM stay unexported, and every
 * other id (including SAVE_RAM) and every unloaded state returns NULL/0.
 */
RETRO_API void *retro_get_memory_data(unsigned id)
{
    if (id == RETRO_MEMORY_SYSTEM_RAM && gbl_retro_loaded &&
        gbl_retro_machine != NULL) {
        return gbl_retro_machine->iwram;
    }
    return NULL;
}

RETRO_API size_t retro_get_memory_size(unsigned id)
{
    if (id == RETRO_MEMORY_SYSTEM_RAM && gbl_retro_loaded &&
        gbl_retro_machine != NULL) {
        return (size_t)GBL_IWRAM_SIZE;
    }
    return 0u;
}
