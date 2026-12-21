/* clock_gettime and CLOCK_MONOTONIC are POSIX.1-2008; a strict -std=c17 build
 * on glibc hides them without this feature-test macro. */
#define _POSIX_C_SOURCE 200809L

#include "gamebloke/gamebloke.h"
#include "audio_internal.h"
#include "checkpoint_build_identity.h"
#include "libretro.h"
#include "machine_state.h"
#include "progress_observer.h"
#include "sha256.h"
#include "stop_record.h"

#include <inttypes.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define GBL_RETRO_ROM_MAX ((size_t)UINT32_C(0x02000000))
#define GBL_RETRO_FRAME_PIXELS ((size_t)GBL_PPU_WIDTH * GBL_PPU_VISIBLE_LINES)
#define GBL_RETRO_AUDIO_QUEUE_FRAMES 8192u
#define GBL_RETRO_PROGRESS_REPORT_MAX 32u
#define GBL_RETRO_PRESSED_START UINT16_C(0x0008)
#define GBL_RETRO_MAX_BUDGET_SLACK (UINT64_C(1) << 20)
#define GBL_RETRO_TELEMETRY_WINDOW_FRAMES 300u
#define GBL_RETRO_TELEMETRY_LINE_BYTES 1024u

#ifndef GBL_CHECKPOINT_BUILD_IDENTITY
#error "Libretro checkpoint support requires the generated full build identity"
#endif

#define GBL_RETRO_CHECKPOINT_HEADER_BYTES 192u
#define GBL_RETRO_CHECKPOINT_FOOTER_BYTES 64u
#define GBL_RETRO_CHECKPOINT_VERSION 1u
#define GBL_RETRO_CHECKPOINT_ADAPTER_VERSION 1u
#define GBL_RETRO_CHECKPOINT_ADAPTER_BASE_BYTES 40u
#define GBL_RETRO_CHECKPOINT_PROGRESS_BYTES 151u
#define GBL_RETRO_CHECKPOINT_PIXEL_BYTES \
    (GBL_RETRO_FRAME_PIXELS * sizeof(uint32_t))
#define GBL_RETRO_CHECKPOINT_AUDIO_BYTES \
    (4u + GBL_RETRO_AUDIO_QUEUE_FRAMES * 2u * sizeof(int16_t))
#define GBL_RETRO_CHECKPOINT_ADAPTER_BYTES \
    (GBL_RETRO_CHECKPOINT_ADAPTER_BASE_BYTES + \
     GBL_RETRO_CHECKPOINT_PROGRESS_BYTES + \
     GBL_RETRO_CHECKPOINT_PIXEL_BYTES + GBL_RETRO_CHECKPOINT_AUDIO_BYTES)
#define GBL_RETRO_CHECKPOINT_MACHINE_OFFSET GBL_RETRO_CHECKPOINT_HEADER_BYTES
#define GBL_RETRO_CHECKPOINT_ADAPTER_OFFSET(machine_bytes) \
    (GBL_RETRO_CHECKPOINT_MACHINE_OFFSET + (machine_bytes))
#define GBL_RETRO_CHECKPOINT_MAX_BYTES \
    (sizeof(gbl_machine) + GBL_RETRO_CHECKPOINT_HEADER_BYTES + \
     GBL_RETRO_CHECKPOINT_ADAPTER_BYTES + GBL_RETRO_CHECKPOINT_FOOTER_BYTES)

typedef struct gbl_retro_checkpoint_adapter {
    uint32_t hle_mask;
    uint64_t next_deadline;
    uint64_t run_index;
    bool have_frame;
    bool terminal_reported;
    bool delivery_marker_reported;
    bool complete_marker_reported;
    bool audio_overflow_reported;
    bool audio_invalid_batch_reported;
    bool audio_capture_failure_reported;
    bool progress_enabled;
    bool progress_window_open;
    bool progress_window_seen;
    bool progress_start_held;
    bool progress_stopped;
    uint32_t progress_reports;
    gbl_progress_observer progress;
    uint32_t pixels[GBL_RETRO_FRAME_PIXELS];
    uint32_t audio_count;
    int16_t audio[GBL_RETRO_AUDIO_QUEUE_FRAMES * 2u];
} gbl_retro_checkpoint_adapter;

typedef struct gbl_retro_checkpoint_writer {
    uint8_t *bytes;
    size_t capacity;
    size_t offset;
    bool valid;
} gbl_retro_checkpoint_writer;

typedef struct gbl_retro_checkpoint_reader {
    const uint8_t *bytes;
    size_t length;
    size_t offset;
    bool valid;
} gbl_retro_checkpoint_reader;

/* A telemetry report says whether the frontend offered the audio buffer
 * status callback and whether it was ever active. Unavailable is not zero. */
typedef enum gbl_retro_audio_status {
    GBL_RETRO_AUDIO_STATUS_UNAVAILABLE = 0,
    GBL_RETRO_AUDIO_STATUS_INACTIVE,
    GBL_RETRO_AUDIO_STATUS_AVAILABLE
} gbl_retro_audio_status;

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
static bool gbl_retro_in_run;
static bool gbl_retro_have_frame;
static bool gbl_retro_presentation_ready;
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
/* In-core telemetry. Counters are bumped per run; the clock is read only at a
 * window boundary, a restart and the session close. */
static uint64_t gbl_retro_telemetry_window_frames;
static uint64_t gbl_retro_telemetry_session_frames;
static uint64_t gbl_retro_telemetry_window_start_ns;
static uint64_t gbl_retro_telemetry_session_start_ns;
static bool gbl_retro_telemetry_session_reported;
static bool gbl_retro_telemetry_closed;
/* Audio buffer status and the audio counters that feed both telemetry lines. */
static retro_audio_buffer_status_callback_t gbl_retro_audio_status_callback;
static bool gbl_retro_audio_status_registered;
static const char *gbl_retro_audio_sink = "none";
static uint64_t gbl_retro_audio_window_offered;
static uint64_t gbl_retro_audio_window_accepted;
static uint64_t gbl_retro_audio_window_shortfall;
static uint64_t gbl_retro_audio_window_dropped;
static uint64_t gbl_retro_audio_session_offered;
static uint64_t gbl_retro_audio_session_accepted;
static uint64_t gbl_retro_audio_session_shortfall;
static uint64_t gbl_retro_audio_session_dropped;
static uint64_t gbl_retro_audio_window_underrun;
static uint64_t gbl_retro_audio_session_underrun;
static unsigned gbl_retro_audio_window_occupancy_min;
static unsigned gbl_retro_audio_session_occupancy_min;
static bool gbl_retro_audio_window_occupancy_seen;
static bool gbl_retro_audio_session_occupancy_seen;
static bool gbl_retro_audio_window_active_seen;
static bool gbl_retro_audio_session_active_seen;
/* Opt-in bounded progress report. Nothing below is read while it is off. */
static bool gbl_retro_progress_enabled;
static gbl_progress_observer gbl_retro_progress;
static bool gbl_retro_progress_window_open;
static bool gbl_retro_progress_window_seen;
static bool gbl_retro_progress_start_held;
static bool gbl_retro_progress_stopped;
static unsigned gbl_retro_progress_reports;
static char gbl_retro_rom_sha256[GBL_SHA256_HEX_CAPACITY];
static bool gbl_retro_rom_sha256_ready;
/* The kit-owned run nonce, read once at load from GAMEBLOKE_RUN_NONCE. The
 * empty string means absent or malformed and the session line prints null. */
static char gbl_retro_run_nonce[33];
/* The qualification option installs the canonical timeline once at load and
 * after reset. While it is active retro_run never replaces that timeline with
 * the sampled pad, and the session line echoes the installed digest. */
static bool gbl_retro_qualification_active;
static bool gbl_retro_input_timeline_ready;
static char gbl_retro_input_timeline_sha256[GBL_SHA256_HEX_CAPACITY];
static uint64_t gbl_retro_telemetry_window_start_cycles;
static gbl_machine gbl_retro_checkpoint_machine_staging;
static gbl_retro_checkpoint_adapter gbl_retro_checkpoint_adapter_staging;
static uint8_t gbl_retro_checkpoint_encode_scratch[
    GBL_RETRO_CHECKPOINT_MAX_BYTES];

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
    {
        "gamebloke_qualification",
        "Qualification workload",
        "Qualification workload",
        "Install the canonical frame-indexed input timeline at load. Restart content after changing.",
        "Install the canonical frame-indexed input timeline at load. Restart content after changing.",
        NULL,
        {
            { "off", "Off" },
            { "canonical-v1", "Canonical v1 (start=5:3,a=8:2,right=10:2)" },
            { NULL, NULL }
        },
        "off"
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
    { "gamebloke_qualification", "Qualification workload; off|canonical-v1" },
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

/* off (or unset) selects no workload; canonical-v1 selects the pinned one; any
 * other value refuses the load rather than running an unnamed workload. */
static bool gbl_retro_qualification_option(bool *canonical_out)
{
    struct retro_variable variable = { "gamebloke_qualification", NULL };
    const char *value = NULL;

    *canonical_out = false;
    if (gbl_retro_environment == NULL) return true;
    if (gbl_retro_environment(RETRO_ENVIRONMENT_GET_VARIABLE, &variable)) {
        value = variable.value;
    }
    if (value == NULL || value[0] == '\0' || strcmp(value, "off") == 0) {
        return true;
    }
    if (strcmp(value, "canonical-v1") == 0) {
        *canonical_out = true;
        return true;
    }
    return false;
}

/* The tracked canonical tuple. The release cycle is the literal 3360672, not
 * 12 * 280896 = 3370752; recomputing it changes the pinned digest. */
static const gbl_input_event gbl_retro_canonical_events[] = {
    { UINT64_C(0), UINT16_C(0) },
    { UINT64_C(1404480), UINT16_C(8) },
    { UINT64_C(2247168), UINT16_C(1) },
    { UINT64_C(2808960), UINT16_C(16) },
    { UINT64_C(3360672), UINT16_C(0) }
};

/* Mirror gbl_runner_input_timeline_digest exactly: the ASCII domain, then an
 * 8-byte little-endian cycle and a 2-byte little-endian mask per event. */
static bool gbl_retro_input_timeline_digest(
    const gbl_input_event *events, size_t event_count,
    char output[GBL_SHA256_HEX_CAPACITY])
{
    static const uint8_t domain[] = "gamebloke-input-timeline-1";
    uint8_t canonical[sizeof domain - 1u +
                      GBL_INPUT_EVENT_CAPACITY * 10u];
    size_t offset = sizeof domain - 1u;
    size_t index;

    if (event_count > GBL_INPUT_EVENT_CAPACITY ||
        (event_count != 0u && events == NULL)) {
        return false;
    }
    memcpy(canonical, domain, sizeof domain - 1u);
    for (index = 0u; index < event_count; ++index) {
        unsigned int byte_index;
        const uint64_t cycle = events[index].cycle;
        const uint16_t pressed_mask = events[index].pressed_mask;

        for (byte_index = 0u; byte_index < 8u; ++byte_index) {
            canonical[offset++] = (uint8_t)(cycle >> (byte_index * 8u));
        }
        canonical[offset++] = (uint8_t)pressed_mask;
        canonical[offset++] = (uint8_t)(pressed_mask >> 8u);
    }
    return gbl_sha256_span(canonical, offset, output);
}

/* Install the canonical timeline. Legal only while master_cycles is zero, so
 * it is called at load and after reset, never from retro_run. */
static bool gbl_retro_install_canonical(void)
{
    return gbl_machine_set_input_timeline(
               gbl_retro_machine, gbl_retro_canonical_events,
               sizeof(gbl_retro_canonical_events) /
                   sizeof(gbl_retro_canonical_events[0])) ==
           GBL_TIME_STATUS_OK;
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

/* The only clock read in the adapter. Callers read it once per window
 * boundary, once per restart and once per session close. */
static uint64_t gbl_retro_now_ns(void)
{
    struct timespec now;

    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) return 0u;
    return (uint64_t)now.tv_sec * UINT64_C(1000000000) +
           (uint64_t)now.tv_nsec;
}

/* Telemetry goes to the log only, never to the screen. The buffer is larger
 * than the message path's so a full window line cannot be cut; every caller
 * guards on gbl_retro_log != NULL. */
static void gbl_retro_telemetry_line(const char *format, ...)
{
    char line[GBL_RETRO_TELEMETRY_LINE_BYTES];
    va_list arguments;

    va_start(arguments, format);
    (void)vsnprintf(line, sizeof(line), format, arguments);
    va_end(arguments);
    gbl_retro_log(RETRO_LOG_INFO, "%s\n", line);
}

/* A zero span or a zero frame count reports zero rather than dividing. */
static void gbl_retro_telemetry_rates(uint64_t frames, uint64_t wall_ns,
                                      uint64_t *run_mean_ns,
                                      uint64_t *fps_milli)
{
    uint64_t milliseconds;

    if (frames == 0u || wall_ns == 0u) {
        *run_mean_ns = 0u;
        *fps_milli = 0u;
        return;
    }
    *run_mean_ns = wall_ns / frames;
    milliseconds = wall_ns / UINT64_C(1000000);
    *fps_milli = frames * UINT64_C(1000000) /
                 (milliseconds == 0u ? UINT64_C(1) : milliseconds);
}

static const char *gbl_retro_audio_status_name(gbl_retro_audio_status status)
{
    switch (status) {
    case GBL_RETRO_AUDIO_STATUS_AVAILABLE: return "available";
    case GBL_RETRO_AUDIO_STATUS_INACTIVE: return "inactive";
    default: return "unavailable";
    }
}

static const char *gbl_retro_audio_sink_name(void)
{
    return gbl_retro_audio_sink;
}

/* The frontend calls this before a run when it offered the callback. Values
 * are clamped and only an active buffer contributes occupancy and underruns. */
static void RETRO_CALLCONV gbl_retro_audio_buffer_status(bool active,
                                                         unsigned occupancy,
                                                         bool underrun_likely)
{
    if (occupancy > 100u) occupancy = 100u;
    if (!active) return;
    gbl_retro_audio_window_active_seen = true;
    gbl_retro_audio_session_active_seen = true;
    if (underrun_likely) {
        ++gbl_retro_audio_window_underrun;
        ++gbl_retro_audio_session_underrun;
    }
    if (!gbl_retro_audio_window_occupancy_seen ||
        occupancy < gbl_retro_audio_window_occupancy_min) {
        gbl_retro_audio_window_occupancy_min = occupancy;
        gbl_retro_audio_window_occupancy_seen = true;
    }
    if (!gbl_retro_audio_session_occupancy_seen ||
        occupancy < gbl_retro_audio_session_occupancy_min) {
        gbl_retro_audio_session_occupancy_min = occupancy;
        gbl_retro_audio_session_occupancy_seen = true;
    }
}

/* Register only on success. A later refusal must not erase an earlier one. */
static void gbl_retro_audio_status_register(retro_environment_t callback)
{
    struct retro_audio_buffer_status_callback status;

    if (callback == NULL || gbl_retro_audio_status_registered ||
        gbl_retro_audio_status_callback != NULL) {
        return;
    }
    status.callback = gbl_retro_audio_buffer_status;
    if (callback(RETRO_ENVIRONMENT_SET_AUDIO_BUFFER_STATUS_CALLBACK, &status)) {
        gbl_retro_audio_status_registered = true;
        gbl_retro_audio_status_callback = status.callback;
    }
}

static void gbl_retro_telemetry_audio_window_reset(void)
{
    gbl_retro_audio_window_offered = 0u;
    gbl_retro_audio_window_accepted = 0u;
    gbl_retro_audio_window_shortfall = 0u;
    gbl_retro_audio_window_dropped = 0u;
    gbl_retro_audio_window_underrun = 0u;
    gbl_retro_audio_window_occupancy_min = 0u;
    gbl_retro_audio_window_occupancy_seen = false;
    gbl_retro_audio_window_active_seen = false;
}

static void gbl_retro_telemetry_audio_session_reset(void)
{
    gbl_retro_audio_session_offered = 0u;
    gbl_retro_audio_session_accepted = 0u;
    gbl_retro_audio_session_shortfall = 0u;
    gbl_retro_audio_session_dropped = 0u;
    gbl_retro_audio_session_underrun = 0u;
    gbl_retro_audio_session_occupancy_min = 0u;
    gbl_retro_audio_session_occupancy_seen = false;
    gbl_retro_audio_session_active_seen = false;
}

/* A new guest timeline opens a window and a session. The session start stays
 * put across window boundaries so the session span is measured from load. */
static void gbl_retro_telemetry_restart(void)
{
    const uint64_t now = gbl_retro_now_ns();

    gbl_retro_telemetry_window_frames = 0u;
    gbl_retro_telemetry_session_frames = 0u;
    gbl_retro_telemetry_window_start_ns = now;
    gbl_retro_telemetry_session_start_ns = now;
    gbl_retro_telemetry_window_start_cycles =
        gbl_retro_machine != NULL ? gbl_retro_machine->master_cycles : 0u;
    gbl_retro_telemetry_session_reported = false;
    gbl_retro_telemetry_closed = false;
    gbl_retro_telemetry_audio_window_reset();
    gbl_retro_telemetry_audio_session_reset();
}

/* Read the kit-owned run nonce once at load. Exactly 32 lowercase hex
 * characters are accepted; anything else leaves the buffer empty, so the
 * session line reports null instead of a fabricated value. */
static void gbl_retro_read_run_nonce(void)
{
    const char *value = getenv("GAMEBLOKE_RUN_NONCE");
    size_t index;

    gbl_retro_run_nonce[0] = '\0';
    if (value == NULL || strlen(value) != 32u) return;
    for (index = 0u; index < 32u; ++index) {
        const char c = value[index];
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return;
    }
    memcpy(gbl_retro_run_nonce, value, 33u);
}

static void gbl_retro_semantic_u8(gbl_sha256_ctx *ctx, uint8_t value)
{
    gbl_sha256_update(ctx, &value, 1u);
}

static void gbl_retro_semantic_u64(gbl_sha256_ctx *ctx, uint64_t value)
{
    uint8_t bytes[8];
    unsigned int index;

    for (index = 0u; index < 8u; ++index) {
        bytes[index] = (uint8_t)(value >> (8u * index));
    }
    gbl_sha256_update(ctx, bytes, sizeof bytes);
}

/* The session semantic digest. It deliberately diverges from the test-only
 * gbl_test_canonical_digest: it adds the gamebloke-semantic-1 domain and
 * excludes ROM presence/bytes and video_frame (ROM identity is rom_sha256 and
 * the presentation frame is the video hash). Do not "correct" it to match. */
static bool gbl_retro_semantic_digest(const gbl_machine *machine,
                                      char out[GBL_SHA256_HEX_CAPACITY])
{
    static const char domain[] = "gamebloke-semantic-1\n";
    gbl_sha256_ctx ctx;
    const gbl_cpu_state *cpu;
    unsigned int index;

    if (machine == NULL || out == NULL) return false;
    gbl_sha256_init(&ctx);
    gbl_sha256_update(&ctx, (const uint8_t *)domain, sizeof domain - 1u);
    gbl_retro_semantic_u8(&ctx, machine->initialized ? 1u : 0u);
    gbl_retro_semantic_u64(&ctx, machine->master_cycles);
    gbl_retro_semantic_u64(&ctx, (uint64_t)machine->open_bus);
    gbl_retro_semantic_u64(&ctx, (uint64_t)machine->dispcnt);
    gbl_retro_semantic_u64(&ctx, (uint64_t)machine->interrupt_flags);
    gbl_retro_semantic_u64(&ctx, (uint64_t)machine->interrupt_enable);
    gbl_retro_semantic_u64(&ctx,
                           (uint64_t)machine->interrupt_master_enable);
    gbl_retro_semantic_u64(&ctx, (uint64_t)machine->waitcnt);
    cpu = &machine->cpu;
    for (index = 0u; index < 8u; ++index) {
        gbl_retro_semantic_u64(&ctx, (uint64_t)cpu->r0_7[index]);
    }
    for (index = 0u; index < 7u; ++index) {
        gbl_retro_semantic_u64(&ctx, (uint64_t)cpu->usr_r8_14[index]);
    }
    for (index = 0u; index < 7u; ++index) {
        gbl_retro_semantic_u64(&ctx, (uint64_t)cpu->fiq_r8_14[index]);
    }
    for (index = 0u; index < 2u; ++index) {
        gbl_retro_semantic_u64(&ctx, (uint64_t)cpu->irq_r13_14[index]);
    }
    for (index = 0u; index < 2u; ++index) {
        gbl_retro_semantic_u64(&ctx, (uint64_t)cpu->svc_r13_14[index]);
    }
    for (index = 0u; index < 2u; ++index) {
        gbl_retro_semantic_u64(&ctx, (uint64_t)cpu->abt_r13_14[index]);
    }
    for (index = 0u; index < 2u; ++index) {
        gbl_retro_semantic_u64(&ctx, (uint64_t)cpu->und_r13_14[index]);
    }
    for (index = 0u; index < 5u; ++index) {
        gbl_retro_semantic_u64(&ctx, (uint64_t)cpu->spsr[index]);
    }
    gbl_retro_semantic_u64(&ctx, (uint64_t)cpu->cpsr);
    gbl_retro_semantic_u64(&ctx, (uint64_t)cpu->execution_address);
    for (index = 0u; index < 2u; ++index) {
        gbl_retro_semantic_u64(&ctx, (uint64_t)cpu->pipeline[index].address);
        gbl_retro_semantic_u64(&ctx, (uint64_t)cpu->pipeline[index].opcode);
        gbl_retro_semantic_u8(&ctx, cpu->pipeline[index].width);
        gbl_retro_semantic_u8(&ctx, cpu->pipeline[index].valid ? 1u : 0u);
    }
    gbl_retro_semantic_u8(&ctx, cpu->next_fetch_sequential ? 1u : 0u);
    gbl_retro_semantic_u8(&ctx, cpu->force_nonsequential_fetch ? 1u : 0u);
    gbl_retro_semantic_u64(&ctx, cpu->retired_instructions);
    gbl_retro_semantic_u8(&ctx, cpu->stopped ? 1u : 0u);
    gbl_retro_semantic_u64(&ctx, (uint64_t)cpu->stop_reason);
    gbl_sha256_update(&ctx, machine->ewram, GBL_EWRAM_SIZE);
    gbl_sha256_update(&ctx, machine->iwram, GBL_IWRAM_SIZE);
    gbl_sha256_update(&ctx, machine->pram, GBL_PRAM_SIZE);
    gbl_sha256_update(&ctx, machine->vram, GBL_VRAM_SIZE);
    gbl_sha256_update(&ctx, machine->oam, GBL_OAM_SIZE);
    return gbl_sha256_final(&ctx, out);
}

static void gbl_retro_telemetry_session_line(void)
{
    uint64_t now;
    uint64_t wall;
    uint64_t run_mean;
    uint64_t fps_milli;
    const gbl_retro_audio_status status =
        gbl_retro_audio_status_registered
            ? (gbl_retro_audio_session_active_seen
                   ? GBL_RETRO_AUDIO_STATUS_AVAILABLE
                   : GBL_RETRO_AUDIO_STATUS_INACTIVE)
            : GBL_RETRO_AUDIO_STATUS_UNAVAILABLE;
    char underrun_text[24];
    char occupancy_text[24];
    const char *underrun_out = "null";
    const char *occupancy_out = "null";
    const char *timeline_out =
        gbl_retro_input_timeline_ready ? gbl_retro_input_timeline_sha256
                                       : "null";
    const char *qualification_out =
        gbl_retro_qualification_active ? "canonical-v1" : "off";
    char semantic_text[GBL_SHA256_HEX_CAPACITY];
    const char *semantic_out = "null";
    const char *rom_out = gbl_retro_rom_sha256_ready ? gbl_retro_rom_sha256
                                                     : "null";
    const char *nonce_out = gbl_retro_run_nonce[0] != '\0'
        ? gbl_retro_run_nonce : "null";
    const uint64_t guest_cycles = gbl_retro_machine != NULL
        ? gbl_retro_machine->master_cycles : 0u;
    const uint64_t guest_instructions = gbl_retro_machine != NULL
        ? gbl_retro_machine->cpu.retired_instructions : 0u;

    if (gbl_retro_log == NULL || gbl_retro_telemetry_session_reported ||
        gbl_retro_telemetry_closed) {
        return;
    }
    if (status == GBL_RETRO_AUDIO_STATUS_AVAILABLE) {
        (void)snprintf(underrun_text, sizeof(underrun_text), "%" PRIu64,
                       gbl_retro_audio_session_underrun);
        (void)snprintf(occupancy_text, sizeof(occupancy_text), "%u",
                       gbl_retro_audio_session_occupancy_min);
        underrun_out = underrun_text;
        occupancy_out = occupancy_text;
    }
    now = gbl_retro_now_ns();
    wall = now > gbl_retro_telemetry_session_start_ns
        ? now - gbl_retro_telemetry_session_start_ns : 0u;
    gbl_retro_telemetry_rates(gbl_retro_telemetry_session_frames, wall,
                              &run_mean, &fps_milli);
    if (gbl_retro_machine != NULL &&
        gbl_retro_semantic_digest(gbl_retro_machine, semantic_text)) {
        semantic_out = semantic_text;
    }
    gbl_retro_telemetry_line(
        "Gamebloke telemetry schema=2 kind=session"
        " session_frames=%" PRIu64 " session_wall_ns=%" PRIu64
        " run_mean_ns=%" PRIu64 " fps_milli=%" PRIu64
        " input_timeline_sha256=%s qualification=%s"
        " build_id=%s rom_sha256=%s hle_mask=%" PRIu32
        " run_nonce=%s guest_cycles=%" PRIu64
        " guest_instructions=%" PRIu64 " semantic_digest=%s"
        " audio_sink=%s audio_offered=%" PRIu64 " audio_accepted=%" PRIu64
        " audio_shortfall=%" PRIu64 " audio_dropped=%" PRIu64
        " audio_status=%s audio_underrun_likely=%s audio_occupancy_min=%s",
        gbl_retro_telemetry_session_frames, wall, run_mean, fps_milli,
        timeline_out, qualification_out,
        GBL_LIBRETRO_BUILD_VERSION, rom_out, gbl_retro_hle_mask,
        nonce_out, guest_cycles, guest_instructions, semantic_out,
        gbl_retro_audio_sink_name(), gbl_retro_audio_session_offered,
        gbl_retro_audio_session_accepted,
        gbl_retro_audio_session_shortfall, gbl_retro_audio_session_dropped,
        gbl_retro_audio_status_name(status), underrun_out, occupancy_out);
    gbl_retro_telemetry_session_reported = true;
    gbl_retro_telemetry_closed = true;
}

/* Once per retro_run. A full window reports and reopens; a named stop writes
 * the one session line. Nothing here reads the clock on an ordinary run. */
static void gbl_retro_telemetry_observe(bool named_stop)
{
    uint64_t now;
    uint64_t wall;
    uint64_t window_cycles;
    uint64_t run_mean;
    uint64_t fps_milli;
    const gbl_retro_audio_status status =
        gbl_retro_audio_status_registered
            ? (gbl_retro_audio_window_active_seen
                   ? GBL_RETRO_AUDIO_STATUS_AVAILABLE
                   : GBL_RETRO_AUDIO_STATUS_INACTIVE)
            : GBL_RETRO_AUDIO_STATUS_UNAVAILABLE;
    char underrun_text[24];
    char occupancy_text[24];
    const char *underrun_out = "null";
    const char *occupancy_out = "null";

    if (gbl_retro_log == NULL || gbl_retro_telemetry_closed) return;
    ++gbl_retro_telemetry_window_frames;
    ++gbl_retro_telemetry_session_frames;
    if (gbl_retro_telemetry_window_frames >= GBL_RETRO_TELEMETRY_WINDOW_FRAMES) {
        if (status == GBL_RETRO_AUDIO_STATUS_AVAILABLE) {
            (void)snprintf(underrun_text, sizeof(underrun_text), "%" PRIu64,
                           gbl_retro_audio_window_underrun);
            (void)snprintf(occupancy_text, sizeof(occupancy_text), "%u",
                           gbl_retro_audio_window_occupancy_min);
            underrun_out = underrun_text;
            occupancy_out = occupancy_text;
        }
        now = gbl_retro_now_ns();
        wall = now > gbl_retro_telemetry_window_start_ns
            ? now - gbl_retro_telemetry_window_start_ns : 0u;
        window_cycles = gbl_retro_machine != NULL &&
                        gbl_retro_machine->master_cycles >
                            gbl_retro_telemetry_window_start_cycles
            ? gbl_retro_machine->master_cycles -
                  gbl_retro_telemetry_window_start_cycles
            : 0u;
        gbl_retro_telemetry_rates(gbl_retro_telemetry_window_frames, wall,
                                  &run_mean, &fps_milli);
        gbl_retro_telemetry_line(
            "Gamebloke telemetry schema=2 kind=window"
            " window_frames=%" PRIu64 " window_cycles=%" PRIu64
            " window_wall_ns=%" PRIu64
            " run_mean_ns=%" PRIu64 " fps_milli=%" PRIu64
            " audio_sink=%s audio_offered=%" PRIu64 " audio_accepted=%" PRIu64
            " audio_shortfall=%" PRIu64 " audio_dropped=%" PRIu64
            " audio_status=%s audio_underrun_likely=%s audio_occupancy_min=%s",
            gbl_retro_telemetry_window_frames, window_cycles, wall, run_mean,
            fps_milli,
            gbl_retro_audio_sink_name(), gbl_retro_audio_window_offered,
            gbl_retro_audio_window_accepted,
            gbl_retro_audio_window_shortfall, gbl_retro_audio_window_dropped,
            gbl_retro_audio_status_name(status), underrun_out, occupancy_out);
        gbl_retro_telemetry_window_frames = 0u;
        gbl_retro_telemetry_window_start_ns = now;
        gbl_retro_telemetry_window_start_cycles =
            gbl_retro_machine != NULL ? gbl_retro_machine->master_cycles : 0u;
        gbl_retro_telemetry_audio_window_reset();
    }
    if (named_stop) gbl_retro_telemetry_session_line();
}

/* Unload and deinit write the session line once. */
static void gbl_retro_telemetry_close(void)
{
    if (!gbl_retro_loaded || gbl_retro_telemetry_session_reported ||
        gbl_retro_telemetry_closed) {
        return;
    }
    gbl_retro_telemetry_session_line();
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
        ++gbl_retro_audio_window_dropped;
        ++gbl_retro_audio_session_dropped;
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

    gbl_retro_audio_sink = "none";
    if (gbl_retro_audio_batch != NULL) {
        size_t accepted;
        gbl_retro_audio_sink = "batch";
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
        gbl_retro_audio_window_offered +=
            (uint64_t)gbl_retro_audio_queue_count;
        gbl_retro_audio_session_offered +=
            (uint64_t)gbl_retro_audio_queue_count;
        gbl_retro_audio_window_accepted += (uint64_t)accepted;
        gbl_retro_audio_session_accepted += (uint64_t)accepted;
        gbl_retro_audio_window_shortfall +=
            (uint64_t)(gbl_retro_audio_queue_count - accepted);
        gbl_retro_audio_session_shortfall +=
            (uint64_t)(gbl_retro_audio_queue_count - accepted);
        gbl_retro_audio_queue_consume(accepted);
        return;
    }
    if (gbl_retro_audio_sample != NULL) {
        const size_t offered = gbl_retro_audio_queue_count;
        gbl_retro_audio_sink = "single";
        while (gbl_retro_audio_queue_count != 0u) {
            const size_t read_index = gbl_retro_audio_queue_read;
            const int16_t left = gbl_retro_audio_queue[read_index * 2u];
            const int16_t right = gbl_retro_audio_queue[read_index * 2u + 1u];
            gbl_retro_audio_sample(left, right);
            gbl_retro_audio_queue_consume(1u);
        }
        gbl_retro_audio_window_offered += (uint64_t)offered;
        gbl_retro_audio_session_offered += (uint64_t)offered;
        gbl_retro_audio_window_accepted += (uint64_t)offered;
        gbl_retro_audio_session_accepted += (uint64_t)offered;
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
    gbl_retro_presentation_ready = false;
    gbl_retro_terminal_reported = false;
    gbl_retro_hle_mask = 0u;
    gbl_retro_rom_sha256_ready = false;
    memset(gbl_retro_rom_sha256, 0, sizeof(gbl_retro_rom_sha256));
    gbl_retro_run_nonce[0] = '\0';
    gbl_retro_qualification_active = false;
    gbl_retro_input_timeline_ready = false;
    memset(gbl_retro_input_timeline_sha256, 0,
           sizeof(gbl_retro_input_timeline_sha256));
    gbl_retro_telemetry_window_start_cycles = 0u;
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
        gbl_retro_audio_status_callback = NULL;
        gbl_retro_audio_status_registered = false;
        return;
    }
    gbl_retro_can_dupe =
        callback(RETRO_ENVIRONMENT_GET_CAN_DUPE, &can_dupe) && can_dupe;
    if (callback(RETRO_ENVIRONMENT_GET_LOG_INTERFACE, &log_callback)) {
        gbl_retro_log = log_callback.log;
    }
    gbl_retro_audio_status_register(callback);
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
    gbl_retro_telemetry_close();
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
    gbl_retro_audio_status_callback = NULL;
    gbl_retro_audio_status_registered = false;
}

RETRO_API void retro_reset(void)
{
    if (gbl_retro_loaded && gbl_retro_machine != NULL) {
        gbl_retro_progress_close();
        gbl_retro_progress_restart();
        gbl_machine_reset(gbl_retro_machine);
        gbl_retro_audio_clear(false);
        gbl_retro_telemetry_restart();
        gbl_retro_next_deadline = (uint64_t)GBL_PPU_VISIBLE_LINES *
                                  GBL_PPU_LINE_CYCLES;
        gbl_retro_have_frame = false;
        gbl_retro_presentation_ready = false;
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
        if (gbl_retro_qualification_active) {
            if (!gbl_retro_install_canonical()) {
                gbl_retro_message(RETRO_LOG_ERROR,
                    "Gamebloke canonical input timeline re-install was refused; session marked terminal.");
                gbl_retro_terminal_reported = true;
            } else {
                gbl_retro_input_timeline_ready = true;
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

    if (gbl_retro_in_run) return;
    gbl_retro_in_run = true;
    if (gbl_retro_input_poll != NULL) gbl_retro_input_poll();
    if (!gbl_retro_loaded || gbl_retro_machine == NULL) {
        if (gbl_retro_video != NULL) {
            gbl_retro_video(gbl_retro_pixels, GBL_PPU_WIDTH,
                            GBL_PPU_VISIBLE_LINES,
                            (size_t)GBL_PPU_WIDTH * sizeof(uint32_t));
        }
        gbl_retro_in_run = false;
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
    if (!gbl_retro_qualification_active) {
        if (gbl_machine_set_input_timeline(gbl_retro_machine, &input_event,
                                           1u) != GBL_TIME_STATUS_OK) {
            if (!gbl_retro_terminal_reported) {
                gbl_retro_message(RETRO_LOG_ERROR,
                                  "Gamebloke could not install input at the current emulated cycle.");
                gbl_retro_terminal_reported = true;
            }
            goto deliver;
        }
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
            if (budget_slack < GBL_RETRO_MAX_BUDGET_SLACK) {
                budget_slack = budget_slack * 2u + 1u;
                if (budget_slack > GBL_RETRO_MAX_BUDGET_SLACK) {
                    budget_slack = GBL_RETRO_MAX_BUDGET_SLACK;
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
                " capture_state=%u captured_rows=%u fresh=%u"
                " guest_cycles=%" PRIu64,
                (unsigned)gbl_retro_run_index, run_start_epoch,
                ppu->capture_epoch, (unsigned)ppu->capture_state,
                (unsigned)ppu->captured_rows, fresh ? 1u : 0u,
                gbl_retro_machine->master_cycles);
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
    gbl_retro_telemetry_observe(named_stop);
    if (gbl_retro_video != NULL) {
        if (gbl_retro_terminal_reported && gbl_retro_have_frame &&
            gbl_retro_can_dupe) {
            if (!gbl_retro_presentation_ready) {
                gbl_retro_video(gbl_retro_pixels, GBL_PPU_WIDTH,
                                GBL_PPU_VISIBLE_LINES,
                                (size_t)GBL_PPU_WIDTH * sizeof(uint32_t));
                gbl_retro_presentation_ready = true;
            } else {
                gbl_retro_video(NULL, GBL_PPU_WIDTH, GBL_PPU_VISIBLE_LINES,
                                (size_t)GBL_PPU_WIDTH * sizeof(uint32_t));
            }
            gbl_retro_record_video_delivery(false, true);
        } else {
            gbl_retro_video(gbl_retro_pixels, GBL_PPU_WIDTH,
                            GBL_PPU_VISIBLE_LINES,
                            (size_t)GBL_PPU_WIDTH * sizeof(uint32_t));
            gbl_retro_record_video_delivery(copied_complete_frame, false);
            if (gbl_retro_have_frame) gbl_retro_presentation_ready = true;
        }
    }
    gbl_retro_in_run = false;
}

static const uint8_t gbl_retro_checkpoint_magic[8] = {
    'G', 'B', 'L', 'C', 'K', 'P', 'T', '1'
};
static const uint8_t gbl_retro_checkpoint_profile[16] = {
    'a', 'g', 'b', '-', 'h', 'l', 'e', '-', 'v', '1', 0, 0, 0, 0, 0, 0
};
static const char gbl_retro_checkpoint_build_identity[] =
    GBL_CHECKPOINT_BUILD_IDENTITY;

static void gbl_retro_checkpoint_put(gbl_retro_checkpoint_writer *writer,
                                    const void *data, size_t length)
{
    if (writer == NULL || !writer->valid ||
        length > SIZE_MAX - writer->offset ||
        (writer->bytes != NULL &&
         (writer->offset > writer->capacity ||
          length > writer->capacity - writer->offset))) {
        if (writer != NULL) writer->valid = false;
        return;
    }
    if (writer->bytes != NULL && length != 0u) {
        if (data == NULL) {
            writer->valid = false;
            return;
        }
        memcpy(writer->bytes + writer->offset, data, length);
    }
    writer->offset += length;
}

static void gbl_retro_checkpoint_put_u8(gbl_retro_checkpoint_writer *writer,
                                        uint8_t value)
{
    gbl_retro_checkpoint_put(writer, &value, sizeof(value));
}

static void gbl_retro_checkpoint_put_u16(gbl_retro_checkpoint_writer *writer,
                                         uint16_t value)
{
    const uint8_t bytes[2] = {
        (uint8_t)value, (uint8_t)(value >> 8u)
    };
    gbl_retro_checkpoint_put(writer, bytes, sizeof(bytes));
}

static void gbl_retro_checkpoint_put_u32(gbl_retro_checkpoint_writer *writer,
                                         uint32_t value)
{
    const uint8_t bytes[4] = {
        (uint8_t)value, (uint8_t)(value >> 8u),
        (uint8_t)(value >> 16u), (uint8_t)(value >> 24u)
    };
    gbl_retro_checkpoint_put(writer, bytes, sizeof(bytes));
}

static void gbl_retro_checkpoint_put_u64(gbl_retro_checkpoint_writer *writer,
                                         uint64_t value)
{
    unsigned index;
    uint8_t bytes[8];
    for (index = 0u; index < 8u; ++index) {
        bytes[index] = (uint8_t)(value >> (index * 8u));
    }
    gbl_retro_checkpoint_put(writer, bytes, sizeof(bytes));
}

static void gbl_retro_checkpoint_put_bool(
    gbl_retro_checkpoint_writer *writer, bool value)
{
    gbl_retro_checkpoint_put_u8(writer, value ? 1u : 0u);
}

static void gbl_retro_checkpoint_get(gbl_retro_checkpoint_reader *reader,
                                    void *destination, size_t length)
{
    if (reader == NULL || !reader->valid || destination == NULL ||
        reader->offset > reader->length ||
        length > reader->length - reader->offset) {
        if (reader != NULL) reader->valid = false;
        return;
    }
    if (length != 0u) {
        memcpy(destination, reader->bytes + reader->offset, length);
    }
    reader->offset += length;
}

static uint8_t gbl_retro_checkpoint_get_u8(
    gbl_retro_checkpoint_reader *reader)
{
    uint8_t value = 0u;
    gbl_retro_checkpoint_get(reader, &value, sizeof(value));
    return value;
}

static uint16_t gbl_retro_checkpoint_get_u16(
    gbl_retro_checkpoint_reader *reader)
{
    uint8_t bytes[2] = { 0u, 0u };
    gbl_retro_checkpoint_get(reader, bytes, sizeof(bytes));
    return (uint16_t)((uint16_t)bytes[0] | ((uint16_t)bytes[1] << 8u));
}

static uint32_t gbl_retro_checkpoint_get_u32(
    gbl_retro_checkpoint_reader *reader)
{
    uint8_t bytes[4] = { 0u, 0u, 0u, 0u };
    gbl_retro_checkpoint_get(reader, bytes, sizeof(bytes));
    return (uint32_t)bytes[0] | ((uint32_t)bytes[1] << 8u) |
           ((uint32_t)bytes[2] << 16u) | ((uint32_t)bytes[3] << 24u);
}

static uint64_t gbl_retro_checkpoint_get_u64(
    gbl_retro_checkpoint_reader *reader)
{
    uint8_t bytes[8] = { 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u };
    uint64_t value = 0u;
    unsigned index;
    gbl_retro_checkpoint_get(reader, bytes, sizeof(bytes));
    for (index = 0u; index < 8u; ++index) {
        value |= (uint64_t)bytes[index] << (index * 8u);
    }
    return value;
}

static bool gbl_retro_checkpoint_get_bool(
    gbl_retro_checkpoint_reader *reader, bool *value_out)
{
    const uint8_t value = gbl_retro_checkpoint_get_u8(reader);
    if (value > 1u) {
        reader->valid = false;
        return false;
    }
    *value_out = value != 0u;
    return true;
}

#define GBL_CHECKPOINT_PUT_PROGRESS_U64(field) \
    gbl_retro_checkpoint_put_u64(writer, progress->field)
#define GBL_CHECKPOINT_GET_PROGRESS_U64(field) \
    progress->field = gbl_retro_checkpoint_get_u64(reader)
#define GBL_CHECKPOINT_PUT_PROGRESS_BOOL(field) \
    gbl_retro_checkpoint_put_bool(writer, progress->field)
#define GBL_CHECKPOINT_GET_PROGRESS_BOOL(field) \
    (void)gbl_retro_checkpoint_get_bool(reader, &progress->field)

static void gbl_retro_checkpoint_write_progress(
    gbl_retro_checkpoint_writer *writer,
    const gbl_progress_observer *progress)
{
    GBL_CHECKPOINT_PUT_PROGRESS_U64(anchor_cycle);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(blank_min_frames);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(seen_capture_epoch);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(last_cycle);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(last_frame_epoch);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(previous_digest);
    GBL_CHECKPOINT_PUT_PROGRESS_BOOL(has_previous_digest);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(anchor_frame_epoch);
    GBL_CHECKPOINT_PUT_PROGRESS_BOOL(baseline_present);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(published);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(unsampled);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(content_changes);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(changes_after_onset);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(blank);
    GBL_CHECKPOINT_PUT_PROGRESS_BOOL(has_onset);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(onset_frame_epoch);
    GBL_CHECKPOINT_PUT_PROGRESS_BOOL(has_change);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(last_change_frame_epoch);
    GBL_CHECKPOINT_PUT_PROGRESS_BOOL(has_publication);
    GBL_CHECKPOINT_PUT_PROGRESS_BOOL(final_uniform);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(uniform_since_frame_epoch);
    gbl_retro_checkpoint_put_u32(writer, progress->invalid_reason_mask);
    GBL_CHECKPOINT_PUT_PROGRESS_BOOL(sustained_reached);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(sustained_onset_frame_epoch);
    GBL_CHECKPOINT_PUT_PROGRESS_U64(new_content_after);
    gbl_retro_checkpoint_put_u32(writer, (uint32_t)progress->reports_due);
}

static void gbl_retro_checkpoint_read_progress(
    gbl_retro_checkpoint_reader *reader,
    gbl_progress_observer *progress)
{
    GBL_CHECKPOINT_GET_PROGRESS_U64(anchor_cycle);
    GBL_CHECKPOINT_GET_PROGRESS_U64(blank_min_frames);
    GBL_CHECKPOINT_GET_PROGRESS_U64(seen_capture_epoch);
    GBL_CHECKPOINT_GET_PROGRESS_U64(last_cycle);
    GBL_CHECKPOINT_GET_PROGRESS_U64(last_frame_epoch);
    GBL_CHECKPOINT_GET_PROGRESS_U64(previous_digest);
    GBL_CHECKPOINT_GET_PROGRESS_BOOL(has_previous_digest);
    GBL_CHECKPOINT_GET_PROGRESS_U64(anchor_frame_epoch);
    GBL_CHECKPOINT_GET_PROGRESS_BOOL(baseline_present);
    GBL_CHECKPOINT_GET_PROGRESS_U64(published);
    GBL_CHECKPOINT_GET_PROGRESS_U64(unsampled);
    GBL_CHECKPOINT_GET_PROGRESS_U64(content_changes);
    GBL_CHECKPOINT_GET_PROGRESS_U64(changes_after_onset);
    GBL_CHECKPOINT_GET_PROGRESS_U64(blank);
    GBL_CHECKPOINT_GET_PROGRESS_BOOL(has_onset);
    GBL_CHECKPOINT_GET_PROGRESS_U64(onset_frame_epoch);
    GBL_CHECKPOINT_GET_PROGRESS_BOOL(has_change);
    GBL_CHECKPOINT_GET_PROGRESS_U64(last_change_frame_epoch);
    GBL_CHECKPOINT_GET_PROGRESS_BOOL(has_publication);
    GBL_CHECKPOINT_GET_PROGRESS_BOOL(final_uniform);
    GBL_CHECKPOINT_GET_PROGRESS_U64(uniform_since_frame_epoch);
    progress->invalid_reason_mask = gbl_retro_checkpoint_get_u32(reader);
    GBL_CHECKPOINT_GET_PROGRESS_BOOL(sustained_reached);
    GBL_CHECKPOINT_GET_PROGRESS_U64(sustained_onset_frame_epoch);
    GBL_CHECKPOINT_GET_PROGRESS_U64(new_content_after);
    progress->reports_due = gbl_retro_checkpoint_get_u32(reader);
}

#undef GBL_CHECKPOINT_PUT_PROGRESS_U64
#undef GBL_CHECKPOINT_GET_PROGRESS_U64
#undef GBL_CHECKPOINT_PUT_PROGRESS_BOOL
#undef GBL_CHECKPOINT_GET_PROGRESS_BOOL

static bool gbl_retro_checkpoint_snapshot_adapter(
    gbl_retro_checkpoint_adapter *state)
{
    size_t index;
    if (state == NULL || gbl_retro_audio_queue_read >=
            (size_t)GBL_RETRO_AUDIO_QUEUE_FRAMES ||
        gbl_retro_audio_queue_count >
            (size_t)GBL_RETRO_AUDIO_QUEUE_FRAMES) {
        return false;
    }
    memset(state, 0, sizeof(*state));
    state->hle_mask = gbl_retro_hle_mask;
    state->next_deadline = gbl_retro_next_deadline;
    state->run_index = gbl_retro_run_index;
    state->have_frame = gbl_retro_have_frame;
    state->terminal_reported = gbl_retro_terminal_reported;
    state->delivery_marker_reported = gbl_retro_delivery_marker_reported;
    state->complete_marker_reported = gbl_retro_complete_marker_reported;
    state->audio_overflow_reported = gbl_retro_audio_overflow_reported;
    state->audio_invalid_batch_reported =
        gbl_retro_audio_invalid_batch_reported;
    state->audio_capture_failure_reported =
        gbl_retro_audio_capture_failure_reported;
    state->progress_enabled = gbl_retro_progress_enabled;
    state->progress_window_open = gbl_retro_progress_window_open;
    state->progress_window_seen = gbl_retro_progress_window_seen;
    state->progress_start_held = gbl_retro_progress_start_held;
    state->progress_stopped = gbl_retro_progress_stopped;
    state->progress_reports = (uint32_t)gbl_retro_progress_reports;
    state->progress = gbl_retro_progress;
    memcpy(state->pixels, gbl_retro_pixels, sizeof(state->pixels));
    state->audio_count = (uint32_t)gbl_retro_audio_queue_count;
    for (index = 0u; index < gbl_retro_audio_queue_count; ++index) {
        const size_t queue_index =
            (gbl_retro_audio_queue_read + index) %
            (size_t)GBL_RETRO_AUDIO_QUEUE_FRAMES;
        state->audio[index * 2u] = gbl_retro_audio_queue[queue_index * 2u];
        state->audio[index * 2u + 1u] =
            gbl_retro_audio_queue[queue_index * 2u + 1u];
    }
    return true;
}

static void gbl_retro_checkpoint_write_adapter(
    gbl_retro_checkpoint_writer *writer,
    const gbl_retro_checkpoint_adapter *state)
{
    size_t index;
    gbl_retro_checkpoint_put_u32(writer,
                                 GBL_RETRO_CHECKPOINT_ADAPTER_VERSION);
    gbl_retro_checkpoint_put_u32(writer, state->hle_mask);
    gbl_retro_checkpoint_put_u64(writer, state->next_deadline);
    gbl_retro_checkpoint_put_u64(writer, state->run_index);
    gbl_retro_checkpoint_put_bool(writer, state->have_frame);
    gbl_retro_checkpoint_put_bool(writer, state->terminal_reported);
    gbl_retro_checkpoint_put_bool(writer, state->delivery_marker_reported);
    gbl_retro_checkpoint_put_bool(writer, state->complete_marker_reported);
    gbl_retro_checkpoint_put_bool(writer, state->audio_overflow_reported);
    gbl_retro_checkpoint_put_bool(writer,
                                  state->audio_invalid_batch_reported);
    gbl_retro_checkpoint_put_bool(writer,
                                  state->audio_capture_failure_reported);
    gbl_retro_checkpoint_put_bool(writer, state->progress_enabled);
    gbl_retro_checkpoint_put_bool(writer, state->progress_window_open);
    gbl_retro_checkpoint_put_bool(writer, state->progress_window_seen);
    gbl_retro_checkpoint_put_bool(writer, state->progress_start_held);
    gbl_retro_checkpoint_put_bool(writer, state->progress_stopped);
    gbl_retro_checkpoint_put_u32(writer, state->progress_reports);
    gbl_retro_checkpoint_write_progress(writer, &state->progress);
    for (index = 0u; index < GBL_RETRO_FRAME_PIXELS; ++index) {
        gbl_retro_checkpoint_put_u32(writer, state->pixels[index]);
    }
    gbl_retro_checkpoint_put_u32(writer, state->audio_count);
    for (index = 0u; index < GBL_RETRO_AUDIO_QUEUE_FRAMES * 2u; ++index) {
        gbl_retro_checkpoint_put_u16(writer, (uint16_t)state->audio[index]);
    }
}

static bool gbl_retro_checkpoint_read_adapter(
    const uint8_t *bytes, size_t length,
    gbl_retro_checkpoint_adapter *state)
{
    size_t index;
    gbl_retro_checkpoint_reader reader = { bytes, length, 0u, true };
    if (bytes == NULL || state == NULL || length !=
            (size_t)GBL_RETRO_CHECKPOINT_ADAPTER_BYTES) {
        return false;
    }
    memset(state, 0, sizeof(*state));
    if (gbl_retro_checkpoint_get_u32(&reader) !=
            GBL_RETRO_CHECKPOINT_ADAPTER_VERSION) return false;
    state->hle_mask = gbl_retro_checkpoint_get_u32(&reader);
    state->next_deadline = gbl_retro_checkpoint_get_u64(&reader);
    state->run_index = gbl_retro_checkpoint_get_u64(&reader);
    (void)gbl_retro_checkpoint_get_bool(&reader, &state->have_frame);
    (void)gbl_retro_checkpoint_get_bool(&reader, &state->terminal_reported);
    (void)gbl_retro_checkpoint_get_bool(&reader,
                                        &state->delivery_marker_reported);
    (void)gbl_retro_checkpoint_get_bool(&reader,
                                        &state->complete_marker_reported);
    (void)gbl_retro_checkpoint_get_bool(&reader,
                                        &state->audio_overflow_reported);
    (void)gbl_retro_checkpoint_get_bool(&reader,
                                        &state->audio_invalid_batch_reported);
    (void)gbl_retro_checkpoint_get_bool(&reader,
                                        &state->audio_capture_failure_reported);
    (void)gbl_retro_checkpoint_get_bool(&reader, &state->progress_enabled);
    (void)gbl_retro_checkpoint_get_bool(&reader,
                                        &state->progress_window_open);
    (void)gbl_retro_checkpoint_get_bool(&reader,
                                        &state->progress_window_seen);
    (void)gbl_retro_checkpoint_get_bool(&reader,
                                        &state->progress_start_held);
    (void)gbl_retro_checkpoint_get_bool(&reader, &state->progress_stopped);
    state->progress_reports = gbl_retro_checkpoint_get_u32(&reader);
    gbl_retro_checkpoint_read_progress(&reader, &state->progress);
    for (index = 0u; index < GBL_RETRO_FRAME_PIXELS; ++index) {
        state->pixels[index] = gbl_retro_checkpoint_get_u32(&reader);
    }
    state->audio_count = gbl_retro_checkpoint_get_u32(&reader);
    for (index = 0u; index < GBL_RETRO_AUDIO_QUEUE_FRAMES * 2u; ++index) {
        const uint16_t encoded = gbl_retro_checkpoint_get_u16(&reader);
        const int32_t decoded = encoded <= (uint16_t)INT16_MAX
            ? (int32_t)encoded : (int32_t)encoded - INT32_C(65536);
        state->audio[index] = (int16_t)decoded;
    }
    return reader.valid && reader.offset == reader.length;
}

static bool gbl_retro_checkpoint_deadline_valid(uint64_t deadline,
                                                uint64_t machine_cycle)
{
    const uint64_t first_deadline =
        (uint64_t)GBL_PPU_VISIBLE_LINES * GBL_PPU_LINE_CYCLES;
    const uint64_t frame_cycles = GBL_PPU_FRAME_CYCLES;

    if (deadline < first_deadline ||
        (deadline - first_deadline) % frame_cycles != 0u) {
        return false;
    }
    if (deadline >= machine_cycle) {
        return deadline - machine_cycle <= frame_cycles;
    }
    /* A long completed HLE operation may advance more than a frame.
     * Preserve the aligned deadline and its bounded lag for the next run. */
    return machine_cycle - deadline <= GBL_RETRO_MAX_BUDGET_SLACK;
}

static bool gbl_retro_checkpoint_adapter_valid(
    const gbl_retro_checkpoint_adapter *state,
    const gbl_machine *machine)
{
    const gbl_progress_observer *progress;
    size_t index;
    if (state == NULL || machine == NULL ||
        state->hle_mask != GBL_HLE_SERVICE_MASK_ALL ||
        machine->hle_service_mask != GBL_HLE_SERVICE_MASK_ALL ||
        state->audio_count > GBL_RETRO_AUDIO_QUEUE_FRAMES ||
        !gbl_retro_checkpoint_deadline_valid(
            state->next_deadline, machine->master_cycles) ||
        state->progress_reports > GBL_RETRO_PROGRESS_REPORT_MAX ||
        (state->progress_window_open &&
         (!state->progress_enabled || !state->progress_window_seen)) ||
        (state->progress_stopped && state->progress_window_open)) {
        return false;
    }
    progress = &state->progress;
    if (progress->blank_min_frames != GBL_PROGRESS_BLANK_FRAMES_DEFAULT ||
        progress->anchor_cycle > machine->master_cycles ||
        progress->last_cycle > machine->master_cycles ||
        progress->seen_capture_epoch > machine->ppu.capture_epoch ||
        progress->last_frame_epoch > machine->ppu.frame_epoch ||
        progress->anchor_frame_epoch > machine->ppu.frame_epoch ||
        progress->reports_due > 2u ||
        progress->content_changes > progress->published ||
        progress->changes_after_onset > progress->content_changes ||
        progress->blank > progress->published ||
        progress->new_content_after > progress->content_changes ||
        (progress->has_onset &&
         progress->onset_frame_epoch > machine->ppu.frame_epoch) ||
        (progress->has_change &&
         progress->last_change_frame_epoch > machine->ppu.frame_epoch) ||
        (progress->has_publication && progress->final_uniform &&
         progress->uniform_since_frame_epoch > machine->ppu.frame_epoch) ||
        (progress->sustained_reached &&
         progress->sustained_onset_frame_epoch > machine->ppu.frame_epoch)) {
        return false;
    }
    for (index = 0u; index < GBL_RETRO_FRAME_PIXELS; ++index) {
        const uint32_t pixel = state->pixels[index];
        if ((pixel & UINT32_C(0xFF000000)) != 0u ||
            (!state->have_frame && pixel != 0u)) {
            return false;
        }
    }
    for (index = (size_t)state->audio_count * 2u;
         index < GBL_RETRO_AUDIO_QUEUE_FRAMES * 2u; ++index) {
        if (state->audio[index] != 0) return false;
    }
    if (!state->progress_enabled &&
        (state->progress_window_open || state->progress_window_seen ||
         state->progress_start_held || state->progress_stopped ||
         state->progress_reports != 0u)) {
        return false;
    }
    return true;
}

static bool gbl_retro_checkpoint_is_lower_hex(const char *text)
{
    size_t index;
    if (text == NULL || strlen(text) != 64u) return false;
    for (index = 0u; index < 64u; ++index) {
        if (!((text[index] >= '0' && text[index] <= '9') ||
              (text[index] >= 'a' && text[index] <= 'f'))) return false;
    }
    return true;
}

static bool gbl_retro_checkpoint_supported(void)
{
    return gbl_retro_loaded &&
        gbl_retro_machine != NULL &&
        gbl_retro_hle_mask == GBL_HLE_SERVICE_MASK_ALL &&
        gbl_retro_machine->hle_service_mask == GBL_HLE_SERVICE_MASK_ALL &&
        gbl_retro_rom_sha256_ready &&
        gbl_retro_checkpoint_is_lower_hex(
            gbl_retro_checkpoint_build_identity) &&
        gbl_retro_checkpoint_is_lower_hex(gbl_retro_rom_sha256);
}

static size_t gbl_retro_checkpoint_size_for_machine(size_t machine_bytes)
{
    if (machine_bytes == 0u || machine_bytes > UINT32_MAX ||
        GBL_RETRO_CHECKPOINT_ADAPTER_BYTES > UINT32_MAX ||
        machine_bytes > SIZE_MAX - GBL_RETRO_CHECKPOINT_HEADER_BYTES -
                        GBL_RETRO_CHECKPOINT_ADAPTER_BYTES -
                        GBL_RETRO_CHECKPOINT_FOOTER_BYTES) {
        return 0u;
    }
    return (size_t)GBL_RETRO_CHECKPOINT_HEADER_BYTES + machine_bytes +
           (size_t)GBL_RETRO_CHECKPOINT_ADAPTER_BYTES +
           (size_t)GBL_RETRO_CHECKPOINT_FOOTER_BYTES;
}

RETRO_API size_t retro_serialize_size(void)
{
    size_t machine_bytes;
    if (!gbl_retro_checkpoint_supported()) return 0u;
    machine_bytes = gbl_machine_checkpoint_size(gbl_retro_machine);
    return gbl_retro_checkpoint_size_for_machine(machine_bytes);
}

RETRO_API bool retro_serialize(void *data, size_t size)
{
    const size_t machine_bytes = gbl_retro_machine != NULL
        ? gbl_machine_checkpoint_size(gbl_retro_machine) : 0u;
    const size_t total = gbl_retro_checkpoint_size_for_machine(machine_bytes);
    const size_t adapter_offset = GBL_RETRO_CHECKPOINT_ADAPTER_OFFSET(
        machine_bytes);
    const size_t footer_offset = total >= GBL_RETRO_CHECKPOINT_FOOTER_BYTES
        ? total - GBL_RETRO_CHECKPOINT_FOOTER_BYTES : 0u;
    gbl_retro_checkpoint_writer writer;
    char digest[GBL_SHA256_HEX_CAPACITY];
    uint8_t *bytes = gbl_retro_checkpoint_encode_scratch;

    if (gbl_retro_in_run || !gbl_retro_checkpoint_supported() ||
        data == NULL || total == 0u ||
        size < total || total > sizeof(gbl_retro_checkpoint_encode_scratch)) {
        return false;
    }
    if (!gbl_retro_checkpoint_snapshot_adapter(
            &gbl_retro_checkpoint_adapter_staging) ||
        !gbl_retro_checkpoint_adapter_valid(&gbl_retro_checkpoint_adapter_staging,
                                             gbl_retro_machine)) {
        return false;
    }
    memset(bytes, 0, total);
    memcpy(bytes, gbl_retro_checkpoint_magic,
           sizeof(gbl_retro_checkpoint_magic));
    bytes[8] = (uint8_t)GBL_RETRO_CHECKPOINT_VERSION;
    bytes[9] = 0u;
    bytes[10] = 0u;
    bytes[11] = 0u;
    bytes[12] = (uint8_t)GBL_RETRO_CHECKPOINT_HEADER_BYTES;
    bytes[13] = 0u;
    bytes[14] = 0u;
    bytes[15] = 0u;
    {
        unsigned index;
        const uint64_t wire_total = (uint64_t)total;
        for (index = 0u; index < 8u; ++index) {
            bytes[16u + index] = (uint8_t)(wire_total >> (index * 8u));
        }
    }
    memcpy(bytes + 24u, gbl_retro_checkpoint_build_identity, 64u);
    memcpy(bytes + 88u, gbl_retro_rom_sha256, 64u);
    memcpy(bytes + 152u, gbl_retro_checkpoint_profile,
           sizeof(gbl_retro_checkpoint_profile));
    bytes[168] = (uint8_t)machine_bytes;
    bytes[169] = (uint8_t)(machine_bytes >> 8u);
    bytes[170] = (uint8_t)(machine_bytes >> 16u);
    bytes[171] = (uint8_t)(machine_bytes >> 24u);
    bytes[172] = (uint8_t)GBL_RETRO_CHECKPOINT_ADAPTER_BYTES;
    bytes[173] = (uint8_t)(GBL_RETRO_CHECKPOINT_ADAPTER_BYTES >> 8u);
    bytes[174] = (uint8_t)(GBL_RETRO_CHECKPOINT_ADAPTER_BYTES >> 16u);
    bytes[175] = (uint8_t)(GBL_RETRO_CHECKPOINT_ADAPTER_BYTES >> 24u);
    if (!gbl_machine_checkpoint_encode(gbl_retro_machine,
            bytes + GBL_RETRO_CHECKPOINT_MACHINE_OFFSET, machine_bytes)) {
        return false;
    }
    writer.bytes = bytes + adapter_offset;
    writer.capacity = (size_t)GBL_RETRO_CHECKPOINT_ADAPTER_BYTES;
    writer.offset = 0u;
    writer.valid = true;
    gbl_retro_checkpoint_write_adapter(
        &writer, &gbl_retro_checkpoint_adapter_staging);
    if (!writer.valid || writer.offset != writer.capacity ||
        !gbl_sha256_span(bytes, footer_offset, digest)) {
        return false;
    }
    memcpy(bytes + footer_offset, digest, GBL_RETRO_CHECKPOINT_FOOTER_BYTES);
    memcpy(data, bytes, total);
    return true;
}

static uint32_t gbl_retro_checkpoint_header_u32(const uint8_t *bytes,
                                                size_t offset)
{
    return (uint32_t)bytes[offset] | ((uint32_t)bytes[offset + 1u] << 8u) |
           ((uint32_t)bytes[offset + 2u] << 16u) |
           ((uint32_t)bytes[offset + 3u] << 24u);
}

static uint64_t gbl_retro_checkpoint_header_u64(const uint8_t *bytes,
                                                size_t offset)
{
    uint64_t value = 0u;
    unsigned index;
    for (index = 0u; index < 8u; ++index) {
        value |= (uint64_t)bytes[offset + index] << (index * 8u);
    }
    return value;
}

RETRO_API bool retro_unserialize(const void *data, size_t size)
{
    const uint8_t *bytes = data;
    const size_t machine_bytes = gbl_retro_machine != NULL
        ? gbl_machine_checkpoint_size(gbl_retro_machine) : 0u;
    const size_t total = gbl_retro_checkpoint_size_for_machine(machine_bytes);
    const size_t adapter_offset = GBL_RETRO_CHECKPOINT_ADAPTER_OFFSET(
        machine_bytes);
    const size_t footer_offset = total >= GBL_RETRO_CHECKPOINT_FOOTER_BYTES
        ? total - GBL_RETRO_CHECKPOINT_FOOTER_BYTES : 0u;
    char digest[GBL_SHA256_HEX_CAPACITY];
    size_t index;
    bool presentation_matches;

    if (gbl_retro_in_run || !gbl_retro_checkpoint_supported() ||
        data == NULL || total == 0u ||
        size != total || total > sizeof(gbl_retro_checkpoint_encode_scratch) ||
        memcmp(bytes, gbl_retro_checkpoint_magic,
               sizeof(gbl_retro_checkpoint_magic)) != 0 ||
        gbl_retro_checkpoint_header_u32(bytes, 8u) !=
            GBL_RETRO_CHECKPOINT_VERSION ||
        gbl_retro_checkpoint_header_u32(bytes, 12u) !=
            GBL_RETRO_CHECKPOINT_HEADER_BYTES ||
        gbl_retro_checkpoint_header_u64(bytes, 16u) != (uint64_t)total ||
        memcmp(bytes + 24u, gbl_retro_checkpoint_build_identity, 64u) != 0 ||
        memcmp(bytes + 88u, gbl_retro_rom_sha256, 64u) != 0 ||
        memcmp(bytes + 152u, gbl_retro_checkpoint_profile,
               sizeof(gbl_retro_checkpoint_profile)) != 0 ||
        gbl_retro_checkpoint_header_u32(bytes, 168u) != machine_bytes ||
        gbl_retro_checkpoint_header_u32(bytes, 172u) !=
            GBL_RETRO_CHECKPOINT_ADAPTER_BYTES) {
        return false;
    }
    for (index = 176u; index < GBL_RETRO_CHECKPOINT_HEADER_BYTES; ++index) {
        if (bytes[index] != 0u) return false;
    }
    if (!gbl_sha256_span(bytes, footer_offset, digest) ||
        memcmp(bytes + footer_offset, digest,
               GBL_RETRO_CHECKPOINT_FOOTER_BYTES) != 0 ||
        !gbl_machine_checkpoint_decode(
            bytes + GBL_RETRO_CHECKPOINT_MACHINE_OFFSET, machine_bytes,
            &gbl_retro_checkpoint_machine_staging) ||
        !gbl_retro_checkpoint_read_adapter(
            bytes + adapter_offset,
            (size_t)GBL_RETRO_CHECKPOINT_ADAPTER_BYTES,
            &gbl_retro_checkpoint_adapter_staging) ||
        !gbl_retro_checkpoint_adapter_valid(
            &gbl_retro_checkpoint_adapter_staging,
            &gbl_retro_checkpoint_machine_staging)) {
        return false;
    }
    presentation_matches = gbl_retro_presentation_ready &&
        gbl_retro_have_frame &&
        gbl_retro_checkpoint_adapter_staging.have_frame &&
        memcmp(gbl_retro_pixels,
               gbl_retro_checkpoint_adapter_staging.pixels,
               sizeof(gbl_retro_pixels)) == 0;
    if (!gbl_machine_checkpoint_publish(gbl_retro_machine,
            &gbl_retro_checkpoint_machine_staging)) return false;

    gbl_retro_hle_mask = gbl_retro_checkpoint_adapter_staging.hle_mask;
    gbl_retro_next_deadline =
        gbl_retro_checkpoint_adapter_staging.next_deadline;
    gbl_retro_run_index = gbl_retro_checkpoint_adapter_staging.run_index;
    gbl_retro_have_frame =
        gbl_retro_checkpoint_adapter_staging.have_frame;
    gbl_retro_terminal_reported =
        gbl_retro_checkpoint_adapter_staging.terminal_reported;
    gbl_retro_delivery_marker_reported =
        gbl_retro_checkpoint_adapter_staging.delivery_marker_reported;
    gbl_retro_complete_marker_reported =
        gbl_retro_checkpoint_adapter_staging.complete_marker_reported;
    gbl_retro_audio_overflow_reported =
        gbl_retro_checkpoint_adapter_staging.audio_overflow_reported;
    gbl_retro_audio_invalid_batch_reported =
        gbl_retro_checkpoint_adapter_staging.audio_invalid_batch_reported;
    gbl_retro_audio_capture_failure_reported =
        gbl_retro_checkpoint_adapter_staging.audio_capture_failure_reported;
    gbl_retro_progress_enabled =
        gbl_retro_checkpoint_adapter_staging.progress_enabled;
    gbl_retro_progress_window_open =
        gbl_retro_checkpoint_adapter_staging.progress_window_open;
    gbl_retro_progress_window_seen =
        gbl_retro_checkpoint_adapter_staging.progress_window_seen;
    gbl_retro_progress_start_held =
        gbl_retro_checkpoint_adapter_staging.progress_start_held;
    gbl_retro_progress_stopped =
        gbl_retro_checkpoint_adapter_staging.progress_stopped;
    gbl_retro_progress_reports =
        gbl_retro_checkpoint_adapter_staging.progress_reports;
    gbl_retro_progress = gbl_retro_checkpoint_adapter_staging.progress;
    memcpy(gbl_retro_pixels,
           gbl_retro_checkpoint_adapter_staging.pixels,
           sizeof(gbl_retro_pixels));
    gbl_retro_audio_queue_read = 0u;
    gbl_retro_audio_queue_count =
        gbl_retro_checkpoint_adapter_staging.audio_count;
    memcpy(gbl_retro_audio_queue,
           gbl_retro_checkpoint_adapter_staging.audio,
           sizeof(gbl_retro_audio_queue));
    gbl_retro_presentation_ready = presentation_matches;
    gbl_retro_telemetry_restart();
    return true;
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
    const char *checkpoint_status =
        "checkpoints are unavailable for this profile";

    gbl_retro_delivery_marker_reported = false;
    gbl_retro_complete_marker_reported = false;
    gbl_retro_rom_sha256_ready = false;
    memset(gbl_retro_rom_sha256, 0, sizeof(gbl_retro_rom_sha256));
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
        /* The ROM digest is computed for every loaded session, including
         * gamebloke_hle=none (mask 0), so the session binding is complete. The
         * checkpoint gate keeps its own agb-hle mask requirement below. */
        if (gbl_retro_machine->rom == NULL ||
            gbl_retro_machine->rom_length != game->size ||
            !gbl_sha256_span(gbl_retro_machine->rom,
                             gbl_retro_machine->rom_length,
                             gbl_retro_rom_sha256)) {
            gbl_retro_message(RETRO_LOG_ERROR,
                "Gamebloke refused load: cartridge identity could not be prepared.");
            gbl_retro_machine_destroy();
            return false;
        }
        gbl_retro_rom_sha256_ready = true;
        if (hle_mask == GBL_HLE_SERVICE_MASK_ALL) {
            checkpoint_status =
                "same-build agb-hle checkpoints are supported";
        }
        gbl_retro_progress_enabled = gbl_retro_progress_option();
        gbl_retro_message(RETRO_LOG_DEBUG,
            "Gamebloke marker hle-option value=%s mask=0x%08" PRIx32
            " boot_state=%s",
            hle_mask != 0u ? "agb-hle" : "none", hle_mask,
            hle_mask != 0u ? "applied" : "not-applied");
    }
    {
        bool canonical = false;

        if (!gbl_retro_qualification_option(&canonical)) {
            gbl_retro_message(RETRO_LOG_ERROR,
                "Gamebloke refused load: gamebloke_qualification value is not off or canonical-v1.");
            gbl_retro_machine_destroy();
            return false;
        }
        gbl_retro_qualification_active = canonical;
        gbl_retro_input_timeline_ready = false;
        gbl_retro_input_timeline_sha256[0] = '\0';
        if (canonical) {
            if (!gbl_retro_install_canonical() ||
                !gbl_retro_input_timeline_digest(
                    gbl_retro_canonical_events,
                    sizeof(gbl_retro_canonical_events) /
                        sizeof(gbl_retro_canonical_events[0]),
                    gbl_retro_input_timeline_sha256)) {
                gbl_retro_message(RETRO_LOG_ERROR,
                    "Gamebloke refused load: canonical input timeline was refused.");
                gbl_retro_machine_destroy();
                return false;
            }
            gbl_retro_input_timeline_ready = true;
            gbl_retro_message(RETRO_LOG_DEBUG,
                "Gamebloke marker qualification value=canonical-v1"
                " input_timeline_sha256=%s",
                gbl_retro_input_timeline_sha256);
        } else {
            gbl_retro_message(RETRO_LOG_DEBUG,
                "Gamebloke marker qualification value=off");
        }
    }
    gbl_retro_audio_status_register(gbl_retro_environment);
    gbl_retro_loaded = true;
    gbl_retro_next_deadline = (uint64_t)GBL_PPU_VISIBLE_LINES *
                              GBL_PPU_LINE_CYCLES;
    gbl_retro_have_frame = false;
    gbl_retro_presentation_ready = false;
    gbl_retro_terminal_reported = false;
    gbl_retro_audio_clear(true);
    gbl_retro_read_run_nonce();
    gbl_retro_telemetry_restart();
    memset(gbl_retro_pixels, 0, sizeof(gbl_retro_pixels));
    gbl_retro_message(RETRO_LOG_INFO,
        "Gamebloke local BIOS-free .gba content loaded (%zu bytes); audio output is available, %s, cartridge saves are unsupported.",
        game->size, checkpoint_status);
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
    gbl_retro_telemetry_close();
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
