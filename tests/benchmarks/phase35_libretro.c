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
