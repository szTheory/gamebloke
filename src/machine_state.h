#ifndef GBL_MACHINE_STATE_H
#define GBL_MACHINE_STATE_H

#include "gamebloke/gamebloke.h"

/* Same-cycle dispatch order. A timer event uses its timer index (0-3) and a
 * DMA event adds its channel to the base. The decoder refuses other values. */
#define GBL_KEYPAD_EVENT_PRIORITY 4u
#define GBL_DMA_EVENT_PRIORITY_BASE 5u
#define GBL_PPU_EVENT_PRIORITY 9u

/* Private same-build checkpoint codec. The fixed payload size is stable for
 * a loaded HLE profile. Encoding validates live values independently.
 * The payload excludes ROM and allocator bindings.
 */
/* gbl_timer_read over any timer bank at any cycle. address must be a timer
 * register byte. */
uint8_t gbl_timer_read_state(const gbl_timer_state *timers, uint64_t cycle,
                             uint32_t address);

size_t gbl_machine_checkpoint_size(const gbl_machine *machine);
bool gbl_machine_checkpoint_encode(const gbl_machine *machine,
                                   uint8_t *destination, size_t capacity);
bool gbl_machine_checkpoint_decode(const uint8_t *payload, size_t length,
                                   gbl_machine *staging);
bool gbl_machine_checkpoint_publish(gbl_machine *receiving,
                                    const gbl_machine *staging);

#endif
