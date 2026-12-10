#ifndef GBL_HLE_SERVICES_H
#define GBL_HLE_SERVICES_H

#include "gamebloke/gamebloke.h"

/* Closed hand-maintained HLE service registry.
 *
 * `contracts/hle-services.json` is the authority; the parity gate compares this
 * list to the contract by name and SWI number. Do not generate this table from
 * JSON at build time (the review model is the hand-maintained list plus the
 * gate). Each entry is X(name, swi, mask_bit). */
#define GBL_HLE_SERVICE_TABLE(X) \
    X(cpuset, 11u, GBL_HLE_SERVICE_CPUSET)

#endif
