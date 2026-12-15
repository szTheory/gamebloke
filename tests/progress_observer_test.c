/* progress.observer: classification edge cases, sustained blank and report
 * schedule, driven by setting the observed fields of a zeroed machine. No guest
 * runs. Output is TAP so a failing case names itself. */

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "progress_observer.h"

#define FRAME UINT64_C(280896)
#define PUBLISH_OFFSET UINT64_C(197120) /* line 160 */
#define ANCHOR (UINT64_C(5) * FRAME)
#define BOUND (UINT64_C(10000) * FRAME)

/* Screen 0 is one colour; any other value is a distinct non-uniform screen. */
enum { BLANK = 0 };

static gbl_machine *machine;
static gbl_progress_observer observer;
static bool case_ok;

#define CHECK(condition)                                                   \
    do {                                                                   \
        if (!(condition)) {                                                \
            printf("# line %d: %s\n", __LINE__, #condition);               \
            case_ok = false;                                               \
        }                                                                  \
    } while (0)

static void begin(void)
{
    memset(machine, 0, sizeof *machine);
    gbl_progress_init(&observer, ANCHOR);
    observer.blank_min_frames = 10u;
}

static void publish_as(uint64_t frame, int screen, uint64_t epochs,
                       gbl_video_capture_state state)
{
    memset(machine->video_frame, 0x7F, sizeof machine->video_frame);
    if (screen != BLANK) {
        machine->video_frame[2 * screen] = (uint8_t)screen;
    }
    machine->master_cycles = frame * FRAME + PUBLISH_OFFSET;
    machine->ppu.frame_epoch = frame;
    machine->ppu.capture_epoch += epochs;
    machine->ppu.capture_state = state;
    machine->ppu.capture_reason = GBL_VIDEO_INVALID_REASON_NONE;
    machine->ppu.captured_rows = GBL_PPU_VISIBLE_LINES;
    gbl_progress_observe(&observer, machine);
}

static void publish(uint64_t frame, int screen)
{
    publish_as(frame, screen, 1u, GBL_VIDEO_CAPTURE_VALID);
}

static void publish_run(uint64_t first, uint64_t count, int screen)
{
    uint64_t index;

    for (index = 0u; index < count; ++index) {
        publish(first + index, screen);
    }
}

/* Guest time moves with nothing published. */
static void advance(uint64_t frame)
{
    machine->master_cycles = frame * FRAME + 100u;
    machine->ppu.frame_epoch = frame;
    machine->ppu.capture_state = GBL_VIDEO_CAPTURE_INCOMPLETE;
    machine->ppu.capture_reason = GBL_VIDEO_INVALID_REASON_INCOMPLETE;
    machine->ppu.captured_rows = 0u;
    gbl_progress_observe(&observer, machine);
}

static gbl_progress_class classify(gbl_progress_end end)
{
    const char *reason = NULL;

    return gbl_progress_classify(&observer, end, BOUND, &reason);
}

static gbl_progress_class at_bound(void)
{
    return classify(GBL_PROGRESS_END_BOUND);
}

/* Baseline screen 1 published before the anchor. */
static void baseline(void)
{
    begin();
    publish(4u, 1);
}

static void fade_to_blank_is_stall(void)
{
    baseline();
    publish(5u, 2);
    publish(6u, 3);
    publish(7u, BLANK);
    CHECK(at_bound() == GBL_PROGRESS_GUEST_STALL);
    CHECK(observer.content_changes == 2u);
    CHECK(gbl_progress_new_content(&observer) == 0u);
}

static void new_content_after_blank_is_slow(void)
{
    baseline();
    publish(5u, BLANK);
    publish(6u, 4);
    CHECK(at_bound() == GBL_PROGRESS_SLOW_PROGRESS);
}

static void same_screen_after_blank_is_stall(void)
{
    baseline();
    publish(5u, BLANK);
    publish(6u, 1);
    CHECK(at_bound() == GBL_PROGRESS_GUEST_STALL);
}

static void baseline_after_fade_is_slow(void)
{
    baseline();
    publish(5u, 2);
    publish(6u, 3);
    publish(7u, BLANK);
    publish(8u, 1);
    CHECK(at_bound() == GBL_PROGRESS_SLOW_PROGRESS);
}

static void content_then_blank_forever_is_stall(void)
{
    baseline();
    publish(5u, 2);
    publish_run(6u, 20u, BLANK);
    CHECK(at_bound() == GBL_PROGRESS_GUEST_STALL);
    CHECK(observer.content_changes == 1u);
}

static void blank_content_blank_is_slow(void)
{
    baseline();
    publish(5u, BLANK);
    publish(6u, 4);
    publish(7u, BLANK);
    CHECK(at_bound() == GBL_PROGRESS_SLOW_PROGRESS);
    CHECK(observer.final_uniform);
}

static void unchanged_screen_is_static_stall(void)
{
    baseline();
    publish_run(5u, 3u, 1);
    CHECK(at_bound() == GBL_PROGRESS_GUEST_STALL);
    CHECK(gbl_progress_static_screen_possible(&observer));
    CHECK(!gbl_progress_long_load_not_excluded(&observer));
}

static void changed_screen_without_blank_is_slow(void)
{
    baseline();
    publish(5u, 2);
    CHECK(at_bound() == GBL_PROGRESS_SLOW_PROGRESS);
    CHECK(!observer.has_onset);
}

static void first_screen_without_baseline_counts(void)
{
    begin();
    publish(5u, 2);
    CHECK(at_bound() == GBL_PROGRESS_SLOW_PROGRESS);
    CHECK(!observer.baseline_present);
}

static void skipped_publications_are_unsampled(void)
{
    baseline();
    publish_as(5u, 2, 3u, GBL_VIDEO_CAPTURE_VALID);
    CHECK(observer.unsampled == 2u);
    CHECK(observer.published == 1u);
    publish_as(6u, 3, 1u, GBL_VIDEO_CAPTURE_INCOMPLETE);
    CHECK(observer.unsampled == 3u);
    CHECK(observer.published == 1u);
}

static void blank_short_of_span_is_not_sustained(void)
{
    baseline();
    publish_run(5u, 9u, BLANK);
    publish(14u, 2);
    CHECK(!observer.sustained_reached);
}

static void blank_of_span_is_sustained(void)
{
    baseline();
    publish(5u, BLANK);
    publish(6u, 2);
    publish_run(7u, 10u, BLANK);
    CHECK(observer.sustained_reached);
    CHECK(observer.sustained_onset_frame_epoch == 7u);
}

static void blank_grows_without_publications(void)
{
    baseline();
    publish(5u, BLANK);
    advance(14u);
    CHECK(!observer.sustained_reached);
    advance(15u);
    CHECK(observer.sustained_reached);
}

static void content_before_sustained_blank_is_not_after_it(void)
{
    baseline();
    publish(5u, BLANK);
    publish(6u, 4);
    publish_run(7u, 10u, BLANK);
    CHECK(observer.sustained_reached);
    CHECK(observer.new_content_after == 0u);
    CHECK(at_bound() == GBL_PROGRESS_SLOW_PROGRESS);
}

static void new_content_after_sustained_blank_is_counted(void)
{
    baseline();
    publish_run(5u, 10u, BLANK);
    publish(15u, 2);
    CHECK(observer.new_content_after == 1u);

    baseline();
    publish_run(5u, 10u, BLANK);
    publish(15u, 1);
    CHECK(observer.sustained_reached);
    CHECK(observer.new_content_after == 0u);
}

static void named_stop_is_named_even_before_anchor(void)
{
    baseline();
    publish(5u, 2);
    CHECK(classify(GBL_PROGRESS_END_NAMED_STOP) == GBL_PROGRESS_NAMED_STOP);
    CHECK(!gbl_progress_stopped_before_anchor(&observer,
                                              GBL_PROGRESS_END_NAMED_STOP));
    baseline();
    CHECK(classify(GBL_PROGRESS_END_NAMED_STOP) == GBL_PROGRESS_NAMED_STOP);
    CHECK(gbl_progress_stopped_before_anchor(&observer,
                                             GBL_PROGRESS_END_NAMED_STOP));
    CHECK(classify(GBL_PROGRESS_END_OTHER) == GBL_PROGRESS_UNCLASSIFIED);
}

/* A window shorter than the blank span shows nothing about a stall. */
static void short_window_is_not_a_stall(void)
{
    const char *reason = NULL;

    baseline();
    CHECK(gbl_progress_classify(&observer, GBL_PROGRESS_END_BOUND,
                                ANCHOR + UINT64_C(10) * FRAME - 1u,
                                &reason) == GBL_PROGRESS_UNCLASSIFIED);
    CHECK(reason != NULL && strcmp(reason, "window-too-short") == 0);
    CHECK(gbl_progress_classify(&observer, GBL_PROGRESS_END_BOUND,
                                ANCHOR + UINT64_C(10) * FRAME,
                                &reason) == GBL_PROGRESS_GUEST_STALL);
    publish(5u, 2);
    CHECK(gbl_progress_classify(&observer, GBL_PROGRESS_END_BOUND,
                                ANCHOR + 1u,
                                &reason) == GBL_PROGRESS_SLOW_PROGRESS);
}

/* A lost frame may have held a picture, so it ends the blank run. */
static void lost_publication_restarts_the_blank(void)
{
    baseline();
    publish_run(5u, 6u, BLANK);
    publish_as(12u, BLANK, 2u, GBL_VIDEO_CAPTURE_VALID);
    publish_run(13u, 4u, BLANK);
    CHECK(!observer.sustained_reached);
    CHECK(observer.uniform_since_frame_epoch == 12u);

    baseline();
    publish_run(5u, 6u, BLANK);
    publish_as(12u, BLANK, 1u, GBL_VIDEO_CAPTURE_INCOMPLETE);
    advance(21u);
    CHECK(!observer.sustained_reached);
    advance(22u);
    CHECK(observer.sustained_reached);
    CHECK(observer.sustained_onset_frame_epoch == 12u);
}

static void unsampled_window_is_not_a_stall(void)
{
    const char *reason = NULL;

    baseline();
    publish_as(5u, BLANK, 2u, GBL_VIDEO_CAPTURE_VALID);
    CHECK(gbl_progress_classify(&observer, GBL_PROGRESS_END_BOUND, BOUND,
                                &reason) == GBL_PROGRESS_UNCLASSIFIED);
    CHECK(reason != NULL && strcmp(reason, "unsampled-publications") == 0);
    publish(6u, 2);
    CHECK(at_bound() == GBL_PROGRESS_SLOW_PROGRESS);
}

static bool due_at(uint64_t cycle)
{
    machine->master_cycles = cycle;
    gbl_progress_observe(&observer, machine);
    return gbl_progress_report_due(&observer);
}

static void report_is_due_twice_per_anchor(void)
{
    const uint64_t rearmed = ANCHOR + UINT64_C(4000) * FRAME;

    begin();
    CHECK(!due_at(ANCHOR + UINT64_C(600) * FRAME - 1u));
    CHECK(due_at(ANCHOR + UINT64_C(600) * FRAME));
    CHECK(!gbl_progress_report_due(&observer));
    CHECK(!due_at(ANCHOR + UINT64_C(601) * FRAME));
    CHECK(!due_at(ANCHOR + UINT64_C(3600) * FRAME - 1u));
    CHECK(due_at(ANCHOR + UINT64_C(3600) * FRAME));
    CHECK(!due_at(rearmed));
    gbl_progress_set_anchor(&observer, rearmed);
    CHECK(observer.blank_min_frames == 10u);
    CHECK(!gbl_progress_report_due(&observer));
    CHECK(due_at(rearmed + UINT64_C(600) * FRAME));
}

typedef struct test_case {
    const char *name;
    void (*run)(void);
} test_case;

#define CASE(name) { #name, name }

int main(void)
{
    static const test_case cases[] = {
        CASE(fade_to_blank_is_stall),
        CASE(new_content_after_blank_is_slow),
        CASE(same_screen_after_blank_is_stall),
        CASE(baseline_after_fade_is_slow),
        CASE(content_then_blank_forever_is_stall),
        CASE(blank_content_blank_is_slow),
        CASE(unchanged_screen_is_static_stall),
        CASE(changed_screen_without_blank_is_slow),
        CASE(first_screen_without_baseline_counts),
        CASE(skipped_publications_are_unsampled),
        CASE(blank_short_of_span_is_not_sustained),
        CASE(blank_of_span_is_sustained),
        CASE(blank_grows_without_publications),
        CASE(content_before_sustained_blank_is_not_after_it),
        CASE(new_content_after_sustained_blank_is_counted),
        CASE(named_stop_is_named_even_before_anchor),
        CASE(report_is_due_twice_per_anchor),
        CASE(short_window_is_not_a_stall),
        CASE(lost_publication_restarts_the_blank),
        CASE(unsampled_window_is_not_a_stall),
    };
    const size_t count = sizeof cases / sizeof cases[0];
    size_t index;
    int failures = 0;

    machine = calloc(1u, sizeof *machine);
    if (machine == NULL) {
        fputs("progress-observer: allocation failed\n", stderr);
        return 1;
    }
    printf("TAP version 13\n1..%zu\n", count);
    for (index = 0u; index < count; ++index) {
        case_ok = true;
        cases[index].run();
        failures += case_ok ? 0 : 1;
        printf("%sok %zu - %s\n", case_ok ? "" : "not ", index + 1u,
               cases[index].name);
    }
    free(machine);
    return failures == 0 ? 0 : 1;
}
