#include "gamebloke/gamebloke.h"
#include "audio_internal.h"
#include "dma_internal.h"
#include "machine_state.h"
#include "ppu_internal.h"

#define GBL_EWRAM_MASK 0x3FFFFu
#define GBL_IWRAM_MASK 0x7FFFu
#define GBL_VRAM_MASK 0x1FFFFu
#define GBL_ROM_MASK 0x1FFFFFFu

static bool gbl_bus_width_is_valid(uint8_t width)
{
    return width == 1u || width == 2u || width == 4u;
}

static bool gbl_bus_class_is_valid(gbl_bus_access_class access_class)
{
    return access_class == GBL_BUS_CLASS_NONSEQUENTIAL ||
           access_class == GBL_BUS_CLASS_SEQUENTIAL;
}

static gbl_bus_result gbl_bus_make_result(gbl_bus_status status,
                                          gbl_bus_outcome outcome,
                                          uint32_t value, uint64_t cycles,
                                          gbl_bus_access_class access_class)
{
    gbl_bus_result result;

    result.status = status;
    result.outcome = outcome;
    result.value = value;
    result.cycles = cycles;
    result.access_class = access_class;
    return result;
}

static gbl_bus_result gbl_bus_error(gbl_bus_status status,
                                    gbl_bus_access_class access_class)
{
    if (!gbl_bus_class_is_valid(access_class)) {
        access_class = GBL_BUS_CLASS_NONSEQUENTIAL;
    }
    return gbl_bus_make_result(status, GBL_BUS_OUTCOME_NONE, 0u, 0u,
                               access_class);
}

static gbl_bus_status gbl_bus_validate_request(
    const gbl_machine *machine, uint32_t address, uint8_t width,
    gbl_bus_access_class access_class)
{
    uint32_t span;

    if (machine == NULL || !machine->initialized ||
        !gbl_bus_width_is_valid(width) ||
        !gbl_bus_class_is_valid(access_class)) {
        return GBL_BUS_STATUS_INVALID_ARGUMENT;
    }
    span = (uint32_t)width - 1u;
    if (address > UINT32_MAX - span) {
        return GBL_BUS_STATUS_INVALID_ARGUMENT;
    }
    if (gbl_audio_wave_span_overlaps(address, width) &&
        !gbl_audio_wave_span_valid(address, width)) {
        return GBL_BUS_STATUS_INVALID_ARGUMENT;
    }
    return GBL_BUS_STATUS_OK;
}

static bool gbl_bus_is_special_io(uint32_t address)
{
    uint32_t low_address = address & 0xFFFFu;

    return address >= 0x04000800u && address <= 0x04FFFFFFu &&
           low_address >= 0x0800u && low_address <= 0x0803u;
}

gbl_bus_region gbl_bus_region_for_address(uint32_t address)
{
    if (address <= 0x00003FFFu) {
        return GBL_BUS_REGION_BIOS;
    }
    if (address >= 0x02000000u && address <= 0x02FFFFFFu) {
        return GBL_BUS_REGION_EWRAM;
    }
    if (address >= 0x03000000u && address <= 0x03FFFFFFu) {
        return GBL_BUS_REGION_IWRAM;
    }
    if ((address >= 0x04000000u && address <= 0x040003FFu) ||
        gbl_bus_is_special_io(address)) {
        return GBL_BUS_REGION_IO;
    }
    if (address >= 0x05000000u && address <= 0x05FFFFFFu) {
        return GBL_BUS_REGION_PRAM;
    }
    if (address >= 0x06000000u && address <= 0x06FFFFFFu) {
        return GBL_BUS_REGION_VRAM;
    }
    if (address >= 0x07000000u && address <= 0x07FFFFFFu) {
        return GBL_BUS_REGION_OAM;
    }
    if (address >= 0x08000000u && address <= 0x0DFFFFFFu) {
        return GBL_BUS_REGION_ROM;
    }
    return GBL_BUS_REGION_UNMAPPED;
}

static uint8_t gbl_bus_wait_window(uint32_t address)
{
    if (address >= UINT32_C(0x08000000) &&
        address <= UINT32_C(0x09FFFFFF)) {
        return 0u;
    }
    if (address >= UINT32_C(0x0A000000) &&
        address <= UINT32_C(0x0BFFFFFF)) {
        return 1u;
    }
    if (address >= UINT32_C(0x0C000000) &&
        address <= UINT32_C(0x0DFFFFFF)) {
        return 2u;
    }
    return UINT8_MAX;
}

static uint64_t gbl_bus_gamepak_beat_cycles(
    uint16_t waitcnt, uint32_t address,
    gbl_bus_access_class requested_sequence,
    gbl_bus_access_class *effective_sequence_out, bool *boundary_out)
{
    static const uint8_t first_access_waits[4] = { 4u, 3u, 2u, 8u };
    static const uint8_t sequential_waits[3] = { 2u, 4u, 8u };
    uint8_t window = gbl_bus_wait_window(address);
    const bool boundary = (address & UINT32_C(0x1FFFF)) == 0u;
    const gbl_bus_access_class sequence =
        boundary ? GBL_BUS_CLASS_NONSEQUENTIAL : requested_sequence;
    uint8_t wait;

    if (window == UINT8_MAX || effective_sequence_out == NULL ||
        boundary_out == NULL) {
        return 0u;
    }
    *effective_sequence_out = sequence;
    *boundary_out = boundary;
    if (sequence == GBL_BUS_CLASS_NONSEQUENTIAL) {
        const uint8_t shift = (uint8_t)(2u + window * 3u);
        wait = first_access_waits[(waitcnt >> shift) & UINT16_C(3)];
    } else {
        const uint8_t shift = (uint8_t)(4u + window * 3u);
        const bool short_wait = ((waitcnt >> shift) & UINT16_C(1)) != 0u;
        wait = short_wait ? 1u : sequential_waits[window];
    }
    return (uint64_t)wait + UINT64_C(1);
}

static bool gbl_bus_quote_with_waitcnt(
    uint16_t waitcnt, uint32_t address, gbl_bus_region region,
    gbl_bus_direction direction, uint8_t width,
    gbl_bus_access_class sequence, gbl_bus_access_role role,
    gbl_cycle_cost *cost_out,
    gbl_phase9_bus_observation *observation_out)
{
    gbl_cycle_cost cost;
    gbl_phase9_bus_observation observation = { 0 };

    if (cost_out == NULL ||
        (direction != GBL_BUS_DIRECTION_READ &&
         direction != GBL_BUS_DIRECTION_WRITE) ||
        region < GBL_BUS_REGION_BIOS || region >= GBL_BUS_REGION_COUNT ||
        !gbl_bus_width_is_valid(width) ||
        !gbl_bus_class_is_valid(sequence) ||
        (role != GBL_BUS_ROLE_FETCH && role != GBL_BUS_ROLE_DATA) ||
        (direction == GBL_BUS_DIRECTION_WRITE && role == GBL_BUS_ROLE_FETCH) ||
        address > UINT32_MAX - ((uint32_t)width - 1u)) {
        return false;
    }
    observation.waitcnt = waitcnt;
    observation.address = address;
    observation.width = width;
    observation.window = UINT8_MAX;
    observation.beat_windows[0] = UINT8_MAX;
    observation.beat_windows[1] = UINT8_MAX;
    observation.direction = direction;
    observation.role = role;
    observation.requested_sequence = sequence;
    observation.boundary_provenance =
        GBL_BUS_BOUNDARY_PROVENANCE_NONE;
    observation.prefetch_modeled = false;
    observation.hardware_qualified = false;
    if (region == GBL_BUS_REGION_ROM) {
        uint64_t cycles = 0u;
        uint8_t beat_count = width == 4u ? 2u : 1u;
        uint8_t beat;

        observation.beat_count = beat_count;
        for (beat = 0u; beat < beat_count; ++beat) {
            const uint32_t beat_address = address + (uint32_t)beat * 2u;
            const gbl_bus_access_class requested_beat_sequence =
                beat == 0u ? sequence : GBL_BUS_CLASS_SEQUENTIAL;
            gbl_bus_access_class effective_sequence;
            bool boundary;
            const uint64_t beat_cycles = gbl_bus_gamepak_beat_cycles(
                waitcnt, beat_address, requested_beat_sequence,
                &effective_sequence, &boundary);
            const uint8_t beat_window = gbl_bus_wait_window(beat_address);

            if (beat_cycles == 0u || beat_cycles > UINT64_MAX - cycles) {
                return false;
            }
            observation.beat_cycles[beat] = beat_cycles;
            observation.beat_sequences[beat] = effective_sequence;
            observation.beat_windows[beat] = beat_window;
            if (beat == 0u) {
                observation.window = beat_window;
            }
            if (boundary) {
                observation.boundary_provenance =
                    GBL_BUS_BOUNDARY_PROVENANCE_GBATEK_3_06;
            }
            cycles += beat_cycles;
        }
        cost = (gbl_cycle_cost){
            cycles, GBL_CYCLE_COST_SOURCE_BACKED,
            "nintendo-agb-programming-manual-v1.1"
        };
    } else {
        cost = (gbl_cycle_cost){
            UINT64_C(1), GBL_CYCLE_COST_PROJECT_SELECTED,
            GBL_TIMER_MODEL_NAME
        };
    }
    observation.cycles = cost.cycles;
    observation.cost_provenance = cost.provenance;
    observation.cost_model = cost.model;
    *cost_out = cost;
    if (observation_out != NULL) {
        *observation_out = observation;
    }
    return true;
}

bool gbl_bus_quote(const gbl_machine *machine, uint32_t address,
                   gbl_bus_direction direction, uint8_t width,
                   gbl_bus_access_class sequence,
                   gbl_bus_access_role role, gbl_cycle_cost *cost_out)
{
    if (machine == NULL) {
        return false;
    }
    return gbl_bus_quote_waitcnt(machine->waitcnt, address, direction, width,
                                 sequence, role, cost_out);
}

bool gbl_bus_quote_waitcnt(uint16_t waitcnt, uint32_t address,
                           gbl_bus_direction direction, uint8_t width,
                           gbl_bus_access_class sequence,
                           gbl_bus_access_role role,
                           gbl_cycle_cost *cost_out)
{
    return gbl_bus_quote_with_waitcnt(
        waitcnt, address, gbl_bus_region_for_address(address), direction,
        width, sequence, role, cost_out, NULL);
}

bool gbl_bus_quote_observed(
    const gbl_machine *machine, uint32_t address,
    gbl_bus_direction direction, uint8_t width,
    gbl_bus_access_class sequence, gbl_bus_access_role role,
    gbl_cycle_cost *cost_out,
    gbl_phase9_bus_observation *observation_out)
{
    if (machine == NULL || observation_out == NULL) {
        return false;
    }
    return gbl_bus_quote_with_waitcnt(
        machine->waitcnt, address, gbl_bus_region_for_address(address),
        direction, width, sequence, role, cost_out, observation_out);
}

bool gbl_bus_cost_for(gbl_bus_direction direction, gbl_bus_region region,
                      uint8_t width, gbl_bus_access_class sequence,
                      gbl_bus_access_role role, gbl_cycle_cost *cost_out)
{
    uint32_t address = 0u;

    if (region == GBL_BUS_REGION_ROM) {
        address = UINT32_C(0x08000000);
    }
    return gbl_bus_quote_with_waitcnt(0u, address, region, direction, width,
                                      sequence, role, cost_out, NULL);
}

static uint32_t gbl_bus_physical_vram_offset(uint32_t address)
{
    uint32_t offset = address & GBL_VRAM_MASK;

    if (offset >= 0x18000u) {
        offset -= 0x8000u;
    }
    return offset;
}

gbl_bus_outcome gbl_bus_project_video_lane(
    uint8_t *window, size_t window_length, uint32_t window_offset,
    gbl_bus_region region, uint16_t dispcnt, uint32_t address,
    uint8_t value, uint8_t request_width)
{
    uint32_t region_size;
    uint32_t index;
    uint32_t first;
    uint32_t last;
    gbl_bus_outcome outcome = GBL_BUS_OUTCOME_RAM;
    bool ignored_lane = false;
    uint64_t window_end;
    uint32_t offset;

    if (region == GBL_BUS_REGION_PRAM) {
        region_size = GBL_PRAM_SIZE;
        index = address & (GBL_PRAM_SIZE - 1u);
    } else if (region == GBL_BUS_REGION_VRAM) {
        const uint32_t mode = dispcnt & UINT16_C(0x0007);

        region_size = GBL_VRAM_SIZE;
        index = gbl_bus_physical_vram_offset(address);
        if (request_width == 1u && mode >= 6u) {
            outcome = GBL_BUS_OUTCOME_VIDEO_INVALID_MODE_POLICY;
        }
        ignored_lane = request_width == 1u &&
            index >= (mode <= 2u ? UINT32_C(0x10000)
                                 : UINT32_C(0x14000));
    } else if (region == GBL_BUS_REGION_OAM) {
        region_size = GBL_OAM_SIZE;
        index = address & (GBL_OAM_SIZE - 1u);
        ignored_lane = request_width == 1u;
    } else {
        return GBL_BUS_OUTCOME_NONE;
    }
    if (window == NULL || gbl_bus_region_for_address(address) != region ||
        (request_width != 1u && request_width != 2u &&
         request_width != 4u) ||
        window_offset > region_size ||
        window_length > (size_t)(region_size - window_offset)) {
        return GBL_BUS_OUTCOME_NONE;
    }
    if (ignored_lane) {
        return outcome;
    }
    first = index;
    last = index + 1u;
    if ((region == GBL_BUS_REGION_PRAM ||
         region == GBL_BUS_REGION_VRAM) && request_width == 1u) {
        first = index & ~UINT32_C(1);
        last = first + 2u;
    }
    window_end = (uint64_t)window_offset + (uint64_t)window_length;
    for (offset = first; offset < last; ++offset) {
        if ((uint64_t)offset >= (uint64_t)window_offset &&
            (uint64_t)offset < window_end) {
            window[offset - window_offset] = value;
        }
    }
    return outcome;
}

gbl_bus_outcome gbl_bus_project_vram_lane(
    uint8_t *window, size_t window_length, uint32_t window_offset,
    uint16_t dispcnt, uint32_t address, uint8_t value,
    uint8_t request_width)
{
    return gbl_bus_project_video_lane(
        window, window_length, window_offset, GBL_BUS_REGION_VRAM,
        dispcnt, address, value, request_width);
}

static uint8_t *gbl_bus_memory_byte(gbl_machine *machine,
                                   gbl_bus_region region,
                                   uint32_t address)
{
    switch (region) {
    case GBL_BUS_REGION_EWRAM:
        return &machine->ewram[address & GBL_EWRAM_MASK];
    case GBL_BUS_REGION_IWRAM:
        return &machine->iwram[address & GBL_IWRAM_MASK];
    case GBL_BUS_REGION_PRAM:
        return &machine->pram[address & (GBL_PRAM_SIZE - 1u)];
    case GBL_BUS_REGION_VRAM:
        return &machine->vram[gbl_bus_physical_vram_offset(address)];
    case GBL_BUS_REGION_OAM:
        return &machine->oam[address & (GBL_OAM_SIZE - 1u)];
    case GBL_BUS_REGION_BIOS:
    case GBL_BUS_REGION_IO:
    case GBL_BUS_REGION_ROM:
    case GBL_BUS_REGION_UNMAPPED:
    case GBL_BUS_REGION_COUNT:
        break;
    }
    return NULL;
}

static const uint8_t *gbl_bus_memory_const_byte(
    const gbl_machine *machine, gbl_bus_region region, uint32_t address)
{
    switch (region) {
    case GBL_BUS_REGION_EWRAM:
        return &machine->ewram[address & GBL_EWRAM_MASK];
    case GBL_BUS_REGION_IWRAM:
        return &machine->iwram[address & GBL_IWRAM_MASK];
    case GBL_BUS_REGION_PRAM:
        return &machine->pram[address & (GBL_PRAM_SIZE - 1u)];
    case GBL_BUS_REGION_VRAM:
        return &machine->vram[gbl_bus_physical_vram_offset(address)];
    case GBL_BUS_REGION_OAM:
        return &machine->oam[address & (GBL_OAM_SIZE - 1u)];
    case GBL_BUS_REGION_BIOS:
    case GBL_BUS_REGION_IO:
    case GBL_BUS_REGION_ROM:
    case GBL_BUS_REGION_UNMAPPED:
    case GBL_BUS_REGION_COUNT:
        break;
    }
    return NULL;
}

static uint8_t gbl_bus_latch_byte(uint32_t open_bus, uint32_t lane)
{
    return (uint8_t)((open_bus >> (lane * 8u)) & 0xFFu);
}

static uint32_t gbl_bus_latch_replication(uint32_t value, uint8_t width)
{
    if (width == 1u) {
        return (value & 0xFFu) * 0x01010101u;
    }
    if (width == 2u) {
        return (value & 0xFFFFu) * 0x00010001u;
    }
    return value;
}

static gbl_bus_outcome gbl_bus_fallback_priority(gbl_bus_outcome left,
                                                gbl_bus_outcome right)
{
    if (left == GBL_BUS_OUTCOME_IO_POWER_SUBSET ||
        right == GBL_BUS_OUTCOME_IO_POWER_SUBSET) {
        return GBL_BUS_OUTCOME_IO_POWER_SUBSET;
    }
    if (left == GBL_BUS_OUTCOME_IO_UNIMPLEMENTED ||
        right == GBL_BUS_OUTCOME_IO_UNIMPLEMENTED) {
        return GBL_BUS_OUTCOME_IO_UNIMPLEMENTED;
    }
    if (left == GBL_BUS_OUTCOME_BIOS_ABSENT ||
        right == GBL_BUS_OUTCOME_BIOS_ABSENT) {
        return GBL_BUS_OUTCOME_BIOS_ABSENT;
    }
    if (left == GBL_BUS_OUTCOME_ROM_TAIL ||
        right == GBL_BUS_OUTCOME_ROM_TAIL) {
        return GBL_BUS_OUTCOME_ROM_TAIL;
    }
    if (left == GBL_BUS_OUTCOME_UNMAPPED ||
        right == GBL_BUS_OUTCOME_UNMAPPED) {
        return GBL_BUS_OUTCOME_UNMAPPED;
    }
    if (left == GBL_BUS_OUTCOME_IO_DMA_SUBSET ||
        right == GBL_BUS_OUTCOME_IO_DMA_SUBSET) {
        return GBL_BUS_OUTCOME_IO_DMA_SUBSET;
    }
    return GBL_BUS_OUTCOME_NONE;
}

static gbl_bus_outcome gbl_bus_region_outcome(gbl_bus_region region)
{
    switch (region) {
    case GBL_BUS_REGION_BIOS:
        return GBL_BUS_OUTCOME_BIOS_ABSENT;
    case GBL_BUS_REGION_IO:
        return GBL_BUS_OUTCOME_IO_UNIMPLEMENTED;
    case GBL_BUS_REGION_ROM:
        return GBL_BUS_OUTCOME_ROM;
    case GBL_BUS_REGION_UNMAPPED:
        return GBL_BUS_OUTCOME_UNMAPPED;
    case GBL_BUS_REGION_EWRAM:
    case GBL_BUS_REGION_IWRAM:
    case GBL_BUS_REGION_PRAM:
    case GBL_BUS_REGION_VRAM:
    case GBL_BUS_REGION_OAM:
        return GBL_BUS_OUTCOME_RAM;
    case GBL_BUS_REGION_COUNT:
        return GBL_BUS_OUTCOME_UNMAPPED;
    }
    return GBL_BUS_OUTCOME_UNMAPPED;
}

static bool gbl_bus_is_dispcnt_byte(uint32_t address)
{
    return address == 0x04000000u || address == 0x04000001u;
}

static bool gbl_bus_is_dispstat_byte(uint32_t address)
{
    return address == UINT32_C(0x04000004) ||
           address == UINT32_C(0x04000005);
}

static bool gbl_bus_is_vcount_byte(uint32_t address)
{
    return address == UINT32_C(0x04000006) ||
           address == UINT32_C(0x04000007);
}

static bool gbl_bus_is_timer_byte(uint32_t address)
{
    return address >= UINT32_C(0x04000100) &&
           address <= UINT32_C(0x0400010F);
}

static bool gbl_bus_is_keypad_byte(uint32_t address)
{
    return address >= UINT32_C(0x04000130) &&
           address <= UINT32_C(0x04000133);
}

static bool gbl_bus_is_interrupt_byte(uint32_t address)
{
    return (address >= UINT32_C(0x04000200) &&
            address <= UINT32_C(0x04000203)) ||
           address == UINT32_C(0x04000208) ||
           address == UINT32_C(0x04000209);
}

static bool gbl_bus_is_dma_byte(uint32_t address)
{
    return address >= UINT32_C(0x040000B0) &&
           address <= UINT32_C(0x040000DF);
}

static bool gbl_bus_is_waitcnt_byte(uint32_t address)
{
    return address == UINT32_C(0x04000204) ||
           address == UINT32_C(0x04000205);
}

static bool gbl_bus_is_haltcnt_byte(uint32_t address)
{
    return address == GBL_HLE_HALTCNT_ADDRESS;
}

/* The register state a read samples: a time preview's, or on the direct path
 * the machine's own. */
typedef struct gbl_bus_io_view {
    const gbl_audio_state *audio;
    const gbl_ppu_timing_state *ppu;
    const gbl_dma_channel_state *dma_channels;
    const gbl_timer_state *timers;
    uint64_t cycle;
    uint16_t waitcnt;
    uint16_t pressed_keys;
    uint16_t key_control;
    uint16_t interrupt_enable;
    uint16_t interrupt_flags;
    uint16_t interrupt_master_enable;
} gbl_bus_io_view;

static gbl_bus_io_view gbl_bus_preview_view(
    const gbl_machine_time_preview *preview)
{
    return (gbl_bus_io_view){
        &preview->audio, &preview->ppu, preview->dma_channels,
        preview->timers, preview->master_cycles, preview->waitcnt,
        preview->pressed_keys, preview->key_control,
        preview->interrupt_enable, preview->interrupt_flags,
        preview->interrupt_master_enable
    };
}

static gbl_bus_io_view gbl_bus_machine_view(const gbl_machine *machine)
{
    return (gbl_bus_io_view){
        &machine->audio, &machine->ppu, machine->dma_channels,
        machine->timers, machine->master_cycles, machine->waitcnt,
        machine->pressed_keys, machine->key_control,
        machine->interrupt_enable, machine->interrupt_flags,
        machine->interrupt_master_enable
    };
}

static uint8_t gbl_bus_dma_register_byte(
    const gbl_dma_channel_state *channels, uint32_t address)
{
    const uint32_t offset = address - UINT32_C(0x040000B0);
    const uint8_t channel_index = (uint8_t)(offset / UINT32_C(12));
    const uint32_t register_offset = offset % UINT32_C(12);
    const gbl_dma_channel_state *channel;
    uint32_t value;

    if (channels == NULL || channel_index >= GBL_DMA_CHANNEL_COUNT) {
        return 0u;
    }
    channel = &channels[channel_index];
    if (register_offset < 4u) {
        value = channel->source_address;
    } else if (register_offset < 8u) {
        value = channel->destination_address;
    } else if (register_offset < 10u) {
        value = channel->count;
    } else {
        value = channel->control;
    }
    if (register_offset >= 10u) {
        return (uint8_t)(value >> ((register_offset - 10u) * 8u));
    }
    return (uint8_t)(value >> ((register_offset % 4u) * 8u));
}

static gbl_bus_status gbl_bus_status_from_time(gbl_time_status status)
{
    if (status == GBL_TIME_STATUS_OK) {
        return GBL_BUS_STATUS_OK;
    }
    if (status == GBL_TIME_STATUS_CYCLE_OVERFLOW) {
        return GBL_BUS_STATUS_TIME_OVERFLOW;
    }
    if (status == GBL_TIME_STATUS_EVENT_DISPATCH_LIMIT) {
        return GBL_BUS_STATUS_EVENT_DISPATCH_LIMIT;
    }
    return GBL_BUS_STATUS_TIME_REFUSAL;
}

/* The read/write PPU control registers: BG0CNT..BG3CNT, WININ, WINOUT, BLDCNT
 * and BLDALPHA (GBATEK LCD I/O map). Unused bits read as zero, a project
 * choice. Scroll, affine, window bounds, MOSAIC and BLDY are write-only and
 * stay on the open-bus path. */
static bool gbl_bus_ppu_control_byte(const gbl_ppu_timing_state *ppu,
                                     uint32_t address, uint8_t *value)
{
    const uint32_t lane = address & UINT32_C(1);

    if (address >= UINT32_C(0x04000008) && address <= UINT32_C(0x0400000F)) {
        const uint32_t offset = address - UINT32_C(0x04000008);
        /* Bit 13 is unused on BG0CNT and BG1CNT only. */
        const uint8_t mask =
            lane != 0u && offset < 4u ? UINT8_C(0xDF) : UINT8_C(0xFF);

        *value = (uint8_t)(ppu->bg_register_bytes[offset] & mask);
        return true;
    }
    if (address >= UINT32_C(0x04000048) && address <= UINT32_C(0x0400004B)) {
        *value = (uint8_t)(
            ppu->window_register_bytes[address - UINT32_C(0x04000040)] &
            UINT8_C(0x3F));
        return true;
    }
    if (address >= UINT32_C(0x04000050) && address <= UINT32_C(0x04000053)) {
        const uint8_t mask =
            address >= UINT32_C(0x04000052) ? UINT8_C(0x1F)
            : lane != 0u                    ? UINT8_C(0x3F)
                                            : UINT8_C(0xFF);

        *value = (uint8_t)(
            ppu->render_register_bytes[18u + address -
                                       UINT32_C(0x04000050)] &
            mask);
        return true;
    }
    return false;
}

static bool gbl_bus_read_lane(
    const gbl_machine *machine,
    const gbl_bus_io_view *view,
    uint32_t address, uint8_t *value, gbl_bus_outcome *outcome)
{
    gbl_bus_region region = gbl_bus_region_for_address(address);

    *outcome = gbl_bus_region_outcome(region);
    switch (region) {
    case GBL_BUS_REGION_EWRAM:
    case GBL_BUS_REGION_IWRAM:
    case GBL_BUS_REGION_PRAM:
    case GBL_BUS_REGION_VRAM:
    case GBL_BUS_REGION_OAM:
        *value = *gbl_bus_memory_const_byte(machine, region, address);
        return true;
    case GBL_BUS_REGION_ROM: {
        uint32_t offset = address & GBL_ROM_MASK;

        if (machine->rom != NULL && (size_t)offset < machine->rom_length) {
            *value = machine->rom[offset];
            return true;
        }
        *value = 0u;
        *outcome = GBL_BUS_OUTCOME_ROM_TAIL;
        return false;
    }
    case GBL_BUS_REGION_IO:
        if (gbl_audio_register_address(address)) {
            *outcome = GBL_BUS_OUTCOME_IO_AUDIO_SUBSET;
            *value = (uint8_t)(gbl_audio_read_register(
                                   view->audio, address) >>
                               ((address & UINT32_C(1)) * 8u));
            return true;
        }
        if (address >= GBL_AUDIO_WAVE_FIRST &&
            address <= GBL_AUDIO_WAVE_LAST) {
            *outcome = GBL_BUS_OUTCOME_IO_AUDIO_SUBSET;
            return gbl_audio_wave_read_byte(view->audio, address,
                                            value);
        }
        if (address == UINT32_C(0x04000088) ||
            address == UINT32_C(0x04000089)) {
            *outcome = GBL_BUS_OUTCOME_IO_AUDIO_SUBSET;
            *value = (uint8_t)(gbl_audio_read_soundbias(
                                   view->audio) >>
                               ((address & UINT32_C(1)) * 8u));
            return true;
        }
        if (gbl_bus_is_dispcnt_byte(address)) {
            *outcome = GBL_BUS_OUTCOME_IO_MODE_SUBSET;
            *value = address == 0x04000000u
                         ? (uint8_t)view->ppu->dispcnt
                         : (uint8_t)(view->ppu->dispcnt >> 8u);
            return true;
        }
        if (gbl_bus_is_dispstat_byte(address)) {
            const uint16_t value16 = (uint16_t)(
                (view->ppu->dispstat & UINT16_C(0x00FF)) |
                (uint16_t)(view->ppu->compare << 8u));

            *outcome = GBL_BUS_OUTCOME_IO_PPU_SUBSET;
            *value = (uint8_t)(value16 >>
                               ((address & UINT32_C(1)) * 8u));
            return true;
        }
        if (gbl_bus_is_vcount_byte(address)) {
            *outcome = GBL_BUS_OUTCOME_IO_PPU_SUBSET;
            *value = (uint8_t)(view->ppu->line >>
                               ((address & UINT32_C(1)) * 8u));
            return true;
        }
        if (gbl_bus_ppu_control_byte(view->ppu, address, value)) {
            *outcome = GBL_BUS_OUTCOME_IO_PPU_SUBSET;
            return true;
        }
        if (gbl_bus_is_dma_byte(address)) {
            const uint32_t offset = address - UINT32_C(0x040000B0);
            const uint32_t register_offset = offset % UINT32_C(12);

            *outcome = GBL_BUS_OUTCOME_IO_DMA_SUBSET;
            if (register_offset < 10u) {
                *value = 0u;
                return false;
            }
            *value = gbl_bus_dma_register_byte(view->dma_channels, address);
            return true;
        }
        if (gbl_bus_is_waitcnt_byte(address)) {
            *outcome = GBL_BUS_OUTCOME_IO_WAITCNT_SUBSET;
            *value = (uint8_t)(view->waitcnt >>
                               ((address & UINT32_C(1)) * 8u));
            return true;
        }
        if (gbl_bus_is_timer_byte(address)) {
            *outcome = GBL_BUS_OUTCOME_IO_TIMER_SUBSET;
            *value = gbl_timer_read_state(view->timers,
                                          view->cycle, address);
            return true;
        }
        if (gbl_bus_is_keypad_byte(address)) {
            uint16_t register_value;

            *outcome = GBL_BUS_OUTCOME_IO_KEYPAD_SUBSET;
            if (address <= UINT32_C(0x04000131)) {
                register_value = (uint16_t)(
                    (uint16_t)~view->pressed_keys &
                    UINT16_C(0x03FF));
            } else {
                register_value = view->key_control;
            }
            *value = (uint8_t)(register_value >>
                               ((address & UINT32_C(1)) * 8u));
            return true;
        }
        if (gbl_bus_is_interrupt_byte(address)) {
            *outcome = GBL_BUS_OUTCOME_IO_INTERRUPT_SUBSET;
            if (address <= UINT32_C(0x04000201)) {
                *value = (uint8_t)(
                    (view->interrupt_enable & UINT16_C(0x3FFF)) >>
                    ((address & UINT32_C(1)) * 8u));
            } else if (address <= UINT32_C(0x04000203)) {
                *value = (uint8_t)(
                    (view->interrupt_flags & UINT16_C(0x3FFF)) >>
                    ((address & UINT32_C(1)) * 8u));
            } else {
                *value = (uint8_t)(
                    (view->interrupt_master_enable &
                     UINT16_C(0x0001)) >>
                    ((address & UINT32_C(1)) * 8u));
            }
            return true;
        }
        *value = 0u;
        return false;
    case GBL_BUS_REGION_BIOS:
    case GBL_BUS_REGION_UNMAPPED:
    case GBL_BUS_REGION_COUNT:
        *value = 0u;
        return false;
    }
    *value = 0u;
    *outcome = GBL_BUS_OUTCOME_UNMAPPED;
    return false;
}

/* The little-endian value of one read request. A lane with no data takes its
 * byte from the open-bus latch and sets has_fallback. */
static uint32_t gbl_bus_read_value(
    const gbl_machine *machine, const gbl_bus_io_view *view, uint32_t address,
    uint8_t width, uint32_t open_bus, bool *has_fallback,
    gbl_bus_outcome *first_outcome, gbl_bus_outcome *fallback_outcome)
{
    uint32_t value = 0u;
    uint32_t lane;

    for (lane = 0u; lane < (uint32_t)width; ++lane) {
        uint8_t byte_value;
        gbl_bus_outcome lane_outcome;
        const bool has_data = gbl_bus_read_lane(
            machine, view, address + lane, &byte_value, &lane_outcome);

        if (lane == 0u) {
            *first_outcome = lane_outcome;
        }
        if (!has_data) {
            byte_value = gbl_bus_latch_byte(open_bus, lane);
            *has_fallback = true;
            *fallback_outcome = gbl_bus_fallback_priority(*fallback_outcome,
                                                          lane_outcome);
        }
        value |= (uint32_t)byte_value << (lane * 8u);
    }
    return value;
}

bool gbl_bus_dma_read_word_checked(
    const gbl_machine *machine, const gbl_machine_time_preview *time_preview,
    uint32_t address, gbl_bus_access_class sequence, uint32_t *value_out)
{
    const gbl_bus_region region = gbl_bus_region_for_address(address);
    gbl_cycle_cost cost;
    uint32_t value = 0u;
    uint32_t lane;

    if (machine == NULL || !machine->initialized || time_preview == NULL ||
        value_out == NULL || (address & UINT32_C(3)) != 0u ||
        address > UINT32_MAX - UINT32_C(3) ||
        gbl_bus_region_for_address(address + UINT32_C(3)) != region ||
        region == GBL_BUS_REGION_BIOS ||
        region == GBL_BUS_REGION_UNMAPPED ||
        region == GBL_BUS_REGION_COUNT ||
        gbl_bus_validate_request(machine, address, 4u, sequence) !=
            GBL_BUS_STATUS_OK ||
        !gbl_bus_quote_waitcnt(time_preview->waitcnt, address,
                               GBL_BUS_DIRECTION_READ, 4u, sequence,
                               GBL_BUS_ROLE_DATA, &cost)) {
        return false;
    }
    (void)cost;
    const gbl_bus_io_view view = gbl_bus_preview_view(time_preview);
    for (lane = 0u; lane < 4u; ++lane) {
        uint8_t byte_value;
        gbl_bus_outcome outcome;

        if (gbl_bus_region_for_address(address + lane) != region ||
            !gbl_bus_read_lane(machine, &view, address + lane,
                               &byte_value, &outcome)) {
            return false;
        }
        value |= (uint32_t)byte_value << (lane * 8u);
    }
    *value_out = value;
    return true;
}

bool gbl_bus_project_read(
    const gbl_machine *machine,
    const gbl_machine_time_preview *time_preview, uint32_t address,
    uint8_t width, gbl_bus_access_class sequence, gbl_bus_access_role role,
    uint32_t open_bus, gbl_bus_result *result_out,
    uint32_t *open_bus_out)
{
    gbl_cycle_cost cost;
    gbl_bus_result result;
    uint32_t value = 0u;
    bool has_fallback = false;
    gbl_bus_outcome first_outcome = GBL_BUS_OUTCOME_NONE;
    gbl_bus_outcome fallback_outcome = GBL_BUS_OUTCOME_NONE;

    if (machine == NULL || !machine->initialized || time_preview == NULL ||
        result_out == NULL || open_bus_out == NULL ||
        gbl_bus_validate_request(machine, address, width, sequence) !=
            GBL_BUS_STATUS_OK ||
        (role != GBL_BUS_ROLE_FETCH && role != GBL_BUS_ROLE_DATA) ||
        !gbl_bus_quote_waitcnt(time_preview->waitcnt, address,
                               GBL_BUS_DIRECTION_READ, width, sequence, role,
                               &cost)) {
        return false;
    }
    const gbl_bus_io_view view = gbl_bus_preview_view(time_preview);
    value = gbl_bus_read_value(machine, &view, address, width, open_bus,
                               &has_fallback, &first_outcome,
                               &fallback_outcome);
    result = gbl_bus_make_result(
        GBL_BUS_STATUS_OK,
        has_fallback ? fallback_outcome : first_outcome, value,
        cost.cycles, sequence);
    *result_out = result;
    *open_bus_out = has_fallback ? open_bus
                                 : gbl_bus_latch_replication(value, width);
    return true;
}

static gbl_bus_outcome gbl_bus_write_lane(gbl_machine *machine,
                                          uint32_t address, uint8_t value,
                                          uint8_t request_width)
{
    gbl_bus_region region = gbl_bus_region_for_address(address);
    uint8_t *memory_byte;

    switch (region) {
    case GBL_BUS_REGION_EWRAM:
    case GBL_BUS_REGION_IWRAM:
        memory_byte = gbl_bus_memory_byte(machine, region, address);
        *memory_byte = value;
        return GBL_BUS_OUTCOME_RAM;
    case GBL_BUS_REGION_PRAM:
        return gbl_bus_project_video_lane(
            machine->pram, GBL_PRAM_SIZE, 0u, region, machine->dispcnt,
            address, value, request_width);
    case GBL_BUS_REGION_VRAM:
        return gbl_bus_project_video_lane(
            machine->vram, GBL_VRAM_SIZE, 0u, region, machine->dispcnt,
            address, value, request_width);
    case GBL_BUS_REGION_OAM:
        return gbl_bus_project_video_lane(
            machine->oam, GBL_OAM_SIZE, 0u, region, machine->dispcnt,
            address, value, request_width);
    case GBL_BUS_REGION_BIOS:
        return GBL_BUS_OUTCOME_BIOS_ABSENT;
    case GBL_BUS_REGION_IO:
        if (gbl_audio_fifo_address(address)) {
            return GBL_BUS_OUTCOME_IO_AUDIO_SUBSET;
        }
        if (gbl_audio_register_address(address)) {
            return GBL_BUS_OUTCOME_IO_AUDIO_SUBSET;
        }
        if (address >= GBL_AUDIO_WAVE_FIRST &&
            address <= GBL_AUDIO_WAVE_LAST) {
            return GBL_BUS_OUTCOME_IO_AUDIO_SUBSET;
        }
        if (address == UINT32_C(0x04000088) ||
            address == UINT32_C(0x04000089)) {
            return GBL_BUS_OUTCOME_IO_AUDIO_SUBSET;
        }
        if (gbl_bus_is_dispcnt_byte(address)) {
            if (address == 0x04000000u) {
                machine->dispcnt = (uint16_t)(
                    (machine->dispcnt & UINT16_C(0xFF00)) |
                    (uint16_t)value);
            } else if (address == 0x04000001u) {
                machine->dispcnt = (uint16_t)(
                    (machine->dispcnt & UINT16_C(0x00FF)) |
                    (uint16_t)((uint16_t)value << 8u));
            }
            machine->ppu.dispcnt = machine->dispcnt;
            return GBL_BUS_OUTCOME_IO_MODE_SUBSET;
        }
        if (gbl_bus_is_dispstat_byte(address) ||
            gbl_bus_is_vcount_byte(address)) {
            return GBL_BUS_OUTCOME_IO_PPU_SUBSET;
        }
        if (gbl_bus_is_timer_byte(address)) {
            return GBL_BUS_OUTCOME_IO_TIMER_SUBSET;
        }
        if (gbl_bus_is_keypad_byte(address)) {
            return GBL_BUS_OUTCOME_IO_KEYPAD_SUBSET;
        }
        if (gbl_bus_is_interrupt_byte(address)) {
            return GBL_BUS_OUTCOME_IO_INTERRUPT_SUBSET;
        }
        if (gbl_bus_is_dma_byte(address)) {
            return GBL_BUS_OUTCOME_IO_DMA_SUBSET;
        }
        if (gbl_bus_is_waitcnt_byte(address)) {
            return GBL_BUS_OUTCOME_IO_WAITCNT_SUBSET;
        }
        if (gbl_bus_is_haltcnt_byte(address)) {
            if ((machine->hle_service_mask & GBL_HLE_SERVICE_HALTCNT) != 0u) {
                machine->power_state = (value & UINT8_C(0x80)) != 0u
                                           ? GBL_MACHINE_POWER_STOPPED
                                           : GBL_MACHINE_POWER_HALTED;
                return GBL_BUS_OUTCOME_IO_POWER_SUBSET;
            }
            return GBL_BUS_OUTCOME_IO_UNIMPLEMENTED;
        }
        return GBL_BUS_OUTCOME_IO_UNIMPLEMENTED;
    case GBL_BUS_REGION_ROM:
        return GBL_BUS_OUTCOME_ROM;
    case GBL_BUS_REGION_UNMAPPED:
    case GBL_BUS_REGION_COUNT:
        return GBL_BUS_OUTCOME_UNMAPPED;
    }
    return GBL_BUS_OUTCOME_UNMAPPED;
}

gbl_bus_outcome gbl_bus_project_write_lane(gbl_machine *machine,
                                          uint32_t address, uint8_t value,
                                          uint8_t request_width)
{
    const gbl_bus_region region = gbl_bus_region_for_address(address);

    if (machine == NULL || !machine->initialized) {
        return GBL_BUS_OUTCOME_UNMAPPED;
    }
    /* Keep the documented contract: HLE memory effects are a no-op for IO and
     * unmapped destinations. The canonical lane writer mutates DISPCNT (and
     * would make the unit time preview disagree with the machine), so only the
     * RAM regions reach it here. */
    if (region == GBL_BUS_REGION_BIOS || region == GBL_BUS_REGION_IO ||
        region == GBL_BUS_REGION_UNMAPPED ||
        region == GBL_BUS_REGION_COUNT) {
        return gbl_bus_region_outcome(region);
    }
    return gbl_bus_write_lane(machine, address, value, request_width);
}

static gbl_bus_result gbl_bus_read_role(gbl_machine *machine,
                                        uint32_t address, uint8_t width,
                                        gbl_bus_access_class access_class,
                                        gbl_bus_access_role role)
{
    gbl_bus_status status;
    gbl_bus_result result;
    gbl_cycle_cost cost;
    gbl_machine_time_preview time_preview;
    gbl_time_status time_status;
    gbl_time_operation time_operation;
    uint32_t value = 0u;
    bool has_fallback = false;
    gbl_bus_outcome first_outcome = GBL_BUS_OUTCOME_NONE;
    gbl_bus_outcome fallback_outcome = GBL_BUS_OUTCOME_NONE;

    status = gbl_bus_validate_request(machine, address, width, access_class);
    if (status != GBL_BUS_STATUS_OK) {
        return gbl_bus_error(status, access_class);
    }
    if (!gbl_bus_quote(machine, address, GBL_BUS_DIRECTION_READ, width,
                       access_class, role, &cost)) {
        return gbl_bus_error(GBL_BUS_STATUS_INVALID_ARGUMENT,
                             access_class);
    }
    time_operation = (gbl_time_operation){
        GBL_TIME_OPERATION_BUS_READ, width, address, 0u, cost.cycles
    };
    time_status = gbl_machine_prepare_operations_unpublished(
        machine, &time_operation, 1u, &time_preview);
    if (time_status != GBL_TIME_STATUS_OK) {
        return gbl_bus_error(gbl_bus_status_from_time(time_status),
                             access_class);
    }

    const gbl_bus_io_view view = gbl_bus_preview_view(&time_preview);
    value = gbl_bus_read_value(machine, &view, address, width,
                               machine->open_bus, &has_fallback,
                               &first_outcome, &fallback_outcome);

    if (!has_fallback) {
        machine->open_bus = gbl_bus_latch_replication(value, width);
    }
    gbl_machine_commit_time(machine, &time_preview);
    machine->dma_stream_valid = false;
    result = gbl_bus_make_result(GBL_BUS_STATUS_OK,
                                 has_fallback ? fallback_outcome : first_outcome,
                                 value, cost.cycles, access_class);
    return result;
}

gbl_bus_result gbl_bus_read(gbl_machine *machine, uint32_t address,
                            uint8_t width,
                            gbl_bus_access_class access_class)
{
    return gbl_bus_read_role(machine, address, width, access_class,
                             GBL_BUS_ROLE_DATA);
}

gbl_bus_result gbl_bus_read_fetch(gbl_machine *machine, uint32_t address,
                                  uint8_t width,
                                  gbl_bus_access_class access_class)
{
    return gbl_bus_read_role(machine, address, width, access_class,
                             GBL_BUS_ROLE_FETCH);
}

gbl_bus_result gbl_bus_write(gbl_machine *machine, uint32_t address,
                             uint8_t width,
                             gbl_bus_access_class access_class,
                             uint32_t value)
{
    gbl_bus_status status;
    gbl_bus_result result;
    gbl_cycle_cost cost;
    gbl_machine_time_preview time_preview;
    gbl_time_status time_status;
    gbl_time_operation time_operation;
    uint32_t lane;
    gbl_bus_outcome first_outcome = GBL_BUS_OUTCOME_NONE;
    gbl_bus_outcome fallback_outcome = GBL_BUS_OUTCOME_NONE;

    status = gbl_bus_validate_request(machine, address, width, access_class);
    if (status != GBL_BUS_STATUS_OK) {
        return gbl_bus_error(status, access_class);
    }
    if (!gbl_bus_quote(machine, address, GBL_BUS_DIRECTION_WRITE, width,
                       access_class, GBL_BUS_ROLE_DATA, &cost)) {
        return gbl_bus_error(GBL_BUS_STATUS_INVALID_ARGUMENT,
                             access_class);
    }
    time_operation = (gbl_time_operation){
        GBL_TIME_OPERATION_BUS_WRITE, width, address, value, cost.cycles
    };
    time_status = gbl_machine_prepare_operations_unpublished(
        machine, &time_operation, 1u, &time_preview);
    if (time_status != GBL_TIME_STATUS_OK) {
        return gbl_bus_error(gbl_bus_status_from_time(time_status),
                             access_class);
    }
    if (!gbl_machine_commit_time_checked(machine, &time_preview)) {
        return gbl_bus_error(GBL_BUS_STATUS_TIME_REFUSAL, access_class);
    }

    for (lane = 0u; lane < (uint32_t)width; ++lane) {
        gbl_bus_outcome lane_outcome = gbl_bus_write_lane(
            machine, address + lane,
            (uint8_t)((value >> (lane * 8u)) & 0xFFu), width);

        if (lane == 0u) {
            first_outcome = lane_outcome;
        }
        fallback_outcome = gbl_bus_fallback_priority(fallback_outcome,
                                                     lane_outcome);
    }
    machine->dma_stream_valid = false;

    result = gbl_bus_make_result(
        GBL_BUS_STATUS_OK,
        fallback_outcome != GBL_BUS_OUTCOME_NONE ? fallback_outcome
                                                 : first_outcome,
        0u, cost.cycles, access_class);
    return result;
}

gbl_bus_result gbl_bus_direct_access(
    gbl_machine *machine, gbl_bus_direction direction,
    gbl_bus_access_role role, uint32_t address, uint8_t width,
    gbl_bus_access_class access_class, uint32_t value,
    gbl_audio_stage *stage)
{
    gbl_cycle_cost cost;
    bool has_fallback = false;
    gbl_bus_outcome first_outcome = GBL_BUS_OUTCOME_NONE;
    gbl_bus_outcome fallback_outcome = GBL_BUS_OUTCOME_NONE;
    uint32_t lane;

    if (!gbl_bus_quote(machine, address, direction, width, access_class, role,
                       &cost)) {
        return gbl_bus_error(GBL_BUS_STATUS_INVALID_ARGUMENT, access_class);
    }
    gbl_machine_direct_advance(machine, cost.cycles, stage);
    machine->dma_stream_valid = false;
    if (direction == GBL_BUS_DIRECTION_READ) {
        const gbl_bus_io_view view = gbl_bus_machine_view(machine);

        value = gbl_bus_read_value(machine, &view, address, width,
                                   machine->open_bus, &has_fallback,
                                   &first_outcome, &fallback_outcome);
        if (!has_fallback) {
            machine->open_bus = gbl_bus_latch_replication(value, width);
        }
        return gbl_bus_make_result(
            GBL_BUS_STATUS_OK,
            has_fallback ? fallback_outcome : first_outcome, value,
            cost.cycles, access_class);
    }
    for (lane = 0u; lane < (uint32_t)width; ++lane) {
        const gbl_bus_region region =
            gbl_bus_region_for_address(address + lane);
        uint8_t *byte = gbl_bus_memory_byte(machine, region, address + lane);

        /* Eligibility admits RAM writes only. */
        if (byte != NULL && (region == GBL_BUS_REGION_EWRAM ||
                             region == GBL_BUS_REGION_IWRAM)) {
            *byte = (uint8_t)((value >> (lane * 8u)) & 0xFFu);
        }
    }
    return gbl_bus_make_result(GBL_BUS_STATUS_OK, GBL_BUS_OUTCOME_RAM, 0u,
                               cost.cycles, access_class);
}

/* The same access as gbl_bus_direct_access, but advancing by a cycle count the
 * caller already quoted at eligibility time. The quote inputs are invariant on
 * the direct path, so this must not call gbl_bus_quote again; every other side
 * effect and the returned value/outcome/access_class/cycles stay identical. */
gbl_bus_result gbl_bus_direct_access_quoted(
    gbl_machine *machine, gbl_bus_direction direction,
    gbl_bus_access_role role, uint32_t address, uint8_t width,
    gbl_bus_access_class access_class, uint32_t value, uint64_t cycles,
    gbl_audio_stage *stage)
{
    bool has_fallback = false;
    gbl_bus_outcome first_outcome = GBL_BUS_OUTCOME_NONE;
    gbl_bus_outcome fallback_outcome = GBL_BUS_OUTCOME_NONE;
    uint32_t lane;

    (void)role;
    gbl_machine_direct_advance(machine, cycles, stage);
    machine->dma_stream_valid = false;
    if (direction == GBL_BUS_DIRECTION_READ) {
        const gbl_bus_io_view view = gbl_bus_machine_view(machine);

        value = gbl_bus_read_value(machine, &view, address, width,
                                   machine->open_bus, &has_fallback,
                                   &first_outcome, &fallback_outcome);
        if (!has_fallback) {
            machine->open_bus = gbl_bus_latch_replication(value, width);
        }
        return gbl_bus_make_result(
            GBL_BUS_STATUS_OK,
            has_fallback ? fallback_outcome : first_outcome, value,
            cycles, access_class);
    }
    for (lane = 0u; lane < (uint32_t)width; ++lane) {
        const gbl_bus_region region =
            gbl_bus_region_for_address(address + lane);
        uint8_t *byte = gbl_bus_memory_byte(machine, region, address + lane);

        /* Eligibility admits RAM writes only. */
        if (byte != NULL && (region == GBL_BUS_REGION_EWRAM ||
                             region == GBL_BUS_REGION_IWRAM)) {
            *byte = (uint8_t)((value >> (lane * 8u)) & 0xFFu);
        }
    }
    return gbl_bus_make_result(GBL_BUS_STATUS_OK, GBL_BUS_OUTCOME_RAM, 0u,
                               cycles, access_class);
}

/* Fills the additive refusal diagnosis on a refused DMA unit and returns the
 * status the caller should propagate. The accepted path never calls it. */
static gbl_dma_status gbl_bus_dma_refuse_unit(
    gbl_dma_step_result *result, gbl_dma_status status,
    gbl_time_status time_status, uint8_t channel, uint32_t source_address,
    uint32_t destination_address, uint8_t width,
    gbl_bus_access_class source_sequence,
    gbl_bus_access_class destination_sequence, gbl_dma_refusal_cause cause)
{
    result->status = status;
    result->time_status = time_status;
    result->owner = GBL_MACHINE_BUS_OWNER_DMA;
    result->channel = channel;
    result->source_address = source_address;
    result->destination_address = destination_address;
    result->width = width;
    result->source_sequence = source_sequence;
    result->destination_sequence = destination_sequence;
    result->refusal_cause = cause;
    return result->status;
}

gbl_dma_status gbl_bus_dma_transfer_unit(
    gbl_machine *machine, uint8_t channel, uint64_t cycle_budget,
    gbl_dma_step_result *result)
{
    const gbl_dma_channel_state *dma;
    gbl_cycle_cost source_cost;
    gbl_cycle_cost destination_cost;
    gbl_time_operation source_operation;
    gbl_time_operation operations[GBL_TIME_OPERATION_MAX] = { { 0 } };
    gbl_machine_time_preview source_preview;
    gbl_machine_time_preview unit_preview;
    gbl_time_status time_status;
    uint32_t value = 0u;
    uint32_t source_address;
    uint32_t destination_address;
    uint32_t lane;
    uint8_t width;
    bool has_fallback = false;
    uint32_t destination_region;
    gbl_bus_access_class source_sequence = GBL_BUS_CLASS_NONSEQUENTIAL;
    gbl_bus_access_class destination_sequence = GBL_BUS_CLASS_NONSEQUENTIAL;

    if (machine == NULL || result == NULL || !machine->initialized ||
        channel >= GBL_DMA_CHANNEL_COUNT) {
        if (result != NULL) {
            result->time_status = GBL_TIME_STATUS_DMA_INVALID_ARGUMENT;
        }
        return GBL_DMA_STATUS_INVALID_ARGUMENT;
    }
    dma = &machine->dma_channels[channel];
    source_address = dma->current_source;
    destination_address = dma->current_destination;
    width = (dma->control & UINT16_C(0x0400)) != 0u ? 4u : 2u;
    destination_region =
        (uint32_t)gbl_bus_region_for_address(destination_address);
    if (machine->dma_stream_valid &&
        machine->dma_last_channel == channel &&
        machine->dma_last_width == width) {
        if (machine->dma_last_source <= UINT32_MAX - width &&
            machine->dma_last_source + width == source_address) {
            source_sequence = GBL_BUS_CLASS_SEQUENTIAL;
        }
        if (machine->dma_last_destination <= UINT32_MAX - width &&
            machine->dma_last_destination + width == destination_address) {
            destination_sequence = GBL_BUS_CLASS_SEQUENTIAL;
        }
    }
    if (!dma->active || !dma->startup_complete ||
        machine->bus_owner != GBL_MACHINE_BUS_OWNER_DMA ||
        dma->remaining == 0u || dma->completed_units == UINT64_MAX) {
        return gbl_bus_dma_refuse_unit(
            result, GBL_DMA_STATUS_UNIT_REFUSAL,
            GBL_TIME_STATUS_DMA_UNIT_REFUSAL, channel, source_address,
            destination_address, width, source_sequence, destination_sequence,
            GBL_DMA_REFUSAL_CAUSE_STATE);
    }
    if (gbl_bus_validate_request(machine, source_address, width,
                                 GBL_BUS_CLASS_NONSEQUENTIAL) !=
        GBL_BUS_STATUS_OK) {
        return gbl_bus_dma_refuse_unit(
            result, GBL_DMA_STATUS_UNIT_REFUSAL,
            GBL_TIME_STATUS_DMA_UNIT_REFUSAL, channel, source_address,
            destination_address, width, source_sequence, destination_sequence,
            GBL_DMA_REFUSAL_CAUSE_SOURCE_INVALID);
    }
    if (gbl_bus_validate_request(machine, destination_address, width,
                                 GBL_BUS_CLASS_NONSEQUENTIAL) !=
        GBL_BUS_STATUS_OK) {
        return gbl_bus_dma_refuse_unit(
            result, GBL_DMA_STATUS_UNIT_REFUSAL,
            GBL_TIME_STATUS_DMA_UNIT_REFUSAL, channel, source_address,
            destination_address, width, source_sequence, destination_sequence,
            GBL_DMA_REFUSAL_CAUSE_DESTINATION_INVALID);
    }
    if (destination_region != GBL_BUS_REGION_EWRAM &&
        destination_region != GBL_BUS_REGION_IWRAM &&
        destination_region != GBL_BUS_REGION_PRAM &&
        destination_region != GBL_BUS_REGION_VRAM &&
        destination_region != GBL_BUS_REGION_OAM &&
        (destination_region != GBL_BUS_REGION_IO ||
         !((destination_address >= UINT32_C(0x04000000) &&
            destination_address <= UINT32_C(0x04000056)) ||
           (destination_address >= UINT32_C(0x04000060) &&
            destination_address <= UINT32_C(0x040000A8))))) {
        return gbl_bus_dma_refuse_unit(
            result, GBL_DMA_STATUS_UNIT_REFUSAL,
            GBL_TIME_STATUS_DMA_UNIT_REFUSAL, channel, source_address,
            destination_address, width, source_sequence, destination_sequence,
            GBL_DMA_REFUSAL_CAUSE_DESTINATION_POLICY);
    }
    if (!gbl_bus_quote(machine, source_address, GBL_BUS_DIRECTION_READ,
                       width, source_sequence, GBL_BUS_ROLE_DATA,
                       &source_cost)) {
        return gbl_bus_dma_refuse_unit(
            result, GBL_DMA_STATUS_UNIT_REFUSAL,
            GBL_TIME_STATUS_DMA_UNIT_REFUSAL, channel, source_address,
            destination_address, width, source_sequence, destination_sequence,
            GBL_DMA_REFUSAL_CAUSE_SOURCE_QUOTE);
    }
    if (!gbl_bus_quote(machine, destination_address,
                       GBL_BUS_DIRECTION_WRITE, width,
                       destination_sequence, GBL_BUS_ROLE_DATA,
                       &destination_cost)) {
        return gbl_bus_dma_refuse_unit(
            result, GBL_DMA_STATUS_UNIT_REFUSAL,
            GBL_TIME_STATUS_DMA_UNIT_REFUSAL, channel, source_address,
            destination_address, width, source_sequence, destination_sequence,
            GBL_DMA_REFUSAL_CAUSE_DESTINATION_QUOTE);
    }
    if (source_cost.cycles > UINT64_MAX - destination_cost.cycles) {
        return gbl_bus_dma_refuse_unit(
            result, GBL_DMA_STATUS_UNIT_REFUSAL,
            GBL_TIME_STATUS_DMA_UNIT_REFUSAL, channel, source_address,
            destination_address, width, source_sequence, destination_sequence,
            GBL_DMA_REFUSAL_CAUSE_CYCLE_OVERFLOW);
    }
    if (source_cost.cycles + destination_cost.cycles > cycle_budget) {
        result->status = GBL_DMA_STATUS_BUDGET_REFUSAL;
        return result->status;
    }
    source_operation = (gbl_time_operation){
        GBL_TIME_OPERATION_BUS_READ, width, source_address, 0u,
        source_cost.cycles
    };
    time_status = gbl_machine_prepare_operations_unpublished(
        machine, &source_operation, 1u, &source_preview);
    if (time_status != GBL_TIME_STATUS_OK) {
        return gbl_bus_dma_refuse_unit(
            result,
            time_status == GBL_TIME_STATUS_CYCLE_OVERFLOW
                ? GBL_DMA_STATUS_TIME_OVERFLOW
                : time_status == GBL_TIME_STATUS_EVENT_DISPATCH_LIMIT
                      ? GBL_DMA_STATUS_EVENT_DISPATCH_LIMIT
                      : GBL_DMA_STATUS_UNIT_REFUSAL,
            time_status, channel, source_address, destination_address, width,
            source_sequence, destination_sequence,
            time_status == GBL_TIME_STATUS_CYCLE_OVERFLOW
                ? GBL_DMA_REFUSAL_CAUSE_CYCLE_OVERFLOW
                : GBL_DMA_REFUSAL_CAUSE_TIME);
    }
    const gbl_bus_io_view source_view =
        gbl_bus_preview_view(&source_preview);
    for (lane = 0u; lane < width; ++lane) {
        uint8_t byte_value;
        gbl_bus_outcome lane_outcome;

        if (!gbl_bus_read_lane(machine, &source_view,
                               source_address + lane, &byte_value,
                               &lane_outcome)) {
            byte_value = gbl_bus_latch_byte(dma->read_latch, lane);
            has_fallback = true;
        }
        value |= (uint32_t)byte_value << (lane * 8u);
    }
    operations[0] = source_operation;
    operations[1] = (gbl_time_operation){
        GBL_TIME_OPERATION_BUS_WRITE, width, destination_address, value,
        destination_cost.cycles
    };
    time_status = gbl_machine_prepare_operations_unpublished(machine, operations, 2u,
                                                 &unit_preview);
    if (time_status != GBL_TIME_STATUS_OK) {
        return gbl_bus_dma_refuse_unit(
            result,
            time_status == GBL_TIME_STATUS_CYCLE_OVERFLOW
                ? GBL_DMA_STATUS_TIME_OVERFLOW
                : time_status == GBL_TIME_STATUS_EVENT_DISPATCH_LIMIT
                      ? GBL_DMA_STATUS_EVENT_DISPATCH_LIMIT
                      : GBL_DMA_STATUS_UNIT_REFUSAL,
            time_status, channel, source_address, destination_address, width,
            source_sequence, destination_sequence,
            time_status == GBL_TIME_STATUS_CYCLE_OVERFLOW
                ? GBL_DMA_REFUSAL_CAUSE_CYCLE_OVERFLOW
                : GBL_DMA_REFUSAL_CAUSE_TIME);
    }

    gbl_machine_commit_time(machine, &unit_preview);
    if (!has_fallback) {
        machine->open_bus = gbl_bus_latch_replication(value, width);
    }
    machine->dma_channels[channel].read_latch =
        gbl_bus_latch_replication(value, width);
    machine->dma_last_channel = channel;
    machine->dma_last_width = width;
    machine->dma_last_source = source_address;
    machine->dma_last_destination = destination_address;
    machine->dma_stream_valid = true;
    for (lane = 0u; lane < width; ++lane) {
        (void)gbl_bus_write_lane(
            machine, destination_address + lane,
            (uint8_t)((value >> (lane * 8u)) & UINT32_C(0xFF)), width);
    }
    result->status = GBL_DMA_STATUS_OK;
    result->owner = GBL_MACHINE_BUS_OWNER_DMA;
    result->channel = channel;
    result->source_address = source_address;
    result->destination_address = destination_address;
    result->value = value;
    result->width = width;
    result->source_cycles = source_cost.cycles;
    result->destination_cycles = destination_cost.cycles;
    result->source_sequence = source_sequence;
    result->destination_sequence = destination_sequence;
    result->completion_cycle = machine->master_cycles;
    result->unit_completed = true;
    result->used_channel_latch = has_fallback;
    if (has_fallback) {
        result->value_provenance =
            GBL_DMA_VALUE_PROVENANCE_PROJECT_SELECTED;
        result->result_classification =
            GBL_DMA_RESULT_CLASSIFICATION_DISPUTED;
        result->dispute = GBL_DMA_DISPUTE_LATCH;
        result->hardware_qualification =
            GBL_HARDWARE_QUALIFICATION_UNKNOWN;
    }
    return result->status;
}

gbl_bus_result gbl_bus_internal(gbl_machine *machine, uint64_t cycles)
{
    gbl_bus_result result;
    gbl_time_status time_status;
    gbl_machine_time_preview time_preview;
    const gbl_time_operation time_operation = {
        GBL_TIME_OPERATION_INTERNAL, 0u, 0u, 0u, cycles
    };

    if (machine == NULL || !machine->initialized) {
        return gbl_bus_error(GBL_BUS_STATUS_INVALID_ARGUMENT,
                             GBL_BUS_CLASS_NONSEQUENTIAL);
    }
    time_status = gbl_machine_prepare_operations_unpublished(
        machine, &time_operation, 1u, &time_preview);
    if (time_status != GBL_TIME_STATUS_OK) {
        return gbl_bus_error(gbl_bus_status_from_time(time_status),
                             GBL_BUS_CLASS_NONSEQUENTIAL);
    }
    gbl_machine_commit_time(machine, &time_preview);
    result = gbl_bus_make_result(GBL_BUS_STATUS_OK, GBL_BUS_OUTCOME_NONE, 0u,
                                 cycles, GBL_BUS_CLASS_NONSEQUENTIAL);
    return result;
}
