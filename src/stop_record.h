#ifndef GAMEBLOKE_STOP_RECORD_H
#define GAMEBLOKE_STOP_RECORD_H

/* One stop-record capture shared by the runner and the Libretro adapter, so a
 * diagnostic log line and the additive result object name the same machine
 * state. This is project machine evidence, not a compatibility or hardware
 * accuracy claim. */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "gamebloke/gamebloke.h"
#include "stop_names.h"

typedef struct gbl_stop_record {
    bool present;
    const char *reason; /* runner run-reason vocabulary; NULL on the adapter */
    const char *kind;   /* shared stop-kind name */
    const char *subreason; /* gbl_time_status name, or "none" */
    uint32_t pc;
    uint32_t opcode;
    uint8_t width;
    bool opcode_valid;
    uint8_t cpsr_mode;
    gbl_cpu_last_exception last_exception;
    uint32_t swi;
    bool swi_valid;
} gbl_stop_record;

/* Read the faulting instruction from a throwaway machine copy. gbl_bus_read
 * commits emulated time and scheduler state; the guest has already stopped, so
 * the copy keeps the live observation (phase9/phase10/audio and the reported
 * cycle totals) byte-identical. A failed allocation or read leaves the opcode
 * unrecorded rather than guessing. */
static inline bool gbl_stop_read_opcode(const gbl_machine *machine,
                                        uint32_t address, uint8_t width,
                                        uint32_t *opcode_out)
{
    gbl_machine *scratch;
    gbl_bus_result read;
    bool valid = false;
    size_t index;

    if (machine == NULL || opcode_out == NULL ||
        machine->allocator.allocate == NULL ||
        machine->allocator.release == NULL) {
        return false;
    }
    scratch = machine->allocator.allocate(machine->allocator.context,
                                          sizeof *scratch);
    if (scratch == NULL) {
        return false;
    }
    for (index = 0u; index < sizeof *scratch; ++index) {
        ((unsigned char *)scratch)[index] =
            ((const unsigned char *)machine)[index];
    }
    read = gbl_bus_read(scratch, address, width,
                        GBL_BUS_CLASS_NONSEQUENTIAL);
    if (read.status == GBL_BUS_STATUS_OK) {
        *opcode_out = read.value;
        valid = true;
    }
    machine->allocator.release(machine->allocator.context, scratch,
                               sizeof *scratch);
    return valid;
}

/* Select the stop PC/opcode from the machine snapshot. When an exception
 * occurred, use the faulting address and re-read the instruction: exception
 * entry has already replaced execution_address with the vector and cleared the
 * pipeline. Without an exception, use the live execution address and pipeline
 * head. */
static inline void gbl_stop_capture(gbl_stop_record *out,
                                    const gbl_machine *machine, bool stopped,
                                    const char *reason,
                                    gbl_time_status time_status)
{
    if (out == NULL || machine == NULL) {
        return;
    }
    *out = (gbl_stop_record){ 0 };
    out->present = stopped;
    out->reason = reason;
    out->kind = gbl_stop_name(machine->cpu.stop_reason);
    out->subreason = time_status == GBL_TIME_STATUS_OK
                         ? "none"
                         : gbl_stop_time_status_name(time_status);
    out->last_exception = machine->cpu.last_exception;
    out->cpsr_mode = (uint8_t)(machine->cpu.cpsr & UINT32_C(0x1F));
    if (!stopped) {
        return;
    }
    if (machine->cpu.last_exception.kind != GBL_EXCEPTION_NONE) {
        const gbl_cpu_last_exception *exception =
            &machine->cpu.last_exception;

        out->pc = exception->fault_address;
        out->width = exception->thumb_state ? 2u : 4u;
        if ((exception->kind == GBL_EXCEPTION_SWI ||
             exception->kind == GBL_EXCEPTION_UNDEFINED) &&
            exception->fault_address < UINT32_C(0x0E000000)) {
            out->opcode_valid = gbl_stop_read_opcode(
                machine, exception->fault_address, out->width, &out->opcode);
        }
    } else {
        out->pc = machine->cpu.execution_address;
        if (machine->cpu.pipeline[0].valid) {
            out->opcode = machine->cpu.pipeline[0].opcode;
            out->width = machine->cpu.pipeline[0].width;
            out->opcode_valid = true;
        }
    }
    if (out->opcode_valid) {
        out->swi_valid =
            gbl_stop_decode_swi(out->opcode, out->width, &out->swi);
    }
}

#endif /* GAMEBLOKE_STOP_RECORD_H */
