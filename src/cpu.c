#include "gamebloke/gamebloke.h"

#include "audio_internal.h"
#include "cpu_helpers.h"
#include "dma_internal.h"
#include "hle_services.h"

#include <limits.h>

#define GBL_CPU_WORD_WIDTH 4u
#define GBL_CPU_HALF_WIDTH 2u
#define GBL_CPU_CPSR_N UINT32_C(0x80000000)
#define GBL_CPU_CPSR_Z UINT32_C(0x40000000)
#define GBL_CPU_CPSR_C UINT32_C(0x20000000)
#define GBL_CPU_CPSR_V UINT32_C(0x10000000)
#define GBL_CPU_CPSR_T UINT32_C(0x00000020)
#define GBL_CPU_CPSR_F UINT32_C(0x00000040)
#define GBL_CPU_CPSR_I UINT32_C(0x00000080)
#define GBL_CPU_CPSR_MODE_MASK UINT32_C(0x0000001F)
#define GBL_CPU_CPSR_USER_MASK UINT32_C(0xF0000000)
#define GBL_CPU_CPSR_PRIV_MASK UINT32_C(0x000000DF)
#define GBL_CPU_CPSR_STATE_MASK UINT32_C(0x00000020)
#define GBL_CPU_PSR_UNALLOC_MASK UINT32_C(0x0FFFFF00)
#define GBL_CPU_MODE_FIQ UINT32_C(0x00000011)
#define GBL_CPU_MODE_IRQ UINT32_C(0x00000012)
#define GBL_CPU_MODE_SVC UINT32_C(0x00000013)
#define GBL_CPU_MODE_ABT UINT32_C(0x00000017)
#define GBL_CPU_MODE_UND UINT32_C(0x0000001B)
#define GBL_CPU_RESULT_SLOT_MAX GBL_CPU_DATA_SLOT_MAX
#define GBL_CPU_REGISTER_EFFECT_MAX 16u

/* Project-selected deterministic HLE cycle policy, not hardware timing:
 * a fixed dispatch cost plus a per-unit transfer cost (1 per 16-bit unit,
 * 2 per 32-bit unit). Cheap to retune; the charge must stay exactly once. */
#define GBL_HLE_DISPATCH_CYCLES UINT64_C(4)
#define GBL_HLE_CYCLES_PER_HALFWORD UINT64_C(1)
#define GBL_HLE_CYCLES_PER_WORD UINT64_C(2)
/* Fixed project-selected costs for the arithmetic services. The hardware
 * timings are data-dependent (Div ~69+ cycles, Sqrt 79-1213); these fixed
 * values keep the HLE charge deterministic and are recorded as
 * project-selected, not hardware timing. */
#define GBL_HLE_DIV_CYCLES UINT64_C(69)
#define GBL_HLE_SQRT_CYCLES UINT64_C(98)

/* CpuSet control word (GBA BIOS Reference, secondary-source-qualified):
 * bits 0-20 unit count, bit 24 fixed-source fill, bit 26 32-bit units.
 * All other bits are ignored. */
#define GBL_HLE_CPUSET_COUNT_MASK UINT32_C(0x001FFFFF)
#define GBL_HLE_CPUSET_FILL_BIT UINT32_C(0x01000000)
#define GBL_HLE_CPUSET_WIDTH32_BIT UINT32_C(0x04000000)

/* The BIOS/unused region lies below 0x02000000; CpuSet refuses a source
 * range that starts or ends there (project-selected terminal guard). */
#define GBL_HLE_CPUSET_GUARD_BASE UINT32_C(0x02000000)

/* Documented register effect: a successful CpuSet leaves r3 at 0x170. */
#define GBL_HLE_CPUSET_R3_RESULT UINT32_C(0x170)

/* CpuFastSet control word (GBA BIOS Reference, secondary-source-qualified):
 * bits 0-20 word count, bit 24 fixed-source fill. There is no bit-26 datasize
 * bit: every unit is 32-bit. GBA rounds the count up to a multiple of eight
 * words, so a copy/fill may overshoot the destination by up to seven words.
 * All other bits are ignored. */
#define GBL_HLE_CPUFASTSET_COUNT_MASK UINT32_C(0x001FFFFF)
#define GBL_HLE_CPUFASTSET_FILL_BIT UINT32_C(0x01000000)

/* The BIOS/unused region lies below 0x02000000; CpuFastSet refuses a source
 * range whose start or rounded 32-bit-wrapped end lies there (project-selected
 * terminal guard). */
#define GBL_HLE_CPUFASTSET_GUARD_BASE UINT32_C(0x02000000)
#define GBL_CPU_STATUS_EFFECT_MAX 1u
#define GBL_CPU_TRACE_UNIT_RECORD_MAX \
    (1u + GBL_CPU_DATA_SLOT_MAX + GBL_CPU_FETCH_SLOT_MAX)

static bool gbl_cpu_bytes_equal(const uint8_t *left, const uint8_t *right,
                                size_t length)
{
    size_t index;

    for (index = 0u; index < length; ++index) {
        if (left[index] != right[index]) {
            return false;
        }
    }
    return true;
}

static void gbl_cpu_copy_bytes(uint8_t *destination, const uint8_t *source,
                               size_t length)
{
    size_t index;

    for (index = 0u; index < length; ++index) {
        destination[index] = source[index];
    }
}

/* DDI0029G §6.5–6.6: register-specified Operand2 shifts add one internal
 * cycle; immediate Operand2 forms add none. The decode selects this table
 * before the same unit is costed, preflighted, and executed. */
static const uint8_t gbl_cpu_arm_operand2_internal_cycles[2] = { 0u, 1u };

typedef enum gbl_cpu_unit_kind {
    GBL_CPU_UNIT_REFILL,
    GBL_CPU_UNIT_DATA_PROCESSING,
    GBL_CPU_UNIT_TRANSFER,
    GBL_CPU_UNIT_SEQUENTIAL,
    GBL_CPU_UNIT_BRANCH,
    GBL_CPU_UNIT_UNSUPPORTED,
    GBL_CPU_UNIT_UNPREDICTABLE,
    GBL_CPU_UNIT_LATER_ARCHITECTURE,
    GBL_CPU_UNIT_UNDEFINED,
    GBL_CPU_UNIT_EXCEPTION,
    GBL_CPU_UNIT_HLE_SWI,
    GBL_CPU_UNIT_HLE_STOP,
    GBL_CPU_UNIT_HLE_IRQ,
    GBL_CPU_UNIT_HLE_IRQ_RETURN
} gbl_cpu_unit_kind;

typedef enum gbl_cpu_data_operation {
    GBL_CPU_DATA_READ,
    GBL_CPU_DATA_WRITE
} gbl_cpu_data_operation;

typedef struct gbl_cpu_data_slot {
    gbl_cpu_data_operation operation;
    gbl_bus_access_class access_class;
    uint32_t address;
    uint32_t write_value;
    uint8_t width;
    uint8_t result_index;
    uint8_t alignment_lane;
    bool rotate_word_read;
    bool rotate_halfword_read;
    bool sign_extend_byte_read;
    bool sign_extend_halfword_read;
} gbl_cpu_data_slot;

typedef struct gbl_cpu_register_effect {
    uint32_t bank_cpsr;
    uint32_t value;
    uint8_t register_index;
    uint8_t result_index;
    bool from_result;
} gbl_cpu_register_effect;

typedef struct gbl_cpu_status_effect {
    uint32_t mask;
    uint32_t value;
    uint8_t spsr_index;
} gbl_cpu_status_effect;

typedef enum gbl_cpu_pc_read_context {
    GBL_CPU_PC_READ_NORMAL = 0,
    GBL_CPU_PC_READ_REGISTER_SHIFT = 1,
    GBL_CPU_PC_READ_STORE_SOURCE = 2,
    GBL_CPU_PC_READ_THUMB_ALIGNED_ADDRESS = 3
} gbl_cpu_pc_read_context;

/* Registry planner tags. `cpuset` and `cpufastset` name the implemented memory
 * SWI planners, `irq` names the asynchronous boundary planner, `halt` names the
 * Halt SWI planner and also marks the `haltcnt` register row, and `none` marks
 * a registered-but-unimplemented service, which takes a named terminal stop
 * instead of a real planner. `irq` and `register` rows carry GBL_HLE_NO_SWI
 * and are skipped by SWI lookup. The lowercase aliases let the registry tag
 * token-paste to an enum value. */
typedef enum gbl_hle_planner {
    GBL_HLE_PLANNER_NONE = 0,
    GBL_HLE_PLANNER_CPUSET = 1,
    GBL_HLE_PLANNER_IRQ = 2,
    GBL_HLE_PLANNER_HALT = 3,
    GBL_HLE_PLANNER_INTRWAIT = 4,
    GBL_HLE_PLANNER_VBLANKINTRWAIT = 5,
    GBL_HLE_PLANNER_CPUFASTSET = 6,
    GBL_HLE_PLANNER_DIV = 7,
    GBL_HLE_PLANNER_SQRT = 8,
    GBL_HLE_PLANNER_LZ77 = 9,
    GBL_HLE_PLANNER_REGISTERRAMRESET = 10,
    GBL_HLE_PLANNER_RLVRAM = 11,
    GBL_HLE_PLANNER_RLWRAM = 12,
    GBL_HLE_PLANNER_LZ77WRAM = 13,
    GBL_HLE_PLANNER_HUFF = 14
} gbl_hle_planner;

#define GBL_HLE_PLANNER_none GBL_HLE_PLANNER_NONE
#define GBL_HLE_PLANNER_cpuset GBL_HLE_PLANNER_CPUSET
#define GBL_HLE_PLANNER_irq GBL_HLE_PLANNER_IRQ
#define GBL_HLE_PLANNER_halt GBL_HLE_PLANNER_HALT
#define GBL_HLE_PLANNER_intrwait GBL_HLE_PLANNER_INTRWAIT
#define GBL_HLE_PLANNER_vblankintrwait GBL_HLE_PLANNER_VBLANKINTRWAIT
#define GBL_HLE_PLANNER_cpufastset GBL_HLE_PLANNER_CPUFASTSET
#define GBL_HLE_PLANNER_div GBL_HLE_PLANNER_DIV
#define GBL_HLE_PLANNER_sqrt GBL_HLE_PLANNER_SQRT
#define GBL_HLE_PLANNER_lz77 GBL_HLE_PLANNER_LZ77
#define GBL_HLE_PLANNER_registerramreset GBL_HLE_PLANNER_REGISTERRAMRESET
#define GBL_HLE_PLANNER_rlvram GBL_HLE_PLANNER_RLVRAM
#define GBL_HLE_PLANNER_rlwram GBL_HLE_PLANNER_RLWRAM
#define GBL_HLE_PLANNER_lz77wram GBL_HLE_PLANNER_LZ77WRAM
#define GBL_HLE_PLANNER_huff GBL_HLE_PLANNER_HUFF

/* CpuSet plan: decoded control word plus the source/destination registers.
 * Filled at decode (plan) time so the guard and cycle policy are decided
 * before any memory effect; embedded in the ephemeral unit. */
typedef struct gbl_hle_plan {
    gbl_hle_planner planner;
    uint32_t source_address;
    uint32_t destination_address;
    uint32_t count;
    uint8_t unit_width;
    bool fill;
    /* IntrWait/VBlankIntrWait wait plan: the serviced bit mask, the flag-word
     * value to write at entry (discard/immediate clear), whether to write it,
     * and whether the already-matched r0=0 case returns without waiting. */
    uint16_t wait_flags;
    uint16_t flag_word_after;
    bool wait_write;
    bool wait_immediate;
    /* LZ77UnCompVram: declared decompressed size and the compressed bytes
     * consumed after the 4-byte header (scanned at plan time). */
    uint32_t decompressed_size;
    uint32_t compressed_bytes;
} gbl_hle_plan;

/* One ephemeral decode is used both to preflight this unit and to execute it. */
typedef struct gbl_cpu_unit {
    gbl_cpu_unit_kind kind;
    uint32_t instruction_address;
    uint32_t opcode;
    uint32_t branch_target;
    uint32_t value;
    uint8_t fetch_count;
    uint8_t fetch_width;
    uint8_t internal_cycles;
    uint8_t post_data_internal_cycles;
    uint8_t post_data_pipeline_cycles;
    uint8_t data_slot_count;
    uint8_t result_count;
    uint8_t register_effect_count;
    uint8_t status_effect_count;
    bool changes_state;
    bool thumb_state;
    bool asynchronous;
    bool fetch_address_from_result;
    bool fetch_target_projected;
    bool timing_prepared;
    /* Set when this unit's per-access quotes were stored below by the single
     * machine-WAITCNT quote in gbl_cpu_refresh_cycle_cost_for_machine. */
    bool machine_quoted;
    bool multiple_transfer;
    bool restore_cpsr_from_spsr;
    uint8_t fetch_result_index;
    uint32_t fetch_result_mask;
    gbl_exception_kind exception_kind;
    gbl_hle_plan hle_plan;
    gbl_cpu_stop_reason hle_stop_reason;
    uint64_t hle_internal_cycles;
    /* IRQ trampoline bookkeeping carried from the entry planner to the entry
     * commit (and from the return planner to the return commit). */
    uint32_t hle_irq_frame_base;
    uint32_t hle_irq_return_address;
    uint32_t fetch_address[GBL_CPU_FETCH_SLOT_MAX];
    uint32_t fetch_result_addend[GBL_CPU_FETCH_SLOT_MAX];
    gbl_bus_access_class fetch_class[GBL_CPU_FETCH_SLOT_MAX];
    gbl_cpu_data_slot data_slots[GBL_CPU_DATA_SLOT_MAX];
    uint32_t results[GBL_CPU_RESULT_SLOT_MAX];
    gbl_cpu_register_effect register_effects[GBL_CPU_REGISTER_EFFECT_MAX];
    gbl_cpu_status_effect status_effects[GBL_CPU_STATUS_EFFECT_MAX];
    /* The eligibility quote's per-slot cycles, so preflight and execution do
     * not re-quote. Fetch slots and data slots are stored separately, by slot,
     * because execution consumes data before fetches. */
    uint64_t fetch_access_cycles[GBL_CPU_FETCH_SLOT_MAX];
    uint64_t data_access_cycles[GBL_CPU_DATA_SLOT_MAX];
    uint64_t cycle_cost;
    uint64_t bus_cycle_cost;
    uint64_t internal_cycle_cost;
    uint64_t post_data_pipeline_cost;
} gbl_cpu_unit;

_Static_assert(GBL_CPU_TRACE_UNIT_RECORD_MAX == 19u,
               "trace capacity covers one instruction, sixteen transfers, and two refills");
_Static_assert(GBL_CPU_DATA_SLOT_MAX == 16u &&
                   GBL_CPU_RESULT_SLOT_MAX == GBL_CPU_DATA_SLOT_MAX &&
                   GBL_CPU_REGISTER_EFFECT_MAX == GBL_CPU_DATA_SLOT_MAX,
               "maximum block work keeps data, result, and register effects bounded together");
_Static_assert(GBL_CPU_FETCH_SLOT_MAX == 2u &&
                   GBL_CPU_STATUS_EFFECT_MAX == 1u,
               "maximum block work retains two refill slots and one status effect");
_Static_assert(GBL_TIME_OPERATION_MAX ==
                   GBL_CPU_FETCH_SLOT_MAX + GBL_CPU_DATA_SLOT_MAX + 2u,
               "time operation capacity covers all fetch, data, and internal slots");

static bool gbl_cpu_add_bus_quote(uint64_t *total,
                                  uint64_t *access_cycles,
                                  const gbl_machine *machine,
                                  gbl_bus_direction direction,
                                  uint32_t address, uint8_t width,
                                  gbl_bus_access_class sequence,
                                  gbl_bus_access_role role,
                                  bool address_unresolved)
{
    gbl_cycle_cost quote;
    bool quoted;

    if (machine != NULL && !address_unresolved) {
        quoted = gbl_bus_quote(machine, address, direction, width, sequence,
                               role, &quote);
    } else {
        quoted = gbl_bus_cost_for(direction,
                                  address_unresolved
                                      ? GBL_BUS_REGION_UNMAPPED
                                      : gbl_bus_region_for_address(address),
                                  width,
                                  sequence, role, &quote);
    }
    if (total == NULL || !quoted ||
        quote.cycles > UINT64_MAX - *total) {
        return false;
    }
    *total += quote.cycles;
    if (access_cycles != NULL) {
        *access_cycles = quote.cycles;
    }
    return true;
}

static bool gbl_cpu_unit_cost(const gbl_machine *machine,
                              gbl_cpu_unit *unit, uint64_t *cost,
                              uint64_t *bus_cycles,
                              uint64_t *internal_cycles,
                              uint64_t *pipeline_bus_cycles)
{
    uint64_t bus_total = 0u;
    uint64_t pipeline_start;
    uint64_t internal_total;
    uint8_t index;

    if (unit == NULL || cost == NULL || bus_cycles == NULL ||
        internal_cycles == NULL || pipeline_bus_cycles == NULL ||
        unit->fetch_count > GBL_CPU_FETCH_SLOT_MAX ||
        unit->data_slot_count > GBL_CPU_DATA_SLOT_MAX) {
        return false;
    }
    for (index = 0u; index < unit->fetch_count; ++index) {
        const bool unresolved = unit->fetch_address_from_result &&
                                !unit->fetch_target_projected;
        const uint32_t address = unresolved ? 0u
                                             : unit->fetch_address[index];

        /* Decode may create a symbolic loaded-PC refill. It has no final
         * quote until candidate reads resolve its target. Keep this interim
         * cost free of a fictitious one-cycle unmapped reservation; run-time
         * preflight requires the target to be projected first. */
        if (unresolved) {
            continue;
        }
        if (!gbl_cpu_add_bus_quote(
                &bus_total,
                machine != NULL ? &unit->fetch_access_cycles[index] : NULL,
                machine, GBL_BUS_DIRECTION_READ, address,
                unit->fetch_width, unit->fetch_class[index],
                GBL_BUS_ROLE_FETCH, false)) {
            return false;
        }
    }
    for (index = 0u; index < unit->data_slot_count; ++index) {
        const gbl_cpu_data_slot *slot = &unit->data_slots[index];
        const gbl_bus_direction direction =
            slot->operation == GBL_CPU_DATA_WRITE
                ? GBL_BUS_DIRECTION_WRITE
                : GBL_BUS_DIRECTION_READ;

        if (!gbl_cpu_add_bus_quote(
                &bus_total,
                machine != NULL ? &unit->data_access_cycles[index] : NULL,
                machine, direction, slot->address, slot->width,
                slot->access_class, GBL_BUS_ROLE_DATA, false)) {
            return false;
        }
    }
    /* This extra LDM-to-PC S cycle is modeled as fetch/bus work but has no
     * resolved guest address or second memory transaction. Keep it explicit
     * in the cost key instead of folding it into an ARM I-cycle interval. */
    pipeline_start = bus_total;
    for (index = 0u; index < unit->post_data_pipeline_cycles; ++index) {
        if (!gbl_cpu_add_bus_quote(&bus_total, NULL, machine,
                                   GBL_BUS_DIRECTION_READ, 0u,
                                   unit->fetch_width,
                                   GBL_BUS_CLASS_SEQUENTIAL,
                                   GBL_BUS_ROLE_FETCH, true)) {
            return false;
        }
    }
    internal_total = (uint64_t)unit->internal_cycles;
    if ((uint64_t)unit->post_data_internal_cycles >
        UINT64_MAX - internal_total) {
        return false;
    }
    internal_total += (uint64_t)unit->post_data_internal_cycles;
    if (unit->hle_internal_cycles > UINT64_MAX - internal_total) {
        return false;
    }
    internal_total += unit->hle_internal_cycles;
    if (internal_total > UINT64_MAX - bus_total) {
        return false;
    }
    *bus_cycles = bus_total;
    *internal_cycles = internal_total;
    *pipeline_bus_cycles = bus_total - pipeline_start;
    *cost = bus_total + internal_total;
    return true;
}

static bool gbl_cpu_refresh_cycle_cost(gbl_cpu_unit *unit)
{
    uint64_t cost;
    uint64_t bus_cycles;
    uint64_t internal_cycles;
    uint64_t pipeline_bus_cycles;

    if (!gbl_cpu_unit_cost(NULL, unit, &cost, &bus_cycles, &internal_cycles,
                           &pipeline_bus_cycles)) {
        return false;
    }
    unit->cycle_cost = cost;
    unit->bus_cycle_cost = bus_cycles;
    unit->internal_cycle_cost = internal_cycles;
    unit->post_data_pipeline_cost = pipeline_bus_cycles;
    return true;
}

static bool gbl_cpu_refresh_cycle_cost_for_machine(
    const gbl_machine *machine, gbl_cpu_unit *unit)
{
    uint64_t cost;
    uint64_t bus_cycles;
    uint64_t internal_cycles;
    uint64_t pipeline_bus_cycles;

    if (machine == NULL || unit == NULL ||
        !gbl_cpu_unit_cost(machine, unit, &cost, &bus_cycles,
                           &internal_cycles, &pipeline_bus_cycles)) {
        return false;
    }
    unit->cycle_cost = cost;
    unit->bus_cycle_cost = bus_cycles;
    unit->internal_cycle_cost = internal_cycles;
    unit->post_data_pipeline_cost = pipeline_bus_cycles;
    unit->machine_quoted = true;
    return true;
}

static bool gbl_cpu_add_data_read_slot(gbl_cpu_unit *unit, uint32_t address,
                                       uint8_t width, uint8_t alignment_lane,
                                       bool rotate_word_read,
                                       uint8_t *result_index)
{
    uint8_t result;
    gbl_cpu_data_slot *slot;

    if (unit == NULL || result_index == NULL ||
        unit->data_slot_count >= GBL_CPU_DATA_SLOT_MAX ||
        unit->result_count >= GBL_CPU_RESULT_SLOT_MAX) {
        return false;
    }
    result = unit->result_count;
    slot = &unit->data_slots[unit->data_slot_count];
    *slot = (gbl_cpu_data_slot){
        .operation = GBL_CPU_DATA_READ,
        .access_class = GBL_BUS_CLASS_NONSEQUENTIAL,
        .address = address,
        .width = width,
        .result_index = result,
        .alignment_lane = alignment_lane,
        .rotate_word_read = rotate_word_read,
        .rotate_halfword_read = false,
        .sign_extend_byte_read = false,
        .sign_extend_halfword_read = false
    };
    unit->data_slot_count++;
    unit->result_count++;
    *result_index = result;
    return true;
}

static bool gbl_cpu_add_subword_read_slot(
    gbl_cpu_unit *unit, uint32_t address, uint8_t width,
    uint8_t alignment_lane, bool rotate_halfword_read,
    bool sign_extend_byte_read, bool sign_extend_halfword_read,
    uint8_t *result_index)
{
    gbl_cpu_data_slot *slot;

    if (!gbl_cpu_add_data_read_slot(unit, address, width, alignment_lane,
                                    false, result_index)) {
        return false;
    }
    slot = &unit->data_slots[unit->data_slot_count - 1u];
    slot->rotate_halfword_read = rotate_halfword_read;
    slot->sign_extend_byte_read = sign_extend_byte_read;
    slot->sign_extend_halfword_read = sign_extend_halfword_read;
    return true;
}

static bool gbl_cpu_add_data_write_slot(gbl_cpu_unit *unit, uint32_t address,
                                        uint8_t width, uint32_t value)
{
    gbl_cpu_data_slot *slot;

    if (unit == NULL || unit->data_slot_count >= GBL_CPU_DATA_SLOT_MAX) {
        return false;
    }
    slot = &unit->data_slots[unit->data_slot_count];
    *slot = (gbl_cpu_data_slot){
        .operation = GBL_CPU_DATA_WRITE,
        .access_class = GBL_BUS_CLASS_NONSEQUENTIAL,
        .address = address,
        .write_value = value,
        .width = width,
        .result_index = UINT8_MAX
    };
    unit->data_slot_count++;
    return true;
}

static bool gbl_cpu_add_literal_register_effect(gbl_cpu_unit *unit,
                                                uint8_t register_index,
                                                uint32_t bank_cpsr,
                                                uint32_t value)
{
    gbl_cpu_register_effect *effect;

    if (unit == NULL || register_index >= 15u ||
        unit->register_effect_count >= GBL_CPU_REGISTER_EFFECT_MAX) {
        return false;
    }
    effect = &unit->register_effects[unit->register_effect_count];
    *effect = (gbl_cpu_register_effect){
        .bank_cpsr = bank_cpsr,
        .value = value,
        .register_index = register_index,
        .result_index = UINT8_MAX,
        .from_result = false
    };
    unit->register_effect_count++;
    return true;
}

static bool gbl_cpu_add_result_register_effect(gbl_cpu_unit *unit,
                                               uint8_t register_index,
                                               uint32_t bank_cpsr,
                                               uint8_t result_index)
{
    gbl_cpu_register_effect *effect;

    if (unit == NULL || register_index >= 15u ||
        result_index >= GBL_CPU_RESULT_SLOT_MAX ||
        unit->register_effect_count >= GBL_CPU_REGISTER_EFFECT_MAX) {
        return false;
    }
    effect = &unit->register_effects[unit->register_effect_count];
    *effect = (gbl_cpu_register_effect){
        .bank_cpsr = bank_cpsr,
        .register_index = register_index,
        .result_index = result_index,
        .from_result = true
    };
    unit->register_effect_count++;
    return true;
}

static bool gbl_cpu_add_status_effect(gbl_cpu_unit *unit, uint32_t mask,
                                      uint32_t value)
{
    if (unit == NULL || mask == 0u ||
        unit->status_effect_count >= GBL_CPU_STATUS_EFFECT_MAX) {
        return false;
    }
    unit->status_effects[unit->status_effect_count] =
        (gbl_cpu_status_effect){ mask, value, UINT8_MAX };
    unit->status_effect_count++;
    return true;
}

static bool gbl_cpu_add_spsr_status_effect(gbl_cpu_unit *unit,
                                           uint8_t spsr_index,
                                           uint32_t mask, uint32_t value)
{
    if (spsr_index >= 5u ||
        !gbl_cpu_add_status_effect(unit, mask, value)) {
        return false;
    }
    unit->status_effects[(size_t)unit->status_effect_count - 1u].spsr_index =
        spsr_index;
    return true;
}

static bool gbl_cpu_trace_stage(const gbl_run_options *options,
                                gbl_trace_record records[
                                    GBL_CPU_TRACE_UNIT_RECORD_MAX],
                                size_t *record_count,
                                gbl_trace_record record);

static void gbl_cpu_write_register(gbl_cpu_state *cpu, uint8_t index,
                                   uint32_t value);

static bool gbl_cpu_address_add(uint32_t address, uint32_t amount,
                                uint32_t *sum)
{
    if (sum == NULL || address > UINT32_MAX - amount) {
        return false;
    }
    *sum = address + amount;
    return true;
}

static gbl_trace_record gbl_cpu_dma_trace_record(
    const gbl_dma_step_result *step)
{
    gbl_trace_record record = { 0 };

    record.guest_cycle = step->completion_cycle;
    record.category = GBL_TRACE_DMA;
    record.bus_owner = GBL_MACHINE_BUS_OWNER_DMA;
    record.dma_status = step->status;
    record.dma_channel = step->channel;
    record.dma_source_address = step->source_address;
    record.dma_destination_address = step->destination_address;
    record.dma_value = step->value;
    record.dma_width = step->width;
    record.dma_startup_cycles = step->startup_cycles;
    record.dma_source_cycles = step->source_cycles;
    record.dma_destination_cycles = step->destination_cycles;
    record.dma_source_sequence = step->source_sequence;
    record.dma_destination_sequence = step->destination_sequence;
    record.dma_remaining = step->remaining;
    record.dma_completed = step->completed;
    record.dma_used_channel_latch = step->used_channel_latch;
    record.dma_value_provenance = step->value_provenance;
    record.dma_result_classification = step->result_classification;
    record.dma_dispute = step->dispute;
    record.dma_hardware_qualification = step->hardware_qualification;
    return record;
}

static bool gbl_cpu_mode_valid(uint32_t cpsr)
{
    switch (cpsr & GBL_CPU_CPSR_MODE_MASK) {
    case UINT32_C(0x10):
    case GBL_CPU_MODE_FIQ:
    case GBL_CPU_MODE_IRQ:
    case GBL_CPU_MODE_SVC:
    case GBL_CPU_MODE_ABT:
    case GBL_CPU_MODE_UND:
    case UINT32_C(0x1F):
        return true;
    default:
        return false;
    }
}

static bool gbl_cpu_spsr_index(uint32_t mode, size_t *index)
{
    size_t selected;

    if (index == NULL) {
        return false;
    }
    switch (mode & GBL_CPU_CPSR_MODE_MASK) {
    case GBL_CPU_MODE_FIQ: selected = 0u; break;
    case GBL_CPU_MODE_IRQ: selected = 1u; break;
    case GBL_CPU_MODE_SVC: selected = 2u; break;
    case GBL_CPU_MODE_ABT: selected = 3u; break;
    case GBL_CPU_MODE_UND: selected = 4u; break;
    default: return false;
    }
    *index = selected;
    return true;
}

typedef struct gbl_cpu_exception_plan {
    uint32_t mode;
    uint32_t vector;
    uint32_t link_register;
    size_t spsr_index;
    gbl_cpu_stop_reason stop_reason;
    bool reset_policy;
} gbl_cpu_exception_plan;

static bool gbl_cpu_prepare_exception(
    const gbl_machine *machine, gbl_exception_kind kind,
    const gbl_cpu_exception_context *context,
    gbl_cpu_exception_plan *plan)
{
    uint32_t return_address = 0u;
    uint32_t instruction_width;
    uint32_t destination_mode;
    uint32_t vector;
    gbl_cpu_stop_reason stop_reason;
    bool reset_policy = false;
    size_t spsr_index;

    if (machine == NULL || context == NULL || plan == NULL ||
        !machine->initialized) {
        return false;
    }
    if (!gbl_cpu_mode_valid(machine->cpu.cpsr)) {
        return false;
    }
    instruction_width = context->thumb_state ? UINT32_C(2) : UINT32_C(4);
    if (context->thumb_state !=
            ((machine->cpu.cpsr & GBL_CPU_CPSR_T) != 0u) ||
        (context->current_address & (instruction_width - 1u)) != 0u ||
        (context->next_address & (instruction_width - 1u)) != 0u ||
        (context->fault_address & (instruction_width - 1u)) != 0u) {
        return false;
    }

    switch (kind) {
    case GBL_EXCEPTION_RESET:
        destination_mode = GBL_CPU_MODE_SVC;
        vector = 0u;
        return_address = 0u;
        stop_reason = GBL_CPU_STOP_RESET_NO_BIOS;
        reset_policy = true;
        break;
    case GBL_EXCEPTION_UNDEFINED:
        destination_mode = GBL_CPU_MODE_UND;
        vector = 4u;
        stop_reason = GBL_CPU_STOP_UNDEFINED_NO_BIOS;
        if (!gbl_cpu_address_add(context->current_address, instruction_width,
                                 &return_address)) {
            return false;
        }
        break;
    case GBL_EXCEPTION_SWI:
        destination_mode = GBL_CPU_MODE_SVC;
        vector = 8u;
        stop_reason = GBL_CPU_STOP_SWI_NO_BIOS;
        if (!gbl_cpu_address_add(context->current_address, instruction_width,
                                 &return_address)) {
            return false;
        }
        break;
    case GBL_EXCEPTION_PREFETCH_ABORT:
        destination_mode = GBL_CPU_MODE_ABT;
        vector = 12u;
        stop_reason = GBL_CPU_STOP_PREFETCH_ABORT_NO_BIOS;
        if (!gbl_cpu_address_add(context->fault_address, UINT32_C(4),
                                 &return_address)) {
            return false;
        }
        break;
    case GBL_EXCEPTION_DATA_ABORT:
        destination_mode = GBL_CPU_MODE_ABT;
        vector = 16u;
        stop_reason = GBL_CPU_STOP_DATA_ABORT_NO_BIOS;
        if (!gbl_cpu_address_add(context->fault_address, UINT32_C(8),
                                 &return_address)) {
            return false;
        }
        break;
    case GBL_EXCEPTION_IRQ:
        destination_mode = GBL_CPU_MODE_IRQ;
        vector = 24u;
        stop_reason = GBL_CPU_STOP_IRQ_NO_BIOS;
        if (!gbl_cpu_address_add(context->next_address, UINT32_C(4),
                                 &return_address)) {
            return false;
        }
        break;
    case GBL_EXCEPTION_FIQ:
        destination_mode = GBL_CPU_MODE_FIQ;
        vector = 28u;
        stop_reason = GBL_CPU_STOP_FIQ_NO_BIOS;
        if (!gbl_cpu_address_add(context->next_address, UINT32_C(4),
                                 &return_address)) {
            return false;
        }
        break;
    case GBL_EXCEPTION_COPROCESSOR:
        destination_mode = GBL_CPU_MODE_UND;
        vector = 4u;
        stop_reason = GBL_CPU_STOP_COPROCESSOR_NO_BIOS;
        if (!gbl_cpu_address_add(context->current_address, instruction_width,
                                 &return_address)) {
            return false;
        }
        break;
    case GBL_EXCEPTION_NONE:
    default:
        return false;
    }

    if (!gbl_cpu_spsr_index(destination_mode, &spsr_index)) {
        return false;
    }
    plan->mode = destination_mode;
    plan->vector = vector;
    plan->link_register = return_address;
    plan->spsr_index = spsr_index;
    plan->stop_reason = stop_reason;
    plan->reset_policy = reset_policy;
    return true;
}

gbl_cpu_status gbl_cpu_set_cpsr(gbl_machine *machine, uint32_t cpsr)
{
    const bool new_thumb = (cpsr & GBL_CPU_CPSR_T) != 0u;
    bool old_thumb;

    if (machine == NULL || !machine->initialized) {
        return GBL_CPU_STATUS_INVALID_ARGUMENT;
    }
    if (!gbl_cpu_mode_valid(cpsr)) {
        return GBL_CPU_STATUS_INVALID_MODE;
    }
    old_thumb = (machine->cpu.cpsr & GBL_CPU_CPSR_T) != 0u;
    if (old_thumb != new_thumb) {
        const uint32_t alignment = new_thumb ? UINT32_C(1) : UINT32_C(3);

        if ((machine->cpu.execution_address & alignment) != 0u) {
            return GBL_CPU_STATUS_INVALID_CONTEXT;
        }
        machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){ 0 };
        machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){ 0 };
        machine->cpu.next_fetch_sequential = false;
    }
    machine->cpu.cpsr = cpsr;
    return GBL_CPU_STATUS_OK;
}

gbl_cpu_status gbl_cpu_get_spsr(const gbl_machine *machine,
                                uint32_t *spsr_out)
{
    size_t index;

    if (machine == NULL || spsr_out == NULL || !machine->initialized) {
        return GBL_CPU_STATUS_INVALID_ARGUMENT;
    }
    if (!gbl_cpu_mode_valid(machine->cpu.cpsr)) {
        return GBL_CPU_STATUS_INVALID_MODE;
    }
    if (!gbl_cpu_spsr_index(machine->cpu.cpsr, &index)) {
        return GBL_CPU_STATUS_SPSR_ABSENT;
    }
    *spsr_out = machine->cpu.spsr[index];
    return GBL_CPU_STATUS_OK;
}

gbl_cpu_status gbl_cpu_enter_exception(
    gbl_machine *machine, gbl_exception_kind kind,
    const gbl_cpu_exception_context *context)
{
    gbl_cpu_exception_plan plan;
    gbl_cpu_state *cpu;
    gbl_bus_result internal_result;
    uint32_t saved_cpsr;
    uint32_t next_cpsr;

    if (machine == NULL || context == NULL || !machine->initialized) {
        return GBL_CPU_STATUS_INVALID_ARGUMENT;
    }
    if (kind <= GBL_EXCEPTION_NONE || kind > GBL_EXCEPTION_COPROCESSOR) {
        return GBL_CPU_STATUS_INVALID_EXCEPTION;
    }
    if (!gbl_cpu_mode_valid(machine->cpu.cpsr)) {
        return GBL_CPU_STATUS_INVALID_MODE;
    }
    if (!gbl_cpu_prepare_exception(machine, kind, context, &plan)) {
        return GBL_CPU_STATUS_INVALID_CONTEXT;
    }
    if ((kind == GBL_EXCEPTION_IRQ &&
         (machine->cpu.cpsr & GBL_CPU_CPSR_I) != 0u) ||
        (kind == GBL_EXCEPTION_FIQ &&
         (machine->cpu.cpsr & GBL_CPU_CPSR_F) != 0u)) {
        return GBL_CPU_STATUS_MASKED;
    }
    if (machine->master_cycles == UINT64_MAX) {
        return GBL_CPU_STATUS_COUNTER_OVERFLOW;
    }

    internal_result = gbl_bus_internal(machine, UINT64_C(1));
    if (internal_result.status == GBL_BUS_STATUS_TIME_OVERFLOW) {
        return GBL_CPU_STATUS_COUNTER_OVERFLOW;
    }
    if (internal_result.status != GBL_BUS_STATUS_OK ||
        internal_result.cycles != UINT64_C(1)) {
        return GBL_CPU_STATUS_BUS_ERROR;
    }

    cpu = &machine->cpu;
    saved_cpsr = cpu->cpsr;
    cpu->spsr[plan.spsr_index] = plan.reset_policy ? 0u : saved_cpsr;
    next_cpsr = saved_cpsr & ~(GBL_CPU_CPSR_T | GBL_CPU_CPSR_MODE_MASK);
    next_cpsr |= plan.mode | GBL_CPU_CPSR_I;
    if (kind == GBL_EXCEPTION_RESET || kind == GBL_EXCEPTION_FIQ) {
        next_cpsr |= GBL_CPU_CPSR_F;
    }
    cpu->cpsr = next_cpsr;
    gbl_cpu_write_register(cpu, (uint8_t)14u, plan.link_register);
    cpu->execution_address = plan.vector;
    cpu->pipeline[0] = (gbl_cpu_pipeline_entry){ 0 };
    cpu->pipeline[1] = (gbl_cpu_pipeline_entry){ 0 };
    cpu->next_fetch_sequential = false;
    cpu->last_exception = (gbl_cpu_last_exception){
        kind,
        context->current_address,
        context->next_address,
        context->fault_address,
        context->thumb_state
    };
    cpu->stopped = true;
    cpu->stop_reason = plan.stop_reason;
    return GBL_CPU_STATUS_OK;
}

static bool gbl_cpu_fetch_address_valid(uint32_t address, uint8_t width)
{
    const uint32_t mask = width == (uint8_t)GBL_CPU_WORD_WIDTH
                              ? UINT32_C(3)
                              : UINT32_C(1);

    return (width == (uint8_t)GBL_CPU_WORD_WIDTH ||
            width == (uint8_t)GBL_CPU_HALF_WIDTH) &&
           (address & mask) == 0u &&
           address <= UINT32_MAX - mask;
}

static bool gbl_cpu_schedule_refill(gbl_cpu_unit *unit, uint32_t address,
                                    bool thumb)
{
    const uint8_t width = thumb ? (uint8_t)GBL_CPU_HALF_WIDTH
                                : (uint8_t)GBL_CPU_WORD_WIDTH;
    uint32_t second_address;

    if (unit == NULL || !gbl_cpu_fetch_address_valid(address, width) ||
        !gbl_cpu_address_add(address, (uint32_t)width, &second_address) ||
        !gbl_cpu_fetch_address_valid(second_address, width)) {
        return false;
    }
    unit->fetch_count = (uint8_t)GBL_CPU_FETCH_SLOT_MAX;
    unit->fetch_width = width;
    unit->fetch_address[0] = address;
    unit->fetch_address[1] = second_address;
    unit->fetch_class[0] = GBL_BUS_CLASS_NONSEQUENTIAL;
    unit->fetch_class[1] = GBL_BUS_CLASS_SEQUENTIAL;
    return gbl_cpu_refresh_cycle_cost(unit);
}

/* ARMv4T word loads to PC continue in ARM state. The loaded word result is
 * the source for both refill addresses; the low bits are ignored, and the
 * second address wraps in the 32-bit address space. Preflight validates this
 * bounded symbolic form before the data read, then execution resolves it
 * once from the actual result. Scalar LDR applies its rotation first; LDM
 * uses the aligned block-transfer word unchanged. */
static bool gbl_cpu_schedule_result_refill(gbl_cpu_unit *unit,
                                           uint8_t result_index,
                                           bool thumb)
{
    const uint8_t width = thumb ? (uint8_t)GBL_CPU_HALF_WIDTH
                                : (uint8_t)GBL_CPU_WORD_WIDTH;

    if (unit == NULL || result_index >= unit->result_count) {
        return false;
    }
    unit->kind = GBL_CPU_UNIT_BRANCH;
    unit->changes_state = false;
    unit->thumb_state = thumb;
    unit->fetch_address_from_result = true;
    unit->fetch_result_index = result_index;
    unit->fetch_result_mask = thumb ? ~UINT32_C(1) : ~UINT32_C(3);
    unit->fetch_count = (uint8_t)GBL_CPU_FETCH_SLOT_MAX;
    unit->fetch_width = width;
    unit->fetch_result_addend[0] = 0u;
    unit->fetch_result_addend[1] = (uint32_t)width;
    unit->fetch_class[0] = GBL_BUS_CLASS_NONSEQUENTIAL;
    unit->fetch_class[1] = GBL_BUS_CLASS_SEQUENTIAL;
    return gbl_cpu_refresh_cycle_cost(unit);
}

static bool gbl_cpu_result_refill_shape_valid(const gbl_cpu_unit *unit)
{
    uint8_t index;

    if (unit == NULL || unit->fetch_result_index >= unit->result_count) {
        return false;
    }
    if (!unit->multiple_transfer) {
        return unit->data_slot_count == 1u && unit->result_count == 1u &&
               unit->data_slots[0].operation == GBL_CPU_DATA_READ &&
               unit->data_slots[0].width ==
                   (uint8_t)GBL_CPU_WORD_WIDTH &&
               unit->data_slots[0].result_index ==
                   unit->fetch_result_index &&
               unit->data_slots[0].rotate_word_read;
    }

    if (unit->data_slot_count == 0u ||
        unit->data_slot_count != unit->result_count ||
        unit->fetch_result_index + 1u != unit->data_slot_count) {
        return false;
    }
    for (index = 0u; index < unit->data_slot_count; ++index) {
        const gbl_cpu_data_slot *slot = &unit->data_slots[index];

        if (slot->operation != GBL_CPU_DATA_READ ||
            slot->width != (uint8_t)GBL_CPU_WORD_WIDTH ||
            slot->result_index != index || slot->rotate_word_read ||
            slot->rotate_halfword_read || slot->sign_extend_byte_read ||
            slot->sign_extend_halfword_read) {
            return false;
        }
    }
    return true;
}

static bool gbl_cpu_spsr_return_shape_valid(const gbl_cpu_unit *unit)
{
    return unit != NULL && unit->restore_cpsr_from_spsr &&
           unit->multiple_transfer && unit->fetch_address_from_result &&
           unit->status_effect_count == 1u &&
           unit->status_effects[0].spsr_index == UINT8_MAX &&
           unit->status_effects[0].mask == UINT32_MAX &&
           unit->thumb_state ==
               ((unit->status_effects[0].value & GBL_CPU_CPSR_T) != 0u);
}

static bool gbl_cpu_schedule_sequential_fetch(gbl_cpu_unit *unit,
                                              uint32_t address, bool thumb)
{
    const uint8_t width = thumb ? (uint8_t)GBL_CPU_HALF_WIDTH
                                : (uint8_t)GBL_CPU_WORD_WIDTH;

    if (unit == NULL || !gbl_cpu_fetch_address_valid(address, width)) {
        return false;
    }
    unit->fetch_count = (uint8_t)1u;
    unit->fetch_width = width;
    unit->fetch_address[0] = address;
    unit->fetch_class[0] = GBL_BUS_CLASS_SEQUENTIAL;
    return gbl_cpu_refresh_cycle_cost(unit);
}

static bool gbl_cpu_pipeline_is_empty(const gbl_cpu_state *cpu)
{
    return !cpu->pipeline[0].valid && !cpu->pipeline[1].valid;
}

static bool gbl_cpu_pipeline_is_arm_sequential_wrap(
    const gbl_cpu_state *cpu)
{
    return (cpu->cpsr & GBL_CPU_CPSR_T) == 0u &&
           cpu->pipeline[0].address == UINT32_C(0xFFFFFFFC) &&
           cpu->pipeline[1].address == 0u;
}

static bool gbl_cpu_pipeline_is_thumb_sequential_wrap(
    const gbl_cpu_state *cpu)
{
    return (cpu->cpsr & GBL_CPU_CPSR_T) != 0u &&
           cpu->pipeline[0].address == UINT32_C(0xFFFFFFFE) &&
           cpu->pipeline[1].address == 0u;
}

static bool gbl_cpu_pipeline_is_ready(const gbl_cpu_state *cpu)
{
    const bool thumb = (cpu->cpsr & GBL_CPU_CPSR_T) != 0u;
    const uint8_t width = thumb ? (uint8_t)GBL_CPU_HALF_WIDTH
                                : (uint8_t)GBL_CPU_WORD_WIDTH;
    uint32_t expected_second_address;

    if (!cpu->pipeline[0].valid || !cpu->pipeline[1].valid ||
        cpu->pipeline[0].width != width ||
        cpu->pipeline[1].width != width ||
        !gbl_cpu_fetch_address_valid(cpu->pipeline[0].address, width) ||
        !gbl_cpu_fetch_address_valid(cpu->pipeline[1].address, width) ||
        cpu->execution_address != cpu->pipeline[0].address ||
        !cpu->next_fetch_sequential) {
        return false;
    }
    if (!gbl_cpu_address_add(cpu->pipeline[0].address, (uint32_t)width,
                             &expected_second_address)) {
        /* Result-driven PC loads can form one exact modulo refill pair. The
         * decoder recognizes it explicitly and stops before executing the
         * first instruction at that ARM/Thumb boundary. */
        return thumb ? gbl_cpu_pipeline_is_thumb_sequential_wrap(cpu)
                     : gbl_cpu_pipeline_is_arm_sequential_wrap(cpu);
    }
    return cpu->pipeline[1].address == expected_second_address;
}

static uint32_t gbl_cpu_read_register_in_bank(
    const gbl_cpu_state *cpu, uint8_t index, uint32_t bank_cpsr,
    uint32_t instruction_address, gbl_cpu_pc_read_context context)
{
    uint32_t mode;

    if (index == (uint8_t)15u) {
        const bool thumb = (bank_cpsr & GBL_CPU_CPSR_T) != 0u;

        if (context == GBL_CPU_PC_READ_THUMB_ALIGNED_ADDRESS) {
            return (instruction_address + UINT32_C(4)) & ~UINT32_C(3);
        }
        return instruction_address +
               (thumb ? UINT32_C(4)
                      : context == GBL_CPU_PC_READ_REGISTER_SHIFT ||
                                context == GBL_CPU_PC_READ_STORE_SOURCE
                            ? UINT32_C(12)
                            : UINT32_C(8));
    }
    if (index <= (uint8_t)7u) {
        return cpu->r0_7[index];
    }
    mode = bank_cpsr & GBL_CPU_CPSR_MODE_MASK;
    if (mode == GBL_CPU_MODE_FIQ) {
        return cpu->fiq_r8_14[(size_t)index - 8u];
    }
    if (index <= (uint8_t)12u) {
        return cpu->usr_r8_14[(size_t)index - 8u];
    }
    switch (mode) {
    case GBL_CPU_MODE_IRQ:
        return cpu->irq_r13_14[(size_t)index - 13u];
    case GBL_CPU_MODE_SVC:
        return cpu->svc_r13_14[(size_t)index - 13u];
    case GBL_CPU_MODE_ABT:
        return cpu->abt_r13_14[(size_t)index - 13u];
    case GBL_CPU_MODE_UND:
        return cpu->und_r13_14[(size_t)index - 13u];
    default:
        return cpu->usr_r8_14[(size_t)index - 8u];
    }
}

static uint32_t gbl_cpu_read_register(const gbl_cpu_state *cpu,
                                      uint8_t index,
                                      uint32_t instruction_address,
                                      gbl_cpu_pc_read_context context)
{
    return gbl_cpu_read_register_in_bank(
        cpu, index, cpu->cpsr, instruction_address, context);
}

static void gbl_cpu_write_register_in_bank(gbl_cpu_state *cpu,
                                           uint8_t index,
                                           uint32_t bank_cpsr,
                                           uint32_t value)
{
    const uint32_t mode = bank_cpsr & GBL_CPU_CPSR_MODE_MASK;

    if (index <= (uint8_t)7u) {
        cpu->r0_7[index] = value;
    } else if (mode == GBL_CPU_MODE_FIQ) {
        cpu->fiq_r8_14[(size_t)index - 8u] = value;
    } else if (index <= (uint8_t)12u) {
        cpu->usr_r8_14[(size_t)index - 8u] = value;
    } else {
        switch (mode) {
        case GBL_CPU_MODE_IRQ:
            cpu->irq_r13_14[(size_t)index - 13u] = value;
            break;
        case GBL_CPU_MODE_SVC:
            cpu->svc_r13_14[(size_t)index - 13u] = value;
            break;
        case GBL_CPU_MODE_ABT:
            cpu->abt_r13_14[(size_t)index - 13u] = value;
            break;
        case GBL_CPU_MODE_UND:
            cpu->und_r13_14[(size_t)index - 13u] = value;
            break;
        default:
            cpu->usr_r8_14[(size_t)index - 8u] = value;
            break;
        }
    }
}

static void gbl_cpu_write_register(gbl_cpu_state *cpu, uint8_t index,
                                   uint32_t value)
{
    gbl_cpu_write_register_in_bank(cpu, index, cpu->cpsr, value);
}

static void gbl_cpu_commit_effects(gbl_cpu_state *cpu,
                                   const gbl_cpu_unit *unit)
{
    uint8_t index;

    for (index = 0u; index < unit->register_effect_count; ++index) {
        const gbl_cpu_register_effect *effect =
            &unit->register_effects[index];
        const uint32_t value = effect->from_result
                                   ? unit->results[effect->result_index]
                                   : effect->value;

        gbl_cpu_write_register_in_bank(cpu, effect->register_index,
                                       effect->bank_cpsr, value);
    }
    for (index = 0u; index < unit->status_effect_count; ++index) {
        const gbl_cpu_status_effect *effect = &unit->status_effects[index];

        uint32_t *status = effect->spsr_index == UINT8_MAX
                               ? &cpu->cpsr
                               : &cpu->spsr[effect->spsr_index];

        *status = (*status & ~effect->mask) |
                  (effect->value & effect->mask);
    }
}

static bool gbl_cpu_condition_passed(uint8_t condition, uint32_t cpsr)
{
    const bool n = (cpsr & GBL_CPU_CPSR_N) != 0u;
    const bool z = (cpsr & GBL_CPU_CPSR_Z) != 0u;
    const bool c = (cpsr & GBL_CPU_CPSR_C) != 0u;
    const bool v = (cpsr & GBL_CPU_CPSR_V) != 0u;

    switch (condition) {
    case 0u: return z;
    case 1u: return !z;
    case 2u: return c;
    case 3u: return !c;
    case 4u: return n;
    case 5u: return !n;
    case 6u: return v;
    case 7u: return !v;
    case 8u: return c && !z;
    case 9u: return !c || z;
    case 10u: return n == v;
    case 11u: return n != v;
    case 12u: return !z && n == v;
    case 13u: return z || n != v;
    case 14u: return true;
    default: return false;
    }
}

static uint32_t gbl_cpu_nz_flags(uint32_t value)
{
    return ((value & GBL_CPU_CPSR_N) != 0u ? GBL_CPU_CPSR_N : 0u) |
           (value == 0u ? GBL_CPU_CPSR_Z : 0u);
}

static bool gbl_cpu_next_sequential_address(const gbl_cpu_state *cpu,
                                           bool thumb,
                                           uint32_t *address)
{
    const uint32_t width = thumb ? UINT32_C(2) : UINT32_C(4);

    return gbl_cpu_address_add(cpu->pipeline[1].address, width, address);
}

static bool gbl_cpu_data_span_valid(uint32_t address, uint8_t width)
{
    return (width == (uint8_t)GBL_CPU_HALF_WIDTH ||
            width == (uint8_t)GBL_CPU_WORD_WIDTH || width == 1u) &&
           address <= UINT32_MAX - ((uint32_t)width - UINT32_C(1));
}

static bool gbl_cpu_prepare_data_transfer(gbl_cpu_unit *unit,
                                          uint32_t address, uint8_t width,
                                          bool load, uint8_t destination,
                                          uint32_t store_value,
                                          bool rotate_word_load,
                                          uint32_t bank_cpsr)
{
    uint8_t result_index = UINT8_MAX;
    const uint32_t bus_address =
        width == (uint8_t)GBL_CPU_WORD_WIDTH
            ? address & ~UINT32_C(3)
            : address;

    unit->kind = GBL_CPU_UNIT_TRANSFER;
    if (load) {
        return gbl_cpu_add_data_read_slot(
                   unit, bus_address, width,
                   (uint8_t)(address & UINT32_C(3)), rotate_word_load,
                   &result_index) &&
               gbl_cpu_add_result_register_effect(
                   unit, destination, bank_cpsr, result_index);
    }
    return gbl_cpu_add_data_write_slot(unit, bus_address, width, store_value);
}

/* DDI0100I A6.5 defines the Thumb transfer forms. This builder translates
 * those decoded operands into the existing single-unit bus/result plan. Its
 * odd halfword handling follows the selected GBA ARM7 policy in GBATEK 3.06;
 * the bus remains responsible for the raw value returned by each region. */
static bool gbl_cpu_prepare_thumb_data_transfer(
    gbl_cpu_unit *unit, uint32_t address, uint8_t width, bool load,
    uint8_t destination, uint32_t store_value, bool signed_byte,
    bool signed_halfword, uint32_t bank_cpsr,
    uint32_t next_fetch_address)
{
    uint32_t bus_address = address;
    uint8_t slot_width = width;
    uint8_t result_index = UINT8_MAX;
    uint8_t alignment_lane = (uint8_t)(address & UINT32_C(3));
    bool rotate_word = false;
    bool rotate_halfword = false;
    bool extend_byte = signed_byte;
    bool extend_halfword = signed_halfword;

    if (width == (uint8_t)GBL_CPU_WORD_WIDTH) {
        bus_address &= ~UINT32_C(3);
        rotate_word = load;
    } else if (width == (uint8_t)GBL_CPU_HALF_WIDTH) {
        const bool odd = (address & UINT32_C(1)) != 0u;

        if (load && signed_halfword && odd) {
            /* ARM7/GBA odd LDRSH is the signed byte at the original address. */
            slot_width = 1u;
            extend_byte = true;
            extend_halfword = false;
        } else {
            bus_address &= ~UINT32_C(1);
            alignment_lane = (uint8_t)(address & UINT32_C(1));
            rotate_halfword = load && !signed_halfword && odd;
        }
    }

    if (!gbl_cpu_data_span_valid(bus_address, slot_width)) {
        return false;
    }
    unit->kind = GBL_CPU_UNIT_TRANSFER;
    if (load) {
        const bool use_subword_slot = rotate_halfword || extend_byte ||
                                      extend_halfword;
        const bool slot_added = use_subword_slot
            ? gbl_cpu_add_subword_read_slot(
                  unit, bus_address, slot_width, alignment_lane,
                  rotate_halfword, extend_byte, extend_halfword,
                  &result_index)
            : gbl_cpu_add_data_read_slot(
                  unit, bus_address, slot_width, alignment_lane,
                  rotate_word, &result_index);

        if (!slot_added ||
            !gbl_cpu_add_result_register_effect(
                unit, destination, bank_cpsr, result_index)) {
            return false;
        }
    } else {
        uint32_t masked_value = store_value;

        if (slot_width == 1u) {
            masked_value &= UINT32_C(0x000000FF);
        } else if (slot_width == (uint8_t)GBL_CPU_HALF_WIDTH) {
            masked_value &= UINT32_C(0x0000FFFF);
        } else {
            bus_address = address & ~UINT32_C(3);
        }
        if (!gbl_cpu_add_data_write_slot(unit, bus_address, slot_width,
                                         masked_value)) {
            return false;
        }
    }
    if (!gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address, true)) {
        return false;
    }
    return true;
}

static bool gbl_cpu_is_arm_extension(uint32_t opcode)
{
    /* Allocated later-version encodings in DDI0100I A3.16.2-.4, A4.
     * Reserved holes are not evidence of a supported or later instruction. */
    return (opcode & UINT32_C(0xFE000000)) == UINT32_C(0xFA000000) ||
           (opcode & UINT32_C(0x0FFFFFF0)) == UINT32_C(0x012FFF30) ||
           (opcode & UINT32_C(0x0FFFFFF0)) == UINT32_C(0x012FFF20) ||
           (opcode & UINT32_C(0x0FF000F0)) == UINT32_C(0x01200070) ||
           (opcode & UINT32_C(0x0FFF0FF0)) == UINT32_C(0x016F0F10) ||
           (opcode & UINT32_C(0x0F900FF0)) == UINT32_C(0x01000050) ||
           (opcode & UINT32_C(0x0F900090)) == UINT32_C(0x01000080) ||
           (opcode & UINT32_C(0x0FF000F0)) == UINT32_C(0x00400090) ||
           (opcode & UINT32_C(0x0FE00000)) == UINT32_C(0x0C400000) ||
           (opcode & UINT32_C(0x0FFF0FF0)) == UINT32_C(0x06BF0F30) ||
           (opcode & UINT32_C(0x0FFF0FF0)) == UINT32_C(0x06BF0FB0) ||
           (opcode & UINT32_C(0x0FFF0FF0)) == UINT32_C(0x06FF0FB0);
}

/* ARM ARM DDI0100I A3.16.5 reserves this encoding space as architecturally
 * undefined; ARM7TDMI implements the ARMv4T architecture. */
static bool gbl_cpu_is_arm_undefined_space(uint32_t opcode)
{
    return (opcode & UINT32_C(0x0FF000F0)) == UINT32_C(0x07F000F0);
}

static bool gbl_cpu_schedule_pc_write(gbl_cpu_unit *unit, uint32_t value,
                                      uint32_t restored_cpsr,
                                      bool restore_status);

static bool gbl_cpu_decode_data_processing(const gbl_cpu_state *cpu,
                                           gbl_cpu_unit *unit,
                                           uint32_t next_fetch_address)
{
    const uint32_t opcode = unit->opcode;
    const bool immediate = (opcode & UINT32_C(0x02000000)) != 0u;
    const bool register_shift = !immediate &&
        (opcode & UINT32_C(0x00000010)) != 0u;
    const uint8_t operation = (uint8_t)((opcode >> 21u) & UINT32_C(0x0F));
    const bool set_flags = (opcode & UINT32_C(0x00100000)) != 0u;
    const uint8_t rn = (uint8_t)((opcode >> 16u) & UINT32_C(0x0F));
    const uint8_t rd = (uint8_t)((opcode >> 12u) & UINT32_C(0x0F));
    uint8_t rm = (uint8_t)(opcode & UINT32_C(0x0F));
    uint32_t operand = 0u;
    uint32_t left = 0u;
    uint32_t flags = 0u;
    uint32_t flag_mask = 0u;
    bool writes_destination = true;
    bool supported_operation = false;
    bool is_test = false;
    bool is_arithmetic = false;
    bool condition_passed;
    gbl_shift_result shifted = { 0u, false };
    gbl_arithmetic_result arithmetic = { 0u, false, false };

    if ((opcode & UINT32_C(0x0C000000)) != 0u) {
        return false;
    }
    if (gbl_cpu_is_arm_extension(opcode)) {
        unit->kind = GBL_CPU_UNIT_LATER_ARCHITECTURE;
        return true;
    }
    if ((opcode & UINT32_C(0x01900000)) == UINT32_C(0x01000000) &&
        (immediate || (opcode & UINT32_C(0x00000090)) != UINT32_C(0x00000090))) {
        /* Unrecognized control-space encodings: A3.16 distinguishes a
         * malformed allocated decode from an unallocated decode. Exact PSR
         * and BX encodings were consumed before data-processing dispatch. */
        const uint32_t decode = opcode & UINT32_C(0x0FF000F0);
        const bool allocated = decode == UINT32_C(0x01000000) ||
            decode == UINT32_C(0x01400000) ||
            decode == UINT32_C(0x01200000) ||
            decode == UINT32_C(0x01600000) ||
            decode == UINT32_C(0x01200010) ||
            (opcode & UINT32_C(0x0FB00000)) == UINT32_C(0x03200000);
        unit->kind = allocated ? GBL_CPU_UNIT_UNPREDICTABLE
                               : GBL_CPU_UNIT_UNDEFINED;
        return true;
    }
    if (!immediate && (opcode & UINT32_C(0x00000090)) ==
                           UINT32_C(0x00000090)) {
        const uint32_t decode = opcode & UINT32_C(0x0FF000F0);
        unit->kind = decode == UINT32_C(0x01000090) ||
                     decode == UINT32_C(0x01400090)
                         ? GBL_CPU_UNIT_UNPREDICTABLE
                         : GBL_CPU_UNIT_UNDEFINED;
        return true;
    }

    switch (operation) {
    case 0u:  /* AND */
    case 1u:  /* EOR */
    case 2u:  /* SUB */
    case 3u:  /* RSB */
    case 4u:  /* ADD */
    case 5u:  /* ADC */
    case 6u:  /* SBC */
    case 7u:  /* RSC */
    case 8u:  /* TST */
    case 9u:  /* TEQ */
    case 10u: /* CMP */
    case 11u: /* CMN */
    case 12u: /* ORR */
    case 13u: /* MOV */
    case 14u: /* BIC */
    case 15u: /* MVN */
        supported_operation = true;
        break;
    default:
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }

    is_test = operation >= 8u && operation <= 11u;
    writes_destination = !is_test;
    is_arithmetic = operation == 2u || operation == 3u ||
                    operation == 4u || operation == 5u ||
                    operation == 6u || operation == 7u ||
                    operation == 10u || operation == 11u;
    if ((is_test && (!set_flags || rd != 0u)) ||
        ((operation == 13u || operation == 15u) && rn != 0u)) {
        unit->kind = is_test && !set_flags ? GBL_CPU_UNIT_UNDEFINED
                                         : GBL_CPU_UNIT_UNPREDICTABLE;
        return true;
    }
    if (!supported_operation) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }
    if (!immediate && (opcode & UINT32_C(0x00000010)) != 0u &&
        ((opcode >> 8u) & UINT32_C(0x0F)) == 15u) {
        unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
        return true;
    }
    condition_passed = gbl_cpu_condition_passed(
        (uint8_t)(opcode >> 28u), cpu->cpsr);
    if (!condition_passed) {
        unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
        return gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                 false);
    }

    /* ARM7DI Data Sheet §4.4.5: a register-controlled shift observes R15 as
     * instruction address + 12, for either source operand (Rn or Rm). */
    if (operation != 13u) {
        left = gbl_cpu_read_register(cpu, rn, unit->instruction_address,
            register_shift ? GBL_CPU_PC_READ_REGISTER_SHIFT
                           : GBL_CPU_PC_READ_NORMAL);
    }
    if (immediate) {
        const uint8_t rotate =
            (uint8_t)(((opcode >> 8u) & UINT32_C(0x0F)) * 2u);

        operand = opcode & UINT32_C(0xFF);
        if (rotate != 0u) {
            shifted = gbl_shift(GBL_SHIFT_ROR, operand, rotate,
                                (cpu->cpsr & GBL_CPU_CPSR_C) != 0u, true);
            operand = shifted.value;
            shifted.carry = (operand & GBL_CPU_CPSR_N) != 0u;
        } else {
            shifted.value = operand;
            shifted.carry = (cpu->cpsr & GBL_CPU_CPSR_C) != 0u;
        }
    } else {
        const uint8_t form = (uint8_t)(register_shift ? 1u : 0u);
        uint8_t amount;
        const gbl_shift_kind shift_kind =
            (gbl_shift_kind)((opcode >> 5u) & UINT32_C(3));

        operand = gbl_cpu_read_register(
            cpu, rm, unit->instruction_address,
            register_shift ? GBL_CPU_PC_READ_REGISTER_SHIFT
                           : GBL_CPU_PC_READ_NORMAL);
        if (register_shift) {
            const uint8_t rs = (uint8_t)((opcode >> 8u) & UINT32_C(0x0F));

            amount = (uint8_t)(gbl_cpu_read_register(
                cpu, rs, unit->instruction_address,
                GBL_CPU_PC_READ_NORMAL) & UINT32_C(0xFF));
        } else {
            amount = (uint8_t)((opcode >> 7u) & UINT32_C(0x1F));
        }
        unit->internal_cycles = gbl_cpu_arm_operand2_internal_cycles[form];
        shifted = gbl_shift(shift_kind, operand, amount,
                            (cpu->cpsr & GBL_CPU_CPSR_C) != 0u,
                            register_shift);
        operand = shifted.value;
    }

    switch (operation) {
    case 0u: /* AND */
    case 8u: /* TST */
        unit->value = left & operand;
        break;
    case 1u: /* EOR */
    case 9u: /* TEQ */
        unit->value = left ^ operand;
        break;
    case 2u: /* SUB */
    case 10u: /* CMP */
        arithmetic = gbl_sub_flags(left, operand);
        unit->value = arithmetic.value;
        break;
    case 3u: /* RSB */
        arithmetic = gbl_sub_flags(operand, left);
        unit->value = arithmetic.value;
        break;
    case 4u: /* ADD */
    case 11u: /* CMN */
        arithmetic = gbl_add_flags(left, operand);
        unit->value = arithmetic.value;
        break;
    case 5u: /* ADC */
        arithmetic = gbl_add_with_carry_flags(
            left, operand, (cpu->cpsr & GBL_CPU_CPSR_C) != 0u);
        unit->value = arithmetic.value;
        break;
    case 6u: /* SBC */
        arithmetic = gbl_sub_with_carry_flags(
            left, operand, (cpu->cpsr & GBL_CPU_CPSR_C) != 0u);
        unit->value = arithmetic.value;
        break;
    case 7u: /* RSC */
        arithmetic = gbl_sub_with_carry_flags(
            operand, left, (cpu->cpsr & GBL_CPU_CPSR_C) != 0u);
        unit->value = arithmetic.value;
        break;
    case 12u: /* ORR */
        unit->value = left | operand;
        break;
    case 13u: /* MOV */
        unit->value = operand;
        break;
    case 14u: /* BIC */
        unit->value = left & ~operand;
        break;
    case 15u: /* MVN */
        unit->value = ~operand;
        break;
    default:
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }

    if (set_flags) {
        if (is_arithmetic) {
            flags = gbl_cpu_nz_flags(unit->value);
            if (arithmetic.carry) {
                flags |= GBL_CPU_CPSR_C;
            }
            if (arithmetic.overflow) {
                flags |= GBL_CPU_CPSR_V;
            }
            flag_mask = GBL_CPU_CPSR_N | GBL_CPU_CPSR_Z |
                        GBL_CPU_CPSR_C | GBL_CPU_CPSR_V;
        } else {
            flags = gbl_cpu_nz_flags(unit->value);
            if (shifted.carry) {
                flags |= GBL_CPU_CPSR_C;
            }
            flag_mask = GBL_CPU_CPSR_N | GBL_CPU_CPSR_Z | GBL_CPU_CPSR_C;
        }
    }

    if (writes_destination && rd == (uint8_t)15u) {
        uint32_t restored_cpsr = cpu->cpsr;

        if (set_flags) {
            size_t spsr_index;

            if (!gbl_cpu_spsr_index(cpu->cpsr, &spsr_index)) {
                unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
                return true;
            }
            restored_cpsr = cpu->spsr[spsr_index];
            if (!gbl_cpu_mode_valid(restored_cpsr)) {
                unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
                return true;
            }
        }
        return gbl_cpu_schedule_pc_write(unit, unit->value, restored_cpsr,
                                         set_flags);
    }

    unit->kind = GBL_CPU_UNIT_DATA_PROCESSING;
    if ((writes_destination &&
         !gbl_cpu_add_literal_register_effect(unit, rd, cpu->cpsr,
                                              unit->value)) ||
        (set_flags &&
         !gbl_cpu_add_status_effect(unit, flag_mask, flags))) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }
    return gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address, false);
}

static bool gbl_cpu_schedule_branch(gbl_cpu_unit *unit, uint32_t target,
                                    bool thumb)
{
    unit->kind = GBL_CPU_UNIT_BRANCH;
    unit->branch_target = target;
    unit->changes_state = true;
    unit->thumb_state = thumb;
    if (!gbl_cpu_schedule_refill(unit, target, thumb)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
    }
    return true;
}

static bool gbl_cpu_schedule_pc_write(gbl_cpu_unit *unit, uint32_t value,
                                      uint32_t restored_cpsr,
                                      bool restore_status)
{
    const bool thumb = (restored_cpsr & GBL_CPU_CPSR_T) != 0u;
    uint32_t target = value;

    if (thumb) {
        target &= ~UINT32_C(1);
    } else if ((target & UINT32_C(3)) != 0u) {
        unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
        return true;
    }
    if (restore_status &&
        !gbl_cpu_add_status_effect(unit, UINT32_MAX, restored_cpsr)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }
    unit->kind = GBL_CPU_UNIT_BRANCH;
    unit->branch_target = target;
    unit->changes_state = false;
    unit->thumb_state = thumb;
    if (!gbl_cpu_schedule_refill(unit, target, thumb)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
    }
    return true;
}

static bool gbl_cpu_is_arm_psr_transfer(uint32_t opcode)
{
    return (opcode & UINT32_C(0x0FBF0FFF)) == UINT32_C(0x010F0000) ||
           (opcode & UINT32_C(0x0FB0FFF0)) == UINT32_C(0x0120F000) ||
           (opcode & UINT32_C(0x0FB0F000)) == UINT32_C(0x0320F000);
}

/* ARM ARM DDI0100I A4.1.39 defines the complete MSR operation, including the
 * UnallocMask and StateMask checks before applying the selected byte fields. */
static bool gbl_cpu_decode_arm_psr_transfer(const gbl_cpu_state *cpu,
                                           gbl_cpu_unit *unit,
                                           uint32_t next_fetch_address)
{
    const uint32_t opcode = unit->opcode;
    const bool saved = (opcode & UINT32_C(0x00400000)) != 0u;
    const bool immediate = (opcode & UINT32_C(0x02000000)) != 0u;

    if (!gbl_cpu_condition_passed((uint8_t)(opcode >> 28u), cpu->cpsr)) {
        unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
        return gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                 false);
    }

    if ((opcode & UINT32_C(0x0FBF0FFF)) == UINT32_C(0x010F0000)) {
        const uint8_t destination =
            (uint8_t)((opcode >> 12u) & UINT32_C(0x0F));
        size_t spsr_index;
        uint32_t status;

        if (destination == (uint8_t)15u) {
            unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
            return true;
        }
        if (saved) {
            if (!gbl_cpu_spsr_index(cpu->cpsr, &spsr_index)) {
                unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
                return true;
            }
            status = cpu->spsr[spsr_index];
        } else {
            status = cpu->cpsr;
        }
        unit->kind = GBL_CPU_UNIT_DATA_PROCESSING;
        if (!gbl_cpu_add_literal_register_effect(
                unit, destination, cpu->cpsr,
                status & ~GBL_CPU_PSR_UNALLOC_MASK) ||
            !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                               false)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }

    {
        const uint8_t fields = (uint8_t)((opcode >> 16u) & UINT32_C(0x0F));
        uint32_t operand;
        uint32_t byte_mask = 0u;
        uint32_t write_mask;
        uint32_t target_status;
        size_t spsr_index = 0u;
        uint8_t lane;

        if (immediate) {
            const uint32_t immediate_value = opcode & UINT32_C(0xFF);
            const uint8_t rotation =
                (uint8_t)(((opcode >> 8u) & UINT32_C(0x0F)) * 2u);

            operand = rotation == 0u
                          ? immediate_value
                          : gbl_shift(GBL_SHIFT_ROR, immediate_value,
                                      rotation, false, false)
                                .value;
        } else {
            const uint8_t source = (uint8_t)(opcode & UINT32_C(0x0F));

            operand = gbl_cpu_read_register(
                cpu, source, unit->instruction_address,
                GBL_CPU_PC_READ_NORMAL);
        }

        if ((operand & GBL_CPU_PSR_UNALLOC_MASK) != 0u) {
            unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
            return true;
        }
        for (lane = 0u; lane < 4u; ++lane) {
            if ((fields & (uint8_t)(1u << lane)) != 0u) {
                byte_mask |= UINT32_C(0xFF) << ((uint32_t)lane * 8u);
            }
        }

        if (saved) {
            if (!gbl_cpu_spsr_index(cpu->cpsr, &spsr_index)) {
                unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
                return true;
            }
            write_mask = byte_mask &
                         (GBL_CPU_CPSR_USER_MASK | GBL_CPU_CPSR_PRIV_MASK |
                          GBL_CPU_CPSR_STATE_MASK);
            target_status = cpu->spsr[spsr_index];
        } else if ((cpu->cpsr & GBL_CPU_CPSR_MODE_MASK) ==
                   UINT32_C(0x00000010)) {
            write_mask = byte_mask & GBL_CPU_CPSR_USER_MASK;
            target_status = cpu->cpsr;
        } else {
            if ((operand & GBL_CPU_CPSR_STATE_MASK) != 0u) {
                unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
                return true;
            }
            write_mask = byte_mask &
                         (GBL_CPU_CPSR_USER_MASK | GBL_CPU_CPSR_PRIV_MASK);
            target_status = cpu->cpsr;
        }

        target_status = (target_status & ~write_mask) |
                        (operand & write_mask);
        if ((write_mask & GBL_CPU_CPSR_MODE_MASK) != 0u &&
            !gbl_cpu_mode_valid(target_status)) {
            unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
            return true;
        }

        unit->kind = GBL_CPU_UNIT_DATA_PROCESSING;
        if (write_mask != 0u) {
            const bool added = saved
                                   ? gbl_cpu_add_spsr_status_effect(
                                         unit, (uint8_t)spsr_index,
                                         write_mask, operand)
                                   : gbl_cpu_add_status_effect(
                                         unit, write_mask, operand);

            if (!added) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                return true;
            }
        }
        if (!gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                               false)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }
    return true;
}

static bool gbl_cpu_schedule_exception(gbl_cpu_unit *unit,
                                      gbl_exception_kind kind)
{
    unit->kind = GBL_CPU_UNIT_EXCEPTION;
    unit->exception_kind = kind;
    unit->internal_cycles = (uint8_t)1u;
    return gbl_cpu_refresh_cycle_cost(unit);
}

static bool gbl_cpu_finalize_decoded(gbl_cpu_unit *unit, bool decoded)
{
    if (!decoded) {
        return false;
    }
    if (unit->kind == GBL_CPU_UNIT_UNDEFINED) {
        if (!gbl_cpu_schedule_exception(unit, GBL_EXCEPTION_UNDEFINED)) {
            return false;
        }
    }
    return true;
}

static uint8_t gbl_cpu_arm_multiply_algorithm_cycles(
    uint32_t multiplier, bool signed_termination)
{
    const uint32_t top24 = multiplier & UINT32_C(0xFFFFFF00);
    const uint32_t top16 = multiplier & UINT32_C(0xFFFF0000);
    const uint32_t top8 = multiplier & UINT32_C(0xFF000000);

    if (top24 == 0u ||
        (signed_termination && top24 == UINT32_C(0xFFFFFF00))) {
        return 1u;
    }
    if (top16 == 0u ||
        (signed_termination && top16 == UINT32_C(0xFFFF0000))) {
        return 2u;
    }
    if (top8 == 0u ||
        (signed_termination && top8 == UINT32_C(0xFF000000))) {
        return 3u;
    }
    return 4u;
}

static bool gbl_cpu_decode_arm_multiply(const gbl_cpu_state *cpu,
                                        gbl_cpu_unit *unit,
                                        uint32_t next_fetch_address)
{
    const uint32_t opcode = unit->opcode;
    const bool long_multiply =
        (opcode & UINT32_C(0x0F8000F0)) == UINT32_C(0x00800090);
    const bool short_multiply =
        (opcode & UINT32_C(0x0FC000F0)) == UINT32_C(0x00000090);
    const bool signed_long_multiply = long_multiply &&
        (opcode & UINT32_C(0x00400000)) != 0u;
    const bool accumulate = (opcode & UINT32_C(0x00200000)) != 0u;
    const bool set_flags = (opcode & UINT32_C(0x00100000)) != 0u;
    const uint8_t rd_hi_or_short =
        (uint8_t)((opcode >> 16u) & UINT32_C(0x0F));
    const uint8_t rd_lo_or_accumulator =
        (uint8_t)((opcode >> 12u) & UINT32_C(0x0F));
    const uint8_t rs = (uint8_t)((opcode >> 8u) & UINT32_C(0x0F));
    const uint8_t rm = (uint8_t)(opcode & UINT32_C(0x0F));
    uint32_t rm_value;
    uint32_t rs_value;
    uint32_t short_result;
    uint32_t long_result_low;
    uint32_t long_result_high;
    uint32_t flags;
    uint32_t flag_mask;
    uint64_t product;
    uint8_t algorithm_cycles;

    if (!short_multiply && !long_multiply) {
        return false;
    }
    if (!gbl_cpu_condition_passed((uint8_t)(opcode >> 28u), cpu->cpsr)) {
        unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
        return gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                 false);
    }

    if (rm == (uint8_t)15u || rs == (uint8_t)15u ||
        rd_hi_or_short == (uint8_t)15u ||
        (long_multiply &&
         (rd_lo_or_accumulator == (uint8_t)15u ||
          rd_hi_or_short == rd_lo_or_accumulator)) ||
        (!long_multiply && accumulate &&
         rd_lo_or_accumulator == (uint8_t)15u) ||
        (!long_multiply && !accumulate &&
         rd_lo_or_accumulator != 0u)) {
        unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
        return true;
    }

    /* Snapshot sources and accumulator words before destination effects.
     * DDI0100I A4.1.40 records historical UNPREDICTABLE classification for
     * MUL Rd == Rm and says relevant ARMv4/v5 implementations are believed
     * not to require the restriction. DDI0029G does not establish this exact
     * core's alias result; retaining deterministic MUL Rd == Rm behavior is
     * project policy, not an exact-core or silicon claim. */
    rm_value = gbl_cpu_read_register(cpu, rm, unit->instruction_address,
                                     GBL_CPU_PC_READ_NORMAL);
    rs_value = gbl_cpu_read_register(cpu, rs, unit->instruction_address,
                                     GBL_CPU_PC_READ_NORMAL);
    /* DDI0029G §6.6, Tables 6-5–6-8 and §6.20/Table 6-23 define m from
     * original Rs. Short MUL/MLA use the profile's signed termination choice
     * (DDI0100I leaves that choice implementation-defined); long forms use
     * their explicit signed/unsigned opcode. Only this internal work is
     * modeled here; bus wait states and prefetch are outside this profile. */
    algorithm_cycles = gbl_cpu_arm_multiply_algorithm_cycles(
        rs_value, !long_multiply || signed_long_multiply);
    unit->internal_cycles = (uint8_t)(algorithm_cycles +
        (long_multiply ? (accumulate ? 2u : 1u)
                       : (accumulate ? 1u : 0u)));
    if (long_multiply) {
        uint64_t result;
        uint64_t rm_bits = (uint64_t)rm_value;
        uint64_t rs_bits = (uint64_t)rs_value;

        if (signed_long_multiply) {
            /* Sign-extend into unsigned bit vectors, then multiply modulo
             * 2^64. This avoids implementation-defined uint32_t-to-int32_t
             * conversions while preserving the signed product's exact bits. */
            if ((rm_value & UINT32_C(0x80000000)) != 0u) {
                rm_bits |= UINT64_C(0xFFFFFFFF00000000);
            }
            if ((rs_value & UINT32_C(0x80000000)) != 0u) {
                rs_bits |= UINT64_C(0xFFFFFFFF00000000);
            }
        }
        product = rm_bits * rs_bits;
        if (accumulate) {
            const uint32_t accumulator_low = gbl_cpu_read_register(
                cpu, rd_lo_or_accumulator, unit->instruction_address,
                GBL_CPU_PC_READ_NORMAL);
            const uint32_t accumulator_high = gbl_cpu_read_register(
                cpu, rd_hi_or_short, unit->instruction_address,
                GBL_CPU_PC_READ_NORMAL);
            const uint64_t accumulator =
                ((uint64_t)accumulator_high << 32u) |
                (uint64_t)accumulator_low;

            result = accumulator + product;
        } else {
            result = product;
        }
        long_result_low = (uint32_t)result;
        long_result_high = (uint32_t)(result >> 32u);
        short_result = 0u;
        flags = (long_result_high & GBL_CPU_CPSR_N) != 0u
                    ? GBL_CPU_CPSR_N
                    : 0u;
        if (long_result_high == 0u && long_result_low == 0u) {
            flags |= GBL_CPU_CPSR_Z;
        }
        flag_mask = GBL_CPU_CPSR_N | GBL_CPU_CPSR_Z;
    } else {
        const uint32_t accumulator = accumulate
            ? gbl_cpu_read_register(cpu, rd_lo_or_accumulator,
                                    unit->instruction_address,
                                    GBL_CPU_PC_READ_NORMAL)
            : 0u;

        product = (uint64_t)rm_value * (uint64_t)rs_value;
        short_result = (uint32_t)product + accumulator;
        long_result_low = 0u;
        long_result_high = 0u;
        flags = gbl_cpu_nz_flags(short_result);
        /* N/Z are defined, V is defined to be preserved, and C is
         * architecturally unpredictable on ARMv4T. The profile chooses to
         * preserve incoming C; updating only N/Z states that policy directly. */
        flag_mask = GBL_CPU_CPSR_N | GBL_CPU_CPSR_Z;
    }

    unit->kind = GBL_CPU_UNIT_DATA_PROCESSING;
    if ((long_multiply &&
         (!gbl_cpu_add_literal_register_effect(
              unit, rd_lo_or_accumulator, cpu->cpsr, long_result_low) ||
          !gbl_cpu_add_literal_register_effect(
              unit, rd_hi_or_short, cpu->cpsr, long_result_high))) ||
        (!long_multiply &&
         !gbl_cpu_add_literal_register_effect(
             unit, rd_hi_or_short, cpu->cpsr, short_result)) ||
        (set_flags &&
         !gbl_cpu_add_status_effect(unit, flag_mask, flags))) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }
    return gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address, false);
}

static bool gbl_cpu_decode_arm_swap(const gbl_cpu_state *cpu,
                                    gbl_cpu_unit *unit,
                                    uint32_t next_fetch_address)
{
    const uint32_t opcode = unit->opcode;
    const bool byte = (opcode & UINT32_C(0x00400000)) != 0u;
    const uint8_t base_register =
        (uint8_t)((opcode >> 16u) & UINT32_C(0x0F));
    const uint8_t destination =
        (uint8_t)((opcode >> 12u) & UINT32_C(0x0F));
    const uint8_t source = (uint8_t)(opcode & UINT32_C(0x0F));
    uint32_t address;
    uint32_t source_value;
    uint8_t result_index;
    uint8_t width;

    if ((opcode & UINT32_C(0x0FB00FF0)) != UINT32_C(0x01000090)) {
        return false;
    }
    if (!gbl_cpu_condition_passed((uint8_t)(opcode >> 28u), cpu->cpsr)) {
        unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
        if (!gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                               false)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }
    if (base_register == (uint8_t)15u ||
        destination == (uint8_t)15u || source == (uint8_t)15u) {
        unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
        return true;
    }

    width = byte ? 1u : (uint8_t)GBL_CPU_WORD_WIDTH;
    address = gbl_cpu_read_register(cpu, base_register,
                                    unit->instruction_address,
                                    GBL_CPU_PC_READ_NORMAL);
    source_value = gbl_cpu_read_register(cpu, source,
                                         unit->instruction_address,
                                         GBL_CPU_PC_READ_NORMAL);
    if (!gbl_cpu_data_span_valid(address, width)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }
    unit->kind = GBL_CPU_UNIT_TRANSFER;
    if (!gbl_cpu_add_data_read_slot(
            unit, byte ? address : address & ~UINT32_C(3), width,
            byte ? 0u : (uint8_t)(address & UINT32_C(3)), !byte,
            &result_index) ||
        !gbl_cpu_add_data_write_slot(
            unit, byte ? address : address & ~UINT32_C(3), width,
            source_value) ||
        !gbl_cpu_add_result_register_effect(unit, destination, cpu->cpsr,
                                            result_index) ||
        !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address, false)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
    }
    return true;
}

static bool gbl_cpu_decode_arm_single_transfer(const gbl_cpu_state *cpu,
                                               gbl_cpu_unit *unit,
                                               uint32_t next_fetch_address)
{
    const uint32_t opcode = unit->opcode;
    const bool register_offset = (opcode & UINT32_C(0x02000000)) != 0u;
    const bool preindexed = (opcode & UINT32_C(0x01000000)) != 0u;
    const bool add_offset = (opcode & UINT32_C(0x00800000)) != 0u;
    const bool byte = (opcode & UINT32_C(0x00400000)) != 0u;
    const bool writeback_bit = (opcode & UINT32_C(0x00200000)) != 0u;
    const bool load = (opcode & UINT32_C(0x00100000)) != 0u;
    const uint8_t base_register =
        (uint8_t)((opcode >> 16u) & UINT32_C(0x0F));
    const uint8_t data_register =
        (uint8_t)((opcode >> 12u) & UINT32_C(0x0F));
    const uint8_t width = byte ? 1u : (uint8_t)GBL_CPU_WORD_WIDTH;
    const bool load_pc = load && !byte && data_register == (uint8_t)15u;
    /* Post-indexed forms always update Rn. W distinguishes the T encoding,
     * whose forced-User bus access has no extra effect under this flat bus. */
    const bool writeback = !preindexed || writeback_bit;
    uint32_t base;
    uint32_t offset;
    uint32_t address;
    uint32_t updated_base;
    uint32_t store_value = 0u;
    uint8_t pc_result_index = UINT8_MAX;

    if ((opcode & UINT32_C(0x0C000000)) != UINT32_C(0x04000000)) {
        return false;
    }
    if (!gbl_cpu_condition_passed((uint8_t)(opcode >> 28u), cpu->cpsr)) {
        unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
        if (!gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                               false)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }

    /* DDI0100I A4.1.99/A4.1.100: STR/STRB writeback with Rd == Rn is
     * unpredictable, just as the load writeback alias is. */
    if ((register_offset && (opcode & UINT32_C(0x00000010)) != 0u) ||
        (base_register == (uint8_t)15u &&
         (!preindexed || writeback)) ||
        (register_offset &&
         ((opcode & UINT32_C(0x0000000F)) == UINT32_C(15) ||
          ((uint8_t)(opcode & UINT32_C(0x0000000F)) == base_register &&
           writeback))) ||
        (writeback && data_register == base_register) ||
        (load_pc && !preindexed && writeback_bit) ||
        (byte && data_register == (uint8_t)15u)) {
        unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
        return true;
    }
    base = gbl_cpu_read_register(cpu, base_register,
                                 unit->instruction_address,
                                 GBL_CPU_PC_READ_NORMAL);
    if (register_offset) {
        const uint8_t source_register =
            (uint8_t)(opcode & UINT32_C(0x0000000F));
        const uint8_t shift_amount =
            (uint8_t)((opcode >> 7u) & UINT32_C(0x1F));
        const gbl_shift_kind shift_kind =
            (gbl_shift_kind)((opcode >> 5u) & UINT32_C(0x03));
        const uint32_t source_value = gbl_cpu_read_register(
            cpu, source_register, unit->instruction_address,
            GBL_CPU_PC_READ_NORMAL);
        const gbl_shift_result shifted = gbl_shift(
            shift_kind, source_value, shift_amount,
            (cpu->cpsr & GBL_CPU_CPSR_C) != 0u, false);

        offset = shifted.value;
    } else {
        offset = opcode & UINT32_C(0x00000FFF);
    }
    updated_base = add_offset ? base + offset : base - offset;
    address = preindexed ? updated_base : base;
    if (load_pc && (address & UINT32_C(3)) != 0u) {
        unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
        return true;
    }
    if (!load) {
        store_value = gbl_cpu_read_register(
            cpu, data_register, unit->instruction_address,
            GBL_CPU_PC_READ_STORE_SOURCE);
    }
    if (!gbl_cpu_data_span_valid(
            width == (uint8_t)GBL_CPU_WORD_WIDTH
                ? address & ~UINT32_C(3)
                : address,
            width)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }
    if (load_pc) {
        if (!gbl_cpu_add_data_read_slot(
                unit, address & ~UINT32_C(3), width,
                (uint8_t)(address & UINT32_C(3)), true,
                &pc_result_index)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            return true;
        }
    } else if (!gbl_cpu_prepare_data_transfer(
                   unit, address, width, load, data_register, store_value,
                   load && !byte, cpu->cpsr)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }
    if (writeback &&
        !gbl_cpu_add_literal_register_effect(
            unit, base_register, cpu->cpsr, updated_base)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }
    if ((load_pc &&
         !gbl_cpu_schedule_result_refill(unit, pc_result_index, false)) ||
        (!load_pc &&
         !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                            false))) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
    }
    return true;
}

static bool gbl_cpu_decode_arm_subword_transfer(
    const gbl_cpu_state *cpu, gbl_cpu_unit *unit,
    uint32_t next_fetch_address)
{
    const uint32_t opcode = unit->opcode;
    const bool sign = (opcode & UINT32_C(0x00000040)) != 0u;
    const bool halfword = (opcode & UINT32_C(0x00000020)) != 0u;
    const bool register_offset = (opcode & UINT32_C(0x00400000)) == 0u;
    const bool preindexed = (opcode & UINT32_C(0x01000000)) != 0u;
    const bool add_offset = (opcode & UINT32_C(0x00800000)) != 0u;
    const bool writeback_bit = (opcode & UINT32_C(0x00200000)) != 0u;
    const bool load = (opcode & UINT32_C(0x00100000)) != 0u;
    const bool writeback = !preindexed || writeback_bit;
    const uint8_t base_register =
        (uint8_t)((opcode >> 16u) & UINT32_C(0x0F));
    const uint8_t data_register =
        (uint8_t)((opcode >> 12u) & UINT32_C(0x0F));
    const uint8_t offset_register = (uint8_t)(opcode & UINT32_C(0x0F));
    uint32_t base;
    uint32_t offset;
    uint32_t address;
    uint32_t updated_base;
    uint32_t source_value = 0u;
    uint8_t result_index = UINT8_MAX;
    uint8_t width;
    uint32_t bus_address;
    bool rotate_halfword_read = false;
    bool sign_extend_byte_read = false;
    bool sign_extend_halfword_read = false;

    if ((opcode & UINT32_C(0x0E000090)) != UINT32_C(0x00000090) ||
        (!sign && !halfword)) {
        return false;
    }
    if (!gbl_cpu_condition_passed((uint8_t)(opcode >> 28u), cpu->cpsr)) {
        unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
        if (!gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                               false)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }

    /* DDI0100I A5.3.1 assigns S=1,L=0 to the later LDRD/STRD
     * extension space; ARM7TDMI DDI0029G does not implement those forms. */
    if (sign && !load) {
        unit->kind = GBL_CPU_UNIT_LATER_ARCHITECTURE;
        return true;
    }
    /* Register-offset mode reserves bits[11:8], and Mode 3 requires W=0
     * for post-index addressing. Treat malformed/unpredictable operands as
     * deterministic no-effect stops before creating bus or register slots. */
    if ((register_offset &&
         (opcode & UINT32_C(0x00000F00)) != 0u) ||
        (!preindexed && writeback_bit) || data_register == (uint8_t)15u ||
        (base_register == (uint8_t)15u &&
         (!preindexed || writeback)) ||
        (register_offset && offset_register == (uint8_t)15u) ||
        (writeback && data_register == base_register) ||
        (register_offset && writeback &&
         offset_register == base_register)) {
        unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
        return true;
    }

    base = gbl_cpu_read_register(cpu, base_register,
                                 unit->instruction_address,
                                 GBL_CPU_PC_READ_NORMAL);
    if (register_offset) {
        offset = gbl_cpu_read_register(cpu, offset_register,
                                       unit->instruction_address,
                                       GBL_CPU_PC_READ_NORMAL);
    } else {
        offset = (((opcode >> 4u) & UINT32_C(0xF0)) |
                  (opcode & UINT32_C(0x0F)));
    }
    updated_base = add_offset ? base + offset : base - offset;
    address = preindexed ? updated_base : base;

    if (!load) {
        source_value = gbl_cpu_read_register(
            cpu, data_register, unit->instruction_address,
            GBL_CPU_PC_READ_STORE_SOURCE);
        width = (uint8_t)GBL_CPU_HALF_WIDTH;
        bus_address = address & ~UINT32_C(1);
    } else if (sign && !halfword) {
        width = 1u;
        bus_address = address;
        sign_extend_byte_read = true;
    } else if (sign && halfword && (address & UINT32_C(1)) != 0u) {
        /* GBATEK 3.06, ARM CPU Memory Alignments, ARM7/GBA row: odd
         * LDRSH is the signed-byte operation at the original address. */
        width = 1u;
        bus_address = address;
        sign_extend_byte_read = true;
    } else {
        width = (uint8_t)GBL_CPU_HALF_WIDTH;
        bus_address = address & ~UINT32_C(1);
        if (!sign && (address & UINT32_C(1)) != 0u) {
            /* GBATEK 3.06 reports the ARM7/GBA odd LDRH result as the
             * aligned halfword read rotated right by eight in a word. */
            rotate_halfword_read = true;
        } else if (sign) {
            sign_extend_halfword_read = true;
        }
    }
    if (!gbl_cpu_data_span_valid(bus_address, width)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }

    unit->kind = GBL_CPU_UNIT_TRANSFER;
    if (load) {
        if (!gbl_cpu_add_subword_read_slot(
                unit, bus_address, width, (uint8_t)(address & UINT32_C(1)),
                rotate_halfword_read, sign_extend_byte_read,
                sign_extend_halfword_read, &result_index) ||
            !gbl_cpu_add_result_register_effect(
                unit, data_register, cpu->cpsr, result_index)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            return true;
        }
    } else if (!gbl_cpu_add_data_write_slot(
                   unit, bus_address, width,
                   source_value & UINT32_C(0x0000FFFF))) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }
    if (writeback &&
        !gbl_cpu_add_literal_register_effect(
            unit, base_register, cpu->cpsr, updated_base)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }
    if (!gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address, false)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
    }
    return true;
}

/* Thumb formats 1, 2 and 4. DDI0100I A7 specifies their flag masks;
 * DDI0029G §6.5/6.6 supplies register-shift and multiply internal work.
 * All source values are captured before effects enter the canonical unit. */
static bool gbl_cpu_decode_thumb_alu(const gbl_cpu_state *cpu,
                                     gbl_cpu_unit *unit,
                                     uint32_t next_fetch_address)
{
    const uint16_t opcode = (uint16_t)unit->opcode;
    const uint8_t rd = (uint8_t)(opcode & 7u);
    const uint8_t rs = (uint8_t)((opcode >> 3u) & 7u);
    uint32_t left = cpu->r0_7[rd];
    const uint32_t right = cpu->r0_7[rs];
    uint32_t mask = GBL_CPU_CPSR_N | GBL_CPU_CPSR_Z;
    uint32_t flags;
    bool write = true;
    bool arithmetic_flags = false;
    gbl_arithmetic_result arithmetic = { 0u, false, false };
    gbl_shift_result shifted = { 0u, false };

    if ((opcode & UINT16_C(0xF800)) == UINT16_C(0x1800)) {
        const bool immediate = (opcode & UINT16_C(0x0400)) != 0u;
        const uint8_t operand = (uint8_t)((opcode >> 6u) & 7u);
        const uint32_t value = immediate ? (uint32_t)operand
                                         : cpu->r0_7[operand];

        left = right;
        arithmetic = (opcode & UINT16_C(0x0200)) != 0u
                         ? gbl_sub_flags(left, value)
                         : gbl_add_flags(left, value);
        arithmetic_flags = true;
    } else if ((opcode & UINT16_C(0xE000)) == 0u) {
        shifted = gbl_shift((gbl_shift_kind)((opcode >> 11u) & 3u),
                            right, (uint8_t)((opcode >> 6u) & 31u),
                            (cpu->cpsr & GBL_CPU_CPSR_C) != 0u, false);
        unit->value = shifted.value;
        mask |= GBL_CPU_CPSR_C;
    } else {
        const uint8_t operation = (uint8_t)((opcode >> 6u) & 15u);

        switch (operation) {
        case 0u: unit->value = left & right; break; /* AND */
        case 1u: unit->value = left ^ right; break; /* EOR */
        case 2u: /* LSL */
        case 3u: /* LSR */
        case 4u: /* ASR */
        case 7u: /* ROR */
            shifted = gbl_shift(
                operation == 7u ? GBL_SHIFT_ROR
                                 : (gbl_shift_kind)(operation - 2u),
                left, (uint8_t)(right & UINT32_C(0xFF)),
                (cpu->cpsr & GBL_CPU_CPSR_C) != 0u, true);
            unit->value = shifted.value;
            mask |= GBL_CPU_CPSR_C;
            unit->internal_cycles = 1u;
            break;
        case 5u: /* ADC */
            arithmetic = gbl_add_with_carry_flags(
                left, right, (cpu->cpsr & GBL_CPU_CPSR_C) != 0u);
            arithmetic_flags = true;
            break;
        case 6u: /* SBC */
            arithmetic = gbl_sub_with_carry_flags(
                left, right, (cpu->cpsr & GBL_CPU_CPSR_C) != 0u);
            arithmetic_flags = true;
            break;
        case 8u: unit->value = left & right; write = false; break; /* TST */
        case 9u: /* NEG */
            arithmetic = gbl_sub_flags(0u, right);
            arithmetic_flags = true;
            break;
        case 10u: /* CMP */
            arithmetic = gbl_sub_flags(left, right);
            arithmetic_flags = true;
            write = false;
            break;
        case 11u: /* CMN */
            arithmetic = gbl_add_flags(left, right);
            arithmetic_flags = true;
            write = false;
            break;
        case 12u: unit->value = left | right; break; /* ORR */
        case 13u: /* MUL: DDI0100I A7.1.45 uses original Rd for termination. */
            if (rd == rs) { /* Identical operands are unpredictable before v6. */
                unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
                return true;
            }
            unit->value = left * right;
            /* Signed termination and preserved unpredictable C follow the
             * existing short-multiply project policy. */
            unit->internal_cycles =
                gbl_cpu_arm_multiply_algorithm_cycles(left, true);
            break;
        case 14u: unit->value = left & ~right; break; /* BIC */
        case 15u: unit->value = ~right; break; /* MVN */
        default: return false;
        }
    }
    if (arithmetic_flags) {
        unit->value = arithmetic.value;
        mask |= GBL_CPU_CPSR_C | GBL_CPU_CPSR_V;
    }
    flags = gbl_cpu_nz_flags(unit->value);
    if (arithmetic_flags ? arithmetic.carry : shifted.carry) {
        flags |= GBL_CPU_CPSR_C;
    }
    if (arithmetic_flags && arithmetic.overflow) {
        flags |= GBL_CPU_CPSR_V;
    }
    unit->kind = GBL_CPU_UNIT_DATA_PROCESSING;
    return (!write || gbl_cpu_add_literal_register_effect(
                          unit, rd, cpu->cpsr, unit->value)) &&
           gbl_cpu_add_status_effect(unit, mask, flags) &&
           gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address, true);
}

/* DDI0100I A6.6 and A7.1.27/.49/.50/.57 define two distinct Thumb transfer
 * formats. Empty lists are UNPREDICTABLE. LDMIA suppresses writeback when Rn
 * is loaded, so the actual memory result wins; STMIA only defines an in-list
 * base when it is the lowest listed register. Keep these rules separate from
 * ARM block transfers. */
static bool gbl_cpu_prepare_thumb_multiple_transfer(
    const gbl_cpu_state *cpu, gbl_cpu_unit *unit,
    uint32_t next_fetch_address, uint8_t base_register,
    uint8_t register_list, bool load, bool stack_mode, bool extra_register)
{
    uint8_t transfer_count = 0u;
    uint8_t first_register = UINT8_MAX;
    uint8_t register_index;
    uint8_t pc_result_index = UINT8_MAX;
    bool base_in_list;
    uint32_t base;
    uint32_t address;
    uint32_t updated_base;
    uint32_t span;

    base_in_list = !stack_mode &&
        (register_list & (uint8_t)(UINT8_C(1) << base_register)) != 0u;
    for (register_index = 0u; register_index < 8u; ++register_index) {
        if ((register_list & (uint8_t)(UINT8_C(1) << register_index)) != 0u) {
            if (first_register == UINT8_MAX) {
                first_register = register_index;
            }
            transfer_count++;
        }
    }
    if (extra_register) {
        transfer_count++;
        if (first_register == UINT8_MAX) {
            first_register = load ? (uint8_t)15u : (uint8_t)14u;
        }
    }
    if (transfer_count == 0u) {
        /* DDI0100I A7.1.27/.49/.50/.57 specifies non-empty lists. */
        unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
        return true;
    }
    if (!stack_mode && !load && base_in_list &&
        base_register != first_register) {
        /* DDI0100I A7.1.57 makes only the stored base value unpredictable;
         * Gamebloke's deterministic policy stops this whole unit pre-effect. */
        unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
        return true;
    }

    base = gbl_cpu_read_register(cpu, base_register,
                                 unit->instruction_address,
                                 GBL_CPU_PC_READ_NORMAL);
    span = (uint32_t)transfer_count * UINT32_C(4);
    address = stack_mode && !load ? base - span : base;
    updated_base = stack_mode && !load ? base - span : base + span;
    unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
    unit->multiple_transfer = true;

    for (register_index = 0u; register_index < 8u; ++register_index) {
        const uint8_t register_bit =
            (uint8_t)(UINT8_C(1) << register_index);
        const uint32_t bus_address = address & ~UINT32_C(3);

        if ((register_list & register_bit) != 0u) {
            if (!gbl_cpu_data_span_valid(
                    bus_address, (uint8_t)GBL_CPU_WORD_WIDTH)) {
                return false;
            }
            if (load) {
                uint8_t result_index;

                if (!gbl_cpu_add_data_read_slot(
                        unit, bus_address, (uint8_t)GBL_CPU_WORD_WIDTH, 0u,
                        false, &result_index) ||
                    !gbl_cpu_add_result_register_effect(
                        unit, register_index, cpu->cpsr, result_index)) {
                    return false;
                }
            } else if (!gbl_cpu_add_data_write_slot(
                           unit, bus_address, (uint8_t)GBL_CPU_WORD_WIDTH,
                           gbl_cpu_read_register_in_bank(
                               cpu, register_index, cpu->cpsr,
                               unit->instruction_address,
                               GBL_CPU_PC_READ_NORMAL))) {
                return false;
            }
            address += UINT32_C(4);
        }
    }
    if (extra_register) {
        const uint8_t extra_index = load ? (uint8_t)15u : (uint8_t)14u;
        const uint32_t bus_address = address & ~UINT32_C(3);

        if (!gbl_cpu_data_span_valid(
                bus_address, (uint8_t)GBL_CPU_WORD_WIDTH)) {
            return false;
        }
        if (load) {
            if (!gbl_cpu_add_data_read_slot(
                    unit, bus_address, (uint8_t)GBL_CPU_WORD_WIDTH, 0u,
                    false, &pc_result_index)) {
                return false;
            }
        } else if (!gbl_cpu_add_data_write_slot(
                       unit, bus_address, (uint8_t)GBL_CPU_WORD_WIDTH,
                       gbl_cpu_read_register_in_bank(
                           cpu, extra_index, cpu->cpsr,
                           unit->instruction_address,
                           GBL_CPU_PC_READ_NORMAL))) {
            return false;
        }
    }

    for (register_index = 0u; register_index < unit->data_slot_count;
         ++register_index) {
        unit->data_slots[register_index].access_class =
            register_index == 0u ? GBL_BUS_CLASS_NONSEQUENTIAL
                                 : GBL_BUS_CLASS_SEQUENTIAL;
    }
    unit->post_data_internal_cycles = load ? (uint8_t)1u : 0u;
    unit->post_data_pipeline_cycles =
        load && pc_result_index != UINT8_MAX ? (uint8_t)1u : 0u;

    if ((stack_mode || !load || !base_in_list) &&
        !gbl_cpu_add_literal_register_effect(
            unit, base_register, cpu->cpsr, updated_base)) {
        return false;
    }
    if ((load && pc_result_index != UINT8_MAX &&
         !gbl_cpu_schedule_result_refill(unit, pc_result_index, true)) ||
        (!(load && pc_result_index != UINT8_MAX) &&
         !gbl_cpu_schedule_sequential_fetch(
             unit, next_fetch_address, true))) {
        return false;
    }
    if (!load) {
        /* The transfer stores precede the following fetch in this model. */
        unit->fetch_class[0] = GBL_BUS_CLASS_NONSEQUENTIAL;
    }
    return true;
}

/* Closed-registry lookup: returns the mask bit for a service number, or 0 when
 * the service is not registered. The registry is the only source of service
 * numbers; an unknown SWI never maps to a bit. `irq` and `register` rows carry
 * GBL_HLE_NO_SWI and are skipped by SWI lookup. */
static uint32_t gbl_cpu_hle_service_mask(uint32_t service)
{
    uint32_t mask = 0u;

#define GBL_HLE_SERVICE_LOOKUP(name, kind, swi, service_mask, planner) \
    if ((uint32_t)(swi) != GBL_HLE_NO_SWI &&                           \
        service == (uint32_t)(swi)) {                                  \
        mask = (uint32_t)(service_mask);                               \
    }
    GBL_HLE_SERVICE_TABLE(GBL_HLE_SERVICE_LOOKUP)
#undef GBL_HLE_SERVICE_LOOKUP
    return mask;
}

/* The planner tag for a registered service. Only a registered SWI resolves;
 * every other service, including `irq` and `register` rows that carry
 * GBL_HLE_NO_SWI, reports `none`. */
static gbl_hle_planner gbl_cpu_hle_service_planner(uint32_t service)
{
    gbl_hle_planner planner = GBL_HLE_PLANNER_NONE;

#define GBL_HLE_PLANNER_LOOKUP(name, kind, swi, service_mask, tag) \
    if ((uint32_t)(swi) != GBL_HLE_NO_SWI &&                       \
        service == (uint32_t)(swi)) {                              \
        planner = GBL_HLE_PLANNER_##tag;                           \
    }
    GBL_HLE_SERVICE_TABLE(GBL_HLE_PLANNER_LOOKUP)
#undef GBL_HLE_PLANNER_LOOKUP
    return planner;
}

/* Plan the CpuSet transfer from the current registers. The guard and cycle
 * policy are decided here, before any memory effect; effects are scheduled on
 * the unit and committed by the normal effect path. Returns false only on an
 * internal capacity failure (mapped to an unsupported unit by the caller). */
static bool gbl_cpu_hle_plan_cpuset(gbl_machine *machine,
                                    gbl_cpu_unit *unit)
{
    const gbl_cpu_state *cpu = &machine->cpu;
    gbl_hle_plan *plan = &unit->hle_plan;
    plan->planner = GBL_HLE_PLANNER_CPUSET;
    const uint32_t source = gbl_cpu_read_register(
        cpu, (uint8_t)0u, unit->instruction_address,
        GBL_CPU_PC_READ_NORMAL);
    const uint32_t destination = gbl_cpu_read_register(
        cpu, (uint8_t)1u, unit->instruction_address,
        GBL_CPU_PC_READ_NORMAL);
    const uint32_t control = gbl_cpu_read_register(
        cpu, (uint8_t)2u, unit->instruction_address,
        GBL_CPU_PC_READ_NORMAL);
    const uint32_t count = control & GBL_HLE_CPUSET_COUNT_MASK;
    const bool fill = (control & GBL_HLE_CPUSET_FILL_BIT) != 0u;
    const bool width32 = (control & GBL_HLE_CPUSET_WIDTH32_BIT) != 0u;
    const uint8_t unit_width =
        width32 ? (uint8_t)GBL_CPU_WORD_WIDTH
                : (uint8_t)GBL_CPU_HALF_WIDTH;

    plan->source_address = source;
    plan->destination_address = destination;
    plan->count = count;
    plan->unit_width = unit_width;
    plan->fill = fill;

    /* Count 0 is a continuing no-op: no transfer, Z set, dispatch charged.
     * It is not a terminal stop and not a write. */
    if (count == 0u) {
        unit->hle_internal_cycles = GBL_HLE_DISPATCH_CYCLES;
        return gbl_cpu_add_status_effect(unit, GBL_CPU_CPSR_Z,
                                         GBL_CPU_CPSR_Z);
    }

    /* Guard before any write: the source range is the fixed unit for a fill
     * and count units for a copy. Refuse when either the start or the
     * unsigned-wrapped end lies in the BIOS/unused region. */
    {
        const uint32_t source_span =
            fill ? (uint32_t)unit_width : count * (uint32_t)unit_width;
        const uint32_t source_end = source + source_span;

        if (source < GBL_HLE_CPUSET_GUARD_BASE ||
            source_end < GBL_HLE_CPUSET_GUARD_BASE) {
            unit->kind = GBL_CPU_UNIT_HLE_STOP;
            unit->hle_stop_reason = GBL_CPU_STOP_HLE_CPUSET_GUARD;
            return gbl_cpu_add_status_effect(unit, GBL_CPU_CPSR_Z,
                                             GBL_CPU_CPSR_Z);
        }
    }

    unit->hle_internal_cycles =
        GBL_HLE_DISPATCH_CYCLES +
        (uint64_t)count * (width32 ? GBL_HLE_CYCLES_PER_WORD
                                   : GBL_HLE_CYCLES_PER_HALFWORD);

    /* Successful transfer effects: r3 = 0x170; r2 and caller flags are
     * preserved (no effect emitted). 32-bit transfers advance r0/r1 past the
     * written region (32-bit fill advances r0 by 4); 16-bit transfers leave
     * them unchanged. The 16-bit fill / 32-bit copy paths were not measured
     * by the hardware audit, so the addressing-mode rule is project-selected. */
    if (!gbl_cpu_add_literal_register_effect(unit, (uint8_t)3u, cpu->cpsr,
                                             GBL_HLE_CPUSET_R3_RESULT)) {
        return false;
    }
    if (width32) {
        const uint32_t source_advance =
            fill ? UINT32_C(4) : count * UINT32_C(4);
        const uint32_t destination_advance = count * UINT32_C(4);

        if (!gbl_cpu_add_literal_register_effect(
                unit, (uint8_t)0u, cpu->cpsr, source + source_advance) ||
            !gbl_cpu_add_literal_register_effect(
                unit, (uint8_t)1u, cpu->cpsr,
                destination + destination_advance)) {
            return false;
        }
    }
    return true;
}

/* Plan the CpuFastSet transfer from the current registers. The decode is
 * deliberately unlike CpuSet: always 32-bit, a 21-bit word count, bit 24 fill,
 * no bit-26 datasize bit, and the count rounds up to a multiple of eight words.
 * The guard and cycle policy are decided here, before any memory effect.
 * Returns false only on an internal capacity failure. */
static bool gbl_cpu_hle_plan_cpufastset(gbl_machine *machine,
                                        gbl_cpu_unit *unit)
{
    const gbl_cpu_state *cpu = &machine->cpu;
    gbl_hle_plan *plan = &unit->hle_plan;
    plan->planner = GBL_HLE_PLANNER_CPUFASTSET;
    const uint32_t source = gbl_cpu_read_register(
        cpu, (uint8_t)0u, unit->instruction_address,
        GBL_CPU_PC_READ_NORMAL);
    const uint32_t destination = gbl_cpu_read_register(
        cpu, (uint8_t)1u, unit->instruction_address,
        GBL_CPU_PC_READ_NORMAL);
    const uint32_t control = gbl_cpu_read_register(
        cpu, (uint8_t)2u, unit->instruction_address,
        GBL_CPU_PC_READ_NORMAL);
    const uint32_t count = control & GBL_HLE_CPUFASTSET_COUNT_MASK;
    const bool fill = (control & GBL_HLE_CPUFASTSET_FILL_BIT) != 0u;
    const uint32_t rounded = (count + UINT32_C(7)) & ~UINT32_C(7);
    const uint32_t source_span =
        fill ? UINT32_C(4) : rounded * UINT32_C(4);
    const uint32_t source_end = source + source_span;

    plan->source_address = source;
    plan->destination_address = destination;
    plan->count = rounded;
    plan->unit_width = (uint8_t)GBL_CPU_WORD_WIDTH;
    plan->fill = fill;

    /* Count 0 aborts, and a source start or rounded 32-bit-wrapped end in the
     * BIOS/unused region is refused. Both are a named terminal stop that sets
     * Z and writes nothing; no cycles are charged. */
    if (count == 0u || source < GBL_HLE_CPUFASTSET_GUARD_BASE ||
        source_end < GBL_HLE_CPUFASTSET_GUARD_BASE) {
        unit->kind = GBL_CPU_UNIT_HLE_STOP;
        unit->hle_stop_reason = GBL_CPU_STOP_HLE_CPUFASTSET_GUARD;
        return gbl_cpu_add_status_effect(unit, GBL_CPU_CPSR_Z,
                                         GBL_CPU_CPSR_Z);
    }

    unit->hle_internal_cycles =
        GBL_HLE_DISPATCH_CYCLES +
        (uint64_t)rounded * GBL_HLE_CYCLES_PER_WORD;

    /* Register policy: r0/r1 advance to the rounded end (fill advances r0 by
     * the single fixed word), r2 is preserved, and r3 is unspecified (emit no
     * effect). Caller flags are preserved. */
    {
        const uint32_t source_advance =
            fill ? UINT32_C(4) : rounded * UINT32_C(4);
        const uint32_t destination_advance = rounded * UINT32_C(4);

        if (!gbl_cpu_add_literal_register_effect(
                unit, (uint8_t)0u, cpu->cpsr, source + source_advance) ||
            !gbl_cpu_add_literal_register_effect(
                unit, (uint8_t)1u, cpu->cpsr,
                destination + destination_advance)) {
            return false;
        }
    }
    return true;
}

/* Plan the Halt service: tag the unit, charge the fixed dispatch, and let the
 * normal sequential fetch retire the SWI. It reads no guest registers and
 * schedules no memory or register effects; the power-state transition happens
 * at commit time in gbl_cpu_hle_swi_execute_halt. */
/* Integer floor square root (bit-by-bit), used by the Sqrt service. */
static uint32_t gbl_hle_floor_sqrt(uint32_t value)
{
    uint32_t root = 0u;
    uint32_t bit = UINT32_C(1) << 30;

    while (bit > value) {
        bit >>= 2;
    }
    while (bit != 0u) {
        if (value >= root + bit) {
            value -= root + bit;
            root = (root >> 1) + bit;
        } else {
            root >>= 1;
        }
        bit >>= 2;
    }
    return root;
}

/* Plan Div (SWI 0x06). Inputs are signed; quotient truncates toward zero,
 * the remainder sign follows the numerator, and r3 receives abs(quotient).
 * r2 and caller flags are preserved. A zero divisor has no documented result
 * (the hardware hangs for |numerator| >= 2), so it takes a named terminal
 * stop instead of inventing a value. */
static bool gbl_cpu_hle_plan_div(gbl_machine *machine, gbl_cpu_unit *unit)
{
    const gbl_cpu_state *cpu = &machine->cpu;
    gbl_hle_plan *plan = &unit->hle_plan;
    const int32_t numerator = (int32_t)gbl_cpu_read_register(
        cpu, (uint8_t)0u, unit->instruction_address,
        GBL_CPU_PC_READ_NORMAL);
    const int32_t denominator = (int32_t)gbl_cpu_read_register(
        cpu, (uint8_t)1u, unit->instruction_address,
        GBL_CPU_PC_READ_NORMAL);
    int32_t quotient;
    int32_t remainder;
    uint32_t magnitude;

    plan->planner = GBL_HLE_PLANNER_DIV;
    unit->hle_internal_cycles = GBL_HLE_DIV_CYCLES;
    if (denominator == 0) {
        unit->kind = GBL_CPU_UNIT_HLE_STOP;
        unit->hle_stop_reason = GBL_CPU_STOP_HLE_DIV_ZERO;
        return gbl_cpu_add_status_effect(unit, GBL_CPU_CPSR_Z,
                                         GBL_CPU_CPSR_Z);
    }
    if (numerator == INT32_MIN && denominator == -1) {
        /* The true quotient +2^31 is unrepresentable; the documented
         * hardware result is 0x80000000 with remainder 0. */
        quotient = INT32_MIN;
        remainder = 0;
    } else {
        quotient = numerator / denominator;
        remainder = numerator % denominator;
    }
    magnitude = quotient < 0 ? (uint32_t)(-(int64_t)quotient)
                             : (uint32_t)quotient;
    return gbl_cpu_add_literal_register_effect(unit, (uint8_t)0u, cpu->cpsr,
                                               (uint32_t)quotient) &&
           gbl_cpu_add_literal_register_effect(unit, (uint8_t)1u, cpu->cpsr,
                                               (uint32_t)remainder) &&
           gbl_cpu_add_literal_register_effect(unit, (uint8_t)3u, cpu->cpsr,
                                               magnitude);
}

/* Plan Sqrt (SWI 0x08). Unsigned input; r0 receives floor(sqrt(r0)), and the
 * observed caller-visible copies in r1 and r3 are recorded. r2 and caller
 * flags are preserved. */
static bool gbl_cpu_hle_plan_sqrt(gbl_machine *machine, gbl_cpu_unit *unit)
{
    const gbl_cpu_state *cpu = &machine->cpu;
    gbl_hle_plan *plan = &unit->hle_plan;
    const uint32_t value = gbl_cpu_read_register(
        cpu, (uint8_t)0u, unit->instruction_address,
        GBL_CPU_PC_READ_NORMAL);
    const uint32_t root = gbl_hle_floor_sqrt(value);

    plan->planner = GBL_HLE_PLANNER_SQRT;
    unit->hle_internal_cycles = GBL_HLE_SQRT_CYCLES;
    return gbl_cpu_add_literal_register_effect(unit, (uint8_t)0u, cpu->cpsr,
                                               root) &&
           gbl_cpu_add_literal_register_effect(unit, (uint8_t)1u, cpu->cpsr,
                                               root) &&
           gbl_cpu_add_literal_register_effect(unit, (uint8_t)3u, cpu->cpsr,
                                               root);
}

/* LZ77 header: byte 0 is the type nibble (not examined), bytes 1-3 hold the
 * 24-bit decompressed size. */
#define GBL_HLE_LZ77_HEADER_BYTES 4u

static bool gbl_hle_lz77_peek(
    const gbl_machine *machine,
    const gbl_machine_time_preview *time_preview, uint32_t address,
    uint32_t *open_bus, uint8_t *value_out)
{
    gbl_bus_result result;
    uint32_t next_open_bus;

    if (!gbl_bus_project_read(machine, time_preview, address, 1u,
                              GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_ROLE_DATA,
                              *open_bus, &result, &next_open_bus) ||
        result.status != GBL_BUS_STATUS_OK) {
        return false;
    }
    *open_bus = next_open_bus;
    *value_out = (uint8_t)(result.value & UINT32_C(0xFF));
    return true;
}

/* Emit one decompressed byte through the halfword accumulator. The pending
 * low byte is not visible in memory until the high byte completes the word,
 * which is what makes the documented distance-1 stale-read quirk fall out of
 * the model instead of being special-cased. */
static void gbl_hle_lz77_emit(gbl_machine *machine, uint32_t destination,
                              uint32_t *written, uint16_t *pending,
                              bool *have_low, uint8_t value)
{
    if (!*have_low) {
        *pending = value;
        *have_low = true;
        return;
    }
    {
        const uint16_t word = (uint16_t)(*pending | ((uint16_t)value << 8));
        (void)gbl_bus_project_write_lane(
            machine, destination + *written, (uint8_t)(word & UINT32_C(0xFF)),
            2u);
        (void)gbl_bus_project_write_lane(
            machine, destination + *written + 1u,
            (uint8_t)((word >> 8) & UINT32_C(0xFF)), 2u);
        *written += 2u;
        *pending = 0u;
        *have_low = false;
    }
}

/* Shared decompression guards and decoders. Every range is checked in 64 bits
 * against unmirrored region spans, so mirrors, I/O, save memory and BIOS are
 * refused. These refusals are project choices where the sources are silent. */
#define GBL_HLE_DECOMP_HEADER_BYTES 4u
#define GBL_HLE_DECOMP_MAX_SIZE UINT32_C(0x40000)
#define GBL_HLE_RL_TYPE UINT32_C(3)
#define GBL_HLE_LZ77_TYPE UINT32_C(1)
#define GBL_HLE_HUFF_TYPE UINT32_C(2)

/* Exclusive end of the unmirrored RAM span holding address, or 0. */
static uint64_t gbl_hle_ram_span_end(uint32_t address)
{
    static const struct {
        uint32_t base;
        uint32_t size;
    } spans[] = {
        { UINT32_C(0x02000000), GBL_EWRAM_SIZE },
        { UINT32_C(0x03000000), GBL_IWRAM_SIZE },
        { UINT32_C(0x05000000), GBL_PRAM_SIZE },
        { UINT32_C(0x06000000), GBL_VRAM_SIZE },
        { UINT32_C(0x07000000), GBL_OAM_SIZE }
    };
    size_t index;

    for (index = 0u; index < sizeof(spans) / sizeof(spans[0]); ++index) {
        if (address >= spans[index].base &&
            address - spans[index].base < spans[index].size) {
            return (uint64_t)spans[index].base + spans[index].size;
        }
    }
    return 0u;
}

/* Exclusive end of the readable memory holding address, or 0: the loaded ROM
 * image in the addressed wait-state mirror, or an unmirrored RAM span. Reads
 * past the image would come from the open-bus latch, which differs between the
 * plan and execute passes. */
static uint64_t gbl_hle_source_span_end(const gbl_machine *machine,
                                        uint32_t address)
{
    if (address >= UINT32_C(0x08000000) && address < UINT32_C(0x0E000000)) {
        const uint64_t end = (uint64_t)(address & ~UINT32_C(0x01FFFFFF)) +
                             (uint64_t)machine->rom_length;

        return (uint64_t)address < end ? end : 0u;
    }
    return gbl_hle_ram_span_end(address);
}

/* Exclusive end that source reads must stay below, or 0 when the source or
 * destination range is refused. A source that starts before the destination
 * ends at the destination, so no read can overlap the output. */
static uint64_t gbl_hle_transfer_source_limit(const gbl_machine *machine,
                                              uint32_t source,
                                              uint32_t destination,
                                              uint32_t size)
{
    const uint64_t destination_end = (uint64_t)destination + size;
    const uint64_t span_end = gbl_hle_ram_span_end(destination);
    uint64_t limit;

    if (span_end == 0u || destination_end > span_end) {
        return 0u;
    }
    limit = gbl_hle_source_span_end(machine, source);
    if (size != 0u && source < destination && destination < limit) {
        limit = destination;
    } else if (size != 0u && source >= destination &&
               source < destination_end) {
        return 0u;
    }
    return (uint64_t)source + GBL_HLE_DECOMP_HEADER_BYTES <= limit ? limit
                                                                   : 0u;
}

/* The same limit for the services that also require a word-aligned source and
 * cap the declared size. */
static uint64_t gbl_hle_decomp_source_limit(const gbl_machine *machine,
                                            uint32_t source,
                                            uint32_t destination,
                                            uint32_t size)
{
    if ((source & 3u) != 0u || size > GBL_HLE_DECOMP_MAX_SIZE) {
        return 0u;
    }
    return gbl_hle_transfer_source_limit(machine, source, destination, size);
}

/* Read the next compressed byte if it is still inside the source limit. */
static bool gbl_hle_decomp_next(
    const gbl_machine *machine,
    const gbl_machine_time_preview *time_preview, uint64_t *cursor,
    uint64_t limit, uint32_t *open_bus, uint8_t *value_out)
{
    if (*cursor >= limit ||
        !gbl_hle_lz77_peek(machine, time_preview, (uint32_t)*cursor, open_bus,
                           value_out)) {
        return false;
    }
    ++*cursor;
    return true;
}

/* Walk the compressed stream without writing output, to learn how many source
 * bytes the routine consumes. Back-references consume two bytes and produce
 * (length) bytes; one that reaches before the start of output or passes the
 * declared size is refused here, before any write. */
static bool gbl_hle_lz77_scan(
    const gbl_machine *machine,
    const gbl_machine_time_preview *time_preview, uint64_t source,
    uint64_t limit, uint32_t size, uint32_t *open_bus,
    uint32_t *consumed_out)
{
    uint64_t cursor = source;
    uint32_t produced = 0u;

    while (produced < size) {
        uint8_t flags = 0u;
        int bit;

        if (!gbl_hle_decomp_next(machine, time_preview, &cursor, limit,
                                 open_bus, &flags)) {
            return false;
        }
        for (bit = 7; bit >= 0 && produced < size; --bit) {
            if ((flags & (uint8_t)(1u << (unsigned)bit)) != 0u) {
                uint8_t first = 0u;
                uint8_t second = 0u;

                if (!gbl_hle_decomp_next(machine, time_preview, &cursor, limit,
                                         open_bus, &first) ||
                    !gbl_hle_decomp_next(machine, time_preview, &cursor, limit,
                                         open_bus, &second)) {
                    return false;
                }
                const uint32_t length = (uint32_t)(first >> 4) + 3u;
                const uint32_t distance =
                    ((((uint32_t)first & UINT32_C(0x0F)) << 8) |
                     (uint32_t)second) +
                    1u;

                if (distance > produced || length > size - produced) {
                    return false;
                }
                produced += length;
            } else {
                uint8_t literal = 0u;

                if (!gbl_hle_decomp_next(machine, time_preview, &cursor, limit,
                                         open_bus, &literal)) {
                    return false;
                }
                (void)literal;
                ++produced;
            }
        }
    }
    *consumed_out = (uint32_t)(cursor - source);
    return true;
}

/* Plan LZ77UnCompVram (SWI 0x12). The 24-bit header size bounds the decode;
 * the destination must be halfword-aligned and pass the shared range guard
 * (any source alignment), so the stream the execute pass rereads is never
 * overwritten by its own output. The charge is one cycle per produced halfword
 * plus the fixed dispatch, project-selected rather than hardware timing. */
static bool gbl_cpu_hle_plan_lz77(gbl_machine *machine, gbl_cpu_unit *unit)
{
    const gbl_cpu_state *cpu = &machine->cpu;
    gbl_hle_plan *plan = &unit->hle_plan;
    const uint32_t source = gbl_cpu_read_register(
        cpu, (uint8_t)0u, unit->instruction_address,
        GBL_CPU_PC_READ_NORMAL);
    const uint32_t destination = gbl_cpu_read_register(
        cpu, (uint8_t)1u, unit->instruction_address,
        GBL_CPU_PC_READ_NORMAL);
    gbl_machine_time_preview preview;
    gbl_bus_result header;
    uint32_t open_bus = machine->open_bus;
    uint32_t size = 0u;
    uint32_t consumed = 0u;
    uint64_t limit;
    bool ok;

    plan->planner = GBL_HLE_PLANNER_LZ77;
    plan->source_address = source;
    plan->destination_address = destination;
    /* A zero-size probe checks the source start before the header is read. */
    ok = gbl_hle_transfer_source_limit(machine, source, destination, 0u) !=
             0u &&
         gbl_machine_prepare_operations_unpublished(machine, NULL, 0u, &preview) ==
         GBL_TIME_STATUS_OK;
    if (ok) {
        uint32_t next_open_bus = open_bus;
        ok = gbl_bus_project_read(
                 machine, &preview, source, GBL_HLE_LZ77_HEADER_BYTES,
                 GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_ROLE_DATA, open_bus,
                 &header, &next_open_bus) &&
             header.status == GBL_BUS_STATUS_OK;
        open_bus = next_open_bus;
    }
    if (ok) {
        size = header.value >> 8;
        plan->decompressed_size = size;
        limit = gbl_hle_transfer_source_limit(machine, source, destination,
                                              size);
        if ((destination & 1u) != 0u || limit == 0u) {
            ok = false;
        } else if (size != 0u) {
            ok = gbl_hle_lz77_scan(
                machine, &preview,
                (uint64_t)source + GBL_HLE_LZ77_HEADER_BYTES, limit, size,
                &open_bus, &consumed);
        }
    }
    if (!ok) {
        unit->kind = GBL_CPU_UNIT_HLE_STOP;
        unit->hle_stop_reason = GBL_CPU_STOP_HLE_LZ77_GUARD;
        return true;
    }
    plan->compressed_bytes = consumed;
    unit->hle_internal_cycles =
        GBL_HLE_DISPATCH_CYCLES + ((uint64_t)size + 1u) / 2u;
    if (size == 0u) {
        return true;
    }
    return gbl_cpu_add_literal_register_effect(
               unit, (uint8_t)0u, cpu->cpsr,
               source + GBL_HLE_LZ77_HEADER_BYTES + consumed) &&
           gbl_cpu_add_literal_register_effect(unit, (uint8_t)1u, cpu->cpsr,
                                               destination + size + 4u) &&
           gbl_cpu_add_literal_register_effect(unit, (uint8_t)3u, cpu->cpsr,
                                               0u);
}

/* Byte writers are allowed EWRAM and IWRAM only: palette, VRAM and OAM do not
 * take single-byte writes as written. */
static bool gbl_hle_decomp_byte_destination(uint32_t destination)
{
    const uint32_t region = destination >> 24;

    return region == 0x02u || region == 0x03u;
}

/* Output side of a decompression. Lane width 2 collects halfwords; lane width 1
 * writes each byte as it is produced. */
typedef struct gbl_hle_decomp_output {
    uint32_t destination;
    uint8_t lane;
    uint32_t written;
    uint16_t pending;
    bool have_low;
} gbl_hle_decomp_output;

static void gbl_hle_decomp_emit(gbl_machine *machine,
                                gbl_hle_decomp_output *output, uint8_t value)
{
    if (output->lane == 1u) {
        (void)gbl_bus_project_write_lane(
            machine, output->destination + output->written, value, 1u);
        ++output->written;
        return;
    }
    gbl_hle_lz77_emit(machine, output->destination, &output->written,
                      &output->pending, &output->have_low, value);
}

/* One RL decoder for both passes and both widths: the plan pass validates with
 * write false, the execute pass emits with write true. Flag bit 7 set is a run
 * of (low 7 bits) + 3 copies of one byte; clear is (low 7 bits) + 1 literals.
 * Halfword output needs an even destination and size. */
static bool gbl_hle_decode_rl(
    gbl_machine *machine, const gbl_machine_time_preview *time_preview,
    uint32_t source, uint32_t destination, uint32_t size, uint8_t lane,
    bool write, uint32_t *open_bus)
{
    const uint64_t limit =
        gbl_hle_decomp_source_limit(machine, source, destination, size);
    uint64_t cursor = (uint64_t)source + GBL_HLE_DECOMP_HEADER_BYTES;
    gbl_hle_decomp_output output = { destination, lane, 0u, 0u, false };
    uint32_t produced = 0u;

    if (limit == 0u ||
        (lane == 2u ? ((destination | size) & 1u) != 0u
                    : !gbl_hle_decomp_byte_destination(destination))) {
        return false;
    }
    while (produced < size) {
        uint8_t flag = 0u;
        uint8_t value = 0u;
        uint32_t length;
        uint32_t index;
        bool run;

        if (!gbl_hle_decomp_next(machine, time_preview, &cursor, limit,
                                 open_bus, &flag)) {
            return false;
        }
        run = (flag & 0x80u) != 0u;
        length = (uint32_t)(flag & 0x7Fu) + (run ? 3u : 1u);
        if (length > size - produced ||
            (run && !gbl_hle_decomp_next(machine, time_preview, &cursor,
                                         limit, open_bus, &value))) {
            return false;
        }
        for (index = 0u; index < length; ++index) {
            if (!run && !gbl_hle_decomp_next(machine, time_preview, &cursor,
                                             limit, open_bus, &value)) {
                return false;
            }
            if (write) {
                gbl_hle_decomp_emit(machine, &output, value);
            }
        }
        produced += length;
    }
    return true;
}

/* One LZ77 byte-output decoder for both passes. Flags are read MSB first: 0 is
 * one literal, 1 is two bytes giving (high nibble + 3) length and (12 bits + 1)
 * distance. The write pass reads back-references from the destination, so a
 * distance of 1 repeats the byte just written. */
static bool gbl_hle_decode_lz77_wram(
    gbl_machine *machine, const gbl_machine_time_preview *time_preview,
    uint32_t source, uint32_t destination, uint32_t size, bool write,
    uint32_t *open_bus)
{
    const uint64_t limit =
        gbl_hle_decomp_source_limit(machine, source, destination, size);
    uint64_t cursor = (uint64_t)source + GBL_HLE_DECOMP_HEADER_BYTES;
    gbl_hle_decomp_output output = { destination, 1u, 0u, 0u, false };
    uint32_t produced = 0u;

    if (limit == 0u || !gbl_hle_decomp_byte_destination(destination)) {
        return false;
    }
    while (produced < size) {
        uint8_t flags = 0u;
        int bit;

        if (!gbl_hle_decomp_next(machine, time_preview, &cursor, limit,
                                 open_bus, &flags)) {
            return false;
        }
        for (bit = 7; bit >= 0 && produced < size; --bit) {
            uint8_t first = 0u;
            uint8_t second = 0u;
            uint32_t length;
            uint32_t distance;
            uint32_t index;

            if (!gbl_hle_decomp_next(machine, time_preview, &cursor, limit,
                                     open_bus, &first)) {
                return false;
            }
            if ((flags & (uint8_t)(1u << (unsigned)bit)) == 0u) {
                if (write) {
                    gbl_hle_decomp_emit(machine, &output, first);
                }
                ++produced;
                continue;
            }
            if (!gbl_hle_decomp_next(machine, time_preview, &cursor, limit,
                                     open_bus, &second)) {
                return false;
            }
            length = (uint32_t)(first >> 4) + 3u;
            distance = ((((uint32_t)first & UINT32_C(0x0F)) << 8) |
                        (uint32_t)second) + 1u;
            if (distance > produced || length > size - produced) {
                return false;
            }
            for (index = 0u; write && index < length; ++index) {
                uint8_t value = 0u;

                if (!gbl_hle_lz77_peek(
                        machine, time_preview,
                        destination + produced + index - distance, open_bus,
                        &value)) {
                    return false;
                }
                gbl_hle_decomp_emit(machine, &output, value);
            }
            produced += length;
        }
    }
    return true;
}

/* One Huffman decoder for both passes, following the GBATEK tree layout: the
 * byte after the header gives (table size / 2) - 1 and the root follows it. An
 * internal node holds an offset in bits 0-5; bit 7 marks child 0 as data and
 * bit 6 child 1. Children only move forward inside the table, so every walk
 * ends. The stream is read as 32-bit words, bit 31 first.
 *
 * ASSUMPTIONS, stated by no cited source: the first decoded unit goes to the
 * least significant bits of the output word, and the bitstream starts where
 * the table size formula ends. If either is wrong the output is wrong and no
 * stop is raised. */
static bool gbl_hle_decode_huff(
    gbl_machine *machine, const gbl_machine_time_preview *time_preview,
    uint32_t source, uint32_t destination, uint32_t size, uint8_t data_bits,
    bool write, uint32_t *open_bus)
{
    const uint64_t limit =
        gbl_hle_decomp_source_limit(machine, source, destination, size);
    const uint64_t table = (uint64_t)source + GBL_HLE_DECOMP_HEADER_BYTES;
    const uint64_t root = table + 1u;
    uint64_t cursor = table;
    uint64_t stream;
    uint64_t node = root;
    uint8_t tree_size = 0u;
    uint32_t word = 0u;
    uint32_t word_bits = 0u;
    uint32_t output = 0u;
    uint32_t filled = 0u;
    uint32_t produced = 0u;

    if (limit == 0u || (data_bits != 4u && data_bits != 8u) ||
        ((destination | size) & 3u) != 0u ||
        !gbl_hle_decomp_next(machine, time_preview, &cursor, limit, open_bus,
                             &tree_size)) {
        return false;
    }
    stream = table + ((uint64_t)tree_size + 1u) * 2u;
    if ((stream & 3u) != 0u || stream > limit) {
        return false;
    }
    cursor = stream;
    while (produced < size) {
        uint64_t node_cursor = node;
        uint64_t child;
        uint8_t entry = 0u;
        uint8_t leaf = 0u;
        uint32_t bit;
        uint32_t index;

        if (!gbl_hle_decomp_next(machine, time_preview, &node_cursor, stream,
                                 open_bus, &entry)) {
            return false;
        }
        if (word_bits == 0u) {
            for (index = 0u; index < 4u; ++index) {
                uint8_t value = 0u;

                if (!gbl_hle_decomp_next(machine, time_preview, &cursor,
                                         limit, open_bus, &value)) {
                    return false;
                }
                word |= (uint32_t)value << (index * 8u);
            }
            word_bits = 32u;
        }
        bit = word >> 31;
        word <<= 1;
        --word_bits;
        child = (node & ~UINT64_C(1)) + (uint64_t)(entry & 0x3Fu) * 2u + 2u;
        if (child + 1u >= stream) {
            return false;
        }
        child += bit;
        if ((entry & (bit != 0u ? 0x40u : 0x80u)) == 0u) {
            node = child;
            continue;
        }
        if (!gbl_hle_decomp_next(machine, time_preview, &child, stream,
                                 open_bus, &leaf) ||
            (data_bits == 4u && (leaf & 0xF0u) != 0u)) {
            return false;
        }
        node = root;
        output |= (uint32_t)leaf << filled;
        filled += data_bits;
        if (filled < 32u) {
            continue;
        }
        for (index = 0u; write && index < 4u; ++index) {
            (void)gbl_bus_project_write_lane(
                machine, destination + produced + index,
                (uint8_t)(output >> (index * 8u)), 4u);
        }
        produced += 4u;
        output = 0u;
        filled = 0u;
    }
    return true;
}

/* The decoder, header type and output width behind each planner tag. */
static bool gbl_hle_decompress(
    gbl_machine *machine, const gbl_machine_time_preview *time_preview,
    const gbl_hle_plan *plan, bool write, uint32_t *open_bus)
{
    if (plan->planner == GBL_HLE_PLANNER_HUFF) {
        return gbl_hle_decode_huff(
            machine, time_preview, plan->source_address,
            plan->destination_address, plan->decompressed_size,
            plan->unit_width, write, open_bus);
    }
    if (plan->planner == GBL_HLE_PLANNER_LZ77WRAM) {
        return gbl_hle_decode_lz77_wram(
            machine, time_preview, plan->source_address,
            plan->destination_address, plan->decompressed_size, write,
            open_bus);
    }
    return gbl_hle_decode_rl(
        machine, time_preview, plan->source_address,
        plan->destination_address, plan->decompressed_size,
        plan->planner == GBL_HLE_PLANNER_RLVRAM ? 2u : 1u, write, open_bus);
}

/* Plan a decompression service. The whole stream is validated before any
 * effect; no register or flag effect is emitted. The charge is one cycle per
 * output unit (halfword for Vram and Huffman, byte for Wram) plus the fixed
 * dispatch, project-selected rather than hardware timing. */
static bool gbl_cpu_hle_plan_decompress(gbl_machine *machine,
                                        gbl_cpu_unit *unit,
                                        gbl_hle_planner planner)
{
    const gbl_cpu_state *cpu = &machine->cpu;
    gbl_hle_plan *plan = &unit->hle_plan;
    const uint32_t source = gbl_cpu_read_register(
        cpu, (uint8_t)0u, unit->instruction_address,
        GBL_CPU_PC_READ_NORMAL);
    const uint32_t destination = gbl_cpu_read_register(
        cpu, (uint8_t)1u, unit->instruction_address,
        GBL_CPU_PC_READ_NORMAL);
    const uint32_t type =
        planner == GBL_HLE_PLANNER_LZ77WRAM ? GBL_HLE_LZ77_TYPE
        : planner == GBL_HLE_PLANNER_HUFF   ? GBL_HLE_HUFF_TYPE
                                            : GBL_HLE_RL_TYPE;
    gbl_machine_time_preview preview;
    gbl_bus_result header;
    uint32_t open_bus = machine->open_bus;
    uint32_t next_open_bus = open_bus;
    uint32_t size = 0u;
    bool ok;

    plan->planner = planner;
    plan->source_address = source;
    plan->destination_address = destination;
    /* A zero-size probe checks the source start before the header is read. */
    ok = gbl_hle_decomp_source_limit(machine, source, destination, 0u) !=
             0u &&
         gbl_machine_prepare_operations_unpublished(machine, NULL, 0u, &preview) ==
             GBL_TIME_STATUS_OK &&
         gbl_bus_project_read(
             machine, &preview, source, GBL_HLE_DECOMP_HEADER_BYTES,
             GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_ROLE_DATA, open_bus,
             &header, &next_open_bus) &&
         header.status == GBL_BUS_STATUS_OK;
    if (ok) {
        open_bus = next_open_bus;
        size = header.value >> 8;
        plan->decompressed_size = size;
        /* Huffman only: the data size in bits. */
        plan->unit_width = (uint8_t)(header.value & UINT32_C(0x0F));
        ok = ((header.value >> 4) & UINT32_C(0x0F)) == type &&
             gbl_hle_decompress(machine, &preview, plan, false, &open_bus);
    }
    if (!ok) {
        unit->kind = GBL_CPU_UNIT_HLE_STOP;
        unit->hle_stop_reason =
            type == GBL_HLE_LZ77_TYPE   ? GBL_CPU_STOP_HLE_LZ77_GUARD
            : type == GBL_HLE_HUFF_TYPE ? GBL_CPU_STOP_HLE_HUFF_GUARD
                                        : GBL_CPU_STOP_HLE_RL_GUARD;
        return true;
    }
    unit->hle_internal_cycles =
        GBL_HLE_DISPATCH_CYCLES +
        (planner == GBL_HLE_PLANNER_RLVRAM ||
                 planner == GBL_HLE_PLANNER_HUFF
             ? size / 2u
             : size);
    return true;
}

/* Execute a planned decompression with the planned size. The decoder repeats
 * every bound check because the source may have changed during the charge. */
static bool gbl_cpu_hle_swi_execute_decompress(
    gbl_machine *machine, const gbl_cpu_unit *unit,
    const gbl_machine_time_preview *time_preview)
{
    uint32_t open_bus = machine->open_bus;

    if (!gbl_hle_decompress(machine, time_preview, &unit->hle_plan, true,
                            &open_bus)) {
        return false;
    }
    machine->open_bus = open_bus;
    return true;
}

static void gbl_cpu_zero_region(void *pointer, size_t bytes)
{
    unsigned char *target = pointer;
    size_t index;

    for (index = 0u; index < bytes; ++index) {
        target[index] = 0u;
    }
}

/* Plan RegisterRamReset (SWI 0x01). The r0 flag mask selects the cleared
 * regions and I/O groups; the charge is a fixed project-selected cost. */
static bool gbl_cpu_hle_plan_registerramreset(gbl_machine *machine,
                                              gbl_cpu_unit *unit)
{
    const gbl_cpu_state *cpu = &machine->cpu;
    gbl_hle_plan *plan = &unit->hle_plan;

    plan->planner = GBL_HLE_PLANNER_REGISTERRAMRESET;
    plan->count = gbl_cpu_read_register(cpu, (uint8_t)0u,
                                        unit->instruction_address,
                                        GBL_CPU_PC_READ_NORMAL);
    unit->hle_internal_cycles = GBL_HLE_DISPATCH_CYCLES + UINT64_C(200);
    /* The unconditional forced blank and the bit-7 system resets are normal
     * bus writes, so the time preview and canonical state agree. */
    if (!gbl_cpu_add_data_write_slot(unit, UINT32_C(0x04000000), 2u,
                                     UINT32_C(0x0080))) {
        return false;
    }
    if ((plan->count & UINT32_C(0x80)) != 0u) {
        if (!gbl_cpu_add_data_write_slot(unit, UINT32_C(0x04000200), 2u, 0u) ||
            !gbl_cpu_add_data_write_slot(unit, UINT32_C(0x04000202), 2u, 0u) ||
            !gbl_cpu_add_data_write_slot(unit, UINT32_C(0x04000204), 2u, 0u) ||
            !gbl_cpu_add_data_write_slot(unit, UINT32_C(0x04000208), 2u, 0u)) {
            return false;
        }
    }
    return true;
}

/* Execute RegisterRamReset: clear the selected regions, force the display
 * blank, and reset the selected I/O groups. SIO is not modeled. */
static bool gbl_cpu_hle_swi_execute_registerramreset(gbl_machine *machine,
                                                     const gbl_cpu_unit *unit)
{
    const uint32_t flags = unit->hle_plan.count;

    if ((flags & UINT32_C(0x01)) != 0u) {
        gbl_cpu_zero_region(machine->ewram, sizeof machine->ewram);
    }
    if ((flags & UINT32_C(0x02)) != 0u) {
        gbl_cpu_zero_region(machine->iwram, sizeof machine->iwram - UINT32_C(0x200));
    }
    if ((flags & UINT32_C(0x04)) != 0u) {
        gbl_cpu_zero_region(machine->pram, sizeof machine->pram);
    }
    if ((flags & UINT32_C(0x08)) != 0u) {
        gbl_cpu_zero_region(machine->vram, sizeof machine->vram);
    }
    if ((flags & UINT32_C(0x10)) != 0u) {
        gbl_cpu_zero_region(machine->oam, sizeof machine->oam);
    }
    /* The I/O resets are scheduled as bus writes by the planner; only the
     * region clears happen here. */
    return true;
}

static bool gbl_cpu_hle_plan_halt(gbl_machine *machine, gbl_cpu_unit *unit)
{
    gbl_hle_plan *plan = &unit->hle_plan;

    (void)machine;
    plan->planner = GBL_HLE_PLANNER_HALT;
    unit->hle_internal_cycles = GBL_HLE_DISPATCH_CYCLES;
    return true;
}

/* The guest handler pointer is the 32-bit word at IWRAM 0x03007FFC. It is
 * read directly, not through the bus, because the fixed entry cost covers the
 * pointer read (project-selected; the pointer is guest-controlled input). */
static uint32_t gbl_cpu_hle_handler_word(const gbl_machine *machine)
{
    const size_t offset = (size_t)(GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS -
                                   UINT32_C(0x03000000));

    return (uint32_t)machine->iwram[offset] |
           ((uint32_t)machine->iwram[offset + 1u] << 8u) |
           ((uint32_t)machine->iwram[offset + 2u] << 16u) |
           ((uint32_t)machine->iwram[offset + 3u] << 24u);
}

/* The guest-owned 16-bit IntrWait flag word at IWRAM 0x03007FF8. It is read and
 * written directly, not through the bus, because the wait effects are
 * non-timing and the flag word is plain IWRAM. The offset derives from the
 * pinned boot constant so the boot-state clear, the planner, and the completion
 * cannot drift. Only the low two bytes are touched: the upper two bytes of the
 * 32-bit IWRAM word are preserved (project-selected 16-bit contract). */
static uint16_t gbl_cpu_hle_flag_word(const gbl_machine *machine)
{
    const size_t offset = (size_t)(GBL_HLE_BOOT_FLAG_WORD_ADDRESS -
                                   UINT32_C(0x03000000));

    return (uint16_t)((uint16_t)machine->iwram[offset] |
                      ((uint16_t)machine->iwram[offset + 1u] << 8u));
}

static void gbl_cpu_hle_write_flag_word(gbl_machine *machine, uint16_t value)
{
    (void)gbl_bus_project_write_lane(
        machine, GBL_HLE_BOOT_FLAG_WORD_ADDRESS,
        (uint8_t)(value & UINT16_C(0x00FF)), (uint8_t)GBL_CPU_HALF_WIDTH);
    (void)gbl_bus_project_write_lane(
        machine, GBL_HLE_BOOT_FLAG_WORD_ADDRESS + UINT32_C(1),
        (uint8_t)(value >> 8u), (uint8_t)GBL_CPU_HALF_WIDTH);
}

/* Plan the IntrWait service (and VBlankIntrWait as IntrWait(1,1)). Everything
 * the commit needs is decided here without mutating the machine: the serviced
 * bit mask, the flag-word value to clear before waiting, whether the r0=0
 * already-matched case returns immediately, and the 16-bit IME=1 data slot.
 * VBlankIntrWait ignores r0/r1 and uses discard=1, flags=1. */
static bool gbl_cpu_hle_plan_intrwait(gbl_machine *machine,
                                      gbl_cpu_unit *unit, bool vblank)
{
    const gbl_cpu_state *cpu = &machine->cpu;
    gbl_hle_plan *plan = &unit->hle_plan;
    uint32_t discard;
    uint16_t flags;
    uint16_t flag_word;
    bool immediate;

    if (vblank) {
        discard = 1u;
        flags = UINT16_C(1);
    } else {
        discard = gbl_cpu_read_register(cpu, (uint8_t)0u,
                                        unit->instruction_address,
                                        GBL_CPU_PC_READ_NORMAL);
        flags = (uint16_t)(gbl_cpu_read_register(
                               cpu, (uint8_t)1u, unit->instruction_address,
                               GBL_CPU_PC_READ_NORMAL) &
                           UINT16_C(0x3FFF));
    }
    flag_word = gbl_cpu_hle_flag_word(machine);
    immediate = discard == 0u && (flag_word & flags) != 0u;
    plan->planner = vblank ? GBL_HLE_PLANNER_VBLANKINTRWAIT
                           : GBL_HLE_PLANNER_INTRWAIT;
    plan->wait_flags = flags;
    plan->wait_write = discard != 0u || immediate;
    plan->flag_word_after = (uint16_t)(
        flag_word & (uint16_t)~(plan->wait_write ? flags : 0u));
    plan->wait_immediate = immediate;
    /* IME=1 is a data-slot write, never a direct machine assignment: the time
     * preview compares interrupt_master_enable. */
    if (!gbl_cpu_add_data_write_slot(unit, UINT32_C(0x04000208), 2u, 1u)) {
        return false;
    }
    unit->hle_internal_cycles = GBL_HLE_DISPATCH_CYCLES;
    return true;
}

/* Validate a 24-byte IRQ frame span starting at `frame_base`. The frame must be
 * 4-aligned and lie entirely in EWRAM or IWRAM. An IWRAM frame is additionally
 * rejected when any physical byte intersects the reserved tail
 * [0x7FF4, 0x7FFF] (the readable sentinel 0x7FF4, the flag word 0x7FF8, and
 * the handler pointer 0x7FFC). The bus mirrors IWRAM every 0x8000, so masking
 * the address with 0x7FFF covers mirrored stack addresses such as 0x03FFFFFC;
 * checking only the endpoint regions would let a guest-chosen SP_irq overwrite
 * the flag word or the next dispatch target. EWRAM has no reserved words. */
static bool gbl_cpu_hle_irq_frame_span_valid(uint32_t frame_base)
{
    const gbl_bus_region base_region =
        gbl_bus_region_for_address(frame_base);
    const gbl_bus_region end_region =
        gbl_bus_region_for_address(frame_base + UINT32_C(20));
    const uint32_t physical = frame_base & UINT32_C(0x7FFF);

    if ((frame_base & UINT32_C(3)) != 0u) {
        return false;
    }
    if ((base_region != GBL_BUS_REGION_EWRAM &&
         base_region != GBL_BUS_REGION_IWRAM) ||
        (end_region != GBL_BUS_REGION_EWRAM &&
         end_region != GBL_BUS_REGION_IWRAM)) {
        return false;
    }
    if (base_region == GBL_BUS_REGION_IWRAM &&
        physical + UINT32_C(24) >
            GBL_HLE_IRQ_RETURN_SENTINEL - UINT32_C(0x03000000)) {
        return false;
    }
    return true;
}

/* A single handler-visible IRQ stack word must be 4-aligned and in EWRAM or
 * IWRAM. The epilogue applies this to the live SP_irq so a handler that moves
 * the IRQ stack onto BIOS, I/O, or unmapped space stops with a named IRQ
 * reason instead of reading open-bus bytes. The reserved-tail rule belongs to
 * the frame span (above); a handler may legitimately leave SP_irq on the tail
 * boundary after popping an allowed frame. */
static bool gbl_cpu_hle_irq_stack_word_valid(uint32_t address)
{
    const gbl_bus_region region = gbl_bus_region_for_address(address);

    return (address & UINT32_C(3)) == 0u &&
           (region == GBL_BUS_REGION_EWRAM || region == GBL_BUS_REGION_IWRAM);
}

static bool gbl_cpu_hle_fetch_region_valid(gbl_bus_region region)
{
    return region == GBL_BUS_REGION_EWRAM || region == GBL_BUS_REGION_IWRAM ||
           region == GBL_BUS_REGION_ROM;
}

/* Classify the guest-controlled handler pointer word into a validated ARM fetch
 * address or a named terminal stop. Zero, BIOS, I/O, unaligned, unmapped, and
 * ROM-tail pointers are refused before any fetch or write, so a hostile word
 * never executes open-bus bytes or jumps to 0x0. Bit 0 is cleared to force ARM
 * (it is never a Thumb selector); a set bit 1 is an unaligned refusal. The
 * handler and its +4 refill word must both land in a fetchable region, and a
 * ROM pointer must sit inside the loaded image for the full 8-byte refill. */
static uint32_t gbl_cpu_hle_validate_handler(const gbl_machine *machine,
                                             uint32_t handler_word,
                                             gbl_cpu_stop_reason *reason)
{
    uint32_t handler;
    uint32_t second_handler;
    gbl_bus_region handler_region;
    gbl_bus_region second_region;
    uint64_t rom_end;

    if (handler_word == 0u) {
        *reason = GBL_CPU_STOP_HLE_IRQ_HANDLER_ZERO;
        return 0u;
    }
    handler = handler_word & ~UINT32_C(1);
    if ((handler & UINT32_C(2)) != 0u) {
        *reason = GBL_CPU_STOP_HLE_IRQ_HANDLER_UNALIGNED;
        return 0u;
    }
    if (!gbl_cpu_address_add(handler, UINT32_C(4), &second_handler)) {
        *reason = GBL_CPU_STOP_HLE_IRQ_HANDLER_UNMAPPED;
        return 0u;
    }
    handler_region = gbl_bus_region_for_address(handler);
    second_region = gbl_bus_region_for_address(second_handler);
    if (handler_region == GBL_BUS_REGION_BIOS ||
        second_region == GBL_BUS_REGION_BIOS) {
        *reason = GBL_CPU_STOP_HLE_IRQ_HANDLER_BIOS;
        return 0u;
    }
    if (handler_region == GBL_BUS_REGION_IO ||
        second_region == GBL_BUS_REGION_IO) {
        *reason = GBL_CPU_STOP_HLE_IRQ_HANDLER_IO;
        return 0u;
    }
    if (!gbl_cpu_hle_fetch_region_valid(handler_region) ||
        !gbl_cpu_hle_fetch_region_valid(second_region)) {
        *reason = GBL_CPU_STOP_HLE_IRQ_HANDLER_UNMAPPED;
        return 0u;
    }
    if (handler_region == GBL_BUS_REGION_ROM ||
        second_region == GBL_BUS_REGION_ROM) {
        rom_end = UINT64_C(0x08000000) + (uint64_t)machine->rom_length;
        if ((uint64_t)handler + UINT64_C(8) > rom_end) {
            *reason = GBL_CPU_STOP_HLE_IRQ_HANDLER_UNMAPPED;
            return 0u;
        }
    }
    *reason = GBL_CPU_STOP_NONE;
    return handler;
}

/* Plan the HLE IRQ trampoline entry at the instruction boundary. Every value,
 * guard decision, and cycle cost is decided here, before any memory effect: a
 * re-entrant entry, an invalid handler pointer, or an invalid IRQ stack span
 * becomes a named terminal stop that schedules no fetch and no write. The frame
 * is the BIOS-specified {r0-r3, r12, lr} shape; r4-r11 are not saved. The LR
 * slot holds the return sentinel (the interrupted return address is kept in a
 * machine field) so every documented handler return form lands on the sentinel. */
static bool gbl_cpu_plan_hle_irq_entry(gbl_machine *machine,
                                       gbl_cpu_unit *unit,
                                       uint32_t next_instruction_address)
{
    const gbl_cpu_state *cpu = &machine->cpu;
    gbl_cpu_stop_reason handler_reason = GBL_CPU_STOP_NONE;
    uint32_t handler;
    uint32_t second_handler;
    uint32_t sp_irq;
    uint32_t frame_base;
    uint32_t return_address;

    /* Refuse a re-entrant entry before reading the pointer or touching the
     * stack: the single trampoline frame and SPSR_irq/LR_irq must survive. */
    if (cpu->irq_trampoline_active) {
        unit->kind = GBL_CPU_UNIT_HLE_STOP;
        unit->hle_stop_reason = GBL_CPU_STOP_HLE_IRQ_NESTED;
        return true;
    }
    handler = gbl_cpu_hle_validate_handler(machine,
                                           gbl_cpu_hle_handler_word(machine),
                                           &handler_reason);
    if (handler == 0u) {
        unit->kind = GBL_CPU_UNIT_HLE_STOP;
        unit->hle_stop_reason = handler_reason;
        return true;
    }
    second_handler = handler + UINT32_C(4);

    sp_irq = cpu->irq_r13_14[0];
    if ((sp_irq & UINT32_C(3)) != 0u || sp_irq < UINT32_C(24)) {
        unit->kind = GBL_CPU_UNIT_HLE_STOP;
        unit->hle_stop_reason = GBL_CPU_STOP_HLE_IRQ_STACK_INVALID;
        return true;
    }
    frame_base = sp_irq - UINT32_C(24);
    if (!gbl_cpu_hle_irq_frame_span_valid(frame_base) ||
        !gbl_cpu_address_add(next_instruction_address, UINT32_C(4),
                             &return_address)) {
        unit->kind = GBL_CPU_UNIT_HLE_STOP;
        unit->hle_stop_reason = GBL_CPU_STOP_HLE_IRQ_STACK_INVALID;
        return true;
    }

    {
        const uint32_t r0 = gbl_cpu_read_register(
            cpu, (uint8_t)0u, next_instruction_address,
            GBL_CPU_PC_READ_NORMAL);
        const uint32_t r1 = gbl_cpu_read_register(
            cpu, (uint8_t)1u, next_instruction_address,
            GBL_CPU_PC_READ_NORMAL);
        const uint32_t r2 = gbl_cpu_read_register(
            cpu, (uint8_t)2u, next_instruction_address,
            GBL_CPU_PC_READ_NORMAL);
        const uint32_t r3 = gbl_cpu_read_register(
            cpu, (uint8_t)3u, next_instruction_address,
            GBL_CPU_PC_READ_NORMAL);
        const uint32_t r12 = gbl_cpu_read_register(
            cpu, (uint8_t)12u, next_instruction_address,
            GBL_CPU_PC_READ_NORMAL);

        if (!gbl_cpu_add_data_write_slot(unit, frame_base + UINT32_C(0), 4u,
                                         r0) ||
            !gbl_cpu_add_data_write_slot(unit, frame_base + UINT32_C(4), 4u,
                                         r1) ||
            !gbl_cpu_add_data_write_slot(unit, frame_base + UINT32_C(8), 4u,
                                         r2) ||
            !gbl_cpu_add_data_write_slot(unit, frame_base + UINT32_C(12), 4u,
                                         r3) ||
            !gbl_cpu_add_data_write_slot(unit, frame_base + UINT32_C(16), 4u,
                                         r12) ||
            !gbl_cpu_add_data_write_slot(unit, frame_base + UINT32_C(20), 4u,
                                         GBL_HLE_IRQ_RETURN_SENTINEL)) {
            return false;
        }
    }

    /* The sentinel occupies the frame's LR slot so a handler that returns by
     * popping the entry frame directly (`LDMFD sp!, {...,pc}`) also lands on
     * the sentinel instead of the interrupted return address. The real return
     * address and the frame base travel with the unit and are committed as
     * machine state by the entry unit. */
    unit->hle_irq_frame_base = frame_base;
    unit->hle_irq_return_address = return_address;
    unit->kind = GBL_CPU_UNIT_HLE_IRQ;
    unit->asynchronous = true;
    unit->internal_cycles = (uint8_t)1u;
    unit->fetch_count = (uint8_t)GBL_CPU_FETCH_SLOT_MAX;
    unit->fetch_width = (uint8_t)GBL_CPU_WORD_WIDTH;
    unit->fetch_address[0] = handler;
    unit->fetch_address[1] = second_handler;
    unit->fetch_class[0] = GBL_BUS_CLASS_NONSEQUENTIAL;
    unit->fetch_class[1] = GBL_BUS_CLASS_SEQUENTIAL;
    return gbl_cpu_refresh_cycle_cost(unit);
}

/* Commit the IRQ mode switch imperatively. The unit pipeline allows only one
 * status effect, and the entry needs both SPSR_irq <- CPSR and CPSR <- IRQ|I;
 * the frame words are already written by the generic data-slot path. */
static bool gbl_cpu_hle_irq_execute_entry(gbl_machine *machine,
                                          const gbl_cpu_unit *unit)
{
    gbl_cpu_state *cpu = &machine->cpu;
    const uint32_t saved_cpsr = cpu->cpsr;
    uint32_t next_cpsr;

    cpu->spsr[1] = saved_cpsr;
    next_cpsr = saved_cpsr & ~(GBL_CPU_CPSR_T | GBL_CPU_CPSR_MODE_MASK);
    next_cpsr |= GBL_CPU_MODE_IRQ | GBL_CPU_CPSR_I;
    cpu->cpsr = next_cpsr;
    cpu->irq_r13_14[0] = cpu->irq_r13_14[0] - UINT32_C(24);
    cpu->irq_r13_14[1] = GBL_HLE_IRQ_RETURN_SENTINEL;
    cpu->irq_frame_base = unit->hle_irq_frame_base;
    cpu->irq_return_address = unit->hle_irq_return_address;
    cpu->irq_trampoline_active = true;
    return true;
}

/* Plan the sentinel epilogue. The frame is read from the frame base recorded by
 * the entry unit, not from the handler-controlled SP_irq, so a handler that
 * moves SP (or pops the entry frame directly, advancing SP past it) cannot
 * redirect the reads. The live SP_irq is still validated for alignment and
 * region first: a handler that leaves it unaligned or outside EWRAM/IWRAM stops
 * with the named IRQ stack reason instead of resuming with a corrupted stack.
 * Every register effect pins the IRQ bank literally: `SUBS PC, LR, #4` restores
 * CPSR from SPSR_irq before the sentinel gate fires, so the machine's CPSR mode
 * is not IRQ at plan time. The single status effect writes the saved SPSR_irq
 * value into CPSR (the helper's UINT8_MAX index). */
static bool gbl_cpu_plan_hle_irq_return(gbl_machine *machine,
                                        gbl_cpu_unit *unit)
{
    const gbl_cpu_state *cpu = &machine->cpu;
    const uint32_t sp_irq = cpu->irq_r13_14[0];
    const uint32_t frame_base = cpu->irq_frame_base;
    uint8_t index;

    if (!gbl_cpu_hle_irq_stack_word_valid(sp_irq) ||
        !gbl_cpu_hle_irq_frame_span_valid(frame_base)) {
        unit->kind = GBL_CPU_UNIT_HLE_STOP;
        unit->hle_stop_reason = GBL_CPU_STOP_HLE_IRQ_STACK_INVALID;
        return true;
    }
    for (index = 0u; index < 6u; ++index) {
        uint8_t result_index;

        if (!gbl_cpu_add_data_read_slot(
                unit, frame_base + (uint32_t)index * UINT32_C(4),
                (uint8_t)GBL_CPU_WORD_WIDTH, 0u, false, &result_index)) {
            return false;
        }
    }
    for (index = 0u; index < 4u; ++index) {
        if (!gbl_cpu_add_result_register_effect(unit, index, GBL_CPU_MODE_IRQ,
                                                index)) {
            return false;
        }
    }
    if (!gbl_cpu_add_result_register_effect(unit, (uint8_t)12u,
                                            GBL_CPU_MODE_IRQ, (uint8_t)4u) ||
        !gbl_cpu_add_literal_register_effect(unit, (uint8_t)14u,
                                             GBL_CPU_MODE_IRQ,
                                             cpu->irq_return_address) ||
        !gbl_cpu_add_literal_register_effect(unit, (uint8_t)13u,
                                             GBL_CPU_MODE_IRQ,
                                             frame_base + UINT32_C(24)) ||
        !gbl_cpu_add_status_effect(unit, UINT32_MAX, cpu->spsr[1])) {
        return false;
    }
    unit->hle_irq_return_address = cpu->irq_return_address;
    unit->kind = GBL_CPU_UNIT_HLE_IRQ_RETURN;
    unit->asynchronous = true;
    unit->fetch_count = 0u;
    unit->fetch_width = (uint8_t)GBL_CPU_WORD_WIDTH;
    return gbl_cpu_refresh_cycle_cost(unit);
}

/* Decode-time SWI dispatch. Mask 0 keeps the exact no-BIOS exception path; a
 * registered service runs its planner tag: `cpuset` schedules a normal
 * sequential HLE unit (no SVC entry, no vector 8), and `none` takes a named
 * terminal stop. Any other service is a terminal HLE stop. */
static bool gbl_cpu_dispatch_swi(gbl_machine *machine, gbl_cpu_unit *unit,
                                 uint32_t service, uint32_t next_fetch_address,
                                 bool thumb)
{
    const uint32_t service_mask = gbl_cpu_hle_service_mask(service);

    if (machine->hle_service_mask == 0u) {
        return gbl_cpu_schedule_exception(unit, GBL_EXCEPTION_SWI);
    }
    if (service_mask != 0u &&
        (machine->hle_service_mask & service_mask) != 0u) {
        switch (gbl_cpu_hle_service_planner(service)) {
        case GBL_HLE_PLANNER_CPUSET:
            unit->kind = GBL_CPU_UNIT_HLE_SWI;
            if (!gbl_cpu_hle_plan_cpuset(machine, unit)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                return true;
            }
            /* A tripped guard is planned as a terminal HLE stop with no
             * fetch. */
            if (unit->kind == GBL_CPU_UNIT_HLE_SWI &&
                !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                   thumb)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        case GBL_HLE_PLANNER_CPUFASTSET:
            unit->kind = GBL_CPU_UNIT_HLE_SWI;
            if (!gbl_cpu_hle_plan_cpufastset(machine, unit)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                return true;
            }
            /* A tripped guard is planned as a terminal HLE stop with no
             * fetch. */
            if (unit->kind == GBL_CPU_UNIT_HLE_SWI &&
                !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                   thumb)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        case GBL_HLE_PLANNER_DIV:
            unit->kind = GBL_CPU_UNIT_HLE_SWI;
            if (!gbl_cpu_hle_plan_div(machine, unit)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                return true;
            }
            /* A zero-divisor refusal is planned as a terminal HLE stop with
             * no fetch. */
            if (unit->kind == GBL_CPU_UNIT_HLE_SWI &&
                !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                   thumb)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        case GBL_HLE_PLANNER_SQRT:
            unit->kind = GBL_CPU_UNIT_HLE_SWI;
            if (!gbl_cpu_hle_plan_sqrt(machine, unit)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                return true;
            }
            if (unit->kind == GBL_CPU_UNIT_HLE_SWI &&
                !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                   thumb)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        case GBL_HLE_PLANNER_LZ77:
            unit->kind = GBL_CPU_UNIT_HLE_SWI;
            if (!gbl_cpu_hle_plan_lz77(machine, unit)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                return true;
            }
            if (unit->kind == GBL_CPU_UNIT_HLE_SWI &&
                !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                   thumb)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        case GBL_HLE_PLANNER_RLVRAM:
        case GBL_HLE_PLANNER_RLWRAM:
        case GBL_HLE_PLANNER_LZ77WRAM:
        case GBL_HLE_PLANNER_HUFF:
            unit->kind = GBL_CPU_UNIT_HLE_SWI;
            if (!gbl_cpu_hle_plan_decompress(
                    machine, unit, gbl_cpu_hle_service_planner(service))) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                return true;
            }
            if (unit->kind == GBL_CPU_UNIT_HLE_SWI &&
                !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                   thumb)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        case GBL_HLE_PLANNER_REGISTERRAMRESET:
            unit->kind = GBL_CPU_UNIT_HLE_SWI;
            if (!gbl_cpu_hle_plan_registerramreset(machine, unit)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                return true;
            }
            if (unit->kind == GBL_CPU_UNIT_HLE_SWI &&
                !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                   thumb)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        case GBL_HLE_PLANNER_HALT:
            unit->kind = GBL_CPU_UNIT_HLE_SWI;
            if (!gbl_cpu_hle_plan_halt(machine, unit)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                return true;
            }
            /* A tripped guard is planned as a terminal HLE stop with no
             * fetch. */
            if (unit->kind == GBL_CPU_UNIT_HLE_SWI &&
                !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                   thumb)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        case GBL_HLE_PLANNER_INTRWAIT:
            unit->kind = GBL_CPU_UNIT_HLE_SWI;
            if (!gbl_cpu_hle_plan_intrwait(machine, unit, false)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                return true;
            }
            /* A tripped guard is planned as a terminal HLE stop with no
             * fetch. */
            if (unit->kind == GBL_CPU_UNIT_HLE_SWI &&
                !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                   thumb)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        case GBL_HLE_PLANNER_VBLANKINTRWAIT:
            unit->kind = GBL_CPU_UNIT_HLE_SWI;
            if (!gbl_cpu_hle_plan_intrwait(machine, unit, true)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                return true;
            }
            /* A tripped guard is planned as a terminal HLE stop with no
             * fetch. */
            if (unit->kind == GBL_CPU_UNIT_HLE_SWI &&
                !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                   thumb)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        case GBL_HLE_PLANNER_NONE:
        default:
            /* Registered but unimplemented: a named terminal stop, never
             * CpuSet count, bit-26, or r3 semantics. */
            unit->kind = GBL_CPU_UNIT_HLE_STOP;
            unit->hle_stop_reason = GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED;
            return true;
        }
    }
    unit->kind = GBL_CPU_UNIT_HLE_STOP;
    unit->hle_stop_reason = GBL_CPU_STOP_UNSUPPORTED_HLE_SWI;
    return true;
}

static bool gbl_cpu_decode_thumb(gbl_machine *machine, gbl_cpu_unit *unit,
                                 uint32_t next_fetch_address)
{
    const gbl_cpu_state *cpu = &machine->cpu;
    const uint16_t opcode = (uint16_t)unit->opcode;
    const uint32_t instruction_address = unit->instruction_address;

    /* ARMv5 BLX/BKPT encodings are not ARM7TDMI operations. */
    if ((opcode & UINT16_C(0xFF00)) == UINT16_C(0xBE00) ||
        (opcode & UINT16_C(0xFF87)) == UINT16_C(0x4780) ||
        (opcode & UINT16_C(0xF800)) == UINT16_C(0xE800)) {
        unit->kind = GBL_CPU_UNIT_LATER_ARCHITECTURE;
        return true;
    }

    if ((opcode & UINT16_C(0xE000)) == 0u ||
        (opcode & UINT16_C(0xFC00)) == UINT16_C(0x4000)) {
        return gbl_cpu_decode_thumb_alu(cpu, unit, next_fetch_address);
    }

    if ((opcode & UINT16_C(0xFF00)) == UINT16_C(0xDF00)) {
        return gbl_cpu_dispatch_swi(machine, unit,
                                    (uint32_t)(opcode & UINT16_C(0x00FF)),
                                    next_fetch_address, true);
    }

    /* DDI0100I A7.1.17: BL supplies high and low offsets in two
     * halfwords. Gamebloke retires each independently and uses only banked
     * LR between them, including isolated-half probes. Unsigned offset
     * arithmetic is the project's deterministic policy at unpredictable
     * address-wrap boundaries; existing static refill guards still apply. */
    if ((opcode & UINT16_C(0xF000)) == UINT16_C(0xF000)) {
        uint32_t offset = opcode & UINT16_C(0x07FF);
        uint32_t link;

        if ((opcode & UINT16_C(0x0800)) == 0u) {
            if ((offset & UINT32_C(0x400)) != 0u) {
                offset |= UINT32_C(0xFFFFF800);
            }
            link = instruction_address + UINT32_C(4) + (offset << 12u);
            unit->kind = GBL_CPU_UNIT_DATA_PROCESSING;
            return gbl_cpu_add_literal_register_effect(
                       unit, (uint8_t)14u, cpu->cpsr, link) &&
                   gbl_cpu_schedule_sequential_fetch(
                       unit, next_fetch_address, true);
        }
        {
            const uint32_t old_lr = gbl_cpu_read_register(
                cpu, (uint8_t)14u, instruction_address, GBL_CPU_PC_READ_NORMAL);
            const uint32_t target = (old_lr + (offset << 1u)) & ~UINT32_C(1);

            link = (instruction_address + UINT32_C(2)) | UINT32_C(1);
            if (!gbl_cpu_add_literal_register_effect(
                    unit, (uint8_t)14u, cpu->cpsr, link)) {
                return false;
            }
            return gbl_cpu_schedule_branch(unit, target, true);
        }
    }

    if ((opcode & UINT16_C(0xF800)) == UINT16_C(0x2000) ||
        (opcode & UINT16_C(0xF800)) == UINT16_C(0x3000) ||
        (opcode & UINT16_C(0xF800)) == UINT16_C(0x3800) ||
        (opcode & UINT16_C(0xF800)) == UINT16_C(0x2800)) {
        const uint8_t operation = (uint8_t)((opcode >> 11u) & 3u);
        const uint8_t destination = (uint8_t)((opcode >> 8u) & 7u);
        const uint32_t operand = opcode & UINT16_C(0x00FF);
        uint32_t flags;
        uint32_t flag_mask;
        bool writes_destination = false;

        if (operation == 0u) {
            unit->value = operand;
            flags = gbl_cpu_nz_flags(unit->value);
            flag_mask = GBL_CPU_CPSR_N | GBL_CPU_CPSR_Z;
            writes_destination = true;
        } else if (operation == 1u) {
            const gbl_arithmetic_result arithmetic = gbl_sub_flags(
                cpu->r0_7[destination], operand);

            unit->value = arithmetic.value;
            flags = gbl_cpu_nz_flags(unit->value);
            if (arithmetic.carry) {
                flags |= GBL_CPU_CPSR_C;
            }
            if (arithmetic.overflow) {
                flags |= GBL_CPU_CPSR_V;
            }
            flag_mask = GBL_CPU_CPSR_N | GBL_CPU_CPSR_Z |
                        GBL_CPU_CPSR_C | GBL_CPU_CPSR_V;
        } else {
            const bool subtract = operation == 3u;
            const gbl_arithmetic_result arithmetic = subtract
                ? gbl_sub_flags(cpu->r0_7[destination], operand)
                : gbl_add_flags(cpu->r0_7[destination], operand);

            unit->value = arithmetic.value;
            flags = gbl_cpu_nz_flags(unit->value);
            if (arithmetic.carry) {
                flags |= GBL_CPU_CPSR_C;
            }
            if (arithmetic.overflow) {
                flags |= GBL_CPU_CPSR_V;
            }
            flag_mask = GBL_CPU_CPSR_N | GBL_CPU_CPSR_Z |
                        GBL_CPU_CPSR_C | GBL_CPU_CPSR_V;
            writes_destination = true;
        }
        unit->kind = GBL_CPU_UNIT_DATA_PROCESSING;
        if ((writes_destination &&
             !gbl_cpu_add_literal_register_effect(
                 unit, destination, cpu->cpsr, unit->value)) ||
            !gbl_cpu_add_status_effect(unit, flag_mask, flags)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            return true;
        }
        if (!gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                               true)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }

    if ((opcode & UINT16_C(0xFC00)) == UINT16_C(0x4400)) {
        const uint8_t operation = (uint8_t)((opcode >> 8u) & 3u);
        const uint8_t source = (uint8_t)((opcode >> 3u) & 15u);
        const uint8_t destination =
            (uint8_t)((opcode & 7u) | ((opcode >> 4u) & 8u));

        if (operation != 3u) {
            const uint32_t right = gbl_cpu_read_register(
                cpu, source, instruction_address, GBL_CPU_PC_READ_NORMAL);
            const uint32_t left = gbl_cpu_read_register(
                cpu, destination, instruction_address, GBL_CPU_PC_READ_NORMAL);

            /* DDI0100I A7.1.6/.23/.44: low/low high forms are
             * unpredictable on ARMv4T, as is CMP with R15 as Rn.
             * In particular do not import ARMv6 CPY into this decoder. */
            if ((source < 8u && destination < 8u) ||
                (operation == 1u && destination == 15u)) {
                unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
                return true;
            }
            unit->kind = GBL_CPU_UNIT_DATA_PROCESSING;
            if (operation == 1u) {
                const gbl_arithmetic_result arithmetic = gbl_sub_flags(left, right);
                const uint32_t flags = gbl_cpu_nz_flags(arithmetic.value) |
                    (arithmetic.carry ? GBL_CPU_CPSR_C : 0u) |
                    (arithmetic.overflow ? GBL_CPU_CPSR_V : 0u);

                if (!gbl_cpu_add_status_effect(unit,
                        GBL_CPU_CPSR_N | GBL_CPU_CPSR_Z |
                        GBL_CPU_CPSR_C | GBL_CPU_CPSR_V, flags)) {
                    return false;
                }
            } else {
                const uint32_t value = operation == 0u ? left + right : right;

                if (destination == 15u) {
                    /* ADD/MOV retain T even for an even result. Only BX
                     * interworks; existing static refill guards still apply. */
                    return gbl_cpu_schedule_pc_write(unit, value, cpu->cpsr, false);
                }
                if (!gbl_cpu_add_literal_register_effect(
                        unit, destination, cpu->cpsr, value)) {
                    return false;
                }
            }
            return gbl_cpu_schedule_sequential_fetch(unit,
                                                      next_fetch_address, true);
        }
        if (operation == 3u) {
            uint32_t target_value;
            uint32_t target;
            bool thumb;

            if ((opcode & UINT16_C(0x0087)) != 0u) {
                unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
                return true;
            }
            target_value = gbl_cpu_read_register(
                cpu, source, instruction_address, GBL_CPU_PC_READ_NORMAL);
            thumb = (target_value & UINT32_C(1)) != 0u;
            target = target_value & ~UINT32_C(1);
            if (!thumb && (target & UINT32_C(2)) != 0u) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                return true;
            }
            return gbl_cpu_schedule_branch(unit, target, thumb);
        }
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }

    if ((opcode & UINT16_C(0xF000)) == UINT16_C(0xD000)) {
        const uint8_t condition = (uint8_t)((opcode >> 8u) & 15u);

        if (condition == 14u) {
            unit->kind = GBL_CPU_UNIT_UNDEFINED;
            return true;
        }
        if (condition == 15u) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            return true;
        }
        if (!gbl_cpu_condition_passed(condition, cpu->cpsr)) {
            unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
            if (!gbl_cpu_schedule_sequential_fetch(unit,
                                                   next_fetch_address, true)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        }
        {
            uint32_t offset = opcode & UINT16_C(0x00FF);

            if ((offset & UINT32_C(0x80)) != 0u) {
                offset |= UINT32_C(0xFFFFFF00);
            }
            offset <<= 1u;
            return gbl_cpu_schedule_branch(
                unit, instruction_address + UINT32_C(4) + offset, true);
        }
    }

    if ((opcode & UINT16_C(0xF800)) == UINT16_C(0xE000)) {
        uint32_t offset = opcode & UINT16_C(0x07FF);

        if ((offset & UINT32_C(0x400)) != 0u) {
            offset |= UINT32_C(0xFFFFF800);
        }
        offset <<= 1u;
        return gbl_cpu_schedule_branch(
            unit, instruction_address + UINT32_C(4) + offset, true);
    }

    if ((opcode & UINT16_C(0xF800)) == UINT16_C(0x4800)) {
        const uint8_t destination = (uint8_t)((opcode >> 8u) & 7u);
        const uint32_t base = gbl_cpu_read_register(
            cpu, (uint8_t)15u, instruction_address,
            GBL_CPU_PC_READ_THUMB_ALIGNED_ADDRESS);
        const uint32_t address =
            base + ((uint32_t)(opcode & UINT16_C(0x00FF)) << 2u);

        if (!gbl_cpu_prepare_thumb_data_transfer(
                unit, address, (uint8_t)GBL_CPU_WORD_WIDTH, true,
                destination, 0u, false, false, cpu->cpsr,
                next_fetch_address)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }

    if ((opcode & UINT16_C(0xF000)) == UINT16_C(0x5000)) {
        const uint8_t operation = (uint8_t)((opcode >> 9u) & 7u);
        const uint8_t offset_register = (uint8_t)((opcode >> 6u) & 7u);
        const uint8_t base_register = (uint8_t)((opcode >> 3u) & 7u);
        const uint8_t data_register = (uint8_t)(opcode & 7u);
        const bool load = operation >= 3u;
        const bool signed_byte = operation == 3u;
        const bool signed_halfword = operation == 7u;
        const uint8_t width = (operation == 0u || operation == 4u)
            ? (uint8_t)GBL_CPU_WORD_WIDTH
            : (operation == 1u || operation == 5u || operation == 7u)
                ? (uint8_t)GBL_CPU_HALF_WIDTH
                : 1u;
        /* Snapshot both address operands and the store source before the
         * result/effect records can commit any low-register destination. */
        const uint32_t base = cpu->r0_7[base_register];
        const uint32_t offset = cpu->r0_7[offset_register];
        const uint32_t store_value = cpu->r0_7[data_register];

        if (!gbl_cpu_prepare_thumb_data_transfer(
                unit, base + offset, width, load, data_register,
                store_value, signed_byte, signed_halfword, cpu->cpsr,
                next_fetch_address)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }

    if ((opcode & UINT16_C(0xE000)) == UINT16_C(0x6000)) {
        const bool byte = (opcode & UINT16_C(0x1000)) != 0u;
        const bool load = (opcode & UINT16_C(0x0800)) != 0u;
        const uint8_t destination = (uint8_t)(opcode & 7u);
        const uint8_t base_register = (uint8_t)((opcode >> 3u) & 7u);
        const uint8_t width = byte ? 1u : (uint8_t)GBL_CPU_WORD_WIDTH;
        uint32_t offset = (uint32_t)((opcode >> 6u) & UINT16_C(0x001F));
        uint32_t address;

        if (!byte) {
            offset <<= 2u;
        }
        address = cpu->r0_7[base_register] + offset;
        if (!gbl_cpu_prepare_thumb_data_transfer(
                unit, address, width, load, destination,
                load ? 0u : cpu->r0_7[destination], false, false,
                cpu->cpsr, next_fetch_address)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }

    if ((opcode & UINT16_C(0xF000)) == UINT16_C(0x8000)) {
        const bool load = (opcode & UINT16_C(0x0800)) != 0u;
        const uint8_t destination = (uint8_t)(opcode & 7u);
        const uint8_t base_register = (uint8_t)((opcode >> 3u) & 7u);
        const uint32_t offset =
            (uint32_t)((opcode >> 6u) & UINT16_C(0x001F)) << 1u;
        const uint32_t base = cpu->r0_7[base_register];
        const uint32_t store_value = cpu->r0_7[destination];

        if (!gbl_cpu_prepare_thumb_data_transfer(
                unit, base + offset, (uint8_t)GBL_CPU_HALF_WIDTH, load,
                destination, store_value, false, false, cpu->cpsr,
                next_fetch_address)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }

    if ((opcode & UINT16_C(0xF000)) == UINT16_C(0x9000)) {
        const bool load = (opcode & UINT16_C(0x0800)) != 0u;
        const uint8_t destination = (uint8_t)((opcode >> 8u) & 7u);
        const uint8_t base_register = (uint8_t)13u;
        const uint32_t offset =
            (uint32_t)(opcode & UINT16_C(0x00FF)) << 2u;
        const uint32_t base = gbl_cpu_read_register(
            cpu, base_register, instruction_address, GBL_CPU_PC_READ_NORMAL);
        const uint32_t store_value = cpu->r0_7[destination];

        if (!gbl_cpu_prepare_thumb_data_transfer(
                unit, base + offset, (uint8_t)GBL_CPU_WORD_WIDTH, load,
                destination, store_value, false, false, cpu->cpsr,
                next_fetch_address)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }

    if ((opcode & UINT16_C(0xF000)) == UINT16_C(0xA000)) {
        const bool use_sp = (opcode & UINT16_C(0x0800)) != 0u;
        const uint8_t destination = (uint8_t)((opcode >> 8u) & 7u);
        const uint8_t base_register = use_sp ? (uint8_t)13u : (uint8_t)15u;
        const uint32_t offset =
            (uint32_t)(opcode & UINT16_C(0x00FF)) << 2u;
        const gbl_cpu_pc_read_context pc_context = use_sp
            ? GBL_CPU_PC_READ_NORMAL
            : GBL_CPU_PC_READ_THUMB_ALIGNED_ADDRESS;
        const uint32_t base = gbl_cpu_read_register(
            cpu, base_register, instruction_address, pc_context);

        unit->kind = GBL_CPU_UNIT_DATA_PROCESSING;
        if (!gbl_cpu_add_literal_register_effect(
                unit, destination, cpu->cpsr, base + offset) ||
            !gbl_cpu_schedule_sequential_fetch(
                unit, next_fetch_address, true)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }

    if ((opcode & UINT16_C(0xFF00)) == UINT16_C(0xB000)) {
        const bool subtract = (opcode & UINT16_C(0x0080)) != 0u;
        const uint32_t offset =
            (uint32_t)(opcode & UINT16_C(0x007F)) << 2u;
        const uint32_t base = gbl_cpu_read_register(
            cpu, (uint8_t)13u, instruction_address,
            GBL_CPU_PC_READ_NORMAL);
        const uint32_t result = subtract ? base - offset : base + offset;

        unit->kind = GBL_CPU_UNIT_DATA_PROCESSING;
        if (!gbl_cpu_add_literal_register_effect(
                unit, (uint8_t)13u, cpu->cpsr, result) ||
            !gbl_cpu_schedule_sequential_fetch(
                unit, next_fetch_address, true)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }

    if ((opcode & UINT16_C(0xF600)) == UINT16_C(0xB400)) {
        const bool load = (opcode & UINT16_C(0x0800)) != 0u;
        const bool extra_register = (opcode & UINT16_C(0x0100)) != 0u;
        const uint8_t register_list = (uint8_t)opcode;

        if (!gbl_cpu_prepare_thumb_multiple_transfer(
                cpu, unit, next_fetch_address, (uint8_t)13u, register_list,
                load, true, extra_register)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }

    if ((opcode & UINT16_C(0xF000)) == UINT16_C(0xC000)) {
        const bool load = (opcode & UINT16_C(0x0800)) != 0u;
        const uint8_t base_register = (uint8_t)((opcode >> 8u) & 7u);
        const uint8_t register_list = (uint8_t)opcode;

        if (!gbl_cpu_prepare_thumb_multiple_transfer(
                cpu, unit, next_fetch_address, base_register, register_list,
                load, false, false)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }

    unit->kind = GBL_CPU_UNIT_UNDEFINED;
    return true;
}

static bool gbl_cpu_decode_arm_block_transfer(
    const gbl_cpu_state *cpu, gbl_cpu_unit *unit,
    uint32_t next_fetch_address)
{
    const uint32_t opcode = unit->opcode;
    const bool preindexed = (opcode & UINT32_C(0x01000000)) != 0u;
    const bool add_offset = (opcode & UINT32_C(0x00800000)) != 0u;
    const bool user_bank = (opcode & UINT32_C(0x00400000)) != 0u;
    const bool writeback = (opcode & UINT32_C(0x00200000)) != 0u;
    const bool load = (opcode & UINT32_C(0x00100000)) != 0u;
    const uint8_t base_register =
        (uint8_t)((opcode >> 16u) & UINT32_C(0x0F));
    const uint16_t register_list = (uint16_t)opcode;
    const bool empty_list = register_list == 0u;
    const uint16_t effective_register_list =
        empty_list ? UINT16_C(0x8000) : register_list;
    const bool pc_in_list =
        (effective_register_list & UINT16_C(0x8000)) != 0u;
    const bool base_in_list =
        (effective_register_list &
         (uint16_t)(UINT16_C(1) << base_register)) != 0u;
    uint32_t transfer_count = 0u;
    uint32_t span;
    uint32_t writeback_span;
    uint32_t base;
    uint32_t address;
    uint32_t updated_base;
    uint32_t user_bank_cpsr;
    uint32_t restored_cpsr = 0u;
    size_t spsr_index = 0u;
    bool store_user_bank;
    bool load_user_bank;
    uint8_t pc_result_index = UINT8_MAX;
    uint8_t first_register = UINT8_MAX;
    uint8_t register_index;

    if ((opcode & UINT32_C(0x0E000000)) != UINT32_C(0x08000000)) {
        return false;
    }
    if (!gbl_cpu_condition_passed((uint8_t)(opcode >> 28u), cpu->cpsr)) {
        unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
        if (!gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                               false)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }
    if (base_register == 15u) {
        unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
        return true;
    }
    /* DDI0100I A5.4 calls an empty list UNPREDICTABLE. The selected GBA ARMv4
     * policy is GBATEK 3.06 §ARM block transfers: `effective_register_list`
     * treats it as one PC transfer and the base adjusts by +/-0x40. The data
     * address follows the normal first-word P/U formula for that one PC slot;
     * this is an explicit model policy, not a claim of physical measurement. */
    user_bank_cpsr =
        (cpu->cpsr & ~GBL_CPU_CPSR_MODE_MASK) | UINT32_C(0x10);
    store_user_bank = user_bank && !load;
    load_user_bank = user_bank && load && !pc_in_list;
    if (user_bank) {
        const uint32_t mode = cpu->cpsr & GBL_CPU_CPSR_MODE_MASK;

        /* ARM ARM DDI0100I A4.1.21/A4.1.22/A4.1.98 defines the S-bit form
         * restrictions: User/System execution is unpredictable, and the
         * User-bank forms require W=0. ARM7TDMI DDI0029G §2.5 identifies User
         * as the sole nonprivileged mode; §2.6.1 confirms System shares the
         * User registers and describes the core's bank topology. Its Table
         * 1-2 distinguishes LDM^PC as “restore CPSR” from LDM^/STM^ as
         * “user registers,” but does not restate those mode restrictions.
         * Thus DDI0100I supplies form legality while DDI0029G cross-checks
         * ARM7TDMI mode and bank identity. LDM (3), selected by S=1 and PC in
         * the list, restores the current mode's captured SPSR after its loads. */
        if (mode == UINT32_C(0x10) || mode == UINT32_C(0x1F) ||
            (writeback && (!load || !pc_in_list))) {
            unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
            return true;
        }
        if (load && pc_in_list) {
            if (!gbl_cpu_spsr_index(cpu->cpsr, &spsr_index)) {
                unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
                return true;
            }
            restored_cpsr = cpu->spsr[spsr_index];
            if (!gbl_cpu_mode_valid(restored_cpsr)) {
                unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
                return true;
            }
        }
    }

    base = gbl_cpu_read_register(cpu, base_register,
                                 unit->instruction_address,
                                 GBL_CPU_PC_READ_NORMAL);
    for (register_index = 0u; register_index < 16u; ++register_index) {
        if ((effective_register_list &
             (uint16_t)(UINT16_C(1) << register_index)) != 0u) {
            if (first_register == UINT8_MAX) {
                first_register = register_index;
            }
            transfer_count++;
        }
    }
    span = transfer_count * UINT32_C(4);
    writeback_span = empty_list ? UINT32_C(0x40) : span;
    address = add_offset
                  ? base + (preindexed ? UINT32_C(4) : UINT32_C(0))
                  : base - span +
                        (preindexed ? UINT32_C(0) : UINT32_C(4));
    updated_base = add_offset ? base + writeback_span
                              : base - writeback_span;

    unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
    unit->multiple_transfer = true;
    unit->restore_cpsr_from_spsr = user_bank && load && pc_in_list;
    for (register_index = 0u; register_index < 16u; ++register_index) {
        const uint16_t register_bit =
            (uint16_t)(UINT16_C(1) << register_index);

        if ((effective_register_list & register_bit) != 0u) {
            const uint32_t bus_address = address & ~UINT32_C(3);

            if (!gbl_cpu_data_span_valid(
                    bus_address, (uint8_t)GBL_CPU_WORD_WIDTH)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                return true;
            }
            if (load) {
                uint8_t result_index;

                if (!gbl_cpu_add_data_read_slot(
                        unit, bus_address, (uint8_t)GBL_CPU_WORD_WIDTH, 0u,
                        false, &result_index)) {
                    unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                    return true;
                }
                if (register_index == 15u) {
                    pc_result_index = result_index;
                } else if (!gbl_cpu_add_result_register_effect(
                               unit, register_index,
                               load_user_bank ? user_bank_cpsr : cpu->cpsr,
                               result_index)) {
                    unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                    return true;
                }
            } else {
                const gbl_cpu_pc_read_context pc_context =
                    register_index == 15u
                        ? GBL_CPU_PC_READ_STORE_SOURCE
                        : GBL_CPU_PC_READ_NORMAL;
                uint32_t store_value = gbl_cpu_read_register_in_bank(
                    cpu, register_index,
                    store_user_bank ? user_bank_cpsr : cpu->cpsr,
                    unit->instruction_address, pc_context);

                if (writeback && base_in_list &&
                    register_index == base_register &&
                    register_index != first_register) {
                    /* GBATEK's ARMv4 policy stores the final base value when
                     * Rn is present after the first transfer slot. */
                    store_value = updated_base;
                }

                if (!gbl_cpu_add_data_write_slot(
                        unit, bus_address,
                        (uint8_t)GBL_CPU_WORD_WIDTH, store_value)) {
                    unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                    return true;
                }
            }
            address += UINT32_C(4);
        }
    }
    /* DDI0029G section 6.1 says SEQ is pipelined one cycle ahead. In Tables
     * 6-12/6-13, row 1's N applies to transfer 0 and later S rows to following
     * data addresses. */
    {
        uint8_t slot_index;

        for (slot_index = 0u; slot_index < unit->data_slot_count;
             ++slot_index) {
            unit->data_slots[slot_index].access_class =
                slot_index == 0u ? GBL_BUS_CLASS_NONSEQUENTIAL
                                 : GBL_BUS_CLASS_SEQUENTIAL;
        }
    }
    unit->post_data_internal_cycles = load ? (uint8_t)1u : 0u;
    unit->post_data_pipeline_cycles =
        load && pc_result_index != UINT8_MAX ? (uint8_t)1u : 0u;
    if (unit->restore_cpsr_from_spsr &&
        !gbl_cpu_add_status_effect(unit, UINT32_MAX, restored_cpsr)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }
    /* The ARMv4/GBA rule suppresses the writeback effect for LDM when Rn is
     * loaded from the list. The register-list load itself still commits. */
    if (writeback && !(load && base_in_list) &&
        !gbl_cpu_add_literal_register_effect(
            unit, base_register, cpu->cpsr, updated_base)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }
    if ((load && pc_result_index != UINT8_MAX &&
         !gbl_cpu_schedule_result_refill(
             unit, pc_result_index,
             unit->restore_cpsr_from_spsr &&
                 (restored_cpsr & GBL_CPU_CPSR_T) != 0u)) ||
        (!(load && pc_result_index != UINT8_MAX) &&
         !gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                            false))) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
    } else if (!load) {
        /* ARM7TDMI's STM cycle table signals an N follow-up fetch. */
        unit->fetch_class[0] = GBL_BUS_CLASS_NONSEQUENTIAL;
    }
    return true;
}

/* The pre-decode planners start from a zeroed unit because they increment the
 * slot counts and read the flags gbl_cpu_decode would otherwise zero. The
 * decode path zeroes the unit itself, so only those planners need this. Every
 * caller passes the address of a stack unit, so the pointer is non-null. */
static void gbl_cpu_unit_reset(gbl_cpu_unit *unit)
{
    *unit = (gbl_cpu_unit){ 0 };
}

static bool gbl_cpu_decode(gbl_machine *machine, gbl_cpu_unit *unit)
{
    const gbl_cpu_state *cpu = &machine->cpu;
    const uint32_t opcode = cpu->pipeline[0].opcode;
    const bool thumb = (cpu->cpsr & GBL_CPU_CPSR_T) != 0u;
    uint32_t next_fetch_address;

    if (unit == NULL) {
        return false;
    }
    *unit = (gbl_cpu_unit){ 0 };
    unit->instruction_address = cpu->execution_address;
    unit->opcode = opcode;

    if (gbl_cpu_pipeline_is_empty(cpu)) {
        if (cpu->next_fetch_sequential ||
            !gbl_cpu_fetch_address_valid(
                cpu->execution_address,
                thumb ? (uint8_t)GBL_CPU_HALF_WIDTH
                      : (uint8_t)GBL_CPU_WORD_WIDTH)) {
            return false;
        }
        unit->kind = GBL_CPU_UNIT_REFILL;
        return gbl_cpu_schedule_refill(unit, cpu->execution_address, thumb);
    }
    if (!gbl_cpu_pipeline_is_ready(cpu)) {
        return false;
    }
    if (gbl_cpu_pipeline_is_arm_sequential_wrap(cpu) ||
        gbl_cpu_pipeline_is_thumb_sequential_wrap(cpu)) {
        /* DDI0100I A2.7.1 classifies sequential address overflow as
         * unpredictable. Keep only the internally generated ARM/Thumb refill
         * pair valid, then stop before any instruction, cycle, or trace effect
         * at that boundary. */
        unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
        return true;
    }
    if (!gbl_cpu_next_sequential_address(cpu, thumb, &next_fetch_address)) {
        unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        return true;
    }

    /* ARM conditions 0-14 annul the whole instruction when false. Resolve
     * that before any operand, encoding or extension classification so a
     * failed conditional instruction retires as its sequential no-op. Keep
     * condition 1111 outside this rule: its explicit NV/extension reporting
     * policy is handled below. */
    if (!thumb && (opcode >> 28u) != UINT32_C(0x0F) &&
        !gbl_cpu_condition_passed((uint8_t)(opcode >> 28u), cpu->cpsr)) {
        unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
        if (!gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                               false)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
        }
        return true;
    }

    /* Recognize allocated later encodings before general ARMv4 NV. The
     * distinction is project reporting policy, not execution on ARM7TDMI. */
    if (!thumb && gbl_cpu_is_arm_extension(opcode)) {
        unit->kind = GBL_CPU_UNIT_LATER_ARCHITECTURE;
        return true;
    }
    if ((opcode >> 28u) == UINT32_C(0x0F)) {
        unit->kind = GBL_CPU_UNIT_UNPREDICTABLE;
        return true;
    }
    if (!thumb && gbl_cpu_is_arm_undefined_space(opcode)) {
        if (!gbl_cpu_condition_passed((uint8_t)(opcode >> 28u),
                                      cpu->cpsr)) {
            unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
            if (!gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                   false)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        }
        unit->kind = GBL_CPU_UNIT_UNDEFINED;
        return gbl_cpu_finalize_decoded(unit, true);
    }
    if (thumb) {
        return gbl_cpu_finalize_decoded(
            unit, gbl_cpu_decode_thumb(machine, unit, next_fetch_address));
    }
    if (gbl_cpu_is_arm_psr_transfer(opcode)) {
        return gbl_cpu_finalize_decoded(
            unit, gbl_cpu_decode_arm_psr_transfer(cpu, unit,
                                                  next_fetch_address));
    }
    if ((opcode & UINT32_C(0x0F000000)) == UINT32_C(0x0F000000)) {
        if (!gbl_cpu_condition_passed((uint8_t)(opcode >> 28u), cpu->cpsr)) {
            unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
            if (!gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                   false)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        }
        return gbl_cpu_dispatch_swi(machine, unit,
                                    (opcode >> 16u) & UINT32_C(0xFF),
                                    next_fetch_address, false);
    }
    if ((opcode & UINT32_C(0x0E000000)) == UINT32_C(0x0C000000) ||
        (opcode & UINT32_C(0x0F000000)) == UINT32_C(0x0E000000)) {
        if (!gbl_cpu_condition_passed((uint8_t)(opcode >> 28u), cpu->cpsr)) {
            unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
            if (!gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                   false)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        }
        return gbl_cpu_schedule_exception(unit, GBL_EXCEPTION_COPROCESSOR);
    }

    if ((opcode & UINT32_C(0x0FFFFFF0)) == UINT32_C(0x012FFF10)) {
        const uint8_t source = (uint8_t)(opcode & UINT32_C(0x0F));
        uint32_t target_value;
        uint32_t target;
        bool target_thumb;

        if (!gbl_cpu_condition_passed((uint8_t)(opcode >> 28u), cpu->cpsr)) {
            unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
            if (!gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                   false)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        }
        target_value = gbl_cpu_read_register(
            cpu, source, unit->instruction_address,
            GBL_CPU_PC_READ_NORMAL);
        target_thumb = (target_value & UINT32_C(1)) != 0u;
        target = target_value & ~UINT32_C(1);
        if (!target_thumb && (target & UINT32_C(2)) != 0u) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            return true;
        }
        return gbl_cpu_schedule_branch(unit, target, target_thumb);
    }

    if ((opcode & UINT32_C(0x0E000000)) == UINT32_C(0x0A000000)) {
        uint32_t offset = opcode & UINT32_C(0x00FFFFFF);
        const bool link = (opcode & UINT32_C(0x01000000)) != 0u;

        if (!gbl_cpu_condition_passed((uint8_t)(opcode >> 28u), cpu->cpsr)) {
            unit->kind = GBL_CPU_UNIT_SEQUENTIAL;
            if (!gbl_cpu_schedule_sequential_fetch(unit, next_fetch_address,
                                                   false)) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            }
            return true;
        }
        if ((offset & UINT32_C(0x00800000)) != 0u) {
            offset |= UINT32_C(0xFF000000);
        }
        offset <<= 2u;
        if (link) {
            if (!gbl_cpu_add_literal_register_effect(
                    unit, (uint8_t)14u, cpu->cpsr,
                    unit->instruction_address + UINT32_C(4))) {
                unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
                return true;
            }
        }
        return gbl_cpu_schedule_branch(
            unit, unit->instruction_address + UINT32_C(8) + offset, false);
    }
    if (gbl_cpu_decode_arm_subword_transfer(cpu, unit,
                                           next_fetch_address)) {
        return gbl_cpu_finalize_decoded(unit, true);
    }
    if (gbl_cpu_decode_arm_swap(cpu, unit, next_fetch_address)) {
        return gbl_cpu_finalize_decoded(unit, true);
    }
    if (gbl_cpu_decode_arm_multiply(cpu, unit, next_fetch_address)) {
        return gbl_cpu_finalize_decoded(unit, true);
    }
    if (gbl_cpu_decode_arm_block_transfer(cpu, unit,
                                          next_fetch_address)) {
        return gbl_cpu_finalize_decoded(unit, true);
    }
    if ((opcode & UINT32_C(0x0C000000)) == 0u) {
        if (gbl_cpu_decode_data_processing(cpu, unit, next_fetch_address)) {
            return gbl_cpu_finalize_decoded(unit, true);
        }
    }
    /* ARMv4T Mode 2 has bit4 clear for register offsets. This region is
     * reserved in the exact-core encoding map, not a legal missing transfer. */
    if ((opcode & UINT32_C(0x0E000010)) == UINT32_C(0x06000010)) {
        unit->kind = GBL_CPU_UNIT_UNDEFINED;
        return gbl_cpu_finalize_decoded(unit, true);
    }
    if (gbl_cpu_decode_arm_single_transfer(cpu, unit, next_fetch_address)) {
        return gbl_cpu_finalize_decoded(unit, true);
    }

    unit->kind = GBL_CPU_UNIT_UNDEFINED;
    return gbl_cpu_finalize_decoded(unit, true);
}

static bool gbl_cpu_preflight(const gbl_machine *machine,
                              gbl_cpu_unit *unit,
                              uint64_t remaining_budget,
                              const gbl_time_operation operations[
                                  GBL_TIME_OPERATION_MAX],
                              size_t operation_count,
                              gbl_run_reason *reason)
{
    const bool has_data_access = unit->data_slot_count != 0u;
    const bool exception = unit->kind == GBL_CPU_UNIT_EXCEPTION;
    uint64_t expected_cost = 0u;
    uint64_t expected_bus_cycles = 0u;
    uint64_t expected_internal_cycles = 0u;
    uint64_t expected_pipeline_bus_cycles = 0u;
    bool result_seen[GBL_CPU_RESULT_SLOT_MAX] = { false };
    uint8_t index;

    if (reason == NULL) {
        return false;
    }
    *reason = GBL_RUN_REASON_NONE;
    if (unit->timing_prepared) {
        size_t expected_operation_count =
            (unit->internal_cycles != 0u ? 1u : 0u) +
            (unit->hle_internal_cycles != 0u ? 1u : 0u) +
            (size_t)unit->data_slot_count +
            (unit->post_data_internal_cycles != 0u ? 1u : 0u) +
            (size_t)unit->post_data_pipeline_cycles +
            (size_t)unit->fetch_count;
        size_t operation_index;

        expected_internal_cycles = (uint64_t)unit->internal_cycles +
                                   (uint64_t)unit->post_data_internal_cycles +
                                   unit->hle_internal_cycles;
        expected_pipeline_bus_cycles =
            (uint64_t)unit->post_data_pipeline_cycles;
        expected_bus_cycles = expected_pipeline_bus_cycles;
        if (unit->fetch_address_from_result &&
            !unit->fetch_target_projected) {
            *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
            return false;
        }
        if (operations == NULL || operation_count != expected_operation_count ||
            operation_count > GBL_TIME_OPERATION_MAX) {
            *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
            return false;
        }
        for (operation_index = 0u; operation_index < operation_count;
             ++operation_index) {
            const gbl_time_operation *operation =
                &operations[operation_index];

            if (operation->kind == GBL_TIME_OPERATION_BUS_READ ||
                operation->kind == GBL_TIME_OPERATION_BUS_WRITE) {
                if (operation->cycles == 0u ||
                    operation->cycles >
                        UINT64_MAX - expected_bus_cycles) {
                    *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
                    return false;
                }
                expected_bus_cycles += operation->cycles;
            } else if (operation->kind != GBL_TIME_OPERATION_INTERNAL) {
                *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
                return false;
            }
        }
        if (expected_internal_cycles > UINT64_MAX - expected_bus_cycles) {
            *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
            return false;
        }
        expected_cost = expected_bus_cycles + expected_internal_cycles;
    } else if (operation_count != 0u) {
        *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
        return false;
    } else if (unit->machine_quoted) {
        /* The direct path carried its eligibility quote in per-slot cycles.
         * Sum that quote instead of quoting the accesses again. Refuse an
         * over-capacity count before indexing the arrays. A symbolic loaded
         * refill has no stored quote (the direct path rejects it; a test-only
         * admit flag can relax that), so skip its unset slots exactly as
         * gbl_cpu_unit_cost did, rather than reading them. */
        const bool unresolved = unit->fetch_address_from_result &&
                                !unit->fetch_target_projected;

        if (unit->fetch_count > GBL_CPU_FETCH_SLOT_MAX ||
            unit->data_slot_count > GBL_CPU_DATA_SLOT_MAX) {
            *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
            return false;
        }
        expected_bus_cycles = unit->post_data_pipeline_cost;
        if (!unresolved) {
            for (index = 0u; index < unit->fetch_count; ++index) {
                if (unit->fetch_access_cycles[index] >
                    UINT64_MAX - expected_bus_cycles) {
                    *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
                    return false;
                }
                expected_bus_cycles += unit->fetch_access_cycles[index];
            }
        }
        for (index = 0u; index < unit->data_slot_count; ++index) {
            if (unit->data_access_cycles[index] >
                UINT64_MAX - expected_bus_cycles) {
                *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
                return false;
            }
            expected_bus_cycles += unit->data_access_cycles[index];
        }
        expected_internal_cycles = unit->internal_cycle_cost;
        expected_pipeline_bus_cycles = unit->post_data_pipeline_cost;
        if (expected_internal_cycles > UINT64_MAX - expected_bus_cycles) {
            *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
            return false;
        }
        expected_cost = expected_bus_cycles + expected_internal_cycles;
    } else if (!gbl_cpu_unit_cost(machine, unit, &expected_cost,
                                  &expected_bus_cycles,
                                  &expected_internal_cycles,
                                  &expected_pipeline_bus_cycles)) {
        *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
        return false;
    }
    if (unit->result_count > GBL_CPU_RESULT_SLOT_MAX ||
        unit->register_effect_count > GBL_CPU_REGISTER_EFFECT_MAX ||
        unit->status_effect_count > GBL_CPU_STATUS_EFFECT_MAX) {
        *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
        return false;
    }
    if (unit->cycle_cost > remaining_budget) {
        *reason = GBL_RUN_REASON_CYCLE_BUDGET;
        return false;
    }
    if (unit->cycle_cost > UINT64_MAX - machine->master_cycles) {
        *reason = GBL_RUN_REASON_COUNTER_OVERFLOW;
        return false;
    }
    if (unit->kind != GBL_CPU_UNIT_REFILL && !unit->asynchronous &&
        machine->cpu.retired_instructions == UINT64_MAX) {
        *reason = GBL_RUN_REASON_COUNTER_OVERFLOW;
        return false;
    }
    /* On the direct branch expected_cost is the eligibility quote itself, so
     * re-comparing unit->cycle_cost proves nothing. The overflow-checked sum
     * above and the per-field checks below are that branch's integrity check;
     * the timing-prepared and non-direct branches keep the strong equality. */
    if (((unit->timing_prepared || !unit->machine_quoted) &&
         unit->cycle_cost != expected_cost) ||
        unit->bus_cycle_cost != expected_bus_cycles ||
        unit->internal_cycle_cost != expected_internal_cycles ||
        unit->post_data_pipeline_cost != expected_pipeline_bus_cycles ||
        (unit->multiple_transfer &&
         ((unit->kind != GBL_CPU_UNIT_SEQUENTIAL &&
           unit->kind != GBL_CPU_UNIT_BRANCH) ||
          unit->internal_cycles != 0u || unit->data_slot_count == 0u ||
          unit->post_data_internal_cycles !=
              (unit->data_slots[0].operation == GBL_CPU_DATA_READ
                   ? 1u
                   : 0u) ||
          unit->post_data_pipeline_cycles !=
              (unit->data_slots[0].operation == GBL_CPU_DATA_READ &&
                       unit->fetch_address_from_result
                   ? 1u
                   : 0u) ||
          (unit->data_slots[0].operation == GBL_CPU_DATA_WRITE &&
           unit->fetch_address_from_result) ||
          (unit->data_slots[0].operation == GBL_CPU_DATA_READ &&
           !unit->fetch_address_from_result &&
           (unit->fetch_count != 1u ||
            unit->fetch_class[0] !=
                (machine->cpu.force_nonsequential_fetch
                     ? GBL_BUS_CLASS_NONSEQUENTIAL
                     : GBL_BUS_CLASS_SEQUENTIAL))) ||
          (unit->data_slots[0].operation == GBL_CPU_DATA_WRITE &&
           (unit->fetch_count != 1u ||
            unit->fetch_class[0] != GBL_BUS_CLASS_NONSEQUENTIAL)) ||
          unit->status_effect_count !=
              (unit->restore_cpsr_from_spsr ? 1u : 0u) ||
          (unit->restore_cpsr_from_spsr &&
           !gbl_cpu_spsr_return_shape_valid(unit)))) ||
        (!unit->multiple_transfer &&
         (unit->post_data_internal_cycles != 0u ||
          unit->post_data_pipeline_cycles != 0u)) ||
        (unit->fetch_address_from_result &&
         (unit->kind != GBL_CPU_UNIT_BRANCH ||
          (unit->changes_state && !unit->restore_cpsr_from_spsr) ||
          unit->fetch_count != (uint8_t)GBL_CPU_FETCH_SLOT_MAX ||
          unit->fetch_width !=
              (unit->thumb_state ? (uint8_t)GBL_CPU_HALF_WIDTH
                                 : (uint8_t)GBL_CPU_WORD_WIDTH) ||
          unit->internal_cycles != 0u ||
          unit->fetch_result_mask !=
              (unit->thumb_state ? ~UINT32_C(1) : ~UINT32_C(3)) ||
          !gbl_cpu_result_refill_shape_valid(unit) ||
          unit->fetch_result_addend[0] != 0u ||
          unit->fetch_result_addend[1] !=
              (uint32_t)unit->fetch_width ||
          (unit->restore_cpsr_from_spsr
               ? !gbl_cpu_spsr_return_shape_valid(unit)
               : (unit->changes_state ||
                  (unit->thumb_state && !unit->multiple_transfer))) ||
          unit->fetch_class[0] != GBL_BUS_CLASS_NONSEQUENTIAL ||
          unit->fetch_class[1] != GBL_BUS_CLASS_SEQUENTIAL)) ||
        (unit->restore_cpsr_from_spsr &&
         (!unit->multiple_transfer || !unit->fetch_address_from_result)) ||
        (exception &&
         (unit->fetch_count != 0u || unit->internal_cycles != 1u ||
          has_data_access || unit->exception_kind <= GBL_EXCEPTION_NONE ||
          unit->exception_kind > GBL_EXCEPTION_COPROCESSOR)) ||
        (!exception &&
         (unit->kind != GBL_CPU_UNIT_HLE_IRQ_RETURN &&
          (unit->fetch_count == 0u ||
           (!unit->fetch_address_from_result &&
            !gbl_cpu_fetch_address_valid(unit->fetch_address[0],
                                         unit->fetch_width))))) ||
        (exception && unit->fetch_address_from_result) ||
        (exception && (unit->result_count != 0u ||
                       unit->register_effect_count != 0u ||
                       unit->status_effect_count != 0u))) {
        *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
        return false;
    }
    for (index = 0u; index < unit->fetch_count; ++index) {
        if ((!unit->fetch_address_from_result &&
             !gbl_cpu_fetch_address_valid(unit->fetch_address[index],
                                          unit->fetch_width)) ||
            (unit->fetch_class[index] != GBL_BUS_CLASS_NONSEQUENTIAL &&
             unit->fetch_class[index] != GBL_BUS_CLASS_SEQUENTIAL)) {
            *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
            return false;
        }
    }
    for (index = 0u; index < unit->data_slot_count; ++index) {
        const gbl_cpu_data_slot *slot = &unit->data_slots[index];

        if (!gbl_cpu_data_span_valid(slot->address, slot->width)) {
            *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
            return false;
        }
        if (unit->multiple_transfer &&
            (slot->width != (uint8_t)GBL_CPU_WORD_WIDTH ||
             slot->access_class !=
                 (index == 0u ? GBL_BUS_CLASS_NONSEQUENTIAL
                              : GBL_BUS_CLASS_SEQUENTIAL) ||
             slot->rotate_word_read || slot->rotate_halfword_read ||
             slot->sign_extend_byte_read ||
             slot->sign_extend_halfword_read)) {
            *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
            return false;
        }
        if (slot->access_class != GBL_BUS_CLASS_NONSEQUENTIAL &&
            slot->access_class != GBL_BUS_CLASS_SEQUENTIAL) {
            *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
            return false;
        }
        if (slot->operation == GBL_CPU_DATA_READ) {
            const unsigned int transform_count =
                (slot->rotate_word_read ? 1u : 0u) +
                (slot->rotate_halfword_read ? 1u : 0u) +
                (slot->sign_extend_byte_read ? 1u : 0u) +
                (slot->sign_extend_halfword_read ? 1u : 0u);

            if (slot->result_index >= unit->result_count ||
                result_seen[slot->result_index] || transform_count > 1u ||
                (slot->rotate_word_read && slot->width !=
                                                (uint8_t)GBL_CPU_WORD_WIDTH) ||
                (slot->rotate_halfword_read && slot->width !=
                                                    (uint8_t)GBL_CPU_HALF_WIDTH) ||
                (slot->sign_extend_byte_read && slot->width != 1u) ||
                (slot->sign_extend_halfword_read && slot->width !=
                                                        (uint8_t)GBL_CPU_HALF_WIDTH)) {
                *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
                return false;
            }
            result_seen[slot->result_index] = true;
        } else if (slot->operation == GBL_CPU_DATA_WRITE) {
            if (slot->result_index != UINT8_MAX ||
                slot->rotate_word_read || slot->rotate_halfword_read ||
                slot->sign_extend_byte_read ||
                slot->sign_extend_halfword_read) {
                *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
                return false;
            }
        } else {
            *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
            return false;
        }
    }
    for (index = 0u; index < unit->result_count; ++index) {
        if (!result_seen[index]) {
            *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
            return false;
        }
    }
    if (unit->fetch_address_from_result &&
        !result_seen[unit->fetch_result_index]) {
        *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
        return false;
    }
    for (index = 0u; index < unit->register_effect_count; ++index) {
        const gbl_cpu_register_effect *effect =
            &unit->register_effects[index];

        if (effect->register_index >= 15u ||
            !gbl_cpu_mode_valid(effect->bank_cpsr) ||
            (effect->from_result
                 ? effect->result_index >= unit->result_count
                 : effect->result_index != UINT8_MAX)) {
            *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
            return false;
        }
    }
    for (index = 0u; index < unit->status_effect_count; ++index) {
        if (unit->status_effects[index].mask == 0u ||
            (unit->status_effects[index].spsr_index != UINT8_MAX &&
             unit->status_effects[index].spsr_index >= 5u)) {
            *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
            return false;
        }
    }
    return true;
}

/* direct is NULL on the preview path, and the unit's audio stage on the
 * direct path. */
static bool gbl_cpu_fetch_unit(gbl_machine *machine,
                               gbl_audio_stage *direct,
                               gbl_cpu_unit *unit,
                               gbl_cpu_pipeline_entry fetched[2],
                               const gbl_run_options *options,
                               gbl_trace_record trace_records[
                                   GBL_CPU_TRACE_UNIT_RECORD_MAX],
                               size_t *trace_record_count)
{
    const uint64_t saved_cycles = machine->master_cycles;
    const uint32_t saved_open_bus = machine->open_bus;
    uint8_t index;

    for (index = 0u; index < unit->fetch_count; ++index) {
        uint32_t fetch_address = unit->fetch_address[index];

        if (unit->fetch_address_from_result) {
            /* Preflight proves this ARM-word or Thumb-halfword mask/addend
             * form yields aligned requests. Unsigned addition intentionally
             * wraps the second refill at 2^32. */
            fetch_address =
                (unit->results[unit->fetch_result_index] &
                 unit->fetch_result_mask) + unit->fetch_result_addend[index];
            unit->fetch_address[index] = fetch_address;
            if (index == 0u && unit->kind == GBL_CPU_UNIT_BRANCH) {
                unit->branch_target = fetch_address;
            }
        }
        const gbl_bus_result result =
            direct != NULL
                ? gbl_bus_direct_access_quoted(
                      machine, GBL_BUS_DIRECTION_READ, GBL_BUS_ROLE_FETCH,
                      fetch_address, unit->fetch_width,
                      unit->fetch_class[index], 0u,
                      unit->fetch_access_cycles[index], direct)
                : gbl_bus_read_fetch(machine, fetch_address,
                                     unit->fetch_width,
                                     unit->fetch_class[index]);

        if (result.status != GBL_BUS_STATUS_OK) {
            /* Bus reads only affect time and the open-bus latch. Restore both
             * if an unexpected checked-bus error interrupts this unit. */
            machine->master_cycles = saved_cycles;
            machine->open_bus = saved_open_bus;
            return false;
        }
        fetched[index].address = fetch_address;
        fetched[index].opcode = result.value;
        fetched[index].width = unit->fetch_width;
        fetched[index].valid = true;
        {
            gbl_trace_record record = { 0 };

            record.guest_cycle = machine->master_cycles;
            record.category = GBL_TRACE_BUS;
            record.instruction_address = unit->instruction_address;
            record.opcode = unit->kind == GBL_CPU_UNIT_REFILL
                                ? 0u
                                : unit->opcode;
            record.address = fetch_address;
            record.value = result.value;
            record.width = unit->fetch_width;
            record.access_class = result.access_class;
            record.bus_outcome = result.outcome;
            if (!gbl_cpu_trace_stage(options, trace_records,
                                     trace_record_count, record)) {
                machine->master_cycles = saved_cycles;
                machine->open_bus = saved_open_bus;
                return false;
            }
        }
    }
    return true;
}

static bool gbl_cpu_ranges_overlap(const void *left, size_t left_size,
                                   const void *right, size_t right_size)
{
    const uintptr_t left_start = (uintptr_t)left;
    const uintptr_t right_start = (uintptr_t)right;
    const uintptr_t left_span = (uintptr_t)left_size;
    const uintptr_t right_span = (uintptr_t)right_size;

    if (left_start > UINTPTR_MAX - left_span ||
        right_start > UINTPTR_MAX - right_span) {
        return true;
    }
    return left_start < right_start + right_span &&
           right_start < left_start + left_span;
}

static bool gbl_cpu_trace_options_valid(const gbl_machine *machine,
                                        const gbl_run_options *options,
                                        const gbl_run_result *result)
{
    const uint32_t mask = options->category_mask;
    const gbl_trace_buffer *trace = options->trace_buffer;
    size_t records_size;

    if ((mask & ~GBL_TRACE_CATEGORY_MASK) != 0u) {
        return false;
    }
    if (mask == 0u) {
        return true;
    }
    if (trace == NULL ||
        gbl_cpu_ranges_overlap(trace, sizeof(*trace), machine,
                              sizeof(*machine)) ||
        gbl_cpu_ranges_overlap(trace, sizeof(*trace), result,
                              sizeof(*result)) ||
        gbl_cpu_ranges_overlap(trace, sizeof(*trace), options,
                              sizeof(*options)) ||
        gbl_cpu_ranges_overlap(trace, sizeof(*trace), machine->rom,
                              machine->rom_length) ||
        trace->count > trace->capacity ||
        trace->capacity > SIZE_MAX / sizeof(*trace->records)) {
        return false;
    }
    records_size = trace->capacity * sizeof(*trace->records);
    if (records_size == 0u) {
        return true;
    }
    if (trace->records == NULL ||
        (uintmax_t)records_size > (uintmax_t)UINTPTR_MAX ||
        (uintptr_t)trace->records >
            UINTPTR_MAX - (uintptr_t)records_size ||
        gbl_cpu_ranges_overlap(trace, sizeof(*trace), trace->records,
                              records_size) ||
        gbl_cpu_ranges_overlap(trace->records, records_size, machine,
                              sizeof(*machine)) ||
        gbl_cpu_ranges_overlap(trace->records, records_size, result,
                              sizeof(*result)) ||
        gbl_cpu_ranges_overlap(trace->records, records_size, options,
                              sizeof(*options)) ||
        gbl_cpu_ranges_overlap(trace->records, records_size, machine->rom,
                              machine->rom_length)) {
        return false;
    }
    return true;
}

static size_t gbl_cpu_trace_required_records(const gbl_cpu_unit *unit,
                                             uint32_t category_mask)
{
    size_t records = 0u;

    if (unit->kind != GBL_CPU_UNIT_REFILL && !unit->asynchronous &&
        (category_mask & (uint32_t)GBL_TRACE_INSTRUCTION) != 0u) {
        records++;
    }
    if ((category_mask & (uint32_t)GBL_TRACE_BUS) != 0u) {
        records += (size_t)unit->fetch_count;
        records += (size_t)unit->data_slot_count;
    }
    if (unit->kind == GBL_CPU_UNIT_EXCEPTION &&
        (category_mask & (uint32_t)GBL_TRACE_EXCEPTION) != 0u) {
        records++;
    }
    return records;
}

static bool gbl_cpu_trace_preflight(const gbl_run_options *options,
                                    size_t required_records,
                                    gbl_run_reason *reason)
{
    const gbl_trace_buffer *trace = options->trace_buffer;

    if (reason == NULL) {
        return false;
    }
    if (required_records == 0u) {
        return true;
    }
    if (trace == NULL ||
        required_records > trace->capacity - trace->count ||
        (uint64_t)required_records >
            UINT64_MAX - trace->next_sequence) {
        *reason = GBL_RUN_REASON_TRACE_OUTPUT_FULL;
        return false;
    }
    return true;
}

static bool gbl_cpu_audio_capture_arguments_valid(
    const gbl_machine *machine, const gbl_run_options *options,
    const gbl_run_result *result, const gbl_audio_capture *capture,
    const uint8_t *staging, size_t staging_capacity,
    uint64_t capture_end_cycle)
{
    const gbl_trace_buffer *trace = options->trace_buffer;

    if (capture == NULL) {
        return staging == NULL && staging_capacity == 0u;
    }
    if (staging == NULL || staging_capacity == 0u ||
        staging_capacity > GBL_AUDIO_MAX_CAPTURE_BYTES ||
        !gbl_audio_capture_validate(machine, capture) ||
        capture_end_cycle < capture->initial_cycle ||
        capture_end_cycle - capture->initial_cycle >
            GBL_AUDIO_MAX_CAPTURE_CYCLES ||
        capture->last_accepted_cycle !=
            (machine->master_cycles < capture_end_cycle
                 ? machine->master_cycles
                 : capture_end_cycle) ||
        gbl_cpu_ranges_overlap(capture, sizeof(*capture), machine,
                               sizeof(*machine)) ||
        gbl_cpu_ranges_overlap(capture, sizeof(*capture), options,
                               sizeof(*options)) ||
        gbl_cpu_ranges_overlap(capture, sizeof(*capture), result,
                               sizeof(*result)) ||
        gbl_cpu_ranges_overlap(capture, sizeof(*capture), machine->rom,
                               machine->rom_length) ||
        gbl_cpu_ranges_overlap(staging, staging_capacity, machine,
                               sizeof(*machine)) ||
        gbl_cpu_ranges_overlap(staging, staging_capacity, machine->rom,
                               machine->rom_length) ||
        gbl_cpu_ranges_overlap(staging, staging_capacity, capture,
                               sizeof(*capture)) ||
        gbl_cpu_ranges_overlap(staging, staging_capacity,
                               capture->destination, capture->capacity) ||
        gbl_cpu_ranges_overlap(staging, staging_capacity, options,
                               sizeof(*options)) ||
        gbl_cpu_ranges_overlap(staging, staging_capacity, result,
                               sizeof(*result)) ||
        gbl_cpu_ranges_overlap(capture->destination, capture->capacity,
                               options, sizeof(*options)) ||
        gbl_cpu_ranges_overlap(capture->destination, capture->capacity,
                               result, sizeof(*result))) {
        return false;
    }
    if (options->category_mask != 0u && trace != NULL) {
        const size_t records_size =
            trace->capacity * sizeof(*trace->records);

        if (gbl_cpu_ranges_overlap(capture, sizeof(*capture), trace,
                                   sizeof(*trace)) ||
            gbl_cpu_ranges_overlap(staging, staging_capacity, trace,
                                   sizeof(*trace)) ||
            gbl_cpu_ranges_overlap(capture->destination,
                                   capture->capacity, trace,
                                   sizeof(*trace)) ||
            (records_size != 0u &&
             (gbl_cpu_ranges_overlap(capture, sizeof(*capture),
                                     trace->records, records_size) ||
              gbl_cpu_ranges_overlap(staging, staging_capacity,
                                     trace->records, records_size) ||
              gbl_cpu_ranges_overlap(capture->destination,
                                     capture->capacity, trace->records,
                                     records_size)))) {
            return false;
        }
    }
    return true;
}

/* The staged frames must cover exactly the interval the preview advances and
 * fit what remains of the capture destination. */
static gbl_time_status gbl_cpu_check_audio_capture(
    const gbl_machine_time_preview *preview,
    const gbl_audio_capture *capture, size_t staged_bytes,
    uint64_t capture_end_cycle)
{
    const uint64_t target_cycle = preview->master_cycles < capture_end_cycle
                                      ? preview->master_cycles
                                      : capture_end_cycle;
    const uint64_t expected_frames =
        target_cycle / GBL_AUDIO_SAMPLE_CYCLES -
        capture->last_accepted_cycle / GBL_AUDIO_SAMPLE_CYCLES;

    if (expected_frames > (uint64_t)(SIZE_MAX / GBL_AUDIO_FRAME_BYTES) ||
        staged_bytes != (size_t)expected_frames * GBL_AUDIO_FRAME_BYTES ||
        staged_bytes > capture->capacity - capture->bytes_written ||
        capture->bytes_written > GBL_AUDIO_MAX_CAPTURE_BYTES -
                                     staged_bytes) {
        return GBL_TIME_STATUS_AUDIO_CAPTURE_LIMIT;
    }
    return GBL_TIME_STATUS_OK;
}

static gbl_time_status gbl_cpu_prepare_audio_capture_operations(
    const gbl_machine *machine, const gbl_time_operation *operations,
    size_t operation_count, gbl_machine_time_preview *preview,
    gbl_audio_capture *capture, uint8_t *staging,
    size_t staging_capacity, uint64_t capture_end_cycle,
    size_t *staged_bytes)
{
    gbl_time_status status;

    if (capture == NULL || preview == NULL || staged_bytes == NULL) {
        return GBL_TIME_STATUS_INVALID_ARGUMENT;
    }
    *staged_bytes = 0u;
    if (machine->master_cycles >= capture_end_cycle) {
        status = gbl_machine_prepare_operations_unpublished(machine, operations,
                                                operation_count, preview);
        return status;
    }
    status = gbl_machine_prepare_operations_audio_until(
        machine, operations, operation_count, preview, staging,
        staging_capacity, staged_bytes, capture_end_cycle);
    if (status != GBL_TIME_STATUS_OK) {
        return status;
    }
    return gbl_cpu_check_audio_capture(preview, capture, *staged_bytes,
                                       capture_end_cycle);
}

static void gbl_cpu_publish_audio_capture(
    gbl_audio_capture *capture, const uint8_t *staging,
    size_t staged_bytes, uint64_t accepted_cycle,
    uint64_t capture_end_cycle)
{
    uint64_t final_cycle = accepted_cycle;

    if (final_cycle > capture_end_cycle) {
        final_cycle = capture_end_cycle;
    }
    if (staged_bytes != 0u) {
        gbl_cpu_copy_bytes(capture->destination + capture->bytes_written,
                           staging, staged_bytes);
    }
    capture->bytes_written += staged_bytes;
    capture->last_accepted_cycle = final_cycle;
}

static bool gbl_cpu_test_build_maximum_unit(gbl_cpu_unit *unit)
{
    uint8_t index;

    if (unit == NULL) {
        return false;
    }
    *unit = (gbl_cpu_unit){
        .kind = GBL_CPU_UNIT_BRANCH,
        .instruction_address = UINT32_C(0x08000000),
        .opcode = UINT32_C(0xEA000000),
        .fetch_count = (uint8_t)GBL_CPU_FETCH_SLOT_MAX,
        .fetch_width = (uint8_t)GBL_CPU_WORD_WIDTH,
        .fetch_address = { UINT32_C(0x08000000), UINT32_C(0x08000004) },
        .fetch_class = { GBL_BUS_CLASS_NONSEQUENTIAL,
                         GBL_BUS_CLASS_SEQUENTIAL }
    };

    for (index = 0u; index < GBL_CPU_DATA_SLOT_MAX; ++index) {
        uint8_t result_index;

        if (!gbl_cpu_add_data_read_slot(
                unit, UINT32_C(0x02000000) + (uint32_t)index * UINT32_C(4),
                (uint8_t)GBL_CPU_WORD_WIDTH, 0u, false, &result_index) ||
            !gbl_cpu_add_result_register_effect(
                unit, (uint8_t)(index % 15u), UINT32_C(0x0000001F),
                result_index)) {
            return false;
        }
    }
    if (!gbl_cpu_add_status_effect(unit, UINT32_C(0xF0000000),
                                   UINT32_C(0xA0000000))) {
        return false;
    }
    return gbl_cpu_refresh_cycle_cost(unit);
}

bool gbl_cpu_test_maximum_preflight(
    const gbl_machine *machine, const gbl_run_options *options,
    gbl_cpu_test_count_overflow count_overflow, uint64_t *cycle_cost,
    size_t *required_records, gbl_run_reason *reason)
{
    gbl_cpu_unit unit;
    gbl_run_reason preflight_reason = GBL_RUN_REASON_NONE;
    size_t selected_records;

    if (cycle_cost != NULL) {
        *cycle_cost = 0u;
    }
    if (required_records != NULL) {
        *required_records = 0u;
    }
    if (reason != NULL) {
        *reason = GBL_RUN_REASON_NONE;
    }
    if (machine == NULL || options == NULL || cycle_cost == NULL ||
        required_records == NULL || reason == NULL ||
        !gbl_cpu_test_build_maximum_unit(&unit) ||
        !gbl_cpu_refresh_cycle_cost_for_machine(machine, &unit)) {
        return false;
    }
    *cycle_cost = unit.cycle_cost;

    switch (count_overflow) {
    case GBL_CPU_TEST_COUNT_VALID:
        break;
    case GBL_CPU_TEST_FETCH_COUNT_OVERFLOW:
        unit.fetch_count++;
        break;
    case GBL_CPU_TEST_DATA_COUNT_OVERFLOW:
        unit.data_slot_count++;
        break;
    case GBL_CPU_TEST_RESULT_COUNT_OVERFLOW:
        unit.result_count++;
        break;
    case GBL_CPU_TEST_REGISTER_EFFECT_COUNT_OVERFLOW:
        unit.register_effect_count++;
        break;
    case GBL_CPU_TEST_STATUS_EFFECT_COUNT_OVERFLOW:
        unit.status_effect_count++;
        break;
    default:
        *reason = GBL_RUN_REASON_INVALID_CPU_STATE;
        return false;
    }

    if (!gbl_cpu_preflight(machine, &unit, options->cycle_budget,
                           NULL, 0u,
                           &preflight_reason)) {
        *reason = preflight_reason;
        return false;
    }
    selected_records = gbl_cpu_trace_required_records(
        &unit, options->category_mask);
    *required_records = selected_records;
    if (!gbl_cpu_trace_preflight(options, selected_records,
                                 &preflight_reason)) {
        *reason = preflight_reason;
        return false;
    }
    return true;
}

static bool gbl_cpu_trace_stage(const gbl_run_options *options,
                                gbl_trace_record records[
                                    GBL_CPU_TRACE_UNIT_RECORD_MAX],
                                size_t *record_count,
                                gbl_trace_record record)
{
    if ((options->category_mask & (uint32_t)record.category) == 0u) {
        return true;
    }
    if (*record_count >= GBL_CPU_TRACE_UNIT_RECORD_MAX) {
        return false;
    }
    records[*record_count] = record;
    (*record_count)++;
    return true;
}

static void gbl_cpu_trace_commit(gbl_trace_buffer *trace,
                                 gbl_trace_record records[
                                     GBL_CPU_TRACE_UNIT_RECORD_MAX],
                                 size_t record_count)
{
    size_t index;

    if (record_count == 0u) {
        return;
    }
    for (index = 0u; index < record_count; ++index) {
        records[index].sequence = trace->next_sequence + (uint64_t)index;
        trace->records[trace->count + index] = records[index];
    }
    trace->count += record_count;
    trace->next_sequence += (uint64_t)record_count;
}

static void gbl_cpu_trace_commit_dma(
    gbl_trace_buffer *trace, const gbl_dma_step_result *observations,
    size_t observation_count)
{
    size_t index;

    for (index = 0u; index < observation_count; ++index) {
        gbl_trace_record record =
            gbl_cpu_dma_trace_record(&observations[index]);

        record.sequence = trace->next_sequence + (uint64_t)index;
        trace->records[trace->count + index] = record;
    }
    trace->count += observation_count;
    trace->next_sequence += (uint64_t)observation_count;
}

static void gbl_cpu_release_dma_observations(
    gbl_machine *machine, gbl_dma_step_result *observations, size_t bytes)
{
    if (observations != NULL && machine != NULL &&
        machine->allocator.release != NULL) {
        machine->allocator.release(machine->allocator.context, observations,
                                   bytes);
    }
}

static gbl_run_reason gbl_cpu_stop_result(gbl_cpu_stop_reason reason)
{
    switch (reason) {
    case GBL_CPU_STOP_UNSUPPORTED_INSTRUCTION:
        return GBL_RUN_REASON_UNSUPPORTED_INSTRUCTION;
    case GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION:
        return GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION;
    case GBL_CPU_STOP_LATER_ARCHITECTURE_INSTRUCTION:
        return GBL_RUN_REASON_LATER_ARCHITECTURE_INSTRUCTION;
    case GBL_CPU_STOP_COUNTER_OVERFLOW:
        return GBL_RUN_REASON_COUNTER_OVERFLOW;
    case GBL_CPU_STOP_INTERNAL_ERROR:
        return GBL_RUN_REASON_INTERNAL_ERROR;
    case GBL_CPU_STOP_RESET_NO_BIOS:
    case GBL_CPU_STOP_UNDEFINED_NO_BIOS:
    case GBL_CPU_STOP_SWI_NO_BIOS:
    case GBL_CPU_STOP_PREFETCH_ABORT_NO_BIOS:
    case GBL_CPU_STOP_DATA_ABORT_NO_BIOS:
    case GBL_CPU_STOP_IRQ_NO_BIOS:
    case GBL_CPU_STOP_FIQ_NO_BIOS:
    case GBL_CPU_STOP_COPROCESSOR_NO_BIOS:
    case GBL_CPU_STOP_STOP_REQUESTED:
    case GBL_CPU_STOP_HALT_DEADLOCK:
    case GBL_CPU_STOP_UNSUPPORTED_HLE_SWI:
    case GBL_CPU_STOP_HLE_CPUSET_GUARD:
    case GBL_CPU_STOP_HLE_CPUFASTSET_GUARD:
    case GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED:
    case GBL_CPU_STOP_HLE_IRQ_HANDLER_ZERO:
    case GBL_CPU_STOP_HLE_IRQ_STACK_INVALID:
    case GBL_CPU_STOP_HLE_IRQ_HANDLER_BIOS:
    case GBL_CPU_STOP_HLE_IRQ_HANDLER_IO:
    case GBL_CPU_STOP_HLE_IRQ_HANDLER_UNALIGNED:
    case GBL_CPU_STOP_HLE_IRQ_HANDLER_UNMAPPED:
    case GBL_CPU_STOP_HLE_IRQ_NESTED:
    case GBL_CPU_STOP_HLE_DIV_ZERO:
    case GBL_CPU_STOP_HLE_LZ77_GUARD:
    case GBL_CPU_STOP_HLE_RL_GUARD:
    case GBL_CPU_STOP_HLE_HUFF_GUARD:
        return GBL_RUN_REASON_GUEST_STOP;
    case GBL_CPU_STOP_NONE:
    case GBL_CPU_STOP_BUS_ERROR:
    default:
        return GBL_RUN_REASON_BUS_ERROR;
    }
}

static bool gbl_cpu_append_time_operation(
    gbl_time_operation operations[GBL_TIME_OPERATION_MAX], size_t *count,
    gbl_time_operation_kind kind, uint32_t address, uint8_t width,
    uint32_t value, uint64_t cycles)
{
    if (operations == NULL || count == NULL ||
        *count >= GBL_TIME_OPERATION_MAX) {
        return false;
    }
    operations[*count] = (gbl_time_operation){
        kind, width, address, value, cycles
    };
    ++*count;
    return true;
}

static uint32_t gbl_cpu_transform_data_read(
    const gbl_cpu_data_slot *slot, uint32_t value)
{
    if (slot->rotate_word_read) {
        const uint8_t rotate =
            (uint8_t)((uint32_t)slot->alignment_lane * 8u);
        value = gbl_shift(GBL_SHIFT_ROR, value, rotate, false, true).value;
    }
    if (slot->rotate_halfword_read && slot->alignment_lane != 0u) {
        value = gbl_shift(GBL_SHIFT_ROR, value, 8u, false, true).value;
    }
    if (slot->sign_extend_byte_read) {
        value &= UINT32_C(0x000000FF);
        if ((value & UINT32_C(0x00000080)) != 0u) {
            value |= UINT32_C(0xFFFFFF00);
        }
    }
    if (slot->sign_extend_halfword_read) {
        value &= UINT32_C(0x0000FFFF);
        if ((value & UINT32_C(0x00008000)) != 0u) {
            value |= UINT32_C(0xFFFF0000);
        }
    }
    return value;
}

static bool gbl_cpu_prepare_time_prefix(
    const gbl_machine *machine,
    const gbl_time_operation operations[GBL_TIME_OPERATION_MAX],
    size_t count, gbl_machine_time_preview *candidate,
    gbl_time_status *status)
{
    *status = gbl_machine_prepare_operations_unpublished(machine, operations, count,
                                             candidate);
    return *status == GBL_TIME_STATUS_OK;
}

static bool gbl_cpu_advance_time_operation(
    const gbl_machine *machine,
    const gbl_time_operation operations[GBL_TIME_OPERATION_MAX],
    size_t count, gbl_machine_time_preview *candidate,
    gbl_audio_stage *stage, gbl_time_status *status,
    const gbl_time_operation **refused)
{
    /* The builder appends exactly one operation, then advances the one
     * candidate it has kept since the zero-operation initialization. */
    if (count == 0u) {
        return false;
    }
    if (gbl_machine_prepare_operations_from(machine, candidate,
                                            &operations[count - 1u], 1u,
                                            stage, status)) {
        return true;
    }
    if (*status == GBL_TIME_STATUS_INVALID_ARGUMENT) {
        *refused = &operations[count - 1u];
    }
    return false;
}

static bool gbl_cpu_build_time_operations(
    const gbl_machine *machine, gbl_cpu_unit *unit,
    gbl_time_operation operations[GBL_TIME_OPERATION_MAX], size_t *count,
    gbl_machine_time_preview *prepared_time,
    gbl_machine_time_preview *hle_time_preview,
    gbl_audio_stage *stage, gbl_time_status *time_status,
    const gbl_time_operation **refused_operation)
{
    /* Built in place; the caller reads it only after a successful build. */
    gbl_machine_time_preview *const candidate = prepared_time;
    uint32_t projected_open_bus;
    uint64_t bus_total = 0u;
    uint64_t internal_total = 0u;
    uint64_t pipeline_total = 0u;
    uint8_t index;

    if (time_status != NULL) {
        *time_status = GBL_TIME_STATUS_INVALID_ARGUMENT;
    }
    if (machine == NULL || unit == NULL || operations == NULL || count == NULL ||
        prepared_time == NULL || time_status == NULL ||
        unit->fetch_count > GBL_CPU_FETCH_SLOT_MAX ||
        unit->data_slot_count > GBL_CPU_DATA_SLOT_MAX) {
        return false;
    }
    *count = 0u;
    unit->timing_prepared = false;
    unit->fetch_target_projected = false;
    /* Initialize the one candidate for this instruction from the machine. Each
     * appended operation then advances this candidate in place, so the whole
     * prefix is never re-prepared. */
    if (!gbl_cpu_prepare_time_prefix(machine, operations, 0u, candidate,
                                     time_status)) {
        return false;
    }
    projected_open_bus = machine->open_bus;
    if (unit->internal_cycles != 0u) {
        if (!gbl_cpu_append_time_operation(
                operations, count, GBL_TIME_OPERATION_INTERNAL, 0u, 0u, 0u,
                unit->internal_cycles)) {
            return false;
        }
        internal_total = unit->internal_cycles;
        if (!gbl_cpu_advance_time_operation(machine, operations, *count,
                                            candidate, stage, time_status,
                                            refused_operation)) {
            return false;
        }
    }
    /* The HLE fixed cycle policy is one internal operation, appended once so
     * the operation-count and cycle-accounting preflight match the charge. */
    if (unit->hle_internal_cycles != 0u) {
        if (unit->hle_internal_cycles > UINT64_MAX - internal_total ||
            !gbl_cpu_append_time_operation(
                operations, count, GBL_TIME_OPERATION_INTERNAL, 0u, 0u, 0u,
                unit->hle_internal_cycles)) {
            return false;
        }
        internal_total += unit->hle_internal_cycles;
        if (!gbl_cpu_advance_time_operation(machine, operations, *count,
                                            candidate, stage, time_status,
                                            refused_operation)) {
            return false;
        }
        /* HLE source reads sample here: after the fixed dispatch/transfer
         * charge but before the data slots, post-data work and next fetch. */
        if (hle_time_preview != NULL) {
            gbl_machine_time_preview_assign(hle_time_preview, candidate);
        }
    }
    for (index = 0u; index < unit->data_slot_count; ++index) {
        const gbl_cpu_data_slot *slot = &unit->data_slots[index];
        const gbl_time_operation_kind kind =
            slot->operation == GBL_CPU_DATA_WRITE
                ? GBL_TIME_OPERATION_BUS_WRITE
                : GBL_TIME_OPERATION_BUS_READ;
        gbl_cycle_cost quote;

        if (!gbl_bus_quote_waitcnt(
                candidate->waitcnt, slot->address,
                slot->operation == GBL_CPU_DATA_WRITE
                    ? GBL_BUS_DIRECTION_WRITE
                    : GBL_BUS_DIRECTION_READ,
                slot->width, slot->access_class, GBL_BUS_ROLE_DATA, &quote) ||
            quote.cycles > UINT64_MAX - bus_total ||
            !gbl_cpu_append_time_operation(
                operations, count, kind, slot->address, slot->width,
                slot->write_value, quote.cycles)) {
            return false;
        }
        bus_total += quote.cycles;
        if (!gbl_cpu_advance_time_operation(machine, operations, *count,
                                            candidate, stage, time_status,
                                            refused_operation)) {
            return false;
        }
        if (slot->operation == GBL_CPU_DATA_READ) {
            gbl_bus_result projected;
            uint32_t next_open_bus;

            if (!gbl_bus_project_read(
                    machine, candidate, slot->address, slot->width,
                    slot->access_class, GBL_BUS_ROLE_DATA,
                    projected_open_bus, &projected, &next_open_bus) ||
                projected.status != GBL_BUS_STATUS_OK ||
                slot->result_index >= unit->result_count) {
                return false;
            }
            unit->results[slot->result_index] =
                gbl_cpu_transform_data_read(slot, projected.value);
            projected_open_bus = next_open_bus;
        }
    }
    if (unit->post_data_internal_cycles != 0u) {
        if (unit->post_data_internal_cycles >
            UINT64_MAX - internal_total ||
            !gbl_cpu_append_time_operation(
                operations, count, GBL_TIME_OPERATION_INTERNAL, 0u, 0u, 0u,
                unit->post_data_internal_cycles)) {
            return false;
        }
        internal_total += unit->post_data_internal_cycles;
        if (!gbl_cpu_advance_time_operation(machine, operations, *count,
                                            candidate, stage, time_status,
                                            refused_operation)) {
            return false;
        }
    }
    for (index = 0u; index < unit->post_data_pipeline_cycles; ++index) {
        if (bus_total == UINT64_MAX || pipeline_total == UINT64_MAX ||
            !gbl_cpu_append_time_operation(
                operations, count, GBL_TIME_OPERATION_INTERNAL, 0u, 0u, 0u,
                UINT64_C(1))) {
            return false;
        }
        ++bus_total;
        ++pipeline_total;
        if (!gbl_cpu_advance_time_operation(machine, operations, *count,
                                            candidate, stage, time_status,
                                            refused_operation)) {
            return false;
        }
    }
    for (index = 0u; index < unit->fetch_count; ++index) {
        uint32_t address = unit->fetch_address[index];
        gbl_cycle_cost quote;

        if (unit->fetch_address_from_result) {
            address = (unit->results[unit->fetch_result_index] &
                       unit->fetch_result_mask) +
                      unit->fetch_result_addend[index];
            unit->fetch_address[index] = address;
        }
        if (!gbl_bus_quote_waitcnt(
                candidate->waitcnt, address, GBL_BUS_DIRECTION_READ,
                unit->fetch_width, unit->fetch_class[index],
                GBL_BUS_ROLE_FETCH, &quote) ||
            quote.cycles > UINT64_MAX - bus_total ||
            !gbl_cpu_append_time_operation(
                operations, count, GBL_TIME_OPERATION_BUS_READ, address,
                unit->fetch_width, 0u, quote.cycles)) {
            return false;
        }
        bus_total += quote.cycles;
        if (!gbl_cpu_advance_time_operation(machine, operations, *count,
                                            candidate, stage, time_status,
                                            refused_operation)) {
            return false;
        }
    }
    if (internal_total > UINT64_MAX - bus_total) {
        *time_status = GBL_TIME_STATUS_CYCLE_OVERFLOW;
        return false;
    }
    unit->cycle_cost = bus_total + internal_total;
    unit->bus_cycle_cost = bus_total;
    unit->internal_cycle_cost = internal_total;
    unit->post_data_pipeline_cost = pipeline_total;
    unit->fetch_target_projected = unit->fetch_address_from_result;
    unit->timing_prepared = true;
    if (candidate->master_cycles < machine->master_cycles ||
        candidate->master_cycles - machine->master_cycles !=
            unit->cycle_cost) {
        *time_status = GBL_TIME_STATUS_INVALID_ARGUMENT;
        unit->timing_prepared = false;
        return false;
    }
    *time_status = GBL_TIME_STATUS_OK;
    return true;
}

static uint64_t gbl_cpu_ppu_row_digest_byte(uint64_t digest, uint8_t byte)
{
    return (digest ^ (uint64_t)byte) * UINT64_C(1099511628211);
}

static uint64_t gbl_cpu_ppu_row_digest_u64(uint64_t digest, uint64_t value)
{
    unsigned int byte_index;

    for (byte_index = 0u; byte_index < 8u; ++byte_index) {
        digest = gbl_cpu_ppu_row_digest_byte(
            digest, (uint8_t)(value & UINT64_C(0xFF)));
        value >>= 8u;
    }
    return digest;
}

static uint64_t gbl_cpu_ppu_row_digest_bytes(uint64_t digest,
                                             const uint8_t *bytes,
                                             size_t length)
{
    size_t index;

    for (index = 0u; index < length; ++index) {
        digest = gbl_cpu_ppu_row_digest_byte(digest, bytes[index]);
    }
    return digest;
}

static uint64_t gbl_cpu_ppu_row_digest(
    const uint8_t *bytes, size_t length,
    const gbl_ppu_row_capture *capture)
{
    uint64_t digest = UINT64_C(14695981039346656037);
    size_t affine_index;

    digest = gbl_cpu_ppu_row_digest_bytes(digest, bytes, length);
    digest = gbl_cpu_ppu_row_digest_u64(digest, capture->cycle);
    digest = gbl_cpu_ppu_row_digest_u64(digest, capture->frame_epoch);
    digest = gbl_cpu_ppu_row_digest_u64(digest, capture->line);
    digest = gbl_cpu_ppu_row_digest_u64(digest, capture->dispcnt);
    digest = gbl_cpu_ppu_row_digest_u64(digest, capture->prior_write_count);
    digest = gbl_cpu_ppu_row_digest_u64(
        digest, capture->unsupported_register_bytes);
    digest = gbl_cpu_ppu_row_digest_bytes(
        digest, capture->render_register_bytes,
        sizeof(capture->render_register_bytes));
    digest = gbl_cpu_ppu_row_digest_bytes(
        digest, capture->bg_register_bytes,
        sizeof(capture->bg_register_bytes));
    digest = gbl_cpu_ppu_row_digest_bytes(
        digest, capture->window_register_bytes,
        sizeof(capture->window_register_bytes));
    for (affine_index = 0u;
         affine_index < GBL_PPU_AFFINE_BACKGROUND_COUNT; ++affine_index) {
        const gbl_ppu_affine_state *affine = &capture->affine[affine_index];

        digest = gbl_cpu_ppu_row_digest_u64(digest, (uint16_t)affine->pa);
        digest = gbl_cpu_ppu_row_digest_u64(digest, (uint16_t)affine->pb);
        digest = gbl_cpu_ppu_row_digest_u64(digest, (uint16_t)affine->pc);
        digest = gbl_cpu_ppu_row_digest_u64(digest, (uint16_t)affine->pd);
        digest = gbl_cpu_ppu_row_digest_u64(
            digest, affine->programmed_reference_x);
        digest = gbl_cpu_ppu_row_digest_u64(
            digest, affine->programmed_reference_y);
        digest = gbl_cpu_ppu_row_digest_u64(digest, affine->origin_x);
        digest = gbl_cpu_ppu_row_digest_u64(digest, affine->origin_y);
        digest = gbl_cpu_ppu_row_digest_byte(
            digest, affine->origin_valid ? 1u : 0u);
        digest = gbl_cpu_ppu_row_digest_byte(
            digest, affine->hblank_y_suppressed ? 1u : 0u);
    }
    digest = gbl_cpu_ppu_row_digest_bytes(
        digest, capture->obj_selected_mask,
        sizeof(capture->obj_selected_mask));
    digest = gbl_cpu_ppu_row_digest_u64(digest, capture->obj_selected_count);
    digest = gbl_cpu_ppu_row_digest_u64(digest, capture->obj_omitted_count);
    digest = gbl_cpu_ppu_row_digest_u64(digest, capture->obj_work_used);
    return digest;
}

static bool gbl_cpu_time_preview_matches_machine(
    const gbl_machine *machine,
    const gbl_machine_time_preview *preview)
{
    size_t index;

    if (machine == NULL || preview == NULL ||
        machine->master_cycles != preview->master_cycles ||
        machine->next_event_sequence != preview->next_event_sequence ||
        machine->interrupt_flags != preview->interrupt_flags ||
        machine->interrupt_enable != preview->interrupt_enable ||
        machine->interrupt_master_enable !=
            preview->interrupt_master_enable ||
        machine->waitcnt != preview->waitcnt ||
        !gbl_audio_state_equal(&machine->audio, &preview->audio) ||
        machine->dispcnt != preview->ppu.dispcnt ||
        machine->bus_owner != preview->bus_owner ||
        machine->pressed_keys != preview->pressed_keys ||
        machine->key_control != preview->key_control ||
        machine->key_condition != preview->key_condition ||
        machine->key_irq_condition != preview->key_irq_condition ||
        machine->input_generation != preview->input_generation ||
        machine->input_event_count != preview->input_event_count ||
        machine->input_event_cursor != preview->input_event_cursor ||
        machine->event_count != preview->event_count ||
        machine->ppu.line_origin != preview->ppu.line_origin ||
        machine->ppu.generation != preview->ppu.generation ||
        machine->ppu.frame_epoch != preview->ppu.frame_epoch ||
        machine->ppu.line != preview->ppu.line ||
        machine->ppu.scheduled_line != preview->ppu.scheduled_line ||
        machine->ppu.dispcnt != preview->ppu.dispcnt ||
        machine->ppu.dispstat != preview->ppu.dispstat ||
        machine->ppu.compare != preview->ppu.compare ||
        machine->ppu.captured_rows != preview->ppu.captured_rows ||
        machine->ppu.capture_state != preview->ppu.capture_state ||
        machine->ppu.capture_epoch != preview->ppu.capture_epoch ||
        machine->ppu.next_boundary_hblank !=
            preview->ppu.next_boundary_hblank ||
        machine->ppu.frame_started != preview->ppu.frame_started ||
        !gbl_cpu_bytes_equal(machine->ppu.row_coverage,
                             preview->ppu.row_coverage,
                             sizeof(machine->ppu.row_coverage)) ||
        preview->ppu_row_capture_count > GBL_PPU_ROW_CAPTURE_MAX ||
        preview->ppu_memory_write_count > GBL_TIME_OPERATION_MAX ||
        (preview->ppu_clear_video &&
         preview->ppu_row_capture_count != preview->ppu.captured_rows)) {
        return false;
    }
    for (index = 0u; index < GBL_EVENT_CAPACITY; ++index) {
        const gbl_event *actual = &machine->events[index];
        const gbl_event *expected = &preview->events[index];

        if (actual->cycle != expected->cycle ||
            actual->sequence != expected->sequence ||
            actual->generation != expected->generation ||
            actual->priority != expected->priority ||
            actual->kind != expected->kind ||
            actual->timer_index != expected->timer_index ||
            actual->dma_channel != expected->dma_channel ||
            actual->live != expected->live ||
            actual->input_index != expected->input_index) {
            return false;
        }
    }
    for (index = 0u; index < GBL_TIMER_COUNT; ++index) {
        const gbl_timer_state *actual = &machine->timers[index];
        const gbl_timer_state *expected = &preview->timers[index];

        if (actual->reload != expected->reload ||
            actual->counter != expected->counter ||
            actual->divisor != expected->divisor ||
            actual->phase != expected->phase ||
            actual->anchor_cycle != expected->anchor_cycle ||
            actual->generation != expected->generation ||
            actual->enabled != expected->enabled ||
            actual->irq_enabled != expected->irq_enabled ||
            actual->cascade != expected->cascade) {
            return false;
        }
    }
    for (index = 0u; index < GBL_DMA_CHANNEL_COUNT; ++index) {
        const gbl_dma_channel_state *actual = &machine->dma_channels[index];
        const gbl_dma_channel_state *expected = &preview->dma_channels[index];

        if (actual->source_address != expected->source_address ||
            actual->destination_address != expected->destination_address ||
            actual->current_source != expected->current_source ||
            actual->current_destination != expected->current_destination ||
            actual->read_latch != expected->read_latch ||
            actual->completed_units != expected->completed_units ||
            actual->trigger_cycle != expected->trigger_cycle ||
            actual->trigger_origin != expected->trigger_origin ||
            actual->trigger_dispute != expected->trigger_dispute ||
            actual->count != expected->count ||
            actual->control != expected->control ||
            actual->remaining != expected->remaining ||
            actual->pending != expected->pending ||
            actual->active != expected->active ||
            actual->startup_complete != expected->startup_complete) {
            return false;
        }
    }
    /* The PPU can capture rows in every display mode; capability status is
     * decided by the PPU policy, while this check validates time and bytes. */
    for (index = 0u; index < preview->ppu_row_capture_count; ++index) {
        const gbl_ppu_row_capture *capture =
            &preview->ppu_row_captures[index];
        const size_t offset = (size_t)capture->line * GBL_PPU_ROW_BYTES;
        const uint64_t line_offset =
            (uint64_t)capture->line * GBL_PPU_LINE_CYCLES;
        uint64_t frame_offset;
        uint64_t expected_cycle;
        uint64_t digest;
        size_t expected_prefix = 0u;
        size_t write_index;

        if (capture->line >= GBL_PPU_VISIBLE_LINES ||
            capture->frame_epoch != preview->ppu.frame_epoch ||
            capture->frame_epoch > UINT64_MAX / GBL_PPU_FRAME_CYCLES ||
            (machine->ppu.row_coverage[capture->line >> 3u] &
             (uint8_t)(UINT8_C(1) << (capture->line & 7u))) == 0u ||
            capture->prior_write_count > preview->ppu_memory_write_count) {
            return false;
        }
        frame_offset = capture->frame_epoch * GBL_PPU_FRAME_CYCLES;
        if (frame_offset > UINT64_MAX - line_offset) {
            return false;
        }
        expected_cycle = frame_offset + line_offset;
        if (capture->cycle != expected_cycle ||
            (index > 0u &&
             (preview->ppu_row_captures[index - 1u].cycle >=
                  capture->cycle ||
              preview->ppu_row_captures[index - 1u].prior_write_count >
                  capture->prior_write_count))) {
            return false;
        }
        for (write_index = 0u;
             write_index < preview->ppu_memory_write_count;
             ++write_index) {
            if (preview->ppu_memory_writes[write_index].cycle <
                capture->cycle) {
                ++expected_prefix;
            }
        }
        if (expected_prefix != (size_t)capture->prior_write_count) {
            return false;
        }
        digest = gbl_cpu_ppu_row_digest(&machine->video_frame[offset],
                                        GBL_PPU_ROW_BYTES, capture);
        if (digest != capture->pixel_digest) {
            return false;
        }
    }
    for (index = 0u; index < preview->ppu_memory_write_count; ++index) {
        const gbl_ppu_memory_write *write =
            &preview->ppu_memory_writes[index];
        uint32_t lane;
        bool touches_video = false;

        if ((write->width != 1u && write->width != 2u &&
             write->width != 4u) ||
            write->address > UINT32_MAX - ((uint32_t)write->width - 1u) ||
            write->cycle > preview->master_cycles ||
            (index > 0u &&
             preview->ppu_memory_writes[index - 1u].cycle >= write->cycle) ||
            write->region !=
                (uint8_t)gbl_bus_region_for_address(write->address)) {
            return false;
        }
        for (lane = 0u; lane < (uint32_t)write->width; ++lane) {
            const gbl_bus_region region =
                gbl_bus_region_for_address(write->address + lane);

            if (region == GBL_BUS_REGION_PRAM ||
                region == GBL_BUS_REGION_VRAM ||
                region == GBL_BUS_REGION_OAM) {
                touches_video = true;
            }
        }
        if (!touches_video) {
            return false;
        }
    }
    if (preview->ppu_clear_video) {
        size_t line;

        for (line = 0u; line < GBL_PPU_VISIBLE_LINES; ++line) {
            const uint8_t mask =
                (uint8_t)(UINT8_C(1) << (line & 7u));
            size_t pixel;

            if ((preview->ppu.row_coverage[line >> 3u] & mask) != 0u) {
                continue;
            }
            for (pixel = 0u; pixel < GBL_PPU_ROW_BYTES; ++pixel) {
                if (machine->video_frame[line * GBL_PPU_ROW_BYTES + pixel] !=
                    0u) {
                    return false;
                }
            }
        }
    }
    return true;
}

static gbl_run_reason gbl_cpu_time_refusal_reason(gbl_time_status status)
{
    if (status == GBL_TIME_STATUS_CYCLE_OVERFLOW) {
        return GBL_RUN_REASON_COUNTER_OVERFLOW;
    }
    if (status == GBL_TIME_STATUS_INVALID_ARGUMENT ||
        status == GBL_TIME_STATUS_BACKWARD) {
        return GBL_RUN_REASON_INVALID_CPU_STATE;
    }
    return GBL_RUN_REASON_TIME_REFUSAL;
}

/* A DMA step refusal that is not itself a time refusal still needs a name on
 * the stop line so the owner can tell the blocker classes apart. */
static gbl_time_status gbl_cpu_dma_refusal_status(gbl_dma_status status)
{
    switch (status) {
    case GBL_DMA_STATUS_UNSUPPORTED:
        return GBL_TIME_STATUS_DMA_UNSUPPORTED;
    case GBL_DMA_STATUS_EVENT_DISPATCH_LIMIT:
        return GBL_TIME_STATUS_DMA_EVENT_DISPATCH_LIMIT;
    case GBL_DMA_STATUS_INVALID_ARGUMENT:
        return GBL_TIME_STATUS_DMA_INVALID_ARGUMENT;
    default:
        return GBL_TIME_STATUS_DMA_UNIT_REFUSAL;
    }
}

static bool gbl_cpu_scheduler_event_live(const gbl_machine *machine,
                                         const gbl_event *event)
{
    if (!event->live) {
        return false;
    }
    if (event->kind == (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW) {
        const gbl_timer_state *timer;

        if (event->timer_index >= GBL_TIMER_COUNT) {
            return false;
        }
        timer = &machine->timers[event->timer_index];
        return timer->enabled && !timer->cascade &&
               event->generation == timer->generation;
    }
    if (event->kind == (uint8_t)GBL_EVENT_KIND_KEYPAD_INPUT) {
        return event->generation == machine->input_generation &&
               event->input_index == machine->input_event_cursor &&
               machine->input_event_cursor < machine->input_event_count &&
               machine->input_events[machine->input_event_cursor].cycle ==
                   event->cycle;
    }
    if (event->kind == (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY) {
        return machine->ppu.generation != 0u &&
               event->generation == machine->ppu.generation;
    }
    return false;
}

static bool gbl_cpu_next_live_event(const gbl_machine *machine,
                                    uint64_t *cycle_out)
{
    bool found = false;
    size_t index;

    for (index = 0u; index < machine->event_count; ++index) {
        const gbl_event *event = &machine->events[index];

        if (gbl_cpu_scheduler_event_live(machine, event) &&
            (!found || event->cycle < *cycle_out)) {
            *cycle_out = event->cycle;
            found = true;
        }
    }
    return found;
}

static uint64_t gbl_cpu_wait_dispatch_count(const gbl_machine *machine,
                                            uint64_t target)
{
    uint64_t dispatches = 0u;
    size_t index;

    /* Every pending logical input through target will be reinserted and
     * dispatched in order, including multiple records at the same cycle. */
    for (index = machine->input_event_cursor;
         index < machine->input_event_count &&
         machine->input_events[index].cycle <= target;
         ++index) {
        ++dispatches;
    }
    for (index = 0u; index < machine->event_count; ++index) {
        const gbl_event *event = &machine->events[index];

        if (event->cycle <= target &&
            (event->kind != (uint8_t)GBL_EVENT_KIND_KEYPAD_INPUT ||
             !gbl_cpu_scheduler_event_live(machine, event))) {
            ++dispatches;
        }
    }
    return dispatches;
}

/* One HALT wait unit preflights and commits only through the next live event
 * or the remaining budget horizon. True means return to the CPU loop. */
static bool gbl_cpu_wait_halted(gbl_machine *machine, uint64_t remaining,
                                uint64_t *event_work,
                                gbl_run_result *run_result,
                                gbl_audio_capture *capture,
                                uint8_t *staging,
                                size_t staging_capacity,
                                uint64_t capture_end_cycle)
{
    const uint16_t pending = (uint16_t)(machine->interrupt_flags &
                                        machine->interrupt_enable &
                                        UINT16_C(0x3FFF));
    /* An active IntrWait is only serviceable when the boundary sampler can
     * accept the pending IRQ: CPSR.I clear, IME=1, and a full pipeline (the
     * sampler requires both entries). When it is not, a zero-cycle pending
     * wake would spin without charging time, so fall through to the bounded
     * event/horizon advance instead. A Halt wait is never blocked. */
    const bool intrwait_blocked =
        machine->cpu.intrwait_active &&
        (((machine->cpu.cpsr & GBL_CPU_CPSR_I) != 0u) ||
         machine->interrupt_master_enable == 0u ||
         !machine->cpu.pipeline[0].valid ||
         !machine->cpu.pipeline[1].valid);
    uint64_t next_cycle = 0u;
    uint64_t horizon;
    uint64_t target;
    uint64_t dispatches;
    uint64_t elapsed;
    size_t staged_audio_bytes = 0u;
    gbl_machine_time_preview preview;
    gbl_time_status time_status;

    if (machine->event_count > GBL_EVENT_CAPACITY ||
        machine->input_event_count > GBL_INPUT_EVENT_CAPACITY ||
        machine->input_event_cursor > machine->input_event_count) {
        run_result->termination = GBL_RUN_STOPPED;
        run_result->reason = GBL_RUN_REASON_INVALID_CPU_STATE;
        return false;
    }
    if (pending != 0u) {
        if (!intrwait_blocked) {
            machine->power_state = GBL_MACHINE_POWER_RUNNING;
            run_result->wake_cycle = machine->master_cycles;
            run_result->wake_source_mask = pending;
            run_result->power_cause = GBL_CPU_POWER_CAUSE_WAKE_PENDING;
            return true;
        }
        /* A pending but unserviceable interrupt must not preempt the bounded
         * timeout or resume the guest instruction. */
    }
    if (!gbl_cpu_next_live_event(machine, &next_cycle)) {
        machine->cpu.stopped = true;
        machine->cpu.stop_reason = GBL_CPU_STOP_HALT_DEADLOCK;
        run_result->termination = GBL_RUN_STOPPED;
        run_result->reason = GBL_RUN_REASON_GUEST_STOP;
        run_result->power_cause = GBL_CPU_POWER_CAUSE_HALT_DEADLOCK;
        return false;
    }

    horizon = remaining > UINT64_MAX - machine->master_cycles
                  ? UINT64_MAX
                  : machine->master_cycles + remaining;
    target = next_cycle <= horizon ? next_cycle : horizon;
    dispatches = gbl_cpu_wait_dispatch_count(machine, target);
    if (dispatches > (uint64_t)GBL_MACHINE_MAX_EVENT_DISPATCH -
                          *event_work) {
        run_result->termination = GBL_RUN_STOPPED;
        run_result->reason = GBL_RUN_REASON_TIME_REFUSAL;
        run_result->time_refusal_status = GBL_TIME_STATUS_EVENT_DISPATCH_LIMIT;
        return false;
    }
    if (capture == NULL) {
        time_status = gbl_machine_prepare_time_unpublished(machine, target,
                                                           &preview);
    } else {
        const gbl_time_operation operation = {
            .kind = GBL_TIME_OPERATION_INTERNAL,
            .cycles = target - machine->master_cycles
        };

        time_status = gbl_cpu_prepare_audio_capture_operations(
            machine, &operation, 1u, &preview, capture, staging,
            staging_capacity, capture_end_cycle, &staged_audio_bytes);
    }
    if (time_status != GBL_TIME_STATUS_OK) {
        run_result->termination = GBL_RUN_STOPPED;
        run_result->reason = gbl_cpu_time_refusal_reason(time_status);
        run_result->time_refusal_status = time_status;
        return false;
    }
    elapsed = target - machine->master_cycles;
    if (!gbl_machine_commit_time_checked(machine, &preview)) {
        run_result->termination = GBL_RUN_STOPPED;
        run_result->reason = GBL_RUN_REASON_INVALID_CPU_STATE;
        return false;
    }
    if (capture != NULL) {
        gbl_cpu_publish_audio_capture(capture, staging, staged_audio_bytes,
                                      target, capture_end_cycle);
    }
    *event_work += dispatches;
    run_result->cycles += elapsed;
    run_result->wait_cycles += elapsed;

    {
        const uint16_t wake_sources = (uint16_t)(
            machine->interrupt_flags & machine->interrupt_enable &
            UINT16_C(0x3FFF));

        if (wake_sources != 0u && !intrwait_blocked) {
            machine->power_state = GBL_MACHINE_POWER_RUNNING;
            run_result->wake_cycle = machine->master_cycles;
            run_result->wake_source_mask = wake_sources;
            run_result->power_cause = GBL_CPU_POWER_CAUSE_WAKE_EVENT;
            return true;
        }
    }
    if (target == horizon) {
        run_result->termination = GBL_RUN_TIMEOUT;
        run_result->reason = GBL_RUN_REASON_CYCLE_BUDGET;
        run_result->power_cause = GBL_CPU_POWER_CAUSE_WAIT_TIMEOUT;
        return false;
    }
    return true;
}

/* Execute a planned CpuSet transfer through the non-timing region projectors.
 * Reads are non-mutating; destination bytes go through the public byte-lane
 * projector. Units run in ascending address order (project-selected overlap
 * rule) and each access is aligned down to the unit width (project-selected
 * ARM7 alignment policy). No per-unit gbl_bus_read/gbl_bus_write loop is used,
 * so the fixed cycle policy is charged exactly once elsewhere. The transfer
 * still publishes the normal data-access side effect: the chained open-bus
 * latch from the source reads. Sequential DMA-stream invalidation is left to
 * the trailing instruction fetch that every successful HLE unit schedules;
 * that fetch goes through gbl_bus_read_role, which clears the flag. Source
 * reads sample the HLE-charge-time preview, not the end-of-unit projection, so
 * time-dependent I/O sees the documented completion point. */
static bool gbl_cpu_hle_swi_execute_cpuset(
    gbl_machine *machine, const gbl_cpu_unit *unit,
    const gbl_machine_time_preview *time_preview)
{
    const gbl_hle_plan *plan;
    uint32_t align_mask;
    uint32_t source_base;
    uint32_t destination_base;
    uint32_t open_bus;
    uint32_t fixed_value = 0u;
    uint32_t index;

    if (machine == NULL || unit == NULL || time_preview == NULL) {
        return false;
    }
    plan = &unit->hle_plan;
    /* The caller only invokes this for kind == GBL_CPU_UNIT_HLE_SWI; a
     * guard refusal converts the unit to GBL_CPU_UNIT_HLE_STOP before the
     * run loop can reach execution, so a zero count is the only no-op. */
    if (plan->count == 0u) {
        return true;
    }
    align_mask = (uint32_t)plan->unit_width - UINT32_C(1);
    source_base = plan->source_address & ~align_mask;
    destination_base = plan->destination_address & ~align_mask;
    open_bus = machine->open_bus;

    /* A fill reads its one fixed source unit once and reuses it. */
    if (plan->fill) {
        gbl_bus_result fixed_result;
        uint32_t next_open_bus;

        if (!gbl_bus_project_read(machine, time_preview, source_base,
                                  plan->unit_width,
                                  GBL_BUS_CLASS_NONSEQUENTIAL,
                                  GBL_BUS_ROLE_DATA, open_bus,
                                  &fixed_result, &next_open_bus) ||
            fixed_result.status != GBL_BUS_STATUS_OK) {
            return false;
        }
        fixed_value = fixed_result.value;
        open_bus = next_open_bus;
    }

    for (index = 0u; index < plan->count; ++index) {
        uint32_t value;
        uint32_t destination;
        uint32_t lane;

        if (plan->fill) {
            value = fixed_value;
        } else {
            gbl_bus_result source_result;
            uint32_t next_open_bus;

            if (!gbl_bus_project_read(
                    machine, time_preview,
                    source_base + index * (uint32_t)plan->unit_width,
                    plan->unit_width, GBL_BUS_CLASS_NONSEQUENTIAL,
                    GBL_BUS_ROLE_DATA, open_bus, &source_result,
                    &next_open_bus) ||
                source_result.status != GBL_BUS_STATUS_OK) {
                return false;
            }
            value = source_result.value;
            open_bus = next_open_bus;
        }
        destination =
            destination_base + index * (uint32_t)plan->unit_width;
        for (lane = 0u; lane < (uint32_t)plan->unit_width; ++lane) {
            (void)gbl_bus_project_write_lane(
                machine, destination + lane,
                (uint8_t)((value >> (lane * 8u)) & UINT32_C(0xFF)),
                plan->unit_width);
        }
    }
    /* Match a normal data-access run: reads chain the open-bus latch. The
     * trailing fetch scheduled by the SWI dispatch owns invalidation of the
     * sequential DMA stream (gbl_bus_read_role clears it), so no clear here. */
    machine->open_bus = open_bus;
    return true;
}

/* Execute a planned CpuFastSet transfer through the non-timing region
 * projectors. Always 32-bit units, and the loop iterates the rounded count, so
 * a copy/fill may overshoot the requested destination by up to seven words (the
 * documented GBA behavior). A fill reads its one fixed word once and replicates
 * it. Destination bytes go through the public byte-lane projector, keeping the
 * existing I/O and unmapped no-op policy. The CpuSet executor body is left
 * untouched; this is a deliberate duplicate, not a shared refactor. */
static bool gbl_cpu_hle_swi_execute_cpufastset(
    gbl_machine *machine, const gbl_cpu_unit *unit,
    const gbl_machine_time_preview *time_preview)
{
    const gbl_hle_plan *plan;
    uint32_t align_mask;
    uint32_t source_base;
    uint32_t destination_base;
    uint32_t open_bus;
    uint32_t fixed_value = 0u;
    uint32_t index;

    if (machine == NULL || unit == NULL || time_preview == NULL) {
        return false;
    }
    plan = &unit->hle_plan;
    /* The caller only invokes this for kind == GBL_CPU_UNIT_HLE_SWI; a
     * count-0 or guarded refusal converts the unit to GBL_CPU_UNIT_HLE_STOP
     * before the run loop can reach execution. */
    if (plan->count == 0u) {
        return true;
    }
    align_mask = (uint32_t)plan->unit_width - UINT32_C(1);
    source_base = plan->source_address & ~align_mask;
    destination_base = plan->destination_address & ~align_mask;
    open_bus = machine->open_bus;

    /* A fill reads its one fixed source word once and reuses it. */
    if (plan->fill) {
        gbl_bus_result fixed_result;
        uint32_t next_open_bus;

        if (!gbl_bus_project_read(machine, time_preview, source_base,
                                  plan->unit_width,
                                  GBL_BUS_CLASS_NONSEQUENTIAL,
                                  GBL_BUS_ROLE_DATA, open_bus,
                                  &fixed_result, &next_open_bus) ||
            fixed_result.status != GBL_BUS_STATUS_OK) {
            return false;
        }
        fixed_value = fixed_result.value;
        open_bus = next_open_bus;
    }

    for (index = 0u; index < plan->count; ++index) {
        uint32_t value;
        uint32_t destination;
        uint32_t lane;

        if (plan->fill) {
            value = fixed_value;
        } else {
            gbl_bus_result source_result;
            uint32_t next_open_bus;

            if (!gbl_bus_project_read(
                    machine, time_preview,
                    source_base + index * (uint32_t)plan->unit_width,
                    plan->unit_width, GBL_BUS_CLASS_NONSEQUENTIAL,
                    GBL_BUS_ROLE_DATA, open_bus, &source_result,
                    &next_open_bus) ||
                source_result.status != GBL_BUS_STATUS_OK) {
                return false;
            }
            value = source_result.value;
            open_bus = next_open_bus;
        }
        destination =
            destination_base + index * (uint32_t)plan->unit_width;
        for (lane = 0u; lane < (uint32_t)plan->unit_width; ++lane) {
            (void)gbl_bus_project_write_lane(
                machine, destination + lane,
                (uint8_t)((value >> (lane * 8u)) & UINT32_C(0xFF)),
                plan->unit_width);
        }
    }
    /* Match a normal data-access run: reads chain the open-bus latch. The
     * trailing fetch scheduled by the SWI dispatch owns invalidation of the
     * sequential DMA stream, so no clear here. */
    machine->open_bus = open_bus;
    return true;
}

/* Commit the Halt service. The wake condition is the existing HALTED power
 * state's `(IF & IE) != 0` pending path, which ignores IME and CPSR.I. When no
 * interrupt is pending, enter HALTED and let the run loop's wait path own the
 * wake; when one is already pending, return immediately and leave the machine
 * RUNNING. IF, IE, IME, and CPSR are never modified here. */
/* Read one byte through the HLE time preview. */
static bool gbl_hle_lz77_project_byte(
    gbl_machine *machine, const gbl_machine_time_preview *time_preview,
    uint32_t address, uint32_t *open_bus, uint8_t *value_out)
{
    gbl_bus_result result;
    uint32_t next_open_bus;

    if (!gbl_bus_project_read(machine, time_preview, address, 1u,
                              GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_ROLE_DATA,
                              *open_bus, &result, &next_open_bus) ||
        result.status != GBL_BUS_STATUS_OK) {
        return false;
    }
    *open_bus = next_open_bus;
    *value_out = (uint8_t)(result.value & UINT32_C(0xFF));
    return true;
}

static bool gbl_hle_lz77_project_halfword(
    gbl_machine *machine, const gbl_machine_time_preview *time_preview,
    uint32_t address, uint32_t *open_bus, uint16_t *value_out)
{
    gbl_bus_result result;
    uint32_t next_open_bus;

    if (!gbl_bus_project_read(machine, time_preview, address, 2u,
                              GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_ROLE_DATA,
                              *open_bus, &result, &next_open_bus) ||
        result.status != GBL_BUS_STATUS_OK) {
        return false;
    }
    *open_bus = next_open_bus;
    *value_out = (uint16_t)(result.value & UINT32_C(0xFFFF));
    return true;
}

/* Execute a planned LZ77UnCompVram decode. Literals and back-references are
 * read through the projection; output is written as halfwords, and a trailing
 * odd byte stays pending and is never written. */
static bool gbl_cpu_hle_swi_execute_lz77(
    gbl_machine *machine, const gbl_cpu_unit *unit,
    const gbl_machine_time_preview *time_preview)
{
    const gbl_hle_plan *plan;
    uint32_t source;
    uint32_t destination;
    uint32_t size;
    uint32_t produced = 0u;
    uint32_t consumed = 0u;
    uint32_t written = 0u;
    uint32_t open_bus;
    uint16_t pending = 0u;
    bool have_low = false;

    if (machine == NULL || unit == NULL || time_preview == NULL) {
        return false;
    }
    plan = &unit->hle_plan;
    source = plan->source_address + GBL_HLE_LZ77_HEADER_BYTES;
    destination = plan->destination_address;
    size = plan->decompressed_size;
    open_bus = machine->open_bus;
    while (produced < size) {
        uint8_t flags = 0u;
        int bit;

        if (!gbl_hle_lz77_project_byte(machine, time_preview,
                                       source + consumed, &open_bus,
                                       &flags)) {
            return false;
        }
        ++consumed;
        for (bit = 7; bit >= 0 && produced < size; --bit) {
            if ((flags & (uint8_t)(1u << (unsigned)bit)) != 0u) {
                uint8_t first = 0u;
                uint8_t second = 0u;
                uint32_t length;
                uint32_t distance;
                uint32_t index;

                if (!gbl_hle_lz77_project_byte(machine, time_preview,
                                               source + consumed, &open_bus,
                                               &first) ||
                    !gbl_hle_lz77_project_byte(machine, time_preview,
                                               source + consumed + 1u,
                                               &open_bus, &second)) {
                    return false;
                }
                consumed += 2u;
                length = (uint32_t)(first >> 4) + 3u;
                distance = ((((uint32_t)first & UINT32_C(0x0F)) << 8) |
                            (uint32_t)second) + 1u;
                if (distance > produced || length > size - produced) {
                    return false;
                }
                for (index = 0u; index < length; ++index) {
                    const uint32_t target = produced - distance;
                    uint16_t half = 0u;

                    if (!gbl_hle_lz77_project_halfword(
                            machine, time_preview,
                            destination + (target & ~UINT32_C(1)), &open_bus,
                            &half)) {
                        return false;
                    }
                    gbl_hle_lz77_emit(
                        machine, destination, &written, &pending, &have_low,
                        (uint8_t)((half >> ((target & 1u) * 8u)) &
                                  UINT32_C(0xFF)));
                    ++produced;
                }
            } else {
                uint8_t literal = 0u;

                if (!gbl_hle_lz77_project_byte(machine, time_preview,
                                               source + consumed, &open_bus,
                                               &literal)) {
                    return false;
                }
                ++consumed;
                gbl_hle_lz77_emit(machine, destination, &written, &pending,
                                  &have_low, literal);
                ++produced;
            }
        }
    }
    machine->open_bus = open_bus;
    return true;
}

static bool gbl_cpu_hle_swi_execute_halt(gbl_machine *machine)
{
    const uint16_t pending = (uint16_t)(machine->interrupt_flags &
                                        machine->interrupt_enable &
                                        UINT16_C(0x3FFF));

    if (pending == 0u) {
        machine->power_state = GBL_MACHINE_POWER_HALTED;
    }
    return true;
}

/* Commit the IntrWait/VBlankIntrWait service. The planner already cleared the
 * discarded flag bits (or the already-matched bits) into `flag_word_after`;
 * write that 16-bit word now. The r0=0 immediate case returns without entering
 * the wait. Otherwise record the wait state and enter HALTED so the boundary
 * sampler can run the guest handler; the post-sampler completion check clears
 * the matched bits and the wait state after the handler returns. CPSR.I and IE
 * are never modified here, and IME=1 was committed by the planner's data slot. */
static bool gbl_cpu_hle_swi_execute_intrwait(gbl_machine *machine,
                                             const gbl_cpu_unit *unit)
{
    const gbl_hle_plan *plan = &unit->hle_plan;

    if (plan->wait_write) {
        gbl_cpu_hle_write_flag_word(machine, plan->flag_word_after);
    }
    if (!plan->wait_immediate) {
        machine->cpu.intrwait_active = true;
        machine->cpu.intrwait_flags = plan->wait_flags;
        machine->power_state = GBL_MACHINE_POWER_HALTED;
    }
    return true;
}

/* Commit-time HLE SWI dispatcher: route each unit to the executor for the
 * planner tag recorded in its plan. The CpuSet body is unchanged behind this
 * seam; an unplanned or async tag is refused rather than mis-executed. */
static bool gbl_cpu_hle_swi_execute(
    gbl_machine *machine, const gbl_cpu_unit *unit,
    const gbl_machine_time_preview *time_preview)
{
    if (machine == NULL || unit == NULL || time_preview == NULL) {
        return false;
    }
    switch (unit->hle_plan.planner) {
    case GBL_HLE_PLANNER_CPUSET:
        return gbl_cpu_hle_swi_execute_cpuset(machine, unit, time_preview);
    case GBL_HLE_PLANNER_CPUFASTSET:
        return gbl_cpu_hle_swi_execute_cpufastset(machine, unit,
                                                  time_preview);
    case GBL_HLE_PLANNER_HALT:
        return gbl_cpu_hle_swi_execute_halt(machine);
    case GBL_HLE_PLANNER_DIV:
    case GBL_HLE_PLANNER_SQRT:
        /* Pure register services: the planner scheduled every effect and the
         * fixed charge, so execution has no memory work to perform. */
        return true;
    case GBL_HLE_PLANNER_LZ77:
        return gbl_cpu_hle_swi_execute_lz77(machine, unit, time_preview);
    case GBL_HLE_PLANNER_RLVRAM:
    case GBL_HLE_PLANNER_RLWRAM:
    case GBL_HLE_PLANNER_LZ77WRAM:
    case GBL_HLE_PLANNER_HUFF:
        return gbl_cpu_hle_swi_execute_decompress(machine, unit,
                                                  time_preview);
    case GBL_HLE_PLANNER_REGISTERRAMRESET:
        return gbl_cpu_hle_swi_execute_registerramreset(machine, unit);
    case GBL_HLE_PLANNER_INTRWAIT:
    case GBL_HLE_PLANNER_VBLANKINTRWAIT:
        return gbl_cpu_hle_swi_execute_intrwait(machine, unit);
    case GBL_HLE_PLANNER_NONE:
    case GBL_HLE_PLANNER_IRQ:
    default:
        return false;
    }
}

/* Complete an active IntrWait/VBlankIntrWait whose flag word has a matched bit:
 * clear those bits, clear the wait state, and leave the machine RUNNING so the
 * caller resumes decode. Returns false (machine unchanged) when no bit is
 * matched, so the caller can re-enter HALTED. Charges no cycles and emits no
 * trace record; the wait cycles were already charged by gbl_cpu_wait_halted. */
static bool gbl_cpu_hle_intrwait_complete(gbl_machine *machine)
{
    const uint16_t flag_word = gbl_cpu_hle_flag_word(machine);
    const uint16_t matched =
        (uint16_t)(flag_word & machine->cpu.intrwait_flags);

    if (matched == 0u) {
        return false;
    }
    gbl_cpu_hle_write_flag_word(machine,
                                (uint16_t)(flag_word & (uint16_t)~matched));
    machine->cpu.intrwait_active = false;
    machine->cpu.intrwait_flags = 0u;
    return true;
}

static gbl_bus_result gbl_cpu_internal(gbl_machine *machine,
                                       uint64_t cycles,
                                       gbl_audio_stage *direct)
{
    if (direct == NULL) {
        return gbl_bus_internal(machine, cycles);
    }
    gbl_machine_direct_advance(machine, cycles, direct);
    return (gbl_bus_result){ GBL_BUS_STATUS_OK, GBL_BUS_OUTCOME_NONE, 0u,
                             cycles, GBL_BUS_CLASS_NONSEQUENTIAL };
}

static gbl_bus_result gbl_cpu_data_write(
    gbl_audio_stage *direct, gbl_machine *machine, uint32_t address,
    uint8_t width, gbl_bus_access_class access_class, uint32_t value,
    uint64_t cycles)
{
    if (direct == NULL) {
        return gbl_bus_write(machine, address, width, access_class, value);
    }
    return gbl_bus_direct_access_quoted(machine, GBL_BUS_DIRECTION_WRITE,
                                        GBL_BUS_ROLE_DATA, address, width,
                                        access_class, value, cycles, direct);
}

static bool gbl_cpu_direct_ram_span(uint32_t address, uint8_t width)
{
    const gbl_bus_region region = gbl_bus_region_for_address(address);

    return (region == GBL_BUS_REGION_EWRAM ||
            region == GBL_BUS_REGION_IWRAM) &&
           gbl_bus_region_for_address(address + ((uint32_t)width - 1u)) ==
               region;
}

/* Decides, before anything changes, whether this decoded unit can run with no
 * time preview: it reaches no queued event, writes only work RAM, and could
 * not be refused by the preview path. Then only time, audio, the open-bus
 * latch and the CPU's own effects move, so there is nothing for a preview to
 * commit and no commit validation or preview comparison runs. Decoded accesses
 * are aligned to their width, so none is a request the bus would refuse. Every
 * "no" takes the preview path, which names the refusal. Fills the unit's cycle
 * costs, which the preview path recomputes. admit waives rules, for tests
 * only. */
static bool gbl_cpu_direct_eligible(
    const gbl_machine *machine, gbl_cpu_unit *unit,
    const gbl_run_options *options, uint64_t remaining_budget,
    const gbl_audio_capture *capture, size_t staging_capacity,
    uint64_t capture_end_cycle, uint32_t admit)
{
    gbl_run_reason reason;
    uint64_t target;
    size_t index;

    if ((admit & GBL_CPU_PATH_ADMIT_KIND) == 0u &&
        ((unit->kind != GBL_CPU_UNIT_REFILL &&
          unit->kind != GBL_CPU_UNIT_DATA_PROCESSING &&
          unit->kind != GBL_CPU_UNIT_TRANSFER &&
          unit->kind != GBL_CPU_UNIT_SEQUENTIAL &&
          unit->kind != GBL_CPU_UNIT_BRANCH) ||
         unit->asynchronous || unit->hle_internal_cycles != 0u)) {
        return false;
    }
    /* A loaded refill target is not known until the read is made. */
    if ((admit & GBL_CPU_PATH_ADMIT_RESULT_FETCH) == 0u &&
        unit->fetch_address_from_result) {
        return false;
    }
    /* A commit would normalize these; the direct path does not. */
    if ((admit & GBL_CPU_PATH_ADMIT_STATE) == 0u &&
        (machine->audio.cycle_anchor != machine->master_cycles ||
         machine->ppu.dispcnt != machine->dispcnt ||
         machine->interrupt_enable > UINT16_C(0x3FFF) ||
         machine->interrupt_master_enable > UINT16_C(1))) {
        return false;
    }
    if (machine->event_count > GBL_EVENT_CAPACITY ||
        machine->input_event_count > GBL_INPUT_EVENT_CAPACITY ||
        machine->input_event_cursor > machine->input_event_count ||
        !gbl_cpu_refresh_cycle_cost_for_machine(machine, unit)) {
        return false;
    }
    if ((admit & GBL_CPU_PATH_STALE_QUOTE) != 0u) {
        /* Tests only: make one carried access cycle stale while moving the
         * matching aggregate with it, so the unit stays eligible. Execution
         * must consume the carried quote, so the differential catches this;
         * re-quoting at execution would hide it. */
        uint64_t *carried = unit->data_slot_count > 0u
                                ? &unit->data_access_cycles[0]
                                : &unit->fetch_access_cycles[0];

        *carried += UINT64_C(1);
        unit->bus_cycle_cost += UINT64_C(1);
        unit->cycle_cost += UINT64_C(1);
    }
    if (!gbl_cpu_preflight(machine, unit,
                           (admit & GBL_CPU_PATH_ADMIT_BUDGET) != 0u
                               ? UINT64_MAX
                               : remaining_budget,
                           NULL, 0u, &reason)) {
        return false;
    }
    for (index = 0u; index < unit->data_slot_count; ++index) {
        const gbl_cpu_data_slot *slot = &unit->data_slots[index];

        if ((admit & GBL_CPU_PATH_ADMIT_WRITE) == 0u &&
            slot->operation == GBL_CPU_DATA_WRITE &&
            !gbl_cpu_direct_ram_span(slot->address, slot->width)) {
            return false;
        }
    }
    if ((admit & GBL_CPU_PATH_ADMIT_TRACE) == 0u &&
        !gbl_cpu_trace_preflight(
            options,
            gbl_cpu_trace_required_records(unit, options->category_mask),
            &reason)) {
        return false;
    }
    if (unit->cycle_cost > UINT64_MAX - machine->master_cycles) {
        return false;
    }
    target = machine->master_cycles + unit->cycle_cost;
    if ((admit & GBL_CPU_PATH_ADMIT_EVENT) == 0u) {
        for (index = 0u; index < machine->event_count; ++index) {
            if (machine->events[index].cycle <= target) {
                return false;
            }
        }
    }
    if ((admit & GBL_CPU_PATH_ADMIT_AUDIO) == 0u && capture != NULL &&
        machine->master_cycles < capture_end_cycle) {
        const uint64_t end =
            target < capture_end_cycle ? target : capture_end_cycle;
        const uint64_t bytes =
            (end / GBL_AUDIO_SAMPLE_CYCLES -
             machine->master_cycles / GBL_AUDIO_SAMPLE_CYCLES) *
            GBL_AUDIO_FRAME_BYTES;

        if (bytes > staging_capacity ||
            bytes > capture->capacity - capture->bytes_written ||
            capture->bytes_written > GBL_AUDIO_MAX_CAPTURE_BYTES - bytes) {
            return false;
        }
    }
    return true;
}

gbl_run_status gbl_cpu_run_audio(gbl_machine *machine,
                                 const gbl_run_options *options,
                                 gbl_run_result *result,
                                 gbl_audio_capture *capture,
                                 uint8_t *staging,
                                 size_t staging_capacity,
                                 uint64_t capture_end_cycle)
{
    return gbl_cpu_run_audio_path(machine, options, result, capture, staging,
                                  staging_capacity, capture_end_cycle, 0u,
                                  NULL);
}

gbl_run_status gbl_cpu_run_audio_path(
    gbl_machine *machine, const gbl_run_options *options,
    gbl_run_result *result, gbl_audio_capture *capture, uint8_t *staging,
    size_t staging_capacity, uint64_t capture_end_cycle, uint32_t path_flags,
    uint64_t *fast_units)
{
    gbl_run_options run_options;
    gbl_run_result run_result = {
        .termination = GBL_RUN_TIMEOUT,
        .reason = GBL_RUN_REASON_CYCLE_BUDGET,
        .wait_cycles = 0u,
        .wake_cycle = 0u,
        .wake_source_mask = 0u,
        .power_cause = GBL_CPU_POWER_CAUSE_NONE
    };
    uint64_t completed_units = 0u;
    uint64_t wait_event_work = 0u;

    if (machine == NULL || options == NULL || result == NULL ||
        !machine->initialized || machine->rom == NULL ||
        machine->rom_length == 0u ||
        gbl_cpu_ranges_overlap(machine, sizeof(*machine), result,
                               sizeof(*result)) ||
        gbl_cpu_ranges_overlap(options, sizeof(*options), result,
                               sizeof(*result)) ||
        gbl_cpu_ranges_overlap(result, sizeof(*result), machine->rom,
                               machine->rom_length)) {
        return GBL_RUN_STATUS_INVALID_ARGUMENT;
    }
    if (!gbl_cpu_trace_options_valid(machine, options, result)) {
        return GBL_RUN_STATUS_INVALID_ARGUMENT;
    }
    if (!gbl_cpu_audio_capture_arguments_valid(
            machine, options, result, capture, staging, staging_capacity,
            capture_end_cycle)) {
        return GBL_RUN_STATUS_INVALID_ARGUMENT;
    }
    run_options = *options;

    for (;;) {
        gbl_cpu_unit unit;
        gbl_run_reason preflight_reason;
        gbl_cpu_pipeline_entry fetched[2] = { { 0u, 0u, 0u, false },
                                              { 0u, 0u, 0u, false } };
        gbl_trace_record trace_records[GBL_CPU_TRACE_UNIT_RECORD_MAX];
        gbl_time_operation time_operations[GBL_TIME_OPERATION_MAX];
        gbl_machine_time_preview prepared_time;
        gbl_machine_time_preview hle_time_preview;
        size_t time_operation_count = 0u;
        size_t trace_record_count = 0u;
        gbl_audio_stage audio_stage = { 0 };
        uint64_t unit_start_cycle;
        gbl_cpu_irq_observation boundary_irq = { 0 };
        bool asynchronous_irq = false;
        bool effects_committed_before_fetch = false;
        bool fast = false;
        gbl_audio_stage *direct = NULL;
        gbl_time_status time_status = GBL_TIME_STATUS_INVALID_ARGUMENT;
        const gbl_time_operation *refused_operation = NULL;

        if (machine->cpu.stopped) {
            run_result.termination = GBL_RUN_STOPPED;
            run_result.reason = gbl_cpu_stop_result(machine->cpu.stop_reason);
            if (machine->cpu.stop_reason == GBL_CPU_STOP_STOP_REQUESTED) {
                run_result.power_cause =
                    GBL_CPU_POWER_CAUSE_STOP_REQUESTED;
            } else if (machine->cpu.stop_reason ==
                       GBL_CPU_STOP_HALT_DEADLOCK) {
                run_result.power_cause =
                    GBL_CPU_POWER_CAUSE_HALT_DEADLOCK;
            }
            break;
        }
        if (machine->power_state == GBL_MACHINE_POWER_STOPPED) {
            machine->cpu.stopped = true;
            machine->cpu.stop_reason = GBL_CPU_STOP_STOP_REQUESTED;
            run_result.termination = GBL_RUN_STOPPED;
            run_result.reason = GBL_RUN_REASON_GUEST_STOP;
            run_result.power_cause = GBL_CPU_POWER_CAUSE_STOP_REQUESTED;
            break;
        }
        if (machine->power_state != GBL_MACHINE_POWER_RUNNING &&
            machine->power_state != GBL_MACHINE_POWER_HALTED) {
            run_result.termination = GBL_RUN_STOPPED;
            run_result.reason = GBL_RUN_REASON_INVALID_CPU_STATE;
            break;
        }
        if (run_options.unit_limit != 0u &&
            completed_units >= run_options.unit_limit) {
            run_result.termination = GBL_RUN_PROGRESS;
            run_result.reason = GBL_RUN_REASON_UNIT_LIMIT;
            break;
        }
        if (run_result.cycles >= run_options.cycle_budget) {
            break;
        }
        /* Sentinel gate: a guest handler that returned through LR_irq (or
         * LR_irq - 4 for `SUBS PC, LR, #4`) is intercepted here, before decode.
         * A handler that popped the entry frame directly also lands on the
         * sentinel because the entry wrote it into the frame's LR slot. The
         * pipeline is intentionally left untouched until the epilogue commits;
         * a preflight or trace refusal must not mutate the machine, and the
         * boundary sampler is skipped by !asynchronous_irq. */
        if (machine->cpu.irq_trampoline_active &&
            (machine->hle_service_mask & GBL_HLE_SERVICE_IRQ) != 0u &&
            (machine->cpu.execution_address == GBL_HLE_IRQ_RETURN_SENTINEL ||
             machine->cpu.execution_address ==
                 GBL_HLE_IRQ_RETURN_SENTINEL - UINT32_C(4))) {
            gbl_cpu_unit_reset(&unit);
            if (!gbl_cpu_plan_hle_irq_return(machine, &unit)) {
                run_result.termination = GBL_RUN_STOPPED;
                run_result.reason = GBL_RUN_REASON_INVALID_CPU_STATE;
                break;
            }
            asynchronous_irq = true;
        }
        {
            bool dma_pending =
                machine->bus_owner == GBL_MACHINE_BUS_OWNER_DMA;
            uint8_t channel_index;

            for (channel_index = 0u;
                 channel_index < GBL_DMA_CHANNEL_COUNT; ++channel_index) {
                if (machine->dma_channels[channel_index].pending ||
                    machine->dma_channels[channel_index].active) {
                    dma_pending = true;
                    break;
                }
            }
            if (dma_pending) {
                gbl_dma_step_result dma_step = { 0 };
                gbl_dma_step_result *dma_observations = NULL;
                size_t dma_observation_count = 0u;
                size_t dma_observation_capacity = 0u;
                size_t dma_observation_limit = 0u;
                size_t dma_observation_bytes = 0u;
                gbl_run_reason trace_reason = GBL_RUN_REASON_NONE;
                gbl_dma_status dma_status;
                gbl_time_status dma_time_status = GBL_TIME_STATUS_OK;
                uint64_t dma_bus_cycles;
                uint64_t dma_cycles;

                if ((run_options.category_mask &
                     (uint32_t)GBL_TRACE_DMA) != 0u &&
                    channel_index < GBL_DMA_CHANNEL_COUNT) {
                    if (!gbl_cpu_trace_preflight(&run_options, 1u,
                                                 &trace_reason)) {
                        run_result.termination = GBL_RUN_TRACE_OUTPUT_FULL;
                        run_result.reason = trace_reason;
                        break;
                    }
                    dma_observation_limit = 1u;
                    if (machine->dma_channels[channel_index].trigger_origin ==
                            GBL_DMA_TRIGGER_ORIGIN_SOUND_FIFO_A ||
                        machine->dma_channels[channel_index].trigger_origin ==
                            GBL_DMA_TRIGGER_ORIGIN_SOUND_FIFO_B) {
                        dma_observation_limit =
                            (size_t)GBL_DMA_OBSERVATION_CAPACITY;
                    }
                    dma_observation_capacity =
                        run_options.trace_buffer->capacity -
                        run_options.trace_buffer->count;
                    {
                        const uint64_t sequence_capacity =
                            UINT64_MAX -
                            run_options.trace_buffer->next_sequence;

                        if (sequence_capacity <
                            (uint64_t)dma_observation_capacity) {
                            dma_observation_capacity =
                                (size_t)sequence_capacity;
                        }
                    }
                    if (dma_observation_capacity > dma_observation_limit) {
                        dma_observation_capacity =
                            dma_observation_limit;
                    }
                    if (dma_observation_capacity >
                            SIZE_MAX / sizeof(*dma_observations) ||
                        dma_observation_capacity == 0u) {
                        run_result.termination = GBL_RUN_TRACE_OUTPUT_FULL;
                        run_result.reason =
                            GBL_RUN_REASON_TRACE_OUTPUT_FULL;
                        break;
                    }
                    dma_observation_bytes =
                        dma_observation_capacity * sizeof(*dma_observations);
                    if (machine->allocator.allocate == NULL ||
                        machine->allocator.release == NULL) {
                        run_result.termination = GBL_RUN_STOPPED;
                        run_result.reason = GBL_RUN_REASON_TIME_REFUSAL;
                        run_result.time_refusal_status =
                            GBL_TIME_STATUS_INVALID_ARGUMENT;
                        break;
                    }
                    dma_observations = machine->allocator.allocate(
                        machine->allocator.context, dma_observation_bytes);
                    if (dma_observations == NULL) {
                        run_result.termination = GBL_RUN_STOPPED;
                        run_result.reason = GBL_RUN_REASON_TIME_REFUSAL;
                        run_result.time_refusal_status =
                            GBL_TIME_STATUS_DMA_ALLOCATION;
                        break;
                    }
                    if (capture == NULL) {
                        dma_status = gbl_machine_dma_step_observed(
                            machine,
                            run_options.cycle_budget - run_result.cycles,
                            &dma_step, dma_observations,
                            dma_observation_capacity,
                            &dma_observation_count);
                    } else {
                        dma_status = gbl_machine_dma_step_observed_audio(
                            machine,
                            run_options.cycle_budget - run_result.cycles,
                            &dma_step, dma_observations,
                            dma_observation_capacity,
                            &dma_observation_count, capture, staging,
                            staging_capacity, capture_end_cycle,
                            &dma_time_status);
                    }
                } else if (capture != NULL) {
                    dma_status = gbl_machine_dma_step_observed_audio(
                        machine,
                        run_options.cycle_budget - run_result.cycles,
                        &dma_step, NULL, 0u, NULL, capture, staging,
                        staging_capacity, capture_end_cycle,
                        &dma_time_status);
                } else {
                    dma_status = gbl_machine_dma_step(
                        machine,
                        run_options.cycle_budget - run_result.cycles,
                        &dma_step);
                }
                if (dma_status == GBL_DMA_STATUS_IDLE) {
                    /* No pending work; proceed to the next CPU unit. */
                } else if (dma_status == GBL_DMA_STATUS_BUDGET_REFUSAL) {
                    run_result.termination = GBL_RUN_TIMEOUT;
                    run_result.reason = GBL_RUN_REASON_CYCLE_BUDGET;
                    gbl_cpu_release_dma_observations(
                        machine, dma_observations, dma_observation_bytes);
                    break;
                } else if (dma_status == GBL_DMA_STATUS_OUTPUT_REFUSAL) {
                    run_result.termination = GBL_RUN_TRACE_OUTPUT_FULL;
                    run_result.reason = GBL_RUN_REASON_TRACE_OUTPUT_FULL;
                    gbl_cpu_release_dma_observations(
                        machine, dma_observations, dma_observation_bytes);
                    break;
                } else if (dma_status != GBL_DMA_STATUS_OK) {
                    run_result.termination = GBL_RUN_STOPPED;
                    run_result.reason = dma_status ==
                                                GBL_DMA_STATUS_TIME_OVERFLOW
                                            ? GBL_RUN_REASON_COUNTER_OVERFLOW
                                            : GBL_RUN_REASON_TIME_REFUSAL;
                    run_result.time_refusal_status =
                        dma_time_status != GBL_TIME_STATUS_OK
                            ? dma_time_status
                            : dma_step.time_status != GBL_TIME_STATUS_OK
                                ? dma_step.time_status
                                : gbl_cpu_dma_refusal_status(dma_status);
                    run_result.has_dma_refusal = true;
                    run_result.dma_refusal =
                        (gbl_dma_refusal_observation){
                            dma_step.channel, dma_step.source_address,
                            dma_step.destination_address, dma_step.width,
                            dma_step.source_sequence,
                            dma_step.destination_sequence,
                            dma_step.refusal_cause
                        };
                    gbl_cpu_release_dma_observations(
                        machine, dma_observations, dma_observation_bytes);
                    break;
                } else {
                    dma_bus_cycles = dma_step.source_cycles +
                                     dma_step.destination_cycles;
                    dma_cycles = dma_step.startup_cycles + dma_bus_cycles;
                    if (dma_cycles >
                        run_options.cycle_budget - run_result.cycles) {
                        run_result.termination = GBL_RUN_STOPPED;
                        run_result.reason = GBL_RUN_REASON_COUNTER_OVERFLOW;
                        gbl_cpu_release_dma_observations(
                            machine, dma_observations,
                            dma_observation_bytes);
                        break;
                    }
                    run_result.cycles += dma_cycles;
                    run_result.bus_cycles += dma_bus_cycles;
                    run_result.internal_cycles += dma_step.startup_cycles;
                    run_result.dma_startup_cycles +=
                        dma_step.startup_cycles;
                    run_result.dma_source_cycles += dma_step.source_cycles;
                    run_result.dma_destination_cycles +=
                        dma_step.destination_cycles;
                    run_result.dma_pause_cycles += dma_cycles;
                    if (dma_step.accepted_units != 0u) {
                        run_result.dma_completed_units +=
                            dma_step.accepted_units;
                    } else if (dma_step.unit_completed) {
                        ++run_result.dma_completed_units;
                    }
                    if ((run_options.category_mask &
                         (uint32_t)GBL_TRACE_DMA) != 0u) {
                        gbl_cpu_trace_commit_dma(
                            run_options.trace_buffer, dma_observations,
                            dma_observation_count);
                    }
                    gbl_cpu_release_dma_observations(
                        machine, dma_observations, dma_observation_bytes);
                    continue;
                }
                gbl_cpu_release_dma_observations(
                    machine, dma_observations, dma_observation_bytes);
            }
        }
        if (machine->power_state == GBL_MACHINE_POWER_HALTED) {
            const uint64_t remaining =
                run_options.cycle_budget - run_result.cycles;

            if (gbl_cpu_wait_halted(
                    machine, remaining, &wait_event_work, &run_result,
                    capture, staging, staging_capacity,
                    capture_end_cycle)) {
                continue;
            }
            break;
        }
        if (!asynchronous_irq && machine->cpu.pipeline[0].valid &&
            machine->cpu.pipeline[1].valid) {
            boundary_irq.sampled = true;
            boundary_irq.sample_cycle = machine->master_cycles;
            boundary_irq.interrupt_flags =
                (uint16_t)(machine->interrupt_flags & UINT16_C(0x3FFF));
            boundary_irq.interrupt_enable =
                (uint16_t)(machine->interrupt_enable & UINT16_C(0x3FFF));
            boundary_irq.interrupt_master_enable =
                (uint16_t)(machine->interrupt_master_enable & UINT16_C(1));
            boundary_irq.cpsr = machine->cpu.cpsr;
            boundary_irq.next_instruction_address =
                machine->cpu.pipeline[0].address;
            boundary_irq.following_instruction_address =
                machine->cpu.pipeline[1].address;
            boundary_irq.eligible_sources = (uint16_t)(
                boundary_irq.interrupt_flags &
                boundary_irq.interrupt_enable);
            boundary_irq.eligible = boundary_irq.eligible_sources != 0u;
            boundary_irq.master_enabled =
                boundary_irq.interrupt_master_enable != 0u;
            boundary_irq.cpu_masked =
                (machine->cpu.cpsr & GBL_CPU_CPSR_I) != 0u;
            boundary_irq.accepted = boundary_irq.eligible &&
                                    boundary_irq.master_enabled &&
                                    !boundary_irq.cpu_masked;
            if (boundary_irq.accepted) {
                if ((machine->hle_service_mask & GBL_HLE_SERVICE_IRQ) != 0u) {
                    gbl_cpu_unit_reset(&unit);
                    if (!gbl_cpu_plan_hle_irq_entry(
                            machine, &unit,
                            boundary_irq.next_instruction_address)) {
                        run_result.termination = GBL_RUN_STOPPED;
                        run_result.reason = GBL_RUN_REASON_INVALID_CPU_STATE;
                        break;
                    }
                } else {
                    gbl_cpu_unit_reset(&unit);
                    if (!gbl_cpu_schedule_exception(&unit, GBL_EXCEPTION_IRQ)) {
                        run_result.termination = GBL_RUN_STOPPED;
                        run_result.reason = GBL_RUN_REASON_INVALID_CPU_STATE;
                        break;
                    }
                }
                unit.asynchronous = true;
                unit.instruction_address =
                    boundary_irq.next_instruction_address;
                unit.thumb_state =
                    (machine->cpu.cpsr & GBL_CPU_CPSR_T) != 0u;
                asynchronous_irq = true;
            }
        }
        /* IntrWait/VBlankIntrWait completion: run only after the boundary
         * sampler (so the handler can run) and before decode (so a matched
         * flag word resumes the guest), and never while an async IRQ unit is
         * planned or the trampoline is active (it would halt mid-handler).
         * Charges no cycles and emits no trace record; the wait cycles were
         * already charged by gbl_cpu_wait_halted. */
        if (!asynchronous_irq && !machine->cpu.irq_trampoline_active &&
            machine->cpu.intrwait_active) {
            if (!gbl_cpu_hle_intrwait_complete(machine)) {
                machine->power_state = GBL_MACHINE_POWER_HALTED;
                continue;
            }
            /* fall through to decode */
        }
        if (!asynchronous_irq && !gbl_cpu_decode(machine, &unit)) {
            run_result.termination = GBL_RUN_STOPPED;
            run_result.reason = GBL_RUN_REASON_INVALID_CPU_STATE;
            break;
        }
        if ((path_flags & GBL_CPU_PATH_SEED_DIFFERENCE) != 0u &&
            unit.internal_cycles < UINT8_MAX) {
            /* Tests only: perturb one used per-unit record before eligibility
             * quotes the unit, so the identical-hash proof must fail on a
             * seeded difference. Never a user option. */
            ++unit.internal_cycles;
        }
        if (machine->cpu.force_nonsequential_fetch &&
            unit.fetch_count != 0u) {
            unit.fetch_class[0] = GBL_BUS_CLASS_NONSEQUENTIAL;
        }
        unit_start_cycle = machine->master_cycles;
        if (unit.kind == GBL_CPU_UNIT_UNSUPPORTED ||
            unit.kind == GBL_CPU_UNIT_UNPREDICTABLE ||
            unit.kind == GBL_CPU_UNIT_LATER_ARCHITECTURE ||
            unit.kind == GBL_CPU_UNIT_HLE_STOP) {
            /* The CpuSet and CpuFastSet guard stops set Z before stopping with
             * no memory or register writes; the unsupported-service stop
             * touches nothing. */
            if (unit.kind == GBL_CPU_UNIT_HLE_STOP &&
                (unit.hle_stop_reason == GBL_CPU_STOP_HLE_CPUSET_GUARD ||
                 unit.hle_stop_reason ==
                     GBL_CPU_STOP_HLE_CPUFASTSET_GUARD)) {
                gbl_cpu_commit_effects(&machine->cpu, &unit);
            }
            machine->cpu.stopped = true;
            machine->cpu.stop_reason =
                unit.kind == GBL_CPU_UNIT_HLE_STOP
                    ? unit.hle_stop_reason
                    : unit.kind == GBL_CPU_UNIT_UNPREDICTABLE
                        ? GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION
                        : unit.kind == GBL_CPU_UNIT_LATER_ARCHITECTURE
                            ? GBL_CPU_STOP_LATER_ARCHITECTURE_INSTRUCTION
                            : GBL_CPU_STOP_UNSUPPORTED_INSTRUCTION;
            run_result.termination = GBL_RUN_STOPPED;
            run_result.reason = gbl_cpu_stop_result(machine->cpu.stop_reason);
            break;
        }
        /* Only HLE services read this; the builder copies into it at the
         * point where they sample. */
        if (unit.kind == GBL_CPU_UNIT_HLE_SWI) {
            gbl_machine_time_preview_reset(&hle_time_preview);
        }
        /* One pass prepares the unit and stages its audio. */
        if (capture != NULL && machine->master_cycles < capture_end_cycle) {
            audio_stage.staging = staging;
            audio_stage.capacity = staging_capacity;
            audio_stage.end_cycle = capture_end_cycle;
        }
        fast = (path_flags & GBL_CPU_PATH_SLOW) == 0u &&
               gbl_cpu_direct_eligible(
                   machine, &unit, &run_options,
                   run_options.cycle_budget - run_result.cycles, capture,
                   staging_capacity, capture_end_cycle, path_flags);
        if (fast) {
            direct = &audio_stage;
            if (fast_units != NULL) {
                ++*fast_units;
            }
        }
        if (!fast && !gbl_cpu_build_time_operations(
                machine, &unit, time_operations, &time_operation_count,
                &prepared_time, &hle_time_preview, &audio_stage,
                &time_status, &refused_operation)) {
            run_result.termination = GBL_RUN_STOPPED;
            run_result.reason = time_status == GBL_TIME_STATUS_INVALID_ARGUMENT
                                    ? GBL_RUN_REASON_INVALID_CPU_STATE
                                    : gbl_cpu_time_refusal_reason(time_status);
            run_result.time_refusal_status = time_status;
            if (refused_operation != NULL) {
                run_result.has_time_refusal_operation = true;
                run_result.time_refusal_operation = *refused_operation;
                /* ARM STR/STRB slots hold the whole source register. */
                if (refused_operation->width == 1u ||
                    refused_operation->width == 2u) {
                    run_result.time_refusal_operation.value &=
                        (UINT32_C(1) << (8u * refused_operation->width)) - 1u;
                }
            }
            break;
        }
        if (!fast && time_status != GBL_TIME_STATUS_OK) {
            run_result.termination = GBL_RUN_STOPPED;
            run_result.reason = gbl_cpu_time_refusal_reason(time_status);
            run_result.time_refusal_status = time_status;
            break;
        }
        if (!fast &&
            !gbl_cpu_preflight(machine, &unit,
                               run_options.cycle_budget - run_result.cycles,
                               time_operations, time_operation_count,
                               &preflight_reason)) {
            run_result.termination =
                preflight_reason == GBL_RUN_REASON_CYCLE_BUDGET
                    ? GBL_RUN_TIMEOUT
                    : GBL_RUN_STOPPED;
            run_result.reason = preflight_reason;
            break;
        }
        if (!fast &&
            !gbl_cpu_trace_preflight(
                &run_options,
                gbl_cpu_trace_required_records(&unit,
                                               run_options.category_mask),
                &preflight_reason)) {
            run_result.termination = GBL_RUN_TRACE_OUTPUT_FULL;
            run_result.reason = preflight_reason;
            break;
        }
        if (!fast && audio_stage.staging != NULL) {
            time_status = audio_stage.overflowed
                              ? GBL_TIME_STATUS_AUDIO_CAPTURE_LIMIT
                              : gbl_cpu_check_audio_capture(
                                    &prepared_time, capture,
                                    audio_stage.staged_bytes,
                                    capture_end_cycle);
            if (time_status != GBL_TIME_STATUS_OK) {
                run_result.termination = GBL_RUN_STOPPED;
                run_result.reason =
                    gbl_cpu_time_refusal_reason(time_status);
                run_result.time_refusal_status = time_status;
                break;
            }
        }
        if (unit.kind != GBL_CPU_UNIT_REFILL && !unit.asynchronous) {
            gbl_trace_record record = { 0 };

            record.guest_cycle = unit_start_cycle;
            record.category = GBL_TRACE_INSTRUCTION;
            record.instruction_address = unit.instruction_address;
            record.opcode = unit.opcode;
            if (!gbl_cpu_trace_stage(&run_options, trace_records,
                                     &trace_record_count, record)) {
                run_result.termination = GBL_RUN_STOPPED;
                run_result.reason = GBL_RUN_REASON_INVALID_CPU_STATE;
                break;
            }
        }
        if (unit.kind == GBL_CPU_UNIT_REFILL &&
            !gbl_cpu_fetch_unit(machine, direct, &unit, fetched,
                                &run_options, trace_records,
                                &trace_record_count)) {
            run_result.termination = GBL_RUN_STOPPED;
            run_result.reason = GBL_RUN_REASON_BUS_ERROR;
            break;
        }
        if (unit.kind == GBL_CPU_UNIT_EXCEPTION) {
            const uint32_t resume_address =
                unit.asynchronous
                    ? boundary_irq.next_instruction_address
                    : unit.instruction_address;
            const gbl_cpu_exception_context context =
                unit.asynchronous
                    ? (gbl_cpu_exception_context){
                          resume_address, resume_address, resume_address,
                          unit.thumb_state }
                    : (gbl_cpu_exception_context){
                          unit.instruction_address,
                          machine->cpu.pipeline[1].address,
                          unit.instruction_address,
                          (machine->cpu.cpsr & GBL_CPU_CPSR_T) != 0u };
            const gbl_cpu_status exception_status = gbl_cpu_enter_exception(
                machine, unit.exception_kind, &context);

            if (exception_status != GBL_CPU_STATUS_OK) {
                run_result.termination = GBL_RUN_STOPPED;
                run_result.reason =
                    exception_status == GBL_CPU_STATUS_COUNTER_OVERFLOW
                        ? GBL_RUN_REASON_COUNTER_OVERFLOW
                        : exception_status == GBL_CPU_STATUS_BUS_ERROR
                              ? GBL_RUN_REASON_BUS_ERROR
                              : GBL_RUN_REASON_INVALID_CPU_STATE;
                break;
            }
            {
                gbl_trace_record record = { 0 };

                record.guest_cycle = machine->master_cycles;
                record.category = GBL_TRACE_EXCEPTION;
                record.instruction_address = unit.instruction_address;
                record.opcode = unit.opcode;
                record.exception_kind = unit.exception_kind;
                if (!gbl_cpu_trace_stage(&run_options, trace_records,
                                         &trace_record_count, record)) {
                    run_result.termination = GBL_RUN_STOPPED;
                    run_result.reason = GBL_RUN_REASON_INVALID_CPU_STATE;
                    break;
                }
            }
            if (!unit.asynchronous) {
                machine->cpu.retired_instructions++;
                run_result.instructions++;
            }
            run_result.cycles += unit.cycle_cost;
            run_result.bus_cycles += unit.bus_cycle_cost;
            run_result.internal_cycles += unit.internal_cycle_cost;
            if (!fast && !gbl_cpu_time_preview_matches_machine(
                             machine, &prepared_time)) {
                machine->cpu.stopped = true;
                machine->cpu.stop_reason = GBL_CPU_STOP_INTERNAL_ERROR;
                run_result.termination = GBL_RUN_STOPPED;
                run_result.reason = GBL_RUN_REASON_INTERNAL_ERROR;
                break;
            }
            if (capture != NULL) {
                gbl_cpu_publish_audio_capture(
                    capture, staging, audio_stage.staged_bytes,
                    machine->master_cycles, capture_end_cycle);
            }
            if (boundary_irq.sampled) {
                if (unit.asynchronous) {
                    boundary_irq.entered = true;
                    boundary_irq.entry_cycle = machine->master_cycles;
                    boundary_irq.entry_internal_cycles =
                        unit.internal_cycle_cost;
                }
                machine->cpu.irq_observation = boundary_irq;
            }
            gbl_cpu_trace_commit(run_options.trace_buffer, trace_records,
                                 trace_record_count);
            run_result.termination = GBL_RUN_STOPPED;
            run_result.reason = GBL_RUN_REASON_GUEST_STOP;
            break;
        }
        if (unit.internal_cycles != 0u) {
            const gbl_bus_result internal_result =
                gbl_cpu_internal(machine, (uint64_t)unit.internal_cycles,
                                 direct);

            if (internal_result.status != GBL_BUS_STATUS_OK ||
                internal_result.cycles != (uint64_t)unit.internal_cycles) {
                run_result.termination = GBL_RUN_STOPPED;
                run_result.reason = GBL_RUN_REASON_BUS_ERROR;
                machine->cpu.stopped = true;
                machine->cpu.stop_reason = GBL_CPU_STOP_BUS_ERROR;
                break;
            }
        }
        /* HLE fixed cycle policy: charged exactly once here, through the
         * canonical time authority, before the CpuSet memory effects and the
         * next fetch. The guard path never reaches this block. */
        if (unit.hle_internal_cycles != 0u) {
            const gbl_bus_result internal_result =
                gbl_cpu_internal(machine, unit.hle_internal_cycles, direct);

            if (internal_result.status != GBL_BUS_STATUS_OK ||
                internal_result.cycles != unit.hle_internal_cycles) {
                run_result.termination = GBL_RUN_STOPPED;
                run_result.reason = GBL_RUN_REASON_BUS_ERROR;
                machine->cpu.stopped = true;
                machine->cpu.stop_reason = GBL_CPU_STOP_BUS_ERROR;
                break;
            }
        }
        {
            uint8_t data_index;

            for (data_index = 0u; data_index < unit.data_slot_count;
                 ++data_index) {
                const gbl_cpu_data_slot *slot =
                    &unit.data_slots[data_index];
                gbl_bus_result data_result;
                gbl_trace_record record = { 0 };

                if (slot->operation == GBL_CPU_DATA_READ) {
                    uint32_t value;

                    data_result =
                        fast ? gbl_bus_direct_access_quoted(
                                   machine, GBL_BUS_DIRECTION_READ,
                                   GBL_BUS_ROLE_DATA, slot->address,
                                   slot->width, slot->access_class, 0u,
                                   unit.data_access_cycles[data_index], direct)
                             : gbl_bus_read(machine, slot->address,
                                            slot->width, slot->access_class);
                    if (data_result.status != GBL_BUS_STATUS_OK) {
                        run_result.termination = GBL_RUN_STOPPED;
                        run_result.reason = GBL_RUN_REASON_BUS_ERROR;
                        machine->cpu.stopped = true;
                        machine->cpu.stop_reason = GBL_CPU_STOP_BUS_ERROR;
                        break;
                    }
                    value = gbl_cpu_transform_data_read(slot,
                                                        data_result.value);
                    unit.results[slot->result_index] = value;
                } else {
                    data_result = gbl_cpu_data_write(
                        direct,
                        machine, slot->address, slot->width,
                        slot->access_class, slot->write_value,
                        unit.data_access_cycles[data_index]);
                    if (data_result.status != GBL_BUS_STATUS_OK) {
                        run_result.termination = GBL_RUN_STOPPED;
                        run_result.reason = GBL_RUN_REASON_BUS_ERROR;
                        machine->cpu.stopped = true;
                        machine->cpu.stop_reason = GBL_CPU_STOP_BUS_ERROR;
                        break;
                    }
                }

                record.guest_cycle = machine->master_cycles;
                record.category = GBL_TRACE_BUS;
                record.instruction_address = unit.instruction_address;
                record.opcode = unit.opcode;
                record.address = slot->address;
                record.value = data_result.value;
                record.width = slot->width;
                record.access_class = data_result.access_class;
                record.bus_outcome = data_result.outcome;
                if (!gbl_cpu_trace_stage(&run_options, trace_records,
                                         &trace_record_count, record)) {
                    run_result.termination = GBL_RUN_STOPPED;
                    run_result.reason = GBL_RUN_REASON_INVALID_CPU_STATE;
                    break;
                }
            }
            if (data_index < unit.data_slot_count) {
                break;
            }
        }
        if (unit.kind == GBL_CPU_UNIT_HLE_IRQ) {
            if (!gbl_cpu_hle_irq_execute_entry(machine, &unit)) {
                run_result.termination = GBL_RUN_STOPPED;
                run_result.reason = GBL_RUN_REASON_INVALID_CPU_STATE;
                break;
            }
            if (boundary_irq.sampled) {
                boundary_irq.entered = true;
                boundary_irq.entry_cycle = machine->master_cycles;
                boundary_irq.entry_internal_cycles =
                    unit.internal_cycle_cost;
            }
        }
        if (!fast && unit.kind == GBL_CPU_UNIT_HLE_SWI &&
            !gbl_cpu_hle_swi_execute(machine, &unit, &hle_time_preview)) {
            run_result.termination = GBL_RUN_STOPPED;
            run_result.reason = GBL_RUN_REASON_BUS_ERROR;
            machine->cpu.stopped = true;
            machine->cpu.stop_reason = GBL_CPU_STOP_BUS_ERROR;
            break;
        }
        if (unit.post_data_internal_cycles != 0u) {
            const gbl_bus_result internal_result = gbl_cpu_internal(
                machine, (uint64_t)unit.post_data_internal_cycles, direct);

            if (internal_result.status != GBL_BUS_STATUS_OK ||
                internal_result.cycles !=
                    (uint64_t)unit.post_data_internal_cycles) {
                run_result.termination = GBL_RUN_STOPPED;
                run_result.reason = GBL_RUN_REASON_BUS_ERROR;
                machine->cpu.stopped = true;
                machine->cpu.stop_reason = GBL_CPU_STOP_BUS_ERROR;
                break;
            }
        }
        if (unit.post_data_pipeline_cycles != 0u) {
            /* The selected LDM-to-PC S pipeline interval is bus/model work.
             * The loaded target is already read by the refill path, so this
             * advances time without duplicating a guest memory transaction. */
            const gbl_bus_result pipeline_result = gbl_cpu_internal(
                machine, unit.post_data_pipeline_cost, direct);

            if (pipeline_result.status != GBL_BUS_STATUS_OK ||
                pipeline_result.cycles !=
                    unit.post_data_pipeline_cost) {
                run_result.termination = GBL_RUN_STOPPED;
                run_result.reason = GBL_RUN_REASON_BUS_ERROR;
                machine->cpu.stopped = true;
                machine->cpu.stop_reason = GBL_CPU_STOP_BUS_ERROR;
                break;
            }
        }
        if (unit.restore_cpsr_from_spsr) {
            /* The complete read and both refill slots were preflighted
             * against the uniform bus before this point. Preserve ARM's
             * exception-return order: commit original-bank loads, restore
             * CPSR, then issue state-width-correct refill requests. */
            gbl_cpu_commit_effects(&machine->cpu, &unit);
            effects_committed_before_fetch = true;
        }
        if (unit.kind != GBL_CPU_UNIT_REFILL &&
            !gbl_cpu_fetch_unit(machine, direct, &unit, fetched,
                                &run_options, trace_records,
                                &trace_record_count)) {
            run_result.termination = GBL_RUN_STOPPED;
            run_result.reason = GBL_RUN_REASON_BUS_ERROR;
            break;
        }

        if (unit.kind == GBL_CPU_UNIT_REFILL) {
            machine->cpu.pipeline[0] = fetched[0];
            machine->cpu.pipeline[1] = fetched[1];
        } else if (unit.kind == GBL_CPU_UNIT_BRANCH) {
            if (!effects_committed_before_fetch) {
                gbl_cpu_commit_effects(&machine->cpu, &unit);
            }
            if (unit.changes_state) {
                machine->cpu.cpsr =
                    (machine->cpu.cpsr & ~GBL_CPU_CPSR_T) |
                    (unit.thumb_state ? GBL_CPU_CPSR_T : 0u);
            }
            machine->cpu.execution_address = unit.branch_target;
            machine->cpu.pipeline[0] = fetched[0];
            machine->cpu.pipeline[1] = fetched[1];
            machine->cpu.retired_instructions++;
            run_result.instructions++;
        } else if (unit.kind == GBL_CPU_UNIT_HLE_IRQ) {
            /* Asynchronous entry: refill at the guest handler and continue
             * without retiring a guest instruction. */
            machine->cpu.execution_address = unit.fetch_address[0];
            machine->cpu.pipeline[0] = fetched[0];
            machine->cpu.pipeline[1] = fetched[1];
        } else if (unit.kind == GBL_CPU_UNIT_HLE_IRQ_RETURN) {
            /* Asynchronous epilogue: restore the frame and CPSR, resume at the
             * recorded return address minus four, and clear the pipeline so the
             * next decode refills at the interrupted instruction. */
            gbl_cpu_commit_effects(&machine->cpu, &unit);
            machine->cpu.execution_address =
                unit.hle_irq_return_address - UINT32_C(4);
            machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){ 0 };
            machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){ 0 };
            machine->cpu.irq_trampoline_active = false;
            /* The handler has returned, so complete an active IntrWait at the
             * return commit rather than only at the top of the next iteration:
             * a bounded run that stops on the unit limit immediately after this
             * epilogue must still observe the cleared matched bits and wait
             * state ("clears the matched bits on return"). When the handler did
             * not satisfy the wait, re-enter HALTED so the next iteration takes
             * the wait path. */
            if (machine->cpu.intrwait_active &&
                !gbl_cpu_hle_intrwait_complete(machine)) {
                machine->power_state = GBL_MACHINE_POWER_HALTED;
            }
        } else {
            gbl_cpu_commit_effects(&machine->cpu, &unit);
            machine->cpu.execution_address = machine->cpu.pipeline[1].address;
            machine->cpu.pipeline[0] = machine->cpu.pipeline[1];
            machine->cpu.pipeline[1] = fetched[0];
            machine->cpu.retired_instructions++;
            run_result.instructions++;
        }
        machine->cpu.next_fetch_sequential =
            unit.kind != GBL_CPU_UNIT_HLE_IRQ_RETURN;
        machine->cpu.force_nonsequential_fetch = false;
        if (!fast &&
            !gbl_cpu_time_preview_matches_machine(machine, &prepared_time)) {
            machine->cpu.stopped = true;
            machine->cpu.stop_reason = GBL_CPU_STOP_INTERNAL_ERROR;
            run_result.termination = GBL_RUN_STOPPED;
            run_result.reason = GBL_RUN_REASON_INTERNAL_ERROR;
            break;
        }
        if (capture != NULL) {
            gbl_cpu_publish_audio_capture(
                capture, staging, audio_stage.staged_bytes,
                machine->master_cycles,
                capture_end_cycle);
        }
        if (boundary_irq.sampled) {
            machine->cpu.irq_observation = boundary_irq;
        }
        completed_units++;
        run_result.cycles += unit.cycle_cost;
        run_result.bus_cycles += unit.bus_cycle_cost;
        run_result.internal_cycles += unit.internal_cycle_cost;
        gbl_cpu_trace_commit(run_options.trace_buffer, trace_records,
                             trace_record_count);
    }

    *result = run_result;
    return GBL_RUN_STATUS_OK;
}

gbl_run_status gbl_cpu_run(gbl_machine *machine,
                           const gbl_run_options *options,
                           gbl_run_result *result)
{
    return gbl_cpu_run_audio(machine, options, result, NULL, NULL, 0u, 0u);
}
