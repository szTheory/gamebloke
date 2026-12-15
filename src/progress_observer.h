#ifndef GAMEBLOKE_PROGRESS_OBSERVER_H
#define GAMEBLOKE_PROGRESS_OBSERVER_H

/* Bounded progress observation shared by the runner and the Libretro adapter.
 * Guest time and frame delivery are separate observations, both read from
 * guest state only. A class is a statement about one recorded bound of guest
 * cycles; it is not a compatibility, presentation or real-time claim. */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "gamebloke/gamebloke.h"

#define GBL_PROGRESS_MODEL "gamebloke-progress-1"
#define GBL_PROGRESS_FRAME_CYCLES UINT64_C(280896)
#define GBL_PROGRESS_BLANK_FRAMES_DEFAULT UINT64_C(300)

/* How the observed run ended, as the caller knows it. */
typedef enum gbl_progress_end {
    GBL_PROGRESS_END_OTHER = 0,
    GBL_PROGRESS_END_BOUND,
    GBL_PROGRESS_END_NAMED_STOP
} gbl_progress_end;

typedef enum gbl_progress_class {
    GBL_PROGRESS_UNCLASSIFIED = 0,
    GBL_PROGRESS_NAMED_STOP,
    GBL_PROGRESS_SLOW_PROGRESS,
    GBL_PROGRESS_GUEST_STALL
} gbl_progress_class;

typedef struct gbl_progress_observer {
    uint64_t anchor_cycle;

    /* Remembered across set_anchor. */
    uint64_t blank_min_frames;
    uint64_t seen_capture_epoch;
    uint64_t last_cycle;
    uint64_t last_frame_epoch;
    uint64_t previous_digest; /* most recent non-uniform publication */
    bool has_previous_digest;

    /* Everything below describes what happened after the anchor. */
    uint64_t anchor_frame_epoch;
    bool baseline_present;
    uint64_t published;
    uint64_t unsampled;
    uint64_t content_changes;
    uint64_t changes_after_onset;
    uint64_t blank;
    bool has_onset; /* first uniform publication */
    uint64_t onset_frame_epoch;
    bool has_change;
    uint64_t last_change_frame_epoch;
    bool has_publication;
    bool final_uniform;
    uint64_t uniform_since_frame_epoch;
    uint32_t invalid_reason_mask;
    /* The first blank run lasting blank_min_frames guest frames. */
    bool sustained_reached;
    uint64_t sustained_onset_frame_epoch;
    uint64_t new_content_after;
    unsigned reports_due; /* schedule entries already reported */
} gbl_progress_observer;

/* Reset every after-anchor counter and keep the remembered digests. The anchor
 * is not before the last observed cycle, or nothing was observed yet. */
static inline void gbl_progress_set_anchor(gbl_progress_observer *observer,
                                           uint64_t anchor_cycle)
{
    const gbl_progress_observer previous = *observer;

    *observer = (gbl_progress_observer){ 0 };
    observer->anchor_cycle = anchor_cycle;
    observer->blank_min_frames = previous.blank_min_frames;
    observer->seen_capture_epoch = previous.seen_capture_epoch;
    observer->last_cycle = previous.last_cycle;
    observer->last_frame_epoch = previous.last_frame_epoch;
    observer->previous_digest = previous.previous_digest;
    observer->has_previous_digest = previous.has_previous_digest;
    observer->anchor_frame_epoch = previous.last_frame_epoch;
    observer->baseline_present = previous.has_previous_digest;
}

static inline void gbl_progress_init(gbl_progress_observer *observer,
                                     uint64_t anchor_cycle)
{
    *observer = (gbl_progress_observer){ 0 };
    observer->anchor_cycle = anchor_cycle;
    observer->blank_min_frames = GBL_PROGRESS_BLANK_FRAMES_DEFAULT;
}

/* 64-bit FNV-1a over the published frame, and whether it is one colour. */
static inline uint64_t gbl_progress_digest(const uint8_t *frame,
                                           bool *uniform_out)
{
    uint64_t digest = UINT64_C(0xCBF29CE484222325);
    bool uniform = true;
    size_t index;

    for (index = 0u; index < (size_t)GBL_PPU_VIDEO_BYTES; ++index) {
        digest ^= (uint64_t)frame[index];
        digest *= UINT64_C(0x00000100000001B3);
        if (frame[index] != frame[index & 1u]) {
            uniform = false;
        }
    }
    *uniform_out = uniform;
    return digest;
}

/* A blank run is the uniform run still on screen; it lasts until a
 * non-uniform publication. Only the first run of the minimum span is kept. */
static inline void gbl_progress_check_blank(gbl_progress_observer *observer,
                                            uint64_t span_frames)
{
    if (!observer->sustained_reached &&
        span_frames >= observer->blank_min_frames) {
        observer->sustained_reached = true;
        observer->sustained_onset_frame_epoch =
            observer->uniform_since_frame_epoch;
    }
}

static inline void gbl_progress_publication(gbl_progress_observer *observer,
                                            const uint8_t *frame,
                                            uint64_t frame_epoch,
                                            bool after_anchor)
{
    bool uniform = false;
    const uint64_t digest = gbl_progress_digest(frame, &uniform);
    bool changed = false;

    if (!uniform) {
        changed = !observer->has_previous_digest ||
                  observer->previous_digest != digest;
        observer->previous_digest = digest;
        observer->has_previous_digest = true;
    }
    if (!after_anchor) {
        if (!uniform) {
            observer->baseline_present = true;
        }
        return;
    }
    ++observer->published;
    if (uniform) {
        ++observer->blank;
        if (!observer->has_onset) {
            observer->has_onset = true;
            observer->onset_frame_epoch = frame_epoch;
        }
        if (!observer->has_publication || !observer->final_uniform) {
            observer->uniform_since_frame_epoch = frame_epoch;
        }
        /* This frame has been delivered blank, so it is part of the span. */
        gbl_progress_check_blank(
            observer, frame_epoch - observer->uniform_since_frame_epoch + 1u);
    } else if (changed) {
        ++observer->content_changes;
        if (observer->sustained_reached) {
            ++observer->new_content_after;
        }
        if (observer->has_onset) {
            ++observer->changes_after_onset;
        }
        observer->has_change = true;
        observer->last_change_frame_epoch = frame_epoch;
    }
    observer->has_publication = true;
    observer->final_uniform = uniform;
}

/* Call after committed guest time. The work is constant unless the capture
 * epoch moved. A publication that can no longer be read is counted unsampled. */
static inline void gbl_progress_observe(gbl_progress_observer *observer,
                                        const gbl_machine *machine)
{
    const bool after_anchor = machine->master_cycles > observer->anchor_cycle;
    const uint64_t frame_epoch = machine->ppu.frame_epoch;
    uint64_t missed = 0u;
    bool readable = false;

    if (machine->ppu.capture_epoch > observer->seen_capture_epoch) {
        missed = machine->ppu.capture_epoch - observer->seen_capture_epoch;
        observer->seen_capture_epoch = machine->ppu.capture_epoch;
        readable = machine->ppu.capture_state == GBL_VIDEO_CAPTURE_VALID &&
                   machine->ppu.captured_rows == GBL_PPU_VISIBLE_LINES;
        if (readable) {
            --missed;
        }
    }
    observer->last_cycle = machine->master_cycles;
    observer->last_frame_epoch = frame_epoch;
    if (!after_anchor) {
        observer->anchor_frame_epoch = frame_epoch;
    } else if (machine->ppu.capture_state == GBL_VIDEO_CAPTURE_INVALID &&
               machine->ppu.capture_reason != GBL_VIDEO_INVALID_REASON_NONE &&
               machine->ppu.capture_reason !=
                   GBL_VIDEO_INVALID_REASON_INCOMPLETE) {
        observer->invalid_reason_mask |=
            UINT32_C(1) << (unsigned)machine->ppu.capture_reason;
    }
    /* A lost frame may have held a picture, so the blank run starts over. */
    if (after_anchor && missed != 0u) {
        observer->unsampled += missed;
        observer->uniform_since_frame_epoch = frame_epoch;
    }
    /* The span grows with guest frames even when nothing more publishes, and
     * is read before a later publication can end the run. */
    if (after_anchor && observer->has_publication && observer->final_uniform) {
        gbl_progress_check_blank(
            observer, frame_epoch - observer->uniform_since_frame_epoch);
    }
    if (readable) {
        gbl_progress_publication(observer, machine->video_frame, frame_epoch,
                                 after_anchor);
    }
}

static inline uint64_t gbl_progress_frames_completed(
    const gbl_progress_observer *observer)
{
    return observer->last_frame_epoch - observer->anchor_frame_epoch;
}

static inline uint64_t gbl_progress_unpublished(
    const gbl_progress_observer *observer)
{
    const uint64_t frames = gbl_progress_frames_completed(observer);
    const uint64_t accounted = observer->published + observer->unsampled;

    return frames > accounted ? frames - accounted : 0u;
}

/* Changes that count as progress: only those after the blank, when the screen
 * blanked, so a fade to black is not read as progress. */
static inline uint64_t gbl_progress_new_content(
    const gbl_progress_observer *observer)
{
    return observer->has_onset ? observer->changes_after_onset
                               : observer->content_changes;
}

/* The facts below could explain a guest-stall; none of them is a class. */
static inline bool gbl_progress_static_screen_possible(
    const gbl_progress_observer *observer)
{
    return observer->has_publication && !observer->final_uniform &&
           gbl_progress_new_content(observer) == 0u;
}

static inline bool gbl_progress_long_load_not_excluded(
    const gbl_progress_observer *observer)
{
    return observer->has_publication && observer->final_uniform &&
           gbl_progress_frames_completed(observer) != 0u;
}

static inline bool gbl_progress_stopped_before_anchor(
    const gbl_progress_observer *observer, gbl_progress_end end)
{
    return end == GBL_PROGRESS_END_NAMED_STOP &&
           observer->last_cycle < observer->anchor_cycle;
}

/* True once when the time after the anchor first reaches 600 frames and once
 * at 3600 frames. set_anchor rearms it. */
static inline bool gbl_progress_report_due(gbl_progress_observer *observer)
{
    static const uint64_t frames[] = { 600u, 3600u };
    const uint64_t elapsed =
        observer->last_cycle > observer->anchor_cycle
            ? observer->last_cycle - observer->anchor_cycle
            : 0u;
    bool due = false;

    while (observer->reports_due < sizeof frames / sizeof frames[0] &&
           elapsed >=
               frames[observer->reports_due] * GBL_PROGRESS_FRAME_CYCLES) {
        ++observer->reports_due;
        due = true;
    }
    return due;
}

static inline gbl_progress_class gbl_progress_classify(
    const gbl_progress_observer *observer, gbl_progress_end end,
    uint64_t bound_cycle, const char **unclassified_reason_out)
{
    *unclassified_reason_out = NULL;
    if (end == GBL_PROGRESS_END_NAMED_STOP) {
        return GBL_PROGRESS_NAMED_STOP;
    }
    if (end != GBL_PROGRESS_END_BOUND) {
        *unclassified_reason_out = "run-not-ended-by-bound";
        return GBL_PROGRESS_UNCLASSIFIED;
    }
    if (bound_cycle <= observer->anchor_cycle) {
        *unclassified_reason_out = "bound-not-beyond-anchor";
        return GBL_PROGRESS_UNCLASSIFIED;
    }
    if (gbl_progress_new_content(observer) != 0u) {
        return GBL_PROGRESS_SLOW_PROGRESS;
    }
    if (observer->unsampled != 0u) {
        *unclassified_reason_out = "unsampled-publications";
        return GBL_PROGRESS_UNCLASSIFIED;
    }
    /* A stall is an absence, so it needs the blank span to be seen over.
     * Divide rather than multiply: the span is caller-chosen. */
    if ((bound_cycle - observer->anchor_cycle) / GBL_PROGRESS_FRAME_CYCLES <
        observer->blank_min_frames) {
        *unclassified_reason_out = "window-too-short";
        return GBL_PROGRESS_UNCLASSIFIED;
    }
    return GBL_PROGRESS_GUEST_STALL;
}

static inline const char *gbl_progress_class_name(gbl_progress_class value)
{
    switch (value) {
    case GBL_PROGRESS_NAMED_STOP: return "named-stop";
    case GBL_PROGRESS_SLOW_PROGRESS: return "slow-progress";
    case GBL_PROGRESS_GUEST_STALL: return "guest-stall";
    case GBL_PROGRESS_UNCLASSIFIED: break;
    }
    return NULL;
}

#endif /* GAMEBLOKE_PROGRESS_OBSERVER_H */
