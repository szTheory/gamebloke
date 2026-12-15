#ifndef GBL_HLE_SERVICES_H
#define GBL_HLE_SERVICES_H

#include "gamebloke/gamebloke.h"

/* Closed hand-maintained HLE service registry.
 *
 * `contracts/hle-services.json` is the authority; the parity gate compares this
 * list to the contract by name, kind, SWI number, mask bit, and planner tag. Do
 * not generate this table from JSON at build time (the review model is the
 * hand-maintained list plus the gate). Each entry is
 * X(name, kind, swi, mask_bit, planner).
 *
 * The planner tag is `cpuset` for the implemented CpuSet SWI planner,
 * `cpufastset` for the implemented CpuFastSet SWI planner, `halt` for the
 * implemented Halt SWI planner (which also marks the `haltcnt` register row),
 * `intrwait` and `vblankintrwait` for the implemented flag-word wait planners,
 * `rlvram`, `rlwram` and `lz77wram` for the RLUnCompVram, RLUnCompWram and
 * LZ77UnCompWram decompression planner, `huff` for HuffUnComp,
 * `irq` for the implemented asynchronous boundary trampoline planner, and
 * `none` for a registered-but-unimplemented service; `none` dispatches to a
 * named terminal stop, never a real planner. `irq` and `register` rows carry
 * GBL_HLE_NO_SWI and are skipped by SWI dispatch. */
#define GBL_HLE_SERVICE_TABLE(X) \
    X(cpuset, swi, 11u, GBL_HLE_SERVICE_CPUSET, cpuset) \
    X(cpufastset, swi, 12u, GBL_HLE_SERVICE_CPUFASTSET, cpufastset) \
    X(halt, swi, 2u, GBL_HLE_SERVICE_HALT, halt) \
    X(intrwait, swi, 4u, GBL_HLE_SERVICE_INTRWAIT, intrwait) \
    X(vblankintrwait, swi, 5u, GBL_HLE_SERVICE_VBLANKINTRWAIT, vblankintrwait) \
    X(irq, irq, GBL_HLE_NO_SWI, GBL_HLE_SERVICE_IRQ, irq) \
    X(div, swi, 6u, GBL_HLE_SERVICE_DIV, div) \
    X(sqrt, swi, 8u, GBL_HLE_SERVICE_SQRT, sqrt) \
    X(lz77uncompvram, swi, 18u, GBL_HLE_SERVICE_LZ77UNCOMPVRAM, lz77) \
    X(registerramreset, swi, 1u, GBL_HLE_SERVICE_REGISTERRAMRESET, registerramreset) \
    X(haltcnt, register, GBL_HLE_NO_SWI, GBL_HLE_SERVICE_HALTCNT, halt) \
    X(rluncompvram, swi, 21u, GBL_HLE_SERVICE_RLUNCOMPVRAM, rlvram) \
    X(rluncompwram, swi, 20u, GBL_HLE_SERVICE_RLUNCOMPWRAM, rlwram) \
    X(lz77uncompwram, swi, 17u, GBL_HLE_SERVICE_LZ77UNCOMPWRAM, lz77wram) \
    X(huffuncomp, swi, 19u, GBL_HLE_SERVICE_HUFFUNCOMP, huff)

#endif
