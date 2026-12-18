/* The included adapter uses clock_gettime; the POSIX feature-test macro
 * must be defined before any system header, and this wrapper includes
 * gamebloke.h first. */
#define _POSIX_C_SOURCE 200809L

#include "gamebloke/gamebloke.h"
#include "libretro.h"

gbl_machine *gbl_phase35_retro_machine(void);
bool gbl_phase35_retro_stopped(void);

#include "../../adapters/libretro/gamebloke_libretro.c"

gbl_machine *gbl_phase35_retro_machine(void)
{
    return gbl_retro_machine;
}

bool gbl_phase35_retro_stopped(void)
{
    return gbl_retro_terminal_reported;
}
