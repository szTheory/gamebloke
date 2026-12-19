#ifndef GBL_AUDIO_INTERNAL_H
#define GBL_AUDIO_INTERNAL_H

#include "gamebloke/gamebloke.h"

#define GBL_AUDIO_SAMPLE_RATE UINT32_C(32768)
#define GBL_AUDIO_SAMPLE_CYCLES UINT64_C(512)
#define GBL_AUDIO_SEQUENCER_CYCLES UINT64_C(32768)
#define GBL_AUDIO_FRAME_BYTES 4u
#define GBL_AUDIO_MAX_CAPTURE_CYCLES UINT64_C(16777216)
#define GBL_AUDIO_MAX_CAPTURE_FRAMES UINT64_C(32768)
#define GBL_AUDIO_MAX_CAPTURE_BYTES ((size_t)131072u)
#define GBL_AUDIO_REGISTER_FIRST UINT32_C(0x04000060)
#define GBL_AUDIO_REGISTER_LAST UINT32_C(0x04000085)
#define GBL_AUDIO_REGISTER_COUNT 19u
#define GBL_AUDIO_WAVE_FIRST UINT32_C(0x04000090)
#define GBL_AUDIO_WAVE_LAST UINT32_C(0x0400009F)
#define GBL_AUDIO_FIFO_FIRST UINT32_C(0x040000A0)
#define GBL_AUDIO_FIFO_LAST UINT32_C(0x040000A7)
#define GBL_AUDIO_FIFO_CAPACITY 32u
#define GBL_AUDIO_FIFO_COUNT 2u

typedef void (*gbl_audio_sample_provider)(
    const gbl_machine_time_preview *candidate, uint64_t cycle,
    void *context, int16_t *left, int16_t *right);

typedef struct gbl_audio_capture {
    gbl_machine *machine;
    uint8_t *destination;
    size_t capacity;
    uint64_t initial_cycle;
    uint64_t last_accepted_cycle;
    size_t bytes_written;
} gbl_audio_capture;

/* Capture storage remains caller-owned and must be writable for capacity
 * bytes for the session lifetime. A new begin explicitly starts a new bounded
 * session; callers must end it before resetting the machine. */
gbl_time_status gbl_audio_capture_begin(gbl_machine *machine,
                                        gbl_audio_capture *capture,
                                        uint8_t *destination,
                                        size_t capacity);
gbl_time_status gbl_machine_advance_to_audio(gbl_machine *machine,
                                              uint64_t target,
                                              gbl_audio_capture *capture);
bool gbl_audio_capture_validate(const gbl_machine *machine,
                                const gbl_audio_capture *capture);
gbl_run_status gbl_cpu_run_audio(gbl_machine *machine,
                                 const gbl_run_options *options,
                                 gbl_run_result *result,
                                 gbl_audio_capture *capture,
                                 uint8_t *staging,
                                 size_t staging_capacity,
                                 uint64_t capture_end_cycle);
gbl_dma_status gbl_machine_dma_step_observed_audio(
    gbl_machine *machine, uint64_t cycle_budget, gbl_dma_step_result *result,
    gbl_dma_step_result *observations, size_t observation_capacity,
    size_t *observation_count, gbl_audio_capture *capture,
    uint8_t *staging, size_t staging_capacity, uint64_t capture_end_cycle,
    gbl_time_status *time_status_out);

/* Optional staging seam shared by capture and later CPU/DMA operations. */
gbl_time_status gbl_machine_prepare_operations_audio(
    const gbl_machine *machine, const gbl_time_operation *operations,
    size_t operation_count, gbl_machine_time_preview *preview,
    uint8_t *staging, size_t staging_capacity, size_t *staged_bytes);
gbl_time_status gbl_machine_prepare_operations_audio_until(
    const gbl_machine *machine, const gbl_time_operation *operations,
    size_t operation_count, gbl_machine_time_preview *preview,
    uint8_t *staging, size_t staging_capacity, size_t *staged_bytes,
    uint64_t capture_end_cycle);
gbl_time_status gbl_machine_prepare_operations_audio_with_provider(
    const gbl_machine *machine, const gbl_time_operation *operations,
    size_t operation_count, gbl_machine_time_preview *preview,
    uint8_t *staging, size_t staging_capacity, size_t *staged_bytes,
    gbl_audio_sample_provider provider, void *provider_context);
/* Audio frames staged while one candidate is advanced across several calls.
 * A frame that would not fit sets overflowed; staging then stops and the
 * candidate keeps advancing, so the caller can report the limit later. */
typedef struct gbl_audio_stage {
    uint8_t *staging;
    size_t capacity;
    size_t staged_bytes;
    uint64_t end_cycle;
    bool overflowed;
} gbl_audio_stage;

/* The direct (no-preview) path. Its caller has already proved that the whole
 * unit reaches no queued event, so only time and audio move. */
void gbl_machine_direct_advance(gbl_machine *machine, uint64_t cycles,
                                gbl_audio_stage *stage);
/* One access on the direct path: a read, or a write to EWRAM or IWRAM. The
 * result matches gbl_bus_read, gbl_bus_read_fetch or gbl_bus_write. */
gbl_bus_result gbl_bus_direct_access(
    gbl_machine *machine, gbl_bus_direction direction,
    gbl_bus_access_role role, uint32_t address, uint8_t width,
    gbl_bus_access_class access_class, uint32_t value,
    gbl_audio_stage *stage);
/* The same access, advancing by a cycle count the caller already quoted at
 * eligibility time; it never calls gbl_bus_quote again. */
gbl_bus_result gbl_bus_direct_access_quoted(
    gbl_machine *machine, gbl_bus_direction direction,
    gbl_bus_access_role role, uint32_t address, uint8_t width,
    gbl_bus_access_class access_class, uint32_t value, uint64_t cycles,
    gbl_audio_stage *stage);

/* gbl_cpu_run_audio takes the direct path for eligible units. The flags are
 * for tests only and are never a user option: SLOW forces the preview path for
 * every unit, and each ADMIT_* flag waives one eligibility rule so a test can
 * show the differential proof catches the wrongly admitted unit. */
#define GBL_CPU_PATH_SLOW UINT32_C(0x001)
#define GBL_CPU_PATH_ADMIT_KIND UINT32_C(0x002)
#define GBL_CPU_PATH_ADMIT_RESULT_FETCH UINT32_C(0x004)
#define GBL_CPU_PATH_ADMIT_STATE UINT32_C(0x008)
#define GBL_CPU_PATH_ADMIT_WRITE UINT32_C(0x010)
#define GBL_CPU_PATH_ADMIT_BUDGET UINT32_C(0x020)
#define GBL_CPU_PATH_ADMIT_TRACE UINT32_C(0x040)
#define GBL_CPU_PATH_ADMIT_EVENT UINT32_C(0x080)
#define GBL_CPU_PATH_ADMIT_AUDIO UINT32_C(0x100)
/* STALE_QUOTE seeds a stale carried quote after eligibility quotes the unit:
 * it perturbs one carried access cycle and the matching aggregate so the unit
 * stays eligible. The differential must catch it, proving execution advances
 * from the carried quote rather than re-quoting. Tests only. */
#define GBL_CPU_PATH_STALE_QUOTE UINT32_C(0x200)
/* SEED_DIFFERENCE perturbs one used per-unit record before eligibility quotes
 * the unit, so the identical-hash proof must fail on a seeded difference. It
 * is never a user option and is consumed only through path_flags. Tests only. */
#define GBL_CPU_PATH_SEED_DIFFERENCE UINT32_C(0x400)
/* fast_units, when not NULL, counts the units that took the direct path. */
gbl_run_status gbl_cpu_run_audio_path(
    gbl_machine *machine, const gbl_run_options *options,
    gbl_run_result *result, gbl_audio_capture *capture, uint8_t *staging,
    size_t staging_capacity, uint64_t capture_end_cycle, uint32_t path_flags,
    uint64_t *fast_units);

/* Advance a caller-owned preview in place by the operation prefix. The preview
 * must already hold the machine state (a zero-operation prepare); a caller
 * that keeps it between calls builds one candidate incrementally. stage may be
 * NULL. After a refusal the preview is unspecified. */
bool gbl_machine_prepare_operations_from(
    const gbl_machine *machine, gbl_machine_time_preview *preview,
    const gbl_time_operation *operations, size_t operation_count,
    gbl_audio_stage *stage, gbl_time_status *status_out);
/* The two preparations below, and prepare_operations_audio_until above, are
 * for in-library callers. They build directly in preview, which is scratch:
 * it is unspecified after a refusal, input_events is never filled (these
 * callers read the machine's timeline) and, as for the public calls,
 * ppu_row_captures at or beyond the count is unspecified. */
gbl_time_status gbl_machine_prepare_time_unpublished(
    const gbl_machine *machine, uint64_t target,
    gbl_machine_time_preview *preview);
gbl_time_status gbl_machine_prepare_operations_unpublished(
    const gbl_machine *machine, const gbl_time_operation *operations,
    size_t operation_count, gbl_machine_time_preview *preview);
bool gbl_machine_commit_time_checked(
    gbl_machine *machine, const gbl_machine_time_preview *preview);
void gbl_machine_time_preview_reset(gbl_machine_time_preview *preview);
void gbl_machine_time_preview_assign(
    gbl_machine_time_preview *destination,
    const gbl_machine_time_preview *source);

uint16_t gbl_audio_read_soundbias(const gbl_audio_state *state);
bool gbl_audio_register_address(uint32_t address);
bool gbl_audio_wave_span_overlaps(uint32_t address, uint8_t width);
bool gbl_audio_wave_span_valid(uint32_t address, uint8_t width);
bool gbl_audio_wave_read_byte(const gbl_audio_state *state,
                              uint32_t address, uint8_t *value);
bool gbl_audio_wave_write(gbl_audio_state *state, uint32_t address,
                          uint8_t width, uint32_t value);
bool gbl_audio_fifo_address(uint32_t address);
bool gbl_audio_fifo_span_overlaps(uint32_t address, uint8_t width);
bool gbl_audio_fifo_span_valid(uint32_t address, uint8_t width);
bool gbl_audio_fifo_write(gbl_audio_state *state, uint32_t address,
                          uint8_t width, uint32_t value);
uint8_t gbl_audio_fifo_clock_timer(gbl_audio_state *state,
                                   uint8_t timer_index);
uint16_t gbl_audio_read_register(const gbl_audio_state *state,
                                 uint32_t address);
bool gbl_audio_state_equal(const gbl_audio_state *left,
                           const gbl_audio_state *right);
bool gbl_audio_state_valid(const gbl_audio_state *state);
uint8_t gbl_audio_apply_register_write(gbl_audio_state *state,
                                       uint32_t address, uint16_t value,
                                       uint8_t lane_mask);
void gbl_audio_write_soundbias(gbl_audio_state *state, uint32_t address,
                               uint8_t value);
void gbl_audio_sample(const gbl_audio_state *state, uint64_t cycle,
                      int16_t *left, int16_t *right);
uint8_t gbl_audio_psg_sample(const gbl_audio_state *state,
                             unsigned channel_index);
void gbl_audio_write_frame(const gbl_audio_state *state, uint64_t cycle,
                           uint8_t *destination);
gbl_time_status gbl_audio_advance_span(
    gbl_machine_time_preview *candidate, uint64_t target, uint8_t *staging,
    size_t staging_capacity, size_t *staged_bytes,
    gbl_audio_sample_provider provider, void *provider_context);
gbl_time_status gbl_audio_advance_span_until(
    gbl_machine_time_preview *candidate, uint64_t target, uint8_t *staging,
    size_t staging_capacity, size_t *staged_bytes,
    gbl_audio_sample_provider provider, void *provider_context,
    uint64_t capture_end_cycle);

#endif
