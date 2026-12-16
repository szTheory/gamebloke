#ifndef GBL_MACHINE_STATE_H
#define GBL_MACHINE_STATE_H

#include "gamebloke/gamebloke.h"

/* Private same-build checkpoint codec. The fixed payload size is stable for
 * a loaded HLE profile. Encoding validates live values independently.
 * The payload excludes ROM and allocator bindings.
 */
size_t gbl_machine_checkpoint_size(const gbl_machine *machine);
bool gbl_machine_checkpoint_encode(const gbl_machine *machine,
                                   uint8_t *destination, size_t capacity);
bool gbl_machine_checkpoint_decode(const uint8_t *payload, size_t length,
                                   gbl_machine *staging);
bool gbl_machine_checkpoint_publish(gbl_machine *receiving,
                                    const gbl_machine *staging);

#endif
