#ifndef GAMEBLOKE_STOP_NAMES_H
#define GAMEBLOKE_STOP_NAMES_H

/* One stop-kind, mode, time-status, and SWI-decode vocabulary shared by the
 * runner and the Libretro adapter. The names are project machine states, not
 * BIOS equivalence, compatibility, or hardware-accuracy claims. */

#include <stdbool.h>
#include <stdint.h>

#include "gamebloke/gamebloke.h"

/* Adapter-compatible hyphenated stop-kind name for every
 * gbl_cpu_stop_reason value. The runner keeps its own run-reason vocabulary;
 * this table names the CPU stop kind beside it. */
static inline const char *gbl_stop_name(gbl_cpu_stop_reason reason)
{
    switch (reason) {
    case GBL_CPU_STOP_NONE: return "none";
    case GBL_CPU_STOP_UNSUPPORTED_INSTRUCTION: return "unsupported-instruction";
    case GBL_CPU_STOP_BUS_ERROR: return "bus-error";
    case GBL_CPU_STOP_COUNTER_OVERFLOW: return "counter-overflow";
    case GBL_CPU_STOP_RESET_NO_BIOS: return "reset-no-bios";
    case GBL_CPU_STOP_UNDEFINED_NO_BIOS: return "undefined-no-bios";
    case GBL_CPU_STOP_SWI_NO_BIOS: return "swi-no-bios";
    case GBL_CPU_STOP_PREFETCH_ABORT_NO_BIOS: return "prefetch-abort-no-bios";
    case GBL_CPU_STOP_DATA_ABORT_NO_BIOS: return "data-abort-no-bios";
    case GBL_CPU_STOP_IRQ_NO_BIOS: return "irq-no-bios";
    case GBL_CPU_STOP_FIQ_NO_BIOS: return "fiq-no-bios";
    case GBL_CPU_STOP_COPROCESSOR_NO_BIOS: return "coprocessor-no-bios";
    case GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION:
        return "unpredictable-instruction";
    case GBL_CPU_STOP_LATER_ARCHITECTURE_INSTRUCTION:
        return "later-architecture-instruction";
    case GBL_CPU_STOP_INTERNAL_ERROR: return "internal-error";
    case GBL_CPU_STOP_STOP_REQUESTED: return "stop-requested";
    case GBL_CPU_STOP_HALT_DEADLOCK: return "halt-deadlock";
    case GBL_CPU_STOP_UNSUPPORTED_HLE_SWI: return "unsupported-hle-swi";
    case GBL_CPU_STOP_HLE_CPUSET_GUARD: return "hle-cpuset-guard";
    case GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED:
        return "hle-service-not-implemented";
    case GBL_CPU_STOP_HLE_IRQ_HANDLER_ZERO: return "hle-irq-handler-zero";
    case GBL_CPU_STOP_HLE_IRQ_STACK_INVALID: return "hle-irq-stack-invalid";
    case GBL_CPU_STOP_HLE_IRQ_HANDLER_BIOS: return "hle-irq-handler-bios";
    case GBL_CPU_STOP_HLE_IRQ_HANDLER_IO: return "hle-irq-handler-io";
    case GBL_CPU_STOP_HLE_IRQ_HANDLER_UNALIGNED:
        return "hle-irq-handler-unaligned";
    case GBL_CPU_STOP_HLE_IRQ_HANDLER_UNMAPPED:
        return "hle-irq-handler-unmapped";
    case GBL_CPU_STOP_HLE_IRQ_NESTED: return "hle-irq-nested";
    case GBL_CPU_STOP_HLE_CPUFASTSET_GUARD: return "hle-cpufastset-guard";
    case GBL_CPU_STOP_HLE_DIV_ZERO: return "hle-div-zero";
    case GBL_CPU_STOP_HLE_LZ77_GUARD: return "hle-lz77-guard";
    case GBL_CPU_STOP_HLE_RL_GUARD: return "hle-rl-guard";
    case GBL_CPU_STOP_HLE_HUFF_GUARD: return "hle-huff-guard";
    }
    return "unknown";
}

static inline const char *gbl_stop_mode_name(uint32_t cpsr)
{
    switch (cpsr & UINT32_C(0x1F)) {
    case 0x10u: return "user";
    case 0x11u: return "fiq";
    case 0x12u: return "irq";
    case 0x13u: return "supervisor";
    case 0x17u: return "abort";
    case 0x1Bu: return "undefined";
    case 0x1Fu: return "system";
    default: return "unknown";
    }
}

/* Stable sub-reason names: the existing gbl_time_status vocabulary. */
static inline const char *gbl_stop_time_status_name(gbl_time_status status)
{
    switch (status) {
    case GBL_TIME_STATUS_OK: return "ok";
    case GBL_TIME_STATUS_INVALID_ARGUMENT: return "invalid-argument";
    case GBL_TIME_STATUS_BACKWARD: return "backward";
    case GBL_TIME_STATUS_CYCLE_OVERFLOW: return "cycle-overflow";
    case GBL_TIME_STATUS_SEQUENCE_EXHAUSTED: return "sequence-exhausted";
    case GBL_TIME_STATUS_GENERATION_EXHAUSTED: return "generation-exhausted";
    case GBL_TIME_STATUS_EVENT_CAPACITY: return "event-capacity";
    case GBL_TIME_STATUS_EVENT_DISPATCH_LIMIT: return "event-dispatch-limit";
    case GBL_TIME_STATUS_INPUT_CAPACITY: return "input-capacity";
    case GBL_TIME_STATUS_INPUT_OVERLAP: return "input-overlap";
    case GBL_TIME_STATUS_INPUT_MASK: return "input-mask";
    case GBL_TIME_STATUS_AUDIO_CAPTURE_LIMIT: return "audio-capture-limit";
    case GBL_TIME_STATUS_DMA_UNIT_REFUSAL: return "dma-unit-refusal";
    case GBL_TIME_STATUS_DMA_UNSUPPORTED: return "dma-unsupported";
    case GBL_TIME_STATUS_DMA_EVENT_DISPATCH_LIMIT:
        return "dma-event-dispatch-limit";
    case GBL_TIME_STATUS_DMA_INVALID_ARGUMENT: return "dma-invalid-argument";
    case GBL_TIME_STATUS_DMA_ALLOCATION: return "dma-allocation";
    }
    return "unknown";
}

/* Stable time-operation kind names for a refused operation. */
static inline const char *gbl_stop_time_operation_kind_name(
    gbl_time_operation_kind kind)
{
    switch (kind) {
    case GBL_TIME_OPERATION_INTERNAL: return "internal";
    case GBL_TIME_OPERATION_BUS_READ: return "bus-read";
    case GBL_TIME_OPERATION_BUS_WRITE: return "bus-write";
    }
    return "unknown";
}

/* Stable refusal-cause names shared by the runner result and the DMA
 * observation. */
static inline const char *gbl_stop_dma_refusal_cause_name(
    gbl_dma_refusal_cause cause)
{
    switch (cause) {
    case GBL_DMA_REFUSAL_CAUSE_NONE: return "none";
    case GBL_DMA_REFUSAL_CAUSE_DESTINATION_POLICY: return "destination-policy";
    case GBL_DMA_REFUSAL_CAUSE_SOURCE_INVALID: return "source-invalid";
    case GBL_DMA_REFUSAL_CAUSE_DESTINATION_INVALID: return "destination-invalid";
    case GBL_DMA_REFUSAL_CAUSE_SOURCE_QUOTE: return "source-quote";
    case GBL_DMA_REFUSAL_CAUSE_DESTINATION_QUOTE: return "destination-quote";
    case GBL_DMA_REFUSAL_CAUSE_STATE: return "state";
    case GBL_DMA_REFUSAL_CAUSE_TIME: return "time";
    case GBL_DMA_REFUSAL_CAUSE_CYCLE_OVERFLOW: return "cycle-overflow";
    }
    return "unknown";
}

/* JSON exception vocabulary. This is the runner's underscore spelling that
 * cmake/CheckResult.cmake pins; the Libretro log line keeps its own hyphenated
 * rendering. */
static inline const char *gbl_stop_exception_name(gbl_exception_kind kind)
{
    switch (kind) {
    case GBL_EXCEPTION_NONE: return "none";
    case GBL_EXCEPTION_RESET: return "reset";
    case GBL_EXCEPTION_UNDEFINED: return "undefined";
    case GBL_EXCEPTION_SWI: return "swi";
    case GBL_EXCEPTION_PREFETCH_ABORT: return "prefetch_abort";
    case GBL_EXCEPTION_DATA_ABORT: return "data_abort";
    case GBL_EXCEPTION_IRQ: return "irq";
    case GBL_EXCEPTION_FIQ: return "fiq";
    case GBL_EXCEPTION_COPROCESSOR: return "coprocessor";
    }
    return "unknown";
}

/* ARM and Thumb SWI encodings, mirroring the adapter's derivation. */
static inline bool gbl_stop_decode_swi(uint32_t opcode, uint8_t width,
                                       uint32_t *swi_out)
{
    if (swi_out == NULL) {
        return false;
    }
    if (width == 2u && (opcode & UINT32_C(0xFF00)) == UINT32_C(0xDF00)) {
        *swi_out = opcode & UINT32_C(0xFF);
        return true;
    }
    if (width == 4u &&
        (opcode & UINT32_C(0x0F000000)) == UINT32_C(0x0F000000)) {
        *swi_out = (opcode >> 16) & UINT32_C(0xFF);
        return true;
    }
    return false;
}

#endif /* GAMEBLOKE_STOP_NAMES_H */
