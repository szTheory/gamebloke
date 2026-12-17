#include "check.h"
#include "gamebloke/gamebloke.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define TEST_IMAGE_SIZE 0xC0u
#define TIMER0_IF_BIT UINT16_C(0x0008)
#define TIMER0_MARKER UINT32_C(0x54494D45)
#define TIMER0_MARKER_ADDRESS UINT32_C(0x03000100)
#define TIMER0_IF_ADDRESS UINT32_C(0x04000202)

typedef struct guest_observation {
    gbl_run_result run;
    uint64_t machine_cycle_delta;
    uint32_t marker;
    uint16_t interrupt_flags;
} guest_observation;

static void *test_allocate(void *context, size_t size)
{
    (void)context;
    return malloc(size);
}

static void test_release(void *context, void *pointer, size_t size)
{
    (void)context;
    (void)size;
    free(pointer);
}

static void write_word(uint8_t *bytes, size_t offset, uint32_t value)
{
    bytes[offset] = (uint8_t)(value & UINT32_C(0xFF));
    bytes[offset + 1u] = (uint8_t)((value >> 8u) & UINT32_C(0xFF));
    bytes[offset + 2u] = (uint8_t)((value >> 16u) & UINT32_C(0xFF));
    bytes[offset + 3u] = (uint8_t)(value >> 24u);
}

static void make_guest_image(uint8_t image[TEST_IMAGE_SIZE], bool enable_timer)
{
    memset(image, 0, TEST_IMAGE_SIZE);

    /* Original ARM instructions: store reload/control, poll IF, and write
     * the semantic marker only after observing Timer 0's request bit. */
    write_word(image, 0x00u, UINT32_C(0xE59F002C)); /* LDR r0, timer base */
    write_word(image, 0x04u, UINT32_C(0xE59F102C)); /* LDR r1, timer setup */
    write_word(image, 0x08u, UINT32_C(0xE5801000)); /* STR r1, [r0] */
    write_word(image, 0x0Cu, UINT32_C(0xE59F2028)); /* LDR r2, IF address */
    write_word(image, 0x10u, UINT32_C(0xE3A04008)); /* MOV r4, #8 */
    write_word(image, 0x14u, UINT32_C(0xE1D230B0)); /* LDRH r3, [r2] */
    write_word(image, 0x18u, UINT32_C(0xE1130004)); /* TST r3, r4 */
    write_word(image, 0x1Cu, UINT32_C(0x1A000000)); /* BNE marker */
    write_word(image, 0x20u, UINT32_C(0xEAFFFFFB)); /* B poll */
    write_word(image, 0x24u, UINT32_C(0xE59F2014)); /* LDR r2, marker addr */
    write_word(image, 0x28u, UINT32_C(0xE59F3014)); /* LDR r3, marker */
    write_word(image, 0x2Cu, UINT32_C(0xE5823000)); /* STR r3, [r2] */
    write_word(image, 0x30u, UINT32_C(0xEAFFFFFE)); /* B stop */

    write_word(image, 0x34u, UINT32_C(0x04000100));
    write_word(image, 0x38u, enable_timer ? UINT32_C(0x00C0FFF0)
                                         : UINT32_C(0x0000FFF0));
    write_word(image, 0x3Cu, TIMER0_IF_ADDRESS);
    write_word(image, 0x40u, TIMER0_MARKER_ADDRESS);
    write_word(image, 0x44u, TIMER0_MARKER);
}

static bool run_guest(bool enable_timer, guest_observation *observation)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine *machine;
    gbl_run_options options = { UINT64_C(10000), 0u, 0u, NULL };
    gbl_allocator allocator = { NULL, test_allocate, test_release };
    gbl_bus_result if_read;
    gbl_load_result load;
    uint8_t marker_bytes[sizeof(observation->marker)] = { 0u };
    uint64_t start_cycle;
    size_t index;

    if (observation == NULL) {
        return false;
    }
    *observation = (guest_observation){ 0 };
    make_guest_image(image, enable_timer);
    machine = calloc(1u, sizeof(*machine));
    if (machine == NULL) {
        return false;
    }
    if (gbl_machine_init(machine, &allocator) != GBL_BUS_STATUS_OK) {
        free(machine);
        return false;
    }
    load = gbl_load_rom(machine, image, sizeof(image));
    if (load.status != GBL_LOAD_STATUS_OK ||
        load.reason != GBL_LOAD_REASON_NONE) {
        gbl_machine_dispose(machine);
        free(machine);
        return false;
    }
    start_cycle = machine->master_cycles;
    if (gbl_cpu_run(machine, &options, &observation->run) !=
        GBL_RUN_STATUS_OK) {
        gbl_machine_dispose(machine);
        free(machine);
        return false;
    }
    if (machine->master_cycles < start_cycle) {
        gbl_machine_dispose(machine);
        free(machine);
        return false;
    }
    observation->machine_cycle_delta = machine->master_cycles - start_cycle;
    if (gbl_machine_peek(machine, TIMER0_MARKER_ADDRESS, marker_bytes,
                         sizeof(marker_bytes)) != GBL_PEEK_STATUS_OK) {
        gbl_machine_dispose(machine);
        free(machine);
        return false;
    }
    for (index = 0u; index < sizeof(marker_bytes); ++index) {
        observation->marker |= (uint32_t)marker_bytes[index]
                              << (index * 8u);
    }

    /* Avoid treating a prior instruction fetch on open bus as an IF request. */
    machine->open_bus = 0u;
    if_read = gbl_bus_read(machine, TIMER0_IF_ADDRESS, 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL);
    if (if_read.status != GBL_BUS_STATUS_OK) {
        gbl_machine_dispose(machine);
        free(machine);
        return false;
    }
    observation->interrupt_flags = (uint16_t)if_read.value;
    gbl_machine_dispose(machine);
    free(machine);
    return true;
}

static int run_tracer(void)
{
    guest_observation first;
    guest_observation second;
    guest_observation disabled;

    CHECK(run_guest(true, &first));
    CHECK(run_guest(true, &second));
    CHECK(run_guest(false, &disabled));

    CHECK(first.marker == TIMER0_MARKER);
    CHECK((first.interrupt_flags & TIMER0_IF_BIT) != 0u);
    CHECK(first.run.cycles > 0u);
    CHECK(first.run.bus_cycles <= UINT64_MAX - first.run.internal_cycles);
    CHECK(first.run.cycles == first.run.bus_cycles +
                                 first.run.internal_cycles);
    CHECK(first.run.cycles == first.machine_cycle_delta);
    CHECK(second.marker == TIMER0_MARKER);
    CHECK((second.interrupt_flags & TIMER0_IF_BIT) != 0u);
    CHECK(first.run.cycles == second.run.cycles);
    CHECK(second.run.cycles == second.run.bus_cycles +
                                  second.run.internal_cycles);
    CHECK(second.run.cycles == second.machine_cycle_delta);
    CHECK(first.marker == second.marker);
    CHECK(disabled.marker == 0u);
    CHECK(disabled.run.termination == GBL_RUN_TIMEOUT);
    CHECK(disabled.run.reason == GBL_RUN_REASON_CYCLE_BUDGET);
    CHECK(disabled.run.cycles == disabled.run.bus_cycles +
                                    disabled.run.internal_cycles);
    CHECK(disabled.run.cycles == disabled.machine_cycle_delta);
    CHECK((disabled.interrupt_flags & TIMER0_IF_BIT) == 0u);
    printf("timer0.costs: model=%s bus=%llu internal=%llu total=%llu delta=%llu\n",
           GBL_TIMER_MODEL_NAME,
           (unsigned long long)first.run.bus_cycles,
           (unsigned long long)first.run.internal_cycles,
           (unsigned long long)first.run.cycles,
           (unsigned long long)first.machine_cycle_delta);
    if (disabled.marker == 0u &&
        disabled.run.reason == GBL_RUN_REASON_CYCLE_BUDGET) {
        puts("EXPECTED timer0-overflow-timeout");
    }
    if (CHECK_DONE() == 0) {
        puts("timer0.guest.tracer: semantic overflow and disabled control ok");
        return 0;
    }
    return 1;
}

static const char *bus_region_name(gbl_bus_region region)
{
    switch (region) {
    case GBL_BUS_REGION_BIOS: return "bios";
    case GBL_BUS_REGION_EWRAM: return "ewram";
    case GBL_BUS_REGION_IWRAM: return "iwram";
    case GBL_BUS_REGION_IO: return "io";
    case GBL_BUS_REGION_PRAM: return "pram";
    case GBL_BUS_REGION_VRAM: return "vram";
    case GBL_BUS_REGION_OAM: return "oam";
    case GBL_BUS_REGION_ROM: return "rom";
    case GBL_BUS_REGION_UNMAPPED: return "unmapped";
    case GBL_BUS_REGION_COUNT: break;
    }
    return "invalid";
}

static int run_costs(void)
{
    static const uint8_t widths[] = { 1u, 2u, 4u };
    static const gbl_bus_access_class sequences[] = {
        GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_CLASS_SEQUENTIAL
    };
    static const char *const sequence_names[] = { "n", "s" };
    static const gbl_bus_direction directions[] = {
        GBL_BUS_DIRECTION_READ, GBL_BUS_DIRECTION_WRITE
    };
    static const char *const direction_names[] = { "read", "write" };
    static const gbl_bus_access_role roles[] = {
        GBL_BUS_ROLE_FETCH, GBL_BUS_ROLE_DATA
    };
    static const char *const role_names[] = { "fetch", "data" };
    static const uint32_t window_addresses[] = {
        UINT32_C(0x08000002), UINT32_C(0x0A000002), UINT32_C(0x0C000002)
    };
    static const uint16_t waitcnt_values[] = { UINT16_C(0), UINT16_C(0x06D8) };
    static const uint8_t first_costs[2][3] = {
        { 5u, 5u, 5u }, { 3u, 3u, 3u }
    };
    static const uint8_t sequential_costs[2][3] = {
        { 3u, 5u, 9u }, { 2u, 2u, 2u }
    };
    size_t row_count = 0u;
    size_t direction_index;
    size_t region_index;
    size_t width_index;
    size_t sequence_index;
    size_t role_index;
    gbl_cycle_cost sentinel = {
        UINT64_C(7), GBL_CYCLE_COST_PROJECT_SELECTED, "sentinel"
    };
    gbl_cycle_cost unchanged = sentinel;

    CHECK(!gbl_bus_cost_for(GBL_BUS_DIRECTION_READ, GBL_BUS_REGION_EWRAM,
                            3u, GBL_BUS_CLASS_NONSEQUENTIAL,
                            GBL_BUS_ROLE_DATA, &sentinel));
    CHECK(sentinel.cycles == unchanged.cycles &&
          sentinel.provenance == unchanged.provenance &&
          sentinel.model == unchanged.model);
    CHECK(!gbl_bus_cost_for(GBL_BUS_DIRECTION_WRITE, GBL_BUS_REGION_EWRAM,
                            4u, GBL_BUS_CLASS_SEQUENTIAL,
                            GBL_BUS_ROLE_FETCH, &sentinel));
    CHECK(!gbl_bus_cost_for((gbl_bus_direction)99,
                            GBL_BUS_REGION_EWRAM, 4u,
                            GBL_BUS_CLASS_SEQUENTIAL,
                            GBL_BUS_ROLE_DATA, &sentinel));
    CHECK(!gbl_bus_cost_for(GBL_BUS_DIRECTION_READ,
                            (gbl_bus_region)99, 4u,
                            GBL_BUS_CLASS_SEQUENTIAL,
                            GBL_BUS_ROLE_DATA, &sentinel));
    CHECK(!gbl_bus_cost_for(GBL_BUS_DIRECTION_READ, GBL_BUS_REGION_EWRAM,
                            4u, (gbl_bus_access_class)99,
                            GBL_BUS_ROLE_DATA, &sentinel));
    CHECK(!gbl_bus_cost_for(GBL_BUS_DIRECTION_READ, GBL_BUS_REGION_EWRAM,
                            4u, GBL_BUS_CLASS_SEQUENTIAL,
                            (gbl_bus_access_role)99, &sentinel));
    CHECK(!gbl_bus_cost_for(GBL_BUS_DIRECTION_READ, GBL_BUS_REGION_EWRAM,
                            4u, GBL_BUS_CLASS_SEQUENTIAL,
                            GBL_BUS_ROLE_DATA, NULL));
    CHECK(gbl_bus_region_for_address(UINT32_C(0x02000000)) ==
          GBL_BUS_REGION_EWRAM);
    CHECK(gbl_bus_region_for_address(UINT32_C(0x08000000)) ==
          GBL_BUS_REGION_ROM);

    puts("model=gamebloke-timer-model-1 provenance=project-selected rows=162");
    puts("direction,region,width,sequence,role,cycles,provenance,model");
    for (direction_index = 0u;
         direction_index < sizeof(directions) / sizeof(directions[0]);
         ++direction_index) {
        for (region_index = 0u;
             region_index < (size_t)GBL_BUS_REGION_COUNT; ++region_index) {
            for (width_index = 0u;
                 width_index < sizeof(widths) / sizeof(widths[0]);
                 ++width_index) {
                for (sequence_index = 0u;
                     sequence_index <
                         sizeof(sequences) / sizeof(sequences[0]);
                     ++sequence_index) {
                    for (role_index = 0u;
                         role_index < sizeof(roles) / sizeof(roles[0]);
                         ++role_index) {
                        const gbl_bus_region region =
                            (gbl_bus_region)region_index;
                        gbl_cycle_cost cost = { 0u, 0, NULL };

                        if (directions[direction_index] ==
                                GBL_BUS_DIRECTION_WRITE &&
                            roles[role_index] == GBL_BUS_ROLE_FETCH) {
                            continue;
                        }
                        CHECK(gbl_bus_cost_for(
                            directions[direction_index], region,
                            widths[width_index], sequences[sequence_index],
                            roles[role_index], &cost));
                        const bool rom = region == GBL_BUS_REGION_ROM;
                        const uint64_t expected_cycles =
                            rom ? (widths[width_index] == 4u
                                       ? UINT64_C(8)
                                       : UINT64_C(5))
                                : UINT64_C(1);
                        const gbl_cycle_cost_provenance expected_provenance =
                            rom ? GBL_CYCLE_COST_SOURCE_BACKED
                                : GBL_CYCLE_COST_PROJECT_SELECTED;
                        const char *const expected_model =
                            rom ? "nintendo-agb-programming-manual-v1.1"
                                : GBL_TIMER_MODEL_NAME;

                        CHECK(cost.cycles == expected_cycles);
                        CHECK(cost.provenance == expected_provenance);
                        CHECK_STREQ(cost.model, expected_model);
                        printf("%s,%s,%u,%s,%s,%llu,%s,%s\n",
                               direction_names[direction_index],
                               bus_region_name(region), widths[width_index],
                               sequence_names[sequence_index],
                               role_names[role_index],
                               (unsigned long long)cost.cycles,
                               rom ? "source-backed" : "project-selected",
                               cost.model);
                        ++row_count;
                    }
                }
            }
        }
    }
    CHECK(row_count == 162u);
    puts("contextual-rom,address,waitcnt,width,sequence,cycles,provenance,model");
    for (size_t wait_index = 0u;
         wait_index < sizeof(waitcnt_values) / sizeof(waitcnt_values[0]);
         ++wait_index) {
        for (size_t window = 0u;
             window < sizeof(window_addresses) / sizeof(window_addresses[0]);
             ++window) {
            for (size_t context_sequence_index = 0u;
                 context_sequence_index <
                     sizeof(sequences) / sizeof(sequences[0]);
                 ++context_sequence_index) {
                for (size_t context_width_index = 0u;
                     context_width_index < 2u; ++context_width_index) {
                    const uint8_t width = context_width_index == 0u ? 2u : 4u;
                    const bool nonsequential =
                        sequences[context_sequence_index] ==
                        GBL_BUS_CLASS_NONSEQUENTIAL;
                    const uint64_t first = first_costs[wait_index][window];
                    const uint64_t sequential =
                        sequential_costs[wait_index][window];
                    const uint64_t expected_cycles = width == 2u
                        ? (nonsequential ? first : sequential)
                        : (nonsequential ? first + sequential
                                         : sequential * UINT64_C(2));
                    gbl_cycle_cost cost = { 0u, 0, NULL };

                    CHECK(gbl_bus_quote_waitcnt(
                        waitcnt_values[wait_index], window_addresses[window],
                        GBL_BUS_DIRECTION_READ, width,
                        sequences[context_sequence_index], GBL_BUS_ROLE_DATA,
                        &cost));
                    CHECK(cost.cycles == expected_cycles);
                    CHECK(cost.provenance == GBL_CYCLE_COST_SOURCE_BACKED);
                    CHECK_STREQ(cost.model,
                                "nintendo-agb-programming-manual-v1.1");
                    printf("%s,%08x,%04x,%u,%s,%llu,source-backed,%s\n",
                           window == 0u ? "ws0" : window == 1u ? "ws1" : "ws2",
                           window_addresses[window], waitcnt_values[wait_index],
                           width, sequence_names[context_sequence_index],
                           (unsigned long long)cost.cycles, cost.model);
                }
            }
        }
    }
    if (CHECK_DONE() == 0) {
        return 0;
    }
    return 1;
}

typedef struct time_snapshot {
    uint64_t master_cycles;
    uint64_t next_event_sequence;
    uint16_t interrupt_flags;
    uint16_t interrupt_enable;
    uint16_t interrupt_master_enable;
    uint16_t waitcnt;
    gbl_machine_bus_owner bus_owner;
    uint8_t dma_last_channel;
    uint8_t dma_last_width;
    uint32_t dma_last_source;
    uint32_t dma_last_destination;
    bool dma_stream_valid;
    gbl_dma_channel_state dma_channels[GBL_DMA_CHANNEL_COUNT];
    uint16_t pressed_keys;
    uint16_t key_control;
    bool key_condition;
    bool key_irq_condition;
    uint32_t open_bus;
    size_t event_count;
    gbl_event events[GBL_EVENT_CAPACITY];
    gbl_timer_state timers[GBL_TIMER_COUNT];
    uint64_t input_generation;
    size_t input_event_count;
    size_t input_event_cursor;
    gbl_input_event input_events[GBL_INPUT_EVENT_CAPACITY];
} time_snapshot;

static gbl_machine *new_empty_machine(void)
{
    gbl_machine *machine = calloc(1u, sizeof(*machine));

    if (machine == NULL ||
        gbl_machine_init(machine, NULL) != GBL_BUS_STATUS_OK) {
        free(machine);
        return NULL;
    }
    return machine;
}

static void free_machine(gbl_machine *machine)
{
    if (machine != NULL) {
        gbl_machine_dispose(machine);
        free(machine);
    }
}

static gbl_machine *new_power_machine(void)
{
    uint8_t image[TEST_IMAGE_SIZE] = { 0u };
    gbl_allocator allocator = { NULL, test_allocate, test_release };
    gbl_machine *machine = calloc(1u, sizeof(*machine));
    gbl_load_result load;

    if (machine == NULL ||
        gbl_machine_init(machine, &allocator) != GBL_BUS_STATUS_OK) {
        free(machine);
        return NULL;
    }
    write_word(image, 0u, UINT32_C(0xE1A00000));
    write_word(image, 4u, UINT32_C(0xE1A00000));
    write_word(image, 8u, UINT32_C(0xE1A00000));
    load = gbl_load_rom(machine, image, sizeof(image));
    if (load.status != GBL_LOAD_STATUS_OK ||
        load.reason != GBL_LOAD_REASON_NONE) {
        free_machine(machine);
        return NULL;
    }
    machine->cpu.cpsr = UINT32_C(0x0000001F);
    machine->cpu.execution_address = UINT32_C(0x08000000);
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000000), UINT32_C(0xE1A00000), 4u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000004), UINT32_C(0xE1A00000), 4u, true
    };
    machine->cpu.next_fetch_sequential = true;
    if (gbl_machine_set_power_state(
            machine, GBL_MACHINE_POWER_HALTED) != GBL_TIME_STATUS_OK) {
        free_machine(machine);
        return NULL;
    }
    return machine;
}

static bool event_equal(const gbl_event *left, const gbl_event *right)
{
    return left->cycle == right->cycle &&
           left->sequence == right->sequence &&
           left->generation == right->generation &&
           left->priority == right->priority && left->kind == right->kind &&
           left->timer_index == right->timer_index &&
           left->dma_channel == right->dma_channel &&
           left->live == right->live &&
           left->input_index == right->input_index;
}

static gbl_event *find_machine_event(gbl_machine *machine, uint8_t kind,
                                     uint8_t timer_index)
{
    size_t index;

    if (machine == NULL) {
        return NULL;
    }
    for (index = 0u; index < machine->event_count; ++index) {
        gbl_event *event = &machine->events[index];

        if (event->live && event->kind == kind &&
            (kind != (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW ||
             event->timer_index == timer_index)) {
            return event;
        }
    }
    return NULL;
}

static size_t count_machine_events(const gbl_machine *machine, uint8_t kind)
{
    size_t index;
    size_t count = 0u;

    if (machine == NULL) {
        return 0u;
    }
    for (index = 0u; index < machine->event_count; ++index) {
        if (machine->events[index].live &&
            machine->events[index].kind == kind) {
            ++count;
        }
    }
    return count;
}

static bool has_current_ppu_boundary(gbl_machine *machine)
{
    const gbl_event *event = find_machine_event(
        machine, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY, 0u);

    return event != NULL && event->generation == machine->ppu.generation &&
           event->priority == 9u;
}

static bool timer_event_matches(gbl_machine *machine,
                                uint8_t timer_index, uint64_t cycle)
{
    const gbl_event *event = find_machine_event(
        machine, (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW, timer_index);

    return event != NULL && event->cycle == cycle &&
           event->generation == machine->timers[timer_index].generation &&
           event->priority == timer_index;
}

static bool timer_queue_matches(gbl_machine *machine,
                                size_t timer_event_count)
{
    return machine != NULL &&
           machine->event_count == timer_event_count + 1u &&
           count_machine_events(machine,
               (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY) == 1u &&
           count_machine_events(machine,
               (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW) == timer_event_count &&
           has_current_ppu_boundary(machine);
}

static bool advance_through_bounded_event_chunks(gbl_machine *machine,
                                                 uint64_t target_cycle)
{
    const uint64_t chunk_cycles = GBL_PPU_HBLANK_CYCLES * UINT64_C(512);

    if (machine == NULL || target_cycle < machine->master_cycles) {
        return false;
    }
    while (machine->master_cycles < target_cycle) {
        const uint64_t remaining = target_cycle - machine->master_cycles;
        const uint64_t next_cycle = remaining > chunk_cycles
            ? machine->master_cycles + chunk_cycles
            : target_cycle;

        if (gbl_machine_advance_to(machine, next_cycle) != GBL_TIME_STATUS_OK) {
            return false;
        }
    }
    return true;
}

static bool set_synthetic_clock_after_invalidating_ppu(
    gbl_machine *machine, uint64_t target_cycle)
{
    gbl_event *event = find_machine_event(
        machine, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY, 0u);

    if (event == NULL || event->generation != machine->ppu.generation ||
        event->cycle >= target_cycle || machine->ppu.generation == UINT64_MAX) {
        return false;
    }
    /* The near-overflow fixture cannot advance through an unbounded frame
     * history. Invalidate its earlier PPU boundary before the direct jump. */
    ++machine->ppu.generation;
    machine->master_cycles = target_cycle;
    return event->generation != machine->ppu.generation;
}

static bool input_event_equal(const gbl_input_event *left,
                              const gbl_input_event *right)
{
    return left->cycle == right->cycle &&
           left->pressed_mask == right->pressed_mask;
}

static bool timer_equal(const gbl_timer_state *left,
                        const gbl_timer_state *right)
{
    return left->reload == right->reload && left->counter == right->counter &&
           left->divisor == right->divisor && left->phase == right->phase &&
           left->anchor_cycle == right->anchor_cycle &&
           left->generation == right->generation &&
           left->enabled == right->enabled &&
           left->irq_enabled == right->irq_enabled &&
           left->cascade == right->cascade;
}

static bool dma_channel_equal(const gbl_dma_channel_state *left,
                              const gbl_dma_channel_state *right)
{
    return left->source_address == right->source_address &&
           left->destination_address == right->destination_address &&
           left->current_source == right->current_source &&
           left->current_destination == right->current_destination &&
           left->read_latch == right->read_latch &&
           left->completed_units == right->completed_units &&
           left->generation == right->generation &&
           left->count == right->count && left->control == right->control &&
           left->remaining == right->remaining &&
           left->pending == right->pending && left->armed == right->armed &&
           left->active == right->active &&
           left->startup_complete == right->startup_complete;
}

static void take_time_snapshot(const gbl_machine *machine,
                               time_snapshot *snapshot)
{
    size_t index;

    snapshot->master_cycles = machine->master_cycles;
    snapshot->next_event_sequence = machine->next_event_sequence;
    snapshot->interrupt_flags = machine->interrupt_flags;
    snapshot->interrupt_enable = machine->interrupt_enable;
    snapshot->interrupt_master_enable = machine->interrupt_master_enable;
    snapshot->waitcnt = machine->waitcnt;
    snapshot->bus_owner = machine->bus_owner;
    snapshot->dma_last_channel = machine->dma_last_channel;
    snapshot->dma_last_width = machine->dma_last_width;
    snapshot->dma_last_source = machine->dma_last_source;
    snapshot->dma_last_destination = machine->dma_last_destination;
    snapshot->dma_stream_valid = machine->dma_stream_valid;
    for (index = 0u; index < GBL_DMA_CHANNEL_COUNT; ++index) {
        snapshot->dma_channels[index] = machine->dma_channels[index];
    }
    snapshot->pressed_keys = machine->pressed_keys;
    snapshot->key_control = machine->key_control;
    snapshot->key_condition = machine->key_condition;
    snapshot->key_irq_condition = machine->key_irq_condition;
    snapshot->open_bus = machine->open_bus;
    snapshot->event_count = machine->event_count;
    for (index = 0u; index < GBL_EVENT_CAPACITY; ++index) {
        snapshot->events[index] = machine->events[index];
    }
    for (index = 0u; index < GBL_TIMER_COUNT; ++index) {
        snapshot->timers[index] = machine->timers[index];
    }
    snapshot->input_generation = machine->input_generation;
    snapshot->input_event_count = machine->input_event_count;
    snapshot->input_event_cursor = machine->input_event_cursor;
    for (index = 0u; index < machine->input_event_count; ++index) {
        snapshot->input_events[index] = machine->input_events[index];
    }
}

static bool time_matches_snapshot(const gbl_machine *machine,
                                  const time_snapshot *snapshot)
{
    size_t index;

    if (machine->master_cycles != snapshot->master_cycles ||
        machine->next_event_sequence != snapshot->next_event_sequence ||
        machine->interrupt_flags != snapshot->interrupt_flags ||
        machine->interrupt_enable != snapshot->interrupt_enable ||
        machine->interrupt_master_enable !=
            snapshot->interrupt_master_enable ||
        machine->waitcnt != snapshot->waitcnt ||
        machine->bus_owner != snapshot->bus_owner ||
        machine->dma_last_channel != snapshot->dma_last_channel ||
        machine->dma_last_width != snapshot->dma_last_width ||
        machine->dma_last_source != snapshot->dma_last_source ||
        machine->dma_last_destination != snapshot->dma_last_destination ||
        machine->dma_stream_valid != snapshot->dma_stream_valid ||
        machine->pressed_keys != snapshot->pressed_keys ||
        machine->key_control != snapshot->key_control ||
        machine->key_condition != snapshot->key_condition ||
        machine->key_irq_condition != snapshot->key_irq_condition ||
        machine->open_bus != snapshot->open_bus ||
        machine->event_count != snapshot->event_count ||
        machine->input_generation != snapshot->input_generation ||
        machine->input_event_count != snapshot->input_event_count ||
        machine->input_event_cursor != snapshot->input_event_cursor) {
        return false;
    }
    for (index = 0u; index < GBL_EVENT_CAPACITY; ++index) {
        if (!event_equal(&machine->events[index], &snapshot->events[index])) {
            return false;
        }
    }
    for (index = 0u; index < GBL_TIMER_COUNT; ++index) {
        if (!timer_equal(&machine->timers[index], &snapshot->timers[index])) {
            return false;
        }
    }
    for (index = 0u; index < GBL_DMA_CHANNEL_COUNT; ++index) {
        if (!dma_channel_equal(&machine->dma_channels[index],
                               &snapshot->dma_channels[index])) {
            return false;
        }
    }
    for (index = 0u; index < machine->input_event_count; ++index) {
        if (!input_event_equal(&machine->input_events[index],
                                        &snapshot->input_events[index])) {
            return false;
        }
    }
    return true;
}

static bool preview_equal(const gbl_machine_time_preview *left,
                          const gbl_machine_time_preview *right)
{
    size_t index;

    if (left->master_cycles != right->master_cycles ||
        left->next_event_sequence != right->next_event_sequence ||
        left->interrupt_flags != right->interrupt_flags ||
        left->interrupt_enable != right->interrupt_enable ||
        left->interrupt_master_enable != right->interrupt_master_enable ||
        left->waitcnt != right->waitcnt ||
        left->bus_owner != right->bus_owner ||
        left->dma_last_channel != right->dma_last_channel ||
        left->dma_last_width != right->dma_last_width ||
        left->dma_last_source != right->dma_last_source ||
        left->dma_last_destination != right->dma_last_destination ||
        left->dma_stream_valid != right->dma_stream_valid ||
        left->pressed_keys != right->pressed_keys ||
        left->key_control != right->key_control ||
        left->key_condition != right->key_condition ||
        left->key_irq_condition != right->key_irq_condition ||
        left->event_count != right->event_count) {
        return false;
    }
    for (index = 0u; index < GBL_EVENT_CAPACITY; ++index) {
        if (!event_equal(&left->events[index], &right->events[index])) {
            return false;
        }
    }
    for (index = 0u; index < GBL_TIMER_COUNT; ++index) {
        if (!timer_equal(&left->timers[index], &right->timers[index])) {
            return false;
        }
    }
    for (index = 0u; index < GBL_DMA_CHANNEL_COUNT; ++index) {
        if (!dma_channel_equal(&left->dma_channels[index],
                               &right->dma_channels[index])) {
            return false;
        }
    }
    if (left->input_generation != right->input_generation ||
        left->input_event_count != right->input_event_count ||
        left->input_event_cursor != right->input_event_cursor) {
        return false;
    }
    for (index = 0u; index < left->input_event_count; ++index) {
        if (!input_event_equal(&left->input_events[index],
                                        &right->input_events[index])) {
            return false;
        }
    }
    return true;
}

static gbl_bus_result write_timer_word(gbl_machine *machine,
                                       uint8_t timer_index, uint16_t reload,
                                       uint8_t control)
{
    uint32_t address = UINT32_C(0x04000100) +
                       ((uint32_t)timer_index * UINT32_C(4));
    uint32_t value = ((uint32_t)control << 16u) | reload;

    return gbl_bus_write(machine, address, 4u, GBL_BUS_CLASS_NONSEQUENTIAL,
                         value);
}

static bool run_power(gbl_machine *machine, uint64_t cycle_budget,
                      gbl_run_result *result)
{
    const gbl_run_options options = {
        .cycle_budget = cycle_budget,
        .unit_limit = 0u,
        .category_mask = 0u,
        .trace_buffer = NULL
    };

    return machine != NULL && result != NULL &&
           gbl_cpu_run(machine, &options, result) == GBL_RUN_STATUS_OK;
}

static bool run_power_cycles_add_up(const gbl_run_result *result)
{
    uint64_t accounted;

    if (result == NULL ||
        result->bus_cycles > UINT64_MAX - result->internal_cycles) {
        return false;
    }
    accounted = result->bus_cycles + result->internal_cycles;
    if (accounted > UINT64_MAX - result->wait_cycles) {
        return false;
    }
    return result->cycles == accounted + result->wait_cycles;
}

static int run_event_order(void)
{
    gbl_machine *first = new_empty_machine();
    gbl_machine *second = new_empty_machine();
    const gbl_event *initial_ppu;
    const gbl_event *first_ppu;
    const gbl_event *first_timer0;
    const gbl_event *first_timer1;
    size_t index;
    gbl_bus_result write_result;
    bool valid = first != NULL && second != NULL;

    initial_ppu = find_machine_event(
        first, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY, 0u);
    CHECK(first != NULL && first->event_count == 1u);
    CHECK(initial_ppu != NULL && initial_ppu->cycle == 0u &&
          initial_ppu->sequence == 0u);

    if (valid) {
        write_result = write_timer_word(first, 0u, UINT16_C(0xFFFE),
                                        UINT8_C(0xC0));
        valid = valid && write_result.status == GBL_BUS_STATUS_OK;
        write_result = write_timer_word(first, 1u, UINT16_C(0xFFFF),
                                        UINT8_C(0xC0));
        valid = valid && write_result.status == GBL_BUS_STATUS_OK;
        write_result = write_timer_word(second, 0u, UINT16_C(0xFFFE),
                                        UINT8_C(0xC0));
        valid = valid && write_result.status == GBL_BUS_STATUS_OK;
        write_result = write_timer_word(second, 1u, UINT16_C(0xFFFF),
                                        UINT8_C(0xC0));
        valid = valid && write_result.status == GBL_BUS_STATUS_OK;
    }
    CHECK(valid);
    first_ppu = find_machine_event(
        first, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY, 0u);
    first_timer0 = find_machine_event(
        first, (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW, 0u);
    first_timer1 = find_machine_event(
        first, (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW, 1u);
    CHECK(first->event_count == 3u);
    CHECK(count_machine_events(first,
                               (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY) == 1u);
    CHECK(count_machine_events(first,
                               (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW) == 2u);
    CHECK(first_ppu != NULL);
    CHECK(first_timer0 != NULL && first_timer0->cycle == UINT64_C(3) &&
          first_timer0->priority == 0u);
    CHECK(first_timer1 != NULL && first_timer1->cycle == UINT64_C(3) &&
          first_timer1->priority == 1u);
    if (first_timer0 != NULL && first_timer1 != NULL) {
        CHECK(first_timer0->sequence < first_timer1->sequence);
    }
    CHECK(gbl_machine_advance_to(first, UINT64_C(3)) == GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_advance_to(second, UINT64_C(3)) == GBL_TIME_STATUS_OK);
    CHECK(first->interrupt_flags == UINT16_C(0x0018));
    CHECK(first->interrupt_flags == second->interrupt_flags);
    CHECK(first->master_cycles == second->master_cycles);
    CHECK(first->event_count == 3u);
    CHECK(first->event_count == second->event_count);
    CHECK(first->next_event_sequence == second->next_event_sequence);
    for (index = 0u; index < first->event_count; ++index) {
        CHECK(event_equal(&first->events[index], &second->events[index]));
    }
    free_machine(first);
    free_machine(second);
    if (CHECK_DONE() == 0) {
        puts("time.events.order: deterministic equal-cycle priority order ok");
        return 0;
    }
    return 1;
}

static int run_event_boundary(void)
{
    gbl_machine *machine = new_empty_machine();
    gbl_machine_time_preview preview = { 0 };
    gbl_bus_result write_result;
    gbl_bus_result read_result;
    bool valid = machine != NULL;

    if (valid) {
        write_result = write_timer_word(machine, 0u, UINT16_C(0xFFFE),
                                        UINT8_C(0xC0));
        valid = write_result.status == GBL_BUS_STATUS_OK;
    }
    CHECK(valid);
    CHECK(machine->master_cycles == UINT64_C(1));
    CHECK(machine->event_count == 2u);
    CHECK(find_machine_event(machine,
                             (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY, 0u) !=
          NULL);
    CHECK(find_machine_event(machine,
                             (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW, 0u) !=
          NULL);
    CHECK(gbl_machine_advance_to(machine, UINT64_C(2)) ==
          GBL_TIME_STATUS_OK);
    CHECK(machine->interrupt_flags == 0u);
    CHECK(gbl_machine_prepare_time(machine, UINT64_C(3), &preview) ==
          GBL_TIME_STATUS_OK);
    CHECK(machine->master_cycles == UINT64_C(2));
    CHECK(machine->interrupt_flags == 0u);
    CHECK(preview.interrupt_flags == TIMER0_IF_BIT);
    read_result = gbl_bus_read(machine, TIMER0_IF_ADDRESS, 2u,
                               GBL_BUS_CLASS_NONSEQUENTIAL);
    CHECK(read_result.status == GBL_BUS_STATUS_OK);
    CHECK((read_result.value & TIMER0_IF_BIT) != 0u);
    CHECK(machine->master_cycles == UINT64_C(3));
    CHECK(gbl_machine_advance_to(machine, UINT64_C(4)) ==
          GBL_TIME_STATUS_OK);
    CHECK((machine->interrupt_flags & TIMER0_IF_BIT) != 0u);

    free_machine(machine);
    machine = new_empty_machine();
    CHECK(machine != NULL);
    write_result = write_timer_word(machine, 0u, UINT16_C(0xFFFF),
                                    UINT8_C(0xC0));
    CHECK(write_result.status == GBL_BUS_STATUS_OK);
    CHECK(machine->event_count == 2u);
    {
        gbl_event *stale_timer = find_machine_event(
            machine, (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW, 0u);

        CHECK(stale_timer != NULL);
        if (stale_timer != NULL) {
            stale_timer->generation = 0u;
        }
    }
    CHECK(gbl_machine_advance_to(machine, UINT64_C(2)) ==
          GBL_TIME_STATUS_OK);
    CHECK(machine->interrupt_flags == 0u);
    CHECK(machine->event_count == 1u);
    CHECK(find_machine_event(machine,
                             (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY, 0u) !=
          NULL);
    CHECK(find_machine_event(machine,
                             (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW, 0u) ==
          NULL);
    gbl_machine_reset(machine);
    CHECK(machine->master_cycles == 0u);
    CHECK(machine->interrupt_flags == 0u);
    CHECK(machine->event_count == 1u);
    CHECK(machine->next_event_sequence == 1u);
    {
        const gbl_event *reset_ppu = find_machine_event(
            machine, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY, 0u);

        CHECK(reset_ppu != NULL && reset_ppu->cycle == 0u &&
              reset_ppu->sequence == 0u);
    }
    CHECK(!machine->timers[0].enabled);
    CHECK(machine->timers[0].generation == 0u);
    free_machine(machine);
    if (CHECK_DONE() == 0) {
        puts("time.events.boundary: before/at/after, stale event, and reset ok");
        return 0;
    }
    return 1;
}

static int run_event_refusal(void)
{
    gbl_machine *machine = new_empty_machine();
    gbl_machine_time_preview preview = { 0 };
    gbl_machine_time_preview sentinel = { 0 };
    time_snapshot snapshot;
    gbl_bus_result result;
    uint8_t index;

    CHECK(machine != NULL);
    result = write_timer_word(machine, 0u, UINT16_C(0xFFFF),
                              UINT8_C(0xC0));
    CHECK(result.status == GBL_BUS_STATUS_OK);
    sentinel.master_cycles = UINT64_C(17);
    sentinel.next_event_sequence = UINT64_C(23);
    sentinel.event_count = 2u;
    sentinel.events[0].cycle = UINT64_C(99);
    sentinel.timers[0].reload = UINT16_C(0x1234);
    preview = sentinel;
    CHECK(gbl_machine_prepare_time(machine, UINT64_C(6000), &preview) ==
          GBL_TIME_STATUS_EVENT_DISPATCH_LIMIT);
    CHECK(preview_equal(&preview, &sentinel));
    take_time_snapshot(machine, &snapshot);
    {
        gbl_time_operation oversized[GBL_TIME_OPERATION_MAX + 1u];
        size_t operation_index;

        for (operation_index = 0u;
             operation_index < GBL_TIME_OPERATION_MAX + 1u;
             ++operation_index) {
            oversized[operation_index] = (gbl_time_operation){
                .kind = GBL_TIME_OPERATION_INTERNAL,
                .cycles = 0u
            };
        }
        preview = sentinel;
        CHECK(gbl_machine_prepare_operations(
                  machine, oversized, GBL_TIME_OPERATION_MAX + 1u,
                  &preview) == GBL_TIME_STATUS_INVALID_ARGUMENT);
        CHECK(preview_equal(&preview, &sentinel));
        CHECK(time_matches_snapshot(machine, &snapshot));
    }
    {
        const gbl_time_operation operations[2] = {
            { .kind = GBL_TIME_OPERATION_INTERNAL,
              .cycles = (uint64_t)GBL_MACHINE_MAX_EVENT_DISPATCH },
            { .kind = GBL_TIME_OPERATION_INTERNAL, .cycles = UINT64_C(1) }
        };

        CHECK(gbl_machine_prepare_operations(machine, operations, 2u,
                                            &preview) ==
              GBL_TIME_STATUS_EVENT_DISPATCH_LIMIT);
        CHECK(preview_equal(&preview, &sentinel));
        CHECK(time_matches_snapshot(machine, &snapshot));
    }
    CHECK(gbl_machine_advance_to(machine, UINT64_C(6000)) ==
          GBL_TIME_STATUS_EVENT_DISPATCH_LIMIT);
    CHECK(time_matches_snapshot(machine, &snapshot));
    CHECK(gbl_machine_advance_to(machine, UINT64_C(0)) ==
          GBL_TIME_STATUS_BACKWARD);
    CHECK(time_matches_snapshot(machine, &snapshot));
    free_machine(machine);

    machine = new_empty_machine();
    CHECK(machine != NULL);
    machine->next_event_sequence = UINT64_MAX;
    take_time_snapshot(machine, &snapshot);
    result = write_timer_word(machine, 0u, UINT16_C(0xFFFF),
                              UINT8_C(0xC0));
    CHECK(result.status == GBL_BUS_STATUS_TIME_REFUSAL);
    CHECK(time_matches_snapshot(machine, &snapshot));
    free_machine(machine);

    machine = new_empty_machine();
    CHECK(machine != NULL);
    machine->timers[0].generation = UINT64_MAX;
    take_time_snapshot(machine, &snapshot);
    result = write_timer_word(machine, 0u, UINT16_C(0xFFFF),
                              UINT8_C(0xC0));
    CHECK(result.status == GBL_BUS_STATUS_TIME_REFUSAL);
    CHECK(time_matches_snapshot(machine, &snapshot));
    free_machine(machine);

    machine = new_empty_machine();
    CHECK(machine != NULL);
    machine->event_count = GBL_EVENT_CAPACITY;
    machine->next_event_sequence = GBL_EVENT_CAPACITY;
    for (index = 0u; index < GBL_EVENT_CAPACITY; ++index) {
        machine->events[index] = (gbl_event){
            .cycle = UINT64_MAX,
            .sequence = index,
            .generation = 0u,
            .priority = 1u,
            .kind = (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW,
            .timer_index = 1u,
            .dma_channel = 0u,
            .live = true,
            .input_index = 0u
        };
    }
    take_time_snapshot(machine, &snapshot);
    result = write_timer_word(machine, 0u, UINT16_C(0xFFFF),
                              UINT8_C(0xC0));
    CHECK(result.status == GBL_BUS_STATUS_TIME_REFUSAL);
    CHECK(time_matches_snapshot(machine, &snapshot));
    free_machine(machine);

    /* Refused mid-span advances from a nonzero cycle leave both the live
     * machine and the caller's output preview unchanged. */
    {
        gbl_machine *refused = new_empty_machine();
        gbl_machine *fresh = new_empty_machine();
        time_snapshot refused_snapshot;
        time_snapshot before;

        CHECK(refused != NULL && fresh != NULL);
        if (refused != NULL && fresh != NULL) {
            const gbl_time_operation mid_span[2] = {
                { .kind = GBL_TIME_OPERATION_INTERNAL,
                  .cycles = UINT64_C(5) },
                { .kind = GBL_TIME_OPERATION_INTERNAL,
                  .cycles = (uint64_t)GBL_MACHINE_MAX_EVENT_DISPATCH +
                            UINT64_C(10) }
            };

            CHECK(write_timer_word(refused, 0u, UINT16_C(0xFFFF),
                                   UINT8_C(0xC0)).status ==
                  GBL_BUS_STATUS_OK);
            CHECK(write_timer_word(fresh, 0u, UINT16_C(0xFFFF),
                                   UINT8_C(0xC0)).status ==
                  GBL_BUS_STATUS_OK);

            /* Refused-then-valid equals fresh-valid. */
            take_time_snapshot(refused, &before);
            CHECK(gbl_machine_advance_to(refused, UINT64_C(6000)) ==
                  GBL_TIME_STATUS_EVENT_DISPATCH_LIMIT);
            CHECK(time_matches_snapshot(refused, &before));
            CHECK(gbl_machine_advance_to(refused, UINT64_C(12)) ==
                  GBL_TIME_STATUS_OK);
            CHECK(gbl_machine_advance_to(fresh, UINT64_C(12)) ==
                  GBL_TIME_STATUS_OK);
            take_time_snapshot(refused, &refused_snapshot);
            CHECK(time_matches_snapshot(fresh, &refused_snapshot));
            CHECK(refused->master_cycles == UINT64_C(12));

            /* Backward after progress. */
            take_time_snapshot(refused, &before);
            preview = sentinel;
            CHECK(gbl_machine_prepare_time(refused, UINT64_C(11),
                                           &preview) ==
                  GBL_TIME_STATUS_BACKWARD);
            CHECK(preview_equal(&preview, &sentinel));
            CHECK(time_matches_snapshot(refused, &before));

            /* Mid-span dispatch limit from a nonzero start. */
            preview = sentinel;
            CHECK(gbl_machine_prepare_time(refused, UINT64_C(6012),
                                           &preview) ==
                  GBL_TIME_STATUS_EVENT_DISPATCH_LIMIT);
            CHECK(preview_equal(&preview, &sentinel));
            CHECK(time_matches_snapshot(refused, &before));

            /* Partial progress, then refusal, in prepare_operations. */
            preview = sentinel;
            CHECK(gbl_machine_prepare_operations(refused, mid_span, 2u,
                                                &preview) ==
                  GBL_TIME_STATUS_EVENT_DISPATCH_LIMIT);
            CHECK(preview_equal(&preview, &sentinel));
            CHECK(time_matches_snapshot(refused, &before));
        }
        free_machine(refused);
        free_machine(fresh);
    }

    if (CHECK_DONE() == 0) {
        puts("time.events.refusal: named limits and refused mid-span advances "
             "preserve live machine and caller output state");
        return 0;
    }
    return 1;
}

static uint16_t timer_counter_from_preview(
    const gbl_machine_time_preview *preview, uint8_t timer_index)
{
    uint32_t address = UINT32_C(0x04000100) +
                       ((uint32_t)timer_index * UINT32_C(4));
    uint16_t low = gbl_timer_read(preview, address);
    uint16_t high = gbl_timer_read(preview, address + 1u);

    return (uint16_t)(low | (uint16_t)(high << 8u));
}

#define TIMER_CHECK(name, condition)                                        \
    do {                                                                    \
        if (!(condition)) {                                                 \
            fprintf(stderr, "timer.devices[%s]: failed: %s\n", name,     \
                    #condition);                                           \
            gbl_check_failures++;                                           \
        }                                                                   \
    } while (0)

static bool current_timer_counter(gbl_machine *machine, uint8_t timer_index,
                                 uint16_t *counter)
{
    gbl_machine_time_preview preview = { 0 };

    if (machine == NULL || counter == NULL || timer_index >= GBL_TIMER_COUNT ||
        gbl_machine_prepare_time(machine, machine->master_cycles, &preview) !=
            GBL_TIME_STATUS_OK) {
        return false;
    }
    *counter = timer_counter_from_preview(&preview, timer_index);
    return true;
}

static bool time_snapshot_equal(const time_snapshot *left,
                                const time_snapshot *right)
{
    size_t index;

    if (left->master_cycles != right->master_cycles ||
        left->next_event_sequence != right->next_event_sequence ||
        left->interrupt_flags != right->interrupt_flags ||
        left->interrupt_enable != right->interrupt_enable ||
        left->interrupt_master_enable != right->interrupt_master_enable ||
        left->pressed_keys != right->pressed_keys ||
        left->key_control != right->key_control ||
        left->key_condition != right->key_condition ||
        left->key_irq_condition != right->key_irq_condition ||
        left->open_bus != right->open_bus ||
        left->event_count != right->event_count ||
        left->input_generation != right->input_generation ||
        left->input_event_count != right->input_event_count ||
        left->input_event_cursor != right->input_event_cursor) {
        return false;
    }
    for (index = 0u; index < GBL_EVENT_CAPACITY; ++index) {
        if (!event_equal(&left->events[index], &right->events[index])) {
            return false;
        }
    }
    for (index = 0u; index < GBL_TIMER_COUNT; ++index) {
        if (!timer_equal(&left->timers[index], &right->timers[index])) {
            return false;
        }
    }
    for (index = 0u; index < left->input_event_count; ++index) {
        if (!input_event_equal(&left->input_events[index],
                                        &right->input_events[index])) {
            return false;
        }
    }
    return true;
}

static int run_timer_model_boundary(void)
{
    gbl_machine *machine = new_empty_machine();
    gbl_machine_time_preview preview = { 0 };
    gbl_bus_result write_result;
    gbl_bus_result read_result;

    CHECK(machine != NULL);
    write_result = write_timer_word(machine, 0u, UINT16_C(0xFFF0),
                                    UINT8_C(0xC1));
    CHECK(write_result.status == GBL_BUS_STATUS_OK);
    CHECK(gbl_machine_prepare_time(machine, UINT64_C(64), &preview) ==
          GBL_TIME_STATUS_OK);
    CHECK(timer_counter_from_preview(&preview, 0u) == UINT16_C(0xFFF0));
    CHECK(gbl_machine_prepare_time(machine, UINT64_C(65), &preview) ==
          GBL_TIME_STATUS_OK);
    CHECK(timer_counter_from_preview(&preview, 0u) == UINT16_C(0xFFF1));
    CHECK(machine->master_cycles == UINT64_C(1));
    CHECK(gbl_machine_advance_to(machine, UINT64_C(32)) ==
          GBL_TIME_STATUS_OK);
    read_result = gbl_bus_write(machine, UINT32_C(0x04000102), 1u,
                                GBL_BUS_CLASS_NONSEQUENTIAL,
                                UINT32_C(0xC1));
    CHECK(read_result.status == GBL_BUS_STATUS_OK);
    CHECK(machine->master_cycles == UINT64_C(33));
    CHECK(gbl_machine_prepare_time(machine, UINT64_C(96), &preview) ==
          GBL_TIME_STATUS_OK);
    CHECK(timer_counter_from_preview(&preview, 0u) == UINT16_C(0xFFF1));
    CHECK(gbl_machine_prepare_time(machine, UINT64_C(97), &preview) ==
          GBL_TIME_STATUS_OK);
    CHECK(timer_counter_from_preview(&preview, 0u) == UINT16_C(0xFFF1));
    free_machine(machine);

    machine = new_empty_machine();
    CHECK(machine != NULL);
    write_result = write_timer_word(machine, 0u, UINT16_C(0xFFFE),
                                    UINT8_C(0xC0));
    CHECK(write_result.status == GBL_BUS_STATUS_OK);
    write_result = gbl_bus_write(machine, UINT32_C(0x04000100), 2u,
                                 GBL_BUS_CLASS_NONSEQUENTIAL,
                                 UINT32_C(0xFFF0));
    CHECK(write_result.status == GBL_BUS_STATUS_OK);
    read_result = gbl_bus_read(machine, UINT32_C(0x04000100), 2u,
                               GBL_BUS_CLASS_NONSEQUENTIAL);
    CHECK(read_result.status == GBL_BUS_STATUS_OK);
    CHECK((uint16_t)read_result.value == UINT16_C(0xFFF0));
    free_machine(machine);
    if (CHECK_DONE() == 0) {
        puts("timer0.model.boundary: start phase, same-control, reload policy ok");
        return 0;
    }
    return 1;
}

static int run_timer_devices(void)
{
    static const uint16_t reloads[] = {
        UINT16_C(0x0000), UINT16_C(0x0001), UINT16_C(0xFFFE),
        UINT16_C(0xFFFF)
    };
    static const uint16_t divisors[] = { 1u, 64u, 256u, 1024u };
    gbl_machine *machine;
    gbl_bus_result result;
    size_t timer_index;
    size_t reload_index;
    size_t divisor_index;

    /* Exercise every reload/divisor pair through each timer's real register
     * decode and the shared machine event queue. */
    for (timer_index = 0u; timer_index < GBL_TIMER_COUNT; ++timer_index) {
        for (reload_index = 0u;
             reload_index < sizeof(reloads) / sizeof(reloads[0]);
             ++reload_index) {
            for (divisor_index = 0u;
                 divisor_index < sizeof(divisors) / sizeof(divisors[0]);
                 ++divisor_index) {
                const uint8_t control = (uint8_t)(UINT8_C(0x80) |
                                                   (uint8_t)divisor_index);
                const uint64_t interval =
                    (UINT64_C(0x10000) - reloads[reload_index]) *
                    divisors[divisor_index];
                const uint64_t deadline = UINT64_C(1) + interval;
                uint16_t counter = 0u;

                machine = new_empty_machine();
                TIMER_CHECK("all-reload-divisor-setup", machine != NULL);
                if (machine == NULL) {
                    continue;
                }
                result = write_timer_word(machine, (uint8_t)timer_index,
                                          reloads[reload_index], control);
                TIMER_CHECK("all-reload-divisor-write",
                            result.status == GBL_BUS_STATUS_OK);
                TIMER_CHECK("one-next-overflow-event",
                            timer_queue_matches(machine, 1u) &&
                                timer_event_matches(machine,
                                    (uint8_t)timer_index, deadline));
                TIMER_CHECK("pre-overflow-boundary",
                            advance_through_bounded_event_chunks(
                                machine, deadline - 1u) &&
                                current_timer_counter(machine,
                                    (uint8_t)timer_index, &counter) &&
                                counter == UINT16_MAX);
                TIMER_CHECK("overflow-reloads-counter",
                            advance_through_bounded_event_chunks(
                                machine, deadline) &&
                                current_timer_counter(machine,
                                    (uint8_t)timer_index, &counter) &&
                                counter == reloads[reload_index]);
                TIMER_CHECK("next-overflow-is-strictly-later",
                            timer_queue_matches(machine, 1u) &&
                                timer_event_matches(machine,
                                    (uint8_t)timer_index,
                                    deadline + interval));
                free_machine(machine);
            }
        }
    }

    machine = new_empty_machine();
    TIMER_CHECK("live-policy-setup", machine != NULL);
    if (machine != NULL) {
        uint64_t generation;
        uint16_t counter = 0u;

        result = write_timer_word(machine, 0u, UINT16_MAX, UINT8_C(0x81));
        TIMER_CHECK("prescaler-start", result.status == GBL_BUS_STATUS_OK);
        generation = machine->timers[0].generation;
        TIMER_CHECK("same-control-write", gbl_machine_advance_to(
                        machine, UINT64_C(20)) == GBL_TIME_STATUS_OK &&
                        gbl_bus_write(machine, UINT32_C(0x04000102), 1u,
                                      GBL_BUS_CLASS_NONSEQUENTIAL,
                                      UINT32_C(0x81)).status ==
                            GBL_BUS_STATUS_OK &&
                        machine->timers[0].generation == generation &&
                        timer_queue_matches(machine, 1u) &&
                        timer_event_matches(machine, 0u, UINT64_C(65)));
        TIMER_CHECK("live-reload-only-next-overflow",
                    gbl_bus_write(machine, UINT32_C(0x04000100), 2u,
                                  GBL_BUS_CLASS_NONSEQUENTIAL,
                                  UINT32_C(0xFF00)).status ==
                            GBL_BUS_STATUS_OK &&
                        timer_queue_matches(machine, 1u) &&
                        timer_event_matches(machine, 0u, UINT64_C(65)) &&
                        gbl_machine_advance_to(machine, UINT64_C(65)) ==
                            GBL_TIME_STATUS_OK &&
                        current_timer_counter(machine, 0u, &counter) &&
                        counter == UINT16_C(0xFF00));
        free_machine(machine);
    }

    machine = new_empty_machine();
    TIMER_CHECK("disable-policy-setup", machine != NULL);
    if (machine != NULL) {
        uint16_t counter = 0u;

        result = write_timer_word(machine, 0u, UINT16_C(0xFFFC),
                                  UINT8_C(0x80));
        TIMER_CHECK("disable-policy-start", result.status ==
                        GBL_BUS_STATUS_OK);
        TIMER_CHECK("disable-retains-synchronized-count",
                    gbl_machine_advance_to(machine, UINT64_C(3)) ==
                            GBL_TIME_STATUS_OK &&
                        gbl_bus_write(machine, UINT32_C(0x04000102), 1u,
                                      GBL_BUS_CLASS_NONSEQUENTIAL, 0u).status ==
                            GBL_BUS_STATUS_OK &&
                        current_timer_counter(machine, 0u, &counter) &&
                        counter == UINT16_MAX &&
                        machine->event_count == 1u &&
                        count_machine_events(machine,
                            (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW) == 0u &&
                        has_current_ppu_boundary(machine));
        TIMER_CHECK("disabled-reload-does-not-replace-count",
                    gbl_bus_write(machine, UINT32_C(0x04000100), 2u,
                                  GBL_BUS_CLASS_NONSEQUENTIAL,
                                  UINT32_C(0xF000)).status ==
                            GBL_BUS_STATUS_OK &&
                        current_timer_counter(machine, 0u, &counter) &&
                        counter == UINT16_MAX);
        TIMER_CHECK("reenable-loads-latest-reload",
                    gbl_bus_write(machine, UINT32_C(0x04000102), 1u,
                                  GBL_BUS_CLASS_NONSEQUENTIAL,
                                  UINT32_C(0x80)).status ==
                            GBL_BUS_STATUS_OK &&
                        current_timer_counter(machine, 0u, &counter) &&
                        counter == UINT16_C(0xF000));
        free_machine(machine);
    }

    machine = new_empty_machine();
    TIMER_CHECK("control-mask-setup", machine != NULL);
    if (machine != NULL) {
        uint64_t deadline;

        result = write_timer_word(machine, 0u, UINT16_MAX, UINT8_C(0xFF));
        {
            const gbl_event *timer_event = find_machine_event(
                machine, (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW, 0u);
            deadline = timer_event != NULL ? timer_event->cycle : 0u;
        }
        TIMER_CHECK("timer0-cascade-and-reserved-bits-ignored",
                    result.status == GBL_BUS_STATUS_OK &&
                        !machine->timers[0].cascade &&
                        timer_queue_matches(machine, 1u) &&
                        deadline == UINT64_C(1025));
        result = gbl_bus_read(machine, UINT32_C(0x04000102), 1u,
                              GBL_BUS_CLASS_NONSEQUENTIAL);
        TIMER_CHECK("control-read-reserved-bits-zero",
                    result.status == GBL_BUS_STATUS_OK &&
                        (uint8_t)result.value == UINT8_C(0xC3));
        {
            const uint64_t generation = machine->timers[0].generation;
            size_t repeat;

            for (repeat = 0u; repeat < 20u; ++repeat) {
                result = gbl_bus_write(machine, UINT32_C(0x04000102), 1u,
                                       GBL_BUS_CLASS_NONSEQUENTIAL,
                                       UINT32_C(0xFF));
                if (result.status != GBL_BUS_STATUS_OK) {
                    break;
                }
            }
            TIMER_CHECK("same-control-writes-stay-bounded",
                        repeat == 20u && timer_queue_matches(machine, 1u) &&
                            machine->timers[0].generation == generation &&
                            timer_event_matches(machine, 0u, deadline));
        }
        free_machine(machine);
    }

    machine = new_empty_machine();
    TIMER_CHECK("enabled-divider-change-setup", machine != NULL);
    if (machine != NULL) {
        result = write_timer_word(machine, 2u, UINT16_C(0xFFFE),
                                  UINT8_C(0x81));
        TIMER_CHECK("enabled-divider-change-start",
                    result.status == GBL_BUS_STATUS_OK);
        TIMER_CHECK("enabled-divider-change-restarts-phase",
                    gbl_machine_advance_to(machine, UINT64_C(10)) ==
                            GBL_TIME_STATUS_OK &&
                        gbl_bus_write(machine, UINT32_C(0x0400010A), 1u,
                                      GBL_BUS_CLASS_NONSEQUENTIAL,
                                      UINT32_C(0x80)).status ==
                            GBL_BUS_STATUS_OK &&
                        timer_queue_matches(machine, 1u) &&
                        timer_event_matches(machine, 2u, UINT64_C(13)) &&
                        machine->timers[2].phase == 0u);
        free_machine(machine);
    }

    machine = new_empty_machine();
    TIMER_CHECK("cascade-policy-setup", machine != NULL);
    if (machine != NULL) {
        const gbl_cpu_state cpu_before = machine->cpu;
        const gbl_event *timer_event;
        bool cascade_advance_ok;

        TIMER_CHECK("cascade-timer3", write_timer_word(
                        machine, 3u, UINT16_MAX, UINT8_C(0xC4)).status ==
                        GBL_BUS_STATUS_OK);
        TIMER_CHECK("cascade-timer2", write_timer_word(
                        machine, 2u, UINT16_MAX, UINT8_C(0xC4)).status ==
                        GBL_BUS_STATUS_OK);
        TIMER_CHECK("cascade-timer1-irq-disabled", write_timer_word(
                        machine, 1u, UINT16_MAX, UINT8_C(0x84)).status ==
                        GBL_BUS_STATUS_OK);
        TIMER_CHECK("cascade-source", write_timer_word(
                        machine, 0u, UINT16_C(0xFFFE), UINT8_C(0xC0)).status ==
                        GBL_BUS_STATUS_OK);
        timer_event = find_machine_event(
            machine, (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW, 0u);
        TIMER_CHECK("cascade-keeps-live-ppu-and-independent-timer",
                    timer_queue_matches(machine, 1u));
        TIMER_CHECK("cascade-timer-start-deadline",
                    timer_event_matches(machine, 0u,
                        machine->master_cycles + UINT64_C(2)));
        TIMER_CHECK("cascade-start-sequence-follows-queue",
                    timer_event != NULL &&
                        machine->next_event_sequence ==
                            timer_event->sequence + UINT64_C(1));
        cascade_advance_ok =
            gbl_machine_advance_to(machine, UINT64_C(6)) ==
            GBL_TIME_STATUS_OK;
        timer_event = find_machine_event(
            machine, (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW, 0u);
        TIMER_CHECK("four-timer-cascade-advance", cascade_advance_ok);
        TIMER_CHECK("four-timer-cascade-flags-and-counts",
                    machine->interrupt_flags == UINT16_C(0x0068) &&
                        machine->timers[1].counter == UINT16_MAX &&
                        machine->timers[2].counter == UINT16_MAX &&
                        machine->timers[3].counter == UINT16_MAX);
        TIMER_CHECK("four-timer-cascade-keeps-ppu-and-next-overflow",
                    timer_queue_matches(machine, 1u) &&
                        timer_event_matches(machine, 0u, UINT64_C(8)));
        TIMER_CHECK("four-timer-cascade-sequence-follows-queue",
                    timer_event != NULL &&
                        machine->next_event_sequence ==
                            timer_event->sequence + UINT64_C(1));
        TIMER_CHECK("device-request-does-not-enter-cpu",
                    machine->cpu.cpsr == cpu_before.cpsr &&
                        machine->cpu.execution_address ==
                            cpu_before.execution_address &&
                        machine->cpu.retired_instructions ==
                            cpu_before.retired_instructions &&
                        machine->cpu.last_exception.kind ==
                            GBL_EXCEPTION_NONE && !machine->cpu.stopped);
        free_machine(machine);
    }

    machine = new_empty_machine();
    TIMER_CHECK("simultaneous-independent-cascade-setup",
                machine != NULL);
    if (machine != NULL) {
        TIMER_CHECK("simultaneous-timer1-cascade", write_timer_word(
                        machine, 1u, UINT16_MAX, UINT8_C(0xC4)).status ==
                        GBL_BUS_STATUS_OK);
        TIMER_CHECK("simultaneous-timer3-cascade", write_timer_word(
                        machine, 3u, UINT16_MAX, UINT8_C(0xC4)).status ==
                        GBL_BUS_STATUS_OK);
        TIMER_CHECK("simultaneous-timer0-independent", write_timer_word(
                        machine, 0u, UINT16_C(0xFFFE), UINT8_C(0xC0)).status ==
                        GBL_BUS_STATUS_OK);
        TIMER_CHECK("simultaneous-timer2-independent", write_timer_word(
                        machine, 2u, UINT16_MAX, UINT8_C(0xC0)).status ==
                        GBL_BUS_STATUS_OK);
        TIMER_CHECK("simultaneous-events-sorted-before-dispatch",
                    timer_queue_matches(machine, 2u) &&
                        machine->events[0].timer_index == 0u &&
                        machine->events[1].timer_index == 2u &&
                        machine->events[0].cycle == UINT64_C(5) &&
                        machine->events[1].cycle == UINT64_C(5));
        TIMER_CHECK("simultaneous-independent-and-cascade-policy",
                    gbl_machine_advance_to(machine, UINT64_C(5)) ==
                            GBL_TIME_STATUS_OK &&
                        machine->interrupt_flags == UINT16_C(0x0078) &&
                        timer_queue_matches(machine, 2u) &&
                        machine->next_event_sequence == 6u &&
                        machine->events[0].timer_index == 2u &&
                        machine->events[1].timer_index == 0u);
        free_machine(machine);
    }

    machine = new_empty_machine();
    TIMER_CHECK("tie-policy-setup", machine != NULL);
    if (machine != NULL) {
        const gbl_cpu_state cpu_before = machine->cpu;

        result = write_timer_word(machine, 0u, UINT16_MAX, UINT8_C(0xC0));
        TIMER_CHECK("tie-policy-start", result.status == GBL_BUS_STATUS_OK);
        result = gbl_bus_write(machine, TIMER0_IF_ADDRESS, 2u,
                               GBL_BUS_CLASS_NONSEQUENTIAL,
                               TIMER0_IF_BIT);
        TIMER_CHECK("if-clear-follows-tied-overflow",
                    result.status == GBL_BUS_STATUS_OK &&
                        machine->master_cycles == UINT64_C(2) &&
                        machine->interrupt_flags == 0u);
        TIMER_CHECK("masked-cpu-keeps-device-request-separate",
                    machine->cpu.cpsr == cpu_before.cpsr &&
                        machine->cpu.execution_address ==
                            cpu_before.execution_address &&
                        machine->cpu.last_exception.kind ==
                            GBL_EXCEPTION_NONE && !machine->cpu.stopped);
        free_machine(machine);
    }

    machine = new_empty_machine();
    TIMER_CHECK("crossing-policy-setup", machine != NULL);
    if (machine != NULL) {
        result = gbl_bus_write(machine, UINT32_C(0x04000103), 4u,
                               GBL_BUS_CLASS_NONSEQUENTIAL,
                               UINT32_C(0xC0FFFE00));
        TIMER_CHECK("cross-timer-boundary-lanes",
                    result.status == GBL_BUS_STATUS_OK &&
                        machine->timers[1].reload == UINT16_C(0xFFFE) &&
                        machine->timers[1].enabled &&
                        machine->timers[1].irq_enabled &&
                        timer_queue_matches(machine, 1u) &&
                        timer_event_matches(machine, 1u, UINT64_C(3)));
        free_machine(machine);
    }

    {
        gbl_machine *first = new_empty_machine();
        gbl_machine *second = new_empty_machine();
        time_snapshot first_snapshot;
        time_snapshot second_snapshot;

        TIMER_CHECK("interleaved-policy-setup",
                    first != NULL && second != NULL);
        if (first != NULL && second != NULL) {
            TIMER_CHECK("interleaved-first-start", write_timer_word(
                            first, 0u, UINT16_C(0xFFFE), UINT8_C(0xC0)).status ==
                            GBL_BUS_STATUS_OK);
            TIMER_CHECK("interleaved-second-start", write_timer_word(
                            second, 0u, UINT16_C(0xFFFE), UINT8_C(0xC0)).status ==
                            GBL_BUS_STATUS_OK);
            TIMER_CHECK("interleaved-advance-a",
                        gbl_machine_advance_to(first, UINT64_C(3)) ==
                            GBL_TIME_STATUS_OK);
            TIMER_CHECK("interleaved-advance-b",
                        gbl_machine_advance_to(second, UINT64_C(2)) ==
                            GBL_TIME_STATUS_OK);
            TIMER_CHECK("interleaved-advance-a-again",
                        gbl_machine_advance_to(first, UINT64_C(8)) ==
                            GBL_TIME_STATUS_OK);
            TIMER_CHECK("interleaved-advance-b-again",
                        gbl_machine_advance_to(second, UINT64_C(8)) ==
                            GBL_TIME_STATUS_OK);
            take_time_snapshot(first, &first_snapshot);
            take_time_snapshot(second, &second_snapshot);
            TIMER_CHECK("interleaved-machines-match-isolated-state",
                        time_snapshot_equal(&first_snapshot,
                                            &second_snapshot));
        }
        free_machine(first);
        free_machine(second);
    }

    if (CHECK_DONE() == 0) {
        puts("timer.devices: four-timer event, cascade, IF and lane policies ok");
        return 0;
    }
    return 1;
}

/* A time preview carries no timeline of its own: the scheduler and commit read
 * the machine's events. These cases fail if the two are ever allowed to part. */
static void check_preview_input_authority(void)
{
    const gbl_input_event events[] = {
        { UINT64_C(1), UINT16_C(0x0001) },
        { UINT64_C(4), UINT16_C(0x0002) },
        { UINT64_C(9), UINT16_C(0x0004) }
    };
    const gbl_input_event replacement[] = {
        { UINT64_C(6), UINT16_C(0x0008) },
        { UINT64_C(7), 0u },
        { UINT64_C(8), UINT16_C(0x0010) }
    };
    const gbl_input_event refused[] = {
        { UINT64_C(20), UINT16_C(0x0020) },
        { UINT64_C(21), 0u },
        { UINT64_C(22), UINT16_C(0x0040) }
    };
    gbl_machine *machine = new_empty_machine();
    gbl_machine_time_preview preview = { 0 };
    time_snapshot snapshot;
    size_t index;

    CHECK(machine != NULL);
    if (machine == NULL) {
        return;
    }
    CHECK(gbl_machine_set_input_timeline(machine, events, 3u) ==
          GBL_TIME_STATUS_OK);

    /* The public preview publishes the unconsumed entries and no others. */
    CHECK(gbl_machine_prepare_time(machine, UINT64_C(2), &preview) ==
          GBL_TIME_STATUS_OK);
    for (index = 0u; index < GBL_INPUT_EVENT_CAPACITY; ++index) {
        const gbl_input_event expected =
            index < 3u ? events[index] : (gbl_input_event){ 0 };

        CHECK(input_event_equal(&preview.input_events[index], &expected));
    }

    /* Commit never writes the preview's copy back into the machine. */
    preview.input_events[1].cycle = UINT64_C(999);
    preview.input_events[1].pressed_mask = UINT16_C(0x0200);
    gbl_machine_commit_time(machine, &preview);
    CHECK(machine->master_cycles == UINT64_C(2) &&
          machine->input_event_cursor == 1u &&
          machine->pressed_keys == UINT16_C(0x0001));
    for (index = 0u; index < 3u; ++index) {
        CHECK(input_event_equal(&machine->input_events[index],
                                &events[index]));
    }

    /* Time advance dispatches the machine's events, in order. */
    CHECK(gbl_machine_advance_to(machine, UINT64_C(4)) == GBL_TIME_STATUS_OK);
    CHECK(machine->input_event_cursor == 2u &&
          machine->pressed_keys == UINT16_C(0x0002));

    /* A preview from a replaced timeline is refused and changes nothing. */
    CHECK(gbl_machine_prepare_operations(machine, NULL, 0u, &preview) ==
          GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_set_input_timeline(machine, replacement, 3u) ==
          GBL_TIME_STATUS_OK);
    take_time_snapshot(machine, &snapshot);
    gbl_machine_commit_time(machine, &preview);
    CHECK(time_matches_snapshot(machine, &snapshot));

    /* A timeline refused while scheduling keeps the previous events. */
    machine->next_event_sequence = UINT64_MAX;
    take_time_snapshot(machine, &snapshot);
    CHECK(gbl_machine_set_input_timeline(machine, refused, 3u) ==
          GBL_TIME_STATUS_SEQUENCE_EXHAUSTED);
    CHECK(time_matches_snapshot(machine, &snapshot));
    for (index = 0u; index < 3u; ++index) {
        CHECK(input_event_equal(&machine->input_events[index],
                                &replacement[index]));
    }
    free_machine(machine);
}

static int run_keypad_timeline(void)
{
    gbl_input_event events[] = {
        { UINT64_C(0), 0u },
        { UINT64_C(2), UINT16_C(0x0001) },
        { UINT64_C(3), 0u }
    };
    const gbl_input_event tie_press = { UINT64_C(2), UINT16_C(0x0001) };
    const gbl_input_event held_events[] = {
        { UINT64_C(2), UINT16_C(0x0001) },
        { UINT64_C(3), UINT16_C(0x0001) },
        { UINT64_C(4), 0u },
        { UINT64_C(5), UINT16_C(0x0001) }
    };
    gbl_machine *machine = new_empty_machine();
    gbl_bus_result result;
    uint32_t keyinput_reads[3] = { 0u, 0u, 0u };
    uint64_t input_read_cycles[3] = { 0u, 0u, 0u };
    uint64_t tie_cycle = 0u;
    uint64_t tie_write_start_cycle = 0u;
    uint64_t tie_write_complete_cycle = 0u;
    uint64_t acknowledgement_start_cycle = 0u;
    uint64_t acknowledgement_complete_cycle = 0u;
    uint16_t timer_keypad_if = 0u;
    uint16_t held_if = 0u;
    uint16_t acknowledged_held_if = 0u;
    uint16_t reasserted_if = 0u;
    bool empty_selection_false = false;
    const char *tie_order = "invalid";

    CHECK(machine != NULL);
    if (machine == NULL) {
        return 1;
    }
    check_preview_input_authority();
    CHECK(gbl_machine_set_input_timeline(machine, events, 3u) ==
          GBL_TIME_STATUS_OK);
    CHECK(machine->input_event_count == 3u &&
          machine->input_event_cursor == 0u && machine->event_count == 2u &&
          count_machine_events(
              machine, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY) == 1u &&
          count_machine_events(
              machine, (uint8_t)GBL_EVENT_KIND_KEYPAD_INPUT) == 1u);
    {
        const gbl_event *keypad_event = find_machine_event(
            machine, (uint8_t)GBL_EVENT_KIND_KEYPAD_INPUT, 0u);

        CHECK(keypad_event != NULL && keypad_event->cycle == 0u &&
              keypad_event->priority == 4u);
    }
    events[0].pressed_mask = UINT16_C(0x0001);

    result = gbl_bus_read(machine, UINT32_C(0x04000130), 2u,
                          GBL_BUS_CLASS_NONSEQUENTIAL);
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          result.outcome == GBL_BUS_OUTCOME_IO_KEYPAD_SUBSET);
    keyinput_reads[0] = result.value;
    input_read_cycles[0] = machine->master_cycles;
    CHECK(result.value == UINT32_C(0x03FF) &&
          machine->master_cycles == UINT64_C(1) &&
          machine->pressed_keys == 0u && machine->input_event_cursor == 1u);
    result = gbl_bus_read(machine, UINT32_C(0x04000130), 2u,
                          GBL_BUS_CLASS_NONSEQUENTIAL);
    keyinput_reads[1] = result.value;
    input_read_cycles[1] = machine->master_cycles;
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          result.value == UINT32_C(0x03FE) &&
          machine->master_cycles == UINT64_C(2) &&
          machine->pressed_keys == UINT16_C(0x0001) &&
          machine->input_event_cursor == 2u);
    result = gbl_bus_read(machine, UINT32_C(0x04000130), 2u,
                          GBL_BUS_CLASS_NONSEQUENTIAL);
    keyinput_reads[2] = result.value;
    input_read_cycles[2] = machine->master_cycles;
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          result.value == UINT32_C(0x03FF) &&
          machine->master_cycles == UINT64_C(3) &&
          machine->pressed_keys == 0u && machine->event_count == 1u &&
          count_machine_events(
              machine, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY) == 1u &&
          count_machine_events(
              machine, (uint8_t)GBL_EVENT_KIND_KEYPAD_INPUT) == 0u &&
          machine->input_event_cursor == 3u);

    gbl_machine_reset(machine);
    result = gbl_bus_write(machine, UINT32_C(0x04000100), 4u,
                           GBL_BUS_CLASS_NONSEQUENTIAL,
                           UINT32_C(0x00C0FFFF));
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          machine->master_cycles == UINT64_C(1) &&
          machine->event_count == 2u &&
          count_machine_events(
              machine, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY) == 1u);
    {
        const gbl_event *timer_event = find_machine_event(
            machine, (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW, 0u);

        CHECK(timer_event != NULL && timer_event->cycle == UINT64_C(2));
        if (timer_event != NULL) {
            tie_cycle = timer_event->cycle;
        }
    }
    CHECK(gbl_machine_set_input_timeline(machine, &tie_press, 1u) ==
          GBL_TIME_STATUS_OK);
    {
        const gbl_event *timer_event = find_machine_event(
            machine, (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW, 0u);
        const gbl_event *keypad_event = find_machine_event(
            machine, (uint8_t)GBL_EVENT_KIND_KEYPAD_INPUT, 0u);

        CHECK(machine->event_count == 3u &&
              count_machine_events(
                  machine, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY) == 1u);
        CHECK(timer_event != NULL && timer_event->cycle == tie_cycle &&
              timer_event->priority == 0u);
        CHECK(keypad_event != NULL && keypad_event->cycle == tie_cycle &&
              keypad_event->priority == 4u);
        if (timer_event != NULL && keypad_event != NULL &&
            timer_event->cycle == keypad_event->cycle) {
            CHECK(timer_event->sequence < keypad_event->sequence);
            tie_order = "timer0>keypad";
        }
    }
    tie_write_start_cycle = machine->master_cycles;
    result = gbl_bus_write(machine, UINT32_C(0x04000132), 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0x4001));
    tie_write_complete_cycle = machine->master_cycles;
    timer_keypad_if = machine->interrupt_flags;
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          tie_write_start_cycle == UINT64_C(1) &&
          tie_write_complete_cycle == tie_cycle &&
          timer_keypad_if == UINT16_C(0x1008));

    gbl_machine_reset(machine);
    result = gbl_bus_write(machine, UINT32_C(0x04000132), 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0x4000));
    empty_selection_false = result.status == GBL_BUS_STATUS_OK &&
                            !machine->key_condition &&
                            !machine->key_irq_condition;
    CHECK(empty_selection_false);

    gbl_machine_reset(machine);
    CHECK(gbl_machine_set_input_timeline(
              machine, held_events,
              sizeof(held_events) / sizeof(held_events[0])) ==
          GBL_TIME_STATUS_OK);
    result = gbl_bus_write(machine, UINT32_C(0x04000132), 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0x4001));
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          machine->master_cycles == UINT64_C(1));
    CHECK(gbl_machine_advance_to(machine, UINT64_C(2)) ==
              GBL_TIME_STATUS_OK &&
          machine->interrupt_flags == UINT16_C(0x1000));
    held_if = machine->interrupt_flags;
    acknowledgement_start_cycle = machine->master_cycles;
    result = gbl_bus_write(machine, UINT32_C(0x04000202), 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0x1000));
    acknowledgement_complete_cycle = machine->master_cycles;
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          machine->interrupt_flags == 0u && machine->key_irq_condition);
    CHECK(gbl_machine_advance_to(machine, UINT64_C(3)) ==
              GBL_TIME_STATUS_OK &&
          machine->interrupt_flags == 0u && machine->key_irq_condition);
    acknowledged_held_if = machine->interrupt_flags;
    CHECK(gbl_machine_advance_to(machine, UINT64_C(4)) ==
              GBL_TIME_STATUS_OK &&
          machine->interrupt_flags == 0u && !machine->key_irq_condition);
    CHECK(gbl_machine_advance_to(machine, UINT64_C(5)) ==
              GBL_TIME_STATUS_OK &&
          machine->interrupt_flags == UINT16_C(0x1000));
    reasserted_if = machine->interrupt_flags;
    free_machine(machine);
    {
        int status = CHECK_DONE();
        puts("TAP version 13");
        puts(status == 0 ? "ok 1 - keypad.timeline"
                         : "not ok 1 - keypad.timeline");
        puts("1..1");
        if (status == 0) {
            printf("phase8-observation {\"type\":\"keypad\",\"capacity\":%u,\"tie_cycle\":\"%llu\",\"tie_order\":\"%s\",\"input_event_cycles\":[\"%llu\",\"%llu\",\"%llu\"],\"input_read_complete_cycles\":[\"%llu\",\"%llu\",\"%llu\"],\"keyinput_reads\":[%u,%u,%u],\"tie_write_start_cycle\":\"%llu\",\"tie_write_complete_cycle\":\"%llu\",\"timer_keypad_if\":%u,\"empty_selection_false\":%s,\"held_if\":%u,\"acknowledgement_start_cycle\":\"%llu\",\"acknowledgement_complete_cycle\":\"%llu\",\"acknowledged_held_if\":%u,\"reasserted_if\":%u}\n",
                   (unsigned)GBL_INPUT_EVENT_CAPACITY,
                   (unsigned long long)tie_cycle, tie_order,
                   (unsigned long long)events[0].cycle,
                   (unsigned long long)events[1].cycle,
                   (unsigned long long)events[2].cycle,
                   (unsigned long long)input_read_cycles[0],
                   (unsigned long long)input_read_cycles[1],
                   (unsigned long long)input_read_cycles[2],
                   keyinput_reads[0], keyinput_reads[1], keyinput_reads[2],
                   (unsigned long long)tie_write_start_cycle,
                   (unsigned long long)tie_write_complete_cycle,
                   (unsigned)timer_keypad_if,
                   empty_selection_false ? "true" : "false",
                   (unsigned)held_if,
                   (unsigned long long)acknowledgement_start_cycle,
                   (unsigned long long)acknowledgement_complete_cycle,
                   (unsigned)acknowledged_held_if,
                   (unsigned)reasserted_if);
        }
        return status;
    }
}

static int run_keypad_condition(void)
{
    static const gbl_input_event events[] = {
        { UINT64_C(2), UINT16_C(0x0001) },
        { UINT64_C(3), UINT16_C(0x0001) },
        { UINT64_C(4), 0u },
        { UINT64_C(5), UINT16_C(0x0001) },
        { UINT64_C(6), UINT16_C(0x0001) },
        { UINT64_C(7), UINT16_C(0x0003) },
        { UINT64_C(8), UINT16_C(0x0001) },
        { UINT64_C(9), UINT16_C(0x0003) },
        { UINT64_C(10), UINT16_C(0x0003) },
        { UINT64_C(13), UINT16_C(0x0003) }
    };
    gbl_machine *machine = new_empty_machine();
    gbl_bus_result result;

    CHECK(machine != NULL);
    if (machine == NULL) {
        return 1;
    }

    CHECK(gbl_machine_set_input_timeline(
              machine, events, sizeof(events) / sizeof(events[0])) ==
          GBL_TIME_STATUS_OK);
    result = gbl_bus_write(machine, UINT32_C(0x04000132), 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0x4001));
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          result.outcome == GBL_BUS_OUTCOME_IO_KEYPAD_SUBSET &&
          machine->key_control == UINT16_C(0x4001) &&
          machine->interrupt_flags == 0u);
    result = gbl_bus_read(machine, UINT32_C(0x04000132), 2u,
                          GBL_BUS_CLASS_NONSEQUENTIAL);
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          result.outcome == GBL_BUS_OUTCOME_IO_KEYPAD_SUBSET &&
          result.value == UINT32_C(0x4001));

    CHECK(gbl_machine_advance_to(machine, UINT64_C(2)) ==
          GBL_TIME_STATUS_OK);
    CHECK(machine->pressed_keys == UINT16_C(0x0001) &&
          machine->key_condition && machine->key_irq_condition &&
          machine->interrupt_flags == UINT16_C(0x1000));
    result = gbl_bus_write(machine, UINT32_C(0x04000202), 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0x1000));
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          machine->master_cycles == UINT64_C(3) &&
          machine->interrupt_flags == 0u && machine->key_irq_condition);

    CHECK(gbl_machine_advance_to(machine, UINT64_C(4)) ==
          GBL_TIME_STATUS_OK);
    CHECK(machine->pressed_keys == 0u && !machine->key_condition &&
          !machine->key_irq_condition && machine->interrupt_flags == 0u);
    CHECK(gbl_machine_advance_to(machine, UINT64_C(5)) ==
          GBL_TIME_STATUS_OK);
    CHECK(machine->pressed_keys == UINT16_C(0x0001) &&
          machine->key_condition && machine->key_irq_condition &&
          machine->interrupt_flags == UINT16_C(0x1000));
    result = gbl_bus_write(machine, UINT32_C(0x04000202), 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0x1000));
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          machine->master_cycles == UINT64_C(6) &&
          machine->interrupt_flags == 0u && machine->key_irq_condition);

    result = gbl_bus_write(machine, UINT32_C(0x04000132), 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL, 0u);
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          machine->master_cycles == UINT64_C(7) &&
          machine->pressed_keys == UINT16_C(0x0003) &&
          !machine->key_irq_condition && machine->interrupt_flags == 0u);
    result = gbl_bus_write(machine, UINT32_C(0x04000132), 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0xC003));
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          machine->master_cycles == UINT64_C(8) &&
          machine->pressed_keys == UINT16_C(0x0001) &&
          !machine->key_condition && !machine->key_irq_condition &&
          machine->interrupt_flags == 0u);
    CHECK(gbl_machine_advance_to(machine, UINT64_C(9)) ==
          GBL_TIME_STATUS_OK);
    CHECK(machine->pressed_keys == UINT16_C(0x0003) &&
          machine->key_condition && machine->key_irq_condition &&
          machine->interrupt_flags == UINT16_C(0x1000));
    result = gbl_bus_write(machine, UINT32_C(0x04000202), 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0x1000));
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          machine->master_cycles == UINT64_C(10) &&
          machine->interrupt_flags == 0u && machine->key_irq_condition);

    result = gbl_bus_write(machine, UINT32_C(0x04000132), 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL, 0u);
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          machine->master_cycles == UINT64_C(11) &&
          !machine->key_condition && !machine->key_irq_condition &&
          machine->interrupt_flags == 0u);
    result = gbl_bus_write(machine, UINT32_C(0x04000132), 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0xC003));
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          machine->master_cycles == UINT64_C(12) &&
          machine->key_condition && machine->key_irq_condition &&
          machine->interrupt_flags == UINT16_C(0x1000));
    result = gbl_bus_write(machine, UINT32_C(0x04000202), 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0x1000));
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          machine->master_cycles == UINT64_C(13) &&
          machine->interrupt_flags == 0u && machine->key_irq_condition);
    result = gbl_bus_write(machine, UINT32_C(0x04000132), 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0xC000));
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          !machine->key_condition && !machine->key_irq_condition &&
          machine->interrupt_flags == 0u);
    result = gbl_bus_write(machine, UINT32_C(0x04000132), 2u,
                           GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0x4000));
    CHECK(result.status == GBL_BUS_STATUS_OK &&
          !machine->key_condition && !machine->key_irq_condition &&
          machine->interrupt_flags == 0u);

    {
        static const gbl_input_event unchanged_held[] = {
            { UINT64_C(2), UINT16_C(0x0001) },
            { UINT64_C(3), UINT16_C(0x0001) }
        };

        gbl_machine_reset(machine);
        CHECK(gbl_machine_set_input_timeline(
                  machine, unchanged_held,
                  sizeof(unchanged_held) / sizeof(unchanged_held[0])) ==
              GBL_TIME_STATUS_OK);
        result = gbl_bus_write(machine, UINT32_C(0x04000132), 2u,
                               GBL_BUS_CLASS_NONSEQUENTIAL,
                               UINT32_C(0x4001));
        CHECK(result.status == GBL_BUS_STATUS_OK &&
              machine->master_cycles == UINT64_C(1));
        CHECK(gbl_machine_advance_to(machine, UINT64_C(2)) ==
              GBL_TIME_STATUS_OK &&
              machine->interrupt_flags == UINT16_C(0x1000));
        result = gbl_bus_write(machine, UINT32_C(0x04000202), 2u,
                               GBL_BUS_CLASS_NONSEQUENTIAL,
                               UINT32_C(0x1000));
        CHECK(result.status == GBL_BUS_STATUS_OK &&
              machine->master_cycles == UINT64_C(3) &&
              machine->interrupt_flags == 0u &&
              machine->key_irq_condition);
        result = gbl_bus_write(machine, UINT32_C(0x04000132), 2u,
                               GBL_BUS_CLASS_NONSEQUENTIAL,
                               UINT32_C(0x4001));
        CHECK(result.status == GBL_BUS_STATUS_OK &&
              machine->master_cycles == UINT64_C(4) &&
              machine->key_irq_condition &&
              machine->interrupt_flags == 0u);
    }
    free_machine(machine);
    {
        int status = CHECK_DONE();
        puts("TAP version 13");
        puts(status == 0 ? "ok 1 - keypad.condition"
                         : "not ok 1 - keypad.condition");
        puts("1..1");
        return status;
    }
}

static int run_keypad_refusal(void)
{
    gbl_input_event one = { UINT64_C(2), UINT16_C(0x0001) };
    gbl_input_event decreasing[] = {
        { UINT64_C(2), UINT16_C(0x0001) },
        { UINT64_C(1), 0u }
    };
    gbl_input_event maximum[GBL_INPUT_EVENT_CAPACITY];
    gbl_input_event excessive[GBL_INPUT_EVENT_CAPACITY + 1u];
    gbl_input_event old_timeline[] = {
        { UINT64_C(1), UINT16_C(0x0001) },
        { UINT64_C(2), UINT16_C(0x0002) }
    };
    gbl_input_event replacement[] = {
        { UINT64_C(3), UINT16_C(0x0004) }
    };
    gbl_input_event other_timeline[] = {
        { UINT64_C(2), UINT16_C(0x0002) }
    };
    gbl_machine *machine = new_empty_machine();
    gbl_machine *other = NULL;
    time_snapshot snapshot;
    gbl_machine_time_preview preview = { 0 };
    gbl_machine_time_preview sentinel = { 0 };
    gbl_time_operation operations[GBL_TIME_OPERATION_MAX] = { 0 };
    uint8_t fake_rom[sizeof(gbl_input_event)] = { 0 };
    size_t index;

    CHECK(machine != NULL);
    if (machine == NULL) {
        return 1;
    }

    CHECK(gbl_machine_set_input_timeline(machine, NULL, 0u) ==
          GBL_TIME_STATUS_OK);
    take_time_snapshot(machine, &snapshot);
    CHECK(gbl_machine_set_input_timeline(machine, NULL, 1u) ==
          GBL_TIME_STATUS_INVALID_ARGUMENT);
    CHECK(time_matches_snapshot(machine, &snapshot));
    CHECK(gbl_machine_set_input_timeline(
              machine, excessive, GBL_INPUT_EVENT_CAPACITY + 1u) ==
          GBL_TIME_STATUS_INPUT_CAPACITY);
    CHECK(time_matches_snapshot(machine, &snapshot));
    CHECK(gbl_machine_set_input_timeline(
              machine, (const gbl_input_event *)(uintptr_t)UINTPTR_MAX, 1u) ==
          GBL_TIME_STATUS_INVALID_ARGUMENT);
    CHECK(time_matches_snapshot(machine, &snapshot));
    CHECK(gbl_machine_set_input_timeline(
              machine, (const gbl_input_event *)machine, 1u) ==
          GBL_TIME_STATUS_INPUT_OVERLAP);
    CHECK(gbl_machine_set_input_timeline(
              machine,
              (const gbl_input_event *)&machine->allocator, 1u) ==
          GBL_TIME_STATUS_INPUT_OVERLAP);
    machine->rom = fake_rom;
    machine->rom_length = sizeof(fake_rom);
    CHECK(gbl_machine_set_input_timeline(
              machine, (const gbl_input_event *)fake_rom, 1u) ==
          GBL_TIME_STATUS_INPUT_OVERLAP);
    machine->rom = NULL;
    machine->rom_length = 0u;
    CHECK(time_matches_snapshot(machine, &snapshot));

    one.pressed_mask = UINT16_C(0x0400);
    CHECK(gbl_machine_set_input_timeline(machine, &one, 1u) ==
          GBL_TIME_STATUS_INPUT_MASK);
    CHECK(one.pressed_mask == UINT16_C(0x0400));
    CHECK(time_matches_snapshot(machine, &snapshot));
    one.pressed_mask = UINT16_C(0x0001);
    CHECK(gbl_machine_set_input_timeline(machine, decreasing, 2u) ==
          GBL_TIME_STATUS_BACKWARD);
    CHECK(time_matches_snapshot(machine, &snapshot));

    CHECK(gbl_machine_advance_to(machine, UINT64_C(1)) ==
          GBL_TIME_STATUS_OK);
    take_time_snapshot(machine, &snapshot);
    one.cycle = 0u;
    CHECK(gbl_machine_set_input_timeline(machine, &one, 1u) ==
          GBL_TIME_STATUS_BACKWARD);
    CHECK(time_matches_snapshot(machine, &snapshot));

    one.cycle = UINT64_C(2);
    machine->next_event_sequence = UINT64_MAX;
    take_time_snapshot(machine, &snapshot);
    CHECK(gbl_machine_set_input_timeline(machine, &one, 1u) ==
          GBL_TIME_STATUS_SEQUENCE_EXHAUSTED);
    CHECK(time_matches_snapshot(machine, &snapshot));
    machine->next_event_sequence = 0u;
    machine->input_generation = UINT64_MAX;
    take_time_snapshot(machine, &snapshot);
    CHECK(gbl_machine_set_input_timeline(machine, &one, 1u) ==
          GBL_TIME_STATUS_GENERATION_EXHAUSTED);
    CHECK(time_matches_snapshot(machine, &snapshot));

    gbl_machine_reset(machine);
    one.cycle = UINT64_MAX;
    CHECK(gbl_machine_set_input_timeline(machine, &one, 1u) ==
          GBL_TIME_STATUS_OK);
    take_time_snapshot(machine, &snapshot);
    /* The recurring PPU event bounds a direct jump to UINT64_MAX. Refusal
     * must preserve the pending input and the complete machine state. */
    CHECK(gbl_machine_advance_to(machine, UINT64_MAX) ==
          GBL_TIME_STATUS_EVENT_DISPATCH_LIMIT);
    CHECK(time_matches_snapshot(machine, &snapshot));
    CHECK(machine->pressed_keys == 0u && machine->input_event_cursor == 0u &&
          machine->input_event_count == 1u && machine->event_count == 2u);

    gbl_machine_reset(machine);
    for (index = 0u; index < GBL_INPUT_EVENT_CAPACITY; ++index) {
        maximum[index].cycle = UINT64_C(5);
        maximum[index].pressed_mask =
            (index & 1u) != 0u ? UINT16_C(0x0001) : 0u;
    }
    CHECK(gbl_machine_set_input_timeline(
              machine, maximum, GBL_INPUT_EVENT_CAPACITY) ==
          GBL_TIME_STATUS_OK);
    CHECK(machine->event_count == 2u &&
          count_machine_events(
              machine, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY) == 1u &&
          machine->input_event_count == GBL_INPUT_EVENT_CAPACITY);
    CHECK(gbl_machine_advance_to(machine, UINT64_C(5)) ==
          GBL_TIME_STATUS_OK);
    CHECK(machine->input_event_cursor == GBL_INPUT_EVENT_CAPACITY &&
          machine->event_count == 1u &&
          count_machine_events(
              machine, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY) == 1u &&
          machine->pressed_keys == UINT16_C(0x0001));
    CHECK(gbl_machine_set_input_timeline(machine, NULL, 0u) ==
          GBL_TIME_STATUS_OK);
    CHECK(machine->pressed_keys == UINT16_C(0x0001) &&
          machine->input_event_count == 0u && machine->event_count == 1u &&
          count_machine_events(
              machine, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY) == 1u);

    gbl_machine_reset(machine);
    one.cycle = UINT64_C(1);
    CHECK(gbl_machine_set_input_timeline(machine, &one, 1u) ==
          GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_advance_to(machine, UINT64_C(1)) ==
          GBL_TIME_STATUS_OK);
    replacement[0].cycle = UINT64_C(4);
    CHECK(gbl_machine_set_input_timeline(machine, replacement, 1u) ==
          GBL_TIME_STATUS_OK);
    {
        const gbl_event *replacement_event = find_machine_event(
            machine, (uint8_t)GBL_EVENT_KIND_KEYPAD_INPUT, 0u);

        CHECK(machine->pressed_keys == UINT16_C(0x0001) &&
              machine->event_count == 2u && replacement_event != NULL &&
              replacement_event->cycle == 4u &&
              count_machine_events(
                  machine, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY) == 1u);
    }
    CHECK(gbl_machine_set_input_timeline(machine, NULL, 0u) ==
          GBL_TIME_STATUS_OK);
    CHECK(machine->pressed_keys == UINT16_C(0x0001) &&
          machine->event_count == 1u &&
          count_machine_events(
              machine, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY) == 1u);

    gbl_machine_reset(machine);
    other = new_empty_machine();
    CHECK(other != NULL);
    if (other != NULL) {
        CHECK(gbl_machine_set_input_timeline(
                  machine, old_timeline,
                  sizeof(old_timeline) / sizeof(old_timeline[0])) ==
              GBL_TIME_STATUS_OK);
        CHECK(gbl_machine_set_input_timeline(
                  other, other_timeline,
                  sizeof(other_timeline) / sizeof(other_timeline[0])) ==
              GBL_TIME_STATUS_OK);
        CHECK(gbl_machine_advance_to(machine, UINT64_C(1)) ==
              GBL_TIME_STATUS_OK);
        CHECK(gbl_machine_advance_to(other, UINT64_C(2)) ==
              GBL_TIME_STATUS_OK);
        CHECK(machine->pressed_keys == UINT16_C(0x0001) &&
              other->pressed_keys == UINT16_C(0x0002));
        replacement[0].cycle = UINT64_C(3);
        CHECK(gbl_machine_set_input_timeline(machine, replacement, 1u) ==
              GBL_TIME_STATUS_OK);
        CHECK(gbl_machine_advance_to(machine, UINT64_C(2)) ==
              GBL_TIME_STATUS_OK);
        CHECK(machine->pressed_keys == UINT16_C(0x0001) &&
              other->pressed_keys == UINT16_C(0x0002));
        CHECK(gbl_machine_advance_to(machine, UINT64_C(3)) ==
              GBL_TIME_STATUS_OK);
        CHECK(machine->pressed_keys == UINT16_C(0x0004) &&
              other->pressed_keys == UINT16_C(0x0002));
        gbl_machine_reset(machine);
        CHECK(machine->pressed_keys == 0u &&
              machine->input_event_count == 0u &&
              machine->input_event_cursor == 0u && machine->event_count == 1u &&
              count_machine_events(
                  machine, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY) == 1u);
        CHECK(other->pressed_keys == UINT16_C(0x0002));
    }

    gbl_machine_reset(machine);
    one.cycle = UINT64_C(1);
    CHECK(gbl_machine_set_input_timeline(machine, &one, 1u) ==
          GBL_TIME_STATUS_OK);
    take_time_snapshot(machine, &snapshot);
    sentinel.master_cycles = UINT64_C(91);
    sentinel.pressed_keys = UINT16_C(0x0008);
    sentinel.input_event_count = 1u;
    sentinel.input_events[0] = (gbl_input_event){
        UINT64_C(99), UINT16_C(0x0008)
    };
    preview = sentinel;
    operations[0] = (gbl_time_operation){
        GBL_TIME_OPERATION_BUS_WRITE, 1u, UINT32_C(0x04000102),
        UINT32_C(0xC0), UINT64_C(1)
    };
    operations[1] = (gbl_time_operation){
        GBL_TIME_OPERATION_BUS_WRITE, 2u, UINT32_C(0x04000132),
        UINT32_C(0x4001), UINT64_C(1)
    };
    operations[2] = (gbl_time_operation){
        GBL_TIME_OPERATION_BUS_READ, 3u, UINT32_C(0x04000130), 0u,
        UINT64_C(1)
    };
    CHECK(gbl_machine_prepare_operations(machine, operations, 3u, &preview) ==
          GBL_TIME_STATUS_INVALID_ARGUMENT);
    CHECK(preview_equal(&preview, &sentinel));
    CHECK(time_matches_snapshot(machine, &snapshot));

    free_machine(other);
    free_machine(machine);
    {
        int status = CHECK_DONE();
        puts("TAP version 13");
        puts(status == 0 ? "ok 1 - keypad.refusal"
                         : "not ok 1 - keypad.refusal");
        puts("1..1");
        return status;
    }
}

static int run_halt_boundary(void)
{
    const gbl_input_event tie_input = {
        UINT64_C(3), UINT16_C(0x0001)
    };
    const gbl_input_event keypad_input = {
        UINT64_C(2), UINT16_C(0x0001)
    };
    gbl_machine *before = new_power_machine();
    gbl_machine *at = new_power_machine();
    gbl_machine *after = new_power_machine();
    gbl_machine *tie = new_power_machine();
    gbl_machine *keypad = new_power_machine();
    gbl_machine *accepted = new_power_machine();
    gbl_machine *pending = new_power_machine();
    gbl_machine *stopped = new_power_machine();
    gbl_machine *deadlocked = new_power_machine();
    gbl_machine *zero = new_power_machine();
    gbl_machine *split = new_power_machine();
    gbl_machine *unsplit = new_power_machine();
    gbl_run_result before_result = { 0 };
    gbl_run_result at_result = { 0 };
    gbl_run_result after_result = { 0 };
    gbl_run_result tie_result = { 0 };
    gbl_run_result keypad_result = { 0 };
    gbl_run_result accepted_result = { 0 };
    gbl_run_result pending_result = { 0 };
    gbl_run_result stop_result = { 0 };
    gbl_run_result deadlock_result = { 0 };
    gbl_run_result zero_result = { 0 };
    gbl_run_result split_first_result = { 0 };
    gbl_run_result split_second_result = { 0 };
    gbl_run_result unsplit_result = { 0 };
    uint64_t stop_cycle = 0u;
    uint64_t deadlock_cycle = 0u;
    time_snapshot split_snapshot;
    time_snapshot unsplit_snapshot;
    const gbl_input_event future_input = {
        UINT64_C(5), UINT16_C(0x0001)
    };

    CHECK(before != NULL && at != NULL && after != NULL && tie != NULL &&
          keypad != NULL && accepted != NULL && pending != NULL &&
          stopped != NULL && deadlocked != NULL && zero != NULL &&
          split != NULL && unsplit != NULL);
    if (before != NULL && at != NULL && after != NULL && tie != NULL &&
        keypad != NULL && accepted != NULL && pending != NULL &&
        stopped != NULL && deadlocked != NULL && zero != NULL &&
        split != NULL && unsplit != NULL) {
        CHECK(write_timer_word(before, 0u, UINT16_C(0xFFFE),
                               UINT8_C(0xC0)).status == GBL_BUS_STATUS_OK);
        CHECK(write_timer_word(at, 0u, UINT16_C(0xFFFE),
                               UINT8_C(0xC0)).status == GBL_BUS_STATUS_OK);
        CHECK(write_timer_word(after, 0u, UINT16_C(0xFFFE),
                               UINT8_C(0xC0)).status == GBL_BUS_STATUS_OK);
        before->interrupt_enable = TIMER0_IF_BIT;
        at->interrupt_enable = TIMER0_IF_BIT;
        after->interrupt_enable = TIMER0_IF_BIT;

        CHECK(run_power(before, UINT64_C(1), &before_result));
        CHECK(before_result.termination == GBL_RUN_TIMEOUT &&
              before_result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
              before_result.wait_cycles == UINT64_C(1) &&
              before->master_cycles == UINT64_C(2) &&
              before->interrupt_flags == 0u &&
              before->power_state == GBL_MACHINE_POWER_HALTED);
        CHECK(run_power(at, UINT64_C(2), &at_result));
        CHECK(at_result.wait_cycles == UINT64_C(2) &&
              at_result.wake_cycle == UINT64_C(3) &&
              at_result.wake_source_mask == TIMER0_IF_BIT &&
              at_result.power_cause == GBL_CPU_POWER_CAUSE_WAKE_EVENT &&
              at->interrupt_flags == TIMER0_IF_BIT &&
              at->master_cycles == UINT64_C(3) &&
              at->power_state == GBL_MACHINE_POWER_RUNNING &&
              at_result.instructions == 0u);
        CHECK(run_power(after, UINT64_C(8), &after_result));
        CHECK(after_result.power_cause == GBL_CPU_POWER_CAUSE_WAKE_EVENT &&
              after_result.wake_cycle == UINT64_C(3) &&
              after_result.wait_cycles == UINT64_C(2) &&
              after_result.wake_source_mask == TIMER0_IF_BIT &&
              after_result.instructions == 1u &&
              after_result.bus_cycles == UINT64_C(6) &&
              after_result.cycles == UINT64_C(8) &&
              after->interrupt_flags == TIMER0_IF_BIT &&
              after->master_cycles == UINT64_C(9) &&
              after->power_state == GBL_MACHINE_POWER_RUNNING);

        CHECK(write_timer_word(tie, 0u, UINT16_C(0xFFFE),
                               UINT8_C(0xC0)).status == GBL_BUS_STATUS_OK);
        CHECK(gbl_machine_set_input_timeline(tie, &tie_input, 1u) ==
              GBL_TIME_STATUS_OK);
        CHECK(gbl_bus_write(tie, UINT32_C(0x04000132), 2u,
                            GBL_BUS_CLASS_NONSEQUENTIAL,
                            UINT32_C(0x4001)).status == GBL_BUS_STATUS_OK);
        tie->interrupt_enable = UINT16_C(0x1008);
        tie->interrupt_master_enable = 0u;
        tie->cpu.cpsr |= UINT32_C(0x00000080);
        CHECK(run_power(tie, UINT64_C(1), &tie_result));
        CHECK(tie_result.wake_cycle == UINT64_C(3) &&
              tie_result.wake_source_mask == UINT16_C(0x1008) &&
              tie_result.wait_cycles == UINT64_C(1) &&
              tie->interrupt_flags == UINT16_C(0x1008) &&
              tie->input_event_cursor == 1u &&
              tie->pressed_keys == UINT16_C(0x0001) &&
              tie->timers[0].counter == UINT16_C(0xFFFE) &&
              !tie->cpu.irq_observation.accepted &&
              !tie->cpu.irq_observation.entered);

        CHECK(gbl_machine_set_input_timeline(keypad, &keypad_input, 1u) ==
              GBL_TIME_STATUS_OK);
        CHECK(gbl_bus_write(keypad, UINT32_C(0x04000132), 2u,
                            GBL_BUS_CLASS_NONSEQUENTIAL,
                            UINT32_C(0x4001)).status == GBL_BUS_STATUS_OK);
        keypad->interrupt_enable = UINT16_C(0x1000);
        CHECK(run_power(keypad, UINT64_C(1), &keypad_result));
        CHECK(keypad_result.wake_cycle == UINT64_C(2) &&
              keypad_result.wake_source_mask == UINT16_C(0x1000) &&
              keypad_result.power_cause == GBL_CPU_POWER_CAUSE_WAKE_EVENT &&
              keypad->interrupt_flags == UINT16_C(0x1000) &&
              keypad->pressed_keys == UINT16_C(0x0001) &&
              keypad->input_event_cursor == 1u);

        CHECK(write_timer_word(accepted, 0u, UINT16_C(0xFFFE),
                               UINT8_C(0xC0)).status == GBL_BUS_STATUS_OK);
        accepted->interrupt_enable = TIMER0_IF_BIT;
        accepted->interrupt_master_enable = 1u;
        CHECK(run_power(accepted, UINT64_C(3), &accepted_result));
        CHECK(accepted_result.reason == GBL_RUN_REASON_GUEST_STOP &&
              accepted_result.power_cause ==
                  GBL_CPU_POWER_CAUSE_WAKE_EVENT &&
              accepted_result.wait_cycles == UINT64_C(2) &&
              accepted_result.internal_cycles == UINT64_C(1) &&
              accepted_result.bus_cycles == 0u &&
              accepted_result.cycles == UINT64_C(3) &&
              accepted->cpu.irq_observation.sample_cycle == UINT64_C(3) &&
              accepted->cpu.irq_observation.entry_cycle == UINT64_C(4) &&
              accepted->cpu.irq_observation.accepted &&
              accepted->cpu.irq_observation.entered &&
              accepted->cpu.last_exception.kind == GBL_EXCEPTION_IRQ &&
              run_power_cycles_add_up(&accepted_result));

        pending->interrupt_flags = TIMER0_IF_BIT;
        pending->interrupt_enable = TIMER0_IF_BIT;
        pending->interrupt_master_enable = 0u;
        pending->cpu.cpsr |= UINT32_C(0x00000080);
        CHECK(run_power(pending, UINT64_C(6), &pending_result));
        CHECK(pending_result.power_cause ==
                  GBL_CPU_POWER_CAUSE_WAKE_PENDING &&
              pending_result.wake_cycle == 0u &&
              pending_result.wake_source_mask == TIMER0_IF_BIT &&
              pending_result.wait_cycles == 0u &&
              pending->master_cycles == UINT64_C(6) &&
              pending_result.instructions == 1u &&
              pending_result.bus_cycles == UINT64_C(6) &&
              pending_result.cycles == UINT64_C(6) &&
              pending->power_state == GBL_MACHINE_POWER_RUNNING);

        CHECK(gbl_machine_set_input_timeline(stopped, &future_input, 1u) ==
              GBL_TIME_STATUS_OK);
        CHECK(gbl_machine_set_power_state(
                  stopped, GBL_MACHINE_POWER_STOPPED) ==
              GBL_TIME_STATUS_OK);
        stop_cycle = stopped->master_cycles;
        CHECK(run_power(stopped, UINT64_C(10), &stop_result));
        CHECK(stop_result.reason == GBL_RUN_REASON_GUEST_STOP &&
              stop_result.power_cause ==
                  GBL_CPU_POWER_CAUSE_STOP_REQUESTED &&
              stop_result.wait_cycles == 0u &&
              stopped->master_cycles == stop_cycle &&
              stopped->input_event_cursor == 0u &&
              stopped->pressed_keys == 0u &&
              stopped->cpu.stop_reason == GBL_CPU_STOP_STOP_REQUESTED);

        /* Isolate the no-live-event HALT branch; normal machines always carry
         * the recurring PPU boundary event. */
        deadlocked->ppu.generation = 0u;
        deadlock_cycle = deadlocked->master_cycles;
        CHECK(run_power(deadlocked, UINT64_C(10), &deadlock_result));
        CHECK(deadlock_result.reason == GBL_RUN_REASON_GUEST_STOP &&
              deadlock_result.power_cause ==
                  GBL_CPU_POWER_CAUSE_HALT_DEADLOCK &&
              deadlock_result.wait_cycles == 0u &&
              deadlocked->master_cycles == deadlock_cycle &&
              deadlocked->cpu.stop_reason == GBL_CPU_STOP_HALT_DEADLOCK);

        CHECK(write_timer_word(zero, 0u, UINT16_C(0xFFFE),
                               UINT8_C(0xC0)).status == GBL_BUS_STATUS_OK);
        CHECK(run_power(zero, 0u, &zero_result));
        CHECK(zero_result.termination == GBL_RUN_TIMEOUT &&
              zero_result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
              zero_result.cycles == 0u && zero_result.wait_cycles == 0u &&
              zero->master_cycles == UINT64_C(1) &&
              zero->power_state == GBL_MACHINE_POWER_HALTED &&
              zero->event_count == 2u &&
              count_machine_events(
                  zero, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY) == 1u &&
              find_machine_event(
                  zero, (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW, 0u) != NULL &&
              run_power_cycles_add_up(&zero_result));
        {
            const gbl_event *timer_event = find_machine_event(
                zero, (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW, 0u);

            CHECK(timer_event != NULL && timer_event->cycle == UINT64_C(3));
        }

        CHECK(write_timer_word(split, 0u, UINT16_C(0xFFFE),
                               UINT8_C(0xC0)).status == GBL_BUS_STATUS_OK);
        CHECK(write_timer_word(unsplit, 0u, UINT16_C(0xFFFE),
                               UINT8_C(0xC0)).status == GBL_BUS_STATUS_OK);
        CHECK(run_power(split, UINT64_C(1), &split_first_result));
        CHECK(split_first_result.termination == GBL_RUN_TIMEOUT &&
              split_first_result.wait_cycles == UINT64_C(1) &&
              split->master_cycles == UINT64_C(2) &&
              split->power_state == GBL_MACHINE_POWER_HALTED);
        CHECK(run_power(split, UINT64_C(5), &split_second_result));
        CHECK(run_power(unsplit, UINT64_C(6), &unsplit_result));
        take_time_snapshot(split, &split_snapshot);
        take_time_snapshot(unsplit, &unsplit_snapshot);
        CHECK(time_snapshot_equal(&split_snapshot, &unsplit_snapshot) &&
              split->power_state == GBL_MACHINE_POWER_HALTED &&
              unsplit->power_state == GBL_MACHINE_POWER_HALTED &&
              split->master_cycles == UINT64_C(7) &&
              split_first_result.wait_cycles +
                      split_second_result.wait_cycles ==
                  unsplit_result.wait_cycles &&
              unsplit_result.wait_cycles == UINT64_C(6) &&
              run_power_cycles_add_up(&split_first_result) &&
              run_power_cycles_add_up(&split_second_result) &&
              run_power_cycles_add_up(&unsplit_result));
    }

    {
        const int status = CHECK_DONE();

        puts("TAP version 13");
        puts(status == 0 ? "ok 1 - time.halt.boundary"
                         : "not ok 1 - time.halt.boundary");
        puts("1..1");
        if (status == 0) {
            printf("{\"type\":\"phase8-observation\",\"pending_if\":%u,\"pending_ie\":%u,\"pending_wake_cycle\":\"%llu\",\"timer_if\":%u,\"tie_if\":%u,\"tie_ie\":%u,\"tie_wake_cycle\":\"%llu\",\"tie_wait_cycles\":\"%llu\",\"input_if\":%u,\"input_wake_cycle\":\"%llu\",\"accepted_if\":%u,\"accepted_ie\":%u,\"sample_cycle\":\"%llu\",\"entry_cycle\":\"%llu\",\"wake_cycle\":\"%llu\",\"wait_cycles\":\"%llu\",\"bus_cycles\":\"%llu\",\"internal_cycles\":\"%llu\",\"stop_cause\":%u,\"deadlock_cause\":%u,\"timeout_reason\":%u}\n",
                   (unsigned)pending->interrupt_flags,
                   (unsigned)pending->interrupt_enable,
                   (unsigned long long)pending_result.wake_cycle,
                   (unsigned)at->interrupt_flags,
                   (unsigned)tie->interrupt_flags,
                   (unsigned)tie->interrupt_enable,
                   (unsigned long long)tie_result.wake_cycle,
                   (unsigned long long)tie_result.wait_cycles,
                   (unsigned)keypad->interrupt_flags,
                   (unsigned long long)keypad_result.wake_cycle,
                   (unsigned)accepted->cpu.irq_observation.interrupt_flags,
                   (unsigned)accepted->cpu.irq_observation.interrupt_enable,
                   (unsigned long long)accepted->cpu.irq_observation.sample_cycle,
                   (unsigned long long)accepted->cpu.irq_observation.entry_cycle,
                   (unsigned long long)accepted_result.wake_cycle,
                   (unsigned long long)accepted_result.wait_cycles,
                   (unsigned long long)accepted_result.bus_cycles,
                   (unsigned long long)accepted_result.internal_cycles,
                   (unsigned)stop_result.power_cause,
                   (unsigned)deadlock_result.power_cause,
                   (unsigned)before_result.reason);
        }
        free_machine(before);
        free_machine(at);
        free_machine(after);
        free_machine(tie);
        free_machine(keypad);
        free_machine(accepted);
        free_machine(pending);
        free_machine(stopped);
        free_machine(deadlocked);
        free_machine(zero);
        free_machine(split);
        free_machine(unsplit);
        return status;
    }
}

static int run_halt_refusal(void)
{
    gbl_machine *sequence = new_power_machine();
    gbl_machine *bounded = new_power_machine();
    gbl_machine *stale = new_power_machine();
    gbl_machine *near_limit = new_power_machine();
    gbl_run_result sequence_result = { 0 };
    gbl_run_result bounded_result = { 0 };
    gbl_run_result stale_result = { 0 };
    gbl_run_result near_limit_result = { 0 };
    time_snapshot sequence_snapshot;
    time_snapshot stale_snapshot;
    gbl_input_event last_input = { UINT64_MAX - UINT64_C(1),
                                   UINT16_C(0x0001) };

    CHECK(sequence != NULL && bounded != NULL && stale != NULL &&
          near_limit != NULL);
    if (sequence != NULL && bounded != NULL && stale != NULL &&
        near_limit != NULL) {
        CHECK(write_timer_word(sequence, 0u, UINT16_C(0xFFFE),
                               UINT8_C(0xC0)).status == GBL_BUS_STATUS_OK);
        sequence->next_event_sequence = UINT64_MAX;
        take_time_snapshot(sequence, &sequence_snapshot);
        CHECK(run_power(sequence, UINT64_C(10), &sequence_result));
        CHECK(sequence_result.termination == GBL_RUN_STOPPED &&
              sequence_result.reason == GBL_RUN_REASON_TIME_REFUSAL &&
              sequence_result.cycles == 0u &&
              sequence_result.wait_cycles == 0u &&
              time_matches_snapshot(sequence, &sequence_snapshot) &&
              sequence->power_state == GBL_MACHINE_POWER_HALTED &&
              !sequence->cpu.stopped);

        CHECK(write_timer_word(bounded, 0u, UINT16_MAX,
                               UINT8_C(0xC0)).status == GBL_BUS_STATUS_OK);
        bounded->interrupt_enable = 0u;
        CHECK(run_power(bounded, UINT64_MAX, &bounded_result));
        {
            const gbl_event *timer_event = find_machine_event(
                bounded, (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW, 0u);
            const gbl_event *ppu_event = find_machine_event(
                bounded, (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY, 0u);

        /* Six live PPU boundaries occur before the 4096-dispatch cap:
         * 1006, 1232, 2238, 2464, 3470 and 3696. */
        if (!(bounded_result.termination == GBL_RUN_STOPPED &&
              bounded_result.reason == GBL_RUN_REASON_TIME_REFUSAL &&
              bounded_result.cycles == GBL_MACHINE_MAX_EVENT_DISPATCH &&
              bounded_result.wait_cycles == GBL_MACHINE_MAX_EVENT_DISPATCH &&
              bounded->master_cycles ==
                  UINT64_C(1) + GBL_MACHINE_MAX_EVENT_DISPATCH &&
              bounded->interrupt_flags == TIMER0_IF_BIT &&
              bounded->interrupt_enable == 0u &&
              bounded->power_state == GBL_MACHINE_POWER_HALTED &&
              !bounded->cpu.stopped && timer_queue_matches(bounded, 1u) &&
              timer_event != NULL && timer_event->live &&
              timer_event->cycle ==
                  UINT64_C(2) + GBL_MACHINE_MAX_EVENT_DISPATCH &&
              ppu_event != NULL && ppu_event->cycle > bounded->master_cycles &&
              run_power_cycles_add_up(&bounded_result))) {
            fprintf(stderr,
                    "time.halt.refusal[bounded]: termination=%u reason=%u cycles=%llu wait=%llu master=%llu IF=%04x IE=%04x power=%u stopped=%u events=%zu timer_count=%zu timer_cycle=%llu ppu_cycle=%llu ppu_generation=%llu current_ppu_generation=%llu\n",
                    (unsigned)bounded_result.termination,
                    (unsigned)bounded_result.reason,
                    (unsigned long long)bounded_result.cycles,
                    (unsigned long long)bounded_result.wait_cycles,
                    (unsigned long long)bounded->master_cycles,
                    (unsigned)bounded->interrupt_flags,
                    (unsigned)bounded->interrupt_enable,
                    (unsigned)bounded->power_state,
                    (unsigned)bounded->cpu.stopped,
                    bounded->event_count,
                    count_machine_events(bounded,
                        (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW),
                    (unsigned long long)(timer_event != NULL
                        ? timer_event->cycle : 0u),
                    (unsigned long long)(ppu_event != NULL
                        ? ppu_event->cycle : 0u),
                    (unsigned long long)(ppu_event != NULL
                        ? ppu_event->generation : 0u),
                    (unsigned long long)bounded->ppu.generation);
        }
        CHECK(bounded_result.termination == GBL_RUN_STOPPED &&
              bounded_result.reason == GBL_RUN_REASON_TIME_REFUSAL &&
              bounded_result.cycles ==
                  GBL_MACHINE_MAX_EVENT_DISPATCH - UINT64_C(6) &&
              bounded_result.wait_cycles ==
                  GBL_MACHINE_MAX_EVENT_DISPATCH - UINT64_C(6) &&
              bounded->master_cycles ==
                  UINT64_C(1) + GBL_MACHINE_MAX_EVENT_DISPATCH -
                      UINT64_C(6) &&
              bounded->interrupt_flags == TIMER0_IF_BIT &&
              bounded->interrupt_enable == 0u &&
              bounded->power_state == GBL_MACHINE_POWER_HALTED &&
              !bounded->cpu.stopped && timer_queue_matches(bounded, 1u) &&
              timer_event != NULL && timer_event->live &&
              timer_event->cycle ==
                  UINT64_C(2) + GBL_MACHINE_MAX_EVENT_DISPATCH -
                      UINT64_C(6) &&
              ppu_event != NULL && ppu_event->cycle ==
                  UINT64_C(3) * GBL_PPU_LINE_CYCLES +
                      GBL_PPU_HBLANK_CYCLES &&
              ppu_event->cycle > bounded->master_cycles &&
              run_power_cycles_add_up(&bounded_result));
        }

        stale->timers[0].generation = UINT64_C(2);
        stale->timers[0].enabled = true;
        stale->timers[0].reload = UINT16_MAX;
        stale->timers[0].counter = UINT16_MAX;
        stale->timers[0].divisor = 1u;
        stale->timers[0].anchor_cycle = 0u;
        stale->event_count = 1u;
        stale->next_event_sequence = 2u;
        stale->events[0] = (gbl_event){
            .cycle = UINT64_C(10),
            .sequence = UINT64_C(1),
            .generation = UINT64_C(1),
            .priority = 0u,
            .kind = (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW,
            .timer_index = 0u,
            .dma_channel = 0u,
            .live = true,
            .input_index = 0u
        };
        take_time_snapshot(stale, &stale_snapshot);
        CHECK(run_power(stale, UINT64_C(100), &stale_result));
        CHECK(stale_result.reason == GBL_RUN_REASON_GUEST_STOP &&
              stale_result.power_cause ==
                  GBL_CPU_POWER_CAUSE_HALT_DEADLOCK &&
              stale_result.wait_cycles == 0u &&
              stale->master_cycles == 0u &&
              time_matches_snapshot(stale, &stale_snapshot) &&
              stale->cpu.stop_reason == GBL_CPU_STOP_HALT_DEADLOCK);

        CHECK(gbl_machine_advance_to(near_limit, 0u) == GBL_TIME_STATUS_OK);
        CHECK(has_current_ppu_boundary(near_limit));
        CHECK(gbl_machine_set_input_timeline(near_limit, &last_input, 1u) ==
              GBL_TIME_STATUS_OK);
        CHECK(set_synthetic_clock_after_invalidating_ppu(
            near_limit, UINT64_MAX - UINT64_C(2)));
        near_limit->timers[0] = (gbl_timer_state){
            UINT16_MAX, UINT16_C(0xFFFE), 1u, 0u,
            UINT64_MAX - UINT64_C(2), UINT64_C(7), true, true, false
        };
        CHECK(near_limit->event_count == 2u &&
              count_machine_events(near_limit,
                  (uint8_t)GBL_EVENT_KIND_KEYPAD_INPUT) == 1u &&
              find_machine_event(near_limit,
                  (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY, 0u) != NULL &&
              find_machine_event(near_limit,
                  (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY, 0u)->generation !=
                  near_limit->ppu.generation &&
              near_limit->next_event_sequence < UINT64_MAX);
        if (near_limit->event_count == 2u &&
            near_limit->next_event_sequence < UINT64_MAX) {
            near_limit->events[near_limit->event_count] = (gbl_event){
                .cycle = UINT64_MAX,
                .sequence = near_limit->next_event_sequence,
                .generation = near_limit->timers[0].generation,
                .priority = 0u,
                .kind = (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW,
                .timer_index = 0u,
                .dma_channel = 0u,
                .live = true,
                .input_index = 0u
            };
            ++near_limit->next_event_sequence;
            ++near_limit->event_count;
        }
        CHECK(run_power(near_limit, UINT64_MAX, &near_limit_result));
        {
            const gbl_event *timer_event = find_machine_event(
                near_limit, (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW, 0u);

        CHECK(near_limit_result.termination == GBL_RUN_STOPPED &&
              near_limit_result.reason == GBL_RUN_REASON_COUNTER_OVERFLOW &&
              near_limit_result.cycles == 1u &&
              near_limit_result.wait_cycles == 1u &&
              near_limit->master_cycles == UINT64_MAX - UINT64_C(1) &&
              near_limit->pressed_keys == UINT16_C(0x0001) &&
              near_limit->input_event_cursor == 1u &&
              near_limit->interrupt_flags == 0u &&
              near_limit->event_count == 1u &&
              count_machine_events(near_limit,
                  (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY) == 0u &&
              timer_event != NULL && timer_event->cycle == UINT64_MAX &&
              timer_event->generation == near_limit->timers[0].generation &&
              near_limit->timers[0].counter == UINT16_C(0xFFFE) &&
              near_limit->timers[0].anchor_cycle ==
                  UINT64_MAX - UINT64_C(2) &&
              near_limit->power_state == GBL_MACHINE_POWER_HALTED &&
              !near_limit->cpu.stopped &&
              run_power_cycles_add_up(&near_limit_result));
        }
    }

    {
        const int status = CHECK_DONE();

        puts("TAP version 13");
        puts(status == 0 ? "ok 1 - time.halt.refusal"
                         : "not ok 1 - time.halt.refusal");
        puts("1..1");
        free_machine(sequence);
        free_machine(bounded);
        free_machine(stale);
        free_machine(near_limit);
        return status;
    }
}

int main(int argc, char **argv)
{
    if (argc != 2) {
        fprintf(stderr, "usage: timer_test tracer\n");
        return 2;
    }
    if (strcmp(argv[1], "tracer") == 0) {
        return run_tracer();
    }
    if (strcmp(argv[1], "costs") == 0 ||
        strcmp(argv[1], "cost-dump") == 0) {
        return run_costs();
    }
    if (strcmp(argv[1], "time.events.order") == 0) {
        return run_event_order();
    }
    if (strcmp(argv[1], "time.events.boundary") == 0) {
        return run_event_boundary();
    }
    if (strcmp(argv[1], "time.events.refusal") == 0) {
        return run_event_refusal();
    }
    if (strcmp(argv[1], "timer0.model.boundary") == 0) {
        return run_timer_model_boundary();
    }
    if (strcmp(argv[1], "timer.devices") == 0) {
        return run_timer_devices();
    }
    if (strcmp(argv[1], "keypad.timeline") == 0) {
        return run_keypad_timeline();
    }
    if (strcmp(argv[1], "keypad.condition") == 0) {
        return run_keypad_condition();
    }
    if (strcmp(argv[1], "keypad.refusal") == 0) {
        return run_keypad_refusal();
    }
    if (strcmp(argv[1], "time.halt.boundary") == 0) {
        return run_halt_boundary();
    }
    if (strcmp(argv[1], "time.halt.refusal") == 0) {
        return run_halt_refusal();
    }
    fprintf(stderr, "timer_test: unknown selector: %s\n", argv[1]);
    return 2;
}
