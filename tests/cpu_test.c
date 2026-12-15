#include "gamebloke/gamebloke.h"

#include "../src/cpu_helpers.h"
#include "../src/dma_internal.h"
#include "../src/ppu_internal.h"
#include "../src/stop_record.h"
#include "state_check.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define TEST_IMAGE_SIZE 0xC0u
#define TEST_MOV_R0_PC UINT32_C(0xE1A0000F)
#define TEST_BRANCH_TO_08000010 UINT32_C(0xEA000001)
#define TEST_MOV_R1_R0 UINT32_C(0xE1A01000)
#define TEST_MOV_R2_R0 UINT32_C(0xE1A02000)
#define TEST_CPSR_N UINT32_C(0x80000000)
#define TEST_CPSR_Z UINT32_C(0x40000000)
#define TEST_CPSR_C UINT32_C(0x20000000)
#define TEST_CPSR_V UINT32_C(0x10000000)
#define TEST_CPSR_T UINT32_C(0x00000020)
#define TEST_CPSR_MODE_MASK UINT32_C(0x0000001F)
#define TEST_CPSR_USER UINT32_C(0x00000010)
#define TEST_CPSR_FIQ UINT32_C(0x00000011)
#define TEST_CPSR_IRQ UINT32_C(0x00000012)
#define TEST_CPSR_SVC UINT32_C(0x00000013)
#define TEST_CPSR_ABT UINT32_C(0x00000017)
#define TEST_CPSR_UND UINT32_C(0x0000001B)
#define TEST_CPSR_SYSTEM UINT32_C(0x0000001F)
#define TEST_SWP_ADDRESS UINT32_C(0x03000041)
#define TEST_SWP_BASE_ADDRESS UINT32_C(0x03000040)
#define TEST_MAILBOX_OFFSET 0x7FC0u
#define TEST_MAILBOX_PASS_CASE UINT32_C(0x0000002A)
#define TEST_MAILBOX_FAIL_CASE UINT32_C(0x0000BEEF)

static unsigned int test_number;
static unsigned int test_failures;
static bool phase8_observation_ready;
static gbl_cpu_irq_observation phase8_observation;
static uint16_t phase8_mask_if;
static uint16_t phase8_mask_ie;
static uint16_t phase8_mask_ime;
static bool phase8_mask_cpsr_i;

typedef struct cpu_test_allocator_state {
    bool fail_next_allocation;
    size_t successful_allocation_count;
    size_t live_allocation_count;
    size_t live_bytes;
} cpu_test_allocator_state;

static void test_case(bool passed, const char *description)
{
    test_number++;
    printf("%s %u - %s\n", passed ? "ok" : "not ok", test_number,
           description);
    if (!passed) {
        test_failures++;
    }
}

static void *cpu_test_allocate(void *context, size_t size)
{
    cpu_test_allocator_state *state = context;
    void *allocation;

    if (state != NULL && state->fail_next_allocation) {
        state->fail_next_allocation = false;
        return NULL;
    }
    allocation = malloc(size);
    if (state != NULL && allocation != NULL) {
        state->successful_allocation_count++;
        state->live_allocation_count++;
        state->live_bytes += size;
    }
    return allocation;
}

static void cpu_test_release(void *context, void *pointer, size_t size)
{
    cpu_test_allocator_state *state = context;

    if (state != NULL && pointer != NULL) {
        state->live_allocation_count--;
        state->live_bytes -= size;
    }
    free(pointer);
}

static void write_word(uint8_t *bytes, size_t offset, uint32_t word)
{
    bytes[offset] = (uint8_t)(word & UINT32_C(0xFF));
    bytes[offset + 1u] = (uint8_t)((word >> 8u) & UINT32_C(0xFF));
    bytes[offset + 2u] = (uint8_t)((word >> 16u) & UINT32_C(0xFF));
    bytes[offset + 3u] = (uint8_t)((word >> 24u) & UINT32_C(0xFF));
}

static void write_halfword(uint8_t *bytes, size_t offset, uint16_t halfword)
{
    bytes[offset] = (uint8_t)(halfword & UINT16_C(0x00FF));
    bytes[offset + 1u] = (uint8_t)(halfword >> 8u);
}

static void make_empty_image(uint8_t image[TEST_IMAGE_SIZE])
{
    memset(image, 0, TEST_IMAGE_SIZE);
}

static void make_program(uint8_t image[TEST_IMAGE_SIZE])
{
    size_t index;

    for (index = 0u; index < TEST_IMAGE_SIZE; ++index) {
        image[index] = 0u;
    }
    write_word(image, 0x00u, TEST_MOV_R0_PC);
    write_word(image, 0x04u, TEST_BRANCH_TO_08000010);
    write_word(image, 0x08u, TEST_MOV_R1_R0);
    write_word(image, 0x0Cu, TEST_MOV_R1_R0);
    write_word(image, 0x10u, TEST_MOV_R2_R0);
}

static bool machine_initialize(gbl_machine *machine,
                               cpu_test_allocator_state *allocator_state)
{
    const gbl_allocator allocator = {
        allocator_state, cpu_test_allocate, cpu_test_release
    };

    return gbl_machine_init(machine, &allocator) == GBL_BUS_STATUS_OK;
}

static bool machine_load_with_allocator(
    gbl_machine *machine, const uint8_t image[TEST_IMAGE_SIZE],
    cpu_test_allocator_state *allocator_state)
{
    gbl_load_result load_result;

    if (!machine_initialize(machine, allocator_state)) {
        return false;
    }
    load_result = gbl_load_rom(machine, image, TEST_IMAGE_SIZE);
    if (load_result.status != GBL_LOAD_STATUS_OK ||
        load_result.reason != GBL_LOAD_REASON_NONE) {
        gbl_machine_dispose(machine);
        return false;
    }
    return true;
}

static bool machine_load(gbl_machine *machine,
                         const uint8_t image[TEST_IMAGE_SIZE])
{
    if (!machine_load_with_allocator(machine, image, NULL)) {
        return false;
    }
    if (gbl_machine_advance_to(machine, machine->master_cycles) !=
        GBL_TIME_STATUS_OK) {
        gbl_machine_dispose(machine);
        return false;
    }
    return true;
}

static void machine_set_synthetic_cpu_clock(gbl_machine *machine,
                                            uint64_t master_cycles)
{
    size_t index;

    machine->master_cycles = master_cycles;
    machine->audio.cycle_anchor = master_cycles;
    for (index = 0u; index < machine->event_count; ++index) {
        gbl_event *event = &machine->events[index];

        if (event->kind == (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY &&
            event->live && machine->ppu.generation != 0u &&
            event->generation == machine->ppu.generation &&
            event->cycle < master_cycles) {
            /* Counter-boundary CPU tests synthesize a later clock without
             * simulating the enormous interval. Ordinary fixtures advance
             * raster events through the canonical scheduler. */
            event->generation = machine->ppu.generation - UINT64_C(1);
        }
    }
}

static void seed_nondefault_cpu_state(gbl_cpu_state *cpu)
{
    size_t index;

    for (index = 0u; index < 8u; ++index) {
        cpu->r0_7[index] = UINT32_C(0x11000000) + (uint32_t)index;
    }
    for (index = 0u; index < 7u; ++index) {
        cpu->usr_r8_14[index] = UINT32_C(0x22000000) + (uint32_t)index;
        cpu->fiq_r8_14[index] = UINT32_C(0x33000000) + (uint32_t)index;
    }
    for (index = 0u; index < 2u; ++index) {
        cpu->irq_r13_14[index] = UINT32_C(0x44000000) + (uint32_t)index;
        cpu->svc_r13_14[index] = UINT32_C(0x55000000) + (uint32_t)index;
        cpu->abt_r13_14[index] = UINT32_C(0x66000000) + (uint32_t)index;
        cpu->und_r13_14[index] = UINT32_C(0x77000000) + (uint32_t)index;
    }
    for (index = 0u; index < 5u; ++index) {
        cpu->spsr[index] = UINT32_C(0x88000000) + (uint32_t)index;
    }
    cpu->cpsr = UINT32_C(0xA0000013);
    cpu->execution_address = UINT32_C(0x08000040);
    cpu->pipeline[0] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000040), UINT32_C(0xE1A00000), 4u, true
    };
    cpu->pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000044), UINT32_C(0xE1A01000), 4u, true
    };
    cpu->next_fetch_sequential = true;
    cpu->retired_instructions = UINT64_C(0x123456789);
    cpu->stopped = true;
    cpu->stop_reason = GBL_CPU_STOP_UNSUPPORTED_INSTRUCTION;
    cpu->last_exception = (gbl_cpu_last_exception){
        GBL_EXCEPTION_FIQ,
        UINT32_C(0x08000050),
        UINT32_C(0x08000054),
        UINT32_C(0x08000050),
        false
    };
}

static bool run_result_components_match(const gbl_machine *machine,
                                        uint64_t start_cycle,
                                        const gbl_run_result *result)
{
    uint64_t accounted_cycles;

    if (machine == NULL || result == NULL ||
        machine->master_cycles < start_cycle ||
        result->bus_cycles > UINT64_MAX - result->internal_cycles) {
        return false;
    }
    accounted_cycles = result->bus_cycles + result->internal_cycles;
    if (accounted_cycles > UINT64_MAX - result->wait_cycles) {
        return false;
    }
    accounted_cycles += result->wait_cycles;
    return machine != NULL && result != NULL &&
           result->cycles == accounted_cycles &&
           result->cycles == machine->master_cycles - start_cycle;
}

static bool run_units(gbl_machine *machine, uint64_t cycles, uint64_t units,
                      gbl_run_result *result)
{
    const gbl_run_options options = {
        .cycle_budget = cycles,
        .unit_limit = units,
        .category_mask = 0u,
        .trace_buffer = NULL
    };

    const uint64_t start_cycle = machine == NULL ? 0u : machine->master_cycles;
    const gbl_run_status status = gbl_cpu_run(machine, &options, result);

    return status == GBL_RUN_STATUS_OK &&
           run_result_components_match(machine, start_cycle, result);
}

static bool run_traced_units(gbl_machine *machine, uint64_t cycles,
                             uint64_t units, uint32_t category_mask,
                             gbl_trace_buffer *trace,
                             gbl_run_result *result)
{
    const gbl_run_options options = {
        .cycle_budget = cycles,
        .unit_limit = units,
        .category_mask = category_mask,
        .trace_buffer = trace
    };

    const uint64_t start_cycle = machine == NULL ? 0u : machine->master_cycles;
    const gbl_run_status status = gbl_cpu_run(machine, &options, result);

    return status == GBL_RUN_STATUS_OK &&
           run_result_components_match(machine, start_cycle, result);
}

static void prepare_arm_instruction(gbl_machine *machine, uint32_t opcode,
                                    uint32_t cpsr)
{
    const uint32_t address = UINT32_C(0x08000000);

    machine->cpu.execution_address = address;
    machine->cpu.cpsr = (cpsr & ~UINT32_C(0x1F)) | TEST_CPSR_SYSTEM;
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        address, opcode, 4u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        address + UINT32_C(4), UINT32_C(0xE1A00000), 4u, true
    };
    machine->cpu.next_fetch_sequential = true;
    machine->cpu.stopped = false;
    machine->cpu.stop_reason = GBL_CPU_STOP_NONE;
}

static bool run_arm_instruction(gbl_machine *machine, uint32_t opcode,
                                uint32_t cpsr, uint64_t cycle_budget,
                                gbl_run_result *result)
{
    /* These semantic fixtures use pre-WAITCNT cycle envelopes. Keep enough
     * room for a quoted WS0 sequential fetch and instruction-specific bus work;
     * exact and one-short budgets are exercised by dedicated selectors. */
    if (cycle_budget != 0u && cycle_budget <= UINT64_MAX - UINT64_C(8)) {
        cycle_budget += UINT64_C(8);
    }
    prepare_arm_instruction(machine, opcode, cpsr);
    return run_units(machine, cycle_budget, 1u, result);
}

static bool run_arm_instruction_with_trace(
    gbl_machine *machine, uint32_t opcode, uint32_t cpsr,
    uint64_t cycle_budget, gbl_trace_buffer *trace, gbl_run_result *result)
{
    if (cycle_budget != 0u && cycle_budget <= UINT64_MAX - UINT64_C(8)) {
        cycle_budget += UINT64_C(8);
    }
    prepare_arm_instruction(machine, opcode, cpsr);
    return run_traced_units(
        machine, cycle_budget, 1u,
        GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS, trace, result);
}

static uint32_t encode_arm_transfer(bool register_offset, bool preindexed,
                                    bool add_offset, bool byte,
                                    bool writeback, bool load,
                                    uint8_t base_register,
                                    uint8_t data_register, uint16_t offset)
{
    return UINT32_C(0xE4000000) |
           (register_offset ? UINT32_C(1) << 25u : 0u) |
           (preindexed ? UINT32_C(1) << 24u : 0u) |
           (add_offset ? UINT32_C(1) << 23u : 0u) |
           (byte ? UINT32_C(1) << 22u : 0u) |
           (writeback ? UINT32_C(1) << 21u : 0u) |
           (load ? UINT32_C(1) << 20u : 0u) |
           ((uint32_t)base_register << 16u) |
           ((uint32_t)data_register << 12u) | (uint32_t)offset;
}

static uint32_t encode_arm_subword(bool register_offset, bool preindexed,
                                   bool add_offset, bool writeback,
                                   bool load, bool sign, bool halfword,
                                   uint8_t base_register,
                                   uint8_t data_register, uint16_t offset)
{
    uint32_t opcode = UINT32_C(0xE0000090) |
        (preindexed ? UINT32_C(1) << 24u : 0u) |
        (add_offset ? UINT32_C(1) << 23u : 0u) |
        (!register_offset ? UINT32_C(1) << 22u : 0u) |
        (writeback ? UINT32_C(1) << 21u : 0u) |
        (load ? UINT32_C(1) << 20u : 0u) |
        ((uint32_t)base_register << 16u) |
        ((uint32_t)data_register << 12u) |
        (sign ? UINT32_C(1) << 6u : 0u) |
        (halfword ? UINT32_C(1) << 5u : 0u);

    if (register_offset) {
        opcode |= (uint32_t)(offset & UINT16_C(0x000F));
    } else {
        opcode |= ((uint32_t)(offset & UINT16_C(0x00F0)) << 4u) |
                  (uint32_t)(offset & UINT16_C(0x000F));
    }
    return opcode;
}

static uint32_t encode_arm_block(bool preindexed, bool add_offset,
                                 bool writeback, bool load,
                                 uint8_t base_register,
                                 uint16_t register_list)
{
    return UINT32_C(0xE8000000) |
           (preindexed ? UINT32_C(1) << 24u : 0u) |
           (add_offset ? UINT32_C(1) << 23u : 0u) |
           (writeback ? UINT32_C(1) << 21u : 0u) |
           (load ? UINT32_C(1) << 20u : 0u) |
           ((uint32_t)base_register << 16u) | (uint32_t)register_list;
}

static uint32_t encode_arm_block_user(bool preindexed, bool add_offset,
                                      bool writeback, bool load,
                                      uint8_t base_register,
                                      uint16_t register_list)
{
    return encode_arm_block(preindexed, add_offset, writeback, load,
                            base_register, register_list) |
           (UINT32_C(1) << 22u);
}

static uint32_t read_test_word(const uint8_t *bytes, size_t offset)
{
    return (uint32_t)bytes[offset] |
           ((uint32_t)bytes[offset + 1u] << 8u) |
           ((uint32_t)bytes[offset + 2u] << 16u) |
           ((uint32_t)bytes[offset + 3u] << 24u);
}

static bool run_arm_instruction_in_mode(gbl_machine *machine,
                                        uint32_t opcode, uint32_t cpsr,
                                        gbl_run_result *result)
{
    const uint32_t address = UINT32_C(0x08000000);

    machine->cpu.execution_address = address;
    machine->cpu.cpsr = cpsr;
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        address, opcode, 4u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        address + UINT32_C(4), UINT32_C(0xE1A00000), 4u, true
    };
    machine->cpu.next_fetch_sequential = true;
    machine->cpu.stopped = false;
    machine->cpu.stop_reason = GBL_CPU_STOP_NONE;
    return run_units(machine, UINT64_C(6), 1u, result);
}

static bool run_single_instruction(gbl_machine *machine, uint32_t opcode,
                                   uint32_t cpsr, gbl_run_result *result)
{
    const uint64_t cycle_budget =
        UINT64_C(6) + ((opcode & UINT32_C(0x10)) != 0u ? UINT64_C(1)
                                                         : UINT64_C(0));

    return run_arm_instruction(machine, opcode, cpsr, cycle_budget, result);
}

static bool run_thumb_instruction(gbl_machine *machine, uint16_t opcode,
                                  uint32_t cpsr, uint64_t cycle_budget,
                                  gbl_run_result *result)
{
    const uint32_t address = UINT32_C(0x08000000);

    if (cycle_budget != 0u && cycle_budget <= UINT64_MAX - UINT64_C(2)) {
        cycle_budget += UINT64_C(2);
    }
    machine->cpu.execution_address = address;
    machine->cpu.cpsr = (cpsr & ~UINT32_C(0x1F)) | TEST_CPSR_SYSTEM |
                        UINT32_C(0x00000020);
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        address, (uint32_t)opcode, 2u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        address + UINT32_C(2), UINT32_C(0x00004600), 2u, true
    };
    machine->cpu.next_fetch_sequential = true;
    machine->cpu.stopped = false;
    machine->cpu.stop_reason = GBL_CPU_STOP_NONE;
    return run_units(machine, cycle_budget, 1u, result);
}

static bool prepare_thumb_transfer(gbl_machine *machine, uint16_t opcode,
                                   uint32_t address,
                                   uint8_t image[TEST_IMAGE_SIZE])
{
    make_empty_image(image);
    write_halfword(image, 0u, opcode);
    write_halfword(image, 2u, UINT16_C(0x46C0));
    if (!machine_load(machine, image)) {
        return false;
    }
    seed_nondefault_cpu_state(&machine->cpu);
    machine->cpu.cpsr = TEST_CPSR_SYSTEM | TEST_CPSR_T;
    machine->cpu.execution_address = address;
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        address, opcode, 2u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        address + UINT32_C(2), UINT32_C(0x46C0), 2u, true
    };
    machine->cpu.next_fetch_sequential = true;
    machine->cpu.stopped = false;
    machine->cpu.stop_reason = GBL_CPU_STOP_NONE;
    machine->master_cycles = UINT64_C(19);
    machine->open_bus = UINT32_C(0xA5C39E71);
    return true;
}

static bool prepare_thumb_stream(
    gbl_machine *machine, uint8_t image[TEST_IMAGE_SIZE], uint32_t address,
    uint32_t cpsr, const uint16_t *opcodes, size_t opcode_count)
{
    size_t index;

    if (machine == NULL || image == NULL || opcodes == NULL ||
        opcode_count == 0u || opcode_count > TEST_IMAGE_SIZE / 2u ||
        address != UINT32_C(0x08000000)) {
        return false;
    }
    make_empty_image(image);
    for (index = 0u; index < opcode_count; ++index) {
        write_halfword(image, index * 2u, opcodes[index]);
    }
    if (opcode_count < 2u) {
        write_halfword(image, 2u, UINT16_C(0x46C0));
    }
    if (!machine_load(machine, image)) {
        return false;
    }
    seed_nondefault_cpu_state(&machine->cpu);
    machine->cpu.cpsr = cpsr;
    machine->cpu.execution_address = address;
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        address, opcodes[0], 2u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        address + UINT32_C(2),
        opcode_count > 1u ? opcodes[1] : UINT32_C(0x46C0), 2u, true
    };
    machine->cpu.next_fetch_sequential = true;
    machine->cpu.stopped = false;
    machine->cpu.stop_reason = GBL_CPU_STOP_NONE;
    machine->master_cycles = UINT64_C(19);
    machine->open_bus = UINT32_C(0xA5C39E71);
    return true;
}

static void test_lifecycle(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    uint8_t image_before[TEST_IMAGE_SIZE];
    uint8_t replacement[TEST_IMAGE_SIZE];
    uint8_t replacement_before[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    cpu_test_allocator_state allocator_state = { 0 };
    bool loaded;

    make_program(image);
    memcpy(image_before, image, sizeof(image_before));
    make_program(replacement);
    memcpy(replacement_before, replacement, sizeof(replacement_before));
    loaded = machine_load_with_allocator(&machine, image, &allocator_state);
    test_case(loaded && machine.initialized &&
                  gbl_test_cpu_is_direct_start(&machine.cpu),
              "load initializes the complete direct-start CPU state");
    if (!loaded) {
        test_case(false, "reset clears CPU and DMA state and restores reset policies");
        test_case(false, "successful replacement load cold-resets pipeline and counters");
        test_case(false, "canonical equality and digest cover every CPU field");
        test_case(false, "invalid run arguments preserve machine and output storage");
        test_case(false, "failed allocation preserves CPU state and caller bytes");
        test_case(false, "refused ROM load preserves every persistent CPU field");
        test_case(false, "run without a loaded ROM is refused without effects");
        test_case(false, "CPU state remains isolated between machine instances");
        return;
    }

    seed_nondefault_cpu_state(&machine.cpu);
    machine.master_cycles = 33u;
    machine.waitcnt = UINT16_C(0x7FFF);
    machine.bus_owner = GBL_MACHINE_BUS_OWNER_DMA;
    machine.dma_channels[3].read_latch = UINT32_C(0x1234);
    machine.dma_channels[3].remaining = 1u;
    machine.dma_channels[3].active = true;
    gbl_machine_reset(&machine);
    test_case(gbl_test_cpu_is_direct_start(&machine.cpu) &&
                  machine.master_cycles == 0u && machine.waitcnt == 0u &&
                  machine.bus_owner == GBL_MACHINE_BUS_OWNER_CPU &&
                  gbl_test_dma_channel_equal(
                      &machine.dma_channels[3],
                      &(gbl_dma_channel_state){ 0 }),
              "reset clears CPU and DMA state and restores reset policies");

    seed_nondefault_cpu_state(&machine.cpu);
    machine.master_cycles = UINT64_C(0x123456789);
    (void)gbl_load_rom(&machine, replacement, sizeof(replacement));
    test_case(gbl_test_cpu_is_direct_start(&machine.cpu) &&
                  machine.master_cycles == 0u,
              "successful replacement load cold-resets pipeline and counters");

    {
        gbl_machine changed = machine;
        const uint64_t base_digest = gbl_test_canonical_digest(&machine);
        bool all_fields_detected = true;

#define CHECK_CPU_FIELD(change)                                             \
        do {                                                                \
            changed = machine;                                              \
            change;                                                         \
            if (gbl_test_canonical_equal(&machine, &changed) ||             \
                gbl_test_canonical_digest(&changed) == base_digest) {       \
                all_fields_detected = false;                                \
            }                                                               \
        } while (0)

        CHECK_CPU_FIELD(changed.cpu.r0_7[7] = 1u);
        CHECK_CPU_FIELD(changed.cpu.usr_r8_14[6] = 1u);
        CHECK_CPU_FIELD(changed.cpu.fiq_r8_14[6] = 1u);
        CHECK_CPU_FIELD(changed.cpu.irq_r13_14[1] = 1u);
        CHECK_CPU_FIELD(changed.cpu.svc_r13_14[1] = 1u);
        CHECK_CPU_FIELD(changed.cpu.abt_r13_14[1] = 1u);
        CHECK_CPU_FIELD(changed.cpu.und_r13_14[1] = 1u);
        CHECK_CPU_FIELD(changed.cpu.spsr[4] = 1u);
        CHECK_CPU_FIELD(changed.cpu.cpsr ^= 1u);
        CHECK_CPU_FIELD(changed.cpu.execution_address ^= 1u);
        CHECK_CPU_FIELD(changed.cpu.pipeline[0].address = 1u);
        CHECK_CPU_FIELD(changed.cpu.pipeline[0].opcode = 1u);
        CHECK_CPU_FIELD(changed.cpu.pipeline[0].width = 1u);
        CHECK_CPU_FIELD(changed.cpu.pipeline[0].valid = true);
        CHECK_CPU_FIELD(changed.cpu.pipeline[1].address = 1u);
        CHECK_CPU_FIELD(changed.cpu.pipeline[1].opcode = 1u);
        CHECK_CPU_FIELD(changed.cpu.pipeline[1].width = 1u);
        CHECK_CPU_FIELD(changed.cpu.pipeline[1].valid = true);
        CHECK_CPU_FIELD(changed.cpu.next_fetch_sequential = true);
        CHECK_CPU_FIELD(changed.cpu.retired_instructions = 1u);
        CHECK_CPU_FIELD(changed.cpu.stopped = true);
        CHECK_CPU_FIELD(changed.cpu.stop_reason =
                            GBL_CPU_STOP_UNSUPPORTED_INSTRUCTION);
        CHECK_CPU_FIELD(changed.cpu.last_exception.kind =
                            GBL_EXCEPTION_UNDEFINED);
        CHECK_CPU_FIELD(changed.cpu.last_exception.current_address = 1u);
        CHECK_CPU_FIELD(changed.cpu.last_exception.next_address = 1u);
        CHECK_CPU_FIELD(changed.cpu.last_exception.fault_address = 1u);
        CHECK_CPU_FIELD(changed.cpu.last_exception.thumb_state = true);
        CHECK_CPU_FIELD(changed.cpu.irq_trampoline_active = true);
        CHECK_CPU_FIELD(changed.cpu.irq_frame_base = UINT32_C(0x03007F88));
        CHECK_CPU_FIELD(changed.cpu.irq_return_address = UINT32_C(0x08000004));
        CHECK_CPU_FIELD(changed.cpu.intrwait_active = true);
        CHECK_CPU_FIELD(changed.cpu.intrwait_flags = 1u);
#undef CHECK_CPU_FIELD

        int alternate_allocator_identity = 1;
        changed = machine;
        changed.allocator.context = &alternate_allocator_identity;
        test_case(all_fields_detected &&
                      gbl_test_canonical_equal(&machine, &changed) &&
                      !gbl_test_same_instance_identity_equal(&machine,
                                                             &changed),
                  "canonical equality and digest cover every CPU field while allocator identity stays separate");
    }

    seed_nondefault_cpu_state(&machine.cpu);
    machine.master_cycles = UINT64_C(0x123456789);
    {
        const gbl_machine before = machine;
        const gbl_run_result output_before = {
            GBL_RUN_PROGRESS, GBL_RUN_REASON_UNIT_LIMIT, 77u, 88u, 99u, 111u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        const gbl_run_options options = {
            .cycle_budget = 1u,
            .unit_limit = 1u,
            .category_mask = 0u,
            .trace_buffer = NULL
        };
        gbl_run_result output = output_before;
        const bool null_options = gbl_cpu_run(&machine, NULL, &output) ==
                                  GBL_RUN_STATUS_INVALID_ARGUMENT;
        const bool null_machine = gbl_cpu_run(NULL, &options, &output) ==
                                  GBL_RUN_STATUS_INVALID_ARGUMENT;
        const bool null_result = gbl_cpu_run(&machine, &options, NULL) ==
                                 GBL_RUN_STATUS_INVALID_ARGUMENT;

        test_case(null_options && null_machine && null_result &&
                      gbl_test_canonical_equal(&before, &machine) &&
                      gbl_test_same_instance_identity_equal(&before, &machine) &&
                      output.termination == output_before.termination &&
                      output.reason == output_before.reason &&
                      output.cycles == output_before.cycles &&
                      output.instructions == output_before.instructions,
                  "invalid run arguments preserve machine and output storage");
    }

    {
        const gbl_machine before = machine;
        const uint64_t digest_before = gbl_test_canonical_digest(&machine);
        gbl_load_result refused;

        allocator_state.fail_next_allocation = true;
        refused = gbl_load_rom(&machine, replacement, sizeof(replacement));
        test_case(refused.status == GBL_LOAD_STATUS_RESOURCE_FAILURE &&
                      refused.reason == GBL_LOAD_REASON_ALLOCATION &&
                      gbl_test_canonical_equal(&before, &machine) &&
                      gbl_test_same_instance_identity_equal(&before, &machine) &&
                      digest_before == gbl_test_canonical_digest(&machine) &&
                      gbl_test_bytes_equal(replacement, replacement_before,
                                           sizeof(replacement)),
                  "failed allocation preserves CPU state and caller bytes");
    }

    {
        const gbl_machine before = machine;
        const uint64_t digest_before = gbl_test_canonical_digest(&machine);
        const gbl_load_result refused = gbl_load_rom(&machine, image, 0u);

        test_case(refused.status == GBL_LOAD_STATUS_REFUSED &&
                      refused.reason == GBL_LOAD_REASON_ROM_ZERO &&
                      gbl_test_canonical_equal(&before, &machine) &&
                      gbl_test_same_instance_identity_equal(&before, &machine) &&
                      digest_before == gbl_test_canonical_digest(&machine) &&
                      gbl_test_bytes_equal(image, image_before,
                                           sizeof(image)),
                  "refused ROM load preserves every persistent CPU field");
    }

    {
        gbl_machine no_rom = { 0 };
        cpu_test_allocator_state no_rom_allocator_state = { 0 };
        const gbl_run_options options = {
            .cycle_budget = 2u,
            .unit_limit = 0u,
            .category_mask = 0u,
            .trace_buffer = NULL
        };
        const gbl_run_result output_before = {
            GBL_RUN_PROGRESS, GBL_RUN_REASON_UNIT_LIMIT, 77u, 88u, 99u, 111u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        const bool initialized = machine_initialize(&no_rom,
                                                    &no_rom_allocator_state);

        if (initialized) {
            const gbl_machine before = no_rom;
            gbl_run_result output = output_before;
            const gbl_run_status status =
                gbl_cpu_run(&no_rom, &options, &output);

            test_case(status == GBL_RUN_STATUS_INVALID_ARGUMENT &&
                          gbl_test_canonical_equal(&before, &no_rom) &&
                          gbl_test_same_instance_identity_equal(&before,
                                                               &no_rom) &&
                          output.termination == output_before.termination &&
                          output.reason == output_before.reason &&
                          output.cycles == output_before.cycles &&
                          output.instructions == output_before.instructions,
                      "run without a loaded ROM is refused without effects");
            gbl_machine_dispose(&no_rom);
        } else {
            test_case(false,
                      "run without a loaded ROM is refused without effects");
        }
    }

    {
        uint8_t second_image[TEST_IMAGE_SIZE];
        gbl_machine first = { 0 };
        gbl_machine second = { 0 };
        gbl_run_result first_result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        bool first_loaded;
        bool second_loaded;
        bool first_ran;
        const uint64_t first_cycle_budget = UINT64_C(64);

        make_program(second_image);
        first_loaded = machine_load(&first, image);
        second_loaded = machine_load(&second, second_image);
        first_ran = first_loaded &&
                    run_units(&first, first_cycle_budget, 2u, &first_result);
        test_case(first_loaded && second_loaded && first_ran &&
                      first_result.termination == GBL_RUN_PROGRESS &&
                      first_result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                      first_result.cycles > 3u &&
                      first.cpu.r0_7[0] == UINT32_C(0x08000008) &&
                      first.master_cycles == first_result.cycles &&
                      gbl_test_cpu_is_direct_start(&second.cpu) &&
                      second.master_cycles == 0u,
                  "CPU state remains isolated between machine instances");
        gbl_machine_dispose(&first);
        gbl_machine_dispose(&second);
    }
    gbl_machine_dispose(&machine);
}

static void test_tracer(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    bool ran;

    make_program(image);
    loaded = machine_load(&machine, image);
    if (!loaded) {
        test_case(false, "empty refill fetches two instructions through bus");
        test_case(false, "MOV reads architectural PC and updates latch");
        test_case(false, "B refills the target and discards the stale slot");
        test_case(false, "target marker executes after branch refill");
        return;
    }

    ran = run_units(&machine, 14u, 1u, &result);
    test_case(ran && result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.cycles == 14u && result.instructions == 0u &&
                  machine.master_cycles == 14u &&
                  machine.cpu.pipeline[0].address == UINT32_C(0x08000000) &&
                  machine.cpu.pipeline[0].opcode == TEST_MOV_R0_PC &&
                  machine.cpu.pipeline[1].address == UINT32_C(0x08000004) &&
                  machine.cpu.pipeline[1].opcode ==
                      TEST_BRANCH_TO_08000010 &&
                  machine.open_bus == TEST_BRANCH_TO_08000010 &&
                  machine.cpu.next_fetch_sequential,
              "empty refill fetches two WS0 words for fourteen cycles and latches bus data");

    ran = run_units(&machine, 6u, 1u, &result);
    test_case(ran && result.termination == GBL_RUN_PROGRESS &&
                  result.cycles == 6u && result.instructions == 1u &&
                  machine.cpu.r0_7[0] == UINT32_C(0x08000008) &&
                  machine.cpu.execution_address == UINT32_C(0x08000004) &&
                  machine.open_bus == TEST_MOV_R1_R0,
              "MOV r0,pc observes address plus eight through the sequential bus fetch");

    ran = run_units(&machine, 14u, 1u, &result);
    test_case(ran && result.termination == GBL_RUN_PROGRESS &&
                  result.cycles == 14u && result.instructions == 1u &&
                  machine.cpu.execution_address == UINT32_C(0x08000010) &&
                  machine.cpu.pipeline[0].address == UINT32_C(0x08000010) &&
                  machine.cpu.pipeline[0].opcode == TEST_MOV_R2_R0 &&
                  machine.cpu.r0_7[1] == 0u,
              "B uses a fourteen-cycle WS0 target refill and discards the stale sequential slot");

    ran = run_units(&machine, 6u, 1u, &result);
    test_case(ran && result.instructions == 1u &&
                  machine.cpu.r0_7[1] == 0u &&
                  machine.cpu.r0_7[2] == UINT32_C(0x08000008),
              "target marker executes while the stale marker remains untouched");
    gbl_machine_dispose(&machine);
}

static void test_exceptions(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool loaded;
    bool exact;

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xEF000000)); /* SWI #0 */
    write_word(image, 0x04u, UINT32_C(0xE3A0002A));
    write_word(image, 0x08u, UINT32_C(0xE3A00063)); /* absent BIOS vector */
    loaded = machine_load(&machine, image);
    test_case(loaded, "SWI test image loads through the canonical ROM bus");
    if (!loaded) {
        return;
    }

    {
        gbl_machine short_machine = { 0 };
        gbl_run_result short_result;
        const bool short_loaded = machine_load(&short_machine, image);
        if (short_loaded) {
            short_machine.cpu.cpsr = TEST_CPSR_SYSTEM;
        }
        const bool short_run = short_loaded &&
            run_units(&short_machine, UINT64_C(14), 0u, &short_result);

        test_case(short_run &&
                      short_result.termination == GBL_RUN_TIMEOUT &&
                      short_result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
                      short_result.cycles == UINT64_C(14) &&
                      short_machine.master_cycles == UINT64_C(14) &&
                      short_machine.cpu.cpsr == TEST_CPSR_SYSTEM &&
                      short_machine.cpu.svc_r13_14[1] == 0u &&
                      short_machine.cpu.spsr[2] == 0u &&
                      !short_machine.cpu.stopped &&
                      short_machine.cpu.last_exception.kind ==
                          GBL_EXCEPTION_NONE,
                  "one-short cycle budget leaves the SWI entry uncommitted");
        gbl_machine_dispose(&short_machine);
    }

    machine.cpu.cpsr = UINT32_C(0xA000001F); /* N/C, System, F clear */
    exact = run_units(&machine, UINT64_C(15), 0u, &result);
    test_case(exact && result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.cycles == UINT64_C(15) &&
                  result.instructions == UINT64_C(1) &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_SWI_NO_BIOS,
              "ARM SWI consumes its internal entry cycle and stops as guest");
    test_case(machine.cpu.cpsr == UINT32_C(0xA0000093) &&
                  machine.cpu.svc_r13_14[1] == UINT32_C(0x08000004) &&
                  machine.cpu.spsr[2] == UINT32_C(0xA000001F),
              "ARM SWI saves old CPSR and current-plus-four in the SVC bank");
    test_case(machine.cpu.execution_address == UINT32_C(0x00000008) &&
                  !machine.cpu.pipeline[0].valid &&
                  !machine.cpu.pipeline[1].valid &&
                  machine.open_bus == UINT32_C(0xE3A0002A) &&
                  machine.cpu.last_exception.kind == GBL_EXCEPTION_SWI &&
                  machine.cpu.last_exception.current_address ==
                      UINT32_C(0x08000000) &&
                  machine.cpu.last_exception.next_address ==
                      UINT32_C(0x08000004) &&
                  machine.cpu.last_exception.fault_address ==
                      UINT32_C(0x08000000) &&
                  !machine.cpu.last_exception.thumb_state,
              "ARM SWI selects vector PC without fetching absent handler bytes");
    gbl_machine_dispose(&machine);
}

static void test_irq_timer_tracer(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_bus_result ie_result;
    gbl_bus_result ime_result;
    gbl_bus_result reload_result;
    gbl_bus_result control_result;
    bool loaded;
    bool configured;
    bool primed;
    bool ran;

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xE3A0002A)); /* marked instruction */
    write_word(image, 0x04u, UINT32_C(0xE3A01063)); /* must not execute */
    write_word(image, 0x08u, UINT32_C(0xE3A02011));
    loaded = machine_load(&machine, image);
    test_case(loaded, "timer IRQ tracer loads a fresh ARM image");
    if (!loaded) {
        return;
    }

    primed = run_units(&machine, UINT64_C(14), 0u, &result) &&
             result.termination == GBL_RUN_TIMEOUT &&
             result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
             result.instructions == 0u && result.cycles == UINT64_C(14);
    ie_result = gbl_bus_write(&machine, UINT32_C(0x04000200), 2u,
                              GBL_BUS_CLASS_NONSEQUENTIAL,
                              UINT32_C(1) << 3u);
    ime_result = gbl_bus_write(&machine, UINT32_C(0x04000208), 2u,
                               GBL_BUS_CLASS_NONSEQUENTIAL, 1u);
    reload_result = gbl_bus_write(&machine, UINT32_C(0x04000100), 2u,
                                  GBL_BUS_CLASS_NONSEQUENTIAL,
                                  UINT32_C(0xFFFD));
    control_result = gbl_bus_write(&machine, UINT32_C(0x04000102), 2u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT32_C(0x00C0));
    configured = primed && ie_result.status == GBL_BUS_STATUS_OK &&
                 ime_result.status == GBL_BUS_STATUS_OK &&
                 reload_result.status == GBL_BUS_STATUS_OK &&
                 control_result.status == GBL_BUS_STATUS_OK &&
                 gbl_cpu_set_cpsr(&machine, TEST_CPSR_SYSTEM) ==
                     GBL_CPU_STATUS_OK;
    test_case(configured,
              "timer IRQ tracer configures Timer 0, IE, IME and CPSR through existing seams");
    if (!configured) {
        gbl_machine_dispose(&machine);
        return;
    }

    ran = run_units(&machine, UINT64_C(8), 0u, &result);
    test_case(ran &&
                  (machine.interrupt_flags & UINT16_C(0x0008)) != 0u,
              "Timer 0 overflow records its IF request through device dispatch");
    test_case(ran && result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.instructions == UINT64_C(1) &&
                  machine.cpu.retired_instructions == UINT64_C(1) &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_IRQ_NO_BIOS &&
                  machine.cpu.r0_7[0] == UINT32_C(0x2A) &&
                  machine.cpu.r0_7[1] == 0u &&
                  machine.cpu.last_exception.kind == GBL_EXCEPTION_IRQ &&
                  machine.cpu.execution_address == UINT32_C(0x00000018) &&
                  !machine.cpu.pipeline[0].valid &&
                  !machine.cpu.pipeline[1].valid,
              "timer request enters IRQ after the marked instruction and before the next marker");
    gbl_machine_dispose(&machine);
}

static void test_masked_requests(void)
{
    gbl_machine machine = { 0 };
    const gbl_cpu_exception_context context = {
        UINT32_C(0x08000000), UINT32_C(0x08000004),
        UINT32_C(0x08000000), false
    };
    gbl_cpu_status status;

    if (!machine_initialize(&machine, NULL)) {
        test_case(false, "masked IRQ request preserves state and time");
        test_case(false, "masked FIQ request preserves state and time");
        return;
    }
    machine.master_cycles = UINT64_C(17);
    machine.open_bus = UINT32_C(0xA5A55A5A);
    machine.cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000000), UINT32_C(0xE1A00000), 4u, true
    };
    machine.cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000004), UINT32_C(0xE1A01000), 4u, true
    };
    machine.cpu.next_fetch_sequential = true;
    {
        const gbl_machine before = machine;

        status = gbl_cpu_enter_exception(&machine, GBL_EXCEPTION_IRQ,
                                         &context);
        test_case(status == GBL_CPU_STATUS_MASKED &&
                      gbl_test_canonical_equal(&before, &machine),
                  "masked IRQ request preserves state and time");
        machine = before;
        status = gbl_cpu_enter_exception(&machine, GBL_EXCEPTION_FIQ,
                                         &context);
        test_case(status == GBL_CPU_STATUS_MASKED &&
                      gbl_test_canonical_equal(&before, &machine),
                  "masked FIQ request preserves state and time");
    }
    gbl_machine_dispose(&machine);
}

static void test_modes(void)
{
    typedef struct mode_case {
        uint32_t mode;
        uint32_t expected_r8;
        uint32_t expected_r13;
        uint32_t expected_r14;
        uint32_t expected_spsr;
        gbl_cpu_status spsr_status;
    } mode_case;
    static const mode_case cases[] = {
        { TEST_CPSR_USER, 0x11000000u, 0x11000005u, 0x11000006u,
          0xA8000000u, GBL_CPU_STATUS_SPSR_ABSENT },
        { TEST_CPSR_FIQ, 0x22000000u, 0x22000005u, 0x22000006u,
          0xA8000000u, GBL_CPU_STATUS_OK },
        { TEST_CPSR_IRQ, 0x11000000u, 0x33000000u, 0x33000001u,
          0xA8000001u, GBL_CPU_STATUS_OK },
        { TEST_CPSR_SVC, 0x11000000u, 0x44000000u, 0x44000001u,
          0xA8000002u, GBL_CPU_STATUS_OK },
        { TEST_CPSR_ABT, 0x11000000u, 0x55000000u, 0x55000001u,
          0xA8000003u, GBL_CPU_STATUS_OK },
        { TEST_CPSR_UND, 0x11000000u, 0x66000000u, 0x66000001u,
          0xA8000004u, GBL_CPU_STATUS_OK },
        { TEST_CPSR_SYSTEM, 0x11000000u, 0x11000005u, 0x11000006u,
          0xA8000000u, GBL_CPU_STATUS_SPSR_ABSENT }
    };
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool loaded;
    bool registers_match = true;
    bool spsr_mapping_match = true;
    size_t index;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    for (index = 0u; index < 7u; ++index) {
        machine.cpu.usr_r8_14[index] = UINT32_C(0x11000000) +
                                       (uint32_t)index;
        machine.cpu.fiq_r8_14[index] = UINT32_C(0x22000000) +
                                       (uint32_t)index;
    }
    for (index = 0u; index < 2u; ++index) {
        machine.cpu.irq_r13_14[index] = UINT32_C(0x33000000) +
                                       (uint32_t)index;
        machine.cpu.svc_r13_14[index] = UINT32_C(0x44000000) +
                                       (uint32_t)index;
        machine.cpu.abt_r13_14[index] = UINT32_C(0x55000000) +
                                       (uint32_t)index;
        machine.cpu.und_r13_14[index] = UINT32_C(0x66000000) +
                                       (uint32_t)index;
    }
    for (index = 0u; index < 5u; ++index) {
        machine.cpu.spsr[index] = UINT32_C(0xA8000000) +
                                 (uint32_t)index;
    }
    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint32_t spsr = UINT32_C(0xDEADBEEF);
        const bool mode_set =
            gbl_cpu_set_cpsr(&machine, cases[index].mode) ==
            GBL_CPU_STATUS_OK;
        const bool read_r8 = loaded && mode_set &&
            run_arm_instruction_in_mode(&machine, UINT32_C(0xE1A00008),
                                        cases[index].mode, &result) &&
            machine.cpu.r0_7[0] == cases[index].expected_r8;
        const bool read_r13 = loaded && mode_set &&
            run_arm_instruction_in_mode(&machine, UINT32_C(0xE1A0000D),
                                        cases[index].mode, &result) &&
            machine.cpu.r0_7[0] == cases[index].expected_r13;
        const bool read_r14 = loaded && mode_set &&
            run_arm_instruction_in_mode(&machine, UINT32_C(0xE1A0000E),
                                        cases[index].mode, &result) &&
            machine.cpu.r0_7[0] == cases[index].expected_r14;
        const gbl_cpu_status spsr_status =
            gbl_cpu_get_spsr(&machine, &spsr);

        registers_match = registers_match && read_r8 && read_r13 && read_r14;
        spsr_mapping_match = spsr_mapping_match &&
            spsr_status == cases[index].spsr_status &&
            (spsr_status == GBL_CPU_STATUS_OK
                 ? spsr == cases[index].expected_spsr
                 : spsr == UINT32_C(0xDEADBEEF));
    }
    test_case(registers_match,
              "all seven modes select shared and private physical registers");
    test_case(spsr_mapping_match,
              "exception SPSRs stay private while User and System lack one");

    {
        const gbl_machine before = machine;
        const gbl_cpu_status invalid = gbl_cpu_set_cpsr(
            &machine, UINT32_C(0x00000016));
        const gbl_cpu_status null_machine = gbl_cpu_set_cpsr(
            NULL, TEST_CPSR_SYSTEM);

        test_case(invalid == GBL_CPU_STATUS_INVALID_MODE &&
                      null_machine == GBL_CPU_STATUS_INVALID_ARGUMENT &&
                      gbl_test_canonical_equal(&before, &machine),
                  "invalid CPSR modes and null transitions preserve state");
    }

    {
        const gbl_cpu_status user_spsr = gbl_cpu_set_cpsr(
            &machine, TEST_CPSR_USER);
        uint32_t output = UINT32_C(0x12345678);
        const gbl_cpu_status absent = gbl_cpu_get_spsr(&machine, &output);

        test_case(user_spsr == GBL_CPU_STATUS_OK &&
                      absent == GBL_CPU_STATUS_SPSR_ABSENT &&
                      output == UINT32_C(0x12345678),
                  "User SPSR access is absent and leaves the output untouched");
    }

    {
        const gbl_cpu_status enter_thumb = gbl_cpu_set_cpsr(
            &machine, TEST_CPSR_SYSTEM | UINT32_C(0x00000020));
        const bool thumb_refill = enter_thumb == GBL_CPU_STATUS_OK &&
            !machine.cpu.pipeline[0].valid && !machine.cpu.pipeline[1].valid &&
            !machine.cpu.next_fetch_sequential;
        const gbl_cpu_status return_arm = gbl_cpu_set_cpsr(
            &machine, TEST_CPSR_SYSTEM);

        test_case(thumb_refill && return_arm == GBL_CPU_STATUS_OK &&
                      !machine.cpu.pipeline[0].valid &&
                      !machine.cpu.pipeline[1].valid &&
                      !machine.cpu.next_fetch_sequential,
                  "validated ARM/Thumb CPSR changes invalidate stale pipeline slots");
    }

    gbl_machine_dispose(&machine);
}

static void test_exception_matrix(void)
{
    typedef struct exception_case {
        gbl_exception_kind kind;
        gbl_cpu_exception_context context;
        uint32_t old_cpsr;
        uint32_t expected_cpsr;
        uint32_t expected_mode;
        uint32_t expected_vector;
        uint32_t expected_lr;
        size_t expected_spsr_index;
        uint32_t expected_spsr;
        gbl_cpu_stop_reason expected_stop;
    } exception_case;
    static const exception_case cases[] = {
        { GBL_EXCEPTION_UNDEFINED,
          { 0x08000100u, 0x08000104u, 0x08000200u, false },
          0xA000005Fu, 0xA00000DBu, TEST_CPSR_UND, 4u, 0x08000104u, 4u,
          0xA000005Fu, GBL_CPU_STOP_UNDEFINED_NO_BIOS },
        { GBL_EXCEPTION_UNDEFINED,
          { 0x08000102u, 0x08000104u, 0x08000202u, true },
          0xA000007Fu, 0xA00000DBu, TEST_CPSR_UND, 4u, 0x08000104u, 4u,
          0xA000007Fu, GBL_CPU_STOP_UNDEFINED_NO_BIOS },
        { GBL_EXCEPTION_RESET,
          { 0x08000100u, 0x08000104u, 0x08000200u, false },
          0xA000005Fu, 0xA00000D3u, TEST_CPSR_SVC, 0u, 0u, 2u, 0u,
          GBL_CPU_STOP_RESET_NO_BIOS },
        { GBL_EXCEPTION_SWI,
          { 0x08000102u, 0x08000104u, 0x08000202u, true },
          0xA000007Fu, 0xA00000D3u, TEST_CPSR_SVC, 8u, 0x08000104u, 2u,
          0xA000007Fu, GBL_CPU_STOP_SWI_NO_BIOS },
        { GBL_EXCEPTION_PREFETCH_ABORT,
          { 0x08000100u, 0x08000104u, 0x08000200u, false },
          0xA000005Fu, 0xA00000D7u, TEST_CPSR_ABT, 12u, 0x08000204u, 3u,
          0xA000005Fu, GBL_CPU_STOP_PREFETCH_ABORT_NO_BIOS },
        { GBL_EXCEPTION_PREFETCH_ABORT,
          { 0x08000102u, 0x08000104u, 0x08000202u, true },
          0xA000007Fu, 0xA00000D7u, TEST_CPSR_ABT, 12u, 0x08000206u, 3u,
          0xA000007Fu, GBL_CPU_STOP_PREFETCH_ABORT_NO_BIOS },
        { GBL_EXCEPTION_DATA_ABORT,
          { 0x08000100u, 0x08000104u, 0x08000200u, false },
          0xA000005Fu, 0xA00000D7u, TEST_CPSR_ABT, 16u, 0x08000208u, 3u,
          0xA000005Fu, GBL_CPU_STOP_DATA_ABORT_NO_BIOS },
        { GBL_EXCEPTION_DATA_ABORT,
          { 0x08000102u, 0x08000104u, 0x08000202u, true },
          0xA000007Fu, 0xA00000D7u, TEST_CPSR_ABT, 16u, 0x0800020Au, 3u,
          0xA000007Fu, GBL_CPU_STOP_DATA_ABORT_NO_BIOS },
        { GBL_EXCEPTION_IRQ,
          { 0x08000100u, 0x08000104u, 0x08000200u, false },
          0xA000005Fu, 0xA00000D2u, TEST_CPSR_IRQ, 24u, 0x08000108u, 1u,
          0xA000005Fu, GBL_CPU_STOP_IRQ_NO_BIOS },
        { GBL_EXCEPTION_IRQ,
          { 0x08000102u, 0x08000104u, 0x08000202u, true },
          0xA000007Fu, 0xA00000D2u, TEST_CPSR_IRQ, 24u, 0x08000108u, 1u,
          0xA000007Fu, GBL_CPU_STOP_IRQ_NO_BIOS },
        { GBL_EXCEPTION_FIQ,
          { 0x08000100u, 0x08000104u, 0x08000200u, false },
          0xA000001Fu, 0xA00000D1u, TEST_CPSR_FIQ, 28u, 0x08000108u, 0u,
          0xA000001Fu, GBL_CPU_STOP_FIQ_NO_BIOS },
        { GBL_EXCEPTION_FIQ,
          { 0x08000102u, 0x08000104u, 0x08000202u, true },
          0xA000003Fu, 0xA00000D1u, TEST_CPSR_FIQ, 28u, 0x08000108u, 0u,
          0xA000003Fu, GBL_CPU_STOP_FIQ_NO_BIOS },
        { GBL_EXCEPTION_COPROCESSOR,
          { 0x08000100u, 0x08000104u, 0x08000200u, false },
          0xA000005Fu, 0xA00000DBu, TEST_CPSR_UND, 4u, 0x08000104u, 4u,
          0xA000005Fu, GBL_CPU_STOP_COPROCESSOR_NO_BIOS }
    };
    bool every_entry_correct = true;
    size_t case_index;

    for (case_index = 0u;
         case_index < sizeof(cases) / sizeof(cases[0]); ++case_index) {
        gbl_machine machine = { 0 };
        const exception_case *item = &cases[case_index];
        bool entry_correct = machine_initialize(&machine, NULL);

        if (entry_correct) {
            entry_correct = gbl_machine_advance_to(
                &machine, machine.master_cycles) == GBL_TIME_STATUS_OK;
        }

        if (entry_correct) {
            machine.cpu.cpsr = item->old_cpsr;
            machine.master_cycles = UINT64_C(17);
            machine.open_bus = UINT32_C(0xA5A55A5A);
            machine.cpu.retired_instructions = UINT64_C(23);
            machine.cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
                item->context.current_address,
                UINT32_C(0xE1A00000),
                item->context.thumb_state ? 2u : 4u,
                true
            };
            machine.cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
                item->context.next_address,
                UINT32_C(0xE1A01000),
                item->context.thumb_state ? 2u : 4u,
                true
            };
            machine.cpu.next_fetch_sequential = true;
            machine.cpu.und_r13_14[1] = UINT32_C(0xA1A1A1A1);
            machine.cpu.svc_r13_14[1] = UINT32_C(0xB2B2B2B2);
            machine.cpu.abt_r13_14[1] = UINT32_C(0xC3C3C3C3);
            machine.cpu.irq_r13_14[1] = UINT32_C(0xD4D4D4D4);
            machine.cpu.fiq_r8_14[6] = UINT32_C(0xE5E5E5E5);
            entry_correct =
                gbl_cpu_enter_exception(&machine, item->kind,
                                        &item->context) ==
                    GBL_CPU_STATUS_OK &&
                machine.cpu.cpsr == item->expected_cpsr &&
                machine.cpu.execution_address == item->expected_vector &&
                machine.cpu.stop_reason == item->expected_stop &&
                machine.cpu.stopped &&
                machine.cpu.retired_instructions == UINT64_C(23) &&
                machine.master_cycles == UINT64_C(18) &&
                machine.open_bus == UINT32_C(0xA5A55A5A) &&
                !machine.cpu.pipeline[0].valid &&
                !machine.cpu.pipeline[1].valid &&
                !machine.cpu.next_fetch_sequential &&
                machine.cpu.spsr[item->expected_spsr_index] ==
                    item->expected_spsr &&
                machine.cpu.last_exception.kind == item->kind &&
                machine.cpu.last_exception.current_address ==
                    item->context.current_address &&
                machine.cpu.last_exception.next_address ==
                    item->context.next_address &&
                machine.cpu.last_exception.fault_address ==
                    item->context.fault_address &&
                machine.cpu.last_exception.thumb_state ==
                    item->context.thumb_state;
            switch (item->expected_mode) {
            case TEST_CPSR_FIQ:
                entry_correct = entry_correct &&
                    machine.cpu.fiq_r8_14[6] == item->expected_lr;
                break;
            case TEST_CPSR_IRQ:
                entry_correct = entry_correct &&
                    machine.cpu.irq_r13_14[1] == item->expected_lr;
                break;
            case TEST_CPSR_SVC:
                entry_correct = entry_correct &&
                    machine.cpu.svc_r13_14[1] == item->expected_lr;
                break;
            case TEST_CPSR_ABT:
                entry_correct = entry_correct &&
                    machine.cpu.abt_r13_14[1] == item->expected_lr;
                break;
            case TEST_CPSR_UND:
                entry_correct = entry_correct &&
                    machine.cpu.und_r13_14[1] == item->expected_lr;
                break;
            default:
                entry_correct = false;
                break;
            }
        }
        every_entry_correct = every_entry_correct && entry_correct;
        gbl_machine_dispose(&machine);
    }
    test_case(every_entry_correct,
              "ARM and Thumb exceptions use exact address bases, masks, SPSRs, banks and vectors");
}

static void test_exception_refusals(void)
{
    gbl_machine machine = { 0 };
    const gbl_cpu_exception_context valid = {
        UINT32_C(0x08000000), UINT32_C(0x08000004),
        UINT32_C(0x08000000), false
    };
    gbl_cpu_exception_context invalid = valid;
    bool initialized;

    initialized = machine_initialize(&machine, NULL);
    if (!initialized) {
        test_case(false, "invalid exception contexts preserve state");
        test_case(false, "invalid kinds, nulls and cycle overflow refuse cleanly");
        return;
    }
    machine.cpu.cpsr = TEST_CPSR_SYSTEM;
    machine.master_cycles = UINT64_C(19);
    machine.open_bus = UINT32_C(0xA5A55A5A);
    machine.cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        valid.current_address, UINT32_C(0xE1A00000), 4u, true
    };
    machine.cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        valid.next_address, UINT32_C(0xE1A01000), 4u, true
    };
    machine.cpu.next_fetch_sequential = true;
    {
        const gbl_machine before = machine;
        gbl_cpu_status status;

        invalid.current_address += 2u;
        status = gbl_cpu_enter_exception(&machine, GBL_EXCEPTION_SWI,
                                         &invalid);
        test_case(status == GBL_CPU_STATUS_INVALID_CONTEXT &&
                      gbl_test_canonical_equal(&before, &machine),
                  "invalid exception contexts preserve state and time");

        status = gbl_cpu_enter_exception(
            &machine, (gbl_exception_kind)99, &valid);
        const bool invalid_kind = status ==
            GBL_CPU_STATUS_INVALID_EXCEPTION &&
            gbl_test_canonical_equal(&before, &machine);
        status = gbl_cpu_enter_exception(&machine, GBL_EXCEPTION_SWI, NULL);
        const bool null_context = status == GBL_CPU_STATUS_INVALID_ARGUMENT &&
            gbl_test_canonical_equal(&before, &machine);
        test_case(invalid_kind && null_context,
                  "invalid exception kinds and null contexts refuse without effects");
    }
    machine_set_synthetic_cpu_clock(&machine, UINT64_MAX);
    {
        const gbl_machine before_overflow = machine;
        const gbl_cpu_status status = gbl_cpu_enter_exception(
            &machine, GBL_EXCEPTION_SWI, &valid);

        test_case(status == GBL_CPU_STATUS_COUNTER_OVERFLOW &&
                      gbl_test_canonical_equal(&before_overflow, &machine),
                  "exception cycle overflow is refused before CPU mutation");
    }
    gbl_machine_dispose(&machine);
}

static void test_exception_restore_and_overwrite(void)
{
    gbl_machine restored = { 0 };
    gbl_machine overwritten = { 0 };
    const gbl_cpu_exception_context first = {
        UINT32_C(0x08000100), UINT32_C(0x08000104),
        UINT32_C(0x08000100), false
    };
    const gbl_cpu_exception_context second = {
        UINT32_C(0x00000008), UINT32_C(0x0000000C),
        UINT32_C(0x00000008), false
    };
    const uint32_t original_cpsr = UINT32_C(0xA000001F);
    uint32_t saved_cpsr = 0u;
    bool restore_ok;
    bool overwrite_ok;

    restore_ok = machine_initialize(&restored, NULL);
    if (restore_ok) {
        restored.cpu.cpsr = original_cpsr;
        restore_ok =
            gbl_cpu_enter_exception(&restored, GBL_EXCEPTION_SWI, &first) ==
                GBL_CPU_STATUS_OK &&
            gbl_cpu_get_spsr(&restored, &saved_cpsr) == GBL_CPU_STATUS_OK &&
            saved_cpsr == original_cpsr &&
            gbl_cpu_set_cpsr(&restored, saved_cpsr) == GBL_CPU_STATUS_OK &&
            (restored.cpu.cpsr & TEST_CPSR_MODE_MASK) == TEST_CPSR_SYSTEM &&
            (restored.cpu.cpsr & UINT32_C(0x00000020)) == 0u &&
            !restored.cpu.pipeline[0].valid &&
            !restored.cpu.pipeline[1].valid;
    }
    test_case(restore_ok,
              "saved CPSR can be restored through the validated mode transition");

    overwrite_ok = machine_initialize(&overwritten, NULL);
    if (overwrite_ok) {
        overwritten.cpu.cpsr = original_cpsr;
        overwrite_ok =
            gbl_cpu_enter_exception(&overwritten, GBL_EXCEPTION_SWI, &first) ==
                GBL_CPU_STATUS_OK &&
            overwritten.cpu.spsr[2] == original_cpsr &&
            overwritten.cpu.svc_r13_14[1] == UINT32_C(0x08000104) &&
            gbl_cpu_enter_exception(&overwritten, GBL_EXCEPTION_SWI,
                                    &second) == GBL_CPU_STATUS_OK &&
            overwritten.cpu.spsr[2] == UINT32_C(0xA0000093) &&
            overwritten.cpu.svc_r13_14[1] == UINT32_C(0x0000000C) &&
            overwritten.cpu.last_exception.current_address == 8u &&
            overwritten.master_cycles == UINT64_C(2);
    }
    test_case(overwrite_ok,
              "a repeated same-mode exception overwrites its own SPSR and LR bank");
    gbl_machine_dispose(&restored);
    gbl_machine_dispose(&overwritten);
}

static bool run_guest_exception_case(bool thumb, uint32_t opcode,
                                     gbl_exception_kind kind,
                                     gbl_cpu_stop_reason stop_reason,
                                     uint32_t vector, uint32_t link_register)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    gbl_trace_record records[8];
    gbl_trace_buffer trace = { records, 8u, 0u, 17u };
    const uint32_t marker = UINT32_C(0xE3A0005A);
    bool loaded;
    bool ran;

    make_empty_image(image);
    if (thumb) {
        write_halfword(image, 0u, (uint16_t)opcode);
        write_halfword(image, 2u, UINT16_C(0x46C0));
    } else {
        write_word(image, 0u, opcode);
        write_word(image, 4u, marker);
    }
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.cpsr = TEST_CPSR_SYSTEM |
            (thumb ? UINT32_C(0x00000020) : 0u);
    }
    /* Leave room for a broken stop latch to fetch from the absent vector. */
    ran = loaded && run_traced_units(&machine, UINT64_C(32), 0u,
        GBL_TRACE_CATEGORY_MASK, &trace, &result);
    if (!ran) {
        gbl_machine_dispose(&machine);
        return false;
    }
    {
        const uint32_t expected_current = UINT32_C(0x08000000);
        const uint32_t expected_next = expected_current +
            (thumb ? UINT32_C(2) : UINT32_C(4));
        const bool observed = result.termination == GBL_RUN_STOPPED &&
            result.reason == GBL_RUN_REASON_GUEST_STOP &&
            result.cycles == (thumb ? UINT64_C(9) : UINT64_C(15)) &&
            result.instructions == UINT64_C(1) &&
            machine.master_cycles == result.cycles &&
            machine.cpu.execution_address == vector &&
            machine.cpu.stop_reason == stop_reason &&
            machine.cpu.last_exception.kind == kind &&
            machine.cpu.last_exception.current_address == expected_current &&
            machine.cpu.last_exception.next_address == expected_next &&
            machine.cpu.last_exception.fault_address == expected_current &&
            machine.cpu.last_exception.thumb_state == thumb &&
            trace.count == 4u &&
            records[2].category == GBL_TRACE_INSTRUCTION &&
            records[2].opcode == opcode &&
            records[3].category == GBL_TRACE_EXCEPTION &&
            records[3].opcode == opcode && records[3].exception_kind == kind &&
            !machine.cpu.pipeline[0].valid &&
            !machine.cpu.pipeline[1].valid &&
            machine.open_bus ==
                (thumb ? UINT32_C(0x46C046C0) : marker);
        const uint32_t banked_lr =
            kind == GBL_EXCEPTION_SWI ? machine.cpu.svc_r13_14[1] :
            kind == GBL_EXCEPTION_COPROCESSOR ||
                    kind == GBL_EXCEPTION_UNDEFINED
                ? machine.cpu.und_r13_14[1]
                : 0u;
        const bool link_matches =
            (kind == GBL_EXCEPTION_SWI ||
             kind == GBL_EXCEPTION_COPROCESSOR ||
             kind == GBL_EXCEPTION_UNDEFINED) &&
            banked_lr == link_register;

        gbl_machine_dispose(&machine);
        return observed && link_matches;
    }
}

static void test_no_bios(void)
{
    const bool swi_and_undefined =
        run_guest_exception_case(false, UINT32_C(0xEF000042),
                                 GBL_EXCEPTION_SWI,
                                 GBL_CPU_STOP_SWI_NO_BIOS, 8u,
                                 UINT32_C(0x08000004)) &&
        run_guest_exception_case(true, UINT32_C(0x0000DF42),
                                 GBL_EXCEPTION_SWI,
                                 GBL_CPU_STOP_SWI_NO_BIOS, 8u,
                                 UINT32_C(0x08000002)) &&
        run_guest_exception_case(false, UINT32_C(0xE7F000F0),
                                 GBL_EXCEPTION_UNDEFINED,
                                 GBL_CPU_STOP_UNDEFINED_NO_BIOS, 4u,
                                 UINT32_C(0x08000004)) &&
        run_guest_exception_case(true, UINT32_C(0x0000DE00),
                                 GBL_EXCEPTION_UNDEFINED,
                                 GBL_CPU_STOP_UNDEFINED_NO_BIOS, 4u,
                                 UINT32_C(0x08000002));
    const bool coprocessor_groups =
        run_guest_exception_case(false, UINT32_C(0xEC000000),
                                 GBL_EXCEPTION_COPROCESSOR,
                                 GBL_CPU_STOP_COPROCESSOR_NO_BIOS, 4u,
                                 UINT32_C(0x08000004)) &&
        run_guest_exception_case(false, UINT32_C(0xEE000000),
                                 GBL_EXCEPTION_COPROCESSOR,
                                 GBL_CPU_STOP_COPROCESSOR_NO_BIOS, 4u,
                                 UINT32_C(0x08000004)) &&
        run_guest_exception_case(false, UINT32_C(0xEE000010),
                                 GBL_EXCEPTION_COPROCESSOR,
                                 GBL_CPU_STOP_COPROCESSOR_NO_BIOS, 4u,
                                 UINT32_C(0x08000004));

    test_case(swi_and_undefined,
              "ARM and Thumb SWI/undefined guests stop with named BIOS-none causes");
    test_case(coprocessor_groups,
              "coprocessor load/store/data/register groups enter UND then stop");
}

static void test_budget(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;

    make_program(image);
    loaded = machine_load(&machine, image);
    if (!loaded) {
        test_case(false, "one-cycle refill refusal leaves the initial state untouched");
        test_case(false, "zero cycle budget performs no work");
        test_case(false, "one-short MOV boundary leaves state untouched");
        test_case(false, "one-short branch refill leaves state untouched");
        test_case(false, "exact-fit branch commits once");
        test_case(false, "clock overflow is rejected before a refill");
        test_case(false, "retired-instruction overflow is rejected before MOV");
        test_case(false, "fetch extent overflow is refused without bus effects");
        test_case(false, "clock at UINT64_MAX refuses the next fetch atomically");
        return;
    }

    {
        const gbl_machine before = machine;
        const uint64_t digest = gbl_test_canonical_digest(&machine);
        const bool ran = run_units(&machine, 1u, 0u, &result);

        test_case(ran && result.termination == GBL_RUN_TIMEOUT &&
                      result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
                      result.cycles == 0u && result.instructions == 0u &&
                      gbl_test_canonical_equal(&before, &machine) &&
                      digest == gbl_test_canonical_digest(&machine),
                  "one-cycle refill refusal leaves the initial state untouched");
    }

    {
        const gbl_machine before = machine;
        const bool ran = run_units(&machine, 0u, 0u, &result);

        test_case(ran && result.termination == GBL_RUN_TIMEOUT &&
                      result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
                      result.cycles == 0u && result.instructions == 0u &&
                      gbl_test_canonical_equal(&before, &machine),
                  "zero cycle budget performs no work");
    }

    (void)run_units(&machine, 14u, 1u, &result);
    {
        const gbl_machine before = machine;
        const bool ran = run_units(&machine, 0u, 1u, &result);

        test_case(ran && result.termination == GBL_RUN_TIMEOUT &&
                      result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
                      result.cycles == 0u && result.instructions == 0u &&
                      gbl_test_canonical_equal(&before, &machine),
                  "one-short MOV boundary leaves state untouched");
    }

    (void)run_units(&machine, 6u, 1u, &result);
    {
        const gbl_machine before = machine;
        const bool ran = run_units(&machine, 1u, 1u, &result);

        test_case(ran && result.termination == GBL_RUN_TIMEOUT &&
                      result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
                      result.cycles == 0u && result.instructions == 0u &&
                      gbl_test_canonical_equal(&before, &machine),
                  "one-short branch refill leaves state untouched");
    }
    {
        const bool ran = run_units(&machine, 14u, 1u, &result);

        test_case(ran && result.termination == GBL_RUN_PROGRESS &&
                      result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                      result.cycles == 14u && result.instructions == 1u &&
                      machine.cpu.retired_instructions == 2u &&
                      machine.cpu.execution_address == UINT32_C(0x08000010),
                  "exact-fit branch commits once with its fourteen-cycle WS0 refill");
    }
    gbl_machine_dispose(&machine);

    {
        uint8_t overflow_image[TEST_IMAGE_SIZE];
        gbl_machine overflow_machine = { 0 };
        bool overflow_loaded;

        make_program(overflow_image);
        overflow_loaded = machine_load(&overflow_machine, overflow_image);
        if (overflow_loaded) {
            machine_set_synthetic_cpu_clock(
                &overflow_machine, UINT64_MAX - UINT64_C(1));
            {
                const gbl_machine overflow_before = overflow_machine;
                const bool ran =
                    run_units(&overflow_machine, 2u, 0u, &result);

                test_case(ran && result.termination == GBL_RUN_STOPPED &&
                              result.reason ==
                                  GBL_RUN_REASON_COUNTER_OVERFLOW &&
                              result.cycles == 0u &&
                              gbl_test_canonical_equal(&overflow_before,
                                                       &overflow_machine),
                          "clock overflow is rejected before a refill");
            }
            machine_set_synthetic_cpu_clock(
                &overflow_machine, UINT64_MAX - UINT64_C(14));
            {
                const bool exact_ran =
                    run_units(&overflow_machine, 14u, 1u, &result);
                const gbl_machine at_limit = overflow_machine;
                const bool refused_at_limit =
                    run_units(&overflow_machine, 1u, 1u, &result);

                test_case(exact_ran &&
                              at_limit.master_cycles == UINT64_MAX &&
                              result.termination == GBL_RUN_STOPPED &&
                              result.reason ==
                                  GBL_RUN_REASON_COUNTER_OVERFLOW &&
                              result.cycles == 0u && refused_at_limit &&
                              gbl_test_canonical_equal(&at_limit,
                                                       &overflow_machine),
                          "clock at UINT64_MAX refuses the next fetch atomically");
            }
            overflow_machine.cpu.pipeline[0].valid = true;
            overflow_machine.cpu.pipeline[0].address =
                UINT32_C(0x08000000);
            overflow_machine.cpu.pipeline[0].opcode = TEST_MOV_R0_PC;
            overflow_machine.cpu.pipeline[0].width = 4u;
            overflow_machine.cpu.pipeline[1].valid = true;
            overflow_machine.cpu.pipeline[1].address =
                UINT32_C(0x08000004);
            overflow_machine.cpu.pipeline[1].opcode = TEST_BRANCH_TO_08000010;
            overflow_machine.cpu.pipeline[1].width = 4u;
            overflow_machine.cpu.next_fetch_sequential = true;
            overflow_machine.cpu.retired_instructions = UINT64_MAX;
            {
                const gbl_machine retired_before = overflow_machine;
                const bool ran =
                    run_units(&overflow_machine, 1u, 0u, &result);

                test_case(ran && result.termination == GBL_RUN_STOPPED &&
                              result.reason ==
                                  GBL_RUN_REASON_COUNTER_OVERFLOW &&
                              result.instructions == 0u &&
                              gbl_test_canonical_equal(&retired_before,
                                                       &overflow_machine),
                          "retired-instruction overflow is rejected before MOV");
            }
            overflow_machine.cpu = (gbl_cpu_state){ 0 };
            overflow_machine.cpu.cpsr = UINT32_C(0x000000DF);
            overflow_machine.cpu.execution_address = UINT32_MAX - 3u;
            overflow_machine.master_cycles = 0u;
            {
                const gbl_machine extent_before = overflow_machine;
                const bool ran = run_units(&overflow_machine, 2u, 0u, &result);

                test_case(ran && result.termination == GBL_RUN_STOPPED &&
                              result.reason ==
                                  GBL_RUN_REASON_INVALID_CPU_STATE &&
                              result.cycles == 0u &&
                              gbl_test_canonical_equal(&extent_before,
                                                       &overflow_machine),
                          "fetch extent overflow is refused without bus effects");
            }
            gbl_machine_dispose(&overflow_machine);
        } else {
            test_case(false, "clock overflow is rejected before a refill");
            test_case(false, "retired-instruction overflow is rejected before MOV");
            test_case(false, "fetch extent overflow is refused without bus effects");
        }
    }
}

static void test_arm_adc_carry_in(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    bool ran = false;

    make_program(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[0] = 0u;
        ran = run_arm_instruction(&machine, UINT32_C(0xE2B00001),
                                  TEST_CPSR_C | TEST_CPSR_V, 6u, &result);
    }
    test_case(loaded && ran && result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == 1u &&
                  machine.cpu.r0_7[0] == UINT32_C(2) &&
                  (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_Z |
                                       TEST_CPSR_C | TEST_CPSR_V)) == 0u,
              "ADC incorporates CPSR carry-in in the actual register and NZCV result");
    gbl_machine_dispose(&machine);
}

typedef struct arm_alu_test_vector {
    const char *description;
    uint32_t opcode;
    uint32_t left;
    uint32_t right;
    uint32_t initial_flags;
    uint32_t expected_result;
    uint32_t expected_flags;
    uint32_t flag_mask;
    bool writes_r2;
} arm_alu_test_vector;

static void test_arm_alu_vectors(void)
{
    static const uint32_t nzcv = TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C |
                                 TEST_CPSR_V;
    static const uint32_t nzc = TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C;
    static const arm_alu_test_vector vectors[] = {
        { "ANDS result and logical flag mask", UINT32_C(0xE0112003),
          UINT32_C(0xF0F00FF0), UINT32_C(0x0FF0F00F), nzcv,
          UINT32_C(0x00F00000), TEST_CPSR_C, nzc, true },
        { "EORS result and logical flag mask", UINT32_C(0xE0312003),
          UINT32_C(0xF0F00FF0), UINT32_C(0x0FF0F00F), nzcv,
          UINT32_C(0xFF00FFFF), TEST_CPSR_N | TEST_CPSR_C, nzc, true },
        { "SUBS result, no-borrow carry, and overflow", UINT32_C(0xE0512003),
          UINT32_C(0x80000000), UINT32_C(1), nzcv,
          UINT32_C(0x7FFFFFFF), TEST_CPSR_C | TEST_CPSR_V, nzcv, true },
        { "RSBS operand order, borrow, and overflow", UINT32_C(0xE0712003),
          UINT32_C(0x80000000), UINT32_C(0), nzcv,
          UINT32_C(0x80000000), TEST_CPSR_N | TEST_CPSR_V, nzcv, true },
        { "ADDS result and signed overflow", UINT32_C(0xE0912003),
          UINT32_C(0x7FFFFFFF), UINT32_C(1), nzcv,
          UINT32_C(0x80000000), TEST_CPSR_N | TEST_CPSR_V, nzcv, true },
        { "ADCS includes carry-in", UINT32_C(0xE0B12003),
          UINT32_C(0x7FFFFFFF), UINT32_C(0), nzcv,
          UINT32_C(0x80000000), TEST_CPSR_N | TEST_CPSR_V, nzcv, true },
        { "SBCS subtracts borrow when carry is clear", UINT32_C(0xE0D12003),
          UINT32_C(0x80000000), UINT32_C(0x7FFFFFFF),
          TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_V, UINT32_C(0),
          TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V, nzcv, true },
        { "RSCS reverses operands and includes borrow", UINT32_C(0xE0F12003),
          UINT32_C(0x80000000), UINT32_C(0x7FFFFFFF),
          TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_V, UINT32_C(0xFFFFFFFE),
          TEST_CPSR_N | TEST_CPSR_V, nzcv, true },
        { "TST updates flags without a destination", UINT32_C(0xE1110003),
          UINT32_C(0x80000000), UINT32_C(0x80000000), nzcv,
          UINT32_C(0x80000000), TEST_CPSR_N | TEST_CPSR_C, nzc, false },
        { "TEQ updates flags without a destination", UINT32_C(0xE1310003),
          UINT32_C(0x80000000), UINT32_C(0x80000000), nzcv,
          UINT32_C(0), TEST_CPSR_Z | TEST_CPSR_C, nzc, false },
        { "CMP updates arithmetic flags without a destination",
          UINT32_C(0xE1510003), UINT32_C(0x80000000),
          UINT32_C(0x80000000), nzcv, UINT32_C(0),
          TEST_CPSR_Z | TEST_CPSR_C, nzcv, false },
        { "CMN updates arithmetic flags without a destination",
          UINT32_C(0xE1710003), UINT32_C(0x7FFFFFFF), UINT32_C(1), nzcv,
          UINT32_C(0x80000000), TEST_CPSR_N | TEST_CPSR_V, nzcv, false },
        { "ORRS result and logical flag mask", UINT32_C(0xE1912003),
          UINT32_C(0x0000F0F0), UINT32_C(0xF000000F), nzcv,
          UINT32_C(0xF000F0FF), TEST_CPSR_N | TEST_CPSR_C, nzc, true },
        { "MOVS result and logical flag mask", UINT32_C(0xE1B02003),
          UINT32_C(0), UINT32_C(0), nzcv, UINT32_C(0),
          TEST_CPSR_Z | TEST_CPSR_C, nzc, true },
        { "BICS result and logical flag mask", UINT32_C(0xE1D12003),
          UINT32_C(0xFFFF0000), UINT32_C(0xFF00FF00), nzcv,
          UINT32_C(0x00FF0000), TEST_CPSR_C, nzc, true },
        { "MVNS result and logical flag mask", UINT32_C(0xE1F02003),
          UINT32_C(0), UINT32_MAX, nzcv, UINT32_C(0),
          TEST_CPSR_Z | TEST_CPSR_C, nzc, true }
    };
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    bool loaded;
    size_t index;

    make_program(image);
    loaded = machine_load(&machine, image);
    for (index = 0u; index < sizeof(vectors) / sizeof(vectors[0]); ++index) {
        const arm_alu_test_vector *vector = &vectors[index];
        const uint32_t sentinel = UINT32_C(0x13579BDF);
        gbl_run_result result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        bool ran = false;
        bool registers_match;
        bool flags_match;

        machine.cpu.r0_7[0] = sentinel;
        machine.cpu.r0_7[1] = vector->left;
        machine.cpu.r0_7[2] = sentinel;
        machine.cpu.r0_7[3] = vector->right;
        if (loaded) {
            ran = run_arm_instruction(&machine, vector->opcode,
                                      vector->initial_flags, 6u, &result);
        }
        registers_match = machine.cpu.r0_7[0] == sentinel &&
                          machine.cpu.r0_7[1] == vector->left &&
                          machine.cpu.r0_7[3] == vector->right &&
                          (vector->writes_r2
                               ? machine.cpu.r0_7[2] ==
                                     vector->expected_result
                               : machine.cpu.r0_7[2] == sentinel);
        flags_match =
            (machine.cpu.cpsr & vector->flag_mask) ==
                vector->expected_flags &&
            (machine.cpu.cpsr & nzcv & ~vector->flag_mask) ==
                (vector->initial_flags & nzcv & ~vector->flag_mask);
        test_case(loaded && ran &&
                      result.termination == GBL_RUN_PROGRESS &&
                      result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                      result.instructions == 1u && result.cycles == 6u &&
                      result.bus_cycles == 6u && result.internal_cycles == 0u &&
                      registers_match && flags_match,
                  vector->description);
    }
    gbl_machine_dispose(&machine);
}

static void test_arm_alu_without_s_preserves_flags(void)
{
    const uint32_t initial_flags = TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C |
                                   TEST_CPSR_V;
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    bool ran = false;

    make_program(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[1] = UINT32_C(1);
        machine.cpu.r0_7[2] = UINT32_C(0xA5A5A5A5);
        machine.cpu.r0_7[3] = UINT32_C(2);
        ran = run_arm_instruction(&machine, UINT32_C(0xE0812003),
                                  initial_flags, 6u, &result);
    }
    test_case(loaded && ran && result.instructions == 1u &&
                  machine.cpu.r0_7[2] == UINT32_C(3) &&
                  (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_Z |
                                       TEST_CPSR_C | TEST_CPSR_V)) ==
                      initial_flags,
              "ADD without S preserves all four status flags");
    gbl_machine_dispose(&machine);
}

typedef struct arm_multiply_unsigned_test_vector {
    const char *description;
    uint32_t opcode;
    uint32_t r1;
    uint32_t r2;
    uint32_t r3;
    uint32_t r4;
    uint32_t initial_flags;
    uint32_t expected_r2;
    uint32_t expected_r4;
    uint32_t expected_flags;
} arm_multiply_unsigned_test_vector;

static void test_multiply_unsigned(void)
{
    static const uint32_t nzcv = TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C |
                                 TEST_CPSR_V;
    static const arm_multiply_unsigned_test_vector vectors[] = {
        { "MULS high-bit product sets N and preserves chosen C/V",
          UINT32_C(0xE0120391), UINT32_C(0x80000000), UINT32_C(0xA5A5A5A5),
          UINT32_C(1), 0u, TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V,
          UINT32_C(0x80000000), 0u, TEST_CPSR_N | TEST_CPSR_C | TEST_CPSR_V },
        { "MUL without S preserves NZCV on the all-ones low product",
          UINT32_C(0xE0020391), UINT32_MAX, 0u, UINT32_MAX, 0u, nzcv,
          UINT32_C(1), 0u, nzcv },
        { "MLAS reads the original aliased accumulator before its destination",
          UINT32_C(0xE0322391), UINT32_C(2), UINT32_MAX, UINT32_C(3), 0u,
          TEST_CPSR_N | TEST_CPSR_V, UINT32_C(5), 0u, TEST_CPSR_V },
        { "UMULLS keeps a high-bit operand unsigned in the upper product word",
          UINT32_C(0xE0942391), UINT32_MAX, 0u, UINT32_C(3), 0u,
          TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V,
          UINT32_C(0xFFFFFFFD), UINT32_C(2),
          TEST_CPSR_C | TEST_CPSR_V },
        { "UMULLS returns both words of the all-ones unsigned product",
          UINT32_C(0xE0942391), UINT32_MAX, UINT32_C(0xA5A5A5A5),
          UINT32_MAX, UINT32_C(0x5A5A5A5A), TEST_CPSR_Z | TEST_CPSR_C |
              TEST_CPSR_V,
          UINT32_C(1), UINT32_C(0xFFFFFFFE),
          TEST_CPSR_N | TEST_CPSR_C | TEST_CPSR_V },
        { "UMLALS carries low accumulator overflow into the high word",
          UINT32_C(0xE0B42391), UINT32_C(1), UINT32_MAX, UINT32_C(1),
          UINT32_C(7), nzcv, 0u, UINT32_C(8), TEST_CPSR_C | TEST_CPSR_V },
        { "UMULLS zero product sets Z and preserves chosen C/V",
          UINT32_C(0xE0942391), 0u, UINT32_C(0xA5A5A5A5), UINT32_MAX,
          UINT32_C(0x5A5A5A5A), TEST_CPSR_N | TEST_CPSR_C | TEST_CPSR_V,
          0u, 0u, TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V }
    };
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    bool loaded;
    size_t index;

    make_program(image);
    loaded = machine_load(&machine, image);
    for (index = 0u; index < sizeof(vectors) / sizeof(vectors[0]); ++index) {
        const arm_multiply_unsigned_test_vector *vector = &vectors[index];
        gbl_run_result result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        bool ran = false;

        machine.cpu.r0_7[1] = vector->r1;
        machine.cpu.r0_7[2] = vector->r2;
        machine.cpu.r0_7[3] = vector->r3;
        machine.cpu.r0_7[4] = vector->r4;
        if (loaded) {
            ran = run_arm_instruction(&machine, vector->opcode,
                                      vector->initial_flags, 16u, &result);
        }
        test_case(loaded && ran &&
                      result.termination == GBL_RUN_PROGRESS &&
                      result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                      result.instructions == 1u && result.cycles >= 1u &&
                      result.bus_cycles == UINT64_C(6) &&
                      result.internal_cycles + UINT64_C(6) == result.cycles &&
                      machine.cpu.r0_7[1] == vector->r1 &&
                      machine.cpu.r0_7[3] == vector->r3 &&
                      machine.cpu.r0_7[2] == vector->expected_r2 &&
                      machine.cpu.r0_7[4] == vector->expected_r4 &&
                      (machine.cpu.cpsr & nzcv) == vector->expected_flags,
                  vector->description);
    }
    gbl_machine_dispose(&machine);
}

static void test_arm_register_shifted_pc_operand_uses_plus_twelve(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    bool shifted_rm_plus_twelve = false;
    bool shifted_rn_plus_twelve = false;

    make_program(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[1] = 0u;
        machine.cpu.r0_7[2] = UINT32_C(0xA5A5A5A5);
        shifted_rm_plus_twelve = run_arm_instruction(
            &machine, UINT32_C(0xE1B0211F), TEST_CPSR_C | TEST_CPSR_V,
            7u, &result) &&
            result.termination == GBL_RUN_PROGRESS &&
            result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
            result.instructions == 1u && result.cycles == 7u &&
            machine.cpu.r0_7[2] == UINT32_C(0x0800000C) &&
            (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_Z |
                                 TEST_CPSR_C | TEST_CPSR_V)) ==
                (TEST_CPSR_C | TEST_CPSR_V);

        machine.cpu.r0_7[0] = 0u;
        shifted_rn_plus_twelve = run_arm_instruction(
            &machine, UINT32_C(0xE08F0010), 0u, 7u, &result) &&
            result.termination == GBL_RUN_PROGRESS &&
            result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
            result.instructions == 1u && result.cycles == 7u &&
            machine.cpu.r0_7[0] == UINT32_C(0x0800000C);
    }
    test_case(loaded && shifted_rm_plus_twelve &&
                  shifted_rn_plus_twelve,
              "register-shifted Operand2 reads PC as instruction address plus twelve");
    gbl_machine_dispose(&machine);
}

typedef struct arm_operand2_test_vector {
    const char *description;
    uint32_t opcode;
    uint32_t input_value;
    uint32_t register_count;
    uint32_t initial_flags;
    uint32_t expected_value;
    uint32_t expected_nzc;
    uint64_t expected_cycles;
} arm_operand2_test_vector;

static void test_arm_operand2_shift_vectors(void)
{
    static const uint32_t cv = TEST_CPSR_C | TEST_CPSR_V;
    static const uint32_t nzc = TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C;
    static const arm_operand2_test_vector vectors[] = {
        { "rotated immediate zero preserves carry", UINT32_C(0xE3B02000),
          0u, 0u, cv, 0u, TEST_CPSR_Z | TEST_CPSR_C, 6u },
        { "rotated immediate two derives clear carry", UINT32_C(0xE3B02180),
          0u, 0u, cv, UINT32_C(0x20), 0u, 6u },
        { "rotated immediate eight derives set carry", UINT32_C(0xE3B02480),
          0u, 0u, cv, UINT32_C(0x80000000), TEST_CPSR_N | TEST_CPSR_C, 6u },
        { "immediate LSL zero preserves carry", UINT32_C(0xE1B02000),
          UINT32_C(0x80000001), 0u, cv, UINT32_C(0x80000001),
          TEST_CPSR_N | TEST_CPSR_C, 6u },
        { "immediate LSL one returns shifted bit as carry",
          UINT32_C(0xE1B02080), UINT32_C(0x80000001), 0u, cv,
          UINT32_C(2), TEST_CPSR_C, 6u },
        { "immediate LSR zero means thirty-two", UINT32_C(0xE1B02020),
          UINT32_C(0x80000001), 0u, cv, 0u, TEST_CPSR_Z | TEST_CPSR_C, 6u },
        { "immediate LSR one shifts and returns bit zero",
          UINT32_C(0xE1B020A0), UINT32_C(0x80000001), 0u, cv,
          UINT32_C(0x40000000), TEST_CPSR_C, 6u },
        { "immediate ASR zero sign-fills by thirty-two",
          UINT32_C(0xE1B02040), UINT32_C(0x80000001), 0u, cv,
          UINT32_MAX, TEST_CPSR_N | TEST_CPSR_C, 6u },
        { "immediate ASR one sign-fills and returns bit zero",
          UINT32_C(0xE1B020C0), UINT32_C(0x80000001), 0u, cv,
          UINT32_C(0xC0000000), TEST_CPSR_N | TEST_CPSR_C, 6u },
        { "immediate ROR zero performs RRX with old carry",
          UINT32_C(0xE1B02060), UINT32_C(3), 0u, cv,
          UINT32_C(0x80000001), TEST_CPSR_N | TEST_CPSR_C, 6u },
        { "immediate ROR one rotates the register operand",
          UINT32_C(0xE1B020E0), UINT32_C(3), 0u, cv,
          UINT32_C(0x80000001), TEST_CPSR_N | TEST_CPSR_C, 6u },
        { "register LSL count zero preserves value and carry",
          UINT32_C(0xE1B02110), UINT32_C(0x80000001), 0u, cv,
          UINT32_C(0x80000001), TEST_CPSR_N | TEST_CPSR_C, 7u },
        { "register LSL count one shifts and returns bit thirty-one",
          UINT32_C(0xE1B02110), UINT32_C(0x80000001), 1u, cv,
          UINT32_C(2), TEST_CPSR_C, 7u },
        { "register LSL count thirty-one returns bit one as carry",
          UINT32_C(0xE1B02110), UINT32_C(0x80000001), 31u, cv,
          UINT32_C(0x80000000), TEST_CPSR_N, 7u },
        { "register LSL count thirty-two returns bit zero as carry",
          UINT32_C(0xE1B02110), UINT32_C(0x80000001), 32u, cv,
          0u, TEST_CPSR_Z | TEST_CPSR_C, 7u },
        { "register LSL count thirty-three clears carry",
          UINT32_C(0xE1B02110), UINT32_C(0x80000001), 33u, cv,
          0u, TEST_CPSR_Z, 7u },
        { "register LSL count 255 clears carry",
          UINT32_C(0xE1B02110), UINT32_C(0x80000001), 255u, cv,
          0u, TEST_CPSR_Z, 7u },
        { "register LSL count 256 uses low eight zero bits",
          UINT32_C(0xE1B02110), UINT32_C(0x80000001), 256u, cv,
          UINT32_C(0x80000001), TEST_CPSR_N | TEST_CPSR_C, 7u },
        { "register LSR count zero preserves value and carry",
          UINT32_C(0xE1B02130), UINT32_C(0x80000001), 0u, cv,
          UINT32_C(0x80000001), TEST_CPSR_N | TEST_CPSR_C, 7u },
        { "register LSR count one shifts and returns bit zero",
          UINT32_C(0xE1B02130), UINT32_C(0x80000001), 1u, cv,
          UINT32_C(0x40000000), TEST_CPSR_C, 7u },
        { "register LSR count thirty-one returns bit thirty",
          UINT32_C(0xE1B02130), UINT32_C(0x80000001), 31u, cv,
          UINT32_C(1), 0u, 7u },
        { "register LSR count thirty-two returns bit thirty-one",
          UINT32_C(0xE1B02130), UINT32_C(0x80000001), 32u, cv,
          0u, TEST_CPSR_Z | TEST_CPSR_C, 7u },
        { "register LSR count thirty-three clears carry",
          UINT32_C(0xE1B02130), UINT32_C(0x80000001), 33u, cv,
          0u, TEST_CPSR_Z, 7u },
        { "register LSR count 255 clears carry",
          UINT32_C(0xE1B02130), UINT32_C(0x80000001), 255u, cv,
          0u, TEST_CPSR_Z, 7u },
        { "register LSR count 256 uses low eight zero bits",
          UINT32_C(0xE1B02130), UINT32_C(0x80000001), 256u, cv,
          UINT32_C(0x80000001), TEST_CPSR_N | TEST_CPSR_C, 7u },
        { "register ASR count zero preserves value and carry",
          UINT32_C(0xE1B02150), UINT32_C(0x80000001), 0u, cv,
          UINT32_C(0x80000001), TEST_CPSR_N | TEST_CPSR_C, 7u },
        { "register ASR count one sign-fills and returns bit zero",
          UINT32_C(0xE1B02150), UINT32_C(0x80000001), 1u, cv,
          UINT32_C(0xC0000000), TEST_CPSR_N | TEST_CPSR_C, 7u },
        { "register ASR count thirty-one sign-fills",
          UINT32_C(0xE1B02150), UINT32_C(0x80000001), 31u, cv,
          UINT32_MAX, TEST_CPSR_N, 7u },
        { "register ASR count thirty-two sign-fills by word width",
          UINT32_C(0xE1B02150), UINT32_C(0x80000001), 32u, cv,
          UINT32_MAX, TEST_CPSR_N | TEST_CPSR_C, 7u },
        { "register ASR count thirty-three sign-fills",
          UINT32_C(0xE1B02150), UINT32_C(0x80000001), 33u, cv,
          UINT32_MAX, TEST_CPSR_N | TEST_CPSR_C, 7u },
        { "register ASR count 255 sign-fills",
          UINT32_C(0xE1B02150), UINT32_C(0x80000001), 255u, cv,
          UINT32_MAX, TEST_CPSR_N | TEST_CPSR_C, 7u },
        { "register ASR count 256 uses low eight zero bits",
          UINT32_C(0xE1B02150), UINT32_C(0x80000001), 256u, cv,
          UINT32_C(0x80000001), TEST_CPSR_N | TEST_CPSR_C, 7u },
        { "register ROR count zero preserves value and carry",
          UINT32_C(0xE1B02170), UINT32_C(0x80000001), 0u, cv,
          UINT32_C(0x80000001), TEST_CPSR_N | TEST_CPSR_C, 7u },
        { "register ROR count one rotates right",
          UINT32_C(0xE1B02170), UINT32_C(0x80000001), 1u, cv,
          UINT32_C(0xC0000000), TEST_CPSR_N | TEST_CPSR_C, 7u },
        { "register ROR count thirty-one rotates left one",
          UINT32_C(0xE1B02170), UINT32_C(0x80000001), 31u, cv,
          UINT32_C(3), 0u, 7u },
        { "register ROR count thirty-two preserves value and derives carry",
          UINT32_C(0xE1B02170), UINT32_C(0x80000001), 32u, cv,
          UINT32_C(0x80000001), TEST_CPSR_N | TEST_CPSR_C, 7u },
        { "register ROR count thirty-three repeats count one",
          UINT32_C(0xE1B02170), UINT32_C(0x80000001), 33u, cv,
          UINT32_C(0xC0000000), TEST_CPSR_N | TEST_CPSR_C, 7u },
        { "register ROR count 255 repeats count thirty-one",
          UINT32_C(0xE1B02170), UINT32_C(0x80000001), 255u, cv,
          UINT32_C(3), 0u, 7u },
        { "register ROR count 256 uses low eight zero bits",
          UINT32_C(0xE1B02170), UINT32_C(0x80000001), 256u, cv,
          UINT32_C(0x80000001), TEST_CPSR_N | TEST_CPSR_C, 7u }
    };
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    bool loaded;
    size_t index;

    make_program(image);
    loaded = machine_load(&machine, image);
    for (index = 0u; index < sizeof(vectors) / sizeof(vectors[0]); ++index) {
        const arm_operand2_test_vector *vector = &vectors[index];
        const uint32_t sentinel = UINT32_C(0xA5A5A5A5);
        const uint64_t cycles_before = machine.master_cycles;
        const uint64_t retired_before = machine.cpu.retired_instructions;
        gbl_run_result result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        bool ran = false;

        machine.cpu.r0_7[0] = vector->input_value;
        machine.cpu.r0_7[1] = vector->register_count;
        machine.cpu.r0_7[2] = sentinel;
        if (loaded) {
            ran = run_arm_instruction(&machine, vector->opcode,
                                      vector->initial_flags,
                                      vector->expected_cycles, &result);
        }
        test_case(loaded && ran &&
                      result.termination == GBL_RUN_PROGRESS &&
                      result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                      result.instructions == 1u &&
                      result.cycles == vector->expected_cycles &&
                      result.bus_cycles == UINT64_C(6) &&
                      result.internal_cycles == vector->expected_cycles - UINT64_C(6) &&
                      machine.master_cycles ==
                          cycles_before + vector->expected_cycles &&
                      machine.cpu.retired_instructions == retired_before + 1u &&
                      machine.cpu.r0_7[0] == vector->input_value &&
                      machine.cpu.r0_7[1] == vector->register_count &&
                      machine.cpu.r0_7[2] == vector->expected_value &&
                      (machine.cpu.cpsr & nzc) == vector->expected_nzc &&
                      (machine.cpu.cpsr & TEST_CPSR_V) ==
                          (vector->initial_flags & TEST_CPSR_V),
                  vector->description);
    }
    gbl_machine_dispose(&machine);
}

typedef struct arm_condition_test_vector {
    uint8_t condition;
    uint32_t passing_flags;
    uint32_t failing_flags;
    const char *passing_description;
    const char *failing_description;
} arm_condition_test_vector;

static void arm_condition_case(gbl_machine *machine, bool loaded,
                               uint8_t condition, uint32_t flags,
                               bool should_execute,
                               const char *description)
{
    const uint32_t address = UINT32_C(0x08000000);
    const uint32_t source = UINT32_C(0x2468ACE0);
    const uint32_t sentinel = UINT32_C(0xA55AA55A);
    const uint64_t cycles_before = machine->master_cycles;
    const uint64_t retired_before = machine->cpu.retired_instructions;
    const uint32_t opcode = ((uint32_t)condition << 28u) |
                            UINT32_C(0x01A02001);
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool ran = false;

    machine->cpu.r0_7[0] = UINT32_C(0x11223344);
    machine->cpu.r0_7[1] = source;
    machine->cpu.r0_7[2] = sentinel;
    if (loaded) {
        ran = run_arm_instruction(machine, opcode, flags, 6u, &result);
    }
    test_case(loaded && ran &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == 1u && result.cycles == 6u &&
                  result.bus_cycles == 6u && result.internal_cycles == 0u &&
                  machine->master_cycles == cycles_before + 6u &&
                  machine->cpu.retired_instructions == retired_before + 1u &&
                  machine->cpu.execution_address == address + UINT32_C(4) &&
                  machine->cpu.pipeline[0].address == address + UINT32_C(4) &&
                  machine->cpu.pipeline[1].address == address + UINT32_C(8) &&
                  machine->cpu.r0_7[0] == UINT32_C(0x11223344) &&
                  machine->cpu.r0_7[1] == source &&
                  machine->cpu.r0_7[2] ==
                      (should_execute ? source : sentinel) &&
                  (machine->cpu.cpsr &
                   (TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V)) ==
                      flags,
              description);
}

static void test_arm_condition_predicates(void)
{
    static const arm_condition_test_vector vectors[] = {
        { 0u, TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C,
          TEST_CPSR_N | TEST_CPSR_C | TEST_CPSR_V,
          "EQ executes when Z is set", "EQ retires without effects when Z is clear" },
        { 1u, TEST_CPSR_N | TEST_CPSR_C | TEST_CPSR_V,
          TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C,
          "NE executes when Z is clear", "NE retires without effects when Z is set" },
        { 2u, TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V,
          TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_V,
          "CS executes when C is set", "CS retires without effects when C is clear" },
        { 3u, TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_V,
          TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V,
          "CC executes when C is clear", "CC retires without effects when C is set" },
        { 4u, TEST_CPSR_N | TEST_CPSR_C | TEST_CPSR_V,
          TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V,
          "MI executes when N is set", "MI retires without effects when N is clear" },
        { 5u, TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V,
          TEST_CPSR_N | TEST_CPSR_C | TEST_CPSR_V,
          "PL executes when N is clear", "PL retires without effects when N is set" },
        { 6u, TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_V,
          TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C,
          "VS executes when V is set", "VS retires without effects when V is clear" },
        { 7u, TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C,
          TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_V,
          "VC executes when V is clear", "VC retires without effects when V is set" },
        { 8u, TEST_CPSR_N | TEST_CPSR_C | TEST_CPSR_V,
          TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V,
          "HI executes when C is set and Z is clear",
          "HI retires without effects when Z is set" },
        { 9u, TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_V,
          TEST_CPSR_N | TEST_CPSR_C | TEST_CPSR_V,
          "LS executes when C is clear",
          "LS retires without effects when C is set and Z is clear" },
        { 10u, TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V,
          TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C,
          "GE executes when N equals V", "GE retires without effects when N differs from V" },
        { 11u, TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C,
          TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V,
          "LT executes when N differs from V", "LT retires without effects when N equals V" },
        { 12u, TEST_CPSR_N | TEST_CPSR_C | TEST_CPSR_V,
          TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V,
          "GT executes when Z is clear and N equals V",
          "GT retires without effects when Z is set" },
        { 13u, TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V,
          TEST_CPSR_N | TEST_CPSR_C | TEST_CPSR_V,
          "LE executes when Z is set", "LE retires without effects when Z is clear and N equals V" }
    };
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    bool loaded;
    size_t index;

    make_program(image);
    loaded = machine_load(&machine, image);
    for (index = 0u; index < sizeof(vectors) / sizeof(vectors[0]); ++index) {
        arm_condition_case(&machine, loaded, vectors[index].condition,
                           vectors[index].passing_flags, true,
                           vectors[index].passing_description);
        arm_condition_case(&machine, loaded, vectors[index].condition,
                           vectors[index].failing_flags, false,
                           vectors[index].failing_description);
    }
    gbl_machine_dispose(&machine);
}

static bool arm_condition_failed_decode_pair(uint32_t opcode)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine reference = { 0 };
    gbl_machine candidate = { 0 };
    gbl_cpu_state candidate_before;
    gbl_trace_record reference_records[4] = { { 0 } };
    gbl_trace_record candidate_records[4] = { { 0 } };
    const uint64_t initial_sequence = UINT64_C(700);
    gbl_trace_buffer reference_trace = {
        reference_records, 3u, 1u, initial_sequence
    };
    gbl_trace_buffer candidate_trace = {
        candidate_records, 3u, 1u, initial_sequence
    };
    gbl_run_result reference_result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    gbl_run_result candidate_result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    const uint32_t flags = TEST_CPSR_SYSTEM | TEST_CPSR_N | TEST_CPSR_C |
                           TEST_CPSR_V;
    const uint32_t reference_opcode = UINT32_C(0x01A00000);
    const uint32_t initial_cycles = UINT64_C(37);
    bool reference_loaded;
    bool candidate_loaded;
    bool reference_ran = false;
    bool candidate_ran = false;
    size_t index;

    make_empty_image(image);
    reference_loaded = machine_load(&reference, image);
    candidate_loaded = machine_load(&candidate, image);
    if (reference_loaded && candidate_loaded) {
        seed_nondefault_cpu_state(&reference.cpu);
        seed_nondefault_cpu_state(&candidate.cpu);
        reference.master_cycles = initial_cycles;
        candidate.master_cycles = initial_cycles;
        reference.open_bus = UINT32_C(0xFACEB00C);
        candidate.open_bus = UINT32_C(0xFACEB00C);
        prepare_arm_instruction(&reference, reference_opcode, flags);
        prepare_arm_instruction(&candidate, opcode, flags);
        candidate_before = candidate.cpu;

        for (index = 0u; index < 4u; ++index) {
            reference_records[index].sequence = initial_sequence + index;
            reference_records[index].category = GBL_TRACE_EXCEPTION;
            reference_records[index].instruction_address =
                UINT32_C(0x03000020) + (uint32_t)index * UINT32_C(4);
            reference_records[index].opcode =
                UINT32_C(0xA5000000) + (uint32_t)index;
            reference_records[index].address =
                UINT32_C(0x03000040) + (uint32_t)index * UINT32_C(4);
            reference_records[index].width = 4u;
            candidate_records[index] = reference_records[index];
        }
        reference_ran = run_arm_instruction_with_trace(
            &reference, reference_opcode, flags, UINT64_C(6),
            &reference_trace, &reference_result);
        candidate_ran = run_arm_instruction_with_trace(
            &candidate, opcode, flags, UINT64_C(6), &candidate_trace,
            &candidate_result);
    } else {
        candidate_before = candidate.cpu;
    }

    const bool valid = reference_loaded && candidate_loaded &&
        reference_ran && candidate_ran &&
        reference_result.termination == GBL_RUN_PROGRESS &&
        reference_result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
        reference_result.instructions == UINT64_C(1) &&
        reference_result.cycles == UINT64_C(6) &&
        candidate_result.termination == GBL_RUN_PROGRESS &&
        candidate_result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
        candidate_result.instructions == UINT64_C(1) &&
        candidate_result.cycles == UINT64_C(6) &&
        gbl_test_canonical_equal(&reference, &candidate) &&
        candidate.master_cycles == initial_cycles + UINT64_C(6) &&
        candidate.cpu.retired_instructions ==
            candidate_before.retired_instructions + UINT64_C(1) &&
        candidate.cpu.execution_address == UINT32_C(0x08000004) &&
        candidate.cpu.pipeline[0].address == UINT32_C(0x08000004) &&
        candidate.cpu.pipeline[0].opcode == UINT32_C(0xE1A00000) &&
        candidate.cpu.pipeline[1].address == UINT32_C(0x08000008) &&
        candidate.cpu.pipeline[1].valid &&
        candidate.cpu.next_fetch_sequential &&
        candidate.cpu.cpsr == candidate_before.cpsr &&
        candidate.cpu.stopped == candidate_before.stopped &&
        candidate.cpu.stop_reason == candidate_before.stop_reason &&
        candidate.cpu.last_exception.kind ==
            candidate_before.last_exception.kind &&
        candidate.cpu.last_exception.current_address ==
            candidate_before.last_exception.current_address &&
        candidate.cpu.last_exception.next_address ==
            candidate_before.last_exception.next_address &&
        candidate.cpu.last_exception.fault_address ==
            candidate_before.last_exception.fault_address &&
        candidate.cpu.last_exception.thumb_state ==
            candidate_before.last_exception.thumb_state &&
        gbl_test_u32_array_equal(candidate.cpu.r0_7,
                                 candidate_before.r0_7, 8u) &&
        gbl_test_u32_array_equal(candidate.cpu.usr_r8_14,
                                 candidate_before.usr_r8_14, 7u) &&
        gbl_test_u32_array_equal(candidate.cpu.fiq_r8_14,
                                 candidate_before.fiq_r8_14, 7u) &&
        gbl_test_u32_array_equal(candidate.cpu.irq_r13_14,
                                 candidate_before.irq_r13_14, 2u) &&
        gbl_test_u32_array_equal(candidate.cpu.svc_r13_14,
                                 candidate_before.svc_r13_14, 2u) &&
        gbl_test_u32_array_equal(candidate.cpu.abt_r13_14,
                                 candidate_before.abt_r13_14, 2u) &&
        gbl_test_u32_array_equal(candidate.cpu.und_r13_14,
                                 candidate_before.und_r13_14, 2u) &&
        gbl_test_u32_array_equal(candidate.cpu.spsr,
                                 candidate_before.spsr, 5u) &&
        reference_trace.records == reference_records &&
        candidate_trace.records == candidate_records &&
        reference_trace.capacity == 3u && candidate_trace.capacity == 3u &&
        reference_trace.count == 3u && candidate_trace.count == 3u &&
        reference_trace.next_sequence == initial_sequence + UINT64_C(2) &&
        candidate_trace.next_sequence == initial_sequence + UINT64_C(2) &&
        reference_records[0].sequence == initial_sequence &&
        candidate_records[0].sequence == initial_sequence &&
        reference_records[1].category == GBL_TRACE_INSTRUCTION &&
        candidate_records[1].category == GBL_TRACE_INSTRUCTION &&
        reference_records[1].opcode == reference_opcode &&
        candidate_records[1].opcode == opcode &&
        reference_records[2].category == GBL_TRACE_BUS &&
        candidate_records[2].category == GBL_TRACE_BUS &&
        reference_records[2].address == UINT32_C(0x08000008) &&
        candidate_records[2].address == UINT32_C(0x08000008) &&
        reference_records[3].sequence == initial_sequence + UINT64_C(3) &&
        candidate_records[3].sequence == initial_sequence + UINT64_C(3);

    if (reference.initialized) {
        gbl_machine_dispose(&reference);
    }
    if (candidate.initialized) {
        gbl_machine_dispose(&candidate);
    }
    return valid;
}

static bool arm_condition_passing_stop(uint32_t opcode, uint32_t flags,
                                      gbl_run_reason expected_reason,
                                      gbl_cpu_stop_reason expected_stop)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine before;
    gbl_machine expected;
    gbl_trace_record records[3] = { { 0 } };
    gbl_trace_buffer trace = { records, 2u, 1u, UINT64_C(900) };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    bool ran = false;
    size_t index;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        seed_nondefault_cpu_state(&machine.cpu);
        machine.master_cycles = UINT64_C(51);
        machine.open_bus = UINT32_C(0xFACEB00C);
        prepare_arm_instruction(&machine, opcode, flags);
        for (index = 0u; index < 3u; ++index) {
            records[index].sequence = UINT64_C(900) + (uint64_t)index;
            records[index].category = GBL_TRACE_EXCEPTION;
            records[index].opcode = UINT32_C(0xB6000000) + (uint32_t)index;
            records[index].address = UINT32_C(0x03000100) +
                                     (uint32_t)index * UINT32_C(4);
        }
        before = machine;
        expected = before;
        expected.cpu.stopped = true;
        expected.cpu.stop_reason = expected_stop;
        ran = run_arm_instruction_with_trace(
            &machine, opcode, flags, UINT64_C(2), &trace, &result);
    } else {
        before = machine;
        expected = machine;
    }

    const bool valid = loaded && ran &&
        result.termination == GBL_RUN_STOPPED &&
        result.reason == expected_reason && result.instructions == 0u &&
        result.cycles == 0u && gbl_test_canonical_equal(&machine, &expected) &&
        gbl_test_same_instance_identity_equal(&before, &machine) &&
        trace.records == records && trace.capacity == 2u && trace.count == 1u &&
        trace.next_sequence == UINT64_C(900) &&
        records[0].sequence == UINT64_C(900) &&
        records[0].opcode == UINT32_C(0xB6000000) &&
        records[0].address == UINT32_C(0x03000100) &&
        records[1].sequence == UINT64_C(901) &&
        records[1].opcode == UINT32_C(0xB6000001) &&
        records[1].address == UINT32_C(0x03000104);

    if (machine.initialized) {
        gbl_machine_dispose(&machine);
    }
    return valid;
}

static void test_arm_condition_failed_classification_order(void)
{
    test_case(arm_condition_failed_decode_pair(UINT32_C(0x01A10000)),
              "failed EQ reserved-Rn MOV retires as a no-op before operand refusal");
    test_case(arm_condition_failed_decode_pair(UINT32_C(0x016F0F10)),
              "failed EQ CLZ retires as a no-op before later-extension reporting");
    test_case(arm_condition_passing_stop(
                  UINT32_C(0x01A10000), TEST_CPSR_SYSTEM | TEST_CPSR_Z,
                  GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION,
                  GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION),
              "passing EQ reserved-Rn MOV retains unpredictable refusal");
    test_case(arm_condition_passing_stop(
                  UINT32_C(0x016F0F10), TEST_CPSR_SYSTEM | TEST_CPSR_Z,
                  GBL_RUN_REASON_LATER_ARCHITECTURE_INSTRUCTION,
                  GBL_CPU_STOP_LATER_ARCHITECTURE_INSTRUCTION),
              "passing EQ CLZ retains later-architecture reporting");
}

static void test_arm_al_ignores_nzcv(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    bool loaded;

    make_program(image);
    loaded = machine_load(&machine, image);
    arm_condition_case(&machine, loaded, 14u,
                       TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V,
                       true, "AL executes when all NZCV flags are set");
    arm_condition_case(&machine, loaded, 14u, 0u, true,
                       "AL executes when all NZCV flags are clear");
    gbl_machine_dispose(&machine);
}

static void test_arm_condition_1111_is_unpredictable(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine before;
    gbl_machine expected;
    gbl_trace_record records[2];
    gbl_trace_record records_before[2];
    gbl_trace_buffer trace;
    gbl_trace_buffer trace_before;
    gbl_run_options options;
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    gbl_run_status status = GBL_RUN_STATUS_INVALID_ARGUMENT;

    make_program(image);
    loaded = machine_load(&machine, image);
    memset(records, 0, sizeof(records));
    records[0].guest_cycle = UINT64_C(17);
    records[0].address = UINT32_C(0x03000040);
    records[1].guest_cycle = UINT64_C(19);
    records[1].address = UINT32_C(0x03000044);
    memcpy(records_before, records, sizeof(records));
    trace = (gbl_trace_buffer){ records, 2u, 1u, UINT64_C(23) };
    trace_before = trace;

    if (loaded) {
        machine.cpu.execution_address = UINT32_C(0x08000000);
        machine.cpu.cpsr = TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C |
                           TEST_CPSR_V | TEST_CPSR_SYSTEM;
        machine.cpu.r0_7[1] = UINT32_C(0x7FFFFFFF);
        machine.cpu.r0_7[2] = UINT32_C(0xA5A5A5A5);
        machine.cpu.r0_7[3] = UINT32_C(1);
        machine.cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
            UINT32_C(0x08000000), UINT32_C(0xF0912003), 4u, true
        };
        machine.cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
            UINT32_C(0x08000004), UINT32_C(0xE1A00000), 4u, true
        };
        machine.cpu.next_fetch_sequential = true;
        machine.cpu.stopped = false;
        machine.cpu.stop_reason = GBL_CPU_STOP_NONE;
        before = machine;
        expected = before;
        expected.cpu.stopped = true;
        expected.cpu.stop_reason = GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION;
        options = (gbl_run_options){
            .cycle_budget = 1u,
            .unit_limit = 1u,
            .category_mask = GBL_TRACE_CATEGORY_MASK,
            .trace_buffer = &trace
        };
        status = gbl_cpu_run(&machine, &options, &result);
    } else {
        before = machine;
        expected = machine;
    }
    test_case(loaded && status == GBL_RUN_STATUS_OK &&
                  result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION &&
                  result.instructions == 0u && result.cycles == 0u &&
                  gbl_test_canonical_equal(&machine, &expected) &&
                  gbl_test_same_instance_identity_equal(&before, &machine) &&
                  trace.records == trace_before.records &&
                  trace.capacity == trace_before.capacity &&
                  trace.count == trace_before.count &&
                  trace.next_sequence == trace_before.next_sequence &&
                  gbl_test_bytes_equal((const uint8_t *)records,
                                       (const uint8_t *)records_before,
                                       sizeof(records)),
              "ARM condition 1111 is refused as unpredictable before effects");
    gbl_machine_dispose(&machine);
}

static void test_arm_register_shift_cycle_preflight(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine before;
    gbl_trace_record records[3];
    gbl_trace_record records_before[3];
    gbl_trace_buffer trace;
    gbl_trace_buffer trace_before;
    gbl_run_options options;
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    gbl_run_status status = GBL_RUN_STATUS_INVALID_ARGUMENT;

    make_program(image);
    loaded = machine_load(&machine, image);
    memset(records, 0, sizeof(records));
    records[0].guest_cycle = UINT64_C(31);
    records[0].address = UINT32_C(0x03000050);
    memcpy(records_before, records, sizeof(records));
    trace = (gbl_trace_buffer){ records, 3u, 1u, UINT64_C(41) };
    trace_before = trace;
    if (loaded) {
        machine.cpu.execution_address = UINT32_C(0x08000000);
        machine.cpu.cpsr = TEST_CPSR_C | TEST_CPSR_V | TEST_CPSR_SYSTEM;
        machine.cpu.r0_7[0] = UINT32_C(0x80000001);
        machine.cpu.r0_7[1] = UINT32_C(1);
        machine.cpu.r0_7[2] = UINT32_C(0xA5A5A5A5);
        machine.cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
            UINT32_C(0x08000000), UINT32_C(0xE1B02110), 4u, true
        };
        machine.cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
            UINT32_C(0x08000004), UINT32_C(0xE1A00000), 4u, true
        };
        machine.cpu.next_fetch_sequential = true;
        machine.cpu.stopped = false;
        machine.cpu.stop_reason = GBL_CPU_STOP_NONE;
        before = machine;
        options = (gbl_run_options){
            .cycle_budget = 6u,
            .unit_limit = 1u,
            .category_mask = GBL_TRACE_CATEGORY_MASK,
            .trace_buffer = &trace
        };
        status = gbl_cpu_run(&machine, &options, &result);
    } else {
        before = machine;
    }
    test_case(loaded && status == GBL_RUN_STATUS_OK &&
                  result.termination == GBL_RUN_TIMEOUT &&
                  result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
                  result.instructions == 0u && result.cycles == 0u &&
                  gbl_test_canonical_equal(&before, &machine) &&
                  gbl_test_same_instance_identity_equal(&before, &machine) &&
                  trace.records == trace_before.records &&
                  trace.capacity == trace_before.capacity &&
                  trace.count == trace_before.count &&
                  trace.next_sequence == trace_before.next_sequence &&
                  gbl_test_bytes_equal((const uint8_t *)records,
                                       (const uint8_t *)records_before,
                                       sizeof(records)),
              "one-short register-shift budget refuses the whole unit and trace");

    if (loaded) {
        const uint64_t cycles_before = machine.master_cycles;
        const uint64_t retired_before = machine.cpu.retired_instructions;

        options.cycle_budget = 7u;
        result = (gbl_run_result){
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u,
            0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u
        , false, { 0 }, false, { 0 } };
        status = gbl_cpu_run(&machine, &options, &result);
        test_case(status == GBL_RUN_STATUS_OK &&
                      result.termination == GBL_RUN_PROGRESS &&
                      result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                      result.instructions == 1u && result.cycles == 7u &&
                      machine.master_cycles == cycles_before + 7u &&
                      machine.cpu.retired_instructions == retired_before + 1u &&
                      machine.cpu.r0_7[2] == UINT32_C(2) &&
                      (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_Z |
                                           TEST_CPSR_C | TEST_CPSR_V)) ==
                          (TEST_CPSR_C | TEST_CPSR_V) &&
                      trace.count == 3u &&
                      trace.next_sequence == trace_before.next_sequence + 2u,
                  "exact register-shift budget charges one internal bus cycle");
    } else {
        test_case(false,
                  "exact register-shift budget charges one internal bus cycle");
    }
    gbl_machine_dispose(&machine);
}

static bool run_arm_program_unit(gbl_machine *machine, uint64_t cycle_budget,
                                 gbl_run_result *result)
{
    return run_units(machine, cycle_budget, 1u, result);
}

static void test_arm_block_stmia_then_ldmia_stream(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_run_result result;
    const uint32_t stm = encode_arm_block(false, true, true, false, 0u,
                                          UINT16_C(0x000E));
    const uint32_t ldm = encode_arm_block(false, true, true, true, 4u,
                                          UINT16_C(0x00E0));
    bool loaded;
    bool passed;

    make_empty_image(image);
    write_word(image, 0u, stm);
    write_word(image, 4u, ldm);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[0] = UINT32_C(0x03000100);
        machine.cpu.r0_7[1] = UINT32_C(0x11223344);
        machine.cpu.r0_7[2] = UINT32_C(0x55667788);
        machine.cpu.r0_7[3] = UINT32_C(0x99AABBCC);
        machine.cpu.r0_7[4] = UINT32_C(0x03000100);
        machine.cpu.r0_7[5] = 0u;
        machine.cpu.r0_7[6] = 0u;
        machine.cpu.r0_7[7] = 0u;
        prepare_arm_instruction(&machine, stm, TEST_CPSR_SYSTEM);
        machine.cpu.pipeline[1].opcode = ldm;
        passed = run_units(&machine, UINT64_C(32), UINT64_C(2), &result) &&
                 result.termination == GBL_RUN_PROGRESS &&
                 result.instructions == UINT64_C(2) &&
                 result.cycles == UINT64_C(21) &&
                 machine.cpu.r0_7[0] == UINT32_C(0x0300010C) &&
                 machine.cpu.r0_7[4] == UINT32_C(0x0300010C) &&
                 machine.cpu.r0_7[5] == UINT32_C(0x11223344) &&
                 machine.cpu.r0_7[6] == UINT32_C(0x55667788) &&
                 machine.cpu.r0_7[7] == UINT32_C(0x99AABBCC) &&
                 read_test_word(machine.iwram, 0x100u) ==
                     UINT32_C(0x11223344) &&
                 read_test_word(machine.iwram, 0x104u) ==
                     UINT32_C(0x55667788) &&
                 read_test_word(machine.iwram, 0x108u) ==
                     UINT32_C(0x99AABBCC) &&
                 machine.cpu.execution_address == UINT32_C(0x08000008);
    } else {
        passed = false;
    }
    test_case(passed,
              "STMIA then LDMIA transfer registers in address order and write back both original bases");
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
}

typedef struct arm_block_mode_case {
    const char *name;
    bool preindexed;
    bool add_offset;
    uint32_t first_address;
    uint32_t second_address;
    uint32_t writeback_address;
} arm_block_mode_case;

static bool arm_block_transfer_case(const arm_block_mode_case *mode,
                                    bool writeback, bool load,
                                    bool *memory_passed)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_run_result result;
    const uint8_t base_register = 4u;
    const uint32_t original_base = UINT32_C(0x03000400);
    const uint32_t first_value = load ? UINT32_C(0xA1B2C3D4)
                                      : UINT32_C(0x11223344);
    const uint32_t second_value = load ? UINT32_C(0x55667788)
                                       : UINT32_C(0x99AABBCC);
    const uint32_t first_sentinel = UINT32_C(0xDEADBEEF);
    const uint32_t second_sentinel = UINT32_C(0xC001D00D);
    const uint32_t before_sentinel = UINT32_C(0xA55AA55A);
    const uint32_t after_sentinel = UINT32_C(0x5AA55AA5);
    const uint32_t opcode = encode_arm_block(
        mode->preindexed, mode->add_offset, writeback, load, base_register,
        UINT16_C(0x000A));
    bool loaded;
    bool passed;

    *memory_passed = false;
    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[base_register] = original_base;
        machine.cpu.r0_7[1] = load ? 0u : first_value;
        machine.cpu.r0_7[3] = load ? 0u : second_value;
        write_word(machine.iwram,
                   (size_t)(mode->first_address - UINT32_C(0x03000000)),
                   load ? first_value : first_sentinel);
        write_word(machine.iwram,
                   (size_t)(mode->second_address - UINT32_C(0x03000000)),
                   load ? second_value : second_sentinel);
        write_word(machine.iwram,
                   (size_t)(mode->first_address - UINT32_C(4) -
                            UINT32_C(0x03000000)),
                   before_sentinel);
        write_word(machine.iwram,
                   (size_t)(mode->second_address + UINT32_C(4) -
                            UINT32_C(0x03000000)),
                   after_sentinel);
        const bool ran = run_arm_instruction(
            &machine, opcode, TEST_CPSR_SYSTEM, UINT64_C(8), &result);

        passed = ran &&
                 result.termination == GBL_RUN_PROGRESS &&
                 result.instructions == UINT64_C(1) &&
                 result.cycles == (load ? UINT64_C(9) : UINT64_C(10)) &&
                 machine.cpu.r0_7[base_register] ==
                     (writeback ? mode->writeback_address : original_base) &&
                 machine.cpu.r0_7[1] == first_value &&
                 machine.cpu.r0_7[3] == second_value &&
                 machine.cpu.execution_address == UINT32_C(0x08000004);
        *memory_passed =
            read_test_word(
                machine.iwram,
                (size_t)(mode->first_address - UINT32_C(0x03000000))) ==
                first_value &&
            read_test_word(
                machine.iwram,
                (size_t)(mode->second_address - UINT32_C(0x03000000))) ==
                second_value &&
            read_test_word(
                machine.iwram,
                (size_t)(mode->first_address - UINT32_C(4) -
                         UINT32_C(0x03000000))) == before_sentinel &&
            read_test_word(
                machine.iwram,
                (size_t)(mode->second_address + UINT32_C(4) -
                         UINT32_C(0x03000000))) == after_sentinel;
    } else {
        passed = false;
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return passed;
}

static void test_arm_block_all_modes(void)
{
    static const arm_block_mode_case modes[] = {
        { "IA", false, true, UINT32_C(0x03000400),
          UINT32_C(0x03000404), UINT32_C(0x03000408) },
        { "IB", true, true, UINT32_C(0x03000404),
          UINT32_C(0x03000408), UINT32_C(0x03000408) },
        { "DA", false, false, UINT32_C(0x030003FC),
          UINT32_C(0x03000400), UINT32_C(0x030003F8) },
        { "DB", true, false, UINT32_C(0x030003F8),
          UINT32_C(0x030003FC), UINT32_C(0x030003F8) }
    };
    size_t mode_index;
    unsigned int load_index;
    unsigned int writeback_index;

    for (mode_index = 0u;
         mode_index < sizeof(modes) / sizeof(modes[0]); ++mode_index) {
        for (load_index = 0u; load_index < 2u; ++load_index) {
            for (writeback_index = 0u; writeback_index < 2u;
                 ++writeback_index) {
                char description[160];
                char memory_description[160];
                const bool load = load_index != 0u;
                const bool writeback = writeback_index != 0u;
                bool memory_passed = false;
                const bool case_passed = arm_block_transfer_case(
                    &modes[mode_index], writeback, load, &memory_passed);

                (void)snprintf(
                    description, sizeof(description),
                    "%s %s %s executes with expected registers, writeback and timing",
                    load ? "LDM" : "STM", modes[mode_index].name,
                    writeback ? "with writeback" : "without writeback");
                (void)snprintf(
                    memory_description, sizeof(memory_description),
                    "%s %s %s has expected words at literal addresses and preserves neighbors",
                    load ? "LDM" : "STM", modes[mode_index].name,
                    writeback ? "with writeback" : "without writeback");
                test_case(case_passed, description);
                test_case(memory_passed, memory_description);
            }
        }
    }
}

static void test_arm_block_pc_store_source(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_trace_record records[4] = { { 0 } };
    gbl_trace_buffer trace = { records, 4u, 0u, 0u };
    gbl_run_result result;
    const uint32_t base = UINT32_C(0x03000600);
    const uint32_t opcode = encode_arm_block(
        false, true, false, false, 0u,
        (uint16_t)((UINT16_C(1) << 2u) | (UINT16_C(1) << 15u)));
    bool loaded;
    bool passed;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[0] = base;
        machine.cpu.r0_7[2] = UINT32_C(0xDEADBEEF);
        passed = run_arm_instruction_with_trace(
                     &machine, opcode, TEST_CPSR_SYSTEM, UINT64_C(3),
                     &trace, &result) &&
                 result.instructions == UINT64_C(1) &&
                 result.cycles == UINT64_C(10) && trace.count == 4u &&
                 records[1].category == GBL_TRACE_BUS &&
                 records[1].access_class == GBL_BUS_CLASS_NONSEQUENTIAL &&
                 records[2].category == GBL_TRACE_BUS &&
                 records[2].access_class == GBL_BUS_CLASS_SEQUENTIAL &&
                 records[3].category == GBL_TRACE_BUS &&
                 records[3].access_class == GBL_BUS_CLASS_NONSEQUENTIAL &&
                 read_test_word(machine.iwram, 0x600u) ==
                     UINT32_C(0xDEADBEEF) &&
                 read_test_word(machine.iwram, 0x604u) ==
                     UINT32_C(0x0800000C);
        gbl_machine_dispose(&machine);
    } else {
        passed = false;
    }
    test_case(passed,
              "STM stores the ARM PC source value at its ascending register slot");
}

static gbl_trace_record arm_block_trace_marker(uint64_t marker)
{
    gbl_trace_record record = { 0 };

    record.sequence = marker;
    record.guest_cycle = marker + UINT64_C(1);
    record.category = GBL_TRACE_EXCEPTION;
    record.instruction_address = (uint32_t)marker;
    record.opcode = (uint32_t)(marker + UINT64_C(2));
    record.address = (uint32_t)(marker + UINT64_C(3));
    record.value = (uint32_t)(marker + UINT64_C(4));
    record.width = 2u;
    record.access_class = GBL_BUS_CLASS_SEQUENTIAL;
    record.bus_outcome = (gbl_bus_outcome)0;
    record.exception_kind = GBL_EXCEPTION_FIQ;
    return record;
}

static bool arm_block_trace_record_equal(const gbl_trace_record *left,
                                         const gbl_trace_record *right)
{
    return left->sequence == right->sequence &&
           left->guest_cycle == right->guest_cycle &&
           left->category == right->category &&
           left->instruction_address == right->instruction_address &&
           left->opcode == right->opcode && left->address == right->address &&
           left->value == right->value && left->width == right->width &&
           left->access_class == right->access_class &&
           left->bus_outcome == right->bus_outcome &&
           left->exception_kind == right->exception_kind;
}

static bool arm_block_trace_records_equal(
    const gbl_trace_record left[21], const gbl_trace_record right[21])
{
    size_t index;

    for (index = 0u; index < 21u; ++index) {
        if (!arm_block_trace_record_equal(&left[index], &right[index])) {
            return false;
        }
    }
    return true;
}

static bool arm_block_prepare_maximum_load(
    gbl_machine *machine, uint8_t image[TEST_IMAGE_SIZE],
    uint32_t expected_values[16])
{
    uint8_t index;

    make_empty_image(image);
    write_word(image, 0x20u, UINT32_C(0xE1A08008));
    write_word(image, 0x24u, UINT32_C(0xE1A09009));
    if (!machine_load(machine, image)) {
        return false;
    }
    seed_nondefault_cpu_state(&machine->cpu);
    machine->cpu.r0_7[0] = UINT32_C(0x03000800);
    for (index = 0u; index < 16u; ++index) {
        expected_values[index] = index == 15u
                                     ? UINT32_C(0x08000023)
                                     : UINT32_C(0xA1000000) +
                                           (uint32_t)index * UINT32_C(0x101);
        write_word(machine->iwram, 0x800u + (size_t)index * 4u,
                   expected_values[index]);
    }
    return true;
}

static uint32_t arm_block_read_system_register(const gbl_cpu_state *cpu,
                                               uint8_t register_index)
{
    if (register_index < 8u) {
        return cpu->r0_7[register_index];
    }
    if (register_index < 15u) {
        return cpu->usr_r8_14[(size_t)register_index - 8u];
    }
    return 0u;
}

static void test_arm_block_maximum_pc_trace_fit(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    uint32_t expected_values[16];
    gbl_machine machine;
    gbl_trace_record records[21] = { { 0 } };
    gbl_trace_buffer trace;
    gbl_run_result result;
    const uint32_t opcode = encode_arm_block(
        false, true, false, true, 0u, UINT16_MAX);
    bool loaded;
    bool passed;
    uint8_t index;

    loaded = arm_block_prepare_maximum_load(&machine, image,
                                            expected_values);
    if (loaded) {
        for (index = 0u; index < 21u; ++index) {
            records[index] = arm_block_trace_marker(
                UINT64_C(0x1000) + (uint64_t)index);
        }
        records[0] = arm_block_trace_marker(UINT64_C(0xCAFE));
        records[20] = arm_block_trace_marker(UINT64_C(0xBEEF));
        trace = (gbl_trace_buffer){ records, 20u, 1u, UINT64_C(700) };
        passed = run_arm_instruction_with_trace(
                     &machine, opcode, TEST_CPSR_SYSTEM, UINT64_C(32),
                     &trace, &result) &&
                 result.termination == GBL_RUN_PROGRESS &&
                 result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                 result.instructions == UINT64_C(1) &&
                 result.cycles == UINT64_C(32) &&
                 trace.count == 20u &&
                 trace.next_sequence == UINT64_C(719) &&
                 machine.cpu.execution_address == UINT32_C(0x08000020) &&
                 machine.cpu.pipeline[0].address == UINT32_C(0x08000020) &&
                 machine.cpu.pipeline[0].opcode == UINT32_C(0xE1A08008) &&
                 machine.cpu.pipeline[1].address == UINT32_C(0x08000024) &&
                 machine.cpu.pipeline[1].opcode == UINT32_C(0xE1A09009) &&
                 arm_block_trace_record_equal(
                     &records[0],
                     &(gbl_trace_record){
                         .sequence = UINT64_C(0xCAFE),
                         .guest_cycle = UINT64_C(0xCAFF),
                         .category = GBL_TRACE_EXCEPTION,
                         .instruction_address = UINT32_C(0xCAFE),
                         .opcode = UINT32_C(0xCB00),
                         .address = UINT32_C(0xCB01),
                         .value = UINT32_C(0xCB02),
                         .width = 2u,
                         .access_class = GBL_BUS_CLASS_SEQUENTIAL,
                         .bus_outcome = (gbl_bus_outcome)0,
                         .exception_kind = GBL_EXCEPTION_FIQ
                     }) &&
                 arm_block_trace_record_equal(
                     &records[20],
                     &(gbl_trace_record){
                         .sequence = UINT64_C(0xBEEF),
                         .guest_cycle = UINT64_C(0xBEF0),
                         .category = GBL_TRACE_EXCEPTION,
                         .instruction_address = UINT32_C(0xBEEF),
                         .opcode = UINT32_C(0xBEF1),
                         .address = UINT32_C(0xBEF2),
                         .value = UINT32_C(0xBEF3),
                         .width = 2u,
                         .access_class = GBL_BUS_CLASS_SEQUENTIAL,
                         .bus_outcome = (gbl_bus_outcome)0,
                         .exception_kind = GBL_EXCEPTION_FIQ
                     });
        passed = passed &&
                 records[1].sequence == UINT64_C(700) &&
                 records[1].category == GBL_TRACE_INSTRUCTION &&
                 records[1].opcode == opcode;
        for (index = 0u; passed && index < 15u; ++index) {
            passed = arm_block_read_system_register(&machine.cpu, index) ==
                     expected_values[index];
        }
        for (index = 0u; passed && index < 16u; ++index) {
            const gbl_trace_record *record = &records[(size_t)index + 2u];

            passed = record->sequence == UINT64_C(701) + (uint64_t)index &&
                     record->category == GBL_TRACE_BUS &&
                 record->guest_cycle == (uint64_t)index + UINT64_C(1) &&
                     record->address == UINT32_C(0x03000800) +
                                            (uint32_t)index * 4u &&
                     record->value == expected_values[index] &&
                     record->width == 4u &&
                     record->access_class ==
                         (index == 0u ? GBL_BUS_CLASS_NONSEQUENTIAL
                                      : GBL_BUS_CLASS_SEQUENTIAL);
        }
        passed = passed && records[18].sequence == UINT64_C(717) &&
                 records[18].category == GBL_TRACE_BUS &&
                 records[18].guest_cycle == UINT64_C(26) &&
                 records[18].access_class == GBL_BUS_CLASS_NONSEQUENTIAL &&
                 records[18].address == UINT32_C(0x08000020) &&
                 records[18].value == UINT32_C(0xE1A08008) &&
                 records[19].sequence == UINT64_C(718) &&
                 records[19].category == GBL_TRACE_BUS &&
                 records[19].guest_cycle == UINT64_C(32) &&
                 records[19].access_class == GBL_BUS_CLASS_SEQUENTIAL &&
                 records[19].address == UINT32_C(0x08000024) &&
                 records[19].value == UINT32_C(0xE1A09009) &&
                 machine.cpu.fiq_r8_14[0] == UINT32_C(0x33000000) &&
                 machine.cpu.irq_r13_14[0] == UINT32_C(0x44000000) &&
                 machine.cpu.svc_r13_14[0] == UINT32_C(0x55000000) &&
                 machine.cpu.spsr[2] == UINT32_C(0x88000002);
        gbl_machine_dispose(&machine);
    } else {
        passed = false;
    }
    test_case(passed,
              "sixteen-register LDM uses the final bus result for PC and fits 19 trace records");
}

static bool arm_block_maximum_refusal_case(
    uint64_t cycle_budget, size_t trace_capacity, uint64_t next_sequence,
    uint64_t master_cycles, uint64_t retired_instructions,
    gbl_run_reason expected_reason)
{
    uint8_t image[TEST_IMAGE_SIZE];
    uint32_t expected_values[16];
    gbl_machine machine;
    gbl_machine *before;
    gbl_trace_record records[21] = { { 0 } };
    gbl_trace_record records_before[21] = { { 0 } };
    gbl_trace_buffer trace;
    gbl_run_options options;
    gbl_run_result result;
    const uint32_t opcode = encode_arm_block(
        false, true, false, true, 0u, UINT16_MAX);
    const gbl_run_termination expected_termination =
        expected_reason == GBL_RUN_REASON_CYCLE_BUDGET
            ? GBL_RUN_TIMEOUT
            : (expected_reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL
                   ? GBL_RUN_TRACE_OUTPUT_FULL
                   : GBL_RUN_STOPPED);
    bool loaded;
    bool passed;
    uint8_t index;

    loaded = arm_block_prepare_maximum_load(&machine, image,
                                            expected_values);
    if (!loaded) {
        return false;
    }
    machine.open_bus = UINT32_C(0xD00DF00D);
    machine_set_synthetic_cpu_clock(&machine, master_cycles);
    machine.cpu.retired_instructions = retired_instructions;
    for (index = 0u; index < 21u; ++index) {
        records[index] = arm_block_trace_marker(
            UINT64_C(0x2000) + (uint64_t)index);
    }
    for (index = 0u; index < 21u; ++index) {
        records_before[index] = records[index];
    }
    trace = (gbl_trace_buffer){ records, trace_capacity, 1u, next_sequence };
    prepare_arm_instruction(&machine, opcode, TEST_CPSR_SYSTEM);
    before = malloc(sizeof(*before));
    if (before == NULL) {
        gbl_machine_dispose(&machine);
        return false;
    }
    *before = machine;
    options = (gbl_run_options){
        .cycle_budget = cycle_budget,
        .unit_limit = UINT64_C(1),
        .category_mask =
            (uint32_t)(GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS),
        .trace_buffer = &trace
    };
    passed = gbl_cpu_run(&machine, &options, &result) == GBL_RUN_STATUS_OK &&
             result.termination == expected_termination &&
             result.reason == expected_reason && result.cycles == 0u &&
             result.instructions == 0u && trace.records == records &&
             trace.capacity == trace_capacity && trace.count == 1u &&
             trace.next_sequence == next_sequence &&
             arm_block_trace_records_equal(records, records_before) &&
             gbl_test_canonical_equal(before, &machine) &&
             gbl_test_same_instance_identity_equal(before, &machine);
    free(before);
    gbl_machine_dispose(&machine);
    return passed;
}

static void test_arm_block_exact_preflight_refusals(void)
{
    test_case(arm_block_maximum_refusal_case(
                  UINT64_C(32), 19u, UINT64_C(700), UINT64_C(41),
                  UINT64_C(52), GBL_RUN_REASON_TRACE_OUTPUT_FULL),
              "one-short 19-record trace refusal preserves the full LDM state and caller buffer");
    test_case(arm_block_maximum_refusal_case(
                  UINT64_C(32), 20u, UINT64_MAX - UINT64_C(18),
                  UINT64_C(43), UINT64_C(54),
                  GBL_RUN_REASON_TRACE_OUTPUT_FULL),
              "trace sequence overflow refuses the full LDM before any read or refill");
    test_case(arm_block_maximum_refusal_case(
                  UINT64_C(31), 20u, UINT64_C(700), UINT64_C(45),
                  UINT64_C(56), GBL_RUN_REASON_CYCLE_BUDGET),
              "one-short cycle budget refuses all sixteen data reads and PC refill");
    test_case(arm_block_maximum_refusal_case(
                  UINT64_C(32), 20u, UINT64_C(700),
                  UINT64_MAX - UINT64_C(31), UINT64_C(58),
                  GBL_RUN_REASON_COUNTER_OVERFLOW),
              "master-cycle counter overflow refuses the full LDM atomically");
    test_case(arm_block_maximum_refusal_case(
                  UINT64_C(32), 20u, UINT64_C(700), UINT64_C(47),
                  UINT64_MAX, GBL_RUN_REASON_COUNTER_OVERFLOW),
              "retirement counter overflow refuses the full LDM atomically");
}

static bool arm_block_store_trace_one_short(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_machine *before;
    gbl_trace_record records[21] = { { 0 } };
    gbl_trace_record records_before[21] = { { 0 } };
    gbl_trace_buffer trace;
    gbl_run_options options;
    gbl_run_result result;
    const uint16_t register_list = UINT16_C(0xDFFF);
    const uint32_t opcode = encode_arm_block(
        false, true, false, false, 13u, register_list);
    bool loaded;
    bool passed;
    uint8_t index;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (!loaded) {
        return false;
    }
    seed_nondefault_cpu_state(&machine.cpu);
    machine.open_bus = UINT32_C(0xCAFEBABE);
    machine.master_cycles = UINT64_C(123);
    machine.cpu.retired_instructions = UINT64_C(456);
    machine.cpu.usr_r8_14[5] = UINT32_C(0x03000A00);
    for (index = 0u; index < 15u; ++index) {
        machine.iwram[0xA00u + (size_t)index * 4u] = UINT8_C(0xE7);
        machine.iwram[0xA01u + (size_t)index * 4u] = UINT8_C(0xD6);
        machine.iwram[0xA02u + (size_t)index * 4u] = UINT8_C(0xC5);
        machine.iwram[0xA03u + (size_t)index * 4u] = UINT8_C(0xB4);
    }
    for (index = 0u; index < 21u; ++index) {
        records[index] = arm_block_trace_marker(
            UINT64_C(0x3000) + (uint64_t)index);
        records_before[index] = records[index];
    }
    trace = (gbl_trace_buffer){ records, 17u, 1u, UINT64_C(900) };
    prepare_arm_instruction(&machine, opcode, TEST_CPSR_SYSTEM);
    before = malloc(sizeof(*before));
    if (before == NULL) {
        gbl_machine_dispose(&machine);
        return false;
    }
    *before = machine;
    options = (gbl_run_options){
        .cycle_budget = UINT64_C(23),
        .unit_limit = UINT64_C(1),
        .category_mask =
            (uint32_t)(GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS),
        .trace_buffer = &trace
    };
    passed = gbl_cpu_run(&machine, &options, &result) == GBL_RUN_STATUS_OK &&
             result.termination == GBL_RUN_TRACE_OUTPUT_FULL &&
             result.reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL &&
             result.cycles == 0u && result.instructions == 0u &&
             trace.records == records && trace.capacity == 17u &&
             trace.count == 1u && trace.next_sequence == UINT64_C(900) &&
             arm_block_trace_records_equal(records, records_before) &&
             gbl_test_canonical_equal(before, &machine) &&
             gbl_test_same_instance_identity_equal(before, &machine);
    free(before);
    gbl_machine_dispose(&machine);
    return passed;
}

static void test_arm_block_store_refusal_is_atomic(void)
{
    test_case(arm_block_store_trace_one_short(),
              "one-short STM trace capacity refuses before any of fifteen stores");
}

static bool arm_block_alignment_case(bool load)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_trace_record records[4] = { { 0 } };
    gbl_trace_buffer trace = { records, 4u, 0u, UINT64_C(50) };
    gbl_run_result result;
    const uint32_t base = load ? UINT32_C(0x03000903)
                               : UINT32_C(0x03000A03);
    const uint32_t bus_address = base & ~UINT32_C(3);
    const uint32_t data = load ? UINT32_C(0x13579BDF)
                               : UINT32_C(0x2468ACE0);
    const uint32_t opcode = encode_arm_block(
        false, true, false, load, 0u, UINT16_C(0x0002));
    bool loaded;
    bool passed;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[0] = base;
        if (load) {
            write_word(machine.iwram, 0x900u, data);
            write_word(machine.iwram, 0x904u, UINT32_C(0xFEDCBA98));
        } else {
            machine.cpu.r0_7[1] = data;
        }
        passed = run_arm_instruction_with_trace(
                     &machine, opcode, TEST_CPSR_SYSTEM,
                     load ? UINT64_C(8) : UINT64_C(9),
                     &trace, &result) &&
                 result.termination == GBL_RUN_PROGRESS &&
                 result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                 result.cycles == (load ? UINT64_C(8) : UINT64_C(9)) &&
                 trace.count == 3u &&
                 records[1].category == GBL_TRACE_BUS &&
                 records[1].access_class == GBL_BUS_CLASS_NONSEQUENTIAL &&
                 records[1].address == bus_address &&
                 records[1].width == 4u &&
                 records[2].access_class ==
                     (load ? GBL_BUS_CLASS_SEQUENTIAL
                           : GBL_BUS_CLASS_NONSEQUENTIAL);
        if (load) {
            passed = passed && machine.cpu.r0_7[1] == data &&
                     records[1].value == data;
        } else {
            passed = passed &&
                     read_test_word(
                         machine.iwram,
                         (size_t)(bus_address - UINT32_C(0x03000000))) ==
                         data;
        }
        gbl_machine_dispose(&machine);
    } else {
        passed = false;
    }
    return passed;
}

static void test_arm_block_alignment_policy(void)
{
    test_case(arm_block_alignment_case(true),
              "unaligned LDM aligns its bus address down without scalar rotation");
    test_case(arm_block_alignment_case(false),
              "unaligned STM aligns its bus address down before storing a word");
}

static void test_arm_block_address_wraps_modulo32(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_trace_record records[4] = { { 0 } };
    gbl_trace_buffer trace = { records, 4u, 0u, UINT64_C(100) };
    gbl_run_result result;
    const uint32_t opcode = encode_arm_block(
        false, true, false, false, 0u, UINT16_C(0x0006));
    bool loaded;
    bool passed;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[0] = UINT32_C(0xFFFFFFFC);
        machine.cpu.r0_7[1] = UINT32_C(0x12345678);
        machine.cpu.r0_7[2] = UINT32_C(0x9ABCDEF0);
        passed = run_arm_instruction_with_trace(
                     &machine, opcode, TEST_CPSR_SYSTEM, UINT64_C(10),
                     &trace, &result) &&
                 result.termination == GBL_RUN_PROGRESS &&
                 result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                 result.cycles == UINT64_C(10) && trace.count == 4u &&
                 records[1].category == GBL_TRACE_BUS &&
                 records[1].address == UINT32_C(0xFFFFFFFC) &&
                 records[2].category == GBL_TRACE_BUS &&
                 records[2].address == 0u;
        gbl_machine_dispose(&machine);
    } else {
        passed = false;
    }
    test_case(passed,
              "STMIA transfer addresses advance in unsigned modulo-32-bit order");
}

static uint32_t arm_block_mode_register(const gbl_cpu_state *cpu,
                                        uint32_t mode,
                                        uint8_t register_index)
{
    const uint32_t bank = mode & TEST_CPSR_MODE_MASK;

    if (register_index < 8u) {
        return cpu->r0_7[register_index];
    }
    if (bank == TEST_CPSR_FIQ) {
        return cpu->fiq_r8_14[(size_t)register_index - 8u];
    }
    if (register_index <= 12u) {
        return cpu->usr_r8_14[(size_t)register_index - 8u];
    }
    switch (bank) {
    case TEST_CPSR_IRQ:
        return cpu->irq_r13_14[(size_t)register_index - 13u];
    case TEST_CPSR_SVC:
        return cpu->svc_r13_14[(size_t)register_index - 13u];
    case TEST_CPSR_ABT:
        return cpu->abt_r13_14[(size_t)register_index - 13u];
    case TEST_CPSR_UND:
        return cpu->und_r13_14[(size_t)register_index - 13u];
    default:
        return cpu->usr_r8_14[(size_t)register_index - 8u];
    }
}

static bool run_arm_block_in_mode(gbl_machine *machine, uint32_t opcode,
                                  uint32_t cpsr, uint64_t cycle_budget,
                                  gbl_trace_buffer *trace,
                                  gbl_run_result *result)
{
    if (cycle_budget != 0u && cycle_budget <= UINT64_MAX - UINT64_C(8)) {
        cycle_budget += UINT64_C(8);
    }
    prepare_arm_instruction(machine, opcode, cpsr);
    machine->cpu.cpsr = cpsr;
    if (trace == NULL) {
        const bool ran = run_units(machine, cycle_budget, UINT64_C(1), result);
        return ran;
    }
    {
        const bool ran = run_traced_units(
            machine, cycle_budget, UINT64_C(1),
            GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS, trace, result);
        return ran;
    }
}

static void test_arm_block_user_bank_transfers(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_trace_record records[9] = { { 0 } };
    gbl_trace_buffer trace = { records, 9u, 0u, UINT64_C(100) };
    gbl_run_result result = { 0 };
    const uint32_t base = UINT32_C(0x03000100);
    const uint16_t banked_registers = UINT16_C(0x7F00);
    const uint32_t store_opcode = encode_arm_block_user(
        false, true, false, false, 0u, banked_registers);
    const uint32_t load_opcode = encode_arm_block_user(
        false, true, false, true, 0u, banked_registers);
    uint32_t expected_load[7];
    bool loaded;
    bool passed;
    size_t index;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (!loaded) {
        test_case(false,
                  "privileged STM^ and LDM^ use the User register bank in FIQ mode");
        test_case(false,
                  "FIQ-private registers remain separate from User-bank LDM^ results");
        return;
    }

    machine.cpu.r0_7[0] = base;
    for (index = 0u; index < 7u; ++index) {
        machine.cpu.usr_r8_14[index] =
            UINT32_C(0x81000000) + (uint32_t)index * UINT32_C(0x101);
        machine.cpu.fiq_r8_14[index] =
            UINT32_C(0xF1000000) + (uint32_t)index * UINT32_C(0x101);
    }
    passed = run_arm_block_in_mode(
                 &machine, store_opcode, TEST_CPSR_FIQ, UINT64_C(8),
                 &trace, &result) &&
             result.termination == GBL_RUN_PROGRESS &&
             result.instructions == 1u && result.cycles == 15u &&
             trace.count == 9u && trace.records == records &&
             trace.next_sequence == UINT64_C(109) &&
             records[8].category == GBL_TRACE_BUS &&
             records[8].address == UINT32_C(0x08000008) &&
             records[8].access_class == GBL_BUS_CLASS_NONSEQUENTIAL;
    for (index = 0u; passed && index < 7u; ++index) {
        const uint32_t value =
            UINT32_C(0x81000000) + (uint32_t)index * UINT32_C(0x101);
        const gbl_trace_record *record = &records[index + 1u];

        passed = read_test_word(machine.iwram, 0x100u + index * 4u) == value &&
                 record->category == GBL_TRACE_BUS &&
                 record->address == base + (uint32_t)index * 4u &&
                 record->access_class ==
                     (index == 0u ? GBL_BUS_CLASS_NONSEQUENTIAL
                                  : GBL_BUS_CLASS_SEQUENTIAL);
    }
    test_case(passed,
              "privileged STM^ captures and stores the User r8-r14 bank in FIQ mode");

    for (index = 0u; index < 7u; ++index) {
        expected_load[index] =
            UINT32_C(0xA7000000) + (uint32_t)index * UINT32_C(0x202);
        write_word(machine.iwram, 0x100u + index * 4u,
                   expected_load[index]);
        records[index] = arm_block_trace_marker(UINT64_C(0x4000) + index);
    }
    trace = (gbl_trace_buffer){ records, 9u, 0u, UINT64_C(200) };
    passed = run_arm_block_in_mode(
                 &machine, load_opcode, TEST_CPSR_FIQ, UINT64_C(9),
                 &trace, &result) &&
             result.termination == GBL_RUN_PROGRESS &&
             result.instructions == 1u && result.cycles == 14u &&
             trace.count == 9u && trace.next_sequence == UINT64_C(209) &&
             machine.cpu.r0_7[0] == base &&
             (machine.cpu.cpsr & TEST_CPSR_MODE_MASK) == TEST_CPSR_FIQ &&
             records[8].category == GBL_TRACE_BUS &&
             records[8].address == UINT32_C(0x08000008) &&
             records[8].access_class == GBL_BUS_CLASS_SEQUENTIAL;
    for (index = 0u; passed && index < 7u; ++index) {
        passed = machine.cpu.usr_r8_14[index] == expected_load[index] &&
                 machine.cpu.fiq_r8_14[index] ==
                     UINT32_C(0xF1000000) +
                         (uint32_t)index * UINT32_C(0x101) &&
                 records[index + 1u].address ==
                     base + (uint32_t)index * 4u &&
                 records[index + 1u].value == expected_load[index];
    }
    test_case(passed,
              "FIQ-private registers remain separate from User-bank LDM^ results");
    gbl_machine_dispose(&machine);
}

static void test_arm_block_user_bank_banked_base(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_trace_record records[4] = { { 0 } };
    gbl_trace_buffer trace = { records, 4u, 0u, UINT64_C(300) };
    gbl_run_result result = { 0 };
    const uint32_t fiq_base = UINT32_C(0x03000300);
    const uint32_t user_base = UINT32_C(0x03000380);
    const uint32_t user_r9_source = UINT32_C(0xB1B2B3B4);
    const uint32_t load_user_r8 = UINT32_C(0xA1A2A3A4);
    const uint32_t load_user_r9 = UINT32_C(0xC1C2C3C4);
    const uint32_t fiq_r9 = UINT32_C(0xF1F2F3F4);
    const uint32_t fiq_first_sentinel = UINT32_C(0xDEADBEEF);
    const uint32_t fiq_second_sentinel = UINT32_C(0xC001D00D);
    const uint32_t user_first_sentinel = UINT32_C(0xA55AA55A);
    const uint32_t user_second_sentinel = UINT32_C(0x5AA55AA5);
    const uint16_t register_list = UINT16_C(0x0300);
    const uint32_t store_opcode = encode_arm_block_user(
        false, true, false, false, 8u, register_list);
    const uint32_t load_opcode = encode_arm_block_user(
        false, true, false, true, 8u, register_list);
    bool loaded;
    bool store_passed;
    bool load_passed;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (!loaded) {
        test_case(false,
                  "FIQ STM^ with Rn=R8 uses FIQ base and User r8/r9 data");
        test_case(false,
                  "FIQ LDM^ with Rn=R8 uses FIQ base and updates User r8/r9");
        return;
    }

    machine.cpu.fiq_r8_14[0] = fiq_base;
    machine.cpu.fiq_r8_14[1] = fiq_r9;
    machine.cpu.usr_r8_14[0] = user_base;
    machine.cpu.usr_r8_14[1] = user_r9_source;
    write_word(machine.iwram, 0x300u, fiq_first_sentinel);
    write_word(machine.iwram, 0x304u, fiq_second_sentinel);
    write_word(machine.iwram, 0x380u, user_first_sentinel);
    write_word(machine.iwram, 0x384u, user_second_sentinel);

    store_passed = run_arm_block_in_mode(
                       &machine, store_opcode, TEST_CPSR_FIQ, UINT64_C(3),
                       &trace, &result) &&
                   result.termination == GBL_RUN_PROGRESS &&
                   result.instructions == UINT64_C(1) &&
                   result.cycles == UINT64_C(10) && trace.count == 4u &&
                   trace.next_sequence == UINT64_C(304) &&
                   records[1].category == GBL_TRACE_BUS &&
                   records[1].address == UINT32_C(0x03000300) &&
                   records[2].category == GBL_TRACE_BUS &&
                   records[2].address == UINT32_C(0x03000304) &&
                   records[3].category == GBL_TRACE_BUS &&
                   records[3].address == UINT32_C(0x08000008) &&
                   machine.cpu.fiq_r8_14[0] == fiq_base &&
                   machine.cpu.fiq_r8_14[1] == fiq_r9 &&
                   machine.cpu.usr_r8_14[0] == user_base &&
                   machine.cpu.usr_r8_14[1] == user_r9_source &&
                   read_test_word(machine.iwram, 0x300u) == user_base &&
                   read_test_word(machine.iwram, 0x304u) == user_r9_source &&
                   read_test_word(machine.iwram, 0x380u) ==
                       user_first_sentinel &&
                   read_test_word(machine.iwram, 0x384u) ==
                       user_second_sentinel;
    test_case(store_passed,
              "FIQ STM^ with Rn=R8 uses FIQ base and User r8/r9 data");

    write_word(machine.iwram, 0x300u, load_user_r8);
    write_word(machine.iwram, 0x304u, load_user_r9);
    write_word(machine.iwram, 0x380u, user_first_sentinel);
    write_word(machine.iwram, 0x384u, user_second_sentinel);
    trace = (gbl_trace_buffer){ records, 4u, 0u, UINT64_C(400) };
    load_passed = run_arm_block_in_mode(
                      &machine, load_opcode, TEST_CPSR_FIQ, UINT64_C(4),
                      &trace, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.instructions == UINT64_C(1) &&
                  result.cycles == UINT64_C(9) && trace.count == 4u &&
                  trace.next_sequence == UINT64_C(404) &&
                  records[1].category == GBL_TRACE_BUS &&
                  records[1].address == UINT32_C(0x03000300) &&
                  records[1].value == load_user_r8 &&
                  records[2].category == GBL_TRACE_BUS &&
                  records[2].address == UINT32_C(0x03000304) &&
                  records[2].value == load_user_r9 &&
                  records[3].category == GBL_TRACE_BUS &&
                  records[3].address == UINT32_C(0x08000008) &&
                  machine.cpu.fiq_r8_14[0] == fiq_base &&
                  machine.cpu.fiq_r8_14[1] == fiq_r9 &&
                  machine.cpu.usr_r8_14[0] == load_user_r8 &&
                  machine.cpu.usr_r8_14[1] == load_user_r9 &&
                  read_test_word(machine.iwram, 0x300u) == load_user_r8 &&
                  read_test_word(machine.iwram, 0x304u) == load_user_r9 &&
                  read_test_word(machine.iwram, 0x380u) ==
                      user_first_sentinel &&
                  read_test_word(machine.iwram, 0x384u) ==
                      user_second_sentinel;
    test_case(load_passed,
              "FIQ LDM^ with Rn=R8 uses FIQ base and updates User r8/r9");
    gbl_machine_dispose(&machine);
}

static bool arm_block_spsr_return_mode_case(uint32_t exception_mode,
                                            size_t spsr_index)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_run_result result = { 0 };
    const uint32_t base = UINT32_C(0x03000200);
    const uint32_t restored_cpsr =
        TEST_CPSR_SYSTEM | TEST_CPSR_T | TEST_CPSR_C;
    const uint16_t list = UINT16_C(0xFF00);
    const uint32_t opcode = encode_arm_block_user(
        false, true, false, true, 0u, list);
    bool loaded;
    bool passed;
    uint8_t index;

    make_empty_image(image);
    write_halfword(image, 0x20u, UINT16_C(0x2007));
    write_halfword(image, 0x22u, UINT16_C(0x2108));
    loaded = machine_load(&machine, image);
    if (!loaded) {
        return false;
    }
    seed_nondefault_cpu_state(&machine.cpu);
    machine.cpu.r0_7[0] = base;
    machine.cpu.spsr[spsr_index] = restored_cpsr;
    for (index = 0u; index < 7u; ++index) {
        write_word(machine.iwram, 0x200u + (size_t)index * 4u,
                   UINT32_C(0xA8000000) +
                       (uint32_t)index * UINT32_C(0x111));
    }
    write_word(machine.iwram, 0x21Cu, UINT32_C(0x08000021));

    passed = run_arm_block_in_mode(&machine, opcode, exception_mode,
                                   UINT64_C(12), NULL, &result) &&
             result.termination == GBL_RUN_PROGRESS &&
             result.instructions == 1u && result.cycles == UINT64_C(18) &&
             machine.cpu.cpsr == restored_cpsr &&
             machine.cpu.execution_address == UINT32_C(0x08000020) &&
             machine.cpu.pipeline[0].address == UINT32_C(0x08000020) &&
             machine.cpu.pipeline[0].opcode == UINT16_C(0x2007) &&
             machine.cpu.pipeline[0].width == 2u &&
             machine.cpu.pipeline[1].address == UINT32_C(0x08000022) &&
             machine.cpu.pipeline[1].opcode == UINT16_C(0x2108) &&
             machine.cpu.pipeline[1].width == 2u;
    for (index = 8u; passed && index <= 14u; ++index) {
        passed = arm_block_mode_register(&machine.cpu, exception_mode,
                                         index) ==
                 UINT32_C(0xA8000000) +
                     (uint32_t)(index - 8u) * UINT32_C(0x111);
    }
    if (exception_mode == TEST_CPSR_FIQ) {
        for (index = 0u; passed && index < 7u; ++index) {
            passed = machine.cpu.usr_r8_14[index] ==
                     UINT32_C(0x22000000) + (uint32_t)index;
        }
    } else {
        for (index = 0u; passed && index < 7u; ++index) {
            passed = machine.cpu.fiq_r8_14[index] ==
                     UINT32_C(0x33000000) + (uint32_t)index;
        }
    }
    passed = passed && run_units(&machine, UINT64_C(3), UINT64_C(1),
                                 &result) &&
             result.termination == GBL_RUN_PROGRESS &&
             result.instructions == 1u && result.cycles == UINT64_C(3) &&
             machine.cpu.r0_7[0] == 7u &&
             (machine.cpu.cpsr & (TEST_CPSR_T | TEST_CPSR_MODE_MASK)) ==
                 (TEST_CPSR_T | TEST_CPSR_SYSTEM) &&
             machine.cpu.execution_address == UINT32_C(0x08000022) &&
             machine.cpu.pipeline[0].width == 2u;
    gbl_machine_dispose(&machine);
    return passed;
}

static void test_arm_block_spsr_return_modes(void)
{
    static const struct {
        uint32_t mode;
        size_t spsr_index;
        const char *name;
    } cases[] = {
        { TEST_CPSR_FIQ, 0u, "FIQ" },
        { TEST_CPSR_IRQ, 1u, "IRQ" },
        { TEST_CPSR_SVC, 2u, "SVC" },
        { TEST_CPSR_ABT, 3u, "Abort" },
        { TEST_CPSR_UND, 4u, "Undefined" }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        char description[160];

        (void)snprintf(
            description, sizeof(description),
            "LDM^ PC returns from %s using captured banked destinations and Thumb SPSR",
            cases[index].name);
        test_case(arm_block_spsr_return_mode_case(
                      cases[index].mode, cases[index].spsr_index),
                  description);
    }
}

static bool arm_block_unpredictable_is_atomic(uint32_t opcode,
                                              uint32_t cpsr,
                                              size_t spsr_index,
                                              uint32_t spsr_value)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_machine before;
    gbl_machine expected;
    gbl_trace_record records[5] = { { 0 } };
    gbl_trace_record records_before[5];
    gbl_trace_buffer trace = {
        records, 5u, 1u, UINT64_C(550)
    };
    gbl_run_options options = {
        UINT64_C(32), UINT64_C(1), GBL_TRACE_CATEGORY_MASK, &trace
    };
    gbl_run_result result = { 0 };
    bool loaded;
    bool passed = false;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (!loaded) {
        return false;
    }
    seed_nondefault_cpu_state(&machine.cpu);
    machine.cpu.r0_7[0] = UINT32_C(0x03000100);
    machine.cpu.spsr[spsr_index] = spsr_value;
    write_word(machine.iwram, 0x100u, UINT32_C(0x12345678));
    write_word(machine.iwram, 0x104u, UINT32_C(0x08000020));
    records[0] = arm_block_trace_marker(UINT64_C(0xCAFE));
    memcpy(records_before, records, sizeof(records));
    prepare_arm_instruction(&machine, opcode, cpsr);
    machine.cpu.cpsr = cpsr;
    before = machine;
    expected = before;
    expected.cpu.stopped = true;
    expected.cpu.stop_reason = GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION;
    passed = gbl_cpu_run(&machine, &options, &result) == GBL_RUN_STATUS_OK &&
             result.termination == GBL_RUN_STOPPED &&
             result.reason == GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION &&
             result.instructions == 0u && result.cycles == 0u &&
             gbl_test_canonical_equal(&expected, &machine) &&
             gbl_test_same_instance_identity_equal(&before, &machine) &&
             trace.records == records && trace.capacity == 5u &&
             trace.count == 1u && trace.next_sequence == UINT64_C(550) &&
             gbl_test_bytes_equal((const uint8_t *)records,
                                  (const uint8_t *)records_before,
                                  sizeof(records));
    gbl_machine_dispose(&machine);
    return passed;
}

static void test_arm_block_user_bank_invalid_forms(void)
{
    const uint32_t stm_user_writeback = encode_arm_block_user(
        false, true, true, false, 0u, UINT16_C(0x0002));
    const uint32_t ldm_user_writeback = encode_arm_block_user(
        false, true, true, true, 0u, UINT16_C(0x0002));
    const uint32_t ldm_user_bank_pc = encode_arm_block_user(
        false, true, false, true, 0u, UINT16_C(0x8001));
    const uint32_t ldm_user_bank_no_pc = encode_arm_block_user(
        false, true, false, true, 0u, UINT16_C(0x0002));
    const uint32_t stm_user_bank = encode_arm_block_user(
        false, true, false, false, 0u, UINT16_C(0x0002));

    test_case(arm_block_unpredictable_is_atomic(
                  stm_user_writeback, TEST_CPSR_FIQ, 0u, 0u),
              "STM^ writeback is rejected before effects in a privileged mode");
    test_case(arm_block_unpredictable_is_atomic(
                  ldm_user_writeback, TEST_CPSR_SVC, 2u, 0u),
              "LDM^ without PC rejects W=1 before effects");
    test_case(arm_block_unpredictable_is_atomic(
                  ldm_user_bank_pc, TEST_CPSR_USER, 0u, 0u),
              "LDM^ PC without an SPSR is rejected in User mode before reads");
    test_case(arm_block_unpredictable_is_atomic(
                  ldm_user_bank_pc, TEST_CPSR_SYSTEM, 0u, 0u),
              "LDM^ PC without an SPSR is rejected in System mode before reads");
    test_case(arm_block_unpredictable_is_atomic(
                  ldm_user_bank_no_pc, TEST_CPSR_USER, 0u, 0u),
              "LDM^ user-bank form is rejected in User mode before reads");
    test_case(arm_block_unpredictable_is_atomic(
                  ldm_user_bank_no_pc, TEST_CPSR_SYSTEM, 0u, 0u),
              "LDM^ user-bank form is rejected in System mode before reads");
    test_case(arm_block_unpredictable_is_atomic(
                  stm_user_bank, TEST_CPSR_USER, 0u, 0u),
              "STM^ user-bank form is rejected in User mode before stores");
    test_case(arm_block_unpredictable_is_atomic(
                  stm_user_bank, TEST_CPSR_SYSTEM, 0u, 0u),
              "STM^ user-bank form is rejected in System mode before stores");
    test_case(arm_block_unpredictable_is_atomic(
                  ldm_user_bank_pc, TEST_CPSR_SVC, 2u, 0u),
              "LDM^ PC rejects an invalid saved CPSR mode before any load");
}

static bool arm_block_exception_return_trace_case(size_t trace_capacity,
                                                  bool expect_success)
{
    uint8_t image[TEST_IMAGE_SIZE];
    uint32_t expected_values[16];
    gbl_machine machine;
    gbl_machine before;
    gbl_trace_record records[21] = { { 0 } };
    gbl_trace_record records_before[21];
    gbl_trace_buffer trace;
    gbl_run_result result = { 0 };
    const uint32_t opcode = encode_arm_block_user(
        false, true, false, true, 0u, UINT16_MAX);
    bool loaded;
    bool passed;
    uint8_t index;

    loaded = arm_block_prepare_maximum_load(&machine, image,
                                             expected_values);
    if (!loaded) {
        return false;
    }
    machine.cpu.spsr[2] = TEST_CPSR_SYSTEM;
    for (index = 0u; index < 21u; ++index) {
        records[index] = arm_block_trace_marker(
            UINT64_C(0x6000) + (uint64_t)index);
    }
    memcpy(records_before, records, sizeof(records));
    trace = (gbl_trace_buffer){ records, trace_capacity, 0u,
                                UINT64_C(800) };
    prepare_arm_instruction(&machine, opcode, TEST_CPSR_SVC);
    machine.cpu.cpsr = TEST_CPSR_SVC;
    before = machine;
    if (expect_success) {
        passed = run_traced_units(
                     &machine, UINT64_C(32), UINT64_C(1),
                     GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS, &trace,
                     &result) &&
                 result.termination == GBL_RUN_PROGRESS &&
                 result.instructions == 1u && result.cycles == 32u &&
                 machine.cpu.cpsr == TEST_CPSR_SYSTEM &&
                 machine.cpu.execution_address == UINT32_C(0x08000020) &&
                 machine.cpu.pipeline[0].width == 4u &&
                 trace.count == 19u && trace.next_sequence == UINT64_C(819);
        for (index = 0u; passed && index < 16u; ++index) {
            passed = records[(size_t)index + 1u].category == GBL_TRACE_BUS &&
                     records[(size_t)index + 1u].address ==
                         UINT32_C(0x03000800) + (uint32_t)index * 4u &&
                     records[(size_t)index + 1u].value == expected_values[index];
        }
        passed = passed && records[17].address == UINT32_C(0x08000020) &&
                 records[17].width == 4u &&
                 records[18].address == UINT32_C(0x08000024) &&
                 records[18].width == 4u;
    } else {
        passed = run_traced_units(
                     &machine, UINT64_C(32), UINT64_C(1),
                     GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS, &trace,
                     &result) &&
                 result.termination == GBL_RUN_TRACE_OUTPUT_FULL &&
                 result.reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL &&
                 result.instructions == 0u && result.cycles == 0u &&
                 trace.records == records && trace.capacity == trace_capacity &&
                 trace.count == 0u && trace.next_sequence == UINT64_C(800) &&
                 arm_block_trace_records_equal(records, records_before) &&
                 gbl_test_canonical_equal(&before, &machine) &&
                 gbl_test_same_instance_identity_equal(&before, &machine);
    }
    gbl_machine_dispose(&machine);
    return passed;
}

static void test_arm_block_spsr_return_trace_capacity(void)
{
    test_case(arm_block_exception_return_trace_case(19u, true),
              "full LDM^ PC preflights and commits sixteen loads plus two refills in 20 cycles");
    test_case(arm_block_exception_return_trace_case(18u, false),
              "one-short LDM^ PC trace refusal preserves full state and caller records");
}

static void test_arm_block_thumb_wrap_return(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_trace_record records[5] = { { 0 } };
    gbl_trace_buffer trace = { records, 5u, 0u, UINT64_C(900) };
    gbl_run_result result = { 0 };
    const uint32_t opcode = encode_arm_block_user(
        false, true, false, true, 1u, UINT16_C(0x8001));
    bool loaded;
    bool passed;
    uint64_t cycles_after_return;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (!loaded) {
        test_case(false,
                  "LDM^ PC forms a valid Thumb wrap refill pair and stops its next execution as unpredictable");
        return;
    }
    machine.cpu.r0_7[1] = UINT32_C(0x03000100);
    machine.cpu.spsr[2] = TEST_CPSR_SYSTEM | TEST_CPSR_T;
    write_word(machine.iwram, 0x100u, UINT32_C(0x12345678));
    write_word(machine.iwram, 0x104u, UINT32_MAX);
    passed = run_arm_block_in_mode(
                 &machine, opcode, TEST_CPSR_SVC, UINT64_C(6),
                 &trace, &result) &&
             result.termination == GBL_RUN_PROGRESS &&
             result.instructions == 1u && result.cycles == 6u &&
             machine.cpu.cpsr == (TEST_CPSR_SYSTEM | TEST_CPSR_T) &&
             machine.cpu.execution_address == UINT32_C(0xFFFFFFFE) &&
             machine.cpu.pipeline[0].address == UINT32_C(0xFFFFFFFE) &&
             machine.cpu.pipeline[0].width == 2u &&
             machine.cpu.pipeline[1].address == 0u &&
             machine.cpu.pipeline[1].width == 2u &&
             trace.count == 5u && records[3].address == UINT32_C(0xFFFFFFFE) &&
             records[4].address == 0u;
    cycles_after_return = machine.master_cycles;
    passed = passed && run_units(&machine, UINT64_C(1), UINT64_C(1), &result) &&
             result.termination == GBL_RUN_STOPPED &&
             result.reason == GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION &&
             result.instructions == 0u && result.cycles == 0u &&
             machine.master_cycles == cycles_after_return &&
             machine.cpu.stop_reason ==
                 GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION;
    test_case(passed,
              "LDM^ PC forms a valid Thumb wrap refill pair and stops its next execution as unpredictable");
    gbl_machine_dispose(&machine);
}

typedef struct arm_block_edge_mode_case {
    const char *name;
    bool preindexed;
    bool add_offset;
    uint32_t transfer_addresses[3];
    uint32_t updated_base;
    uint32_t empty_transfer_address;
    uint32_t empty_updated_base;
} arm_block_edge_mode_case;

static const arm_block_edge_mode_case arm_block_edge_modes[] = {
    { "IA", false, true,
      { UINT32_C(0x03002000), UINT32_C(0x03002004), UINT32_C(0x03002008) },
      UINT32_C(0x0300200C), UINT32_C(0x03003000), UINT32_C(0x03003040) },
    { "IB", true, true,
      { UINT32_C(0x03002004), UINT32_C(0x03002008), UINT32_C(0x0300200C) },
      UINT32_C(0x0300200C), UINT32_C(0x03003004), UINT32_C(0x03003040) },
    { "DA", false, false,
      { UINT32_C(0x03001FF8), UINT32_C(0x03001FFC), UINT32_C(0x03002000) },
      UINT32_C(0x03001FF4), UINT32_C(0x03003000), UINT32_C(0x03002FC0) },
    { "DB", true, false,
      { UINT32_C(0x03001FF4), UINT32_C(0x03001FF8), UINT32_C(0x03001FFC) },
      UINT32_C(0x03001FF4), UINT32_C(0x03002FFC), UINT32_C(0x03002FC0) }
};

static bool arm_block_empty_list_mode_case(
    const arm_block_edge_mode_case *mode, bool load, bool writeback)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_trace_record records[4] = { { 0 } };
    gbl_trace_buffer trace = { records, 4u, 0u, UINT64_C(600) };
    gbl_run_result result = { 0 };
    const uint32_t base = UINT32_C(0x03003000);
    const uint32_t pc_value = UINT32_C(0x0800000C);
    const uint32_t loaded_pc = UINT32_C(0x08000203);
    const uint32_t aligned_loaded_pc = UINT32_C(0x08000200);
    const uint32_t opcode = encode_arm_block(
        mode->preindexed, mode->add_offset, writeback, load, 4u, 0u);
    const uint32_t expected_base =
        writeback ? mode->empty_updated_base : base;
    const uint32_t expected_trace_count = load ? 4u : 3u;
    const uint32_t expected_cycles = load ? 17u : 9u;
    const size_t memory_offset =
        (size_t)(mode->empty_transfer_address - UINT32_C(0x03000000));
    bool loaded;
    bool passed;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (!loaded) {
        return false;
    }
    machine.cpu.r0_7[4] = base;
    write_word(machine.iwram, memory_offset - 4u, UINT32_C(0xA55AA55A));
    write_word(machine.iwram, memory_offset + 4u, UINT32_C(0x5AA55AA5));
    if (load) {
        write_word(machine.iwram, memory_offset, loaded_pc);
    } else {
        write_word(machine.iwram, memory_offset, UINT32_C(0xDEADBEEF));
    }
    passed = run_arm_instruction_with_trace(
                 &machine, opcode, TEST_CPSR_SYSTEM, expected_cycles,
                 &trace, &result) &&
             result.termination == GBL_RUN_PROGRESS &&
             result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
             result.instructions == 1u && result.cycles == expected_cycles &&
             machine.cpu.r0_7[4] == expected_base &&
             trace.count == expected_trace_count &&
             trace.next_sequence == UINT64_C(600) + expected_trace_count &&
             records[1].category == GBL_TRACE_BUS &&
             records[1].address == mode->empty_transfer_address &&
             records[1].width == 4u &&
             records[1].access_class == GBL_BUS_CLASS_NONSEQUENTIAL &&
             records[1].value == (load ? loaded_pc : 0u);
    if (load) {
        passed = passed &&
                 machine.cpu.execution_address == aligned_loaded_pc &&
                 records[2].address == aligned_loaded_pc &&
                 records[2].width == 4u &&
                 records[2].access_class == GBL_BUS_CLASS_NONSEQUENTIAL &&
                 records[3].address == aligned_loaded_pc + UINT32_C(4) &&
                 records[3].width == 4u &&
                 records[3].access_class == GBL_BUS_CLASS_SEQUENTIAL;
    } else {
        passed = passed &&
                 read_test_word(machine.iwram, memory_offset) == pc_value &&
                 records[2].address == UINT32_C(0x08000008) &&
                 records[2].access_class == GBL_BUS_CLASS_NONSEQUENTIAL;
    }
    passed = passed &&
             read_test_word(machine.iwram, memory_offset - 4u) ==
                 UINT32_C(0xA55AA55A) &&
             read_test_word(machine.iwram, memory_offset + 4u) ==
                 UINT32_C(0x5AA55AA5);
    gbl_machine_dispose(&machine);
    return passed;
}

static void test_arm_block_empty_list_mode_matrix(void)
{
    size_t mode_index;
    unsigned int operation_index;
    unsigned int writeback_index;

    for (mode_index = 0u;
         mode_index < sizeof(arm_block_edge_modes) /
                          sizeof(arm_block_edge_modes[0]);
         ++mode_index) {
        for (operation_index = 0u; operation_index < 2u;
             ++operation_index) {
            for (writeback_index = 0u; writeback_index < 2u;
                 ++writeback_index) {
                char description[176];
                const bool load = operation_index != 0u;
                const bool writeback = writeback_index != 0u;

                (void)snprintf(
                    description, sizeof(description),
                    "empty-list %s%s %s transfers PC at its literal %s address",
                    load ? "LDM" : "STM", writeback ? "!" : "",
                    arm_block_edge_modes[mode_index].name,
                    arm_block_edge_modes[mode_index].name);
                test_case(arm_block_empty_list_mode_case(
                              &arm_block_edge_modes[mode_index], load,
                              writeback),
                          description);
            }
        }
    }
}

static bool arm_block_base_in_list_case(
    const arm_block_edge_mode_case *mode, size_t base_position,
    bool load, bool writeback)
{
    static const uint8_t registers[3][3] = {
        { 4u, 6u, 8u }, { 2u, 4u, 8u }, { 2u, 3u, 4u }
    };
    static const uint16_t register_lists[3] = {
        UINT16_C(0x0150), UINT16_C(0x0114), UINT16_C(0x001C)
    };
    static const uint32_t load_values[3] = {
        UINT32_C(0xC0010001), UINT32_C(0xC0020002), UINT32_C(0xC0030003)
    };
    const uint8_t base_register = 4u;
    const uint32_t base = UINT32_C(0x03002000);
    const uint32_t before_sentinel = UINT32_C(0xA55AA55A);
    const uint32_t after_sentinel = UINT32_C(0x5AA55AA5);
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_trace_record records[5] = { { 0 } };
    gbl_trace_buffer trace = { records, 5u, 0u, UINT64_C(700) };
    gbl_run_result result = { 0 };
    const uint32_t opcode = encode_arm_block(
        mode->preindexed, mode->add_offset, writeback, load, base_register,
        register_lists[base_position]);
    const uint32_t expected_cycles = load ? 10u : 11u;
    size_t index;
    bool loaded;
    bool passed;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (!loaded) {
        return false;
    }
    machine.cpu.r0_7[base_register] = base;
    for (index = 0u; index < 3u; ++index) {
        const uint8_t register_index = registers[base_position][index];
        const size_t memory_offset = (size_t)(
            mode->transfer_addresses[index] - UINT32_C(0x03000000));

        if (load) {
            write_word(machine.iwram, memory_offset, load_values[index]);
        } else {
            const uint32_t value = register_index == base_register
                                       ? base
                                       : UINT32_C(0xA0000000) |
                                             (uint32_t)register_index;

            if (register_index <= 7u) {
                machine.cpu.r0_7[register_index] = value;
            } else {
                machine.cpu.usr_r8_14[(size_t)register_index - 8u] = value;
            }
            write_word(machine.iwram, memory_offset, UINT32_C(0xDEADBEEF));
        }
    }
    write_word(
        machine.iwram,
        (size_t)(mode->transfer_addresses[0] - UINT32_C(0x03000000) -
                 UINT32_C(4)),
        before_sentinel);
    write_word(
        machine.iwram,
        (size_t)(mode->transfer_addresses[2] + UINT32_C(4) -
                 UINT32_C(0x03000000)),
        after_sentinel);
    passed = run_arm_instruction_with_trace(
                 &machine, opcode, TEST_CPSR_SYSTEM, expected_cycles,
                 &trace, &result) &&
             result.termination == GBL_RUN_PROGRESS &&
             result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
             result.instructions == 1u && result.cycles == expected_cycles &&
             trace.count == 5u && trace.next_sequence == UINT64_C(705) &&
             records[4].category == GBL_TRACE_BUS &&
             records[4].address == UINT32_C(0x08000008) &&
             records[4].access_class ==
                 (load ? GBL_BUS_CLASS_SEQUENTIAL
                       : GBL_BUS_CLASS_NONSEQUENTIAL);
    for (index = 0u; passed && index < 3u; ++index) {
        const uint8_t register_index = registers[base_position][index];
        const uint32_t source_value =
            register_index == base_register
                ? (writeback && base_position != 0u
                       ? mode->updated_base
                       : base)
                : (UINT32_C(0xA0000000) | (uint32_t)register_index);
        const size_t memory_offset = (size_t)(
            mode->transfer_addresses[index] - UINT32_C(0x03000000));
        const gbl_trace_record *record = &records[index + 1u];

        passed = record->category == GBL_TRACE_BUS &&
                 record->address == mode->transfer_addresses[index] &&
                 record->width == 4u &&
                 record->access_class ==
                     (index == 0u ? GBL_BUS_CLASS_NONSEQUENTIAL
                                  : GBL_BUS_CLASS_SEQUENTIAL);
        if (load) {
            passed = passed &&
                     arm_block_mode_register(&machine.cpu, TEST_CPSR_SYSTEM,
                                             register_index) ==
                         load_values[index] &&
                     record->value == load_values[index];
        } else {
            passed = passed &&
                     read_test_word(machine.iwram, memory_offset) ==
                         source_value;
        }
    }
    if (load) {
        passed = passed &&
                 machine.cpu.r0_7[base_register] ==
                     load_values[base_position];
    } else {
        passed = passed &&
                 machine.cpu.r0_7[base_register] ==
                     (writeback ? mode->updated_base : base);
    }
    passed = passed &&
             read_test_word(
                 machine.iwram,
                 (size_t)(mode->transfer_addresses[0] -
                          UINT32_C(0x03000000) - UINT32_C(4))) ==
                 before_sentinel &&
             read_test_word(
                 machine.iwram,
                 (size_t)(mode->transfer_addresses[2] + UINT32_C(4) -
                          UINT32_C(0x03000000))) == after_sentinel;
    gbl_machine_dispose(&machine);
    return passed;
}

static void test_arm_block_base_alias_matrix(void)
{
    size_t mode_index;
    size_t base_position;
    unsigned int operation_index;
    unsigned int writeback_index;

    for (mode_index = 0u;
         mode_index < sizeof(arm_block_edge_modes) /
                          sizeof(arm_block_edge_modes[0]);
         ++mode_index) {
        for (base_position = 0u; base_position < 3u; ++base_position) {
            for (operation_index = 0u; operation_index < 2u;
                 ++operation_index) {
                for (writeback_index = 0u; writeback_index < 2u;
                     ++writeback_index) {
                    char description[192];
                    const bool load = operation_index != 0u;
                    const bool writeback = writeback_index != 0u;
                    const char *position = base_position == 0u
                                               ? "first"
                                               : (base_position == 1u
                                                      ? "middle"
                                                      : "last");

                    (void)snprintf(
                        description, sizeof(description),
                        "%s%s %s with R4 %s keeps literal transfer slots and ARMv4 base policy",
                        load ? "LDM" : "STM", writeback ? "!" : "",
                        arm_block_edge_modes[mode_index].name, position);
                    test_case(arm_block_base_in_list_case(
                                  &arm_block_edge_modes[mode_index],
                                  base_position, load, writeback),
                              description);
                }
            }
        }
    }
}

static bool arm_block_empty_s_store_case(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_trace_record records[3] = { { 0 } };
    gbl_trace_buffer trace = { records, 3u, 0u, UINT64_C(800) };
    gbl_run_result result = { 0 };
    const uint32_t base = UINT32_C(0x03003400);
    const uint32_t opcode = encode_arm_block_user(
        false, true, false, false, 4u, 0u);
    bool loaded;
    bool passed;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (!loaded) {
        return false;
    }
    machine.cpu.r0_7[4] = base;
    passed = run_arm_block_in_mode(
                 &machine, opcode, TEST_CPSR_FIQ, UINT64_C(2), &trace,
                 &result) &&
             result.termination == GBL_RUN_PROGRESS &&
             result.instructions == 1u && result.cycles == 9u &&
             machine.cpu.r0_7[4] == base && trace.count == 3u &&
             records[1].address == base &&
             read_test_word(machine.iwram, 0x3400u) ==
                 UINT32_C(0x0800000C);
    gbl_machine_dispose(&machine);
    return passed;
}

static bool arm_block_empty_s_return_case(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_trace_record records[4] = { { 0 } };
    gbl_trace_buffer trace = { records, 4u, 0u, UINT64_C(850) };
    gbl_run_result result = { 0 };
    const uint32_t base = UINT32_C(0x03003500);
    const uint32_t loaded_pc = UINT32_C(0x08000303);
    const uint32_t opcode = encode_arm_block_user(
        false, true, true, true, 4u, 0u);
    bool loaded;
    bool passed;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (!loaded) {
        return false;
    }
    machine.cpu.r0_7[4] = base;
    machine.cpu.spsr[2] = TEST_CPSR_SYSTEM | TEST_CPSR_T;
    write_word(machine.iwram, 0x3500u, loaded_pc);
    passed = run_arm_block_in_mode(
                 &machine, opcode, TEST_CPSR_SVC, UINT64_C(5), &trace,
                 &result) &&
             result.termination == GBL_RUN_PROGRESS &&
             result.instructions == 1u && result.cycles == 11u &&
             machine.cpu.cpsr == (TEST_CPSR_SYSTEM | TEST_CPSR_T) &&
             machine.cpu.execution_address == UINT32_C(0x08000302) &&
             machine.cpu.r0_7[4] == base + UINT32_C(0x40) &&
             trace.count == 4u && records[1].address == base &&
             records[2].address == UINT32_C(0x08000302) &&
             records[2].width == 2u &&
             records[3].address == UINT32_C(0x08000304) &&
             records[3].width == 2u;
    gbl_machine_dispose(&machine);
    return passed;
}

static void test_arm_block_empty_list_s_mode_forms(void)
{
    test_case(arm_block_empty_s_store_case(),
              "empty STM^ transfers the User-bank PC source from privileged FIQ mode");
    test_case(arm_block_empty_s_return_case(),
              "empty LDM^ treats implicit PC as exception return and restores Thumb SPSR");
}

static bool arm_block_edge_trace_refusal_case(bool empty_list)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_machine *before;
    gbl_trace_record records[21] = { { 0 } };
    gbl_trace_record records_before[21] = { { 0 } };
    gbl_trace_buffer trace;
    gbl_run_options options;
    gbl_run_result result = { 0 };
    const uint32_t base = empty_list ? UINT32_C(0x03003100)
                                     : UINT32_C(0x03002000);
    const uint32_t opcode = empty_list
                                ? encode_arm_block(false, true, true, true,
                                                   4u, 0u)
                                : encode_arm_block(false, true, true, true,
                                                   4u, UINT16_C(0x0150));
    const size_t trace_capacity = empty_list ? 4u : 5u;
    const uint64_t next_sequence = UINT64_C(950);
    size_t index;
    bool loaded;
    bool passed;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (!loaded) {
        return false;
    }
    seed_nondefault_cpu_state(&machine.cpu);
    machine.cpu.r0_7[4] = base;
    machine.open_bus = UINT32_C(0xD00DF00D);
    machine.master_cycles = UINT64_C(951);
    machine.cpu.retired_instructions = UINT64_C(952);
    if (empty_list) {
        write_word(machine.iwram, 0x100u, UINT32_C(0x08000400));
    } else {
        write_word(machine.iwram, 0x2000u, UINT32_C(0xC0010001));
        write_word(machine.iwram, 0x2004u, UINT32_C(0xC0020002));
        write_word(machine.iwram, 0x2008u, UINT32_C(0xC0030003));
    }
    for (index = 0u; index < 21u; ++index) {
        records[index] = arm_block_trace_marker(
            UINT64_C(0x5000) + (uint64_t)index);
        records_before[index] = records[index];
    }
    trace = (gbl_trace_buffer){ records, trace_capacity, 1u, next_sequence };
    prepare_arm_instruction(&machine, opcode, TEST_CPSR_SYSTEM);
    before = malloc(sizeof(*before));
    if (before == NULL) {
        gbl_machine_dispose(&machine);
        return false;
    }
    *before = machine;
    options = (gbl_run_options){
        .cycle_budget = empty_list ? UINT64_C(16) : UINT64_C(10),
        .unit_limit = UINT64_C(1),
        .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
        .trace_buffer = &trace
    };
    passed = gbl_cpu_run(&machine, &options, &result) == GBL_RUN_STATUS_OK &&
             result.termination == GBL_RUN_TRACE_OUTPUT_FULL &&
             result.reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL &&
             result.instructions == 0u && result.cycles == 0u &&
             trace.records == records && trace.capacity == trace_capacity &&
             trace.count == 1u && trace.next_sequence == next_sequence &&
             arm_block_trace_records_equal(records, records_before) &&
             gbl_test_canonical_equal(before, &machine) &&
             gbl_test_same_instance_identity_equal(before, &machine);
    free(before);
    gbl_machine_dispose(&machine);
    return passed;
}

static void test_arm_block_edge_atomic_refusals(void)
{
    test_case(arm_block_edge_trace_refusal_case(true),
              "one-short empty LDM PC trace refusal preserves machine and caller buffers");
    test_case(arm_block_edge_trace_refusal_case(false),
              "one-short LDM base-in-list trace refusal preserves machine and caller buffers");
}

static bool arm_block_full_wrap_trace_case(bool one_short)
{
    static const uint32_t addresses[16] = {
        UINT32_C(0xFFFFFFC4), UINT32_C(0xFFFFFFC8), UINT32_C(0xFFFFFFCC),
        UINT32_C(0xFFFFFFD0), UINT32_C(0xFFFFFFD4), UINT32_C(0xFFFFFFD8),
        UINT32_C(0xFFFFFFDC), UINT32_C(0xFFFFFFE0), UINT32_C(0xFFFFFFE4),
        UINT32_C(0xFFFFFFE8), UINT32_C(0xFFFFFFEC), UINT32_C(0xFFFFFFF0),
        UINT32_C(0xFFFFFFF4), UINT32_C(0xFFFFFFF8), UINT32_C(0xFFFFFFFC),
        UINT32_C(0x00000000)
    };
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine;
    gbl_machine *before = NULL;
    gbl_trace_record records[21] = { { 0 } };
    gbl_trace_record records_before[21] = { { 0 } };
    gbl_trace_buffer trace;
    gbl_run_options options;
    gbl_run_result result = { 0 };
    const uint64_t initial_sequence = UINT64_C(1000);
    size_t index;
    bool loaded;
    bool passed;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (!loaded) {
        return false;
    }
    seed_nondefault_cpu_state(&machine.cpu);
    machine.cpu.r0_7[0] = UINT32_C(0xFFFFFFC4);
    machine.open_bus = UINT32_C(0xFACEB00C);
    for (index = 0u; index < 21u; ++index) {
        records[index] = arm_block_trace_marker(
            UINT64_C(0x6000) + (uint64_t)index);
        records_before[index] = records[index];
    }
    trace = (gbl_trace_buffer){ records, 18u,
                                one_short ? 1u : 0u, initial_sequence };
    prepare_arm_instruction(&machine,
                            encode_arm_block(false, true, false, false, 0u,
                                             UINT16_MAX),
                            TEST_CPSR_SYSTEM);
    if (one_short) {
        before = malloc(sizeof(*before));
        if (before == NULL) {
            gbl_machine_dispose(&machine);
            return false;
        }
        *before = machine;
    }
    options = (gbl_run_options){
        .cycle_budget = UINT64_C(24),
        .unit_limit = UINT64_C(1),
        .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
        .trace_buffer = &trace
    };
    passed = gbl_cpu_run(&machine, &options, &result) == GBL_RUN_STATUS_OK;
    if (one_short) {
        passed = passed && result.termination == GBL_RUN_TRACE_OUTPUT_FULL &&
                 result.reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL &&
                 result.cycles == 0u && result.instructions == 0u &&
                 trace.records == records && trace.capacity == 18u &&
                 trace.count == 1u &&
                 trace.next_sequence == initial_sequence &&
                 arm_block_trace_records_equal(records, records_before) &&
                 gbl_test_canonical_equal(before, &machine) &&
                 gbl_test_same_instance_identity_equal(before, &machine);
    } else {
        passed = passed && result.termination == GBL_RUN_PROGRESS &&
                 result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                 result.cycles == 24u && result.instructions == 1u &&
                 machine.master_cycles == 24u && trace.count == 18u &&
                 trace.next_sequence == initial_sequence + UINT64_C(18);
        for (index = 0u; passed && index < 16u; ++index) {
            passed = records[index + 1u].category == GBL_TRACE_BUS &&
                     records[index + 1u].address == addresses[index] &&
                     records[index + 1u].width == 4u &&
                     records[index + 1u].access_class ==
                         (index == 0u ? GBL_BUS_CLASS_NONSEQUENTIAL
                                      : GBL_BUS_CLASS_SEQUENTIAL);
        }
        passed = passed && records[17].address == UINT32_C(0x08000008) &&
                 records[17].access_class == GBL_BUS_CLASS_NONSEQUENTIAL;
    }
    free(before);
    gbl_machine_dispose(&machine);
    return passed;
}

static void test_arm_block_full_wrap_capacity(void)
{
    test_case(arm_block_full_wrap_trace_case(false),
              "full STM list transfers literal modulo-32 addresses through an exact 18-record trace");
    test_case(arm_block_full_wrap_trace_case(true),
              "one-short full STM wrap trace refusal preserves full state and caller records");
}

static void test_arm_transfer_preindexed_writeback(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool loaded;
    bool ran = false;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[0] = UINT32_C(0x03000040);
        machine.cpu.r0_7[1] = UINT32_C(0xA1B2C3D4);
        ran = run_arm_instruction(&machine, UINT32_C(0xE5A01004),
                                  TEST_CPSR_SYSTEM, UINT64_C(8), &result);
    }

    test_case(loaded && ran &&
                  machine.iwram[0x44u] == UINT8_C(0xD4) &&
                  machine.iwram[0x45u] == UINT8_C(0xC3) &&
                  machine.iwram[0x46u] == UINT8_C(0xB2) &&
                  machine.iwram[0x47u] == UINT8_C(0xA1) &&
                  machine.cpu.r0_7[0] == UINT32_C(0x03000044),
              "ARM STR pre-indexed writeback stores at adjusted address and updates base");
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
}

typedef struct arm_subword_address_case {
    const char *name;
    bool register_offset;
    bool preindexed;
    bool add_offset;
    bool writeback;
    uint16_t offset;
} arm_subword_address_case;

static const arm_subword_address_case arm_subword_address_cases[] = {
    { "immediate offset U=+", false, true, true, false, UINT16_C(0xA4) },
    { "immediate offset U=-", false, true, false, false, UINT16_C(0xA4) },
    { "immediate pre-index U=+", false, true, true, true, UINT16_C(0xA4) },
    { "immediate pre-index U=-", false, true, false, true, UINT16_C(0xA4) },
    { "immediate post-index U=+", false, false, true, false, UINT16_C(0xA4) },
    { "immediate post-index U=-", false, false, false, false, UINT16_C(0xA4) },
    { "register offset U=+", true, true, true, false, UINT16_C(0x24) },
    { "register offset U=-", true, true, false, false, UINT16_C(0x24) },
    { "register pre-index U=+", true, true, true, true, UINT16_C(0x24) },
    { "register pre-index U=-", true, true, false, true, UINT16_C(0x24) },
    { "register post-index U=+", true, false, true, false, UINT16_C(0x24) },
    { "register post-index U=-", true, false, false, false, UINT16_C(0x24) }
};

static bool arm_subword_form_case(uint8_t transfer_kind,
                                  const arm_subword_address_case *address_case)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_trace_record records[4] = { 0 };
    gbl_trace_buffer trace = { records, 4u, 0u, UINT64_C(40) };
    gbl_run_result result = { 0 };
    const uint32_t initial_base = UINT32_C(0x03000400);
    const uint32_t offset = address_case->offset;
    const uint32_t updated_base = address_case->add_offset
        ? initial_base + offset
        : initial_base - offset;
    const uint32_t access_address = address_case->preindexed
        ? updated_base
        : initial_base;
    const bool writeback = !address_case->preindexed ||
                           address_case->writeback;
    const uint32_t expected_base = writeback ? updated_base : initial_base;
    const bool load = transfer_kind != 1u;
    const bool sign = transfer_kind >= 2u;
    const bool halfword = transfer_kind != 2u;
    const uint8_t width = halfword ? 2u : 1u;
    const uint32_t raw_value = transfer_kind == 0u
        ? UINT32_C(0x00001234)
        : transfer_kind == 2u ? UINT32_C(0x00000080)
        : transfer_kind == 3u ? UINT32_C(0x00008001)
                              : 0u;
    const uint32_t expected_result = transfer_kind == 0u
        ? UINT32_C(0x00001234)
        : transfer_kind == 2u ? UINT32_C(0xFFFFFF80)
        : transfer_kind == 3u ? UINT32_C(0xFFFF8001)
                              : 0u;
    const uint32_t source_value = UINT32_C(0xA1B2C3D4);
    uint32_t opcode;
    size_t index;
    bool saw_data = false;
    bool ran;
    bool observed;

    make_empty_image(image);
    if (!machine_load(&machine, image)) {
        return false;
    }
    machine.cpu.r0_7[0] = initial_base;
    machine.cpu.r0_7[1] = offset;
    machine.cpu.r0_7[2] = source_value;
    if (transfer_kind == 0u) {
        machine.iwram[access_address - UINT32_C(0x03000000)] = UINT8_C(0x34);
        machine.iwram[access_address - UINT32_C(0x03000000) + 1u] =
            UINT8_C(0x12);
    } else if (transfer_kind == 1u) {
        machine.iwram[access_address - UINT32_C(0x03000000)] = UINT8_C(0xEE);
        machine.iwram[access_address - UINT32_C(0x03000000) + 1u] =
            UINT8_C(0xEE);
    } else if (transfer_kind == 2u) {
        machine.iwram[access_address - UINT32_C(0x03000000)] = UINT8_C(0x80);
    } else {
        machine.iwram[access_address - UINT32_C(0x03000000)] = UINT8_C(0x01);
        machine.iwram[access_address - UINT32_C(0x03000000) + 1u] =
            UINT8_C(0x80);
    }
    opcode = encode_arm_subword(
        address_case->register_offset, address_case->preindexed,
        address_case->add_offset, address_case->writeback, load, sign,
        halfword, 0u, 2u, address_case->register_offset
                             ? UINT16_C(1)
                             : address_case->offset);
    ran = run_arm_instruction_with_trace(
        &machine, opcode, TEST_CPSR_SYSTEM, UINT64_C(2), &trace, &result);
    observed = ran &&
        result.termination == GBL_RUN_PROGRESS &&
        result.cycles == UINT64_C(7) &&
        result.instructions == UINT64_C(1) &&
        machine.master_cycles == 7u &&
        machine.cpu.r0_7[0] == expected_base &&
        (load ? machine.cpu.r0_7[2] == expected_result
              : (machine.iwram[access_address - UINT32_C(0x03000000)] ==
                     UINT8_C(0xD4) &&
                 machine.iwram[access_address - UINT32_C(0x03000000) + 1u] ==
                     UINT8_C(0xC3)));
    for (index = 0u; index < trace.count; ++index) {
        if (records[index].category == GBL_TRACE_BUS &&
            records[index].address == access_address &&
            records[index].width == width &&
            (!load || records[index].value == raw_value)) {
            saw_data = true;
        }
    }
    observed = observed && saw_data && trace.count == 3u &&
               trace.next_sequence == UINT64_C(43);
    gbl_machine_dispose(&machine);
    return observed;
}

static bool arm_subword_refusal_is_atomic(uint32_t opcode)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine before = { 0 };
    gbl_machine expected = { 0 };
    gbl_trace_record records[4] = { 0 };
    gbl_trace_record records_before[4];
    gbl_trace_buffer trace = { records, 4u, 1u, UINT64_C(71) };
    const gbl_run_options options = {
        .cycle_budget = UINT64_C(8),
        .unit_limit = 1u,
        .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
        .trace_buffer = &trace
    };
    gbl_run_result result = { 0 };
    const bool extension = (opcode & UINT32_C(0x00000040)) != 0u &&
                           (opcode & UINT32_C(0x00100000)) == 0u;
    bool loaded;
    bool ran = false;
    bool atomic = false;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    records[0] = (gbl_trace_record){
        .sequence = UINT64_C(70),
        .guest_cycle = UINT64_C(19),
        .category = GBL_TRACE_BUS,
        .instruction_address = UINT32_C(0x08000080),
        .opcode = UINT32_C(0xE1A00000),
        .address = UINT32_C(0x03000180),
        .value = UINT32_C(0xAABBCCDD),
        .width = 4u,
        .access_class = GBL_BUS_CLASS_SEQUENTIAL,
        .bus_outcome = GBL_BUS_OUTCOME_RAM
    };
    if (loaded) {
        gbl_machine_reset(&machine);
        machine.cpu.r0_7[0] = UINT32_C(0x03000100);
        machine.cpu.r0_7[1] = UINT32_C(4);
        machine.cpu.r0_7[2] = UINT32_C(0xA1B2C3D4);
        write_word(machine.iwram, 0x100u, UINT32_C(0x11223344));
        prepare_arm_instruction(&machine, opcode, TEST_CPSR_SYSTEM);
        before = machine;
        expected = before;
        memcpy(records_before, records, sizeof(records_before));
        ran = gbl_cpu_run(&machine, &options, &result) ==
              GBL_RUN_STATUS_OK;
        expected.cpu.stopped = true;
        expected.cpu.stop_reason = extension
            ? GBL_CPU_STOP_LATER_ARCHITECTURE_INSTRUCTION
            : GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION;
        atomic = ran && result.termination == GBL_RUN_STOPPED &&
            result.reason == (extension ? GBL_RUN_REASON_LATER_ARCHITECTURE_INSTRUCTION
                                       : GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION) &&
            gbl_test_canonical_equal(&expected, &machine) &&
            gbl_test_same_instance_identity_equal(&before, &machine) &&
            trace.count == 1u && trace.next_sequence == UINT64_C(71) &&
            gbl_test_trace_equal(records, records_before,
                                 sizeof(records) / sizeof(records[0]));
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return loaded && atomic;
}

static void test_arm_subword_address_matrix(void)
{
    static const char *const transfer_names[] = {
        "LDRH", "STRH", "LDRSB", "LDRSH"
    };
    uint8_t transfer_kind;
    size_t address_index;

    for (transfer_kind = 0u; transfer_kind < 4u; ++transfer_kind) {
        for (address_index = 0u;
             address_index < sizeof(arm_subword_address_cases) /
                                 sizeof(arm_subword_address_cases[0]);
             ++address_index) {
            char description[128];
            const bool passed = arm_subword_form_case(
                transfer_kind, &arm_subword_address_cases[address_index]);

            (void)snprintf(
                description, sizeof(description),
                "ARM %s executes %s with correct data, address and writeback",
                transfer_names[transfer_kind],
                arm_subword_address_cases[address_index].name);
            test_case(passed, description);
        }
    }
}

static void test_arm_subword_pc_and_alias_rules(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool loaded;
    bool ran;

    make_empty_image(image);
    write_halfword(image, 0x08u, UINT16_C(0x3456));
    image[0x18u] = UINT8_C(0x80);
    loaded = machine_load(&machine, image);
    ran = loaded && run_arm_instruction(
        &machine,
        encode_arm_subword(false, true, true, false, true, false, true,
                           15u, 1u, 0u),
        TEST_CPSR_SYSTEM, UINT64_C(3), &result);
    test_case(ran && result.termination == GBL_RUN_PROGRESS &&
                  machine.cpu.r0_7[1] == UINT32_C(0x00003456),
              "ARM LDRH permits PC-relative immediate offset using PC+8");
    if (loaded) {
        gbl_machine_dispose(&machine);
    }

    machine = (gbl_machine){ 0 };
    loaded = machine_load(&machine, image);
    machine.cpu.r0_7[2] = UINT32_C(0x10);
    ran = loaded && run_arm_instruction(
        &machine,
        encode_arm_subword(true, true, true, false, true, true, false,
                           15u, 1u, 2u),
        TEST_CPSR_SYSTEM, UINT64_C(3), &result);
    test_case(ran && result.termination == GBL_RUN_PROGRESS &&
                  machine.cpu.r0_7[1] == UINT32_C(0xFFFFFF80),
              "ARM LDRSB permits PC-relative register offset using PC+8");
    if (loaded) {
        gbl_machine_dispose(&machine);
    }

    machine = (gbl_machine){ 0 };
    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[0] = UINT32_C(0x03000100);
        machine.iwram[0x100u] = UINT8_C(0x34);
        machine.iwram[0x101u] = UINT8_C(0x12);
        ran = run_arm_instruction(
            &machine,
            encode_arm_subword(false, true, true, false, true, false, true,
                               0u, 0u, 0u),
            TEST_CPSR_SYSTEM, UINT64_C(3), &result);
    } else {
        ran = false;
    }
    test_case(loaded && ran && result.termination == GBL_RUN_PROGRESS &&
                  machine.cpu.r0_7[0] == UINT32_C(0x00001234),
              "ARM LDRH permits Rd=Rn when writeback is absent");
    if (loaded) {
        gbl_machine_dispose(&machine);
    }

    machine = (gbl_machine){ 0 };
    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.open_bus = UINT32_C(0x00000080);
        machine.cpu.r0_7[0] = UINT32_C(0x00000040);
        ran = run_arm_instruction(
            &machine,
            encode_arm_subword(true, true, true, false, true, true, false,
                               0u, 0u, 0u),
            TEST_CPSR_SYSTEM, UINT64_C(3), &result);
    } else {
        ran = false;
    }
    test_case(loaded && ran && result.termination == GBL_RUN_PROGRESS &&
                  machine.cpu.r0_7[0] == UINT32_C(0xFFFFFF80),
              "ARM LDRSB permits Rn=Rm when register offset has no writeback");
    if (loaded) {
        gbl_machine_dispose(&machine);
    }

    machine = (gbl_machine){ 0 };
    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[0] = UINT32_C(0x03000100);
        ran = run_arm_instruction(
            &machine,
            encode_arm_subword(false, true, true, false, false, false, true,
                               0u, 0u, 0u),
            TEST_CPSR_SYSTEM, UINT64_C(3), &result);
    } else {
        ran = false;
    }
    test_case(loaded && ran && result.termination == GBL_RUN_PROGRESS &&
                  machine.iwram[0x100u] == UINT8_C(0x00) &&
                  machine.iwram[0x101u] == UINT8_C(0x01) &&
                  machine.cpu.r0_7[0] == UINT32_C(0x03000100),
              "ARM STRH permits Rd=Rn when writeback is absent");
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
}

static void test_arm_subword_architectural_refusals(void)
{
    static const struct {
        uint32_t opcode;
        const char *description;
    } cases[] = {
        { 0u, "ARM LDRH refuses PC destination before any effect" },
        { 0u, "ARM LDRSB refuses PC destination before any effect" },
        { 0u, "ARM LDRSH refuses PC destination before any effect" },
        { 0u, "ARM STRH refuses PC source before any effect" },
        { 0u, "ARM LDRH refuses writeback when Rd equals Rn" },
        { 0u, "ARM LDRSB refuses writeback when Rd equals Rn" },
        { 0u, "ARM LDRSH refuses writeback when Rd equals Rn" },
        { 0u, "ARM STRH refuses writeback when Rd equals Rn" },
        { 0u, "ARM Mode 3 register offset refuses Rm=PC" },
        { 0u, "ARM Mode 3 pre-index refuses PC base with writeback" },
        { 0u, "ARM Mode 3 post-index refuses PC base" },
        { 0u, "ARM Mode 3 refuses P=0 with W=1" },
        { 0u, "ARMv4T Mode 3 pre-index writeback refuses Rn=Rm" },
        { 0u, "ARMv4T Mode 3 post-index refuses Rn=Rm" },
        { 0u, "ARM Mode 3 register offset refuses nonzero SBZ field" },
        { 0u, "ARMv4T does not execute later-version LDRD encoding" },
        { 0u, "ARMv4T does not execute later-version STRD encoding" }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint32_t opcode = 0u;

        switch (index) {
        case 0u:
            opcode = encode_arm_subword(false, true, true, false, true,
                                         false, true, 0u, 15u, 0u);
            break;
        case 1u:
            opcode = encode_arm_subword(false, true, true, false, true,
                                         true, false, 0u, 15u, 0u);
            break;
        case 2u:
            opcode = encode_arm_subword(false, true, true, false, true,
                                         true, true, 0u, 15u, 0u);
            break;
        case 3u:
            opcode = encode_arm_subword(false, true, true, false, false,
                                         false, true, 0u, 15u, 0u);
            break;
        case 4u:
            opcode = encode_arm_subword(false, true, true, true, true,
                                         false, true, 0u, 0u, 4u);
            break;
        case 5u:
            opcode = encode_arm_subword(false, true, true, true, true,
                                         true, false, 0u, 0u, 4u);
            break;
        case 6u:
            opcode = encode_arm_subword(false, true, true, true, true,
                                         true, true, 0u, 0u, 4u);
            break;
        case 7u:
            opcode = encode_arm_subword(false, true, true, true, false,
                                         false, true, 0u, 0u, 4u);
            break;
        case 8u:
            opcode = encode_arm_subword(true, true, true, false, true,
                                         false, true, 0u, 2u, 15u);
            break;
        case 9u:
            opcode = encode_arm_subword(false, true, true, true, true,
                                         false, true, 15u, 2u, 0u);
            break;
        case 10u:
            opcode = encode_arm_subword(true, false, true, false, true,
                                         false, true, 15u, 2u, 1u);
            break;
        case 11u:
            opcode = encode_arm_subword(false, false, true, true, true,
                                         false, true, 0u, 2u, 4u);
            break;
        case 12u:
            opcode = encode_arm_subword(true, true, true, true, true,
                                         false, true, 0u, 2u, 0u);
            break;
        case 13u:
            opcode = encode_arm_subword(true, false, true, false, true,
                                         false, true, 0u, 2u, 0u);
            break;
        case 14u:
            opcode = encode_arm_subword(true, true, true, false, true,
                                         false, true, 0u, 2u, 4u) |
                     (UINT32_C(1) << 8u);
            break;
        case 15u:
            opcode = encode_arm_subword(false, true, true, false, false,
                                         true, false, 0u, 2u, 4u);
            break;
        default:
            opcode = encode_arm_subword(false, true, true, false, false,
                                         true, true, 0u, 2u, 4u);
            break;
        }
        test_case(arm_subword_refusal_is_atomic(opcode),
                  cases[index].description);
    }
}

typedef enum arm_subword_read_kind {
    ARM_SUBWORD_READ_UNSIGNED_HALF,
    ARM_SUBWORD_READ_SIGNED_BYTE,
    ARM_SUBWORD_READ_SIGNED_HALF
} arm_subword_read_kind;

static uint32_t arm_subword_expected_from_bus(
    uint32_t bus_value, arm_subword_read_kind kind, bool odd_address)
{
    uint32_t value;

    if (kind == ARM_SUBWORD_READ_UNSIGNED_HALF) {
        if (odd_address) {
            return ((bus_value >> 8u) & UINT32_C(0xFF)) |
                   ((bus_value & UINT32_C(0xFF)) << 24u);
        }
        return bus_value & UINT32_C(0x0000FFFF);
    }
    if (kind == ARM_SUBWORD_READ_SIGNED_BYTE || odd_address) {
        value = bus_value & UINT32_C(0x000000FF);
        return (value & UINT32_C(0x00000080)) != 0u
                   ? value | UINT32_C(0xFFFFFF00)
                   : value;
    }
    value = bus_value & UINT32_C(0x0000FFFF);
    return (value & UINT32_C(0x00008000)) != 0u
               ? value | UINT32_C(0xFFFF0000)
               : value;
}

static bool arm_subword_bus_read_case(uint32_t address,
                                      arm_subword_read_kind kind)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_trace_record records[3] = { 0 };
    gbl_trace_buffer trace = { records, 3u, 0u, UINT64_C(40) };
    gbl_run_result result = { 0 };
    gbl_bus_result expected_bus = { 0 };
    gbl_machine bus_oracle;
    const bool odd_address = (address & UINT32_C(1)) != 0u;
    const bool halfword = kind != ARM_SUBWORD_READ_SIGNED_BYTE;
    const bool sign = kind != ARM_SUBWORD_READ_UNSIGNED_HALF;
    const uint8_t width =
        (uint8_t)(kind == ARM_SUBWORD_READ_SIGNED_BYTE ||
                          (kind == ARM_SUBWORD_READ_SIGNED_HALF && odd_address)
                      ? 1u
                      : 2u);
    const uint32_t bus_address = width == 1u
                                     ? address
                                     : address & ~UINT32_C(1);
    const uint32_t opcode = encode_arm_subword(
        false, true, true, false, true, sign, halfword, 0u, 1u, 0u);
    size_t index;
    bool saw_bus = false;
    size_t matching_bus_records = 0u;
    bool loaded;
    bool ran = false;
    bool observed = false;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.open_bus = UINT32_C(0x89ABCDEF);
        if (address >= UINT32_C(0x03000000) &&
            address < UINT32_C(0x03008000)) {
            const uint32_t aligned_address = address & ~UINT32_C(3);
            const size_t offset =
                (size_t)(aligned_address - UINT32_C(0x03000000));

            machine.iwram[offset] = UINT8_C(0x81);
            machine.iwram[offset + 1u] = UINT8_C(0x7F);
            machine.iwram[offset + 2u] = UINT8_C(0x80);
            machine.iwram[offset + 3u] = UINT8_C(0xFF);
        }
        machine.cpu.r0_7[0] = address;
        bus_oracle = machine;
        expected_bus = gbl_bus_read(&bus_oracle, bus_address, width,
                                    GBL_BUS_CLASS_NONSEQUENTIAL);
        ran = expected_bus.status == GBL_BUS_STATUS_OK &&
              run_arm_instruction_with_trace(
                  &machine, opcode, TEST_CPSR_SYSTEM, UINT64_C(4), &trace,
                  &result);
        if (ran) {
            const uint32_t expected_value = arm_subword_expected_from_bus(
                expected_bus.value, kind, odd_address);

            observed = result.termination == GBL_RUN_PROGRESS &&
                result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                result.cycles == UINT64_C(6) + expected_bus.cycles &&
                result.instructions == UINT64_C(1) &&
                machine.master_cycles == UINT64_C(6) + expected_bus.cycles &&
                machine.cpu.r0_7[0] == address &&
                machine.cpu.r0_7[1] == expected_value &&
                trace.count == 3u && trace.next_sequence == UINT64_C(43);
            for (index = 0u; index < trace.count; ++index) {
                if (records[index].category == GBL_TRACE_BUS &&
                    records[index].address == bus_address &&
                    records[index].width == width &&
                    records[index].value == expected_bus.value &&
                    records[index].bus_outcome == expected_bus.outcome) {
                    saw_bus = true;
                    matching_bus_records++;
                }
            }
            observed = observed && saw_bus && matching_bus_records == 1u;
        }
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return loaded && ran && observed;
}

static void test_arm_subword_actual_bus_outcomes(void)
{
    static const struct {
        const char *description;
        uint32_t address;
        arm_subword_read_kind kind;
    } cases[] = {
        { "odd LDRH uses a RAM halfword bus result",
          UINT32_C(0x03000101), ARM_SUBWORD_READ_UNSIGNED_HALF },
        { "odd LDRH uses a ROM-tail halfword bus result",
          UINT32_C(0x080000C1), ARM_SUBWORD_READ_UNSIGNED_HALF },
        { "odd LDRH uses a BIOS-absent halfword bus result",
          UINT32_C(0x00000001), ARM_SUBWORD_READ_UNSIGNED_HALF },
        { "odd LDRH uses an unimplemented-I/O halfword bus result",
          UINT32_C(0x04000001), ARM_SUBWORD_READ_UNSIGNED_HALF },
        { "odd LDRH uses an unmapped halfword bus result",
          UINT32_MAX, ARM_SUBWORD_READ_UNSIGNED_HALF },
        { "aligned LDRH zero-extends the actual RAM halfword",
          UINT32_C(0x03000100), ARM_SUBWORD_READ_UNSIGNED_HALF },
        { "aligned LDRH reads the upper RAM halfword lane",
          UINT32_C(0x03000102), ARM_SUBWORD_READ_UNSIGNED_HALF },
        { "aligned LDRH zero-extends the actual ROM-tail result",
          UINT32_C(0x080000C0), ARM_SUBWORD_READ_UNSIGNED_HALF },
        { "odd LDRSH signs the addressed RAM byte",
          UINT32_C(0x03000101), ARM_SUBWORD_READ_SIGNED_HALF },
        { "odd LDRSH signs the ROM-tail byte result",
          UINT32_C(0x080000C1), ARM_SUBWORD_READ_SIGNED_HALF },
        { "odd LDRSH signs the BIOS-absent byte result",
          UINT32_C(0x00000001), ARM_SUBWORD_READ_SIGNED_HALF },
        { "odd LDRSH signs the unimplemented-I/O byte result",
          UINT32_C(0x04000001), ARM_SUBWORD_READ_SIGNED_HALF },
        { "odd LDRSH signs the unmapped byte result",
          UINT32_MAX, ARM_SUBWORD_READ_SIGNED_HALF },
        { "aligned LDRSH sign-extends the actual RAM halfword",
          UINT32_C(0x03000100), ARM_SUBWORD_READ_SIGNED_HALF },
        { "aligned LDRSH sign-extends the actual ROM-tail result",
          UINT32_C(0x080000C0), ARM_SUBWORD_READ_SIGNED_HALF },
        { "LDRSB sign-extends the ROM-tail byte result",
          UINT32_C(0x080000C1), ARM_SUBWORD_READ_SIGNED_BYTE },
        { "LDRSB sign-extends the BIOS-absent byte result",
          UINT32_C(0x00000001), ARM_SUBWORD_READ_SIGNED_BYTE },
        { "LDRSB sign-extends the unimplemented-I/O byte result",
          UINT32_C(0x04000001), ARM_SUBWORD_READ_SIGNED_BYTE },
        { "LDRSB sign-extends the unmapped byte result",
          UINT32_MAX, ARM_SUBWORD_READ_SIGNED_BYTE }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        test_case(arm_subword_bus_read_case(cases[index].address,
                                            cases[index].kind),
                  cases[index].description);
    }
}

static void test_arm_subword_byte_lanes(void)
{
    static const uint32_t expected[] = {
        UINT32_C(0xFFFFFF81), UINT32_C(0x0000007F),
        UINT32_C(0xFFFFFF80), UINT32_C(0xFFFFFFFF)
    };
    uint8_t lane;

    for (lane = 0u; lane < 4u; ++lane) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        const uint32_t address = UINT32_C(0x03000100) + lane;
        const uint32_t opcode = encode_arm_subword(
            false, true, true, false, true, true, false, 0u, 1u, 0u);
        bool loaded;
        bool ran = false;

        make_empty_image(image);
        loaded = machine_load(&machine, image);
        if (loaded) {
            machine.iwram[0x100u] = UINT8_C(0x81);
            machine.iwram[0x101u] = UINT8_C(0x7F);
            machine.iwram[0x102u] = UINT8_C(0x80);
            machine.iwram[0x103u] = UINT8_C(0xFF);
            machine.cpu.r0_7[0] = address;
            ran = run_arm_instruction(&machine, opcode, TEST_CPSR_SYSTEM,
                                      UINT64_C(2), &result);
        }
        test_case(loaded && ran && result.termination == GBL_RUN_PROGRESS &&
                      machine.cpu.r0_7[1] == expected[lane],
                  "ARM LDRSB reads and signs the selected byte lane");
        if (loaded) {
            gbl_machine_dispose(&machine);
        }
    }

    test_case(arm_subword_bus_read_case(
                  UINT32_C(0x03000103), ARM_SUBWORD_READ_UNSIGNED_HALF),
              "odd LDRH rotates the upper aligned RAM halfword by eight");
    test_case(arm_subword_bus_read_case(
                  UINT32_C(0x03000103), ARM_SUBWORD_READ_SIGNED_HALF),
              "odd LDRSH signs the exact upper RAM byte lane");
}

static bool arm_subword_odd_store_case(uint32_t address)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine oracle = { 0 };
    gbl_trace_record records[3] = { 0 };
    gbl_trace_buffer trace = { records, 3u, 0u, UINT64_C(40) };
    gbl_run_result result = { 0 };
    gbl_bus_result expected_bus = { 0 };
    const uint32_t bus_address = address & ~UINT32_C(1);
    const uint32_t source = UINT32_C(0xA1B2C3D4);
    const uint32_t opcode = encode_arm_subword(
        false, true, true, false, false, false, true, 0u, 2u, 0u);
    bool loaded;
    bool ran = false;
    bool saw_bus = false;
    bool ram_matches = false;
    bool oracle_loaded;
    size_t index;
    size_t matching_bus_records = 0u;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    oracle_loaded = machine_load(&oracle, image);
    if (loaded) {
        machine.open_bus = UINT32_C(0x89ABCDEF);
        machine.cpu.r0_7[0] = address;
        machine.cpu.r0_7[2] = source;
        if (address >= UINT32_C(0x03000000) &&
            address < UINT32_C(0x03008000)) {
            const size_t offset = (size_t)(bus_address -
                                           UINT32_C(0x03000000));

            machine.iwram[offset] = UINT8_C(0x55);
            machine.iwram[offset + 1u] = UINT8_C(0x66);
            oracle.iwram[offset] = UINT8_C(0x55);
            oracle.iwram[offset + 1u] = UINT8_C(0x66);
        }
        oracle.open_bus = machine.open_bus;
        expected_bus = gbl_bus_write(&oracle, bus_address, 2u,
                                     GBL_BUS_CLASS_NONSEQUENTIAL,
                                     source & UINT32_C(0x0000FFFF));
        ran = oracle_loaded && expected_bus.status == GBL_BUS_STATUS_OK &&
              run_arm_instruction_with_trace(
                  &machine, opcode, TEST_CPSR_SYSTEM, UINT64_C(4), &trace,
                  &result);
        for (index = 0u; index < trace.count; ++index) {
            if (records[index].category == GBL_TRACE_BUS &&
                records[index].address == bus_address &&
                records[index].width == 2u &&
                records[index].value == expected_bus.value &&
                records[index].bus_outcome == expected_bus.outcome) {
                saw_bus = true;
                matching_bus_records++;
            }
        }
        if (address >= UINT32_C(0x03000000) &&
            address < UINT32_C(0x03008000)) {
            const size_t offset = (size_t)(bus_address -
                                           UINT32_C(0x03000000));

            ram_matches = machine.iwram[offset] == UINT8_C(0xD4) &&
                          machine.iwram[offset + 1u] == UINT8_C(0xC3);
        }
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    if (oracle_loaded) {
        gbl_machine_dispose(&oracle);
    }
    if (!loaded || !oracle_loaded || !ran || !saw_bus ||
        matching_bus_records != 1u ||
        result.cycles != UINT64_C(6) + expected_bus.cycles ||
        result.instructions != UINT64_C(1) || trace.count != 3u ||
        trace.next_sequence != UINT64_C(43)) {
        return false;
    }
    if (address >= UINT32_C(0x03000000) &&
        address < UINT32_C(0x03008000)) {
        return ram_matches;
    }
    return true;
}

static void test_arm_subword_odd_stores(void)
{
    test_case(arm_subword_odd_store_case(UINT32_C(0x03000101)),
              "odd STRH aligns down to the lower RAM halfword");
    test_case(arm_subword_odd_store_case(UINT32_C(0x03000103)),
              "odd STRH aligns down to the upper RAM halfword");
    test_case(arm_subword_odd_store_case(UINT32_C(0x080000C1)),
              "odd STRH reports the ROM-tail aligned bus write");
    test_case(arm_subword_odd_store_case(UINT32_C(0x00000001)),
              "odd STRH reports the BIOS-absent aligned bus write");
}

static void test_arm_subword_address_wrap(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine store_machine = { 0 };
    gbl_machine store_oracle = { 0 };
    gbl_trace_record records[3] = { 0 };
    gbl_trace_buffer trace = { records, 3u, 0u, UINT64_C(50) };
    gbl_trace_record store_records[3] = { 0 };
    gbl_trace_buffer store_trace = { store_records, 3u, 0u, UINT64_C(70) };
    gbl_run_result result = { 0 };
    gbl_bus_result expected_load = { 0 };
    gbl_bus_result expected_store = { 0 };
    gbl_machine load_oracle;
    const uint32_t load_opcode = encode_arm_subword(
        false, true, true, true, true, true, true, 0u, 1u, 4u);
    const uint32_t store_opcode = encode_arm_subword(
        false, false, true, false, false, false, true, 0u, 2u, 8u);
    bool loaded;
    bool ran = false;
    bool store_loaded;
    bool store_oracle_loaded;
    bool store_ran = false;
    bool load_bus_seen = false;
    bool store_bus_seen = false;
    size_t index;
    size_t load_bus_records = 0u;
    size_t store_bus_records = 0u;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.open_bus = UINT32_C(0x89ABCDEF);
        machine.cpu.r0_7[0] = UINT32_C(0xFFFFFFFD);
        load_oracle = machine;
        expected_load = gbl_bus_read(&load_oracle, UINT32_C(1), 1u,
                                     GBL_BUS_CLASS_NONSEQUENTIAL);
        ran = expected_load.status == GBL_BUS_STATUS_OK &&
              run_arm_instruction_with_trace(
            &machine, load_opcode, TEST_CPSR_SYSTEM, UINT64_C(2), &trace,
            &result);
        for (index = 0u; index < trace.count; ++index) {
            if (records[index].category == GBL_TRACE_BUS &&
                records[index].address == UINT32_C(1) &&
                records[index].width == 1u &&
                records[index].value == expected_load.value &&
                records[index].bus_outcome == expected_load.outcome) {
                load_bus_seen = true;
                load_bus_records++;
            }
        }
    }
    test_case(loaded && ran && result.termination == GBL_RUN_PROGRESS &&
                  machine.cpu.r0_7[0] == UINT32_C(1) &&
                  machine.cpu.r0_7[1] == arm_subword_expected_from_bus(
                      expected_load.value, ARM_SUBWORD_READ_SIGNED_HALF,
                      true) && load_bus_seen && trace.count == 3u &&
                  trace.next_sequence == UINT64_C(53) &&
                  load_bus_records == 1u,
              "pre-indexed odd LDRSH wraps its effective address modulo 2^32");
    if (loaded) {
        gbl_machine_dispose(&machine);
    }

    store_loaded = machine_load(&store_machine, image);
    store_oracle_loaded = machine_load(&store_oracle, image);
    if (store_loaded && store_oracle_loaded) {
        store_machine.cpu.r0_7[0] = UINT32_C(0xFFFFFFFE);
        store_machine.cpu.r0_7[2] = UINT32_C(0xA1B2C3D4);
        store_oracle.cpu.r0_7[0] = UINT32_C(0xFFFFFFFE);
        store_oracle.cpu.r0_7[2] = UINT32_C(0xA1B2C3D4);
        expected_store = gbl_bus_write(
            &store_oracle, UINT32_C(0xFFFFFFFE), 2u,
            GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0x0000C3D4));
        store_ran = expected_store.status == GBL_BUS_STATUS_OK &&
                    run_arm_instruction_with_trace(
            &store_machine, store_opcode, TEST_CPSR_SYSTEM, UINT64_C(2),
            &store_trace, &result);
        for (index = 0u; index < store_trace.count; ++index) {
            if (store_records[index].category == GBL_TRACE_BUS &&
                store_records[index].address == UINT32_C(0xFFFFFFFE) &&
                store_records[index].width == 2u &&
                store_records[index].value == expected_store.value &&
                store_records[index].bus_outcome == expected_store.outcome) {
                store_bus_seen = true;
                store_bus_records++;
            }
        }
    }
    test_case(store_loaded && store_ran &&
                  result.termination == GBL_RUN_PROGRESS &&
                  store_machine.cpu.r0_7[0] == UINT32_C(6) &&
                  store_bus_seen && store_bus_records == 1u &&
                  store_trace.count == 3u &&
                  store_trace.next_sequence == UINT64_C(73),
              "post-indexed STRH wraps base writeback modulo 2^32");
    if (store_loaded) {
        gbl_machine_dispose(&store_machine);
    }
    if (store_oracle_loaded) {
        gbl_machine_dispose(&store_oracle);
    }
}

static bool arm_subword_preflight_case(uint8_t mode)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine before = { 0 };
    gbl_trace_record records[4] = { 0 };
    gbl_trace_record records_before[4];
    gbl_trace_buffer trace = { records, 4u, 1u, UINT64_C(90) };
    gbl_run_options options = {
        .cycle_budget = UINT64_C(7),
        .unit_limit = 1u,
        .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
        .trace_buffer = &trace
    };
    gbl_run_result result = { 0 };
    const uint32_t opcode = encode_arm_subword(
        false, true, true, false, true, false, true, 0u, 1u, 0u);
    bool loaded;
    bool ran = false;
    bool observed = false;
    size_t index;
    size_t initial_trace_count;
    size_t initial_trace_capacity;
    uint64_t initial_trace_sequence;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    for (index = 0u; index < 4u; ++index) {
        records[index] = (gbl_trace_record){
            .sequence = UINT64_C(89) + index,
            .guest_cycle = UINT64_C(13) + index,
            .category = GBL_TRACE_INSTRUCTION,
            .instruction_address = UINT32_C(0x08000080),
            .opcode = UINT32_C(0xE1A00000),
            .address = UINT32_C(0x03000180),
            .value = UINT32_C(0xAABBCCDD),
            .width = 4u,
            .access_class = GBL_BUS_CLASS_SEQUENTIAL,
            .bus_outcome = GBL_BUS_OUTCOME_RAM
        };
    }
    if (loaded) {
        gbl_machine_reset(&machine);
        machine.cpu.r0_7[0] = UINT32_C(0x03000101);
        machine.iwram[0x100u] = UINT8_C(0x81);
        machine.iwram[0x101u] = UINT8_C(0x7F);
        prepare_arm_instruction(&machine, opcode, TEST_CPSR_SYSTEM);
        if (mode == 0u) {
            options.cycle_budget = UINT64_C(6);
        } else if (mode == 1u) {
            trace.capacity = 3u;
        } else if (mode == 2u) {
            machine_set_synthetic_cpu_clock(
                &machine, UINT64_MAX - UINT64_C(1));
        } else if (mode == 3u) {
            machine.cpu.retired_instructions = UINT64_MAX;
        } else if (mode == 4u) {
            trace.count = 0u;
            trace.next_sequence = UINT64_MAX - UINT64_C(2);
        } else {
            options.cycle_budget = UINT64_C(7);
            machine_set_synthetic_cpu_clock(
                &machine, UINT64_MAX - UINT64_C(7));
            machine.cpu.retired_instructions = UINT64_MAX - UINT64_C(1);
            trace.capacity = 3u;
            trace.count = 0u;
            trace.next_sequence = UINT64_MAX - UINT64_C(3);
        }
        initial_trace_count = trace.count;
        initial_trace_capacity = trace.capacity;
        initial_trace_sequence = trace.next_sequence;
        before = machine;
        memcpy(records_before, records, sizeof(records_before));
        ran = gbl_cpu_run(&machine, &options, &result) == GBL_RUN_STATUS_OK;
        if (mode < 5u) {
            const gbl_run_reason reason = mode == 0u
                ? GBL_RUN_REASON_CYCLE_BUDGET
                : (mode == 1u || mode == 4u)
                      ? GBL_RUN_REASON_TRACE_OUTPUT_FULL
                      : GBL_RUN_REASON_COUNTER_OVERFLOW;
            const gbl_run_termination termination = mode == 0u
                ? GBL_RUN_TIMEOUT
                : (mode == 1u || mode == 4u)
                      ? GBL_RUN_TRACE_OUTPUT_FULL
                      : GBL_RUN_STOPPED;

            observed = ran && result.termination == termination &&
                result.reason == reason && result.cycles == 0u &&
                result.instructions == 0u &&
                gbl_test_canonical_equal(&before, &machine) &&
                gbl_test_same_instance_identity_equal(&before, &machine) &&
                trace.records == records &&
                trace.capacity == initial_trace_capacity &&
                trace.count == initial_trace_count &&
                trace.next_sequence == initial_trace_sequence;
        } else {
            observed = ran && result.termination == GBL_RUN_PROGRESS &&
                result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                result.cycles == UINT64_C(7) && result.instructions == 1u &&
                machine.master_cycles == UINT64_MAX &&
                machine.cpu.retired_instructions == UINT64_MAX &&
                machine.cpu.r0_7[1] == UINT32_C(0x8100007F) &&
                gbl_test_same_instance_identity_equal(&before, &machine) &&
                trace.records == records && trace.count == 3u &&
                trace.capacity == initial_trace_capacity &&
                trace.next_sequence == UINT64_MAX &&
                gbl_test_trace_equal(&records[3], &records_before[3], 1u);
        }
        if (mode < 5u) {
            observed = observed && trace.records == records &&
                       gbl_test_trace_equal(records, records_before,
                                 sizeof(records) / sizeof(records[0]));
        }
        if (mode < 5u) {
            observed = observed && trace.count == initial_trace_count &&
                       trace.capacity == initial_trace_capacity &&
                       trace.next_sequence == initial_trace_sequence;
        }
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return loaded && observed;
}

static void test_arm_subword_preflight_boundaries(void)
{
    test_case(arm_subword_preflight_case(0u),
              "one-short odd LDRH cycle budget preserves machine and trace");
    test_case(arm_subword_preflight_case(1u),
              "one-short odd LDRH trace capacity preserves machine and trace");
    test_case(arm_subword_preflight_case(2u),
              "one-short odd LDRH clock headroom refuses before bus effects");
    test_case(arm_subword_preflight_case(3u),
              "exhausted odd LDRH retirement counter refuses atomically");
    test_case(arm_subword_preflight_case(4u),
              "odd LDRH trace sequence overflow refuses atomically");
    test_case(arm_subword_preflight_case(5u),
              "odd LDRH fits exact clock, retirement, and trace limits");
}

static void test_arm_transfer_immediate_matrix(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    bool loaded;
    uint8_t preindexed;
    uint8_t add_offset;
    uint8_t byte;
    uint8_t writeback;
    uint8_t load;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    for (preindexed = 0u; preindexed < 2u; ++preindexed) {
        for (add_offset = 0u; add_offset < 2u; ++add_offset) {
            for (byte = 0u; byte < 2u; ++byte) {
                for (writeback = 0u; writeback < 2u; ++writeback) {
                    for (load = 0u; load < 2u; ++load) {
                        const uint32_t initial_base = UINT32_C(0x03000100);
                        const uint32_t offset = UINT32_C(4);
                        const uint32_t adjusted = add_offset != 0u
                            ? initial_base + offset
                            : initial_base - offset;
                        const uint32_t address = preindexed != 0u
                            ? adjusted
                            : initial_base;
                        const uint32_t request_address = byte != 0u
                            ? address
                            : address & ~UINT32_C(3);
                        const size_t data_offset =
                            (size_t)(request_address - UINT32_C(0x03000000));
                        const bool update_base = preindexed == 0u ||
                                                 writeback != 0u;
                        const uint32_t expected_base = update_base
                            ? adjusted
                            : initial_base;
                        const uint32_t opcode = encode_arm_transfer(
                            false, preindexed != 0u, add_offset != 0u,
                            byte != 0u, writeback != 0u, load != 0u, 0u, 2u,
                            (uint16_t)offset);
                        gbl_run_result result = { 0 };
                        bool ran = false;
                        bool observed;
                        char description[160];

                        if (loaded) {
                            gbl_machine_reset(&machine);
                            memset(machine.iwram + 0x100u, 0xA7, 0x20u);
                            machine.cpu.r0_7[0] = initial_base;
                            machine.cpu.r0_7[1] = UINT32_C(0x76543210);
                            machine.cpu.r0_7[2] = UINT32_C(0xA1B2C3D4);
                            if (load != 0u) {
                                if (byte != 0u) {
                                    machine.iwram[data_offset] = UINT8_C(0x5A);
                                } else {
                                    write_word(machine.iwram, data_offset,
                                               UINT32_C(0x11223344));
                                }
                            }
                            ran = run_arm_instruction(
                                &machine, opcode, TEST_CPSR_SYSTEM,
                                UINT64_C(8), &result);
                        }
                        observed = loaded && ran &&
                            result.termination == GBL_RUN_PROGRESS &&
                            result.instructions == 1u &&
                            machine.cpu.r0_7[0] == expected_base;
                        if (load != 0u) {
                            observed = observed &&
                                machine.cpu.r0_7[2] ==
                                    (byte != 0u ? UINT32_C(0x5A)
                                                : UINT32_C(0x11223344));
                        } else if (byte != 0u) {
                            observed = observed &&
                                machine.iwram[data_offset] == UINT8_C(0xD4);
                        } else {
                            observed = observed &&
                                read_test_word(machine.iwram, data_offset) ==
                                    UINT32_C(0xA1B2C3D4);
                        }
                        (void)snprintf(
                            description, sizeof(description),
                            "ARM %s%s immediate P%u U%u W%u executes with %s",
                            load != 0u ? "LDR" : "STR",
                            byte != 0u ? "B" : "", preindexed,
                            add_offset, writeback,
                            !preindexed && writeback ? "force-user post-index"
                                                     : "architectural writeback");
                        test_case(observed, description);
                    }
                }
            }
        }
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
}

static void test_arm_transfer_scaled_register_matrix(void)
{
    static const struct {
        const char *name;
        uint8_t shift;
        uint8_t amount;
        uint32_t source;
        uint32_t offset;
        bool carry;
    } vectors[] = {
        { "LSL #0", 0u, 0u, UINT32_C(3), UINT32_C(3), false },
        { "LSL #31", 0u, 31u, UINT32_C(1), UINT32_C(0x80000000), false },
        { "LSR #1", 1u, 1u, UINT32_C(0x60000000), UINT32_C(0x30000000), false },
        { "LSR #32", 1u, 0u, UINT32_MAX, 0u, false },
        { "ASR #1", 2u, 1u, UINT32_C(0xFFFFFFFE), UINT32_MAX, false },
        { "ASR #32", 2u, 0u, UINT32_C(0x80000000), UINT32_MAX, false },
        { "ROR #1", 3u, 1u, UINT32_C(0x80000001), UINT32_C(0xC0000000), false },
        { "ROR #31", 3u, 31u, UINT32_C(0x80000000), UINT32_C(1), false },
        { "RRX", 3u, 0u, UINT32_C(2), UINT32_C(0x80000001), true }
    };
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    bool loaded;
    size_t vector_index;
    uint8_t preindexed;
    uint8_t add_offset;
    uint8_t byte;
    uint8_t writeback;
    uint8_t load;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    for (vector_index = 0u;
         vector_index < sizeof(vectors) / sizeof(vectors[0]);
         ++vector_index) {
        const uint32_t target = UINT32_C(0x03001000);
        const uint16_t shift_spec =
            (uint16_t)(((uint32_t)vectors[vector_index].amount << 7u) |
                       ((uint32_t)vectors[vector_index].shift << 5u) |
                       UINT32_C(1));

        for (preindexed = 0u; preindexed < 2u; ++preindexed) {
            for (add_offset = 0u; add_offset < 2u; ++add_offset) {
                for (byte = 0u; byte < 2u; ++byte) {
                    for (writeback = 0u; writeback < 2u; ++writeback) {
                        for (load = 0u; load < 2u; ++load) {
                            const uint32_t initial_base =
                                preindexed != 0u
                                    ? (add_offset != 0u
                                           ? target - vectors[vector_index].offset
                                           : target + vectors[vector_index].offset)
                                    : target;
                            const uint32_t adjusted = add_offset != 0u
                                ? initial_base + vectors[vector_index].offset
                                : initial_base - vectors[vector_index].offset;
                            const uint32_t address = preindexed != 0u
                                ? target
                                : initial_base;
                            const size_t data_offset =
                                (size_t)(address - UINT32_C(0x03000000));
                            const bool update_base = preindexed == 0u ||
                                                     writeback != 0u;
                            const uint32_t expected_base = update_base
                                ? adjusted
                                : initial_base;
                            const uint32_t opcode = encode_arm_transfer(
                                true, preindexed != 0u, add_offset != 0u,
                                byte != 0u, writeback != 0u, load != 0u,
                                0u, 2u, shift_spec);
                            const uint32_t cpsr = TEST_CPSR_SYSTEM |
                                (vectors[vector_index].carry
                                     ? TEST_CPSR_C
                                     : 0u);
                            gbl_run_result result = { 0 };
                            bool ran = false;
                            bool observed;
                            char description[176];

                            if (loaded) {
                                gbl_machine_reset(&machine);
                                memset(machine.iwram + 0x1000u, 0xA7, 0x20u);
                                machine.cpu.r0_7[0] = initial_base;
                                machine.cpu.r0_7[1] =
                                    vectors[vector_index].source;
                                machine.cpu.r0_7[2] = UINT32_C(0xA1B2C3D4);
                                if (load != 0u) {
                                    if (byte != 0u) {
                                        machine.iwram[data_offset] =
                                            UINT8_C(0x5A);
                                    } else {
                                        write_word(machine.iwram, data_offset,
                                                   UINT32_C(0x11223344));
                                    }
                                }
                                ran = run_arm_instruction(
                                    &machine, opcode, cpsr, UINT64_C(8),
                                    &result);
                            }
                            observed = loaded && ran &&
                                result.termination == GBL_RUN_PROGRESS &&
                                result.instructions == 1u &&
                                machine.cpu.r0_7[0] == expected_base;
                            if (load != 0u) {
                                observed = observed &&
                                    machine.cpu.r0_7[2] ==
                                        (byte != 0u ? UINT32_C(0x5A)
                                                    : UINT32_C(0x11223344));
                            } else if (byte != 0u) {
                                observed = observed &&
                                    machine.iwram[data_offset] == UINT8_C(0xD4);
                            } else {
                                observed = observed &&
                                    read_test_word(machine.iwram, data_offset) ==
                                        UINT32_C(0xA1B2C3D4);
                            }
                            (void)snprintf(
                                description, sizeof(description),
                                "ARM %s%s scaled-register %s P%u U%u W%u",
                                load != 0u ? "LDR" : "STR",
                                byte != 0u ? "B" : "",
                                vectors[vector_index].name, preindexed,
                                add_offset, writeback);
                            test_case(observed, description);
                        }
                    }
                }
            }
        }
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
}

static void test_arm_transfer_word_and_byte_lanes(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    bool loaded;
    uint8_t lane;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    for (lane = 0u; lane < 4u; ++lane) {
        uint8_t operation;

        for (operation = 0u; operation < 4u; ++operation) {
            const bool byte = (operation & 1u) != 0u;
            const bool load = operation < 2u;
            const uint32_t address = UINT32_C(0x03000200) + lane;
            const size_t aligned_offset = 0x200u;
            const uint32_t raw_word = UINT32_C(0x11223344);
            const uint32_t rotated_word = lane == 0u
                ? raw_word
                : (raw_word >> ((uint32_t)lane * 8u)) |
                      (raw_word << (32u - (uint32_t)lane * 8u));
            const uint32_t opcode = encode_arm_transfer(
                false, true, true, byte, false, load, 0u, 2u, 0u);
            gbl_run_result result = { 0 };
            bool ran = false;
            bool observed;
            char description[144];

            if (loaded) {
                gbl_machine_reset(&machine);
                write_word(machine.iwram, aligned_offset, raw_word);
                machine.cpu.r0_7[0] = address;
                machine.cpu.r0_7[2] = UINT32_C(0xA1B2C3D4);
                ran = run_arm_instruction(&machine, opcode, TEST_CPSR_SYSTEM,
                                          UINT64_C(8), &result);
            }
            observed = loaded && ran &&
                result.termination == GBL_RUN_PROGRESS &&
                result.instructions == 1u;
            if (load) {
                observed = observed &&
                    machine.cpu.r0_7[2] ==
                        (byte ? (uint32_t)machine.iwram[aligned_offset + lane]
                               : rotated_word);
            } else if (byte) {
                observed = observed &&
                    machine.iwram[aligned_offset + lane] == UINT8_C(0xD4) &&
                    (lane == 0u ||
                     machine.iwram[aligned_offset + lane - 1u] ==
                         (uint8_t)(raw_word >> (((uint32_t)lane - 1u) * 8u))) &&
                    (lane == 3u ||
                     machine.iwram[aligned_offset + lane + 1u] ==
                         (uint8_t)(raw_word >> (((uint32_t)lane + 1u) * 8u)));
            } else {
                observed = observed &&
                    read_test_word(machine.iwram, aligned_offset) ==
                        UINT32_C(0xA1B2C3D4);
            }
            (void)snprintf(description, sizeof(description),
                           "ARM %s%s transfer handles effective-address lane %u",
                           load ? "LDR" : "STR", byte ? "B" : "", lane);
            test_case(observed, description);
        }
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
}

static void test_arm_transfer_pc_contexts(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool loaded;
    bool ran;

    make_empty_image(image);
    image[7] = UINT8_C(0xA7);
    write_word(image, 0x0Cu, UINT32_C(0x55667788));
    write_word(image, 0x48u, UINT32_C(0xCAFEBABE));
    loaded = machine_load(&machine, image);

    ran = loaded && run_arm_instruction(
        &machine, UINT32_C(0xE59F2040), TEST_CPSR_SYSTEM, UINT64_C(8),
        &result);
    test_case(loaded && ran && result.termination == GBL_RUN_PROGRESS &&
                  machine.cpu.r0_7[2] == UINT32_C(0xCAFEBABE),
              "ARM word transfer uses PC+8 as the immediate base register");

    ran = loaded && run_arm_instruction(
        &machine, UINT32_C(0xE55F2001), TEST_CPSR_SYSTEM, UINT64_C(8),
        &result);
    test_case(loaded && ran && result.termination == GBL_RUN_PROGRESS &&
                  machine.cpu.r0_7[2] == UINT32_C(0xA7),
              "ARM byte transfer uses PC+8 with a subtracting immediate offset");

    machine.cpu.r0_7[1] = UINT32_C(4);
    ran = loaded && run_arm_instruction(
        &machine,
        encode_arm_transfer(true, true, true, false, false, true, 15u, 2u,
                            1u),
        TEST_CPSR_SYSTEM, UINT64_C(8), &result);
    test_case(loaded && ran && result.termination == GBL_RUN_PROGRESS &&
                  machine.cpu.r0_7[2] == UINT32_C(0x55667788),
              "ARM register-offset transfer permits PC base and reads its exact PC context");

    machine.cpu.r0_7[0] = UINT32_C(0x03000240);
    ran = loaded && run_arm_instruction(
        &machine, UINT32_C(0xE580F004), TEST_CPSR_SYSTEM, UINT64_C(8),
        &result);
    test_case(loaded && ran && result.termination == GBL_RUN_PROGRESS &&
                  read_test_word(machine.iwram, 0x244u) ==
                      UINT32_C(0x0800000C),
              "ARM STR PC stores the instruction-address-plus-twelve value");
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
}

static void test_arm_transfer_store_source_snapshot(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool loaded;
    bool ran = false;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[0] = UINT32_C(0x03000300);
        ran = run_arm_instruction(
            &machine,
            encode_arm_transfer(false, true, true, false, false, false,
                                0u, 0u, 0u),
            TEST_CPSR_SYSTEM, UINT64_C(8), &result);
    }
    test_case(loaded && ran && result.termination == GBL_RUN_PROGRESS &&
                  read_test_word(machine.iwram, 0x300u) ==
                      UINT32_C(0x03000300) &&
                  machine.cpu.r0_7[0] == UINT32_C(0x03000300),
              "ARM STR permits Rd=Rn alias without base writeback");
    if (loaded) {
        machine.cpu.r0_7[0] = UINT32_C(0x03000305);
        ran = run_arm_instruction(
            &machine,
            encode_arm_transfer(false, true, true, true, false, false,
                                0u, 0u, 0u),
            TEST_CPSR_SYSTEM, UINT64_C(8), &result);
    }
    test_case(loaded && ran && result.termination == GBL_RUN_PROGRESS &&
                  machine.iwram[0x305u] == UINT8_C(0x05) &&
                  machine.cpu.r0_7[0] == UINT32_C(0x03000305),
              "ARM STRB permits Rd=Rn alias without base writeback");
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
}

static bool arm_transfer_unpredictable_is_atomic(uint32_t opcode)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine before = { 0 };
    gbl_machine expected = { 0 };
    gbl_trace_record records[4] = { 0 };
    gbl_trace_record records_before[4];
    gbl_trace_buffer trace = { records, 4u, 1u, UINT64_C(71) };
    const gbl_run_options options = {
        .cycle_budget = UINT64_C(8),
        .unit_limit = 1u,
        .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
        .trace_buffer = &trace
    };
    gbl_run_result result = { 0 };
    bool loaded;
    bool ran = false;
    bool atomic = false;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    records[0] = (gbl_trace_record){
        .sequence = UINT64_C(70),
        .guest_cycle = UINT64_C(19),
        .category = GBL_TRACE_BUS,
        .instruction_address = UINT32_C(0x08000080),
        .opcode = UINT32_C(0xE1A00000),
        .address = UINT32_C(0x03000180),
        .value = UINT32_C(0xAABBCCDD),
        .width = 4u,
        .access_class = GBL_BUS_CLASS_SEQUENTIAL,
        .bus_outcome = GBL_BUS_OUTCOME_RAM
    };
    if (loaded) {
        gbl_machine_reset(&machine);
        machine.cpu.r0_7[0] = UINT32_C(0x03000100);
        machine.cpu.r0_7[1] = UINT32_C(4);
        machine.cpu.r0_7[2] = UINT32_C(0xA1B2C3D4);
        write_word(machine.iwram, 0x100u, UINT32_C(0x11223344));
        prepare_arm_instruction(&machine, opcode, TEST_CPSR_SYSTEM);
        before = machine;
        expected = before;
        memcpy(records_before, records, sizeof(records_before));
        ran = gbl_cpu_run(&machine, &options, &result) ==
              GBL_RUN_STATUS_OK;
        expected.cpu.stopped = true;
        expected.cpu.stop_reason = GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION;
        atomic = ran && result.termination == GBL_RUN_STOPPED &&
            result.reason == GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION &&
            gbl_test_canonical_equal(&expected, &machine) &&
            gbl_test_same_instance_identity_equal(&before, &machine) &&
            trace.count == 1u && trace.next_sequence == UINT64_C(71) &&
            gbl_test_trace_equal(records, records_before,
                                 sizeof(records) / sizeof(records[0]));
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return loaded && atomic;
}

static void test_arm_transfer_unpredictable_refusals(void)
{
    const uint32_t register_pc = encode_arm_transfer(
        true, true, true, false, false, true, 0u, 2u, UINT16_C(15));
    const uint32_t preindexed_word_store_alias = encode_arm_transfer(
        false, true, true, false, true, false, 0u, 0u, 4u);
    const uint32_t postindexed_word_store_alias = encode_arm_transfer(
        false, false, true, false, false, false, 0u, 0u, 4u);
    const uint32_t preindexed_byte_store_alias = encode_arm_transfer(
        false, true, true, true, true, false, 0u, 0u, 4u);
    const uint32_t postindexed_byte_store_alias = encode_arm_transfer(
        false, false, true, true, false, false, 0u, 0u, 4u);
    const uint32_t preindexed_alias = encode_arm_transfer(
        true, true, true, false, true, true, 0u, 2u, 0u);
    const uint32_t postindexed_alias = encode_arm_transfer(
        true, false, true, false, false, false, 0u, 2u, 0u);
    const uint32_t pc_writeback = encode_arm_transfer(
        false, true, true, false, true, false, 15u, 2u, 4u);
    const uint32_t byte_pc_destination = encode_arm_transfer(
        false, true, true, true, false, true, 0u, 15u, 0u);
    const uint32_t byte_store_pc_source = encode_arm_transfer(
        false, true, true, true, false, false, 0u, 15u, 0u);
    const uint32_t load_base_alias = encode_arm_transfer(
        false, true, true, false, true, true, 0u, 0u, 4u);

    test_case(arm_transfer_unpredictable_is_atomic(register_pc),
              "ARM single transfer refuses R15 as scaled-register offset atomically");
    test_case(arm_transfer_unpredictable_is_atomic(preindexed_word_store_alias),
              "ARM STR pre-indexed writeback refuses Rd=Rn atomically");
    test_case(arm_transfer_unpredictable_is_atomic(postindexed_word_store_alias),
              "ARM STR post-indexed writeback refuses Rd=Rn atomically");
    test_case(arm_transfer_unpredictable_is_atomic(preindexed_byte_store_alias),
              "ARM STRB pre-indexed writeback refuses Rd=Rn atomically");
    test_case(arm_transfer_unpredictable_is_atomic(postindexed_byte_store_alias),
              "ARM STRB post-indexed writeback refuses Rd=Rn atomically");
    test_case(arm_transfer_unpredictable_is_atomic(preindexed_alias),
              "ARMv4T pre-indexed writeback refuses Rn=Rm atomically");
    test_case(arm_transfer_unpredictable_is_atomic(postindexed_alias),
              "ARMv4T post-indexed register transfer refuses Rn=Rm atomically");
    test_case(arm_transfer_unpredictable_is_atomic(pc_writeback),
              "ARM single transfer refuses PC base writeback atomically");
    test_case(arm_transfer_unpredictable_is_atomic(byte_pc_destination),
              "ARM LDRB to PC refuses architecturally unpredictable destination atomically");
    test_case(arm_transfer_unpredictable_is_atomic(byte_store_pc_source),
              "ARM STRB from PC refuses architecturally unpredictable source atomically");
    test_case(arm_transfer_unpredictable_is_atomic(load_base_alias),
              "ARMv4T LDR refuses writeback when Rd equals Rn atomically");
}

static bool arm_transfer_preflight_boundary(uint64_t cycle_budget,
                                            size_t trace_capacity,
                                            gbl_run_reason expected_reason)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine before = { 0 };
    gbl_trace_record records[4] = { 0 };
    gbl_trace_record records_before[4];
    gbl_trace_buffer trace = { records, trace_capacity, 1u, UINT64_C(90) };
    const uint32_t opcode = UINT32_C(0xE5A01004);
    const gbl_run_options options = {
        .cycle_budget = cycle_budget,
        .unit_limit = 1u,
        .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
        .trace_buffer = &trace
    };
    gbl_run_result result = { 0 };
    bool loaded;
    bool ran = false;
    bool matched = false;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    records[0] = (gbl_trace_record){
        .sequence = UINT64_C(89),
        .guest_cycle = UINT64_C(13),
        .category = GBL_TRACE_INSTRUCTION,
        .instruction_address = UINT32_C(0x08000080),
        .opcode = UINT32_C(0xE1A00000)
    };
    if (loaded) {
        gbl_machine_reset(&machine);
        machine.cpu.r0_7[0] = UINT32_C(0x03000100);
        machine.cpu.r0_7[1] = UINT32_C(0xA1B2C3D4);
        write_word(machine.iwram, 0x104u, 0u);
        prepare_arm_instruction(&machine, opcode, TEST_CPSR_SYSTEM);
        before = machine;
        memcpy(records_before, records, sizeof(records_before));
        ran = gbl_cpu_run(&machine, &options, &result) ==
              GBL_RUN_STATUS_OK;
        if (expected_reason == GBL_RUN_REASON_CYCLE_BUDGET ||
            expected_reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL) {
            matched = ran && result.reason == expected_reason &&
                result.termination ==
                    (expected_reason == GBL_RUN_REASON_CYCLE_BUDGET
                         ? GBL_RUN_TIMEOUT
                         : GBL_RUN_TRACE_OUTPUT_FULL) &&
                gbl_test_canonical_equal(&before, &machine) &&
                gbl_test_same_instance_identity_equal(&before, &machine) &&
                trace.count == 1u && trace.next_sequence == UINT64_C(90) &&
                gbl_test_trace_equal(records, records_before,
                                 sizeof(records) / sizeof(records[0]));
        } else {
            matched = ran && result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                result.termination == GBL_RUN_PROGRESS &&
                result.instructions == 1u && result.cycles == 7u &&
                trace.count == 4u &&
                trace.next_sequence == UINT64_C(93) &&
                machine.cpu.r0_7[0] == UINT32_C(0x03000104) &&
                read_test_word(machine.iwram, 0x104u) ==
                    UINT32_C(0xA1B2C3D4);
        }
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return loaded && matched;
}

static void test_arm_transfer_preflight_boundaries(void)
{
    test_case(arm_transfer_preflight_boundary(
                  UINT64_C(6), 4u, GBL_RUN_REASON_CYCLE_BUDGET),
              "ARM transfer one-short cycle budget preserves full state and trace buffer");
    test_case(arm_transfer_preflight_boundary(
                  UINT64_C(8), 3u, GBL_RUN_REASON_TRACE_OUTPUT_FULL),
              "ARM transfer one-short trace capacity preserves full state and trace buffer");
    test_case(arm_transfer_preflight_boundary(
                  UINT64_C(7), 4u, GBL_RUN_REASON_UNIT_LIMIT),
              "ARM transfer exact cycle and trace reservations commit the whole unit");
}

static bool arm_transfer_observes_bus_outcome(uint32_t address,
                                             gbl_bus_outcome expected_outcome)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_trace_record records[4] = { 0 };
    gbl_trace_buffer trace = { records, 4u, 0u, UINT64_C(0) };
    gbl_run_result result = { 0 };
    bool loaded;
    bool ran = false;
    size_t index;
    size_t matching_reads = 0u;
    bool matched = false;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[0] = address;
        machine.cpu.r0_7[2] = UINT32_C(0xDEADBEEF);
        machine.open_bus = UINT32_C(0xA1B2C3D4);
        ran = run_arm_instruction_with_trace(
            &machine, UINT32_C(0xE5D02000), TEST_CPSR_SYSTEM,
            UINT64_C(8), &trace, &result);
        for (index = 0u; index < trace.count; ++index) {
            const gbl_trace_record *record = &records[index];

            if (record->category == GBL_TRACE_BUS &&
                record->address == address) {
                matching_reads++;
                matched = record->bus_outcome == expected_outcome &&
                          record->value == machine.cpu.r0_7[2];
            }
        }
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return loaded && ran && result.termination == GBL_RUN_PROGRESS &&
           matching_reads == 1u && matched;
}

static void test_arm_transfer_unmodeled_bus_results(void)
{
    test_case(arm_transfer_observes_bus_outcome(
                  UINT32_C(0x00000000), GBL_BUS_OUTCOME_BIOS_ABSENT),
              "ARM byte load consumes the actual BIOS-absent bus result once");
    test_case(arm_transfer_observes_bus_outcome(
                  UINT32_C(0x04000180), GBL_BUS_OUTCOME_IO_UNIMPLEMENTED),
              "ARM byte load consumes the actual unimplemented-I/O bus result once");
    test_case(arm_transfer_observes_bus_outcome(
                  UINT32_C(0xFFFFFFFF), GBL_BUS_OUTCOME_UNMAPPED),
              "ARM byte load consumes the actual unmapped maximum-address result once");
}

static bool arm_transfer_increment_wraps_to_bios(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_trace_record records[4] = { 0 };
    gbl_trace_buffer trace = { records, 4u, 0u, UINT64_C(0) };
    gbl_run_result result = { 0 };
    bool loaded;
    bool ran = false;
    size_t index;
    size_t matching_reads = 0u;
    bool observed_read = false;
    bool wrapped = false;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[0] = UINT32_MAX;
        ran = run_arm_instruction_with_trace(
            &machine, UINT32_C(0xE5F02001), TEST_CPSR_SYSTEM,
            UINT64_C(8), &trace, &result);
        for (index = 0u; index < trace.count; ++index) {
            const gbl_trace_record *record = &records[index];

            if (record->category == GBL_TRACE_BUS && record->address == 0u) {
                matching_reads++;
                observed_read = record->bus_outcome ==
                                    GBL_BUS_OUTCOME_BIOS_ABSENT &&
                                record->value == machine.cpu.r0_7[2];
            }
        }
        wrapped = result.termination == GBL_RUN_PROGRESS &&
                  machine.cpu.r0_7[0] == 0u && matching_reads == 1u &&
                  observed_read;
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return loaded && ran && wrapped;
}

static void test_arm_transfer_modulo_address_wrap(void)
{
    test_case(arm_transfer_increment_wraps_to_bios(),
              "ARM single-transfer pre-index address and writeback wrap modulo 2^32");
}

static bool arm_loaded_pc_ignores_target_lane(uint8_t lane)
{
    const uint32_t target = UINT32_C(0x08000040);
    const uint32_t data_address = UINT32_C(0x03000100);
    const uint32_t raw_word = target | (uint32_t)lane;
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_trace_record records[4] = { 0 };
    gbl_trace_buffer trace = { records, 4u, 0u, UINT64_C(7) };
    gbl_run_result result = { 0 };
    bool loaded;
    bool ran = false;
    bool matched;

    make_empty_image(image);
    write_word(image, 0x40u, UINT32_C(0xE1A0A00A));
    write_word(image, 0x44u, UINT32_C(0xE1A0B00B));
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[0] = data_address;
        write_word(machine.iwram, 0x100u, raw_word);
        ran = run_arm_instruction_with_trace(
            &machine, UINT32_C(0xE590F000), TEST_CPSR_SYSTEM,
            UINT64_C(15), &trace, &result);
    }
    matched = loaded && ran &&
              result.termination == GBL_RUN_PROGRESS &&
              result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
              result.instructions == 1u && result.cycles == UINT64_C(15) &&
              trace.count == 4u &&
              trace.next_sequence == UINT64_C(11) &&
              records[1].address == (data_address & ~UINT32_C(3)) &&
              records[1].value == raw_word &&
              records[1].bus_outcome == GBL_BUS_OUTCOME_RAM &&
              records[2].address == target &&
              records[2].value == UINT32_C(0xE1A0A00A) &&
              records[2].access_class == GBL_BUS_CLASS_NONSEQUENTIAL &&
              records[3].address == target + UINT32_C(4) &&
              records[3].value == UINT32_C(0xE1A0B00B) &&
              records[3].access_class == GBL_BUS_CLASS_SEQUENTIAL &&
              machine.cpu.execution_address == target &&
              machine.cpu.cpsr == TEST_CPSR_SYSTEM &&
              machine.cpu.pipeline[0].address == target &&
              machine.cpu.pipeline[0].opcode == UINT32_C(0xE1A0A00A) &&
              machine.cpu.pipeline[0].width == 4u &&
              machine.cpu.pipeline[1].address == target + UINT32_C(4) &&
              machine.cpu.pipeline[1].opcode == UINT32_C(0xE1A0B00B) &&
              machine.cpu.pipeline[1].width == 4u;
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return matched;
}

static bool arm_loaded_pc_uses_actual_bus_result(
    uint32_t address, gbl_bus_outcome expected_outcome)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_trace_record records[4] = { 0 };
    gbl_trace_buffer trace = { records, 4u, 0u, UINT64_C(0) };
    gbl_run_result result = { 0 };
    uint32_t loaded_value = 0u;
    uint32_t target = 0u;
    bool loaded;
    bool ran = false;
    bool found_data = false;
    bool matched;
    size_t index;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[0] = address;
        machine.open_bus = UINT32_C(0xA1B2C3D4);
        ran = run_arm_instruction_with_trace(
            &machine, UINT32_C(0xE590F000), TEST_CPSR_SYSTEM,
            UINT64_C(3), &trace, &result);
        for (index = 0u; index < trace.count; ++index) {
            if (records[index].category == GBL_TRACE_BUS &&
                records[index].address == (address & ~UINT32_C(3))) {
                loaded_value = records[index].value;
                target = loaded_value & ~UINT32_C(3);
                found_data = records[index].bus_outcome == expected_outcome;
                break;
            }
        }
    }
    matched = loaded && ran && found_data &&
              result.termination == GBL_RUN_PROGRESS &&
              result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
              result.instructions == 1u && result.cycles == UINT64_C(3) &&
              result.bus_cycles == UINT64_C(3) &&
              result.internal_cycles == 0u &&
              trace.count == 4u && records[2].address == target &&
              records[3].address == target + UINT32_C(4) &&
              machine.cpu.execution_address == target &&
              machine.cpu.cpsr == TEST_CPSR_SYSTEM &&
              machine.cpu.pipeline[0].address == target &&
              machine.cpu.pipeline[1].address == target + UINT32_C(4);
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return matched;
}

static void test_loaded_pc_actual_bus_outcomes(void)
{
    test_case(arm_loaded_pc_uses_actual_bus_result(
                  UINT32_C(0x00000000), GBL_BUS_OUTCOME_BIOS_ABSENT),
              "LDR PC refills from the actual BIOS-absent word result");
    test_case(arm_loaded_pc_uses_actual_bus_result(
                  UINT32_C(0x04000180), GBL_BUS_OUTCOME_IO_UNIMPLEMENTED),
              "LDR PC refills from the actual unimplemented-I/O word result");
    test_case(arm_loaded_pc_uses_actual_bus_result(
                  UINT32_MAX - UINT32_C(3), GBL_BUS_OUTCOME_UNMAPPED),
              "LDR PC refills from the actual unmapped maximum word-address result");
}

static bool arm_loaded_pc_wraps_second_refill(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine before_boundary = { 0 };
    gbl_machine expected_boundary = { 0 };
    gbl_trace_record records[4] = { 0 };
    gbl_trace_record records_before_boundary[4];
    gbl_trace_buffer trace = { records, 4u, 0u, UINT64_C(0) };
    gbl_trace_buffer trace_before_boundary;
    const gbl_run_options boundary_options = {
        .cycle_budget = UINT64_C(1),
        .unit_limit = 1u,
        .category_mask = 0u,
        .trace_buffer = NULL
    };
    gbl_run_result result = { 0 };
    gbl_run_result boundary_result = { 0 };
    bool loaded;
    bool ran = false;
    bool first_refill_matched;
    bool boundary_matched = false;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[0] = UINT32_C(0x03000100);
        write_word(machine.iwram, 0x100u, UINT32_C(0xFFFFFFFE));
        ran = run_arm_instruction_with_trace(
            &machine, UINT32_C(0xE590F000), TEST_CPSR_SYSTEM,
            UINT64_C(3), &trace, &result);
    }
    first_refill_matched = loaded && ran &&
                           result.termination == GBL_RUN_PROGRESS &&
                           result.instructions == 1u &&
                           result.cycles == UINT64_C(3) &&
                           trace.count == 4u &&
                           records[1].value == UINT32_C(0xFFFFFFFE) &&
                           records[2].address == UINT32_C(0xFFFFFFFC) &&
                           records[2].bus_outcome == GBL_BUS_OUTCOME_UNMAPPED &&
                           records[3].address == 0u &&
                           records[3].bus_outcome ==
                               GBL_BUS_OUTCOME_BIOS_ABSENT &&
                           machine.cpu.execution_address ==
                               UINT32_C(0xFFFFFFFC) &&
                           machine.cpu.pipeline[0].address ==
                               UINT32_C(0xFFFFFFFC) &&
                           machine.cpu.pipeline[1].address == 0u &&
                           machine.cpu.pipeline[0].width == 4u &&
                           machine.cpu.pipeline[1].width == 4u;
    if (first_refill_matched) {
        gbl_run_status boundary_status;

        before_boundary = machine;
        expected_boundary = before_boundary;
        expected_boundary.cpu.stopped = true;
        expected_boundary.cpu.stop_reason =
            GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION;
        trace_before_boundary = trace;
        memcpy(records_before_boundary, records, sizeof(records));
        boundary_status = gbl_cpu_run(&machine, &boundary_options,
                                      &boundary_result);
        boundary_matched =
            boundary_status == GBL_RUN_STATUS_OK &&
            boundary_result.termination == GBL_RUN_STOPPED &&
            boundary_result.reason == GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION &&
            boundary_result.cycles == 0u && boundary_result.instructions == 0u &&
            gbl_test_canonical_equal(&expected_boundary, &machine) &&
            gbl_test_same_instance_identity_equal(&before_boundary, &machine) &&
            trace.count == trace_before_boundary.count &&
            trace.next_sequence == trace_before_boundary.next_sequence &&
            gbl_test_trace_equal(records, records_before_boundary,
                                 sizeof(records) / sizeof(records[0]));
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return first_refill_matched && boundary_matched;
}

static bool arm_loaded_pc_preflight_boundary(
    uint64_t cycle_budget, size_t trace_capacity, size_t trace_count,
    uint64_t next_sequence, uint64_t master_cycles,
    uint64_t retired_instructions, gbl_run_reason expected_reason)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine before;
    gbl_trace_record records[4];
    gbl_trace_record records_before[4];
    gbl_trace_buffer trace;
    const gbl_trace_buffer trace_before = {
        records, trace_capacity, trace_count, next_sequence
    };
    gbl_run_result result = { 0 };
    bool loaded;
    bool ran = false;
    bool matched;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    memset(records, 0xA5, sizeof(records));
    memcpy(records_before, records, sizeof(records_before));
    trace = trace_before;
    if (loaded) {
        machine_set_synthetic_cpu_clock(&machine, master_cycles);
        machine.cpu.retired_instructions = retired_instructions;
        machine.cpu.r0_7[0] = UINT32_C(0x03000100);
        write_word(machine.iwram, 0x100u, UINT32_C(0x08000040));
        prepare_arm_instruction(&machine, UINT32_C(0xE590F000),
                                TEST_CPSR_SYSTEM);
        before = machine;
        ran = run_traced_units(
            &machine, cycle_budget, 1u,
            GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS, &trace, &result);
        if (expected_reason == GBL_RUN_REASON_CYCLE_BUDGET ||
            expected_reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL ||
            expected_reason == GBL_RUN_REASON_COUNTER_OVERFLOW) {
            matched = ran && result.reason == expected_reason &&
                      result.cycles == 0u && result.instructions == 0u &&
                      gbl_test_canonical_equal(&before, &machine) &&
                      gbl_test_same_instance_identity_equal(&before,
                                                            &machine) &&
                      trace.records == trace_before.records &&
                      trace.count == trace_before.count &&
                      trace.capacity == trace_before.capacity &&
                      trace.next_sequence == trace_before.next_sequence &&
                      gbl_test_trace_equal(records, records_before,
                          sizeof(records_before) / sizeof(records_before[0]));
        } else {
            matched = ran && result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                      result.instructions == 1u &&
                      result.cycles == UINT64_C(15) && trace.count == 4u &&
                      trace.next_sequence == next_sequence + UINT64_C(4) &&
                      records[0].sequence == next_sequence &&
                      records[3].sequence == next_sequence + UINT64_C(3) &&
                      records[3].guest_cycle == master_cycles + UINT64_C(15) &&
                      machine.master_cycles == master_cycles + UINT64_C(15) &&
                      machine.cpu.retired_instructions ==
                          retired_instructions + UINT64_C(1) &&
                      machine.cpu.execution_address == UINT32_C(0x08000040) &&
                      machine.cpu.pipeline[1].address == UINT32_C(0x08000044);
        }
    } else {
        matched = false;
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return matched;
}

static void test_loaded_pc_target_and_preflight(void)
{
    uint8_t lane;

    for (lane = 0u; lane < 4u; ++lane) {
        test_case(arm_loaded_pc_ignores_target_lane(lane),
                  "ARMv4 LDR PC ignores loaded target lane bits and keeps ARM refill state");
    }
    test_case(arm_transfer_unpredictable_is_atomic(encode_arm_transfer(
                  false, true, true, false, false, true, 0u, 15u, 1u)),
              "ARM LDR PC refuses an unaligned source address atomically");
    test_case(arm_transfer_unpredictable_is_atomic(encode_arm_transfer(
                  false, false, true, false, true, true, 0u, 15u, 4u)),
              "ARMv4T LDRT to PC is architecturally unpredictable and atomic");
    test_case(arm_loaded_pc_wraps_second_refill(),
              "LDR PC wraps its refill then stops at the ARM sequential-wrap boundary");
    test_case(arm_loaded_pc_preflight_boundary(
                  UINT64_C(14), 4u, 0u, UINT64_C(0), UINT64_C(0),
                  UINT64_C(0),
                  GBL_RUN_REASON_CYCLE_BUDGET),
              "LDR PC one-short cycle budget preserves canonical state and caller trace");
    test_case(arm_loaded_pc_preflight_boundary(
                  UINT64_C(15), 4u, 1u, UINT64_C(90), UINT64_C(0),
                  UINT64_C(0),
                  GBL_RUN_REASON_TRACE_OUTPUT_FULL),
              "LDR PC one-short trace capacity preserves canonical state and caller trace");
    test_case(arm_loaded_pc_preflight_boundary(
                  UINT64_C(15), 4u, 0u, UINT64_MAX - UINT64_C(3),
                  UINT64_C(0), UINT64_C(0),
                  GBL_RUN_REASON_TRACE_OUTPUT_FULL),
              "LDR PC trace sequence overflow is refused before the data read");
    test_case(arm_loaded_pc_preflight_boundary(
                  UINT64_C(15), 4u, 0u, UINT64_MAX - UINT64_C(4),
                  UINT64_C(0), UINT64_C(0), GBL_RUN_REASON_NONE),
              "LDR PC exact cycle and trace reservations commit the complete refill");
    test_case(arm_loaded_pc_preflight_boundary(
                  UINT64_C(15), 4u, 0u, UINT64_C(0),
                  UINT64_MAX - UINT64_C(2), UINT64_C(0),
                  GBL_RUN_REASON_COUNTER_OVERFLOW),
              "LDR PC master-cycle overflow is refused before the data read");
    test_case(arm_loaded_pc_preflight_boundary(
                  UINT64_C(15), 4u, 0u, UINT64_C(0), UINT64_C(0), UINT64_MAX,
                  GBL_RUN_REASON_COUNTER_OVERFLOW),
              "LDR PC retired-instruction overflow is refused before the data read");
    test_case(arm_loaded_pc_preflight_boundary(
                  UINT64_C(15), 4u, 0u, UINT64_C(0),
                  UINT64_MAX - UINT64_C(15), UINT64_MAX - UINT64_C(1),
                  GBL_RUN_REASON_NONE),
              "LDR PC exact machine-counter, retired-count, cycle, and trace limits commit");
}

static void test_loaded_pc(void)
{
    test_loaded_pc_actual_bus_outcomes();
    test_loaded_pc_target_and_preflight();
}

static void test_arm_pc_operand_contexts(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    bool ran;

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xE1A0000F)); /* MOV R0, PC */
    loaded = machine_load(&machine, image);
    ran = loaded && run_arm_program_unit(&machine, 14u, &result) &&
          run_arm_program_unit(&machine, 6u, &result) &&
          result.instructions == 1u && result.cycles == 6u &&
          machine.cpu.r0_7[0] == UINT32_C(0x08000008) &&
          machine.cpu.execution_address == UINT32_C(0x08000004);
    test_case(ran,
              "normal ARM data-processing PC operand reads current plus eight");
    gbl_machine_dispose(&machine);

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xE1A0F000)); /* MOV PC, R0 */
    write_word(image, 0x40u, UINT32_C(0xE1A0A00A));
    write_word(image, 0x44u, UINT32_C(0xE1A0B00B));
    loaded = machine_load(&machine, image);
    machine.cpu.r0_7[0] = UINT32_C(0x08000040);
    ran = loaded && run_arm_program_unit(&machine, 14u, &result) &&
          run_arm_program_unit(&machine, 14u, &result) &&
          result.termination == GBL_RUN_PROGRESS &&
          result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
          result.instructions == 1u && result.cycles == 14u &&
          machine.cpu.cpsr == UINT32_C(0x000000DF) &&
          machine.cpu.execution_address == UINT32_C(0x08000040) &&
          machine.cpu.pipeline[0].width == 4u &&
          machine.cpu.pipeline[0].opcode == UINT32_C(0xE1A0A00A) &&
          machine.cpu.pipeline[1].opcode == UINT32_C(0xE1A0B00B);
    test_case(ran,
              "ARM data-processing PC destination branches without interworking");
    gbl_machine_dispose(&machine);

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xE580F000)); /* STR PC, [R0] */
    loaded = machine_load(&machine, image);
    machine.cpu.r0_7[0] = UINT32_C(0x02000000);
    ran = loaded && run_arm_program_unit(&machine, 14u, &result) &&
          run_arm_program_unit(&machine, 7u, &result) &&
          result.instructions == 1u && result.cycles == 7u &&
          machine.ewram[0] == UINT8_C(0x0C) &&
          machine.ewram[1] == UINT8_C(0x00) &&
          machine.ewram[2] == UINT8_C(0x00) &&
          machine.ewram[3] == UINT8_C(0x08);
    test_case(ran, "ARM STR PC source uses current plus twelve");
    gbl_machine_dispose(&machine);
}

static void test_thumb_pc_operand_contexts(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    bool normal_pc;
    bool aligned_address;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    normal_pc = loaded && run_thumb_instruction(
        &machine, UINT16_C(0x4678), 0u, 1u, &result) &&
        result.instructions == 1u && result.cycles == 3u &&
        machine.cpu.r0_7[0] == UINT32_C(0x08000004);
    test_case(normal_pc, "Thumb high-register PC operand reads current plus four");
    gbl_machine_dispose(&machine);

    make_empty_image(image);
    write_halfword(image, 0x02u, UINT16_C(0x4800)); /* LDR R0, [PC, #0] */
    write_word(image, 0x04u, UINT32_C(0x12345678));
    loaded = machine_load(&machine, image);
    machine.cpu.cpsr = TEST_CPSR_SYSTEM | UINT32_C(0x00000020);
    machine.cpu.execution_address = UINT32_C(0x08000002);
    machine.cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000002), UINT32_C(0x00004800), 2u, true
    };
    machine.cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000004), UINT32_C(0x00005678), 2u, true
    };
    machine.cpu.next_fetch_sequential = true;
    aligned_address = loaded && run_arm_program_unit(&machine, 11u, &result) &&
        result.instructions == 1u && result.cycles == 11u &&
        machine.cpu.r0_7[0] == UINT32_C(0x12345678) &&
        machine.cpu.execution_address == UINT32_C(0x08000004);
    test_case(aligned_address,
              "Thumb literal address uses aligned current plus four");
    gbl_machine_dispose(&machine);
}

static void test_pc_return_condition_and_refusal(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine before;
    gbl_machine expected;
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    bool condition_failed;
    bool absent_spsr;

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0x01B0F00E)); /* MOVEQS PC, LR */
    loaded = machine_load(&machine, image);
    machine.cpu.cpsr = TEST_CPSR_SVC | UINT32_C(0x000000C0);
    machine.cpu.spsr[2] = TEST_CPSR_USER | TEST_CPSR_N | TEST_CPSR_C;
    machine.cpu.svc_r13_14[1] = UINT32_C(0x08000040);
    condition_failed = loaded && run_arm_program_unit(&machine, 14u, &result) &&
        result.cycles == 14u &&
        run_arm_program_unit(&machine, 6u, &result) &&
        result.termination == GBL_RUN_PROGRESS &&
        result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
        result.instructions == 1u && result.cycles == 6u &&
        machine.cpu.cpsr == (TEST_CPSR_SVC | UINT32_C(0x000000C0)) &&
        machine.cpu.execution_address == UINT32_C(0x08000004) &&
        machine.cpu.pipeline[0].address == UINT32_C(0x08000004) &&
        machine.cpu.spsr[2] == (TEST_CPSR_USER | TEST_CPSR_N | TEST_CPSR_C) &&
        machine.cpu.svc_r13_14[1] == UINT32_C(0x08000040);
    test_case(condition_failed,
              "condition-failed S+PC retires sequentially without status restore");
    gbl_machine_dispose(&machine);

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xE1B0F00E)); /* MOVS PC, LR */
    loaded = machine_load(&machine, image);
    machine.cpu.r0_7[0] = UINT32_C(0xA5A5A5A5);
    machine.cpu.usr_r8_14[6] = UINT32_C(0x08000040);
    absent_spsr = loaded && run_arm_program_unit(&machine, 14u, &result) &&
        result.cycles == 14u;
    before = machine;
    expected = machine;
    expected.cpu.stopped = true;
    expected.cpu.stop_reason = GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION;
    absent_spsr = absent_spsr && run_arm_program_unit(&machine, 6u, &result) &&
        result.termination == GBL_RUN_STOPPED &&
        result.reason == GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION &&
        result.instructions == 0u && result.cycles == 0u &&
        machine.master_cycles == before.master_cycles &&
        gbl_test_canonical_equal(&expected, &machine) &&
        gbl_test_same_instance_identity_equal(&before, &machine);
    test_case(absent_spsr,
              "S+PC without an active SPSR refuses before machine effects");
    gbl_machine_dispose(&machine);
}

static void test_arm_pc_return(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine before;
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    gbl_trace_record records[4];
    gbl_trace_record records_before[4];
    gbl_trace_buffer trace;
    gbl_trace_buffer trace_before;
    uint64_t digest_before;
    bool loaded;
    bool primed;
    bool one_short;
    bool moved;
    bool subtracted;

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xE1B0F00E)); /* MOVS PC, LR */
    write_word(image, 0x40u, UINT32_C(0xE1A0A00A));
    write_word(image, 0x44u, UINT32_C(0xE1A0B00B));
    loaded = machine_load(&machine, image);

    machine.cpu.cpsr = TEST_CPSR_SVC | UINT32_C(0x000000C0);
    machine.cpu.spsr[2] = TEST_CPSR_USER | TEST_CPSR_N | TEST_CPSR_C;
    machine.cpu.svc_r13_14[0] = UINT32_C(0x03000100);
    machine.cpu.svc_r13_14[1] = UINT32_C(0x08000040);
    machine.cpu.usr_r8_14[5] = UINT32_C(0x03000200);
    machine.cpu.usr_r8_14[6] = UINT32_C(0x08000070);
    primed = loaded && run_arm_program_unit(&machine, 14u, &result) &&
        result.termination == GBL_RUN_PROGRESS && result.cycles == 14u;
    memset(records, 0xA5, sizeof(records));
    records[0].sequence = UINT64_C(23);
    records[0].guest_cycle = UINT64_C(41);
    records[0].category = GBL_TRACE_BUS;
    records[0].instruction_address = UINT32_C(0x08000008);
    records[0].opcode = UINT32_C(0xE1A00000);
    records[0].address = UINT32_C(0x02000004);
    records[0].value = UINT32_C(0xA1B2C3D4);
    records[0].width = 4u;
    records[0].access_class = GBL_BUS_CLASS_SEQUENTIAL;
    records[0].bus_outcome = GBL_BUS_OUTCOME_RAM;
    records[0].exception_kind = GBL_EXCEPTION_NONE;
    memcpy(records_before, records, sizeof(records));
    trace = (gbl_trace_buffer){ records, 4u, 1u, UINT64_C(23) };
    trace_before = trace;
    before = machine;
    digest_before = gbl_test_canonical_digest(&machine);
    one_short = primed && run_traced_units(
        &machine, 13u, 1u, GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS, &trace,
        &result) && result.termination == GBL_RUN_TIMEOUT &&
        result.reason == GBL_RUN_REASON_CYCLE_BUDGET && result.cycles == 0u &&
        result.instructions == 0u &&
        gbl_test_canonical_equal(&before, &machine) &&
        gbl_test_same_instance_identity_equal(&before, &machine) &&
        digest_before == gbl_test_canonical_digest(&machine) &&
        trace.records == trace_before.records &&
        trace.count == trace_before.count &&
        trace.capacity == trace_before.capacity &&
        trace.next_sequence == trace_before.next_sequence &&
        gbl_test_trace_equal(records, records_before,
                                 sizeof(records) / sizeof(records[0]));
    test_case(one_short,
              "one-short S+PC refill preserves full state and trace bytes");

    moved = primed && run_arm_program_unit(&machine, 14u, &result) &&
        result.termination == GBL_RUN_PROGRESS &&
        result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
        result.instructions == 1u && result.cycles == 14u &&
        machine.cpu.cpsr == machine.cpu.spsr[2] &&
        machine.cpu.execution_address == UINT32_C(0x08000040) &&
        machine.cpu.pipeline[0].width == 4u &&
        machine.cpu.pipeline[0].address == UINT32_C(0x08000040) &&
        machine.cpu.pipeline[0].opcode == UINT32_C(0xE1A0A00A) &&
        machine.cpu.pipeline[1].address == UINT32_C(0x08000044) &&
        machine.cpu.pipeline[1].opcode == UINT32_C(0xE1A0B00B) &&
        machine.cpu.svc_r13_14[0] == UINT32_C(0x03000100) &&
        machine.cpu.svc_r13_14[1] == UINT32_C(0x08000040) &&
        machine.cpu.usr_r8_14[5] == UINT32_C(0x03000200) &&
        machine.cpu.usr_r8_14[6] == UINT32_C(0x08000070);
    test_case(moved,
              "MOVS PC,LR restores captured SPSR banks and ARM refill state");

    if (loaded) {
        gbl_machine_dispose(&machine);
        make_empty_image(image);
        write_word(image, 0x00u, UINT32_C(0xE25EF004)); /* SUBS PC,LR,#4 */
        write_halfword(image, 0x40u, UINT16_C(0x200A));
        write_halfword(image, 0x42u, UINT16_C(0x210B));
        loaded = machine_load(&machine, image);
        machine.cpu.cpsr = TEST_CPSR_SVC | UINT32_C(0x000000C0);
        machine.cpu.spsr[2] = TEST_CPSR_SYSTEM | UINT32_C(0x00000020) |
                              TEST_CPSR_Z | TEST_CPSR_C;
        machine.cpu.svc_r13_14[0] = UINT32_C(0x03000100);
        machine.cpu.svc_r13_14[1] = UINT32_C(0x08000044);
        machine.cpu.usr_r8_14[5] = UINT32_C(0x03000200);
        machine.cpu.usr_r8_14[6] = UINT32_C(0x08000070);
        subtracted = loaded && run_arm_program_unit(&machine, 14u, &result) &&
            run_arm_program_unit(&machine, 8u, &result) &&
            result.termination == GBL_RUN_PROGRESS &&
            result.instructions == 1u && result.cycles == 8u &&
            machine.cpu.cpsr == machine.cpu.spsr[2] &&
            machine.cpu.execution_address == UINT32_C(0x08000040) &&
            machine.cpu.pipeline[0].width == 2u &&
            machine.cpu.pipeline[0].address == UINT32_C(0x08000040) &&
            machine.cpu.pipeline[0].opcode == UINT32_C(0x200A) &&
            machine.cpu.pipeline[1].address == UINT32_C(0x08000042) &&
            machine.cpu.pipeline[1].opcode == UINT32_C(0x210B) &&
            machine.cpu.svc_r13_14[0] == UINT32_C(0x03000100) &&
            machine.cpu.svc_r13_14[1] == UINT32_C(0x08000044) &&
            machine.cpu.usr_r8_14[5] == UINT32_C(0x03000200) &&
            machine.cpu.usr_r8_14[6] == UINT32_C(0x08000070);
    } else {
        subtracted = false;
    }
    test_case(subtracted,
              "SUBS PC,LR,#4 restores captured SPSR and Thumb refill state");

    gbl_machine_dispose(&machine);
}

static uint32_t encode_arm_mrs(bool saved, uint8_t destination)
{
    return UINT32_C(0xE10F0000) |
           (saved ? UINT32_C(0x00400000) : 0u) |
           ((uint32_t)destination << 12u);
}

static uint32_t encode_arm_msr_register(bool saved, uint8_t fields,
                                        uint8_t source)
{
    return UINT32_C(0xE120F000) |
           (saved ? UINT32_C(0x00400000) : 0u) |
           ((uint32_t)fields << 16u) | (uint32_t)source;
}

static uint32_t encode_arm_msr_immediate(bool saved, uint8_t fields,
                                         uint8_t rotate, uint8_t immediate)
{
    return UINT32_C(0xE320F000) |
           (saved ? UINT32_C(0x00400000) : 0u) |
           ((uint32_t)fields << 16u) | ((uint32_t)rotate << 8u) |
           (uint32_t)immediate;
}

static bool prime_psr_program(gbl_machine *machine, uint8_t image[])
{
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded = machine_load(machine, image);

    if (loaded) {
        machine->cpu.cpsr = TEST_CPSR_SVC;
    }
    return loaded && run_arm_program_unit(machine, 14u, &result) &&
           result.termination == GBL_RUN_PROGRESS && result.cycles == 14u;
}

static bool retire_psr_instruction(gbl_machine *machine,
                                   gbl_run_result *result)
{
    return run_arm_program_unit(machine, 6u, result) &&
           result->termination == GBL_RUN_PROGRESS &&
           result->reason == GBL_RUN_REASON_UNIT_LIMIT &&
           result->instructions == 1u && result->cycles == 6u;
}

static void test_psr_mrs_forms(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    const uint32_t initial_cpsr = TEST_CPSR_SVC | TEST_CPSR_N | TEST_CPSR_C;
    const uint32_t saved_cpsr = TEST_CPSR_USER | UINT32_C(0x20) | TEST_CPSR_Z;
    bool primed;
    bool cpsr_read;
    bool spsr_read;

    make_empty_image(image);
    write_word(image, 0x00u, encode_arm_mrs(false, 0u));
    write_word(image, 0x04u, encode_arm_mrs(true, 1u));
    primed = prime_psr_program(&machine, image);
    machine.cpu.cpsr = initial_cpsr;
    machine.cpu.spsr[2] = saved_cpsr;
    cpsr_read = primed && retire_psr_instruction(&machine, &result) &&
                machine.cpu.r0_7[0] == initial_cpsr;
    spsr_read = cpsr_read && retire_psr_instruction(&machine, &result) &&
                machine.cpu.r0_7[1] == saved_cpsr;
    test_case(spsr_read,
              "MRS CPSR and SPSR read the selected status registers");
    gbl_machine_dispose(&machine);
}

static void test_psr_register_field_masks(void)
{
    static const char *const names[] = {
        "MSR register c mask writes privileged controls and preserves flags",
        "MSR register x mask leaves unallocated extension byte unchanged",
        "MSR register s mask leaves unallocated status byte unchanged",
        "MSR register f mask updates flags and preserves controls"
    };
    static const uint8_t fields[] = { 1u, 2u, 4u, 8u };
    static const uint32_t operands[] = {
        UINT32_C(0x00000092), 0u, 0u, UINT32_C(0xA0000000)
    };
    uint8_t index;

    for (index = 0u; index < (uint8_t)4u; ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        const uint32_t initial_cpsr = TEST_CPSR_SVC | TEST_CPSR_V;
        const uint32_t write_mask = fields[index] == 1u
                                        ? UINT32_C(0x000000DF)
                                        : fields[index] == 8u
                                              ? UINT32_C(0xF0000000)
                                              : 0u;
        bool primed;
        bool retired;
        bool matched;

        make_empty_image(image);
        write_word(image, 0x00u, encode_arm_msr_register(false, fields[index],
                                                         0u));
        primed = prime_psr_program(&machine, image);
        machine.cpu.cpsr = initial_cpsr;
        machine.cpu.r0_7[0] = operands[index];
        retired = primed && retire_psr_instruction(&machine, &result);
        matched = retired && machine.cpu.cpsr ==
                                  ((initial_cpsr & ~write_mask) |
                                   (operands[index] & write_mask));
        test_case(matched, names[index]);
        gbl_machine_dispose(&machine);
    }
}

static void test_psr_immediate_field_masks(void)
{
    static const char *const names[] = {
        "MSR immediate c mask writes valid mode and control bits",
        "MSR immediate x mask leaves unallocated extension byte unchanged",
        "MSR immediate s mask leaves unallocated status byte unchanged",
        "MSR rotated immediate f mask updates the flags byte"
    };
    static const uint8_t fields[] = { 1u, 2u, 4u, 8u };
    static const uint8_t rotates[] = { 0u, 0u, 0u, 4u };
    static const uint8_t immediates[] = { 0x12u, 0x0Bu, 0xCDu, 0xF0u };
    static const uint32_t values[] = {
        UINT32_C(0x00000012), 0u, 0u, UINT32_C(0xF0000000)
    };
    uint8_t index;

    for (index = 0u; index < (uint8_t)4u; ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        const uint32_t initial_cpsr = TEST_CPSR_SVC | TEST_CPSR_N;
        const uint32_t write_mask = fields[index] == 1u
                                        ? UINT32_C(0x000000DF)
                                        : fields[index] == 8u
                                              ? UINT32_C(0xF0000000)
                                              : 0u;
        bool primed;
        bool retired;
        bool matched;

        make_empty_image(image);
        write_word(image, 0x00u,
                   encode_arm_msr_immediate(false, fields[index],
                                            rotates[index], immediates[index]));
        primed = prime_psr_program(&machine, image);
        machine.cpu.cpsr = initial_cpsr;
        retired = primed && retire_psr_instruction(&machine, &result);
        matched = retired && machine.cpu.cpsr ==
                                  ((initial_cpsr & ~write_mask) |
                                   (values[index] & write_mask));
        test_case(matched, names[index]);
        gbl_machine_dispose(&machine);
    }
}

static void test_psr_saved_register_and_immediate_effects(void)
{
    static const uint32_t modes[] = {
        TEST_CPSR_FIQ, TEST_CPSR_IRQ, TEST_CPSR_SVC, TEST_CPSR_ABT,
        TEST_CPSR_UND
    };
    static const uint32_t saved_before[] = {
        UINT32_C(0x80000050), UINT32_C(0x400000BF),
        UINT32_C(0x100000D2), UINT32_C(0x20000073),
        UINT32_C(0xA0000097)
    };
    static const uint32_t register_values[] = {
        UINT32_C(0x0000001F), UINT32_C(0x000000B0),
        UINT32_C(0x00000072), UINT32_C(0x0000009B),
        UINT32_C(0x00000077)
    };
    static const uint32_t saved_after_control[] = {
        UINT32_C(0x8000001F), UINT32_C(0x400000B0),
        UINT32_C(0x10000072), UINT32_C(0x2000009B),
        UINT32_C(0xA0000077)
    };
    static const uint32_t saved_after_flags[] = {
        UINT32_C(0xF000001F), UINT32_C(0xF00000B0),
        UINT32_C(0xF0000072), UINT32_C(0xF000009B),
        UINT32_C(0xF0000077)
    };
    static const char *const mode_names[] = {
        "FIQ", "IRQ", "SVC", "ABT", "UND"
    };
    size_t index;

    for (index = 0u; index < sizeof(modes) / sizeof(modes[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        uint32_t other_banks[5];
        bool primed;
        bool register_retired;
        bool immediate_retired;
        bool register_matched;
        bool immediate_matched;
        char description[128];

        make_empty_image(image);
        write_word(image, 0x00u, encode_arm_msr_register(true, 1u, 0u));
        write_word(image, 0x04u,
                   encode_arm_msr_immediate(true, 8u, 4u, 0xF0u));
        primed = prime_psr_program(&machine, image);
        machine.cpu.cpsr = modes[index] | UINT32_C(0x00000080) |
                           TEST_CPSR_C;
        memcpy(machine.cpu.spsr, saved_before, sizeof(saved_before));
        machine.cpu.r0_7[0] = register_values[index];
        memcpy(other_banks, saved_before, sizeof(other_banks));
        other_banks[index] = saved_after_control[index];

        register_retired = primed && retire_psr_instruction(&machine, &result);
        register_matched = register_retired &&
                           machine.cpu.cpsr ==
                               (modes[index] | UINT32_C(0x00000080) |
                                TEST_CPSR_C) &&
                           gbl_test_u32_array_equal(machine.cpu.spsr,
                                                    other_banks, 5u);
        (void)snprintf(description, sizeof(description),
                       "MSR SPSR_c register updates only the %s saved control bank",
                       mode_names[index]);
        test_case(register_matched, description);

        other_banks[index] = saved_after_flags[index];
        immediate_retired = register_matched &&
                            retire_psr_instruction(&machine, &result);
        immediate_matched = immediate_retired &&
                            machine.cpu.cpsr ==
                                (modes[index] | UINT32_C(0x00000080) |
                                 TEST_CPSR_C) &&
                            gbl_test_u32_array_equal(machine.cpu.spsr,
                                                     other_banks, 5u);
        (void)snprintf(description, sizeof(description),
                       "MSR SPSR_f rotated immediate updates only the %s saved flags",
                       mode_names[index]);
        test_case(immediate_matched, description);
        gbl_machine_dispose(&machine);
    }
}

static void test_psr_zero_field_masks(void)
{
    static const uint32_t opcodes[] = {
        UINT32_C(0xE120F000), /* MSR CPSR with no selected fields, R0 */
        UINT32_C(0xE320F013), /* MSR CPSR with no selected fields, #0x13 */
        UINT32_C(0xE160F000), /* MSR SPSR with no selected fields, R0 */
        UINT32_C(0xE360F013)  /* MSR SPSR with no selected fields, #0x13 */
    };
    static const uint32_t operands[] = {
        UINT32_C(0x00000013), 0u, UINT32_C(0x00000013), 0u
    };
    static const char *const names[] = {
        "MSR CPSR zero register mask retires with valid R0=0x13 unchanged",
        "MSR CPSR zero immediate mask retires with legal #0x13 unchanged",
        "MSR SPSR zero register mask retires with valid R0=0x13 unchanged",
        "MSR SPSR zero immediate mask retires with legal #0x13 unchanged"
    };
    static const uint32_t saved_status[5] = {
        UINT32_C(0x80000050), UINT32_C(0x400000BF),
        UINT32_C(0x100000D2), UINT32_C(0x20000073),
        UINT32_C(0xA0000097)
    };
    size_t index;

    for (index = 0u; index < sizeof(opcodes) / sizeof(opcodes[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        const uint32_t active_cpsr = TEST_CPSR_SVC | TEST_CPSR_N |
                                     UINT32_C(0x00000080);
        bool primed;
        bool retired;
        bool unchanged;

        make_empty_image(image);
        write_word(image, 0x00u, opcodes[index]);
        primed = prime_psr_program(&machine, image);
        machine.cpu.cpsr = active_cpsr;
        memcpy(machine.cpu.spsr, saved_status, sizeof(saved_status));
        machine.cpu.r0_7[0] = operands[index];
        retired = primed && retire_psr_instruction(&machine, &result);
        unchanged = retired && machine.cpu.cpsr == active_cpsr &&
                    gbl_test_u32_array_equal(machine.cpu.spsr,
                                             saved_status, 5u) &&
                    machine.cpu.execution_address == UINT32_C(0x08000004);
        test_case(unchanged, names[index]);
        gbl_machine_dispose(&machine);
    }
}

static void test_psr_composed_field_masks(void)
{
    static const uint32_t opcodes[] = {
        UINT32_C(0xE129F000), /* MSR CPSR_c|f, R0 */
        UINT32_C(0xE329F14D), /* MSR CPSR_c|f, ROR(0x4D, 2) */
        UINT32_C(0xE169F000), /* MSR SPSR_c|f, R0 */
        UINT32_C(0xE369F14D)  /* MSR SPSR_c|f, ROR(0x4D, 2) */
    };
    static const uint32_t initial_cpsr[2] = {
        UINT32_C(0x500055D3), UINT32_C(0x9000AA53)
    };
    static const uint32_t initial_spsr[2] = {
        UINT32_C(0x300056F7), UINT32_C(0x600078D3)
    };
    static const uint32_t source_values[] = {
        UINT32_C(0xA0000093), 0u,
        UINT32_C(0xA00000B7), 0u
    };
    static const uint32_t expected_cpsr[2] = {
        UINT32_C(0xA0005593), UINT32_C(0x4000AA13)
    };
    static const uint32_t expected_spsr[2] = {
        UINT32_C(0xA00056B7), UINT32_C(0x40007813)
    };
    static const uint32_t saved_initial[5] = {
        UINT32_C(0x80000050), UINT32_C(0x400000BF),
        UINT32_C(0x100000D2), UINT32_C(0x20000073),
        UINT32_C(0xA0000097)
    };
    static const char *const names[] = {
        "MSR CPSR_c|f register updates flags and controls while preserving x/s",
        "MSR CPSR_c|f rotated immediate updates flags and controls while preserving x/s",
        "MSR SPSR_c|f register updates the selected saved bank and preserves x/s",
        "MSR SPSR_c|f rotated immediate updates the selected saved bank and preserves x/s"
    };
    size_t index;

    for (index = 0u; index < sizeof(opcodes) / sizeof(opcodes[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        uint32_t expected_saved[5];
        const bool saved_target = (index & 2u) != 0u;
        const uint32_t expected_active = saved_target
                                             ? TEST_CPSR_SVC | TEST_CPSR_V |
                                                   UINT32_C(0x00000080)
                                             : expected_cpsr[index];
        bool primed;
        bool retired;
        bool matched;

        make_empty_image(image);
        write_word(image, 0x00u, opcodes[index]);
        primed = prime_psr_program(&machine, image);
        machine.cpu.cpsr = saved_target
                               ? expected_active
                               : initial_cpsr[index];
        memcpy(machine.cpu.spsr, saved_initial, sizeof(saved_initial));
        if (saved_target) {
            machine.cpu.spsr[2] = initial_spsr[index - 2u];
        }
        machine.cpu.r0_7[0] = source_values[index];
        memcpy(expected_saved, saved_initial, sizeof(expected_saved));
        if (saved_target) {
            expected_saved[2] = expected_spsr[index - 2u];
        }
        retired = primed && retire_psr_instruction(&machine, &result);
        matched = retired && machine.cpu.cpsr == expected_active &&
                  gbl_test_u32_array_equal(machine.cpu.spsr,
                                           expected_saved, 5u);
        test_case(matched, names[index]);
        gbl_machine_dispose(&machine);
    }
}

static void test_psr_mode_reads_and_banks(void)
{
    static const uint32_t modes[] = {
        TEST_CPSR_USER, TEST_CPSR_FIQ, TEST_CPSR_IRQ, TEST_CPSR_SVC,
        TEST_CPSR_ABT, TEST_CPSR_UND, TEST_CPSR_SYSTEM
    };
    uint8_t index;
    bool all_modes_read = true;
    bool all_saved_reads = true;
    bool bank_visibility;

    for (index = 0u; index < (uint8_t)7u; ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        const uint32_t status = modes[index] | TEST_CPSR_Z;
        bool loaded;
        bool primed;
        bool read;

        make_empty_image(image);
        write_word(image, 0x00u, encode_arm_mrs(false, 0u));
        loaded = machine_load(&machine, image);
        machine.cpu.cpsr = status;
        primed = loaded && run_arm_program_unit(&machine, 14u, &result);
        read = primed && retire_psr_instruction(&machine, &result) &&
               machine.cpu.r0_7[0] == status;
        all_modes_read = all_modes_read && read;
        gbl_machine_dispose(&machine);
    }
    for (index = 1u; index < (uint8_t)6u; ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        const uint32_t saved = modes[index] |
                               ((index & 1u) != 0u ? TEST_CPSR_N : 0u) |
                               ((index & 2u) != 0u ? TEST_CPSR_C : 0u) |
                               ((index & 4u) != 0u ? TEST_CPSR_V : 0u);
        bool loaded;
        bool primed;
        bool read;

        make_empty_image(image);
        write_word(image, 0x00u, encode_arm_mrs(true, 0u));
        loaded = machine_load(&machine, image);
        machine.cpu.cpsr = modes[index];
        if (index <= 5u) {
            machine.cpu.spsr[index - 1u] = saved;
        }
        primed = loaded && run_arm_program_unit(&machine, 14u, &result);
        read = primed && retire_psr_instruction(&machine, &result) &&
               machine.cpu.r0_7[0] == saved;
        all_saved_reads = all_saved_reads && read;
        gbl_machine_dispose(&machine);
    }
    test_case(all_modes_read && all_saved_reads,
              "MRS exposes CPSR in all seven modes and each exception SPSR bank");

    {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        cpu_test_allocator_state allocator_state = { 0 };
        gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        bool allocation_was_live;
        bool failed_allocation_was_untracked = false;
        bool allocation_was_released;
        bool loaded;
        bool ran;

        make_empty_image(image);
        write_word(image, 0x00u, encode_arm_msr_register(false, 1u, 0u));
        write_word(image, 0x04u, UINT32_C(0xE1A01008)); /* MOV R1, R8 */
        write_word(image, 0x08u, encode_arm_msr_register(false, 1u, 2u));
        write_word(image, 0x0Cu, UINT32_C(0xE1A03008)); /* MOV R3, R8 */
        loaded = machine_load_with_allocator(&machine, image, &allocator_state);
        machine.cpu.cpsr = TEST_CPSR_SVC;
        machine.cpu.r0_7[0] = TEST_CPSR_FIQ;
        machine.cpu.r0_7[2] = TEST_CPSR_SYSTEM;
        machine.cpu.fiq_r8_14[0] = UINT32_C(0xF1F1F1F1);
        machine.cpu.usr_r8_14[0] = UINT32_C(0x51515151);
        ran = loaded && run_arm_program_unit(&machine, 14u, &result) &&
              retire_psr_instruction(&machine, &result) &&
              retire_psr_instruction(&machine, &result) &&
              retire_psr_instruction(&machine, &result) &&
              retire_psr_instruction(&machine, &result) &&
              machine.cpu.r0_7[1] == UINT32_C(0xF1F1F1F1) &&
              machine.cpu.r0_7[3] == UINT32_C(0x51515151) &&
              (machine.cpu.cpsr & TEST_CPSR_MODE_MASK) == TEST_CPSR_SYSTEM;
        bank_visibility = ran;

        allocation_was_live = loaded &&
                              allocator_state.successful_allocation_count == 1u &&
                              allocator_state.live_allocation_count == 1u &&
                              allocator_state.live_bytes == sizeof(image);
        if (loaded) {
            const size_t successful_before_failure =
                allocator_state.successful_allocation_count;
            const size_t live_before_failure =
                allocator_state.live_allocation_count;
            const size_t bytes_before_failure = allocator_state.live_bytes;
            gbl_load_result failed_load;

            allocator_state.fail_next_allocation = true;
            failed_load = gbl_load_rom(&machine, image, sizeof(image));
            failed_allocation_was_untracked =
                failed_load.status == GBL_LOAD_STATUS_RESOURCE_FAILURE &&
                failed_load.reason == GBL_LOAD_REASON_ALLOCATION &&
                allocator_state.successful_allocation_count ==
                    successful_before_failure &&
                allocator_state.live_allocation_count == live_before_failure &&
                allocator_state.live_bytes == bytes_before_failure;
        }
        gbl_machine_dispose(&machine);
        allocation_was_released = allocator_state.live_allocation_count == 0u &&
                                  allocator_state.live_bytes == 0u;
        test_case(allocation_was_live && failed_allocation_was_untracked &&
                      allocation_was_released,
                  "PSR bank-visibility fixture balances owned ROM allocation");
    }
    test_case(bank_visibility,
              "CPSR mode writes expose distinct FIQ and User/System R8 banks");
}

static void test_psr_privilege_and_saved_state(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool user_flags;
    bool saved_t;
    bool condition_failed;

    make_empty_image(image);
    write_word(image, 0x00u, encode_arm_msr_register(false, 15u, 0u));
    write_word(image, 0x04u, encode_arm_msr_immediate(true, 1u, 0u, 0x30u));
    write_word(image, 0x08u, encode_arm_mrs(true, 1u));
    if (machine_load(&machine, image)) {
        machine.cpu.cpsr = TEST_CPSR_USER | UINT32_C(0x00000080);
        machine.cpu.r0_7[0] = UINT32_C(0xA00000F3);
        user_flags = run_arm_program_unit(&machine, 14u, &result) &&
                     retire_psr_instruction(&machine, &result) &&
                     machine.cpu.cpsr == (TEST_CPSR_USER | UINT32_C(0x00000080) |
                                          UINT32_C(0xA0000000));
    } else {
        user_flags = false;
    }
    gbl_machine_dispose(&machine);

    machine = (gbl_machine){ 0 };
    make_empty_image(image);
    write_word(image, 0x00u, encode_arm_msr_immediate(true, 1u, 0u, 0x30u));
    write_word(image, 0x04u, encode_arm_mrs(true, 1u));
    if (machine_load(&machine, image)) {
        machine.cpu.cpsr = TEST_CPSR_SVC;
        machine.cpu.spsr[2] = TEST_CPSR_IRQ | UINT32_C(0x00000040) |
                              TEST_CPSR_N;
        saved_t = run_arm_program_unit(&machine, 14u, &result) &&
                  retire_psr_instruction(&machine, &result) &&
                  machine.cpu.spsr[2] ==
                      (TEST_CPSR_USER | UINT32_C(0x20) | TEST_CPSR_N) &&
                  retire_psr_instruction(&machine, &result) &&
                  machine.cpu.r0_7[1] == machine.cpu.spsr[2];
    } else {
        saved_t = false;
    }
    gbl_machine_dispose(&machine);

    machine = (gbl_machine){ 0 };
    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0x0121F000)); /* MSREQ CPSR_c, R0 */
    if (machine_load(&machine, image)) {
        const uint32_t before = TEST_CPSR_SVC | TEST_CPSR_C;
        machine.cpu.cpsr = before;
        machine.cpu.r0_7[0] = TEST_CPSR_USER;
        condition_failed = run_arm_program_unit(&machine, 14u, &result) &&
                           retire_psr_instruction(&machine, &result) &&
                           machine.cpu.cpsr == before &&
                           machine.cpu.execution_address ==
                               UINT32_C(0x08000004);
    } else {
        condition_failed = false;
    }
    test_case(user_flags && saved_t && condition_failed,
              "MSR applies user flags-only writes and saved-state T while failed conditions retire unchanged");
    gbl_machine_dispose(&machine);
}

static void test_psr_unpredictable_refusals(void)
{
    static const char *const names[] = {
        "refusal [MSR CPSR_c, invalid mode, SVC]",
        "refusal [MSR CPSR_c immediate, T set, SVC]",
        "refusal [MRS CPSR, PC destination, SVC]",
        "refusal [MRS SPSR, absent User bank]",
        "refusal [MRS SPSR, absent System bank]",
        "refusal [MSR SPSR_c, absent User bank]",
        "refusal [MSR SPSR_c, absent System bank]",
        "refusal [MSR SPSR_c, invalid mode, SVC]",
        "refusal [MSR CPSR_x, reserved operand bit inside selected byte]",
        "refusal [MSR CPSR zero fields, reserved operand bit outside mask, SVC]",
        "refusal [MSR CPSR_f, StateMask T with c unselected, SVC]"
    };
    static const uint32_t opcodes[] = {
        UINT32_C(0xE121F000), /* MSR CPSR_c, R0 */
        UINT32_C(0xE321F020), /* MSR CPSR_c, #T */
        UINT32_C(0xE10FF000), /* MRS PC, CPSR */
        UINT32_C(0xE14F0000), /* MRS R0, SPSR */
        UINT32_C(0xE14F0000), /* MRS R0, SPSR */
        UINT32_C(0xE161F000), /* MSR SPSR_c, R0 */
        UINT32_C(0xE161F000), /* MSR SPSR_c, R0 */
        UINT32_C(0xE161F000), /* MSR SPSR_c, R0 */
        UINT32_C(0xE122F000), /* MSR CPSR_x, R0 */
        UINT32_C(0xE120F000), /* MSR CPSR with no selected fields, R0 */
        UINT32_C(0xE128F000)  /* MSR CPSR_f, R0 */
    };
    static const uint32_t modes[] = {
        TEST_CPSR_SVC, TEST_CPSR_SVC, TEST_CPSR_SVC, TEST_CPSR_USER,
        TEST_CPSR_SYSTEM, TEST_CPSR_USER, TEST_CPSR_SYSTEM,
        TEST_CPSR_SVC, TEST_CPSR_SVC, TEST_CPSR_SVC, TEST_CPSR_SVC
    };
    static const uint32_t operands[] = {
        UINT32_C(0x15), UINT32_C(0), UINT32_C(0), UINT32_C(0),
        UINT32_C(0), UINT32_C(0), UINT32_C(0), UINT32_C(0x15),
        UINT32_C(0x00000100), UINT32_C(0x00000113),
        UINT32_C(0x00000033)
    };
    uint8_t index;

    for (index = 0u; index < (uint8_t)11u; ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_machine before;
        gbl_machine expected;
        gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        gbl_trace_record records[2];
        gbl_trace_record records_before[2];
        gbl_trace_buffer trace;
        gbl_trace_buffer trace_before;
        bool loaded;
        bool primed;
        bool refused;

        make_empty_image(image);
        write_word(image, 0x00u, opcodes[index]);
        loaded = machine_load(&machine, image);
        machine.cpu.cpsr = modes[index];
        machine.cpu.r0_7[0] = operands[index];
        primed = loaded && run_arm_program_unit(&machine, 14u, &result);
        memset(records, 0x5Au, sizeof(records));
        records[0].sequence = UINT64_C(31);
        records[0].guest_cycle = UINT64_C(47);
        records[0].category = GBL_TRACE_BUS;
        records[0].instruction_address = UINT32_C(0x08000004);
        records[0].opcode = opcodes[index];
        records[0].address = UINT32_C(0x02000008);
        records[0].value = UINT32_C(0xA1B2C3D4);
        records[0].width = 4u;
        records[0].access_class = GBL_BUS_CLASS_SEQUENTIAL;
        records[0].bus_outcome = GBL_BUS_OUTCOME_RAM;
        records[0].exception_kind = GBL_EXCEPTION_NONE;
        memcpy(records_before, records, sizeof(records));
        trace = (gbl_trace_buffer){ records, 2u, 1u, UINT64_C(31) };
        trace_before = trace;
        before = machine;
        expected = machine;
        expected.cpu.stopped = true;
        expected.cpu.stop_reason = GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION;
        refused = primed && run_traced_units(
            &machine, 1u, 1u, GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
            &trace, &result) && result.termination == GBL_RUN_STOPPED &&
            result.reason == GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION &&
            result.instructions == 0u && result.cycles == 0u &&
            gbl_test_canonical_equal(&expected, &machine) &&
            gbl_test_same_instance_identity_equal(&before, &machine) &&
            machine.master_cycles == before.master_cycles &&
            trace.records == trace_before.records &&
            trace.count == trace_before.count &&
            trace.capacity == trace_before.capacity &&
            trace.next_sequence == trace_before.next_sequence &&
            gbl_test_trace_equal(records, records_before,
                                 sizeof(records) / sizeof(records[0]));
        test_case(refused, names[index]);
        gbl_machine_dispose(&machine);
    }
}

static void test_arithmetic(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    bool ran;

    make_program(image);
    loaded = machine_load(&machine, image);

    {
        static const uint8_t amounts[] = { 0u, 1u, 31u, 32u, 33u, 255u };
        static const uint32_t expected_values[] = {
            UINT32_C(0x80000001), UINT32_C(2), UINT32_C(0x80000000),
            0u, 0u, 0u
        };
        static const bool expected_carries[] = {
            true, true, false, true, false, false
        };
        bool vectors_match = true;
        size_t index;

        for (index = 0u; index < sizeof(amounts) / sizeof(amounts[0]);
             ++index) {
            const gbl_shift_result shifted = gbl_shift(
                GBL_SHIFT_LSL, UINT32_C(0x80000001), amounts[index], true,
                true);

            if (shifted.value != expected_values[index] ||
                shifted.carry != expected_carries[index]) {
                vectors_match = false;
            }
        }
        test_case(loaded && vectors_match,
                  "shift helper defines counts zero, 1, 31, 32, 33 and 255");
    }

    {
        const gbl_shift_result rrx = gbl_shift(
            GBL_SHIFT_ROR, UINT32_C(3), 0u, true, false);
        const gbl_shift_result lsr = gbl_shift(
            GBL_SHIFT_LSR, UINT32_C(0x80000001), 0u, false, false);
        const gbl_shift_result asr = gbl_shift(
            GBL_SHIFT_ASR, UINT32_C(0x80000001), 0u, false, false);

        test_case(loaded && rrx.value == UINT32_C(0x80000001) && rrx.carry &&
                      lsr.value == 0u && lsr.carry &&
                      asr.value == UINT32_MAX && asr.carry,
                  "shift helper distinguishes RRX, LSR zero and ASR zero");
    }

    {
        const gbl_arithmetic_result addition = gbl_add_flags(
            UINT32_C(0x7FFFFFFF), UINT32_C(1));
        const gbl_arithmetic_result subtraction = gbl_sub_flags(
            UINT32_C(0x80000000), UINT32_C(1));

        test_case(loaded && addition.value == UINT32_C(0x80000000) &&
                      !addition.carry && addition.overflow &&
                      subtraction.value == UINT32_C(0x7FFFFFFF) &&
                      subtraction.carry && subtraction.overflow,
                  "add/sub helpers return wrapped value, carry and overflow");
    }

    machine.cpu.r0_7[0] = UINT32_C(0x7FFFFFFF);
    machine.cpu.r0_7[1] = UINT32_C(1);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE0902001),
                                            TEST_CPSR_V, &result);
    test_case(ran && result.termination == GBL_RUN_PROGRESS &&
                  result.instructions == 1u &&
                  machine.cpu.r0_7[2] == UINT32_C(0x80000000) &&
                  (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_V |
                                       TEST_CPSR_C | TEST_CPSR_Z)) ==
                      (TEST_CPSR_N | TEST_CPSR_V),
              "ADDS wraps at signed maximum and sets N/V independently");

    machine.cpu.r0_7[0] = UINT32_C(0x80000000);
    machine.cpu.r0_7[1] = UINT32_C(1);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE0503001),
                                            0u, &result);
    test_case(ran && result.termination == GBL_RUN_PROGRESS &&
                  result.instructions == 1u &&
                  machine.cpu.r0_7[3] == UINT32_C(0x7FFFFFFF) &&
                  (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_V |
                                       TEST_CPSR_C | TEST_CPSR_Z)) ==
                      (TEST_CPSR_V | TEST_CPSR_C),
              "SUBS wraps at signed minimum and sets carry/no-borrow and V");

    machine.cpu.r0_7[0] = UINT32_C(0x80000001);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1B02080),
                                            TEST_CPSR_V, &result);
    test_case(ran && machine.cpu.r0_7[2] == UINT32_C(2) &&
                  (machine.cpu.cpsr & (TEST_CPSR_C | TEST_CPSR_V)) ==
                      (TEST_CPSR_C | TEST_CPSR_V),
              "MOVS LSL immediate one returns shifted bit as carry");

    machine.cpu.r0_7[0] = UINT32_C(0x80000001);
    machine.cpu.r0_7[1] = UINT32_C(0x00000100);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1B02110),
                                            TEST_CPSR_C, &result);
    test_case(ran && machine.cpu.r0_7[2] == UINT32_C(0x80000001) &&
                  (machine.cpu.cpsr & TEST_CPSR_C) != 0u,
              "register shift uses low eight count bits and preserves carry at zero");

    machine.cpu.r0_7[0] = UINT32_C(0x80000001);
    machine.cpu.r0_7[1] = UINT32_C(31);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1B02110),
                                            0u, &result);
    test_case(ran && machine.cpu.r0_7[2] == UINT32_C(0x80000000) &&
                  (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_C)) ==
                      TEST_CPSR_N,
              "register LSL count 31 returns value and carry");

    machine.cpu.r0_7[0] = UINT32_C(0x80000001);
    machine.cpu.r0_7[1] = UINT32_C(32);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1B02110),
                                            0u, &result);
    test_case(ran && machine.cpu.r0_7[2] == 0u &&
                  result.cycles == 7u &&
                  (machine.cpu.cpsr & TEST_CPSR_C) != 0u,
              "register LSL count 32 costs an internal cycle and uses bit zero");

    machine.cpu.r0_7[0] = UINT32_C(0x80000001);
    machine.cpu.r0_7[1] = UINT32_C(33);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1B02110),
                                            TEST_CPSR_C, &result);
    test_case(ran && machine.cpu.r0_7[2] == 0u &&
                  (machine.cpu.cpsr & TEST_CPSR_C) == 0u,
              "register LSL count 33 produces zero and clear carry");

    machine.cpu.r0_7[0] = UINT32_C(0x80000001);
    machine.cpu.r0_7[1] = UINT32_C(255);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1B02110),
                                            TEST_CPSR_C, &result);
    test_case(ran && machine.cpu.r0_7[2] == 0u &&
                  (machine.cpu.cpsr & TEST_CPSR_C) == 0u,
              "register LSL count 255 is not reduced modulo word width");

    machine.cpu.r0_7[0] = UINT32_C(0x80000001);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1B03020),
                                            TEST_CPSR_V, &result);
    test_case(ran && machine.cpu.r0_7[3] == 0u &&
                  (machine.cpu.cpsr & (TEST_CPSR_C | TEST_CPSR_V)) ==
                      (TEST_CPSR_C | TEST_CPSR_V),
              "encoded LSR immediate zero means shift by 32");

    machine.cpu.r0_7[0] = UINT32_C(0x80000001);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1B03040),
                                            0u, &result);
    test_case(ran && machine.cpu.r0_7[3] == UINT32_MAX &&
                  (machine.cpu.cpsr & TEST_CPSR_C) != 0u,
              "encoded ASR immediate zero sign-fills by 32");

    machine.cpu.r0_7[0] = UINT32_C(3);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1B04060),
                                            TEST_CPSR_C, &result);
    test_case(ran && machine.cpu.r0_7[4] == UINT32_C(0x80000001) &&
                  (machine.cpu.cpsr & TEST_CPSR_C) != 0u,
              "ROR immediate zero performs RRX using old carry");

    machine.cpu.r0_7[0] = UINT32_C(3);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1B04060),
                                            0u, &result);
    test_case(ran && machine.cpu.r0_7[4] == UINT32_C(1) &&
                  (machine.cpu.cpsr & TEST_CPSR_C) != 0u,
              "RRX with clear old carry inserts zero and returns bit zero");

    machine.cpu.r0_7[0] = UINT32_C(0x12345678);
    machine.cpu.r0_7[4] = UINT32_C(0xA5A5A5A5);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0x11A04000),
                                            TEST_CPSR_Z, &result);
    test_case(ran && result.termination == GBL_RUN_PROGRESS &&
                  result.instructions == 1u &&
                  machine.cpu.r0_7[4] == UINT32_C(0xA5A5A5A5) &&
                  machine.cpu.execution_address == UINT32_C(0x08000004),
              "failed ARM condition retires without data effects");

    machine.cpu.r0_7[0] = 0u;
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE3A00102),
                                            0u, &result);
    test_case(ran && machine.cpu.r0_7[0] == UINT32_C(0x80000000),
              "MOV immediate rotates the eight-bit literal by an even amount");

    machine.cpu.r0_7[2] = UINT32_C(0x80000000);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE2921102),
                                            0u, &result);
    test_case(ran && machine.cpu.r0_7[1] == 0u &&
                  (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_Z |
                                       TEST_CPSR_C | TEST_CPSR_V)) ==
                      (TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V),
              "ADDS immediate uses rotated operand and independent carry/overflow");

    machine.cpu.r0_7[0] = UINT32_C(0xF0F0);
    machine.cpu.r0_7[1] = UINT32_C(0x0FF0);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE0102001),
                                            TEST_CPSR_C | TEST_CPSR_V, &result);
    test_case(ran && machine.cpu.r0_7[2] == UINT32_C(0xF0) &&
                  (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_Z |
                                       TEST_CPSR_C | TEST_CPSR_V)) ==
                      (TEST_CPSR_C | TEST_CPSR_V),
              "ANDS updates N/Z/C while preserving V");

    machine.cpu.r0_7[0] = UINT32_C(0xF0);
    machine.cpu.r0_7[1] = UINT32_C(0x0F);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1803001),
                                            0u, &result);
    test_case(ran && machine.cpu.r0_7[3] == UINT32_C(0xFF),
              "ORR combines two register operands");

    machine.cpu.r0_7[0] = UINT32_C(1);
    machine.cpu.r0_7[1] = UINT32_C(1);
    machine.cpu.r0_7[2] = UINT32_C(0xA5A5A5A5);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1500001),
                                            0u, &result);
    test_case(ran && machine.cpu.r0_7[2] == UINT32_C(0xA5A5A5A5) &&
                  (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_Z |
                                       TEST_CPSR_C | TEST_CPSR_V)) ==
                      (TEST_CPSR_Z | TEST_CPSR_C),
              "CMP sets flags without writing its encoded destination");

    {
        static const bool expected[] = {
            false, true, true, false, false, true, false, true,
            true, false, true, false, true, false, true
        };
        bool predicates_match = true;
        uint8_t condition;

        for (condition = 0u; condition < (uint8_t)15u; ++condition) {
            const uint32_t opcode = ((uint32_t)condition << 28u) |
                                    UINT32_C(0x01A04000);

            machine.cpu.r0_7[0] = UINT32_C(0x12345678);
            machine.cpu.r0_7[4] = UINT32_C(0xA5A5A5A5);
            ran = loaded && run_single_instruction(
                &machine, opcode, TEST_CPSR_C, &result);
            if (!ran || result.instructions != 1u ||
                machine.cpu.r0_7[4] !=
                    (expected[condition] ? UINT32_C(0x12345678)
                                         : UINT32_C(0xA5A5A5A5))) {
                predicates_match = false;
            }
        }
        test_case(loaded && predicates_match,
                  "all ARM condition predicates select the expected effects");
    }

    machine.cpu.r0_7[0] = UINT32_C(0x80000001);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1B02000),
                                            TEST_CPSR_C, &result);
    test_case(ran && machine.cpu.r0_7[2] == UINT32_C(0x80000001) &&
                  (machine.cpu.cpsr & TEST_CPSR_C) != 0u,
              "encoded LSL immediate zero leaves value and carry unchanged");

    machine.cpu.r0_7[0] = UINT32_C(0x80000003);
    machine.cpu.r0_7[1] = UINT32_C(1);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1B02130),
                                            0u, &result);
    test_case(ran && machine.cpu.r0_7[2] == UINT32_C(0x40000001) &&
                  (machine.cpu.cpsr & TEST_CPSR_C) != 0u,
              "register LSR shifts the selected operand and carry");

    machine.cpu.r0_7[0] = UINT32_C(0x80000003);
    machine.cpu.r0_7[1] = UINT32_C(1);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1B02150),
                                            0u, &result);
    test_case(ran && machine.cpu.r0_7[2] == UINT32_C(0xC0000001) &&
                  (machine.cpu.cpsr & TEST_CPSR_C) != 0u,
              "register ASR sign-extends with an explicit unsigned mask");

    machine.cpu.r0_7[0] = UINT32_C(0x80000003);
    machine.cpu.r0_7[1] = UINT32_C(1);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1B02170),
                                            0u, &result);
    test_case(ran && machine.cpu.r0_7[2] == UINT32_C(0xC0000001) &&
                  (machine.cpu.cpsr & TEST_CPSR_C) != 0u,
              "register ROR rotates by the low eight-bit count");

    machine.cpu.r0_7[0] = UINT32_C(0x12345678);
    ran = loaded && run_single_instruction(&machine, UINT32_C(0xE1B02460),
                                            0u, &result);
    test_case(ran && machine.cpu.r0_7[2] == UINT32_C(0x78123456) &&
                  (machine.cpu.cpsr & TEST_CPSR_C) == 0u,
              "nonzero immediate ROR rotates and reports result bit 31");

    {
        const gbl_shift_result lsr32 = gbl_shift(
            GBL_SHIFT_LSR, UINT32_C(0x80000001), 32u, false, true);
        const gbl_shift_result asr33 = gbl_shift(
            GBL_SHIFT_ASR, UINT32_C(0x80000001), 33u, false, true);
        const gbl_shift_result ror33 = gbl_shift(
            GBL_SHIFT_ROR, UINT32_C(0x80000003), 33u, false, true);

        test_case(lsr32.value == 0u && lsr32.carry &&
                      asr33.value == UINT32_MAX && asr33.carry &&
                      ror33.value == UINT32_C(0xC0000001) && ror33.carry,
                  "helper defines large LSR/ASR/ROR counts without host UB");
    }

    gbl_machine_dispose(&machine);
}

/* Literal Thumb opcodes and expected bit patterns: no production arithmetic
 * helper participates in the oracle. The next instruction consumes live state. */
static bool prepare_thumb_alu(gbl_machine *machine, uint16_t opcode,
                              uint32_t flags)
{
    uint8_t image[TEST_IMAGE_SIZE];

    make_empty_image(image);
    write_halfword(image, 0u, opcode);
    write_halfword(image, 2u, UINT16_C(0x46C0)); /* MOV r8,r8 */
    write_halfword(image, 4u, UINT16_C(0x46C0));
    write_halfword(image, 0x10u, UINT16_C(0x275A));
    write_halfword(image, 0x12u, UINT16_C(0x46C0));
    write_word(image, 0x20u, UINT32_C(0xE3A070A5));
    write_word(image, 0x24u, UINT32_C(0xE1A08008));
    if (!machine_load(machine, image)) {
        return false;
    }
    seed_nondefault_cpu_state(&machine->cpu);
    machine->cpu.cpsr = flags | TEST_CPSR_SYSTEM | TEST_CPSR_T;
    machine->cpu.execution_address = UINT32_C(0x08000000);
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000000), opcode, 2u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000002), UINT32_C(0x46C0), 2u, true
    };
    machine->cpu.next_fetch_sequential = true;
    machine->cpu.stopped = false;
    machine->cpu.stop_reason = GBL_CPU_STOP_NONE;
    machine->master_cycles = 19u;
    machine->open_bus = UINT32_C(0xA5C39E71);
    return true;
}

static void test_thumb_alu_vectors(void)
{
    static const struct {
        const char *name;
        uint16_t opcode;
        uint32_t left, right, incoming, expected, flags;
        uint64_t cycles;
    } vectors[] = {
        { "LSL immediate zero preserves C/V", 0x0008u, 0u, 0x80000001u, 0x30000000u, 0x80000001u, 0xB0000000u, 3u },
        { "LSL immediate one", 0x0048u, 0u, 0x80000001u, 0x10000000u, 2u, 0x30000000u, 3u },
        { "LSR immediate zero means 32", 0x0808u, 0u, 0x80000001u, 0x10000000u, 0u, 0x70000000u, 3u },
        { "ASR immediate zero means 32", 0x1008u, 0u, 0x80000001u, 0x10000000u, 0xFFFFFFFFu, 0xB0000000u, 3u },
        { "ADD register overflow", 0x1840u, 0x7FFFFFFFu, 1u, 0u, 0x80000000u, 0x90000000u, 3u },
        { "SUB register borrow", 0x1A40u, 0u, 1u, 0u, 0xFFFFFFFFu, 0x80000000u, 3u },
        { "ADD immediate3 carry", 0x1DC0u, 0xFFFFFFFFu, 0u, 0u, 6u, 0x20000000u, 3u },
        { "SUB immediate3 zero", 0x1FC0u, 7u, 0u, 0u, 0u, 0x60000000u, 3u },
        { "MOV immediate preserves C/V", 0x2000u, 0xFFFFFFFFu, 0u, 0x30000000u, 0u, 0x70000000u, 3u },
        { "CMP immediate no write", 0x2801u, 1u, 0u, 0u, 1u, 0x60000000u, 3u },
        { "ADD immediate8 overflow", 0x3001u, 0x7FFFFFFFu, 0u, 0u, 0x80000000u, 0x90000000u, 3u },
        { "SUB immediate8 overflow", 0x3801u, 0x80000000u, 0u, 0u, 0x7FFFFFFFu, 0x30000000u, 3u },
        { "AND preserves C/V", 0x4008u, 0x80000001u, 0x80000002u, 0x30000000u, 0x80000000u, 0xB0000000u, 3u },
        { "EOR zero", 0x4048u, 3u, 3u, 0x30000000u, 0u, 0x70000000u, 3u },
        { "LSL register", 0x4088u, 0x80000001u, 1u, 0x10000000u, 2u, 0x30000000u, 4u },
        { "LSR register", 0x40C8u, 0x80000001u, 1u, 0x10000000u, 0x40000000u, 0x30000000u, 4u },
        { "ASR register", 0x4108u, 0x80000001u, 1u, 0x10000000u, 0xC0000000u, 0xB0000000u, 4u },
        { "ADC consumes carry", 0x4148u, 0xFFFFFFFFu, 0u, 0x20000000u, 0u, 0x60000000u, 3u },
        { "ADC signed overflow", 0x4148u, 0x7FFFFFFFu, 0u, 0x20000000u, 0x80000000u, 0x90000000u, 3u },
        { "SBC consumes borrow", 0x4188u, 0u, 0u, 0u, 0xFFFFFFFFu, 0x80000000u, 3u },
        { "SBC no borrow", 0x4188u, 3u, 2u, 0x20000000u, 1u, 0x20000000u, 3u },
        { "ROR register", 0x41C8u, 0x80000001u, 1u, 0x10000000u, 0xC0000000u, 0xB0000000u, 4u },
        { "TST preserves destination", 0x4208u, 0x80000001u, 2u, 0x30000000u, 0x80000001u, 0x70000000u, 3u },
        { "NEG minimum overflow", 0x4248u, 7u, 0x80000000u, 0u, 0x80000000u, 0x90000000u, 3u },
        { "CMP register preserves destination", 0x4288u, 1u, 1u, 0u, 1u, 0x60000000u, 3u },
        { "CMN preserves destination", 0x42C8u, 0xFFFFFFFFu, 1u, 0u, 0xFFFFFFFFu, 0x60000000u, 3u },
        { "ORR preserves C/V", 0x4308u, 0x80000000u, 3u, 0x30000000u, 0x80000003u, 0xB0000000u, 3u },
        { "MUL preserves C/V", 0x4348u, 0x80000000u, 2u, 0x30000000u, 0u, 0x70000000u, 7u },
        { "MUL four internal cycles", 0x4348u, 0x12345678u, 3u, 0x30000000u, 0x369D0368u, 0x30000000u, 7u },
        { "BIC", 0x4388u, 0x80000003u, 3u, 0x30000000u, 0x80000000u, 0xB0000000u, 3u },
        { "MVN", 0x43C8u, 0u, 0xFFFFFFFFu, 0x30000000u, 0u, 0x70000000u, 3u },
        { "MUL negative early termination", 0x4348u, 0xFFFFFFFFu, 3u, 0x30000000u, 0xFFFFFFFDu, 0xB0000000u, 4u },
        { "MUL two internal cycles", 0x4348u, 0x100u, 3u, 0x30000000u, 0x300u, 0x30000000u, 5u },
        { "MUL three internal cycles", 0x4348u, 0x10000u, 3u, 0x30000000u, 0x30000u, 0x30000000u, 6u },
        { "LSL register aliases count and destination", 0x4080u, 1u, 7u, 0x30000000u, 2u, 0x10000000u, 4u },
        { "MUL zero retains C/V", 0x4348u, 0u, 0xFFFFFFFFu, 0x30000000u, 0u, 0x70000000u, 4u }
    };
    size_t index;

    for (index = 0u; index < sizeof(vectors) / sizeof(vectors[0]); ++index) {
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        bool valid = prepare_thumb_alu(&machine, vectors[index].opcode,
                                        vectors[index].incoming);
        const uint64_t retired = machine.cpu.retired_instructions;

        machine.cpu.r0_7[0] = vectors[index].left;
        machine.cpu.r0_7[1] = vectors[index].right;
        valid = valid && run_units(&machine, vectors[index].cycles, 1u, &result) &&
            result.instructions == 1u && result.cycles == vectors[index].cycles &&
            machine.master_cycles == 19u + vectors[index].cycles &&
            machine.cpu.r0_7[0] == vectors[index].expected &&
            machine.cpu.r0_7[1] == vectors[index].right &&
            machine.cpu.cpsr == (vectors[index].flags | TEST_CPSR_SYSTEM | TEST_CPSR_T) &&
            machine.cpu.execution_address == UINT32_C(0x08000002) &&
            machine.cpu.retired_instructions == retired + 1u;
        valid = valid && run_units(&machine, 3u, 1u, &result) &&
            result.instructions == 1u &&
            machine.cpu.execution_address == UINT32_C(0x08000004) &&
            machine.cpu.r0_7[0] == vectors[index].expected;
        test_case(valid, vectors[index].name);
        gbl_machine_dispose(&machine);
    }
}

static uint16_t encode_thumb_high(unsigned int operation,
                                  unsigned int rd, unsigned int rs)
{
    return (uint16_t)(0x4400u | (operation << 8u) |
                      ((rd & 8u) << 4u) | (rs << 3u) | (rd & 7u));
}

static void test_thumb_high_matrix(void)
{
    static const uint32_t modes[] = { TEST_CPSR_SYSTEM, TEST_CPSR_FIQ,
        TEST_CPSR_IRQ, TEST_CPSR_SVC, TEST_CPSR_ABT, TEST_CPSR_UND,
        TEST_CPSR_USER };
    size_t mode_index;
    unsigned int operation;

    for (mode_index = 0u; mode_index < 7u; ++mode_index) {
        for (operation = 0u; operation < 3u; ++operation) {
            bool valid = true;
            unsigned int rd, rs;
            char name[96];

            for (rd = 0u; rd < 15u; ++rd) {
                for (rs = 0u; rs < 16u; ++rs) {
                    gbl_machine machine = { 0 };
                    gbl_run_result result = { 0 };
                    gbl_cpu_state before;
                    uint32_t left, right, expected, flags;
                    unsigned int reg;

                    if (rd < 8u && rs < 8u) {
                        continue;
                    }
                    valid = prepare_thumb_alu(&machine,
                        encode_thumb_high(operation, rd, rs), 0xF0000000u) && valid;
                    machine.cpu.cpsr = 0xF0000020u | modes[mode_index];
                    before = machine.cpu;
                    left = arm_block_mode_register(&before, before.cpsr, (uint8_t)rd);
                    right = rs == 15u ? UINT32_C(0x08000004)
                        : arm_block_mode_register(&before, before.cpsr, (uint8_t)rs);
                    expected = operation == 0u ? left + right
                               : operation == 2u ? right : left;
                    /* All fixture operands are positive and their differences
                     * fit int32: relational order independently determines NZC. */
                    flags = operation != 1u ? 0xF0000000u
                        : left == right ? 0x60000000u
                        : left > right ? 0x20000000u : 0x80000000u;
                    valid = run_units(&machine, 3u, 1u, &result) && valid &&
                        result.instructions == 1u && result.cycles == 3u &&
                        machine.cpu.cpsr == (flags | 0x20u | modes[mode_index]) &&
                        machine.cpu.execution_address == UINT32_C(0x08000002);
                    for (reg = 0u; reg < 15u; ++reg) {
                        valid = valid && arm_block_mode_register(
                            &machine.cpu, before.cpsr, (uint8_t)reg) ==
                            (reg == rd ? expected : arm_block_mode_register(
                                &before, before.cpsr, (uint8_t)reg));
                    }
                    /* Check invisible banks as well as the current view. */
                    if (operation != 1u && rd >= 8u) {
                        if (modes[mode_index] == TEST_CPSR_FIQ) {
                            before.fiq_r8_14[rd - 8u] = expected;
                        } else if (rd < 13u || modes[mode_index] == TEST_CPSR_SYSTEM ||
                                   modes[mode_index] == TEST_CPSR_USER) {
                            before.usr_r8_14[rd - 8u] = expected;
                        } else {
                            uint32_t *bank = modes[mode_index] == TEST_CPSR_IRQ ? before.irq_r13_14
                                : modes[mode_index] == TEST_CPSR_SVC ? before.svc_r13_14
                                : modes[mode_index] == TEST_CPSR_ABT ? before.abt_r13_14
                                : before.und_r13_14;
                            bank[rd - 13u] = expected;
                        }
                    }
                    valid = valid && gbl_test_u32_array_equal(before.usr_r8_14, machine.cpu.usr_r8_14, 7u) &&
                        gbl_test_u32_array_equal(before.fiq_r8_14, machine.cpu.fiq_r8_14, 7u) &&
                        gbl_test_u32_array_equal(before.irq_r13_14, machine.cpu.irq_r13_14, 2u) &&
                        gbl_test_u32_array_equal(before.svc_r13_14, machine.cpu.svc_r13_14, 2u) &&
                        gbl_test_u32_array_equal(before.abt_r13_14, machine.cpu.abt_r13_14, 2u) &&
                        gbl_test_u32_array_equal(before.und_r13_14, machine.cpu.und_r13_14, 2u);
                    gbl_machine_dispose(&machine);
                }
            }
            (void)snprintf(name, sizeof(name), "high operation %u all legal non-PC destinations in mode %02X",
                           operation, (unsigned int)modes[mode_index]);
            test_case(valid, name);
        }
    }
}

static void test_thumb_high_pc(void)
{
    static const struct { uint16_t opcode; uint32_t input; bool arm; } cases[] = {
        { 0x4687u, 0x08000011u, false }, /* MOV PC,r0 */
        { 0x4487u, 0x0000000Du, false }, /* ADD PC,r0 */
        { 0x46C7u, 0x08000011u, false }, /* MOV PC,r8 */
        { 0x44C7u, 0x0000000Du, false }, /* ADD PC,r8 */
        { 0x4700u, 0x08000011u, false }, /* BX r0 */
        { 0x4740u, 0x08000020u, true }   /* BX r8 */
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        bool valid = prepare_thumb_alu(&machine, cases[index].opcode, 0xF0000000u);

        machine.cpu.r0_7[0] = cases[index].input;
        machine.cpu.usr_r8_14[0] = cases[index].input;
        valid = valid && run_units(&machine, cases[index].arm ? 14u : 8u,
                                   1u, &result) &&
            result.instructions == 1u &&
            result.cycles == (cases[index].arm ? 14u : 8u) &&
            machine.cpu.execution_address == (cases[index].arm ? 0x08000020u : 0x08000010u) &&
            machine.cpu.cpsr == (0xF000001Fu | (cases[index].arm ? 0u : 0x20u)) &&
            machine.cpu.pipeline[0].width == (cases[index].arm ? 4u : 2u) &&
            machine.cpu.pipeline[0].opcode == (cases[index].arm ? 0xE3A070A5u : 0x275Au);
        valid = valid && run_units(&machine, cases[index].arm ? 6u : 3u,
                                   1u, &result) &&
            result.instructions == 1u && machine.cpu.r0_7[7] == (cases[index].arm ? 0xA5u : 0x5Au);
        test_case(valid, "high PC write or BX refills aligned target and next call consumes it");
        gbl_machine_dispose(&machine);
    }
}

static void test_thumb_pc_destination_sources(void)
{
    unsigned int operation, source;

    for (operation = 0u; operation <= 2u; operation += 2u) {
        for (source = 0u; source < 16u; ++source) {
            gbl_machine machine = { 0 };
            gbl_run_result result = { 0 };
            bool valid = prepare_thumb_alu(&machine,
                encode_thumb_high(operation, 15u, source), 0xF0000000u);
            const uint32_t target = source != 15u ? 0x03000010u
                : operation == 0u ? 0x06000008u : 0x03000004u;
            const uint32_t operand = operation == 0u ? 12u : 0x03000010u;
            char name[80];

            machine.cpu.execution_address = 0x03000000u;
            machine.cpu.pipeline[0].address = 0x03000000u;
            machine.cpu.pipeline[1].address = 0x03000002u;
            write_halfword(machine.iwram, 4u, UINT16_C(0x275A));
            write_halfword(machine.iwram, 6u, UINT16_C(0x46C0));
            write_halfword(machine.iwram, 0x10u, UINT16_C(0x275A));
            write_halfword(machine.iwram, 0x12u, UINT16_C(0x46C0));
            write_halfword(machine.vram, 8u, UINT16_C(0x275A));
            write_halfword(machine.vram, 10u, UINT16_C(0x46C0));
            if (source < 8u) {
                machine.cpu.r0_7[source] = operand;
            } else if (source < 15u) {
                machine.cpu.usr_r8_14[source - 8u] = operand;
            }
            valid = valid && run_units(&machine, 2u, 1u, &result) &&
                result.instructions == 1u && result.cycles == 2u &&
                machine.cpu.execution_address == target && machine.cpu.cpsr == 0xF000003Fu &&
                machine.cpu.pipeline[0].address == target && machine.cpu.pipeline[0].width == 2u &&
                machine.cpu.pipeline[0].opcode == 0x275Au;
            valid = valid && run_units(&machine, 1u, 1u, &result) &&
                result.instructions == 1u && machine.cpu.r0_7[7] == 0x5Au;
            (void)snprintf(name, sizeof(name), "high operation %u PC destination source r%u retains Thumb and consumes target", operation, source);
            test_case(valid, name);
            gbl_machine_dispose(&machine);
        }
    }
}

static void test_thumb_bx_sources(void)
{
    unsigned int source;

    for (source = 0u; source < 16u; ++source) {
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        const bool arm = source % 2u != 0u;
        bool valid = prepare_thumb_alu(&machine,
            encode_thumb_high(3u, 0u, source), 0xF0000000u);
        char name[80];

        if (source < 8u) {
            machine.cpu.r0_7[source] = arm ? 0x08000020u : 0x08000011u;
        } else if (source < 15u) {
            machine.cpu.usr_r8_14[source - 8u] = arm ? 0x08000020u : 0x08000011u;
        } else {
            write_word(machine.rom, 4u, UINT32_C(0xE3A070A5));
        }
        valid = valid && run_units(&machine, arm ? 14u : 8u, 1u, &result) &&
            result.instructions == 1u && result.cycles == (arm ? 14u : 8u) &&
            machine.cpu.execution_address == (source == 15u ? 0x08000004u : arm ? 0x08000020u : 0x08000010u) &&
            machine.cpu.cpsr == (0xF000001Fu | (arm ? 0u : 0x20u));
        valid = valid && run_units(&machine, arm ? 6u : 3u, 1u, &result) &&
            result.instructions == 1u && machine.cpu.r0_7[7] == (arm ? 0xA5u : 0x5Au);
        (void)snprintf(name, sizeof(name), "BX source r%u switches state and consumes real target", source);
        test_case(valid, name);
        gbl_machine_dispose(&machine);
    }
}

static void test_thumb_flag_consumers(void)
{
    unsigned int equal;

    for (equal = 0u; equal < 2u; ++equal) {
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        bool valid = prepare_thumb_alu(&machine, UINT16_C(0x4540), 0xF0000000u); /* CMP r0,r8 */

        machine.cpu.r0_7[0] = 0x80000000u;
        machine.cpu.usr_r8_14[0] = equal != 0u ? 0x80000000u : 1u;
        machine.cpu.pipeline[1].opcode = 0xD005u; /* BEQ 08000010 */
        valid = valid && run_units(&machine, 3u, 1u, &result) &&
            result.instructions == 1u &&
            machine.cpu.cpsr == (equal != 0u ? 0x6000003Fu : 0x3000003Fu) &&
            machine.cpu.r0_7[0] == 0x80000000u;
        valid = valid && run_units(&machine, equal != 0u ? 8u : 3u, 1u, &result) &&
            result.instructions == 1u && machine.cpu.execution_address ==
                (equal != 0u ? 0x08000010u : 0x08000004u);
        test_case(valid, "high CMP signed overflow/equality flags drive the following conditional branch");
        gbl_machine_dispose(&machine);
    }
}

static void test_thumb_shift_boundaries(void)
{
    static const uint16_t opcodes[] = { 0x4088u, 0x40C8u, 0x4108u, 0x41C8u };
    static const uint32_t counts[] = { 0u, 31u, 32u, 33u, 255u, 256u };
    static const uint32_t values[4][6] = {
        { 0x80000001u, 0x80000000u, 0u, 0u, 0u, 0x80000001u },
        { 0x80000001u, 1u, 0u, 0u, 0u, 0x80000001u },
        { 0x80000001u, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu, 0x80000001u },
        { 0x80000001u, 3u, 0x80000001u, 0xC0000000u, 3u, 0x80000001u }
    };
    static const uint32_t flags[4][6] = {
        { 0xB0000000u, 0x90000000u, 0x70000000u, 0x50000000u, 0x50000000u, 0xB0000000u },
        { 0xB0000000u, 0x10000000u, 0x70000000u, 0x50000000u, 0x50000000u, 0xB0000000u },
        { 0xB0000000u, 0x90000000u, 0xB0000000u, 0xB0000000u, 0xB0000000u, 0xB0000000u },
        { 0xB0000000u, 0x10000000u, 0xB0000000u, 0xB0000000u, 0x10000000u, 0xB0000000u }
    };
    size_t op, count;

    for (op = 0u; op < 4u; ++op) {
        for (count = 0u; count < 6u; ++count) {
            gbl_machine machine = { 0 };
            gbl_run_result result = { 0 };
            bool valid = prepare_thumb_alu(&machine, opcodes[op], 0x30000000u);
            char name[80];

            machine.cpu.r0_7[0] = 0x80000001u;
            machine.cpu.r0_7[1] = counts[count];
            valid = valid && run_units(&machine, 4u, 1u, &result) &&
                result.instructions == 1u && result.cycles == 4u &&
                machine.cpu.r0_7[0] == values[op][count] &&
                machine.cpu.cpsr == (flags[op][count] | 0x3Fu);
            (void)snprintf(name, sizeof(name), "Thumb register shift %zu count %u", op, (unsigned int)counts[count]);
            test_case(valid, name);
            gbl_machine_dispose(&machine);
        }
    }
}

static void test_thumb_unit_bounds(void)
{
    static const struct { uint16_t opcode; uint64_t cost; size_t records; } forms[] = {
        { 0x4088u, 4u, 2u }, { 0x4348u, 7u, 2u }, { 0x4687u, 8u, 3u }
    };
    size_t form;
    unsigned int boundary;

    for (form = 0u; form < 3u; ++form) {
        for (boundary = 0u; boundary < 7u; ++boundary) {
            gbl_machine machine = { 0 }, before;
            gbl_run_result result = { 0 };
            gbl_trace_record records[5], prior[5];
            gbl_trace_buffer trace = { records, forms[form].records + 1u, 1u, 71u };
            gbl_run_options options = { forms[form].cost, 1u,
                GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS, &trace };
            bool valid = prepare_thumb_alu(&machine, forms[form].opcode, 0x30000000u);
            char name[96];

            machine.cpu.r0_7[0] = 0x08000011u;
            machine.cpu.r0_7[1] = 0x12345678u;
            if (form == 1u) {
                machine.cpu.r0_7[0] = 0x12345678u;
                machine.cpu.r0_7[1] = 3u;
            }
            memset(records, 0xA5, sizeof(records));
            memcpy(prior, records, sizeof(prior));
            if (boundary == 1u) { options.cycle_budget--; }
            if (boundary == 2u) { trace.capacity--; }
            if (boundary == 3u) { trace.next_sequence = UINT64_MAX - (uint64_t)forms[form].records + 1u; }
            if (boundary == 4u) {
                machine_set_synthetic_cpu_clock(
                    &machine, UINT64_MAX - forms[form].cost + 1u);
            }
            if (boundary == 5u) { machine.cpu.retired_instructions = UINT64_MAX; }
            if (boundary == 6u) {
                machine_set_synthetic_cpu_clock(
                    &machine, UINT64_MAX - forms[form].cost);
                machine.cpu.retired_instructions = UINT64_MAX - 1u;
                trace.next_sequence = UINT64_MAX - (uint64_t)forms[form].records;
            }
            before = machine;
            valid = valid && gbl_cpu_run(&machine, &options, &result) == GBL_RUN_STATUS_OK;
            if (boundary == 0u || boundary == 6u) {
                valid = valid && result.instructions == 1u && result.cycles == forms[form].cost &&
                    trace.count == forms[form].records + 1u &&
                    machine.master_cycles == before.master_cycles + forms[form].cost &&
                    machine.cpu.retired_instructions == before.cpu.retired_instructions + 1u &&
                    gbl_test_trace_equal(&records[0], &prior[0], 1u) &&
                    records[1].sequence == (boundary == 6u ? UINT64_MAX - (uint64_t)forms[form].records : 71u) &&
                    records[1].guest_cycle == before.master_cycles &&
                    records[2].guest_cycle == before.master_cycles +
                        (form == 2u ? UINT64_C(5) : forms[form].cost);
            } else {
                const gbl_run_reason reason = boundary == 1u ? GBL_RUN_REASON_CYCLE_BUDGET
                    : boundary == 2u || boundary == 3u ? GBL_RUN_REASON_TRACE_OUTPUT_FULL
                    : GBL_RUN_REASON_COUNTER_OVERFLOW;
                valid = valid && result.instructions == 0u && result.cycles == 0u &&
                    result.reason == reason && gbl_test_canonical_equal(&machine, &before) &&
                    gbl_test_same_instance_identity_equal(&before, &machine) &&
                    trace.count == 1u && trace.next_sequence == (boundary == 3u ? UINT64_MAX - (uint64_t)forms[form].records + 1u : 71u) &&
                    gbl_test_trace_equal(records, prior,
                                 sizeof(records) / sizeof(records[0]));
            }
            (void)snprintf(name, sizeof(name), "Thumb unit %04X exact/one-short bound %u", (unsigned int)forms[form].opcode, boundary);
            test_case(valid, name);
            gbl_machine_dispose(&machine);
        }
    }
}

static void test_thumb_high_restrictions(void)
{
    static const uint16_t opcodes[] = { 0x4408u, 0x4508u, 0x4608u, 0x45C7u, 0x4700u, 0x4740u, 0x4340u };
    size_t index;

    for (index = 0u; index < 7u; ++index) {
        gbl_machine machine = { 0 }, before;
        gbl_run_result result = { 0 };
        bool valid = prepare_thumb_alu(&machine, opcodes[index], 0xF0000000u);

        machine.cpu.r0_7[0] = 0x08000002u; /* preserve checked BX ARM alignment */
        machine.cpu.usr_r8_14[0] = 0xFFFFFFFFu; /* preserve checked refill extent */
        before = machine;
        valid = valid && run_units(&machine, 3u, 1u, &result) &&
            result.termination == GBL_RUN_STOPPED && result.reason == ((index == 4u || index == 5u)
                ? GBL_RUN_REASON_UNSUPPORTED_INSTRUCTION
                : GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION) &&
            result.instructions == 0u && result.cycles == 0u;
        before.cpu.stopped = true;
        before.cpu.stop_reason = (index == 4u || index == 5u)
            ? GBL_CPU_STOP_UNSUPPORTED_INSTRUCTION
            : GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION;
        test_case(valid && gbl_test_canonical_equal(&machine, &before),
                  "Thumb unpredictable encoding or static BX refusal has only documented stop effects");
        gbl_machine_dispose(&machine);
    }
}

static void test_thumb(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    bool ran;

    make_empty_image(image);
    write_halfword(image, 0x10u, UINT16_C(0x2342));
    write_halfword(image, 0x12u, UINT16_C(0x2301));
    write_word(image, 0x20u, UINT32_C(0xE1A00000));
    loaded = machine_load(&machine, image);

    machine.cpu.r0_7[0] = UINT32_C(0x08000011);
    machine.cpu.usr_r8_14[6] = UINT32_C(0xA5A5A5A5);
    {
        const uint64_t cycles_before = machine.master_cycles;
        bool one_short;

        prepare_arm_instruction(&machine, UINT32_C(0xE12FFF10), 0u);
        one_short = loaded && run_units(&machine, UINT64_C(7), 1u, &result) &&
            result.termination == GBL_RUN_TIMEOUT &&
            result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
            result.cycles == 0u && machine.master_cycles == cycles_before &&
            machine.cpu.execution_address == UINT32_C(0x08000000) &&
            (machine.cpu.cpsr & UINT32_C(0x20)) == 0u &&
            machine.cpu.usr_r8_14[6] == UINT32_C(0xA5A5A5A5);
        ran = loaded && run_units(&machine, UINT64_C(8), 1u, &result);
        test_case(one_short && ran && result.cycles == 8u &&
                  result.instructions == 1u &&
                  machine.cpu.execution_address == UINT32_C(0x08000010) &&
                  (machine.cpu.cpsr & UINT32_C(0x20)) != 0u &&
                  machine.cpu.pipeline[0].width == 2u &&
                  machine.cpu.pipeline[0].opcode == UINT32_C(0x2342) &&
                  machine.cpu.pipeline[1].opcode == UINT32_C(0x2301),
              "ARM BX preflights its budget then enters Thumb through bus refill");
    }

    ran = loaded && run_units(&machine, 3u, 1u, &result);
    test_case(ran && result.cycles == 3u && result.instructions == 1u &&
                  machine.cpu.r0_7[3] == UINT32_C(0x42) &&
                  machine.cpu.execution_address == UINT32_C(0x08000012),
              "Thumb instruction fetched by BX executes through the same core");

    machine.cpu.r0_7[0] = 0u;
    ran = loaded && run_thumb_instruction(&machine, UINT16_C(0x207F),
                                          TEST_CPSR_C | TEST_CPSR_V, 1u,
                                          &result);
    test_case(ran && machine.cpu.r0_7[0] == UINT32_C(0x7F) &&
                  (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_Z |
                                       TEST_CPSR_C | TEST_CPSR_V)) ==
                      (TEST_CPSR_C | TEST_CPSR_V),
              "Thumb MOV immediate updates N/Z and preserves C/V");

    machine.cpu.r0_7[0] = UINT32_C(0x7FFFFFFF);
    ran = loaded && run_thumb_instruction(&machine, UINT16_C(0x3001), 0u,
                                          1u, &result);
    test_case(ran && machine.cpu.r0_7[0] == UINT32_C(0x80000000) &&
                  (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_Z |
                                       TEST_CPSR_C | TEST_CPSR_V)) ==
                      (TEST_CPSR_N | TEST_CPSR_V),
              "Thumb ADD immediate wraps at signed maximum and sets overflow");

    machine.cpu.r0_7[0] = UINT32_C(0x80000000);
    ran = loaded && run_thumb_instruction(&machine, UINT16_C(0x3801), 0u,
                                          1u, &result);
    test_case(ran && machine.cpu.r0_7[0] == UINT32_C(0x7FFFFFFF) &&
                  (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_Z |
                                       TEST_CPSR_C | TEST_CPSR_V)) ==
                      (TEST_CPSR_C | TEST_CPSR_V),
              "Thumb SUB immediate wraps with no-borrow carry and overflow");

    machine.cpu.r0_7[0] = UINT32_C(1);
    machine.cpu.r0_7[1] = UINT32_C(0xA5A5A5A5);
    ran = loaded && run_thumb_instruction(&machine, UINT16_C(0x2801), 0u,
                                          1u, &result);
    test_case(ran && machine.cpu.r0_7[1] == UINT32_C(0xA5A5A5A5) &&
                  (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_Z |
                                       TEST_CPSR_C | TEST_CPSR_V)) ==
                      (TEST_CPSR_Z | TEST_CPSR_C),
              "Thumb CMP immediate updates flags without changing registers");

    machine.cpu.r0_7[0] = UINT32_C(0x12345678);
    ran = loaded && run_thumb_instruction(&machine, UINT16_C(0x4678), 0u,
                                          1u, &result);
    machine.cpu.r0_7[0] = UINT32_C(0x87654321);
    ran = ran && run_thumb_instruction(&machine, UINT16_C(0x4680), 0u,
                                       1u, &result);
    test_case(ran && machine.cpu.r0_7[0] == UINT32_C(0x87654321) &&
                  machine.cpu.usr_r8_14[0] == UINT32_C(0x87654321),
              "Thumb high MOV reads PC plus four and writes high registers");

    machine.cpu.r0_7[4] = UINT32_C(0x08000020);
    ran = loaded && run_thumb_instruction(&machine, UINT16_C(0x4720), 0u,
                                          12u, &result);
    test_case(ran && result.cycles == 14u &&
                  machine.cpu.execution_address == UINT32_C(0x08000020) &&
                  (machine.cpu.cpsr & UINT32_C(0x20)) == 0u &&
                  machine.cpu.pipeline[0].width == 4u &&
                  machine.cpu.pipeline[0].opcode == UINT32_C(0xE1A00000),
              "Thumb BX returns to ARM and refills aligned word instructions");

    gbl_machine_dispose(&machine);
}

static void test_decode(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    bool ran;

    make_empty_image(image);
    write_word(image, 0x10u, UINT32_C(0xE1A0200E));
    write_halfword(image, 0x06u, UINT16_C(0x2105));
    write_halfword(image, 0x08u, UINT16_C(0x2001));
    loaded = machine_load(&machine, image);

    ran = loaded && run_arm_instruction(&machine, UINT32_C(0xEB000002), 0u,
                                        14u, &result);
    ran = ran && result.instructions == 1u && result.cycles == 14u &&
          machine.cpu.execution_address == UINT32_C(0x08000010) &&
          machine.cpu.usr_r8_14[6] == UINT32_C(0x08000004) &&
          machine.cpu.pipeline[0].opcode == UINT32_C(0xE1A0200E);
    ran = ran && run_units(&machine, 6u, 1u, &result) &&
          machine.cpu.r0_7[2] == UINT32_C(0x08000004);
    test_case(loaded && ran,
              "ARM BL links the next instruction and refills without stale slots");

    ran = loaded && run_arm_instruction(&machine, UINT32_C(0x1A000001),
                                        TEST_CPSR_Z, 1u, &result);
    test_case(ran && result.termination == GBL_RUN_PROGRESS &&
                  result.cycles == 6u && machine.cpu.execution_address ==
                      UINT32_C(0x08000004) &&
                  machine.cpu.pipeline[0].address == UINT32_C(0x08000004),
              "condition-failed ARM branch uses sequential fetch only");

    {
        const uint32_t original_svc_spsr = UINT32_C(0x13572468);
        const uint32_t original_svc_lr = UINT32_C(0x24681357);
        bool swi_skipped;
        bool coprocessor_skipped;

        machine.cpu.spsr[2] = original_svc_spsr;
        machine.cpu.svc_r13_14[1] = original_svc_lr;
        ran = loaded && run_arm_instruction(
            &machine, UINT32_C(0x0F000042), 0u, 1u, &result);
        swi_skipped = ran && result.termination == GBL_RUN_PROGRESS &&
            result.instructions == 1u && result.cycles == 6u &&
            machine.cpu.execution_address == UINT32_C(0x08000004) &&
            machine.cpu.pipeline[0].address == UINT32_C(0x08000004) &&
            machine.cpu.cpsr == TEST_CPSR_SYSTEM && !machine.cpu.stopped &&
            machine.cpu.stop_reason == GBL_CPU_STOP_NONE &&
            machine.cpu.spsr[2] == original_svc_spsr &&
            machine.cpu.svc_r13_14[1] == original_svc_lr &&
            machine.cpu.last_exception.kind == GBL_EXCEPTION_NONE;

        ran = loaded && run_arm_instruction(
            &machine, UINT32_C(0x0C000010), 0u, 1u, &result);
        coprocessor_skipped = ran &&
            result.termination == GBL_RUN_PROGRESS &&
            result.instructions == 1u && result.cycles == 6u &&
            machine.cpu.execution_address == UINT32_C(0x08000004) &&
            machine.cpu.pipeline[0].address == UINT32_C(0x08000004) &&
            machine.cpu.cpsr == TEST_CPSR_SYSTEM && !machine.cpu.stopped &&
            machine.cpu.stop_reason == GBL_CPU_STOP_NONE &&
            machine.cpu.spsr[2] == original_svc_spsr &&
            machine.cpu.svc_r13_14[1] == original_svc_lr &&
            machine.cpu.last_exception.kind == GBL_EXCEPTION_NONE;

        test_case(swi_skipped && coprocessor_skipped,
                  "condition-failed ARM SWI and coprocessor instructions advance without exception entry");
    }

    {
        const uint64_t cycles_before = machine.master_cycles;
        const bool one_short = loaded && run_thumb_instruction(
            &machine, UINT16_C(0xE002), 0u, 5u, &result) &&
            result.termination == GBL_RUN_TIMEOUT &&
            result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
            result.cycles == 0u && machine.master_cycles == cycles_before &&
            machine.cpu.execution_address == UINT32_C(0x08000000);
        ran = loaded && run_thumb_instruction(&machine, UINT16_C(0xE002), 0u,
                                              6u, &result);
        test_case(one_short && ran && result.cycles == 8u &&
                  machine.cpu.execution_address == UINT32_C(0x08000008) &&
                  machine.cpu.pipeline[0].opcode == UINT32_C(0x2001) &&
                  machine.cpu.pipeline[0].width == 2u,
                  "Thumb branch preflights budget and discards stale slots");
    }

    {
        const bool taken = loaded && run_thumb_instruction(
            &machine, UINT16_C(0xD001), TEST_CPSR_Z, 6u, &result) &&
            result.cycles == 8u &&
            machine.cpu.execution_address == UINT32_C(0x08000006) &&
            machine.cpu.pipeline[0].opcode == UINT32_C(0x2105);
        const bool failed = loaded && run_thumb_instruction(
            &machine, UINT16_C(0xD001), 0u, 1u, &result) &&
            result.cycles == 3u &&
            machine.cpu.execution_address == UINT32_C(0x08000002);

        test_case(taken && failed,
                  "Thumb conditional branch selects target or sequential slot");
    }

    {
        const bool implemented_thumb_bl_prefix = loaded &&
            run_thumb_instruction(&machine, UINT16_C(0xF000), 0u,
                                  UINT64_C(1), &result) &&
            result.termination == GBL_RUN_PROGRESS &&
            result.instructions == 1u && result.cycles == 3u &&
            machine.cpu.execution_address == UINT32_C(0x08000002) &&
            machine.cpu.usr_r8_14[6] == UINT32_C(0x08000004) &&
            machine.cpu.stop_reason == GBL_CPU_STOP_NONE;
        const bool undefined_encoding = loaded && run_arm_instruction(
            &machine, UINT32_C(0xE7F000F0), 0u, 1u, &result) &&
            result.termination == GBL_RUN_STOPPED &&
            result.reason == GBL_RUN_REASON_GUEST_STOP &&
            machine.cpu.stop_reason == GBL_CPU_STOP_UNDEFINED_NO_BIOS &&
            machine.cpu.spsr[4] == TEST_CPSR_SYSTEM &&
            machine.cpu.execution_address == UINT32_C(4);

        test_case(implemented_thumb_bl_prefix && undefined_encoding,
                  "implemented Thumb BL prefix retires while architecturally undefined ARM words trap");
    }

    ran = loaded && run_thumb_instruction(&machine, UINT16_C(0xDE00), 0u,
                                          1u, &result);
    test_case(ran && result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_UNDEFINED_NO_BIOS &&
                  machine.cpu.spsr[4] ==
                      (TEST_CPSR_SYSTEM | UINT32_C(0x20)) &&
                  machine.cpu.execution_address == UINT32_C(4),
              "reserved Thumb conditional encoding is undefined, not a no-op");

    {
        const uint64_t cycles_before = machine.master_cycles;
        bool invalid_arm_alignment;
        bool invalid_refill_extent;

        machine.cpu.r0_7[0] = UINT32_C(0x08000002);
        invalid_arm_alignment = loaded && run_thumb_instruction(
            &machine, UINT16_C(0x4700), 0u, 2u, &result) &&
            result.termination == GBL_RUN_STOPPED &&
            result.reason == GBL_RUN_REASON_UNSUPPORTED_INSTRUCTION &&
            result.cycles == 0u && machine.master_cycles == cycles_before;
        machine.cpu.r0_7[0] = UINT32_C(0xFFFFFFFC);
        invalid_refill_extent = loaded && run_arm_instruction(
            &machine, UINT32_C(0xE12FFF10), 0u, 2u, &result) &&
            result.termination == GBL_RUN_STOPPED &&
            result.reason == GBL_RUN_REASON_UNSUPPORTED_INSTRUCTION &&
            result.cycles == 0u && machine.master_cycles == cycles_before;

        test_case(invalid_arm_alignment && invalid_refill_extent,
                  "BX rejects ARM misalignment and refill extent before effects");
    }

    gbl_machine_dispose(&machine);
}

static void test_thumb_pc_literal_matrix(void)
{
    static const struct {
        const char *name;
        uint16_t opcode;
        uint8_t immediate;
        uint32_t value;
    } cases[] = {
        { "Thumb PC literal offset zero", UINT16_C(0x4800), 0u,
          UINT32_C(0x11223344) },
        { "Thumb PC literal offset one scales by four", UINT16_C(0x4901), 1u,
          UINT32_C(0xAABBCCDD) },
        { "Thumb PC literal maximum offset scales by four", UINT16_C(0x4AFF), 255u,
          UINT32_C(0x5A6BC7D9) }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        const uint32_t address = UINT32_C(0x03000002);
        const uint32_t target = UINT32_C(4) +
                                ((uint32_t)cases[index].immediate << 2u);
        bool valid = prepare_thumb_transfer(&machine, cases[index].opcode,
                                            address, image);

        if (valid) {
            write_word(machine.iwram, target - 4u, UINT32_C(0xDEADBEEF));
            write_word(machine.iwram, target, cases[index].value);
            write_word(machine.iwram, target + 4u, UINT32_C(0x31415926));
            valid = run_units(&machine, 2u, 1u, &result) &&
                    result.termination == GBL_RUN_PROGRESS &&
                    result.instructions == 1u && result.cycles == 2u &&
                    machine.cpu.r0_7[(cases[index].opcode >> 8u) & 7u] ==
                        cases[index].value &&
                    machine.cpu.execution_address == address + 2u;
        }
        test_case(valid, cases[index].name);
        if (machine.initialized) {
            gbl_machine_dispose(&machine);
        }
    }
}

static void test_thumb_register_offset_matrix(void)
{
    static const struct {
        const char *name;
        uint16_t opcode;
        uint32_t offset;
        uint8_t width;
        bool load;
        uint32_t expected;
    } cases[] = {
        { "Thumb register STR aligns word store down", UINT16_C(0x50CA), 5u, 4u, false,
          UINT32_C(0xAABBCCDD) },
        { "Thumb register STRH aligns halfword store down", UINT16_C(0x52CA), 5u, 2u, false,
          UINT32_C(0x0000CCDD) },
        { "Thumb register STRB preserves neighboring bytes", UINT16_C(0x54CA), 5u, 1u, false,
          UINT32_C(0x000000DD) },
        { "Thumb register LDRSB sign-extends a negative byte", UINT16_C(0x56CA), 7u, 1u, true,
          UINT32_C(0xFFFFFFE4) },
        { "Thumb register LDR rotates the odd word lane", UINT16_C(0x58CA), 5u, 4u, true,
          UINT32_C(0x11E43382) },
        { "Thumb register LDRH rotates the odd halfword lane", UINT16_C(0x5ACA), 5u, 2u, true,
          UINT32_C(0x11000082) },
        { "Thumb register LDRH reads an even halfword", UINT16_C(0x5ACA), 4u, 2u, true,
          UINT32_C(0x00008211) },
        { "Thumb register LDRB zero-extends the selected byte", UINT16_C(0x5CCA), 5u, 1u, true,
          UINT32_C(0x00000082) },
        { "Thumb register LDRSH odd address sign-extends its byte", UINT16_C(0x5ECA), 7u, 2u, true,
          UINT32_C(0xFFFFFFE4) },
        { "Thumb register LDRSH even address sign-extends its halfword", UINT16_C(0x5ECA), 4u, 2u, true,
          UINT32_C(0xFFFF8211) }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        bool valid = prepare_thumb_transfer(
            &machine, cases[index].opcode, UINT32_C(0x03000000), image);
        const uint32_t original_cpsr = TEST_CPSR_SYSTEM | TEST_CPSR_T;

        if (valid) {
            machine.cpu.r0_7[1] = UINT32_C(0x03000100);
            machine.cpu.r0_7[2] = UINT32_C(0xAABBCCDD);
            machine.cpu.r0_7[3] = cases[index].offset;
            machine.iwram[0x103u] = UINT8_C(0x5A);
            machine.iwram[0x104u] = UINT8_C(0x11);
            machine.iwram[0x105u] = UINT8_C(0x82);
            machine.iwram[0x106u] = UINT8_C(0x33);
            machine.iwram[0x107u] = UINT8_C(0xE4);
            machine.iwram[0x108u] = UINT8_C(0x6B);
            valid = run_units(&machine, 2u, 1u, &result) &&
                    result.termination == GBL_RUN_PROGRESS &&
                    result.instructions == 1u && result.cycles == 2u &&
                    machine.cpu.r0_7[1] == UINT32_C(0x03000100) &&
                    machine.cpu.cpsr == original_cpsr &&
                    machine.cpu.execution_address == UINT32_C(0x03000002);
            if (cases[index].load) {
                valid = valid && machine.cpu.r0_7[2] == cases[index].expected &&
                        machine.iwram[0x103u] == UINT8_C(0x5A) &&
                        machine.iwram[0x108u] == UINT8_C(0x6B);
            } else if (cases[index].width == 4u) {
                valid = valid &&
                        read_test_word(machine.iwram, 0x104u) ==
                            cases[index].expected &&
                        machine.iwram[0x103u] == UINT8_C(0x5A) &&
                        machine.iwram[0x108u] == UINT8_C(0x6B);
            } else if (cases[index].width == 2u) {
                valid = valid &&
                        machine.iwram[0x104u] == UINT8_C(0xDD) &&
                        machine.iwram[0x105u] == UINT8_C(0xCC) &&
                        machine.iwram[0x106u] == UINT8_C(0x33) &&
                        machine.iwram[0x107u] == UINT8_C(0xE4) &&
                        machine.iwram[0x103u] == UINT8_C(0x5A) &&
                        machine.iwram[0x108u] == UINT8_C(0x6B);
            } else {
                valid = valid &&
                        machine.iwram[0x104u] == UINT8_C(0x11) &&
                        machine.iwram[0x105u] == UINT8_C(0xDD) &&
                        machine.iwram[0x106u] == UINT8_C(0x33) &&
                        machine.iwram[0x107u] == UINT8_C(0xE4) &&
                        machine.iwram[0x103u] == UINT8_C(0x5A) &&
                        machine.iwram[0x108u] == UINT8_C(0x6B);
            }
        }
        if (!valid && machine.initialized && cases[index].load) {
            printf("# observed opcode=%04X reason=%u stopped=%u rd=%08X\n",
                   (unsigned int)cases[index].opcode,
                   (unsigned int)result.reason,
                   machine.cpu.stopped ? 1u : 0u,
                   (unsigned int)machine.cpu.r0_7[2]);
        }
        test_case(valid, cases[index].name);
        if (machine.initialized) {
            gbl_machine_dispose(&machine);
        }
    }
}

static void test_thumb_transfer_operand_capture(void)
{
    static const struct {
        uint16_t opcode;
        bool load;
        uint32_t expected;
    } cases[] = {
        { UINT16_C(0x5089), false, UINT32_C(0x03000100) },
        { UINT16_C(0x5889), true, UINT32_C(0xC0FFEE73) }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        bool valid = prepare_thumb_transfer(
            &machine, cases[index].opcode, UINT32_C(0x03000000), image);

        if (valid) {
            machine.cpu.r0_7[1] = UINT32_C(0x03000100);
            machine.cpu.r0_7[2] = 4u;
            write_word(machine.iwram, 0x104u, UINT32_C(0xC0FFEE73));
            valid = run_units(&machine, 2u, 1u, &result) &&
                    result.instructions == 1u && result.cycles == 2u;
            if (cases[index].load) {
                valid = valid && machine.cpu.r0_7[1] == cases[index].expected &&
                        read_test_word(machine.iwram, 0x104u) ==
                            UINT32_C(0xC0FFEE73);
            } else {
                valid = valid && machine.cpu.r0_7[1] == cases[index].expected &&
                        read_test_word(machine.iwram, 0x104u) ==
                            UINT32_C(0x03000100);
            }
        }
        test_case(valid, cases[index].load
                             ? "Thumb LDR captures the old base before writing aliased Rd"
                             : "Thumb STR captures the old aliased base store source");
        if (machine.initialized) {
            gbl_machine_dispose(&machine);
        }
    }
}

static void test_thumb_immediate_transfer_matrix(void)
{
    static const struct {
        const char *name;
        uint16_t opcode;
        uint32_t offset;
        uint8_t width;
        bool load;
    } cases[] = {
        { "Thumb STR word immediate zero scale", UINT16_C(0x6008), 0u, 4u, false },
        { "Thumb STR word immediate one scales by four", UINT16_C(0x6048), 4u, 4u, false },
        { "Thumb STR word maximum immediate scales by four", UINT16_C(0x67C8), 124u, 4u, false },
        { "Thumb LDR word immediate zero scale", UINT16_C(0x6808), 0u, 4u, true },
        { "Thumb LDR word immediate one scales by four", UINT16_C(0x6848), 4u, 4u, true },
        { "Thumb LDR word maximum immediate scales by four", UINT16_C(0x6FC8), 124u, 4u, true },
        { "Thumb STRB immediate zero scale", UINT16_C(0x7008), 0u, 1u, false },
        { "Thumb STRB immediate one uses byte scale", UINT16_C(0x7048), 1u, 1u, false },
        { "Thumb STRB maximum immediate uses byte scale", UINT16_C(0x77C8), 31u, 1u, false },
        { "Thumb LDRB immediate zero scale", UINT16_C(0x7808), 0u, 1u, true },
        { "Thumb LDRB immediate one uses byte scale", UINT16_C(0x7848), 1u, 1u, true },
        { "Thumb LDRB maximum immediate uses byte scale", UINT16_C(0x7FC8), 31u, 1u, true }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        const uint32_t base_offset = UINT32_C(0x200);
        const uint32_t address_offset = base_offset + cases[index].offset;
        bool valid = prepare_thumb_transfer(
            &machine, cases[index].opcode, UINT32_C(0x08000000), image);

        if (valid) {
            machine.cpu.r0_7[0] = UINT32_C(0xA1B2C3D4);
            machine.cpu.r0_7[1] = UINT32_C(0x03000000) + base_offset;
            write_word(machine.iwram, address_offset,
                       UINT32_C(0x12345678));
            machine.iwram[address_offset - 1u] = UINT8_C(0xA7);
            machine.iwram[address_offset + 4u] = UINT8_C(0x9C);
            if (cases[index].width == 1u) {
                machine.iwram[address_offset] = UINT8_C(0xD2);
                machine.iwram[address_offset + 1u] = UINT8_C(0x6E);
            }
            valid = run_units(&machine, 4u,
                              1u, &result) &&
                    result.termination == GBL_RUN_PROGRESS &&
                    result.instructions == 1u &&
                    result.cycles == 4u &&
                    machine.cpu.r0_7[1] ==
                        UINT32_C(0x03000000) + base_offset;
            if (cases[index].load) {
                const uint32_t expected = cases[index].width == 4u
                    ? UINT32_C(0x12345678) : UINT32_C(0x000000D2);
                valid = valid && machine.cpu.r0_7[0] == expected;
            } else if (cases[index].width == 4u) {
                valid = valid &&
                        read_test_word(machine.iwram, address_offset) ==
                            UINT32_C(0xA1B2C3D4) &&
                        machine.iwram[address_offset - 1u] == UINT8_C(0xA7) &&
                        machine.iwram[address_offset + 4u] == UINT8_C(0x9C);
            } else {
                valid = valid &&
                        machine.iwram[address_offset] == UINT8_C(0xD4) &&
                        machine.iwram[address_offset - 1u] == UINT8_C(0xA7) &&
                        machine.iwram[address_offset + 1u] == UINT8_C(0x6E);
            }
        }
        if (!valid && machine.initialized) {
            printf("# immediate opcode=%04X reason=%u result=%08X target=%08X\n",
                   (unsigned int)cases[index].opcode,
                   (unsigned int)result.reason,
                   (unsigned int)machine.cpu.r0_7[0],
                   (unsigned int)(UINT32_C(0x03000000) + address_offset));
        }
        test_case(valid, cases[index].name);
        if (machine.initialized) {
            gbl_machine_dispose(&machine);
        }
    }
}

static void test_thumb_transfer_modulo_address(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    const uint16_t opcode = UINT16_C(0x5C8B);
    bool valid = prepare_thumb_transfer(&machine, opcode,
                                        UINT32_C(0x03000000), image);

    if (valid) {
        machine.cpu.r0_7[1] = UINT32_C(0xFFFFFFFC);
        machine.cpu.r0_7[2] = UINT32_C(0x08000004);
        valid = run_units(&machine, 6u, 1u, &result) &&
                result.instructions == 1u && result.cycles == 6u &&
                machine.cpu.r0_7[3] == (uint32_t)(opcode & UINT16_C(0x00FF));
    }
    test_case(valid,
              "Thumb register-offset byte address wraps modulo 2^32 to ROM");
    if (machine.initialized) {
        gbl_machine_dispose(&machine);
    }
}

static bool thumb_transfer_preflight_case(unsigned int boundary,
                                         bool sp_relative)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine before;
    gbl_trace_record records[5];
    gbl_trace_record records_before[5];
    gbl_trace_buffer trace = { records, 4u, 1u, UINT64_C(77) };
    gbl_run_options options = {
        .cycle_budget = 2u,
        .unit_limit = 1u,
        .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
        .trace_buffer = &trace
    };
    gbl_run_result result = { 0 };
    bool observed = false;
    bool loaded = prepare_thumb_transfer(
        &machine, sp_relative ? UINT16_C(0x9800) : UINT16_C(0x58CA),
        UINT32_C(0x03000000), image);

    memset(records, 0xA5, sizeof(records));
    if (loaded) {
        const uint32_t address = sp_relative
            ? UINT32_C(0x03000100) : UINT32_C(0x03000104);

        if (sp_relative) {
            machine.cpu.usr_r8_14[5] = UINT32_C(0x03000100);
        } else {
            machine.cpu.r0_7[1] = UINT32_C(0x03000100);
            machine.cpu.r0_7[3] = 4u;
        }
        write_word(machine.iwram, address - UINT32_C(0x03000000),
                   UINT32_C(0x44332211));
        if (boundary == 0u) {
            options.cycle_budget = 1u;
        } else if (boundary == 1u) {
            trace.capacity = 3u;
        }
        before = machine;
        memcpy(records_before, records, sizeof(records));
        observed = gbl_cpu_run(&machine, &options, &result) ==
                   GBL_RUN_STATUS_OK;
        if (boundary < 2u) {
            const gbl_run_reason expected_reason = boundary == 0u
                ? GBL_RUN_REASON_CYCLE_BUDGET
                : GBL_RUN_REASON_TRACE_OUTPUT_FULL;
            observed = observed && result.instructions == 0u &&
                result.cycles == 0u && result.reason == expected_reason &&
                result.termination == (boundary == 0u
                    ? GBL_RUN_TIMEOUT : GBL_RUN_TRACE_OUTPUT_FULL) &&
                gbl_test_canonical_equal(&before, &machine) &&
                gbl_test_same_instance_identity_equal(&before, &machine) &&
                trace.records == records && trace.count == 1u &&
                trace.capacity == (boundary == 0u ? 4u : 3u) &&
                trace.next_sequence == UINT64_C(77) &&
                gbl_test_trace_equal(records, records_before,
                                 sizeof(records) / sizeof(records[0]));
        } else {
            observed = observed && result.instructions == 1u &&
                result.cycles == 2u &&
                result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                result.termination == GBL_RUN_PROGRESS &&
                machine.cpu.r0_7[sp_relative ? 0u : 2u] ==
                    UINT32_C(0x44332211) &&
                trace.records == records && trace.count == 4u &&
                trace.capacity == 4u && trace.next_sequence == UINT64_C(80) &&
                records[2].address == address &&
                records[2].width == 4u &&
                gbl_test_trace_equal(&records[4], &records_before[4], 1u);
        }
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return loaded && observed;
}

static void test_thumb_transfer_preflight(void)
{
    test_case(thumb_transfer_preflight_case(0u, false),
              "Thumb transfer one-short cycle budget preserves state and trace bytes");
    test_case(thumb_transfer_preflight_case(1u, false),
              "Thumb transfer one-short trace capacity preserves state and caller records");
    test_case(thumb_transfer_preflight_case(2u, false),
              "Thumb transfer exact cycle and trace capacities commit the real bus read");
}

static void test_thumb_sp_preflight(void)
{
    test_case(thumb_transfer_preflight_case(0u, true),
              "Thumb SP load one-short cycle budget preserves state and trace bytes");
    test_case(thumb_transfer_preflight_case(1u, true),
              "Thumb SP load one-short trace capacity preserves full state and caller records");
    test_case(thumb_transfer_preflight_case(2u, true),
              "Thumb SP load exact cycle and trace reservations commit the actual bus result");
}

static void test_thumb_halfword_immediate_matrix(void)
{
    static const struct {
        const char *name;
        uint16_t opcode;
        uint32_t offset;
        bool load;
    } cases[] = {
        { "Thumb STRH immediate zero scale", UINT16_C(0x8008), 0u, false },
        { "Thumb STRH immediate one scales by two", UINT16_C(0x8048), 2u, false },
        { "Thumb STRH maximum immediate scales by two", UINT16_C(0x87C8), 62u, false },
        { "Thumb LDRH immediate zero scale", UINT16_C(0x8808), 0u, true },
        { "Thumb LDRH immediate one scales by two", UINT16_C(0x8848), 2u, true },
        { "Thumb LDRH maximum immediate scales by two", UINT16_C(0x8FC8), 62u, true }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        const uint32_t base_offset = UINT32_C(0x300);
        const uint32_t data_offset = base_offset + cases[index].offset;
        bool valid = prepare_thumb_transfer(
            &machine, cases[index].opcode, UINT32_C(0x08000000), image);

        if (valid) {
            machine.cpu.r0_7[0] = UINT32_C(0xA1B2C3D4);
            machine.cpu.r0_7[1] = UINT32_C(0x03000000) + base_offset;
            machine.iwram[data_offset - 1u] = UINT8_C(0xA7);
            write_halfword(machine.iwram, data_offset, UINT16_C(0xBEEF));
            machine.iwram[data_offset + 2u] = UINT8_C(0x9C);
            valid = run_units(&machine, 4u,
                              1u, &result) &&
                    result.termination == GBL_RUN_PROGRESS &&
                    result.instructions == 1u &&
                    result.cycles == 4u &&
                    machine.cpu.r0_7[1] ==
                        UINT32_C(0x03000000) + base_offset;
            if (cases[index].load) {
                valid = valid && machine.cpu.r0_7[0] == UINT32_C(0xBEEF) &&
                        machine.iwram[data_offset] == UINT8_C(0xEF) &&
                        machine.iwram[data_offset + 1u] == UINT8_C(0xBE);
            } else {
                valid = valid &&
                        machine.iwram[data_offset] == UINT8_C(0xD4) &&
                        machine.iwram[data_offset + 1u] == UINT8_C(0xC3) &&
                        machine.iwram[data_offset - 1u] == UINT8_C(0xA7) &&
                        machine.iwram[data_offset + 2u] == UINT8_C(0x9C);
            }
        }
        test_case(valid, cases[index].name);
        if (machine.initialized) {
            gbl_machine_dispose(&machine);
        }
    }
}

static void test_thumb_halfword_alignment(void)
{
    static const struct {
        const char *name;
        uint16_t opcode;
        bool load;
    } cases[] = {
        { "Thumb odd LDRH rotates the aligned halfword by eight", UINT16_C(0x8808), true },
        { "Thumb odd STRH aligns down and leaves neighbors", UINT16_C(0x8008), false }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        bool valid = prepare_thumb_transfer(
            &machine, cases[index].opcode, UINT32_C(0x08000000), image);

        if (valid) {
            machine.cpu.r0_7[0] = UINT32_C(0xA1B2C3D4);
            machine.cpu.r0_7[1] = UINT32_C(0x03000101);
            machine.iwram[0x0FFu] = UINT8_C(0x5A);
            machine.iwram[0x100u] = UINT8_C(0x11);
            machine.iwram[0x101u] = UINT8_C(0x82);
            machine.iwram[0x102u] = UINT8_C(0x33);
            valid = run_units(&machine, 4u,
                              1u, &result) &&
                    result.instructions == 1u &&
                    result.cycles == 4u &&
                    machine.cpu.r0_7[1] == UINT32_C(0x03000101);
            if (cases[index].load) {
                valid = valid && machine.cpu.r0_7[0] == UINT32_C(0x11000082) &&
                        machine.iwram[0x0FFu] == UINT8_C(0x5A) &&
                        machine.iwram[0x102u] == UINT8_C(0x33);
            } else {
                valid = valid && machine.iwram[0x100u] == UINT8_C(0xD4) &&
                        machine.iwram[0x101u] == UINT8_C(0xC3) &&
                        machine.iwram[0x0FFu] == UINT8_C(0x5A) &&
                        machine.iwram[0x102u] == UINT8_C(0x33);
            }
        }
        test_case(valid, cases[index].name);
        if (machine.initialized) {
            gbl_machine_dispose(&machine);
        }
    }
}

static void test_thumb_sp_relative_matrix(void)
{
    static const struct {
        const char *name;
        uint16_t opcode;
        uint32_t offset;
        bool load;
    } cases[] = {
        { "Thumb STR SP-relative offset zero", UINT16_C(0x9000), 0u, false },
        { "Thumb STR SP-relative offset one scales by four", UINT16_C(0x9001), 4u, false },
        { "Thumb STR SP-relative maximum offset scales by four", UINT16_C(0x90FF), 1020u, false },
        { "Thumb LDR SP-relative offset zero", UINT16_C(0x9800), 0u, true },
        { "Thumb LDR SP-relative offset one scales by four", UINT16_C(0x9801), 4u, true },
        { "Thumb LDR SP-relative maximum offset scales by four", UINT16_C(0x98FF), 1020u, true }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        const uint32_t stack_offset = UINT32_C(0x400);
        const uint32_t data_offset = stack_offset + cases[index].offset;
        bool valid = prepare_thumb_transfer(
            &machine, cases[index].opcode, UINT32_C(0x08000000), image);

        if (valid) {
            machine.cpu.r0_7[0] = UINT32_C(0xA1B2C3D4);
            machine.cpu.usr_r8_14[5] = UINT32_C(0x03000000) + stack_offset;
            machine.iwram[data_offset - 1u] = UINT8_C(0xA7);
            write_word(machine.iwram, data_offset, UINT32_C(0x89ABCDEF));
            machine.iwram[data_offset + 4u] = UINT8_C(0x9C);
            valid = run_units(&machine, 4u,
                              1u, &result) &&
                    result.instructions == 1u &&
                    result.cycles == 4u &&
                    machine.cpu.usr_r8_14[5] ==
                        UINT32_C(0x03000000) + stack_offset;
            if (cases[index].load) {
                valid = valid && machine.cpu.r0_7[0] == UINT32_C(0x89ABCDEF);
            } else {
                valid = valid &&
                        read_test_word(machine.iwram, data_offset) ==
                            UINT32_C(0xA1B2C3D4) &&
                        machine.iwram[data_offset - 1u] == UINT8_C(0xA7) &&
                        machine.iwram[data_offset + 4u] == UINT8_C(0x9C);
            }
        }
        test_case(valid, cases[index].name);
        if (machine.initialized) {
            gbl_machine_dispose(&machine);
        }
    }
}

static void test_thumb_sp_alignment_and_banks(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool valid = prepare_thumb_transfer(
        &machine, UINT16_C(0x9800), UINT32_C(0x08000000), image);

    if (valid) {
        machine.cpu.usr_r8_14[5] = UINT32_C(0x03000201);
        machine.iwram[0x200u] = UINT8_C(0x11);
        machine.iwram[0x201u] = UINT8_C(0x22);
        machine.iwram[0x202u] = UINT8_C(0x33);
        machine.iwram[0x203u] = UINT8_C(0x44);
        valid = run_units(&machine, 4u, 1u, &result) &&
                machine.cpu.r0_7[0] == UINT32_C(0x11443322);
    }
    test_case(valid, "Thumb SP-relative odd word LDR uses the shared rotation policy");
    if (machine.initialized) {
        gbl_machine_dispose(&machine);
    }

    memset(&machine, 0, sizeof(machine));
    valid = prepare_thumb_transfer(
        &machine, UINT16_C(0x9000), UINT32_C(0x08000000), image);
    if (valid) {
        machine.cpu.usr_r8_14[5] = UINT32_C(0x03000201);
        machine.cpu.r0_7[0] = UINT32_C(0xAABBCCDD);
        valid = run_units(&machine, 4u, 1u, &result) &&
                read_test_word(machine.iwram, 0x200u) ==
                    UINT32_C(0xAABBCCDD);
    }
    test_case(valid, "Thumb SP-relative odd word STR aligns its bus address down");
    if (machine.initialized) {
        gbl_machine_dispose(&machine);
    }

    memset(&machine, 0, sizeof(machine));
    valid = prepare_thumb_transfer(
        &machine, UINT16_C(0x9001), UINT32_C(0x08000000), image);
    if (valid) {
        machine.cpu.cpsr = UINT32_C(0xF0000032);
        machine.cpu.r0_7[0] = UINT32_C(0xCAFEBABE);
        machine.cpu.irq_r13_14[0] = UINT32_C(0x03000500);
        machine.cpu.usr_r8_14[5] = UINT32_C(0x03000600);
        valid = run_units(&machine, 4u, 1u, &result) &&
                read_test_word(machine.iwram, 0x504u) ==
                    UINT32_C(0xCAFEBABE) &&
                machine.cpu.irq_r13_14[0] == UINT32_C(0x03000500) &&
                machine.cpu.usr_r8_14[5] == UINT32_C(0x03000600) &&
                machine.cpu.cpsr == UINT32_C(0xF0000032);
    }
    test_case(valid, "Thumb SP-relative store uses the active IRQ bank");
    if (machine.initialized) {
        gbl_machine_dispose(&machine);
    }
}

static void test_thumb_address_generation(void)
{
    static const struct {
        const char *name;
        uint16_t opcode;
        uint32_t stack_pointer;
        uint32_t expected;
    } cases[] = {
        { "Thumb ADD Rd,PC uses current plus four, word aligned", UINT16_C(0xA000),
          UINT32_C(0x03000600), UINT32_C(0x03000004) },
        { "Thumb ADD Rd,PC immediate one scales by four", UINT16_C(0xA101),
          UINT32_C(0x03000600), UINT32_C(0x03000008) },
        { "Thumb ADD Rd,PC maximum immediate scales by four", UINT16_C(0xA2FF),
          UINT32_C(0x03000600), UINT32_C(0x03000400) },
        { "Thumb ADD Rd,SP uses the current banked SP", UINT16_C(0xA800),
          UINT32_C(0x03000600), UINT32_C(0x03000600) },
        { "Thumb ADD Rd,SP immediate one scales by four", UINT16_C(0xA901),
          UINT32_C(0x03000600), UINT32_C(0x03000604) },
        { "Thumb ADD Rd,SP maximum immediate scales by four", UINT16_C(0xA9FF),
          UINT32_C(0x03000600), UINT32_C(0x030009FC) },
        { "Thumb ADD Rd,SP address arithmetic wraps modulo 2^32", UINT16_C(0xA801),
          UINT32_C(0xFFFFFFFC), UINT32_C(0x00000000) }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        const uint32_t address = UINT32_C(0x03000002);
        const uint32_t flags = UINT32_C(0xF000003F);
        bool valid = prepare_thumb_transfer(&machine, cases[index].opcode,
                                            address, image);

        if (valid) {
            machine.cpu.cpsr = flags;
            machine.cpu.usr_r8_14[5] = cases[index].stack_pointer;
            valid = run_units(&machine, 1u, 1u, &result) &&
                    result.instructions == 1u && result.cycles == 1u &&
                    machine.cpu.r0_7[(cases[index].opcode >> 8u) & 7u] ==
                        cases[index].expected &&
                    machine.cpu.usr_r8_14[5] == cases[index].stack_pointer &&
                    machine.cpu.cpsr == flags &&
                    machine.cpu.execution_address == address + 2u;
        }
        if (!valid && cases[index].opcode == UINT16_C(0xA801) &&
            machine.initialized) {
            printf("# observed opcode=%04X reason=%u stopped=%u rd=%08X\n",
                   (unsigned int)cases[index].opcode,
                   (unsigned int)result.reason,
                   machine.cpu.stopped ? 1u : 0u,
                   (unsigned int)machine.cpu.r0_7[0]);
        }
        test_case(valid, cases[index].name);
        if (machine.initialized) {
            gbl_machine_dispose(&machine);
        }
    }
}

static void test_thumb_sp_adjust(void)
{
    static const struct {
        const char *name;
        uint16_t opcode;
        uint32_t initial;
        uint32_t expected;
        bool irq_bank;
    } cases[] = {
        { "Thumb ADD SP zero preserves its value", UINT16_C(0xB000), UINT32_C(0x03000700), UINT32_C(0x03000700), false },
        { "Thumb ADD SP immediate one scales by four", UINT16_C(0xB001), UINT32_C(0x03000700), UINT32_C(0x03000704), false },
        { "Thumb ADD SP maximum immediate scales by four", UINT16_C(0xB07F), UINT32_C(0x03000700), UINT32_C(0x030008FC), false },
        { "Thumb SUB SP zero preserves its value", UINT16_C(0xB080), UINT32_C(0x03000700), UINT32_C(0x03000700), false },
        { "Thumb SUB SP immediate one scales by four", UINT16_C(0xB081), UINT32_C(0x03000700), UINT32_C(0x030006FC), false },
        { "Thumb SUB SP maximum immediate scales by four", UINT16_C(0xB0FF), UINT32_C(0x03000700), UINT32_C(0x03000504), false },
        { "Thumb ADD SP wraps modulo 2^32", UINT16_C(0xB001), UINT32_C(0xFFFFFFFC), UINT32_C(0x00000000), false },
        { "Thumb SUB SP wraps modulo 2^32", UINT16_C(0xB081), UINT32_C(0x00000000), UINT32_C(0xFFFFFFFC), false },
        { "Thumb ADD SP updates the active IRQ bank only", UINT16_C(0xB001), UINT32_C(0x03000900), UINT32_C(0x03000904), true }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        const uint32_t flags = UINT32_C(0xF0000000) |
            (cases[index].irq_bank ? TEST_CPSR_IRQ : TEST_CPSR_SYSTEM) |
            TEST_CPSR_T;
        bool valid = prepare_thumb_transfer(
            &machine, cases[index].opcode, UINT32_C(0x08000000), image);

        if (valid) {
            machine.cpu.cpsr = flags;
            machine.cpu.usr_r8_14[5] = cases[index].irq_bank
                ? UINT32_C(0x03000A00) : cases[index].initial;
            machine.cpu.irq_r13_14[0] = cases[index].irq_bank
                ? cases[index].initial : UINT32_C(0x55000000);
            valid = run_units(&machine, 3u, 1u, &result) &&
                    result.instructions == 1u && result.cycles == 3u &&
                    machine.cpu.cpsr == flags &&
                    (cases[index].irq_bank
                        ? machine.cpu.irq_r13_14[0] == cases[index].expected &&
                          machine.cpu.usr_r8_14[5] == UINT32_C(0x03000A00)
                        : machine.cpu.usr_r8_14[5] == cases[index].expected &&
                          machine.cpu.irq_r13_14[0] == UINT32_C(0x55000000));
        }
        test_case(valid, cases[index].name);
        if (machine.initialized) {
            gbl_machine_dispose(&machine);
        }
    }
}

static void test_thumb_stack_maximum_roundtrip(void)
{
    static const uint16_t opcodes[] = {
        UINT16_C(0xB5FF), UINT16_C(0xBDFF), UINT16_C(0x46C0)
    };
    const uint32_t flags = UINT32_C(0xF000003F);
    const uint32_t initial_sp = UINT32_C(0x03000240);
    const uint32_t stack_start = initial_sp - UINT32_C(36);
    const uint32_t target = UINT32_C(0x03000008);
    uint32_t saved[8];
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_trace_record push_records[12];
    gbl_trace_record pop_records[13];
    gbl_trace_buffer push_trace = {
        push_records, 11u, 0u, UINT64_C(100)
    };
    gbl_trace_buffer pop_trace = {
        pop_records, 12u, 0u, UINT64_C(200)
    };
    gbl_run_options options = {
        .cycle_budget = UINT64_C(14),
        .unit_limit = UINT64_C(1),
        .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
        .trace_buffer = &push_trace
    };
    gbl_run_result result = { 0 };
    bool loaded = prepare_thumb_stream(
        &machine, image, UINT32_C(0x08000000), flags, opcodes,
        sizeof(opcodes) / sizeof(opcodes[0]));
    bool pushed = false;
    bool popped = false;
    bool target_executed = false;
    size_t index;

    memset(push_records, 0xA5, sizeof(push_records));
    memset(pop_records, 0x5A, sizeof(pop_records));
    if (loaded) {
        machine.cpu.usr_r8_14[5] = initial_sp;
        for (index = 0u; index < 8u; ++index) {
            saved[index] = UINT32_C(0xA1000000) +
                           (uint32_t)index * UINT32_C(0x01010101);
            machine.cpu.r0_7[index] = saved[index];
        }
        machine.cpu.usr_r8_14[6] = target | UINT32_C(1);
        write_word(machine.iwram, stack_start - UINT32_C(0x03000000) - 4u,
                   UINT32_C(0xD00DF00D));
        write_word(machine.iwram, initial_sp - UINT32_C(0x03000000),
                   UINT32_C(0xFACEB00C));
        write_halfword(machine.iwram, target - UINT32_C(0x03000000),
                       UINT16_C(0x2735));
        write_halfword(machine.iwram, target - UINT32_C(0x03000000) + 2u,
                       UINT16_C(0x46C0));
        pushed = gbl_cpu_run(&machine, &options, &result) ==
                     GBL_RUN_STATUS_OK &&
                 result.termination == GBL_RUN_PROGRESS &&
                 result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                 result.instructions == 1u && result.cycles == 14u &&
                 machine.cpu.usr_r8_14[5] == stack_start &&
                 push_trace.count == 11u &&
                 push_trace.next_sequence == UINT64_C(111);
        for (index = 0u; pushed && index < 8u; ++index) {
            const size_t address_offset =
                (size_t)(stack_start - UINT32_C(0x03000000)) + index * 4u;
            const gbl_trace_record *record = &push_records[index + 1u];

            pushed = read_test_word(machine.iwram, address_offset) ==
                         saved[index] &&
                     record->category == GBL_TRACE_BUS &&
                     record->address == stack_start +
                                            (uint32_t)index * UINT32_C(4) &&
                     record->width == 4u &&
                     record->access_class ==
                         (index == 0u ? GBL_BUS_CLASS_NONSEQUENTIAL
                                      : GBL_BUS_CLASS_SEQUENTIAL);
        }
        if (pushed) {
            const size_t lr_offset =
                (size_t)(stack_start - UINT32_C(0x03000000)) + 32u;

            pushed = read_test_word(machine.iwram, lr_offset) ==
                         (target | UINT32_C(1)) &&
                     push_records[9].address == stack_start + UINT32_C(32) &&
                     machine.cpu.usr_r8_14[6] == (target | UINT32_C(1)) &&
                     read_test_word(machine.iwram,
                                    stack_start - UINT32_C(0x03000000) - 4u) ==
                         UINT32_C(0xD00DF00D) &&
                     read_test_word(machine.iwram,
                                    initial_sp - UINT32_C(0x03000000)) ==
                         UINT32_C(0xFACEB00C);
        }
        if (!pushed) {
            printf("# PUSH opcode=%04X reason=%u stopped=%u sp=%08X records=%zu cycles=%llu\n",
                   (unsigned int)opcodes[0], (unsigned int)result.reason,
                   machine.cpu.stopped ? 1u : 0u,
                   (unsigned int)machine.cpu.usr_r8_14[5], push_trace.count,
                   (unsigned long long)result.cycles);
        }
    }
    if (loaded) {
        test_case(pushed,
                  "Thumb PUSH stores the maximum list in ascending addresses and writes back SP");
    } else {
        test_case(false,
                  "Thumb PUSH stores the maximum list in ascending addresses and writes back SP");
    }

    if (loaded && pushed) {
        for (index = 0u; index < 8u; ++index) {
            machine.cpu.r0_7[index] = UINT32_C(0xDEAD0000) +
                                      (uint32_t)index;
        }
        options.cycle_budget = UINT64_C(13);
        options.trace_buffer = &pop_trace;
        result = (gbl_run_result){ 0 };
        popped = gbl_cpu_run(&machine, &options, &result) ==
                     GBL_RUN_STATUS_OK &&
                 result.termination == GBL_RUN_PROGRESS &&
                 result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                 result.instructions == 1u && result.cycles == 13u &&
                 machine.cpu.usr_r8_14[5] == initial_sp &&
                 pop_trace.count == 12u &&
                 pop_trace.next_sequence == UINT64_C(212);
        for (index = 0u; popped && index < 8u; ++index) {
            const gbl_trace_record *record = &pop_records[index + 1u];

            popped = machine.cpu.r0_7[index] == saved[index] &&
                     record->category == GBL_TRACE_BUS &&
                     record->address == stack_start +
                                            (uint32_t)index * UINT32_C(4) &&
                     record->value == saved[index] && record->width == 4u &&
                     record->access_class ==
                         (index == 0u ? GBL_BUS_CLASS_NONSEQUENTIAL
                                      : GBL_BUS_CLASS_SEQUENTIAL);
        }
        if (popped) {
            popped = machine.cpu.usr_r8_14[6] == (target | UINT32_C(1)) &&
                     machine.cpu.cpsr == flags &&
                     machine.cpu.execution_address == target &&
                     machine.cpu.pipeline[0].address == target &&
                     machine.cpu.pipeline[0].opcode == UINT32_C(0x2735) &&
                     machine.cpu.pipeline[1].address == target + 2u &&
                     machine.cpu.pipeline[1].opcode == UINT32_C(0x46C0) &&
                     pop_records[9].address == stack_start + UINT32_C(32) &&
                     pop_records[9].value == (target | UINT32_C(1)) &&
                     pop_records[10].address == target &&
                     pop_records[10].value == UINT32_C(0x2735) &&
                     pop_records[10].access_class ==
                         GBL_BUS_CLASS_NONSEQUENTIAL &&
                     pop_records[11].address == target + 2u &&
                     pop_records[11].value == UINT32_C(0x46C0) &&
                     pop_records[11].access_class ==
                         GBL_BUS_CLASS_SEQUENTIAL;
        }
    }
    test_case(popped,
              "Thumb POP restores all low registers and SP, clears PC bit zero, and keeps Thumb state");

    if (loaded && popped) {
        result = (gbl_run_result){ 0 };
        target_executed = run_units(&machine, 1u, 1u, &result) &&
                          result.instructions == 1u && result.cycles == 1u &&
                          machine.cpu.r0_7[7] == UINT32_C(0x35) &&
                          machine.cpu.cpsr == UINT32_C(0x3000003F) &&
                          machine.cpu.execution_address == target + 2u;
    }
    test_case(target_executed,
              "Thumb POP PC target executes its actual next instruction on the next call");

    if (machine.initialized) {
        gbl_machine_dispose(&machine);
    }
}

static void test_thumb_stack_banked_lr(void)
{
    static const uint16_t opcodes[] = { UINT16_C(0xB500), UINT16_C(0xBD00) };
    const uint32_t flags = UINT32_C(0xF00000B2);
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool loaded = prepare_thumb_stream(
        &machine, image, UINT32_C(0x08000000), flags, opcodes,
        sizeof(opcodes) / sizeof(opcodes[0]));
    bool pushed = false;
    bool popped = false;

    if (loaded) {
        machine.cpu.irq_r13_14[0] = UINT32_C(0x03000500);
        machine.cpu.irq_r13_14[1] = UINT32_C(0x03000019);
        machine.cpu.usr_r8_14[5] = UINT32_C(0x03000600);
        machine.cpu.usr_r8_14[6] = UINT32_C(0x11223344);
        pushed = run_units(&machine, 6u, 1u, &result) &&
                 result.instructions == 1u && result.cycles == 6u &&
                 machine.cpu.irq_r13_14[0] == UINT32_C(0x030004FC) &&
                 machine.cpu.irq_r13_14[1] == UINT32_C(0x03000019) &&
                 machine.cpu.usr_r8_14[5] == UINT32_C(0x03000600) &&
                 machine.cpu.usr_r8_14[6] == UINT32_C(0x11223344) &&
                 read_test_word(machine.iwram, 0x4FCu) ==
                     UINT32_C(0x03000019);
    }
    test_case(pushed,
              "Thumb PUSH LR reads the active IRQ LR and banked SP");

    if (loaded && pushed) {
        popped = run_units(&machine, 5u, 1u, &result) &&
                 result.instructions == 1u && result.cycles == 5u &&
                 machine.cpu.irq_r13_14[0] == UINT32_C(0x03000500) &&
                 machine.cpu.irq_r13_14[1] == UINT32_C(0x03000019) &&
                 machine.cpu.usr_r8_14[5] == UINT32_C(0x03000600) &&
                 machine.cpu.usr_r8_14[6] == UINT32_C(0x11223344) &&
                 machine.cpu.cpsr == flags &&
                 machine.cpu.execution_address == UINT32_C(0x03000018);
    }
    test_case(popped,
              "Thumb POP PC updates IRQ SP, ignores address bit zero and leaves User bank intact");
    if (machine.initialized) {
        gbl_machine_dispose(&machine);
    }
}

static void test_thumb_stack_low_register_lists(void)
{
    static const uint16_t opcodes[] = {
        UINT16_C(0xB424), UINT16_C(0xBC24)
    };
    const uint32_t flags = UINT32_C(0xA000003F);
    const uint32_t initial_sp = UINT32_C(0x03000200);
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool loaded = prepare_thumb_stream(
        &machine, image, UINT32_C(0x08000000), flags, opcodes,
        sizeof(opcodes) / sizeof(opcodes[0]));
    bool pushed = false;
    bool popped = false;

    if (loaded) {
        machine.cpu.r0_7[2] = UINT32_C(0x22334455);
        machine.cpu.r0_7[5] = UINT32_C(0x55667788);
        machine.cpu.usr_r8_14[5] = initial_sp;
        write_word(machine.iwram, 0x1F4u, UINT32_C(0xA55AA55A));
        write_word(machine.iwram, 0x200u, UINT32_C(0x5AA55AA5));
        pushed = run_units(&machine, 7u, 1u, &result) &&
                 result.instructions == 1u && result.cycles == 7u &&
                 machine.cpu.usr_r8_14[5] == UINT32_C(0x030001F8) &&
                 read_test_word(machine.iwram, 0x1F8u) ==
                     UINT32_C(0x22334455) &&
                 read_test_word(machine.iwram, 0x1FCu) ==
                     UINT32_C(0x55667788) &&
                 read_test_word(machine.iwram, 0x1F4u) ==
                     UINT32_C(0xA55AA55A) &&
                 read_test_word(machine.iwram, 0x200u) ==
                     UINT32_C(0x5AA55AA5) && machine.cpu.cpsr == flags;
    }
    test_case(pushed,
              "Thumb PUSH low-register list stores in ascending order without LR");

    if (loaded && pushed) {
        machine.cpu.r0_7[2] = 0u;
        machine.cpu.r0_7[5] = 0u;
        popped = run_units(&machine, 6u, 1u, &result) &&
                 result.instructions == 1u && result.cycles == 6u &&
                 machine.cpu.r0_7[2] == UINT32_C(0x22334455) &&
                 machine.cpu.r0_7[5] == UINT32_C(0x55667788) &&
                 machine.cpu.usr_r8_14[5] == initial_sp &&
                 machine.cpu.cpsr == flags &&
                 machine.cpu.execution_address == UINT32_C(0x08000004);
    }
    test_case(popped,
              "Thumb POP low-register list restores data and SP without PC refill");
    if (machine.initialized) {
        gbl_machine_dispose(&machine);
    }
}

static bool thumb_stack_empty_refusal_case(uint16_t opcode)
{
    uint8_t image[TEST_IMAGE_SIZE];
    const uint16_t opcodes[] = { opcode };
    gbl_machine machine = { 0 };
    gbl_machine before;
    gbl_machine expected;
    gbl_trace_record records[8];
    gbl_trace_record records_before[8];
    gbl_trace_buffer trace = { records, 8u, 1u, UINT64_C(550) };
    gbl_run_options options = {
        .cycle_budget = UINT64_C(32),
        .unit_limit = UINT64_C(1),
        .category_mask = GBL_TRACE_CATEGORY_MASK,
        .trace_buffer = &trace
    };
    gbl_run_result result = { 0 };
    bool loaded = prepare_thumb_stream(
        &machine, image, UINT32_C(0x08000000),
        TEST_CPSR_SYSTEM | TEST_CPSR_T, opcodes, 1u);
    bool passed = false;

    memset(records, 0xA5, sizeof(records));
    memcpy(records_before, records, sizeof(records));
    if (loaded) {
        machine.cpu.usr_r8_14[5] = UINT32_C(0x03000400);
        machine.cpu.r0_7[0] = UINT32_C(0xAABBCCDD);
        write_word(machine.iwram, 0x400u, UINT32_C(0x12345678));
        before = machine;
        expected = before;
        expected.cpu.stopped = true;
        expected.cpu.stop_reason = GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION;
        passed = gbl_cpu_run(&machine, &options, &result) ==
                     GBL_RUN_STATUS_OK &&
                 result.termination == GBL_RUN_STOPPED &&
                 result.reason == GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION &&
                 result.instructions == 0u && result.cycles == 0u &&
                 gbl_test_canonical_equal(&expected, &machine) &&
                 gbl_test_same_instance_identity_equal(&before, &machine) &&
                 trace.records == records && trace.capacity == 8u &&
                 trace.count == 1u &&
                 trace.next_sequence == UINT64_C(550) &&
                 gbl_test_trace_equal(records, records_before,
                                 sizeof(records) / sizeof(records[0]));
    }
    if (machine.initialized) {
        gbl_machine_dispose(&machine);
    }
    return loaded && passed;
}

static void test_thumb_stack_empty_lists(void)
{
    test_case(thumb_stack_empty_refusal_case(UINT16_C(0xB400)),
              "empty Thumb PUSH list follows the source-defined UNPREDICTABLE stop policy");
    test_case(thumb_stack_empty_refusal_case(UINT16_C(0xBC00)),
              "empty Thumb POP list follows the source-defined UNPREDICTABLE stop policy");
}

static bool thumb_stack_maximum_refusal_case(
    uint64_t cycle_budget, size_t trace_capacity, uint64_t next_sequence,
    uint64_t master_cycles, uint64_t retired_instructions,
    gbl_run_reason expected_reason)
{
    static const uint16_t opcodes[] = { UINT16_C(0xBDFF) };
    const uint32_t base = UINT32_C(0x03001000);
    const uint32_t target = UINT32_C(0x03000008);
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine *before;
    gbl_trace_record records[13];
    gbl_trace_record records_before[13];
    gbl_trace_buffer trace;
    gbl_run_options options;
    gbl_run_result result = { 0 };
    const gbl_run_termination expected_termination =
        expected_reason == GBL_RUN_REASON_CYCLE_BUDGET
            ? GBL_RUN_TIMEOUT
            : (expected_reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL
                   ? GBL_RUN_TRACE_OUTPUT_FULL
                   : GBL_RUN_STOPPED);
    bool loaded = prepare_thumb_stream(
        &machine, image, UINT32_C(0x08000000),
        TEST_CPSR_SYSTEM | TEST_CPSR_T, opcodes, 1u);
    bool passed = false;
    size_t index;

    memset(records, 0xA5, sizeof(records));
    memcpy(records_before, records, sizeof(records));
    if (!loaded) {
        return false;
    }
    machine.cpu.usr_r8_14[5] = base;
    machine_set_synthetic_cpu_clock(&machine, master_cycles);
    machine.cpu.retired_instructions = retired_instructions;
    for (index = 0u; index < 8u; ++index) {
        write_word(machine.iwram, (size_t)(base - UINT32_C(0x03000000)) +
                                      index * 4u,
                   UINT32_C(0x91000000) + (uint32_t)index);
    }
    write_word(machine.iwram,
               (size_t)(base - UINT32_C(0x03000000)) + 32u,
               target | UINT32_C(1));
    write_halfword(machine.iwram, target - UINT32_C(0x03000000),
                   UINT16_C(0x2735));
    write_halfword(machine.iwram, target - UINT32_C(0x03000000) + 2u,
                   UINT16_C(0x46C0));
    machine.open_bus = UINT32_C(0xD00DF00D);
    trace = (gbl_trace_buffer){ records, trace_capacity, 1u, next_sequence };
    before = malloc(sizeof(*before));
    if (before == NULL) {
        gbl_machine_dispose(&machine);
        return false;
    }
    *before = machine;
    options = (gbl_run_options){
        .cycle_budget = cycle_budget,
        .unit_limit = UINT64_C(1),
        .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
        .trace_buffer = &trace
    };
    passed = gbl_cpu_run(&machine, &options, &result) ==
                 GBL_RUN_STATUS_OK &&
             result.termination == expected_termination &&
             result.reason == expected_reason && result.cycles == 0u &&
             result.instructions == 0u && trace.records == records &&
             trace.capacity == trace_capacity && trace.count == 1u &&
             trace.next_sequence == next_sequence &&
             gbl_test_trace_equal(records, records_before,
                                 sizeof(records) / sizeof(records[0])) &&
             gbl_test_canonical_equal(before, &machine) &&
             gbl_test_same_instance_identity_equal(before, &machine);
    free(before);
    gbl_machine_dispose(&machine);
    return passed;
}

static bool thumb_stack_maximum_exact_boundary(void)
{
    static const uint16_t opcodes[] = { UINT16_C(0xBDFF) };
    const uint32_t base = UINT32_C(0x03001000);
    const uint32_t target = UINT32_C(0x03000008);
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_trace_record records[13];
    gbl_trace_record marker;
    gbl_trace_buffer trace;
    gbl_run_options options;
    gbl_run_result result = { 0 };
    bool loaded = prepare_thumb_stream(
        &machine, image, UINT32_C(0x08000000),
        TEST_CPSR_SYSTEM | TEST_CPSR_T, opcodes, 1u);
    bool passed = false;
    size_t index;
    const uint64_t sequence_start = UINT64_MAX - UINT64_C(12);

    memset(records, 0xA5, sizeof(records));
    marker = records[0];
    if (loaded) {
        machine.cpu.usr_r8_14[5] = base;
        machine_set_synthetic_cpu_clock(
            &machine, UINT64_MAX - UINT64_C(13));
        machine.cpu.retired_instructions = UINT64_MAX - UINT64_C(1);
        for (index = 0u; index < 8u; ++index) {
            write_word(machine.iwram,
                       (size_t)(base - UINT32_C(0x03000000)) + index * 4u,
                       UINT32_C(0x91000000) + (uint32_t)index);
        }
        write_word(machine.iwram,
                   (size_t)(base - UINT32_C(0x03000000)) + 32u,
                   target | UINT32_C(1));
        write_halfword(machine.iwram, target - UINT32_C(0x03000000),
                       UINT16_C(0x2735));
        write_halfword(machine.iwram, target - UINT32_C(0x03000000) + 2u,
                       UINT16_C(0x46C0));
        trace = (gbl_trace_buffer){
            records, 13u, 1u, sequence_start
        };
        options = (gbl_run_options){
            .cycle_budget = UINT64_C(13),
            .unit_limit = UINT64_C(1),
            .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
            .trace_buffer = &trace
        };
        passed = gbl_cpu_run(&machine, &options, &result) ==
                     GBL_RUN_STATUS_OK &&
                 result.termination == GBL_RUN_PROGRESS &&
                 result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                 result.instructions == 1u && result.cycles == UINT64_C(13) &&
                 machine.master_cycles == UINT64_MAX &&
                 machine.cpu.retired_instructions == UINT64_MAX &&
                 machine.cpu.usr_r8_14[5] == base + UINT32_C(36) &&
                 machine.cpu.execution_address == target &&
                 trace.count == 13u && trace.capacity == 13u &&
                 trace.next_sequence == UINT64_MAX &&
                 records[0].sequence == marker.sequence &&
                 records[1].sequence == sequence_start &&
                 records[12].sequence == UINT64_MAX - UINT64_C(1);
        for (index = 0u; passed && index < 8u; ++index) {
            passed = machine.cpu.r0_7[index] ==
                     UINT32_C(0x91000000) + (uint32_t)index;
        }
        passed = passed && machine.cpu.cpsr ==
                               (TEST_CPSR_SYSTEM | TEST_CPSR_T) &&
                 records[10].address == base + UINT32_C(32) &&
                 records[10].value == (target | UINT32_C(1)) &&
                 records[11].address == target &&
                 records[12].address == target + 2u;
        gbl_machine_dispose(&machine);
    }
    return loaded && passed;
}

static void test_thumb_stack_preflight(void)
{
    test_case(thumb_stack_maximum_refusal_case(
                  12u, 13u, UINT64_C(700), UINT64_C(51), UINT64_C(61),
                  GBL_RUN_REASON_CYCLE_BUDGET),
              "one-short Thumb POP cycle budget refuses all nine reads and PC refill");
    test_case(thumb_stack_maximum_refusal_case(
                  13u, 12u, UINT64_C(700), UINT64_C(53), UINT64_C(63),
                  GBL_RUN_REASON_TRACE_OUTPUT_FULL),
              "one-short Thumb POP trace capacity preserves all state and caller records");
    test_case(thumb_stack_maximum_refusal_case(
                  13u, 13u, UINT64_MAX - UINT64_C(11), UINT64_C(55),
                  UINT64_C(65), GBL_RUN_REASON_TRACE_OUTPUT_FULL),
              "Thumb POP trace sequence overflow refuses before the first bus read");
    test_case(thumb_stack_maximum_refusal_case(
                  13u, 13u, UINT64_C(700), UINT64_MAX - UINT64_C(12),
                  UINT64_C(67), GBL_RUN_REASON_COUNTER_OVERFLOW),
              "Thumb POP master-cycle overflow refuses before effects");
    test_case(thumb_stack_maximum_refusal_case(
                  13u, 13u, UINT64_C(700), UINT64_C(59), UINT64_MAX,
                  GBL_RUN_REASON_COUNTER_OVERFLOW),
              "Thumb POP retired-instruction overflow refuses before effects");
    test_case(thumb_stack_maximum_exact_boundary(),
              "maximum Thumb POP fits exact cycle trace sequence and counter limits");
}

static void test_thumb_multiple_store_base_first(void)
{
    static const uint16_t opcodes[] = { UINT16_C(0xC005) };
    const uint32_t base = UINT32_C(0x03002000);
    const uint32_t source_r2 = UINT32_C(0xA2B3C4D5);
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_trace_record records[4];
    gbl_trace_buffer trace = { records, 4u, 0u, UINT64_C(400) };
    gbl_run_options options = {
        .cycle_budget = UINT64_C(8),
        .unit_limit = UINT64_C(1),
        .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
        .trace_buffer = &trace
    };
    gbl_run_result result = { 0 };
    bool loaded = prepare_thumb_stream(
        &machine, image, UINT32_C(0x08000000),
        TEST_CPSR_SYSTEM | TEST_CPSR_T, opcodes, 1u);
    bool passed = false;

    memset(records, 0xA5, sizeof(records));
    if (loaded) {
        machine.cpu.r0_7[0] = base;
        machine.cpu.r0_7[2] = source_r2;
        write_word(machine.iwram, 0x1FFCu, UINT32_C(0xA55A6996));
        write_word(machine.iwram, 0x2000u, UINT32_C(0x11111111));
        write_word(machine.iwram, 0x2004u, UINT32_C(0x22222222));
        write_word(machine.iwram, 0x2008u, UINT32_C(0x5AA59669));
        passed = gbl_cpu_run(&machine, &options, &result) ==
                     GBL_RUN_STATUS_OK &&
                 result.termination == GBL_RUN_PROGRESS &&
                 result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                 result.instructions == 1u && result.cycles == 7u &&
                 machine.cpu.r0_7[0] == base + UINT32_C(8) &&
                 read_test_word(machine.iwram, 0x2000u) == base &&
                 read_test_word(machine.iwram, 0x2004u) == source_r2 &&
                 read_test_word(machine.iwram, 0x1FFCu) ==
                     UINT32_C(0xA55A6996) &&
                 read_test_word(machine.iwram, 0x2008u) ==
                     UINT32_C(0x5AA59669) &&
                 trace.count == 4u && trace.next_sequence == UINT64_C(404) &&
                 records[1].address == base && records[1].width == 4u &&
                 records[1].access_class == GBL_BUS_CLASS_NONSEQUENTIAL &&
                 records[2].address == base + UINT32_C(4) &&
                 records[2].width == 4u &&
                 records[2].access_class == GBL_BUS_CLASS_SEQUENTIAL &&
                 records[3].category == GBL_TRACE_BUS &&
                 records[3].address == UINT32_C(0x08000004);
    }
    test_case(passed,
              "Thumb STMIA base-first stores the original base then ascending source registers");
    if (machine.initialized) {
        gbl_machine_dispose(&machine);
    }
}

static void test_thumb_multiple_store_base_absent(void)
{
    static const uint16_t opcodes[] = { UINT16_C(0xC605) };
    const uint32_t base = UINT32_C(0x03002100);
    const uint32_t source_r0 = UINT32_C(0xA0A1A2A3);
    const uint32_t source_r2 = UINT32_C(0xB0B1B2B3);
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool loaded = prepare_thumb_stream(
        &machine, image, UINT32_C(0x08000000),
        TEST_CPSR_SYSTEM | TEST_CPSR_T, opcodes, 1u);
    bool passed = false;

    if (loaded) {
        machine.cpu.r0_7[0] = source_r0;
        machine.cpu.r0_7[2] = source_r2;
        machine.cpu.r0_7[6] = base;
        write_word(machine.iwram, 0x20FCu, UINT32_C(0x13579BDF));
        write_word(machine.iwram, 0x2100u, UINT32_C(0x01010101));
        write_word(machine.iwram, 0x2104u, UINT32_C(0x02020202));
        write_word(machine.iwram, 0x2108u, UINT32_C(0x2468ACE0));
        passed = run_units(&machine, 8u, 1u, &result) &&
                 result.instructions == 1u && result.cycles == 7u &&
                 machine.cpu.r0_7[6] == base + UINT32_C(8) &&
                 read_test_word(machine.iwram, 0x2100u) == source_r0 &&
                 read_test_word(machine.iwram, 0x2104u) == source_r2 &&
                 read_test_word(machine.iwram, 0x20FCu) ==
                     UINT32_C(0x13579BDF) &&
                 read_test_word(machine.iwram, 0x2108u) ==
                     UINT32_C(0x2468ACE0);
    }
    test_case(passed,
              "Thumb STMIA base-absent stores listed registers and increments its separate base");
    if (machine.initialized) {
        gbl_machine_dispose(&machine);
    }
}

static void test_thumb_multiple_load_base_aliases(void)
{
    static const struct {
        const char *name;
        uint16_t opcode;
        uint8_t base_register;
        uint8_t value_count;
        uint32_t base;
        uint32_t addresses[3];
        uint32_t values[3];
    } cases[] = {
        {
            "Thumb LDMIA base-first loads Rn and suppresses writeback",
            UINT16_C(0xC803), 0u, 2u, UINT32_C(0x03003000),
            { UINT32_C(0x03003000), UINT32_C(0x03003004), 0u },
            { UINT32_C(0xD0100000), UINT32_C(0xD0200001), 0u }
        },
        {
            "Thumb LDMIA base-middle loads Rn and suppresses writeback",
            UINT16_C(0xC907), 1u, 3u, UINT32_C(0x03003100),
            { UINT32_C(0x03003100), UINT32_C(0x03003104),
              UINT32_C(0x03003108) },
            { UINT32_C(0xD1100000), UINT32_C(0xD1200001),
              UINT32_C(0xD1300002) }
        },
        {
            "Thumb LDMIA base-last loads Rn and suppresses writeback",
            UINT16_C(0xCA07), 2u, 3u, UINT32_C(0x03003200),
            { UINT32_C(0x03003200), UINT32_C(0x03003204),
              UINT32_C(0x03003208) },
            { UINT32_C(0xD2100000), UINT32_C(0xD2200001),
              UINT32_C(0xD2300002) }
        }
    };
    size_t case_index;

    for (case_index = 0u;
         case_index < sizeof(cases) / sizeof(cases[0]); ++case_index) {
        const uint16_t opcodes[] = { cases[case_index].opcode };
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_trace_record records[6];
        gbl_trace_buffer trace = { records, 6u, 0u, UINT64_C(500) };
        gbl_run_options options = {
            .cycle_budget = UINT64_C(8),
            .unit_limit = UINT64_C(1),
            .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
            .trace_buffer = &trace
        };
        gbl_run_result result = { 0 };
        bool loaded = prepare_thumb_stream(
            &machine, image, UINT32_C(0x08000000),
            TEST_CPSR_SYSTEM | TEST_CPSR_T, opcodes, 1u);
        bool passed = false;
        uint8_t register_index;

        memset(records, 0xA5, sizeof(records));
        if (loaded) {
            for (register_index = 0u; register_index < 8u;
                 ++register_index) {
                machine.cpu.r0_7[register_index] =
                    UINT32_C(0x51000000) + register_index;
            }
            machine.cpu.r0_7[cases[case_index].base_register] =
                cases[case_index].base;
            write_word(machine.iwram,
                       (size_t)(cases[case_index].addresses[0] -
                                UINT32_C(0x03000000)) - 4u,
                       UINT32_C(0xC0FFEE01));
            write_word(machine.iwram,
                       (size_t)(cases[case_index].addresses[0] -
                                UINT32_C(0x03000000)),
                       cases[case_index].values[0]);
            write_word(machine.iwram,
                       (size_t)(cases[case_index].addresses[1] -
                                UINT32_C(0x03000000)),
                       cases[case_index].values[1]);
            if (cases[case_index].value_count == 3u) {
                write_word(machine.iwram,
                           (size_t)(cases[case_index].addresses[2] -
                                    UINT32_C(0x03000000)),
                           cases[case_index].values[2]);
            }
            write_word(machine.iwram,
                       (size_t)(cases[case_index].addresses[
                                    cases[case_index].value_count - 1u] + 4u -
                                UINT32_C(0x03000000)),
                       UINT32_C(0xC0FFEE02));
            passed = gbl_cpu_run(&machine, &options, &result) ==
                         GBL_RUN_STATUS_OK &&
                     result.termination == GBL_RUN_PROGRESS &&
                     result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                     result.instructions == 1u &&
                     result.cycles ==
                         (uint64_t)cases[case_index].value_count + 4u &&
                     trace.count ==
                         (size_t)cases[case_index].value_count + 2u &&
                     trace.next_sequence ==
                         UINT64_C(500) + trace.count &&
                     records[trace.count - 1u].address ==
                         UINT32_C(0x08000004) &&
                     records[trace.count - 1u].access_class ==
                         GBL_BUS_CLASS_SEQUENTIAL &&
                     read_test_word(machine.iwram,
                         (size_t)(cases[case_index].addresses[0] -
                                  UINT32_C(0x03000000)) - 4u) ==
                         UINT32_C(0xC0FFEE01) &&
                     read_test_word(machine.iwram,
                         (size_t)(cases[case_index].addresses[
                                      cases[case_index].value_count - 1u] + 4u -
                                  UINT32_C(0x03000000))) ==
                         UINT32_C(0xC0FFEE02);
            for (register_index = 0u;
                 passed && register_index < cases[case_index].value_count;
                 ++register_index) {
                const gbl_trace_record *record = &records[register_index + 1u];

                passed = machine.cpu.r0_7[register_index] ==
                             cases[case_index].values[register_index] &&
                         record->address ==
                             cases[case_index].addresses[register_index] &&
                         record->value ==
                             cases[case_index].values[register_index] &&
                         record->width == 4u &&
                         record->access_class ==
                             (register_index == 0u
                                  ? GBL_BUS_CLASS_NONSEQUENTIAL
                                  : GBL_BUS_CLASS_SEQUENTIAL);
            }
        }
        test_case(passed, cases[case_index].name);
        if (machine.initialized) {
            gbl_machine_dispose(&machine);
        }
    }
}

static void test_thumb_multiple_load_base_absent(void)
{
    static const uint16_t opcodes[] = { UINT16_C(0xCB05) };
    const uint32_t base = UINT32_C(0x03003300);
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool loaded = prepare_thumb_stream(
        &machine, image, UINT32_C(0x08000000),
        TEST_CPSR_SYSTEM | TEST_CPSR_T, opcodes, 1u);
    bool passed = false;

    if (loaded) {
        machine.cpu.r0_7[3] = base;
        write_word(machine.iwram, 0x3300u, UINT32_C(0xE0100000));
        write_word(machine.iwram, 0x3304u, UINT32_C(0xE0200001));
        passed = run_units(&machine, 8u, 1u, &result) &&
                 result.instructions == 1u && result.cycles == 6u &&
                 machine.cpu.r0_7[0] == UINT32_C(0xE0100000) &&
                 machine.cpu.r0_7[2] == UINT32_C(0xE0200001) &&
                 machine.cpu.r0_7[3] == UINT32_C(0x03003308);
    }
    test_case(passed,
              "Thumb LDMIA writes back when its base is absent from the list");
    if (machine.initialized) {
        gbl_machine_dispose(&machine);
    }
}

static bool thumb_multiple_refusal_case(uint16_t opcode)
{
    const uint16_t opcodes[] = { opcode };
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine before;
    gbl_machine expected;
    gbl_trace_record records[8];
    gbl_trace_record records_before[8];
    gbl_trace_buffer trace = { records, 8u, 1u, UINT64_C(600) };
    gbl_run_options options = {
        .cycle_budget = UINT64_C(32),
        .unit_limit = UINT64_C(1),
        .category_mask = GBL_TRACE_CATEGORY_MASK,
        .trace_buffer = &trace
    };
    gbl_run_result result = { 0 };
    bool loaded = prepare_thumb_stream(
        &machine, image, UINT32_C(0x08000000),
        TEST_CPSR_SYSTEM | TEST_CPSR_T, opcodes, 1u);
    bool passed = false;

    memset(records, 0xA5, sizeof(records));
    memcpy(records_before, records, sizeof(records));
    if (loaded) {
        machine.cpu.r0_7[0] = UINT32_C(0x03004000);
        machine.cpu.r0_7[1] = UINT32_C(0x03004100);
        machine.cpu.r0_7[2] = UINT32_C(0x03004200);
        write_word(machine.iwram, 0x4000u, UINT32_C(0x12345678));
        write_word(machine.iwram, 0x4100u, UINT32_C(0x23456789));
        write_word(machine.iwram, 0x4200u, UINT32_C(0x3456789A));
        before = machine;
        expected = before;
        expected.cpu.stopped = true;
        expected.cpu.stop_reason = GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION;
        passed = gbl_cpu_run(&machine, &options, &result) ==
                     GBL_RUN_STATUS_OK &&
                 result.termination == GBL_RUN_STOPPED &&
                 result.reason == GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION &&
                 result.instructions == 0u && result.cycles == 0u &&
                 gbl_test_canonical_equal(&expected, &machine) &&
                 gbl_test_same_instance_identity_equal(&before, &machine) &&
                 trace.records == records && trace.capacity == 8u &&
                 trace.count == 1u &&
                 trace.next_sequence == UINT64_C(600) &&
                 gbl_test_trace_equal(records, records_before,
                                 sizeof(records) / sizeof(records[0]));
    }
    if (machine.initialized) {
        gbl_machine_dispose(&machine);
    }
    return loaded && passed;
}

static void test_thumb_multiple_empty_and_unpredictable(void)
{
    test_case(thumb_multiple_refusal_case(UINT16_C(0xC000)),
              "Gamebloke stops the DDI0100I UNPREDICTABLE empty Thumb STMIA list before effects");
    test_case(thumb_multiple_refusal_case(UINT16_C(0xC800)),
              "Gamebloke stops the DDI0100I UNPREDICTABLE empty Thumb LDMIA list before effects");
    test_case(thumb_multiple_refusal_case(UINT16_C(0xC107)),
              "Gamebloke stops Thumb STMIA base-middle when its stored base is DDI0100I UNPREDICTABLE");
    test_case(thumb_multiple_refusal_case(UINT16_C(0xC207)),
              "Gamebloke stops Thumb STMIA base-last when its stored base is DDI0100I UNPREDICTABLE");
}

static bool thumb_multiple_maximum_refusal_case(
    uint64_t cycle_budget, size_t trace_capacity, uint64_t next_sequence,
    uint64_t master_cycles, uint64_t retired_instructions,
    gbl_run_reason expected_reason)
{
    static const uint16_t opcodes[] = { UINT16_C(0xC8FF) };
    const uint32_t base = UINT32_C(0x03001000);
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine *before;
    gbl_trace_record records[11];
    gbl_trace_record records_before[11];
    gbl_trace_buffer trace;
    gbl_run_options options;
    gbl_run_result result = { 0 };
    const gbl_run_termination expected_termination =
        expected_reason == GBL_RUN_REASON_CYCLE_BUDGET
            ? GBL_RUN_TIMEOUT
            : (expected_reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL
                   ? GBL_RUN_TRACE_OUTPUT_FULL
                   : GBL_RUN_STOPPED);
    bool loaded = prepare_thumb_stream(
        &machine, image, UINT32_C(0x08000000),
        TEST_CPSR_SYSTEM | TEST_CPSR_T, opcodes, 1u);
    bool passed = false;
    uint8_t index;

    memset(records, 0xA5, sizeof(records));
    memcpy(records_before, records, sizeof(records));
    if (!loaded) {
        return false;
    }
    machine.cpu.r0_7[0] = base;
    machine_set_synthetic_cpu_clock(&machine, master_cycles);
    machine.cpu.retired_instructions = retired_instructions;
    for (index = 0u; index < 8u; ++index) {
        write_word(machine.iwram,
                   (size_t)(base - UINT32_C(0x03000000)) +
                       (size_t)index * 4u,
                   UINT32_C(0xB0000000) + index);
    }
    machine.open_bus = UINT32_C(0xD00DF00D);
    trace = (gbl_trace_buffer){ records, trace_capacity, 1u, next_sequence };
    before = malloc(sizeof(*before));
    if (before == NULL) {
        gbl_machine_dispose(&machine);
        return false;
    }
    *before = machine;
    options = (gbl_run_options){
        .cycle_budget = cycle_budget,
        .unit_limit = UINT64_C(1),
        .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
        .trace_buffer = &trace
    };
    passed = gbl_cpu_run(&machine, &options, &result) ==
                 GBL_RUN_STATUS_OK &&
             result.termination == expected_termination &&
             result.reason == expected_reason && result.cycles == 0u &&
             result.instructions == 0u && trace.records == records &&
             trace.capacity == trace_capacity && trace.count == 1u &&
             trace.next_sequence == next_sequence &&
             gbl_test_trace_equal(records, records_before,
                                 sizeof(records) / sizeof(records[0])) &&
             gbl_test_canonical_equal(before, &machine) &&
             gbl_test_same_instance_identity_equal(before, &machine);
    free(before);
    gbl_machine_dispose(&machine);
    return passed;
}

static bool thumb_multiple_maximum_exact_boundary(void)
{
    static const uint16_t opcodes[] = { UINT16_C(0xC8FF) };
    const uint32_t base = UINT32_C(0x03001000);
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_trace_record records[11];
    gbl_trace_record marker;
    gbl_trace_buffer trace;
    gbl_run_options options;
    gbl_run_result result = { 0 };
    bool loaded = prepare_thumb_stream(
        &machine, image, UINT32_C(0x08000000),
        TEST_CPSR_SYSTEM | TEST_CPSR_T, opcodes, 1u);
    bool passed = false;
    uint8_t index;
    const uint64_t sequence_start = UINT64_MAX - UINT64_C(10);

    memset(records, 0xA5, sizeof(records));
    marker = records[0];
    if (loaded) {
        machine.cpu.r0_7[0] = base;
        machine_set_synthetic_cpu_clock(
            &machine, UINT64_MAX - UINT64_C(12));
        machine.cpu.retired_instructions = UINT64_MAX - UINT64_C(1);
        for (index = 0u; index < 8u; ++index) {
            write_word(machine.iwram,
                       (size_t)(base - UINT32_C(0x03000000)) +
                           (size_t)index * 4u,
                       UINT32_C(0xB0000000) + index);
        }
        trace = (gbl_trace_buffer){
            records, 11u, 1u, sequence_start
        };
        options = (gbl_run_options){
            .cycle_budget = UINT64_C(12),
            .unit_limit = UINT64_C(1),
            .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
            .trace_buffer = &trace
        };
        passed = gbl_cpu_run(&machine, &options, &result) ==
                     GBL_RUN_STATUS_OK &&
                 result.termination == GBL_RUN_PROGRESS &&
                 result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                 result.instructions == 1u && result.cycles == UINT64_C(12) &&
                 machine.master_cycles == UINT64_MAX &&
                 machine.cpu.retired_instructions == UINT64_MAX &&
                 machine.cpu.r0_7[0] == UINT32_C(0xB0000000) &&
                 machine.cpu.r0_7[7] == UINT32_C(0xB0000007) &&
                 machine.cpu.execution_address == UINT32_C(0x08000002) &&
                 trace.count == 11u && trace.capacity == 11u &&
                 trace.next_sequence == UINT64_MAX &&
                 records[0].sequence == marker.sequence &&
                 records[1].sequence == sequence_start &&
                 records[10].sequence == UINT64_MAX - UINT64_C(1) &&
                 records[2].address == base &&
                 records[9].address == base + UINT32_C(28) &&
                 records[10].address == UINT32_C(0x08000004);
        gbl_machine_dispose(&machine);
    }
    return loaded && passed;
}

static void test_thumb_multiple_preflight(void)
{
    test_case(thumb_multiple_maximum_refusal_case(
                  11u, 11u, UINT64_C(700), UINT64_C(51), UINT64_C(61),
                  GBL_RUN_REASON_CYCLE_BUDGET),
              "one-short Thumb LDMIA cycle budget refuses all eight reads and fetch");
    test_case(thumb_multiple_maximum_refusal_case(
                  12u, 10u, UINT64_C(700), UINT64_C(53), UINT64_C(63),
                  GBL_RUN_REASON_TRACE_OUTPUT_FULL),
              "one-short Thumb LDMIA trace capacity preserves full state and caller records");
    test_case(thumb_multiple_maximum_refusal_case(
                  12u, 11u, UINT64_MAX - UINT64_C(9), UINT64_C(55),
                  UINT64_C(65), GBL_RUN_REASON_TRACE_OUTPUT_FULL),
              "Thumb LDMIA trace sequence overflow refuses before the first read");
    test_case(thumb_multiple_maximum_refusal_case(
                  12u, 11u, UINT64_C(700), UINT64_MAX - UINT64_C(11),
                  UINT64_C(67), GBL_RUN_REASON_COUNTER_OVERFLOW),
              "Thumb LDMIA master-cycle overflow refuses before effects");
    test_case(thumb_multiple_maximum_refusal_case(
                  12u, 11u, UINT64_C(700), UINT64_C(59), UINT64_MAX,
                  GBL_RUN_REASON_COUNTER_OVERFLOW),
              "Thumb LDMIA retirement overflow refuses before effects");
    test_case(thumb_multiple_maximum_exact_boundary(),
              "maximum Thumb LDMIA fits exact cycles trace sequence and counters");
}

static void test_thumb_multiple_wrapped_writeback(void)
{
    static const uint16_t opcodes[] = { UINT16_C(0xCF01) };
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_trace_record records[4];
    gbl_trace_buffer trace = { records, 4u, 0u, UINT64_C(800) };
    gbl_run_options options = {
        .cycle_budget = UINT64_C(5),
        .unit_limit = UINT64_C(1),
        .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
        .trace_buffer = &trace
    };
    gbl_run_result result = { 0 };
    bool loaded = prepare_thumb_stream(
        &machine, image, UINT32_C(0x08000000),
        TEST_CPSR_SYSTEM | TEST_CPSR_T, opcodes, 1u);
    bool passed = false;

    memset(records, 0xA5, sizeof(records));
    if (loaded) {
        machine.cpu.r0_7[7] = UINT32_MAX - UINT32_C(3);
        passed = gbl_cpu_run(&machine, &options, &result) ==
                     GBL_RUN_STATUS_OK &&
                 result.termination == GBL_RUN_PROGRESS &&
                 result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                 result.instructions == 1u && result.cycles == 5u &&
                 machine.cpu.r0_7[7] == 0u && trace.count == 3u &&
                 trace.next_sequence == UINT64_C(803) &&
                 records[1].category == GBL_TRACE_BUS &&
                 records[1].address == UINT32_C(0xFFFFFFFC) &&
                 records[1].width == 4u &&
                 machine.cpu.r0_7[0] == records[1].value &&
                 records[2].address == UINT32_C(0x08000004);
    }
    test_case(passed,
              "Thumb LDMIA reads the high open-bus word once and wraps writeback modulo 2^32");
    if (machine.initialized) {
        gbl_machine_dispose(&machine);
    }
}

static void test_alignment(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    bool ran;

    make_empty_image(image);
    write_word(image, 0x0Cu, UINT32_C(0x76543210));
    write_word(image, 0x08u, UINT32_C(0xDEADBEEF));
    loaded = machine_load(&machine, image);
    machine.iwram[0x10u] = UINT8_C(0x11);
    machine.iwram[0x11u] = UINT8_C(0x22);
    machine.iwram[0x12u] = UINT8_C(0x33);
    machine.iwram[0x13u] = UINT8_C(0x44);
    machine.cpu.r0_7[0] = UINT32_C(0x03000011);
    ran = loaded && run_arm_instruction(&machine, UINT32_C(0xE5902000), 0u,
                                        2u, &result);
    test_case(ran && result.cycles == 7u &&
                  machine.cpu.r0_7[2] == UINT32_C(0x11443322),
              "unaligned ARM word LDR rotates aligned bus data by the address lane");

    machine.cpu.r0_7[0] = UINT32_C(0x03000011);
    machine.cpu.r0_7[1] = UINT32_C(0xAABBCCDD);
    ran = loaded && run_arm_instruction(&machine, UINT32_C(0xE5801000), 0u,
                                        2u, &result);
    test_case(ran && result.cycles == 7u &&
                  machine.iwram[0x10u] == UINT8_C(0xDD) &&
                  machine.iwram[0x11u] == UINT8_C(0xCC) &&
                  machine.iwram[0x12u] == UINT8_C(0xBB) &&
                  machine.iwram[0x13u] == UINT8_C(0xAA),
              "unaligned ARM word STR aligns its data bus request down");

    machine.cpu.r0_7[0] = UINT32_C(0x03000020);
    machine.cpu.r0_7[1] = UINT32_C(0xA5);
    machine.iwram[0x20u] = UINT8_C(0x11);
    machine.iwram[0x21u] = UINT8_C(0x22);
    machine.iwram[0x22u] = UINT8_C(0x33);
    machine.iwram[0x23u] = UINT8_C(0x44);
    ran = loaded && run_arm_instruction(&machine, UINT32_C(0xE5C01003), 0u,
                                        2u, &result);
    test_case(ran && machine.iwram[0x20u] == UINT8_C(0x11) &&
                  machine.iwram[0x21u] == UINT8_C(0x22) &&
                  machine.iwram[0x22u] == UINT8_C(0x33) &&
                  machine.iwram[0x23u] == UINT8_C(0xA5),
              "ARM STRB writes exactly the selected byte through the bus");

    machine.cpu.r0_7[0] = UINT32_C(0x03000020);
    machine.iwram[0x23u] = UINT8_C(0xAB);
    ran = loaded && run_arm_instruction(&machine, UINT32_C(0xE5D02003), 0u,
                                        2u, &result);
    test_case(ran && machine.cpu.r0_7[2] == UINT32_C(0xAB),
              "ARM LDRB zero-extends the requested bus byte");

    ran = loaded && run_arm_instruction(&machine, UINT32_C(0xE59F2004), 0u,
                                        6u, &result);
    test_case(ran && machine.cpu.r0_7[2] == UINT32_C(0x76543210),
              "ARM LDR literal reads PC plus eight through the canonical bus");

    ran = loaded && run_thumb_instruction(&machine, UINT16_C(0x4801), 0u,
                                          9u, &result);
    test_case(ran && result.cycles == 11u &&
                  machine.cpu.r0_7[0] == UINT32_C(0xDEADBEEF),
              "Thumb PC-relative LDR aligns PC plus four before its offset");

    machine.iwram[0x10u] = UINT8_C(0x11);
    machine.iwram[0x11u] = UINT8_C(0x22);
    machine.iwram[0x12u] = UINT8_C(0x33);
    machine.iwram[0x13u] = UINT8_C(0x44);
    {
        static const uint8_t lanes[] = { 1u, 2u, 3u };
        static const uint32_t rotated_values[] = {
            UINT32_C(0x11443322), UINT32_C(0x22114433),
            UINT32_C(0x33221144)
        };
        size_t index;
        bool every_lane_rotated = loaded;

        for (index = 0u; index < sizeof(lanes) / sizeof(lanes[0]); ++index) {
            machine.cpu.r0_7[1] = UINT32_C(0x03000010) + lanes[index];
            every_lane_rotated = every_lane_rotated &&
                run_thumb_instruction(&machine, UINT16_C(0x6808), 0u, 2u,
                                      &result) &&
                machine.cpu.r0_7[0] == rotated_values[index];
        }
        test_case(every_lane_rotated,
                  "Thumb immediate word LDR rotates unaligned reads for lanes one through three");
    }

    machine.cpu.r0_7[1] = UINT32_C(0x0300000D);
    ran = loaded && run_thumb_instruction(&machine, UINT16_C(0x6848), 0u,
                                          2u, &result);
    test_case(ran && machine.cpu.r0_7[0] == UINT32_C(0x11443322),
              "Thumb immediate word LDR rotates the base-plus-offset effective address");

    machine.iwram[0x10u] = 0u;
    machine.iwram[0x11u] = 0u;
    machine.iwram[0x12u] = 0u;
    machine.iwram[0x13u] = 0u;
    machine.cpu.r0_7[0] = UINT32_C(0xAABBCCDD);
    machine.cpu.r0_7[1] = UINT32_C(0x0300000D);
    ran = loaded && run_thumb_instruction(&machine, UINT16_C(0x6048), 0u,
                                          2u, &result);
    test_case(ran && machine.iwram[0x10u] == UINT8_C(0xDD) &&
                  machine.iwram[0x11u] == UINT8_C(0xCC) &&
                  machine.iwram[0x12u] == UINT8_C(0xBB) &&
                  machine.iwram[0x13u] == UINT8_C(0xAA),
              "Thumb immediate word STR keeps store byte lanes unchanged");

    machine.iwram[0x30u] = UINT8_C(0x12);
    machine.iwram[0x31u] = UINT8_C(0x34);
    machine.iwram[0x32u] = UINT8_C(0x56);
    machine.iwram[0x33u] = UINT8_C(0x78);
    machine.cpu.r0_7[1] = UINT32_C(0x03000030);
    ran = loaded && run_thumb_instruction(&machine, UINT16_C(0x6808), 0u,
                                          2u, &result);
    machine.cpu.r0_7[1] = UINT32_C(0x03000030);
    machine.cpu.r0_7[2] = UINT32_C(0xA5);
    ran = ran && run_thumb_instruction(&machine, UINT16_C(0x704A), 0u,
                                       2u, &result);
    machine.cpu.r0_7[0] = UINT32_C(0xAABBCCDD);
    machine.cpu.r0_7[1] = UINT32_C(0x03000040);
    ran = ran && run_thumb_instruction(&machine, UINT16_C(0x6048), 0u,
                                       2u, &result);
    machine.iwram[0x50u] = UINT8_C(0x11);
    machine.iwram[0x51u] = UINT8_C(0xAB);
    machine.cpu.r0_7[1] = UINT32_C(0x03000050);
    ran = ran && run_thumb_instruction(&machine, UINT16_C(0x784A), 0u,
                                       2u, &result);
    test_case(ran && machine.cpu.r0_7[0] == UINT32_C(0xAABBCCDD) &&
                  machine.cpu.r0_7[2] == UINT32_C(0xAB) &&
                  machine.iwram[0x31u] == UINT8_C(0xA5) &&
                  machine.iwram[0x44u] == UINT8_C(0xDD) &&
                  machine.iwram[0x45u] == UINT8_C(0xCC) &&
                  machine.iwram[0x46u] == UINT8_C(0xBB) &&
                  machine.iwram[0x47u] == UINT8_C(0xAA),
              "Thumb immediate word/byte loads and stores use low registers");

    machine.iwram[0x10u] = UINT8_C(0x11);
    machine.iwram[0x11u] = UINT8_C(0x22);
    machine.iwram[0x12u] = UINT8_C(0x33);
    machine.iwram[0x13u] = UINT8_C(0x44);
    machine.cpu.r0_7[0] = UINT32_C(0x03000011);
    machine.cpu.execution_address = UINT32_C(0x08000000);
    machine.cpu.cpsr = TEST_CPSR_SYSTEM;
    machine.cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000000), UINT32_C(0xE5902000), 4u, true
    };
    machine.cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000004), UINT32_C(0xE1A00000), 4u, true
    };
    machine.cpu.next_fetch_sequential = true;
    machine.cpu.stopped = false;
    machine.cpu.stop_reason = GBL_CPU_STOP_NONE;
    {
        const gbl_machine before = machine;
        const gbl_run_options short_options = {
            .cycle_budget = 1u,
            .unit_limit = 1u,
            .category_mask = 0u,
            .trace_buffer = NULL
        };
        const gbl_run_options exact_options = {
            .cycle_budget = 7u,
            .unit_limit = 1u,
            .category_mask = 0u,
            .trace_buffer = NULL
        };
        gbl_run_result short_result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        gbl_run_result exact_result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        const bool one_short = gbl_cpu_run(&machine, &short_options,
                                           &short_result) ==
                                   GBL_RUN_STATUS_OK &&
                               short_result.termination == GBL_RUN_TIMEOUT &&
                               short_result.reason ==
                                   GBL_RUN_REASON_CYCLE_BUDGET &&
                               short_result.cycles == 0u &&
                               gbl_test_canonical_equal(&before, &machine);
        const bool exact = gbl_cpu_run(&machine, &exact_options,
                                       &exact_result) == GBL_RUN_STATUS_OK &&
                           exact_result.termination == GBL_RUN_PROGRESS &&
                           exact_result.cycles == 7u &&
                           machine.cpu.r0_7[2] == UINT32_C(0x11443322);

        test_case(one_short && exact,
                  "transfer preflight refuses one-short and commits exact cost");
    }

    gbl_machine_dispose(&machine);
}

static void make_mailbox_guest(uint8_t image[TEST_IMAGE_SIZE],
                               gbl_mailbox_state state, uint32_t case_id)
{
    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xE59F1038)); /* LDR r1,[pc,#0x38] */
    write_word(image, 0x04u, UINT32_C(0xE59F2038)); /* LDR r2,[pc,#0x38] */
    write_word(image, 0x08u, UINT32_C(0xE5812000)); /* STR r2,[r1,#0] */
    write_word(image, 0x0Cu, UINT32_C(0xE59F2034));
    write_word(image, 0x10u, UINT32_C(0xE5812004));
    write_word(image, 0x14u, UINT32_C(0xE59F2030));
    write_word(image, 0x18u, UINT32_C(0xE5812008));
    write_word(image, 0x1Cu, UINT32_C(0xE59F202C));
    write_word(image, 0x20u, UINT32_C(0xE581200C));
    write_word(image, 0x24u, UINT32_C(0xE59F2028));
    write_word(image, 0x28u, UINT32_C(0xE5812010));
    write_word(image, 0x40u, GBL_MAILBOX_ADDRESS);
    write_word(image, 0x44u, GBL_MAILBOX_MAGIC);
    write_word(image, 0x48u, GBL_MAILBOX_VERSION);
    write_word(image, 0x4Cu, (uint32_t)state);
    write_word(image, 0x50u, case_id);
    write_word(image, 0x54u, GBL_MAILBOX_COMPLETION_MARKER);
}

static void write_mailbox(gbl_machine *machine, uint32_t magic,
                          uint32_t version, uint32_t state,
                          uint32_t case_id, uint32_t completion_marker)
{
    write_word(machine->iwram, TEST_MAILBOX_OFFSET, magic);
    write_word(machine->iwram, TEST_MAILBOX_OFFSET + 4u, version);
    write_word(machine->iwram, TEST_MAILBOX_OFFSET + 8u, state);
    write_word(machine->iwram, TEST_MAILBOX_OFFSET + 12u, case_id);
    write_word(machine->iwram, TEST_MAILBOX_OFFSET + 16u,
               completion_marker);
}

static void test_guest_mailbox_and_peek(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result partial_result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    gbl_run_result final_result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    gbl_mailbox_result pending;
    gbl_mailbox_result passed;
    bool loaded;
    bool partial_ran;
    bool final_ran;

    make_mailbox_guest(image, GBL_MAILBOX_STATE_PASS,
                       TEST_MAILBOX_PASS_CASE);
    loaded = machine_load(&machine, image);
    partial_ran = loaded && run_units(&machine, UINT64_C(126), 0u,
                                      &partial_result);
    pending = loaded ? gbl_mailbox_read(&machine)
                     : (gbl_mailbox_result){ GBL_MAILBOX_MALFORMED, 0u };
    test_case(partial_ran && partial_result.cycles == UINT64_C(126) &&
                  machine.master_cycles == UINT64_C(126) &&
                  machine.iwram[TEST_MAILBOX_OFFSET + 8u] ==
                      (uint8_t)GBL_MAILBOX_STATE_PASS &&
                  machine.iwram[TEST_MAILBOX_OFFSET + 16u] == 0u &&
                  pending.status == GBL_MAILBOX_PENDING,
              "partial terminal guest stores remain pending before final marker");

    final_ran = loaded && run_units(&machine, UINT64_C(7), 0u,
                                    &final_result);
    passed = loaded ? gbl_mailbox_read(&machine)
                    : (gbl_mailbox_result){ GBL_MAILBOX_MALFORMED, 0u };
    test_case(final_ran && final_result.cycles == UINT64_C(7) &&
                  machine.master_cycles == UINT64_C(133) &&
                  final_result.termination == GBL_RUN_TIMEOUT &&
                  passed.status == GBL_MAILBOX_PASS &&
                  passed.case_id == TEST_MAILBOX_PASS_CASE,
              "real guest stores completion last and passes at exact budget boundary");

    seed_nondefault_cpu_state(&machine.cpu);
    machine.master_cycles = UINT64_C(0x123456789);
    machine.open_bus = UINT32_C(0xAABBCCDD);
    machine.dispcnt = UINT16_C(0x1357);
    machine.ewram[0] = UINT8_C(0x11);
    machine.pram[0] = UINT8_C(0x22);
    machine.vram[0] = UINT8_C(0x33);
    machine.oam[0] = UINT8_C(0x44);
    machine.iwram[0] = UINT8_C(0xA5);
    machine.iwram[1] = UINT8_C(0x3C);
    machine.iwram[2] = UINT8_C(0x7E);
    machine.iwram[GBL_IWRAM_SIZE - 1u] = UINT8_C(0x5A);
    {
        struct peek_storage {
            uint8_t leading_guard[2];
            uint8_t output[4];
            uint8_t trace_storage[8];
            uint8_t trailing_guard[2];
        } storage;
        gbl_machine before;
        uint64_t digest_before;
        static const uint8_t trace_before[8] = {
            UINT8_C(0xCC), UINT8_C(0xCC), UINT8_C(0xCC), UINT8_C(0xCC),
            UINT8_C(0xCC), UINT8_C(0xCC), UINT8_C(0xCC), UINT8_C(0xCC)
        };
        bool first;
        bool last;
        bool unaligned;
        gbl_mailbox_result repeated;
        bool guards;

        memset(&storage, 0xCC, sizeof(storage));
        before = machine;
        digest_before = gbl_test_canonical_digest(&machine);
        first = gbl_machine_peek(&machine, UINT32_C(0x03000000),
                                 storage.output, 1u) == GBL_PEEK_STATUS_OK;
        last = gbl_machine_peek(&machine, UINT32_C(0x03007FFF),
                                &storage.output[1], 1u) ==
               GBL_PEEK_STATUS_OK;
        unaligned = gbl_machine_peek(&machine, UINT32_C(0x03000001),
                                     &storage.output[2], 2u) ==
                    GBL_PEEK_STATUS_OK;
        repeated = gbl_mailbox_read(&machine);
        guards = storage.output[0] == UINT8_C(0xA5) &&
            storage.output[1] == UINT8_C(0x5A) &&
            storage.output[2] == UINT8_C(0x3C) &&
            storage.output[3] == UINT8_C(0x7E);
        test_case(first && last && unaligned && guards &&
                      storage.leading_guard[0] == UINT8_C(0xCC) &&
                      storage.leading_guard[1] == UINT8_C(0xCC) &&
                      storage.trailing_guard[0] == UINT8_C(0xCC) &&
                      storage.trailing_guard[1] == UINT8_C(0xCC) &&
                      memcmp(storage.trace_storage, trace_before,
                             sizeof(trace_before)) == 0 &&
                      repeated.status == GBL_MAILBOX_PASS &&
                      repeated.case_id == TEST_MAILBOX_PASS_CASE &&
                      gbl_test_canonical_equal(&before, &machine) &&
                      digest_before == gbl_test_canonical_digest(&machine) &&
                      gbl_test_same_instance_identity_equal(&before, &machine),
                  "peek and mailbox reads leave full state and caller guards unchanged");

        memset(storage.output, 0xA7, sizeof(storage.output));
        {
            const uint8_t output_before[sizeof(storage.output)] = {
                UINT8_C(0xA7), UINT8_C(0xA7), UINT8_C(0xA7), UINT8_C(0xA7)
            };
            const bool zero_end = gbl_machine_peek(
                &machine, UINT32_C(0x03008000), NULL, 0u) ==
                GBL_PEEK_STATUS_OK;
            const bool zero_start = gbl_machine_peek(
                &machine, UINT32_C(0x03000000), NULL, 0u) ==
                GBL_PEEK_STATUS_OK;
            const bool null_output = gbl_machine_peek(
                &machine, UINT32_C(0x03000000), NULL, 1u) ==
                GBL_PEEK_STATUS_INVALID_ARGUMENT;
            const bool outside = gbl_machine_peek(
                &machine, UINT32_C(0x03007FFF), storage.output, 2u) ==
                GBL_PEEK_STATUS_INVALID_SPAN;
            const bool wrapping = gbl_machine_peek(
                &machine, UINT32_MAX - UINT32_C(1), storage.output, 4u) ==
                GBL_PEEK_STATUS_INVALID_SPAN;
            const bool overlap_machine = gbl_machine_peek(
                &machine, UINT32_C(0x03000000), &machine, 4u) ==
                GBL_PEEK_STATUS_OVERLAP;
            const bool overlap_rom = gbl_machine_peek(
                &machine, UINT32_C(0x03000000), machine.rom, 4u) ==
                GBL_PEEK_STATUS_OVERLAP;
            gbl_machine uninitialized = { 0 };
            const bool uninitialized_refused = gbl_machine_peek(
                &uninitialized, UINT32_C(0x03000000), storage.output, 4u) ==
                GBL_PEEK_STATUS_INVALID_MACHINE;
            const bool null_machine = gbl_machine_peek(
                NULL, UINT32_C(0x03000000), storage.output, 4u) ==
                GBL_PEEK_STATUS_INVALID_ARGUMENT;

            test_case(zero_end && zero_start && null_output && outside &&
                          wrapping && overlap_machine && overlap_rom &&
                          uninitialized_refused && null_machine &&
                          memcmp(storage.output, output_before,
                                 sizeof(output_before)) == 0 &&
                          gbl_test_canonical_equal(&before, &machine) &&
                          digest_before ==
                              gbl_test_canonical_digest(&machine) &&
                          gbl_test_same_instance_identity_equal(&before,
                                                                &machine),
                      "peek validates zero-length, wrap, overlap, and null boundaries before effects");
        }
    }

    {
        gbl_machine failure = { 0 };
        gbl_run_result failure_result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        bool failure_loaded;
        bool failure_ran;
        gbl_mailbox_result failed;

        make_mailbox_guest(image, GBL_MAILBOX_STATE_FAIL,
                           TEST_MAILBOX_FAIL_CASE);
        failure_loaded = machine_load(&failure, image);
        failure_ran = failure_loaded && run_units(
            &failure, UINT64_C(133), 0u, &failure_result);
        failed = failure_loaded ? gbl_mailbox_read(&failure)
                                : (gbl_mailbox_result){
                                      GBL_MAILBOX_MALFORMED, 0u
                                  };
        test_case(failure_ran && failure_result.cycles == UINT64_C(133) &&
                      failed.status == GBL_MAILBOX_FAIL &&
                      failed.case_id == TEST_MAILBOX_FAIL_CASE &&
                      gbl_mailbox_read(&failure).status == GBL_MAILBOX_FAIL &&
                      gbl_mailbox_read(&failure).case_id ==
                          TEST_MAILBOX_FAIL_CASE,
                  "guest FAIL verdict preserves its case ID across completed reads");
        gbl_machine_dispose(&failure);
    }

    gbl_machine_dispose(&machine);
}

static void test_mailbox_statuses(void)
{
    gbl_machine machine = { 0 };
    bool initialized = machine_initialize(&machine, NULL);

    test_case(initialized &&
                  gbl_mailbox_read(&machine).status == GBL_MAILBOX_ABSENT,
              "zero-filled IWRAM reports mailbox absent");
    if (initialized) {
        write_mailbox(&machine, GBL_MAILBOX_MAGIC, GBL_MAILBOX_VERSION,
                      GBL_MAILBOX_STATE_ABSENT, 0u, 0u);
        initialized = gbl_mailbox_read(&machine).status == GBL_MAILBOX_ABSENT;
        write_mailbox(&machine, GBL_MAILBOX_MAGIC ^ UINT32_C(1),
                      GBL_MAILBOX_VERSION, GBL_MAILBOX_STATE_PASS, 7u,
                      GBL_MAILBOX_COMPLETION_MARKER);
        const bool bad_magic =
            gbl_mailbox_read(&machine).status == GBL_MAILBOX_MALFORMED;
        write_mailbox(&machine, GBL_MAILBOX_MAGIC,
                      GBL_MAILBOX_VERSION + UINT32_C(1),
                      GBL_MAILBOX_STATE_PASS, 7u,
                      GBL_MAILBOX_COMPLETION_MARKER);
        test_case(initialized && bad_magic && gbl_mailbox_read(&machine).status ==
                                   GBL_MAILBOX_MALFORMED,
                  "valid absent, wrong magic, and wrong version are classified distinctly");

        write_mailbox(&machine, GBL_MAILBOX_MAGIC, GBL_MAILBOX_VERSION,
                      GBL_MAILBOX_STATE_RUNNING, 7u, 0u);
        const bool running =
            gbl_mailbox_read(&machine).status == GBL_MAILBOX_PENDING;
        write_mailbox(&machine, GBL_MAILBOX_MAGIC, GBL_MAILBOX_VERSION,
                      GBL_MAILBOX_STATE_PASS, 7u,
                      UINT32_C(0x434F4D00));
        test_case(running && gbl_mailbox_read(&machine).status ==
                                 GBL_MAILBOX_PENDING,
                  "running and partially written terminal mailboxes stay pending");

        write_mailbox(&machine, GBL_MAILBOX_MAGIC, GBL_MAILBOX_VERSION,
                      UINT32_C(99), 7u, GBL_MAILBOX_COMPLETION_MARKER);
        const bool invalid_state =
            gbl_mailbox_read(&machine).status == GBL_MAILBOX_MALFORMED;
        write_mailbox(&machine, GBL_MAILBOX_MAGIC, GBL_MAILBOX_VERSION,
                      GBL_MAILBOX_STATE_FAIL, 0u,
                      GBL_MAILBOX_COMPLETION_MARKER);
        const bool fail_without_id =
            gbl_mailbox_read(&machine).status == GBL_MAILBOX_MALFORMED;
        write_mailbox(&machine, GBL_MAILBOX_MAGIC, GBL_MAILBOX_VERSION,
                      GBL_MAILBOX_STATE_PASS, 0u,
                      GBL_MAILBOX_COMPLETION_MARKER);
        test_case(invalid_state && fail_without_id &&
                      gbl_mailbox_read(&machine).status ==
                          GBL_MAILBOX_MALFORMED,
                  "invalid state and completed PASS/FAIL without case IDs are malformed");
    } else {
        test_case(false, "wrong magic and version never produce a verdict");
        test_case(false, "running and partially written terminal mailboxes stay pending");
        test_case(false, "invalid state and completed PASS/FAIL without case IDs are malformed");
    }
    gbl_machine_dispose(&machine);
}

static void seed_trace_store_machine(gbl_machine *machine)
{
    uint8_t image[TEST_IMAGE_SIZE];

    make_empty_image(image);
    write_word(image, 0u, UINT32_C(0xE5810000)); /* STR r0, [r1] */
    (void)machine_load(machine, image);
    machine->cpu.execution_address = UINT32_C(0x08000000);
    machine->cpu.cpsr = TEST_CPSR_SYSTEM;
    machine->cpu.r0_7[0] = UINT32_C(0x12345678);
    machine->cpu.r0_7[1] = UINT32_C(0x02000000);
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000000), UINT32_C(0xE5810000), 4u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000004), UINT32_C(0xE1A00000), 4u, true
    };
    machine->cpu.next_fetch_sequential = true;
}

static bool trace_record_is(const gbl_trace_record *record,
                            uint64_t sequence, uint64_t guest_cycle,
                            gbl_trace_category category,
                            uint32_t instruction_address, uint32_t opcode,
                            uint32_t address, uint32_t value, uint8_t width,
                            gbl_bus_access_class access_class,
                            gbl_bus_outcome bus_outcome,
                            gbl_exception_kind exception_kind)
{
    return record->sequence == sequence &&
           record->guest_cycle == guest_cycle &&
           record->category == category &&
           record->instruction_address == instruction_address &&
           record->opcode == opcode && record->address == address &&
           record->value == value && record->width == width &&
           record->access_class == access_class &&
           record->bus_outcome == bus_outcome &&
           record->exception_kind == exception_kind;
}

static bool trace_records_match(const gbl_trace_record *actual,
                                const gbl_trace_record *expected,
                                size_t count)
{
    size_t index;

    for (index = 0u; index < count; ++index) {
        if (!trace_record_is(
                &actual[index], expected[index].sequence,
                expected[index].guest_cycle, expected[index].category,
                expected[index].instruction_address, expected[index].opcode,
                expected[index].address, expected[index].value,
                expected[index].width, expected[index].access_class,
                expected[index].bus_outcome,
                expected[index].exception_kind)) {
            return false;
        }
    }
    return true;
}

static bool prepare_swp_machine(gbl_machine *machine, uint32_t opcode,
                                uint32_t address)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_run_result refill_result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    size_t index;

    make_empty_image(image);
    write_word(image, 0x00u, opcode);
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    write_word(image, 0x08u, UINT32_C(0xE1A00000));
    if (!machine_load(machine, image)) {
        return false;
    }

    machine->iwram[0x40u] = UINT8_C(0x11);
    machine->iwram[0x41u] = UINT8_C(0x22);
    machine->iwram[0x42u] = UINT8_C(0x33);
    machine->iwram[0x43u] = UINT8_C(0x44);
    machine->cpu.cpsr = TEST_CPSR_SYSTEM | TEST_CPSR_N | TEST_CPSR_C;
    machine->cpu.r0_7[0] = address;
    machine->cpu.r0_7[1] = UINT32_C(0xDEADBEEF);
    machine->cpu.r0_7[2] = UINT32_C(0xA1B2C3D4);
    for (index = 3u; index < 8u; ++index) {
        machine->cpu.r0_7[index] = UINT32_C(0x11000000) + (uint32_t)index;
    }
    for (index = 0u; index < 7u; ++index) {
        machine->cpu.usr_r8_14[index] =
            UINT32_C(0x22000000) + (uint32_t)index;
        machine->cpu.fiq_r8_14[index] =
            UINT32_C(0x33000000) + (uint32_t)index;
    }
    for (index = 0u; index < 2u; ++index) {
        machine->cpu.irq_r13_14[index] =
            UINT32_C(0x44000000) + (uint32_t)index;
        machine->cpu.svc_r13_14[index] =
            UINT32_C(0x55000000) + (uint32_t)index;
        machine->cpu.abt_r13_14[index] =
            UINT32_C(0x66000000) + (uint32_t)index;
        machine->cpu.und_r13_14[index] =
            UINT32_C(0x77000000) + (uint32_t)index;
    }
    for (index = 0u; index < 5u; ++index) {
        machine->cpu.spsr[index] = UINT32_C(0x88000000) + (uint32_t)index;
    }

    if (!run_units(machine, 14u, 1u, &refill_result) ||
        refill_result.termination != GBL_RUN_PROGRESS ||
        refill_result.reason != GBL_RUN_REASON_UNIT_LIMIT ||
        refill_result.cycles != 14u || refill_result.instructions != 0u ||
        machine->cpu.pipeline[0].opcode != opcode ||
        machine->cpu.pipeline[1].opcode != UINT32_C(0xE1A00000)) {
        return false;
    }

    /* Keep a non-default latch value so every refusal checks it too. */
    machine->open_bus = UINT32_C(0x13579BDF);
    return true;
}

static bool prepare_word_swp_machine(gbl_machine *machine, uint32_t address)
{
    return prepare_swp_machine(machine, UINT32_C(0xE1001092), address);
}

static const gbl_trace_record word_swp_trace_sentinel = {
    .sequence = UINT64_C(91),
    .guest_cycle = UINT64_C(73),
    .category = GBL_TRACE_BUS,
    .instruction_address = UINT32_C(0x08000070),
    .opcode = UINT32_C(0xE1A00000),
    .address = UINT32_C(0x08000074),
    .value = UINT32_C(0x12345678),
    .width = 4u,
    .access_class = GBL_BUS_CLASS_SEQUENTIAL,
    .bus_outcome = GBL_BUS_OUTCOME_ROM,
    .exception_kind = GBL_EXCEPTION_NONE
};

static bool word_swp_refusal_unchanged(uint64_t cycle_budget,
                                       size_t trace_capacity,
                                       uint64_t next_sequence,
                                       gbl_run_termination termination,
                                       gbl_run_reason reason)
{
    gbl_machine machine = { 0 };
    gbl_trace_record records[5];
    gbl_trace_record prior_records[5];
    gbl_trace_buffer trace = { records, trace_capacity, 1u, next_sequence };
    gbl_run_result result = { GBL_RUN_PROGRESS, GBL_RUN_REASON_NONE, 73u, 91u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    const gbl_run_options options = {
        .cycle_budget = cycle_budget,
        .unit_limit = 1u,
        .category_mask = GBL_TRACE_CATEGORY_MASK,
        .trace_buffer = &trace
    };
    size_t index;
    bool valid;

    for (index = 0u; index < 5u; ++index) {
        records[index] = word_swp_trace_sentinel;
        prior_records[index] = word_swp_trace_sentinel;
    }
    if (!prepare_word_swp_machine(&machine, TEST_SWP_ADDRESS)) {
        gbl_machine_dispose(&machine);
        return false;
    }
    {
        const gbl_machine before = machine;
        const gbl_trace_buffer before_trace = trace;
        const bool ran = gbl_cpu_run(&machine, &options, &result) ==
                         GBL_RUN_STATUS_OK;

        valid = ran && result.termination == termination &&
                result.reason == reason && result.cycles == 0u &&
                result.instructions == 0u &&
                trace.records == before_trace.records &&
                trace.capacity == before_trace.capacity &&
                trace.count == before_trace.count &&
                trace.next_sequence == before_trace.next_sequence &&
                trace_records_match(records, prior_records, 5u) &&
                gbl_test_canonical_equal(&before, &machine) &&
                gbl_test_canonical_digest(&before) ==
                    gbl_test_canonical_digest(&machine) &&
                gbl_test_same_instance_identity_equal(&before, &machine);
    }
    gbl_machine_dispose(&machine);
    return valid;
}

static void test_word_swp_stream_setup(void)
{
    gbl_machine machine = { 0 };
    const bool valid = prepare_word_swp_machine(&machine, TEST_SWP_ADDRESS) &&
                       machine.cpu.pipeline[0].address ==
                           UINT32_C(0x08000000) &&
                       machine.cpu.pipeline[0].opcode ==
                           UINT32_C(0xE1001092) &&
                       machine.cpu.pipeline[1].address ==
                           UINT32_C(0x08000004) &&
                       machine.master_cycles == 14u;

    test_case(valid, "SWP fixture loads and refills from the original ARM stream");
    gbl_machine_dispose(&machine);
}

static void test_word_swp_read_write_trace(void)
{
    gbl_machine machine = { 0 };
    gbl_trace_record records[5];
    gbl_trace_buffer trace = {
        records, 5u, 1u, UINT64_MAX - UINT64_C(4)
    };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    size_t index;
    bool prepared;
    bool ran;

    for (index = 0u; index < 5u; ++index) {
        records[index] = word_swp_trace_sentinel;
    }
    prepared = prepare_word_swp_machine(&machine, TEST_SWP_ADDRESS);
    ran = prepared && run_traced_units(
        &machine, 8u, 1u, GBL_TRACE_CATEGORY_MASK, &trace, &result);
    test_case(ran && result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.cycles == 8u && result.instructions == 1u &&
                  machine.master_cycles == 22u &&
                  machine.cpu.r0_7[1] == UINT32_C(0x11443322) &&
                  machine.cpu.r0_7[2] == UINT32_C(0xA1B2C3D4) &&
                  machine.iwram[0x40u] == UINT8_C(0xD4) &&
                  machine.iwram[0x41u] == UINT8_C(0xC3) &&
                  machine.iwram[0x42u] == UINT8_C(0xB2) &&
                  machine.iwram[0x43u] == UINT8_C(0xA1) &&
                  trace.count == 5u && trace.next_sequence == UINT64_MAX &&
                  trace_record_is(
                      &records[0], word_swp_trace_sentinel.sequence,
                      word_swp_trace_sentinel.guest_cycle,
                      word_swp_trace_sentinel.category,
                      word_swp_trace_sentinel.instruction_address,
                      word_swp_trace_sentinel.opcode,
                      word_swp_trace_sentinel.address,
                      word_swp_trace_sentinel.value,
                      word_swp_trace_sentinel.width,
                      word_swp_trace_sentinel.access_class,
                      word_swp_trace_sentinel.bus_outcome,
                      word_swp_trace_sentinel.exception_kind) &&
                  trace_record_is(&records[1], UINT64_MAX - UINT64_C(4),
                                  14u, GBL_TRACE_INSTRUCTION,
                                  UINT32_C(0x08000000), UINT32_C(0xE1001092),
                                  0u, 0u, 0u, GBL_BUS_CLASS_NONSEQUENTIAL,
                                  GBL_BUS_OUTCOME_NONE, GBL_EXCEPTION_NONE) &&
                  trace_record_is(&records[2], UINT64_MAX - UINT64_C(3),
                                  15u, GBL_TRACE_BUS,
                                  UINT32_C(0x08000000), UINT32_C(0xE1001092),
                                  UINT32_C(0x03000040), UINT32_C(0x44332211),
                                  4u, GBL_BUS_CLASS_NONSEQUENTIAL,
                                  GBL_BUS_OUTCOME_RAM, GBL_EXCEPTION_NONE) &&
                  trace_record_is(&records[3], UINT64_MAX - UINT64_C(2),
                                  16u, GBL_TRACE_BUS,
                                  UINT32_C(0x08000000), UINT32_C(0xE1001092),
                                  UINT32_C(0x03000040), 0u, 4u,
                                  GBL_BUS_CLASS_NONSEQUENTIAL,
                                  GBL_BUS_OUTCOME_RAM, GBL_EXCEPTION_NONE) &&
                  trace_record_is(&records[4], UINT64_MAX - UINT64_C(1),
                                  22u, GBL_TRACE_BUS,
                                  UINT32_C(0x08000000), UINT32_C(0xE1001092),
                                  UINT32_C(0x08000008), UINT32_C(0xE1A00000),
                                  4u, GBL_BUS_CLASS_SEQUENTIAL,
                                  GBL_BUS_OUTCOME_ROM, GBL_EXCEPTION_NONE),
              "word SWP reads aligned word, rotates requested lane, then writes captured Rm");
    gbl_machine_dispose(&machine);
}

static void test_word_swp_cycle_refusal(void)
{
    test_case(word_swp_refusal_unchanged(
                  7u, 5u, UINT64_C(17), GBL_RUN_TIMEOUT,
                  GBL_RUN_REASON_CYCLE_BUDGET),
              "word SWP one-short cycle budget leaves machine and trace untouched");
}

static void test_word_swp_trace_refusal(void)
{
    test_case(word_swp_refusal_unchanged(
                  8u, 4u, UINT64_C(17), GBL_RUN_TRACE_OUTPUT_FULL,
                  GBL_RUN_REASON_TRACE_OUTPUT_FULL),
              "word SWP one-short trace capacity leaves machine and records untouched");
}

static void test_word_swp_sequence_refusal(void)
{
    test_case(word_swp_refusal_unchanged(
                  8u, 5u, UINT64_MAX - UINT64_C(3),
                  GBL_RUN_TRACE_OUTPUT_FULL,
                  GBL_RUN_REASON_TRACE_OUTPUT_FULL),
              "word SWP one-short trace sequence leaves machine and records untouched");
}

static bool swp_alias_parity_case(uint32_t opcode, uint32_t address,
                                  uint32_t expected_r0,
                                  uint32_t expected_r1, uint32_t expected_r2,
                                  uint32_t expected_memory)
{
    gbl_machine traced = { 0 };
    gbl_machine plain = { 0 };
    gbl_trace_record records[5] = { { 0 } };
    gbl_trace_buffer trace = { records, 5u, 0u, UINT64_C(100) };
    gbl_run_result traced_result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    gbl_run_result plain_result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    const bool traced_loaded = prepare_swp_machine(&traced, opcode, address);
    const bool plain_loaded = prepare_swp_machine(&plain, opcode, address);
    const bool traced_ran = traced_loaded && run_traced_units(
        &traced, 8u, 1u, GBL_TRACE_CATEGORY_MASK, &trace, &traced_result);
    const bool plain_ran = plain_loaded &&
                           run_units(&plain, 8u, 1u, &plain_result);
    const bool valid = traced_ran && plain_ran &&
        traced_result.termination == GBL_RUN_PROGRESS &&
        traced_result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
        traced_result.cycles == 8u && traced_result.instructions == 1u &&
        plain_result.termination == traced_result.termination &&
        plain_result.reason == traced_result.reason &&
        plain_result.cycles == traced_result.cycles &&
        plain_result.instructions == traced_result.instructions &&
        traced.cpu.r0_7[0] == expected_r0 &&
        traced.cpu.r0_7[1] == expected_r1 &&
        traced.cpu.r0_7[2] == expected_r2 &&
        traced.iwram[0x40u] == (uint8_t)(expected_memory & UINT32_C(0xFF)) &&
        traced.iwram[0x41u] ==
            (uint8_t)((expected_memory >> 8u) & UINT32_C(0xFF)) &&
        traced.iwram[0x42u] ==
            (uint8_t)((expected_memory >> 16u) & UINT32_C(0xFF)) &&
        traced.iwram[0x43u] ==
            (uint8_t)((expected_memory >> 24u) & UINT32_C(0xFF)) &&
        trace.count == 4u && trace.next_sequence == UINT64_C(104) &&
        gbl_test_canonical_equal(&traced, &plain) &&
        gbl_test_canonical_digest(&traced) ==
            gbl_test_canonical_digest(&plain);

    gbl_machine_dispose(&traced);
    gbl_machine_dispose(&plain);
    return valid;
}

static void test_swp_register_aliases(void)
{
    const bool valid =
        swp_alias_parity_case(UINT32_C(0xE1002092), TEST_SWP_ADDRESS,
                              TEST_SWP_ADDRESS, UINT32_C(0xDEADBEEF),
                              UINT32_C(0x11443322), UINT32_C(0xA1B2C3D4)) &&
        swp_alias_parity_case(UINT32_C(0xE1000092), TEST_SWP_ADDRESS,
                              UINT32_C(0x11443322), UINT32_C(0xDEADBEEF),
                              UINT32_C(0xA1B2C3D4), UINT32_C(0xA1B2C3D4)) &&
        swp_alias_parity_case(UINT32_C(0xE1001090), TEST_SWP_ADDRESS,
                              TEST_SWP_ADDRESS, UINT32_C(0x11443322),
                              UINT32_C(0xA1B2C3D4), TEST_SWP_ADDRESS);

    test_case(valid,
              "SWP captures operands before Rd equals Rm, Rn, or both source roles");
}

static bool word_swp_lane_case(uint32_t address, uint32_t expected_rd)
{
    gbl_machine machine = { 0 };
    gbl_trace_record records[5] = { { 0 } };
    gbl_trace_buffer trace = { records, 5u, 0u, 0u };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    const bool prepared = prepare_word_swp_machine(&machine, address);
    const bool ran = prepared && run_traced_units(
        &machine, 8u, 1u, GBL_TRACE_CATEGORY_MASK, &trace, &result);
    const bool valid = ran &&
        result.termination == GBL_RUN_PROGRESS &&
        result.reason == GBL_RUN_REASON_UNIT_LIMIT && result.cycles == 8u &&
        result.instructions == 1u && machine.cpu.r0_7[0] == address &&
        machine.cpu.r0_7[1] == expected_rd &&
        machine.cpu.r0_7[2] == UINT32_C(0xA1B2C3D4) &&
        machine.iwram[0x40u] == UINT8_C(0xD4) &&
        machine.iwram[0x41u] == UINT8_C(0xC3) &&
        machine.iwram[0x42u] == UINT8_C(0xB2) &&
        machine.iwram[0x43u] == UINT8_C(0xA1) &&
        trace.count == 4u && trace.next_sequence == 4u &&
        trace_record_is(&records[0], 0u, 14u, GBL_TRACE_INSTRUCTION,
                        UINT32_C(0x08000000), UINT32_C(0xE1001092), 0u, 0u,
                        0u, GBL_BUS_CLASS_NONSEQUENTIAL,
                        GBL_BUS_OUTCOME_NONE, GBL_EXCEPTION_NONE) &&
        trace_record_is(&records[1], 1u, 15u, GBL_TRACE_BUS,
                        UINT32_C(0x08000000), UINT32_C(0xE1001092),
                        TEST_SWP_BASE_ADDRESS, UINT32_C(0x44332211), 4u,
                        GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_OUTCOME_RAM,
                        GBL_EXCEPTION_NONE) &&
        trace_record_is(&records[2], 2u, 16u, GBL_TRACE_BUS,
                        UINT32_C(0x08000000), UINT32_C(0xE1001092),
                        TEST_SWP_BASE_ADDRESS, 0u, 4u,
                        GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_OUTCOME_RAM,
                        GBL_EXCEPTION_NONE) &&
        trace_record_is(&records[3], 3u, 22u, GBL_TRACE_BUS,
                        UINT32_C(0x08000000), UINT32_C(0xE1001092),
                        UINT32_C(0x08000008), UINT32_C(0xE1A00000), 4u,
                        GBL_BUS_CLASS_SEQUENTIAL, GBL_BUS_OUTCOME_ROM,
                        GBL_EXCEPTION_NONE);

    gbl_machine_dispose(&machine);
    return valid;
}

static void test_swp_word_lane_results(void)
{
    static const struct word_swp_lane_vector {
        uint32_t address;
        uint32_t expected_rd;
        const char *description;
    } cases[] = {
        { TEST_SWP_BASE_ADDRESS, UINT32_C(0x44332211),
          "word SWP lane 0 returns the independently pinned word" },
        { TEST_SWP_BASE_ADDRESS + 1u, UINT32_C(0x11443322),
          "word SWP lane 1 returns the independently pinned word" },
        { TEST_SWP_BASE_ADDRESS + 2u, UINT32_C(0x22114433),
          "word SWP lane 2 returns the independently pinned word" },
        { TEST_SWP_BASE_ADDRESS + 3u, UINT32_C(0x33221144),
          "word SWP lane 3 returns the independently pinned word" }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        test_case(word_swp_lane_case(cases[index].address,
                                     cases[index].expected_rd),
                  cases[index].description);
    }
}

static void test_swpb_read_write_trace(void)
{
    gbl_machine machine = { 0 };
    gbl_trace_record records[5] = { { 0 } };
    gbl_trace_buffer trace = { records, 5u, 1u, UINT64_C(70) };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    const bool prepared = prepare_swp_machine(
        &machine, UINT32_C(0xE1401092), TEST_SWP_ADDRESS);
    const bool ran = prepared && run_traced_units(
        &machine, 8u, 1u, GBL_TRACE_CATEGORY_MASK, &trace, &result);

    test_case(ran && result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.cycles == 8u && result.instructions == 1u &&
                  machine.master_cycles == 22u &&
                  machine.cpu.r0_7[1] == UINT32_C(0x22) &&
                  machine.cpu.r0_7[2] == UINT32_C(0xA1B2C3D4) &&
                  machine.iwram[0x40u] == UINT8_C(0x11) &&
                  machine.iwram[0x41u] == UINT8_C(0xD4) &&
                  machine.iwram[0x42u] == UINT8_C(0x33) &&
                  machine.iwram[0x43u] == UINT8_C(0x44) &&
                  trace.count == 5u && trace.next_sequence == UINT64_C(74) &&
                  trace_record_is(
                      &records[1], UINT64_C(70), 14u, GBL_TRACE_INSTRUCTION,
                      UINT32_C(0x08000000), UINT32_C(0xE1401092), 0u, 0u,
                      0u, GBL_BUS_CLASS_NONSEQUENTIAL,
                      GBL_BUS_OUTCOME_NONE, GBL_EXCEPTION_NONE) &&
                  trace_record_is(
                      &records[2], UINT64_C(71), 15u, GBL_TRACE_BUS,
                      UINT32_C(0x08000000), UINT32_C(0xE1401092),
                      UINT32_C(0x03000041), UINT32_C(0x22), 1u,
                      GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_OUTCOME_RAM,
                      GBL_EXCEPTION_NONE) &&
                  trace_record_is(
                      &records[3], UINT64_C(72), 16u, GBL_TRACE_BUS,
                      UINT32_C(0x08000000), UINT32_C(0xE1401092),
                      UINT32_C(0x03000041), 0u, 1u,
                      GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_OUTCOME_RAM,
                      GBL_EXCEPTION_NONE) &&
                  trace_record_is(
                      &records[4], UINT64_C(73), 22u, GBL_TRACE_BUS,
                      UINT32_C(0x08000000), UINT32_C(0xE1401092),
                      UINT32_C(0x08000008), UINT32_C(0xE1A00000), 4u,
                      GBL_BUS_CLASS_SEQUENTIAL, GBL_BUS_OUTCOME_ROM,
                      GBL_EXCEPTION_NONE),
              "SWPB exchanges the addressed byte with read-before-write trace");
    gbl_machine_dispose(&machine);
}

static bool swpb_alias_case(uint32_t opcode, uint32_t expected_r0,
                            uint32_t expected_r1, uint32_t expected_r2,
                            uint8_t expected_memory_byte)
{
    gbl_machine machine = { 0 };
    gbl_trace_record records[5] = {
        word_swp_trace_sentinel, { 0 }, { 0 }, { 0 }, { 0 }
    };
    const gbl_trace_record before_prefix = word_swp_trace_sentinel;
    gbl_trace_buffer trace = { records, 5u, 1u, UINT64_C(70) };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    const bool prepared = prepare_swp_machine(&machine, opcode,
                                               TEST_SWP_ADDRESS);
    const bool ran = prepared && run_traced_units(
        &machine, 8u, 1u, GBL_TRACE_CATEGORY_MASK, &trace, &result);
    const bool valid = ran &&
        result.termination == GBL_RUN_PROGRESS &&
        result.reason == GBL_RUN_REASON_UNIT_LIMIT && result.cycles == 8u &&
        result.instructions == 1u && machine.cpu.r0_7[0] == expected_r0 &&
        machine.cpu.r0_7[1] == expected_r1 &&
        machine.cpu.r0_7[2] == expected_r2 &&
        machine.iwram[0x40u] == UINT8_C(0x11) &&
        machine.iwram[0x41u] == expected_memory_byte &&
        machine.iwram[0x42u] == UINT8_C(0x33) &&
        machine.iwram[0x43u] == UINT8_C(0x44) &&
        trace.count == 5u && trace.next_sequence == UINT64_C(74) &&
        trace_record_is(&records[0], before_prefix.sequence,
                        before_prefix.guest_cycle, before_prefix.category,
                        before_prefix.instruction_address,
                        before_prefix.opcode, before_prefix.address,
                        before_prefix.value, before_prefix.width,
                        before_prefix.access_class, before_prefix.bus_outcome,
                        before_prefix.exception_kind) &&
        trace_record_is(&records[1], UINT64_C(70), 14u,
                        GBL_TRACE_INSTRUCTION, UINT32_C(0x08000000), opcode,
                        0u, 0u, 0u, GBL_BUS_CLASS_NONSEQUENTIAL,
                        GBL_BUS_OUTCOME_NONE, GBL_EXCEPTION_NONE) &&
        trace_record_is(&records[2], UINT64_C(71), 15u, GBL_TRACE_BUS,
                        UINT32_C(0x08000000), opcode, TEST_SWP_ADDRESS,
                        UINT32_C(0x22), 1u,
                        GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_OUTCOME_RAM,
                        GBL_EXCEPTION_NONE) &&
        trace_record_is(&records[3], UINT64_C(72), 16u, GBL_TRACE_BUS,
                        UINT32_C(0x08000000), opcode, TEST_SWP_ADDRESS, 0u,
                        1u, GBL_BUS_CLASS_NONSEQUENTIAL,
                        GBL_BUS_OUTCOME_RAM, GBL_EXCEPTION_NONE) &&
        trace_record_is(&records[4], UINT64_C(73), 22u, GBL_TRACE_BUS,
                        UINT32_C(0x08000000), opcode,
                        UINT32_C(0x08000008), UINT32_C(0xE1A00000), 4u,
                        GBL_BUS_CLASS_SEQUENTIAL, GBL_BUS_OUTCOME_ROM,
                        GBL_EXCEPTION_NONE);

    gbl_machine_dispose(&machine);
    return valid;
}

static void test_swpb_register_aliases(void)
{
    test_case(swpb_alias_case(UINT32_C(0xE1402092), TEST_SWP_ADDRESS,
                              UINT32_C(0xDEADBEEF), UINT32_C(0x22),
                              UINT8_C(0xD4)),
              "SWPB captures byte address and Rm before Rd equals Rm");
    test_case(swpb_alias_case(UINT32_C(0xE1400092), UINT32_C(0x22),
                              UINT32_C(0xDEADBEEF), UINT32_C(0xA1B2C3D4),
                              UINT8_C(0xD4)),
              "SWPB captures byte address and Rm before Rd equals Rn");
    test_case(swpb_alias_case(UINT32_C(0xE1401090), TEST_SWP_ADDRESS,
                              UINT32_C(0x22), UINT32_C(0xA1B2C3D4),
                              UINT8_C(0x41)),
              "SWPB captures aliased Rn/Rm before read and byte write");
}

static void test_swp_pc_restrictions(void)
{
    const uint32_t opcodes[] = {
        UINT32_C(0xE10F1092), /* Rn = PC */
        UINT32_C(0xE100F092), /* Rd = PC */
        UINT32_C(0xE100109F)  /* Rm = PC */
    };
    size_t index;
    bool valid = true;

    for (index = 0u; index < sizeof(opcodes) / sizeof(opcodes[0]); ++index) {
        gbl_machine machine = { 0 };
        gbl_run_result result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        bool prepared = prepare_swp_machine(&machine, opcodes[index],
                                            TEST_SWP_ADDRESS);

        if (prepared) {
            const gbl_machine before = machine;
            const bool ran = run_units(&machine, 8u, 1u, &result);
            gbl_machine after = machine;

            after.cpu.stopped = before.cpu.stopped;
            after.cpu.stop_reason = before.cpu.stop_reason;
            valid = valid && ran && result.termination == GBL_RUN_STOPPED &&
                result.reason == GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION &&
                result.cycles == 0u && result.instructions == 0u &&
                machine.master_cycles == before.master_cycles &&
                machine.cpu.retired_instructions ==
                    before.cpu.retired_instructions &&
                machine.cpu.stopped &&
                machine.cpu.stop_reason == GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION &&
                gbl_test_canonical_equal(&before, &after) &&
                gbl_test_canonical_digest(&before) ==
                    gbl_test_canonical_digest(&after);
        } else {
            valid = false;
        }
        gbl_machine_dispose(&machine);
    }
    test_case(valid,
              "SWP classifies PC in Rn, Rd, or Rm as unsupported before effects");
}

static bool swp_refusal_unchanged(uint64_t cycle_budget,
                                  size_t trace_capacity,
                                  uint64_t next_sequence,
                                  uint32_t category_mask,
                                  uint64_t master_cycles,
                                  uint64_t retired_instructions,
                                  gbl_run_termination termination,
                                  gbl_run_reason reason)
{
    gbl_machine machine = { 0 };
    gbl_trace_record records[5];
    gbl_trace_record prior_records[5];
    gbl_trace_buffer trace = { records, trace_capacity, 1u, next_sequence };
    gbl_run_result result = { GBL_RUN_PROGRESS, GBL_RUN_REASON_NONE, 73u, 91u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    const gbl_run_options options = {
        .cycle_budget = cycle_budget,
        .unit_limit = 1u,
        .category_mask = category_mask,
        .trace_buffer = &trace
    };
    size_t index;
    bool valid;

    for (index = 0u; index < 5u; ++index) {
        records[index] = word_swp_trace_sentinel;
        prior_records[index] = word_swp_trace_sentinel;
    }
    if (!prepare_word_swp_machine(&machine, TEST_SWP_ADDRESS)) {
        gbl_machine_dispose(&machine);
        return false;
    }
    machine_set_synthetic_cpu_clock(&machine, master_cycles);
    machine.cpu.retired_instructions = retired_instructions;
    {
        const gbl_machine before = machine;
        const gbl_trace_buffer before_trace = trace;
        const bool ran = gbl_cpu_run(&machine, &options, &result) ==
                         GBL_RUN_STATUS_OK;

        valid = ran && result.termination == termination &&
                result.reason == reason && result.cycles == 0u &&
                result.instructions == 0u &&
                trace.records == before_trace.records &&
                trace.capacity == before_trace.capacity &&
                trace.count == before_trace.count &&
                trace.next_sequence == before_trace.next_sequence &&
                trace_records_match(records, prior_records, 5u) &&
                gbl_test_canonical_equal(&before, &machine) &&
                gbl_test_canonical_digest(&before) ==
                    gbl_test_canonical_digest(&machine) &&
                gbl_test_same_instance_identity_equal(&before, &machine);
    }
    gbl_machine_dispose(&machine);
    return valid;
}

static void test_swp_selected_trace_boundaries(void)
{
    gbl_machine traced = { 0 };
    gbl_machine plain = { 0 };
    gbl_trace_record records[4] = {
        word_swp_trace_sentinel, { 0 }, { 0 }, { 0 }
    };
    gbl_trace_buffer trace = {
        records, 4u, 1u, UINT64_MAX - UINT64_C(3)
    };
    gbl_run_result traced_result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    gbl_run_result plain_result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    const bool traced_loaded =
        prepare_word_swp_machine(&traced, TEST_SWP_ADDRESS);
    const bool plain_loaded =
        prepare_word_swp_machine(&plain, TEST_SWP_ADDRESS);
    const bool traced_ran = traced_loaded && run_traced_units(
        &traced, 8u, 1u, (uint32_t)GBL_TRACE_BUS, &trace, &traced_result);
    const bool plain_ran = plain_loaded &&
                           run_units(&plain, 8u, 1u, &plain_result);
    const bool exact = traced_ran && plain_ran &&
        traced_result.termination == GBL_RUN_PROGRESS &&
        traced_result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
        traced_result.cycles == 8u && traced_result.instructions == 1u &&
        plain_result.termination == traced_result.termination &&
        plain_result.reason == traced_result.reason &&
        plain_result.cycles == traced_result.cycles &&
        plain_result.instructions == traced_result.instructions &&
        trace.count == 4u && trace.next_sequence == UINT64_MAX &&
        trace_record_is(
            &records[0], word_swp_trace_sentinel.sequence,
            word_swp_trace_sentinel.guest_cycle,
            word_swp_trace_sentinel.category,
            word_swp_trace_sentinel.instruction_address,
            word_swp_trace_sentinel.opcode, word_swp_trace_sentinel.address,
            word_swp_trace_sentinel.value, word_swp_trace_sentinel.width,
            word_swp_trace_sentinel.access_class,
            word_swp_trace_sentinel.bus_outcome,
            word_swp_trace_sentinel.exception_kind) &&
        trace_record_is(&records[1], UINT64_MAX - UINT64_C(3), 15u,
                        GBL_TRACE_BUS, UINT32_C(0x08000000),
                        UINT32_C(0xE1001092), UINT32_C(0x03000040),
                        UINT32_C(0x44332211), 4u,
                        GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_OUTCOME_RAM,
                        GBL_EXCEPTION_NONE) &&
        trace_record_is(&records[2], UINT64_MAX - UINT64_C(2), 16u,
                        GBL_TRACE_BUS, UINT32_C(0x08000000),
                        UINT32_C(0xE1001092), UINT32_C(0x03000040), 0u, 4u,
                        GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_OUTCOME_RAM,
                        GBL_EXCEPTION_NONE) &&
        trace_record_is(&records[3], UINT64_MAX - UINT64_C(1), 22u,
                        GBL_TRACE_BUS, UINT32_C(0x08000000),
                        UINT32_C(0xE1001092), UINT32_C(0x08000008),
                        UINT32_C(0xE1A00000), 4u,
                        GBL_BUS_CLASS_SEQUENTIAL, GBL_BUS_OUTCOME_ROM,
                        GBL_EXCEPTION_NONE) &&
        gbl_test_canonical_equal(&traced, &plain) &&
        gbl_test_canonical_digest(&traced) ==
            gbl_test_canonical_digest(&plain);

    test_case(exact,
              "SWP bus-only trace uses exact-fit capacity and sequence after a prefix");
    test_case(swp_refusal_unchanged(
                  8u, 3u, UINT64_C(17), (uint32_t)GBL_TRACE_BUS, 2u, 0u,
                  GBL_RUN_TRACE_OUTPUT_FULL,
                  GBL_RUN_REASON_TRACE_OUTPUT_FULL),
              "SWP one-short selected trace capacity preserves prefix and machine");
    test_case(swp_refusal_unchanged(
                  8u, 4u, UINT64_MAX - UINT64_C(2),
                  (uint32_t)GBL_TRACE_BUS, 2u, 0u,
                  GBL_RUN_TRACE_OUTPUT_FULL,
                  GBL_RUN_REASON_TRACE_OUTPUT_FULL),
              "SWP one-short selected trace sequence preserves prefix and machine");

    gbl_machine_dispose(&traced);
    gbl_machine_dispose(&plain);
}

static void test_swp_counter_headroom(void)
{
    gbl_machine machine = { 0 };
    gbl_trace_record records[4] = {
        word_swp_trace_sentinel, { 0 }, { 0 }, { 0 }
    };
    gbl_trace_buffer trace = { records, 4u, 1u, UINT64_C(30) };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    const bool prepared = prepare_word_swp_machine(&machine, TEST_SWP_ADDRESS);
    bool exact = false;

    if (prepared) {
        const gbl_run_options options = {
            .cycle_budget = 8u,
            .unit_limit = 1u,
            .category_mask = (uint32_t)GBL_TRACE_BUS,
            .trace_buffer = &trace
        };

        machine_set_synthetic_cpu_clock(
            &machine, UINT64_MAX - UINT64_C(8));
        machine.cpu.retired_instructions = UINT64_MAX - UINT64_C(1);
        exact = gbl_cpu_run(&machine, &options, &result) ==
                    GBL_RUN_STATUS_OK &&
                result.termination == GBL_RUN_PROGRESS &&
                result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                result.cycles == 8u && result.instructions == 1u &&
                result.bus_cycles == 8u && result.internal_cycles == 0u &&
                machine.master_cycles == UINT64_MAX &&
                machine.cpu.retired_instructions == UINT64_MAX &&
                machine.cpu.r0_7[1] == UINT32_C(0x11443322) &&
                machine.iwram[0x40u] == UINT8_C(0xD4) &&
                trace.count == 4u && trace.next_sequence == UINT64_C(33);
    }
    test_case(exact,
              "SWP retires at exact master-cycle and instruction-counter headroom");
    gbl_machine_dispose(&machine);

    test_case(swp_refusal_unchanged(
                  8u, 4u, UINT64_C(17), (uint32_t)GBL_TRACE_BUS,
                  UINT64_MAX - UINT64_C(7), 0u, GBL_RUN_STOPPED,
                  GBL_RUN_REASON_COUNTER_OVERFLOW),
              "SWP one-short master-cycle headroom refuses before bus effects");
    test_case(swp_refusal_unchanged(
                  8u, 4u, UINT64_C(17), (uint32_t)GBL_TRACE_BUS, 2u,
                  UINT64_MAX, GBL_RUN_STOPPED,
                  GBL_RUN_REASON_COUNTER_OVERFLOW),
              "SWP exhausted retirement counter refuses before bus effects");
}

typedef struct arm_multiply_signed_test_vector {
    const char *description;
    uint32_t opcode;
    uint32_t rm;
    uint32_t rs;
    uint32_t accumulator_low;
    uint32_t accumulator_high;
    uint32_t expected_low;
    uint32_t expected_high;
    uint32_t initial_flags;
    uint32_t expected_flags;
} arm_multiply_signed_test_vector;

typedef struct arm_multiply_timing_sample {
    uint32_t rs;
    uint8_t signed_m;
    uint8_t unsigned_m;
} arm_multiply_timing_sample;

typedef struct arm_multiply_timing_form {
    const char *name;
    uint32_t opcode;
    uint8_t extra_internal_cycles;
    bool long_multiply;
    bool signed_termination;
} arm_multiply_timing_form;

static const gbl_trace_record multiply_trace_sentinel = {
    .sequence = UINT64_C(91),
    .guest_cycle = UINT64_C(73),
    .category = GBL_TRACE_BUS,
    .instruction_address = UINT32_C(0x08000070),
    .opcode = UINT32_C(0xE1A00000),
    .address = UINT32_C(0x08000074),
    .value = UINT32_C(0x12345678),
    .width = 4u,
    .access_class = GBL_BUS_CLASS_SEQUENTIAL,
    .bus_outcome = GBL_BUS_OUTCOME_ROM,
    .exception_kind = GBL_EXCEPTION_NONE
};

static void prime_arm_instruction(gbl_machine *machine, uint32_t opcode,
                                  uint32_t cpsr)
{
    const uint32_t address = UINT32_C(0x08000000);

    machine->cpu.execution_address = address;
    machine->cpu.cpsr = (cpsr & ~UINT32_C(0x1F)) | TEST_CPSR_SYSTEM;
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        address, opcode, 4u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        address + UINT32_C(4), UINT32_C(0xE1A00000), 4u, true
    };
    machine->cpu.next_fetch_sequential = true;
    machine->cpu.stopped = false;
    machine->cpu.stop_reason = GBL_CPU_STOP_NONE;
}

static bool prepare_arm_multiply_machine(gbl_machine *machine,
                                         uint32_t opcode)
{
    uint8_t image[TEST_IMAGE_SIZE];

    make_program(image);
    if (!machine_load(machine, image)) {
        return false;
    }
    machine->cpu.r0_7[2] = UINT32_C(1);
    machine->cpu.r0_7[3] = UINT32_C(0x12345678);
    prime_arm_instruction(machine, opcode, 0u);
    return true;
}

static void test_multiply_signed_vectors(void)
{
    static const uint32_t nzcv = TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C |
                                 TEST_CPSR_V;
    static const arm_multiply_signed_test_vector vectors[] = {
        { "SMULLS sign-extends a high-bit operand into the upper product word",
          UINT32_C(0xE0D42391), UINT32_MAX, UINT32_C(3), 0u, 0u,
          UINT32_C(0xFFFFFFFD), UINT32_MAX,
          TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V,
          TEST_CPSR_N | TEST_CPSR_C | TEST_CPSR_V },
        { "SMULLS negative extreme times minus one yields positive 64-bit bits",
          UINT32_C(0xE0D42391), UINT32_C(0x80000000), UINT32_MAX, 0u, 0u,
          UINT32_C(0x80000000), 0u, nzcv, TEST_CPSR_C | TEST_CPSR_V },
        { "SMULLS negative extreme times one sign-extends into the high word",
          UINT32_C(0xE0D42391), UINT32_C(0x80000000), UINT32_C(1), 0u, 0u,
          UINT32_C(0x80000000), UINT32_MAX,
          TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V,
          TEST_CPSR_N | TEST_CPSR_C | TEST_CPSR_V },
        { "SMLALS accumulates a mixed-sign negative product as 64-bit bits",
          UINT32_C(0xE0F42391), UINT32_C(0xFFFFFFFE), UINT32_C(3), 0u, 0u,
          UINT32_C(0xFFFFFFFA), UINT32_MAX,
          TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V,
          TEST_CPSR_N | TEST_CPSR_C | TEST_CPSR_V },
        { "SMLALS wraps the full-width accumulator and sets Z on zero",
          UINT32_C(0xE0F42391), UINT32_C(1), UINT32_C(1), UINT32_MAX,
          UINT32_MAX, 0u, 0u, TEST_CPSR_N | TEST_CPSR_C | TEST_CPSR_V,
          TEST_CPSR_Z | TEST_CPSR_C | TEST_CPSR_V }
    };
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    bool loaded;
    size_t index;

    make_program(image);
    loaded = machine_load(&machine, image);
    for (index = 0u; index < sizeof(vectors) / sizeof(vectors[0]); ++index) {
        const arm_multiply_signed_test_vector *vector = &vectors[index];
        gbl_run_result result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        bool ran = false;

        machine.cpu.r0_7[1] = vector->rm;
        machine.cpu.r0_7[2] = vector->accumulator_low;
        machine.cpu.r0_7[3] = vector->rs;
        machine.cpu.r0_7[4] = vector->accumulator_high;
        if (loaded) {
            ran = run_arm_instruction(&machine, vector->opcode,
                                      vector->initial_flags, 16u, &result);
        }
        {
            const uint64_t expected_internal =
                (vector->opcode & (UINT32_C(1) << 21u)) != 0u
                    ? UINT64_C(3)
                    : UINT64_C(2);

            test_case(loaded && ran &&
                          result.termination == GBL_RUN_PROGRESS &&
                          result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                          result.instructions == 1u &&
                          result.bus_cycles == UINT64_C(6) &&
                          result.internal_cycles == expected_internal &&
                          result.cycles == UINT64_C(6) + expected_internal &&
                          machine.cpu.r0_7[2] == vector->expected_low &&
                          machine.cpu.r0_7[4] == vector->expected_high &&
                          (machine.cpu.cpsr & nzcv) == vector->expected_flags,
                      vector->description);
        }
    }
    gbl_machine_dispose(&machine);
}

static bool multiply_unpredictable_refused(uint32_t opcode)
{
    gbl_machine machine = { 0 };
    gbl_trace_record records[3];
    gbl_trace_record prior_records[3];
    gbl_trace_buffer trace = { records, 3u, 1u, UINT64_C(17) };
    gbl_run_result result = {
        GBL_RUN_PROGRESS, GBL_RUN_REASON_NONE, 73u, 91u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    const gbl_run_options options = {
        .cycle_budget = UINT64_C(16),
        .unit_limit = 1u,
        .category_mask = GBL_TRACE_CATEGORY_MASK,
        .trace_buffer = &trace
    };
    size_t index;
    bool valid;

    for (index = 0u; index < 3u; ++index) {
        records[index] = multiply_trace_sentinel;
        prior_records[index] = multiply_trace_sentinel;
    }
    if (!prepare_arm_multiply_machine(&machine, opcode)) {
        gbl_machine_dispose(&machine);
        return false;
    }
    {
        const gbl_machine before = machine;
        gbl_machine expected = before;
        const bool ran = gbl_cpu_run(&machine, &options, &result) ==
                         GBL_RUN_STATUS_OK;

        expected.cpu.stopped = true;
        expected.cpu.stop_reason = GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION;
        valid = ran && result.termination == GBL_RUN_STOPPED &&
                result.reason == GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION &&
                result.cycles == 0u && result.instructions == 0u &&
                machine.master_cycles == before.master_cycles &&
                machine.cpu.retired_instructions ==
                    before.cpu.retired_instructions &&
                gbl_test_canonical_equal(&expected, &machine) &&
                gbl_test_canonical_digest(&expected) ==
                    gbl_test_canonical_digest(&machine) &&
                gbl_test_same_instance_identity_equal(&before, &machine) &&
                trace.records == records && trace.capacity == 3u &&
                trace.count == 1u && trace.next_sequence == UINT64_C(17) &&
                trace_records_match(records, prior_records, 3u);
    }
    gbl_machine_dispose(&machine);
    return valid;
}

static void test_multiply_operand_restrictions(void)
{
    static const uint32_t nzcv = TEST_CPSR_N | TEST_CPSR_Z | TEST_CPSR_C |
                                 TEST_CPSR_V;
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    bool ran = false;

    make_program(image);
    loaded = machine_load(&machine, image);
    if (loaded) {
        machine.cpu.r0_7[1] = UINT32_C(5);
        machine.cpu.r0_7[3] = UINT32_C(7);
        prime_arm_instruction(&machine, UINT32_C(0xE0110391), nzcv);
        ran = run_units(&machine, UINT64_C(7), 1u, &result);
    }
    test_case(loaded && ran && result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.cycles == 7u && result.instructions == 1u &&
                  machine.cpu.r0_7[1] == UINT32_C(35) &&
                  machine.cpu.r0_7[3] == UINT32_C(7) &&
                  (machine.cpu.cpsr & nzcv) == (TEST_CPSR_C | TEST_CPSR_V),
              "MUL Rd=Rm uses snapshotted operands under project policy");
    gbl_machine_dispose(&machine);

    test_case(multiply_unpredictable_refused(UINT32_C(0xE01F0391)),
              "MUL R15 destination is refused before other effects");
    test_case(multiply_unpredictable_refused(UINT32_C(0xE0822391)),
              "UMULL equal high and low destinations are refused before effects");
}

static void test_multiply_timing_table(void)
{
    static const arm_multiply_timing_sample samples[] = {
        { 0u, 1u, 1u },
        { UINT32_C(0x000000FF), 1u, 1u },
        { UINT32_C(0x00000100), 2u, 2u },
        { UINT32_C(0x0000FFFF), 2u, 2u },
        { UINT32_C(0x00010000), 3u, 3u },
        { UINT32_C(0x00FFFFFF), 3u, 3u },
        { UINT32_C(0x01000000), 4u, 4u },
        { UINT32_C(0x80000000), 4u, 4u },
        { UINT32_C(0xFFFFFF00), 1u, 4u },
        { UINT32_MAX, 1u, 4u },
        { UINT32_C(0xFFFF0000), 2u, 4u },
        { UINT32_C(0xFF000000), 3u, 4u }
    };
    /* DDI0029G supplies the m thresholds. DDI0100I leaves short MUL/MLA's
     * signed-versus-unsigned termination type implementation-defined, so
     * this profile pins signed termination for those low-word operations;
     * long forms follow their explicit signed/unsigned opcode. */
    static const arm_multiply_timing_form forms[] = {
        { "MUL", UINT32_C(0xE0040392), 0u, false, true },
        { "MLA", UINT32_C(0xE0245392), 1u, false, true },
        { "UMULL", UINT32_C(0xE0854392), 1u, true, false },
        { "UMLAL", UINT32_C(0xE0A54392), 2u, true, false },
        { "SMULL", UINT32_C(0xE0C54392), 1u, true, true },
        { "SMLAL", UINT32_C(0xE0E54392), 2u, true, true }
    };
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    bool loaded;
    size_t form_index;

    make_program(image);
    loaded = machine_load(&machine, image);
    for (form_index = 0u;
         form_index < sizeof(forms) / sizeof(forms[0]); ++form_index) {
        size_t sample_index;

        for (sample_index = 0u;
             sample_index < sizeof(samples) / sizeof(samples[0]);
             ++sample_index) {
            const arm_multiply_timing_form *form = &forms[form_index];
            const arm_multiply_timing_sample *sample = &samples[sample_index];
            const uint8_t algorithm_cycles = form->signed_termination
                ? sample->signed_m
                : sample->unsigned_m;
            const uint64_t expected_cycles = UINT64_C(6) +
                (uint64_t)algorithm_cycles +
                (uint64_t)form->extra_internal_cycles;
            const uint64_t cycles_before = machine.master_cycles;
            const uint64_t retired_before =
                machine.cpu.retired_instructions;
            gbl_run_result result = {
                GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
            , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
            char description[112];
            bool ran = false;

            machine.cpu.r0_7[2] = 1u;
            machine.cpu.r0_7[3] = sample->rs;
            machine.cpu.r0_7[4] = 0u;
            machine.cpu.r0_7[5] = 0u;
            if (loaded) {
                ran = run_arm_instruction(&machine, form->opcode, 0u,
                                          expected_cycles, &result);
            }
            (void)snprintf(description, sizeof(description),
                           "%s timing boundary sample %u uses source m",
                           form->name, (unsigned int)sample_index);
            test_case(loaded && ran &&
                          result.termination == GBL_RUN_PROGRESS &&
                          result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                          result.cycles == expected_cycles &&
                          result.instructions == 1u &&
                          machine.master_cycles ==
                              cycles_before + expected_cycles &&
                          machine.cpu.retired_instructions ==
                              retired_before + UINT64_C(1) &&
                          machine.cpu.r0_7[4] == sample->rs &&
                          machine.cpu.r0_7[5] ==
                              (form->long_multiply &&
                                       form->signed_termination &&
                                       (sample->rs & TEST_CPSR_N) != 0u
                                   ? UINT32_MAX
                                   : 0u),
                      description);
        }
    }
    gbl_machine_dispose(&machine);
}

static bool multiply_refusal_unchanged(uint64_t cycle_budget,
                                       uint64_t master_cycles,
                                       uint64_t retired_instructions,
                                       size_t trace_capacity,
                                       uint64_t next_sequence,
                                       gbl_run_termination termination,
                                       gbl_run_reason reason)
{
    const uint32_t opcode = UINT32_C(0xE0E54392); /* SMLAL r4,r5,r2,r3 */
    gbl_machine machine = { 0 };
    gbl_trace_record records[3];
    gbl_trace_record prior_records[3];
    gbl_trace_buffer trace = { records, trace_capacity, 1u, next_sequence };
    gbl_run_result result = {
        GBL_RUN_PROGRESS, GBL_RUN_REASON_NONE, 73u, 91u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    const gbl_run_options options = {
        .cycle_budget = cycle_budget,
        .unit_limit = 1u,
        .category_mask = GBL_TRACE_CATEGORY_MASK,
        .trace_buffer = &trace
    };
    size_t index;
    bool valid;

    for (index = 0u; index < 3u; ++index) {
        records[index] = multiply_trace_sentinel;
        prior_records[index] = multiply_trace_sentinel;
    }
    if (!prepare_arm_multiply_machine(&machine, opcode)) {
        gbl_machine_dispose(&machine);
        return false;
    }
    machine_set_synthetic_cpu_clock(&machine, master_cycles);
    machine.cpu.retired_instructions = retired_instructions;
    {
        const gbl_machine before = machine;
        const gbl_trace_buffer before_trace = trace;
        const bool ran = gbl_cpu_run(&machine, &options, &result) ==
                         GBL_RUN_STATUS_OK;

        valid = ran && result.termination == termination &&
                result.reason == reason && result.cycles == 0u &&
                result.instructions == 0u &&
                trace.records == before_trace.records &&
                trace.capacity == before_trace.capacity &&
                trace.count == before_trace.count &&
                trace.next_sequence == before_trace.next_sequence &&
                trace_records_match(records, prior_records, 3u) &&
                gbl_test_canonical_equal(&before, &machine) &&
                gbl_test_canonical_digest(&before) ==
                    gbl_test_canonical_digest(&machine) &&
                gbl_test_same_instance_identity_equal(&before, &machine);
    }
    gbl_machine_dispose(&machine);
    return valid;
}

static bool multiply_exact_headroom(void)
{
    const uint32_t opcode = UINT32_C(0xE0E54392); /* SMLAL r4,r5,r2,r3 */
    const uint64_t cost = UINT64_C(12);
    gbl_machine machine = { 0 };
    gbl_trace_record records[3];
    gbl_trace_buffer trace = {
        records, 3u, 1u, UINT64_MAX - UINT64_C(2)
    };
    gbl_run_result result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    const gbl_run_options options = {
        .cycle_budget = cost,
        .unit_limit = 1u,
        .category_mask = GBL_TRACE_CATEGORY_MASK,
        .trace_buffer = &trace
    };
    size_t index;
    bool valid;

    for (index = 0u; index < 3u; ++index) {
        records[index] = multiply_trace_sentinel;
    }
    if (!prepare_arm_multiply_machine(&machine, opcode)) {
        gbl_machine_dispose(&machine);
        return false;
    }
    machine_set_synthetic_cpu_clock(&machine, UINT64_MAX - cost);
    machine.cpu.retired_instructions = UINT64_MAX - UINT64_C(1);
    {
        const bool ran = gbl_cpu_run(&machine, &options, &result) ==
                         GBL_RUN_STATUS_OK;

        valid = ran && result.termination == GBL_RUN_PROGRESS &&
                result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                result.cycles == cost && result.instructions == 1u &&
                machine.master_cycles == UINT64_MAX &&
                machine.cpu.retired_instructions == UINT64_MAX &&
                trace.records == records && trace.capacity == 3u &&
                trace.count == 3u && trace.next_sequence == UINT64_MAX &&
                records[0].sequence == multiply_trace_sentinel.sequence &&
                records[0].opcode == multiply_trace_sentinel.opcode &&
                records[1].sequence == UINT64_MAX - UINT64_C(2) &&
                records[1].category == GBL_TRACE_INSTRUCTION &&
                records[1].opcode == opcode &&
                records[2].sequence == UINT64_MAX - UINT64_C(1) &&
                records[2].category == GBL_TRACE_BUS &&
                records[2].opcode == opcode;
    }
    gbl_machine_dispose(&machine);
    return valid;
}

static void test_multiply_preflight_boundaries(void)
{
    const uint64_t cost = UINT64_C(12);

    test_case(multiply_exact_headroom(),
              "SMLAL exact-fit cycles, trace, sequence, and counters reach UINT64_MAX");
    test_case(multiply_refusal_unchanged(
                  cost - UINT64_C(1), 0u, 0u, 3u, UINT64_C(100),
                  GBL_RUN_TIMEOUT, GBL_RUN_REASON_CYCLE_BUDGET),
              "SMLAL one-short cycle budget preserves canonical state and trace buffer");
    test_case(multiply_refusal_unchanged(
                  cost, UINT64_MAX - cost + UINT64_C(1), 0u, 3u,
                  UINT64_C(100), GBL_RUN_STOPPED,
                  GBL_RUN_REASON_COUNTER_OVERFLOW),
              "SMLAL one-short master-cycle headroom refuses before effects");
    test_case(multiply_refusal_unchanged(
                  cost, 0u, UINT64_MAX, 3u, UINT64_C(100),
                  GBL_RUN_STOPPED, GBL_RUN_REASON_COUNTER_OVERFLOW),
              "SMLAL exhausted retired-instruction counter refuses before effects");
    test_case(multiply_refusal_unchanged(
                  cost, 0u, 0u, 2u, UINT64_C(100),
                  GBL_RUN_TRACE_OUTPUT_FULL,
                  GBL_RUN_REASON_TRACE_OUTPUT_FULL),
              "SMLAL one-short selected trace capacity preserves prefix and machine");
    test_case(multiply_refusal_unchanged(
                  cost, 0u, 0u, 3u, UINT64_MAX - UINT64_C(1),
                  GBL_RUN_TRACE_OUTPUT_FULL,
                  GBL_RUN_REASON_TRACE_OUTPUT_FULL),
              "SMLAL one-short trace sequence refuses before effects");
}

typedef struct cpu_maximum_reservation_case {
    const char *description;
    gbl_cpu_test_count_overflow count_overflow;
    uint64_t cycle_budget;
    uint64_t master_cycles;
    uint64_t retired_instructions;
    size_t trace_capacity;
    uint64_t next_sequence;
    bool expected_reserved;
    gbl_run_reason expected_reason;
    size_t expected_records;
} cpu_maximum_reservation_case;

static bool maximum_reservation_case_passes(
    const cpu_maximum_reservation_case *test)
{
    gbl_machine machine = { 0 };
    gbl_machine machine_before;
    gbl_trace_record records[20];
    gbl_trace_record records_before[20];
    gbl_trace_buffer trace;
    gbl_trace_buffer trace_before;
    gbl_run_options options;
    uint64_t cycle_cost = 0u;
    size_t required_records = 0u;
    gbl_run_reason reason = GBL_RUN_REASON_NONE;
    bool reserved;

    machine.initialized = true;
    machine.master_cycles = test->master_cycles;
    machine.open_bus = UINT32_C(0x13579BDF);
    machine.dispcnt = UINT16_C(0x1234);
    machine.cpu.cpsr = TEST_CPSR_SYSTEM;
    machine.cpu.retired_instructions = test->retired_instructions;
    memset(machine.ewram, 0xA5, sizeof(machine.ewram));
    memset(machine.iwram, 0x5A, sizeof(machine.iwram));
    machine_before = machine;

    memset(records, 0xA5, sizeof(records));
    memcpy(records_before, records, sizeof(records));
    memset(&trace, 0, sizeof(trace));
    trace.records = records;
    trace.capacity = test->trace_capacity;
    trace.count = 1u;
    trace.next_sequence = test->next_sequence;
    trace_before = trace;

    memset(&options, 0, sizeof(options));
    options.cycle_budget = test->cycle_budget;
    options.unit_limit = 1u;
    options.category_mask = GBL_TRACE_CATEGORY_MASK;
    options.trace_buffer = &trace;

    reserved = gbl_cpu_test_maximum_preflight(
        &machine, &options, test->count_overflow, &cycle_cost,
        &required_records, &reason);

    return reserved == test->expected_reserved &&
           reason == test->expected_reason && cycle_cost == UINT64_C(30) &&
           required_records == test->expected_records &&
           gbl_test_canonical_equal(&machine_before, &machine) &&
           gbl_test_canonical_digest(&machine_before) ==
               gbl_test_canonical_digest(&machine) &&
           gbl_test_same_instance_identity_equal(&machine_before, &machine) &&
           trace.records == trace_before.records &&
           trace.capacity == trace_before.capacity &&
           trace.count == trace_before.count &&
           trace.next_sequence == trace_before.next_sequence &&
           gbl_test_trace_equal(records, records_before,
                                 sizeof(records) / sizeof(records[0]));
}

static void test_maximum_unit_reservations(void)
{
    static const cpu_maximum_reservation_case cases[] = {
        { "maximum descriptor reserves exact cycle/counter/trace headroom",
          GBL_CPU_TEST_COUNT_VALID, 30u,
          UINT64_MAX - UINT64_C(30), UINT64_MAX - UINT64_C(1), 20u,
          UINT64_MAX - UINT64_C(30), true, GBL_RUN_REASON_NONE, 19u },
        { "maximum descriptor refuses one-short cycle budget unchanged",
          GBL_CPU_TEST_COUNT_VALID, 29u,
          UINT64_MAX - UINT64_C(30), UINT64_MAX - UINT64_C(1), 20u,
          UINT64_MAX - UINT64_C(30), false, GBL_RUN_REASON_CYCLE_BUDGET, 0u },
        { "maximum descriptor refuses one-short master-cycle headroom",
          GBL_CPU_TEST_COUNT_VALID, 30u,
          UINT64_MAX - UINT64_C(29), UINT64_MAX - UINT64_C(1), 20u,
          UINT64_MAX - UINT64_C(30), false,
          GBL_RUN_REASON_COUNTER_OVERFLOW, 0u },
        { "maximum descriptor refuses one-short retirement headroom",
          GBL_CPU_TEST_COUNT_VALID, 30u,
          UINT64_MAX - UINT64_C(30), UINT64_MAX, 20u,
          UINT64_MAX - UINT64_C(30), false,
          GBL_RUN_REASON_COUNTER_OVERFLOW, 0u },
        { "maximum descriptor refuses one-short trace capacity unchanged",
          GBL_CPU_TEST_COUNT_VALID, 30u,
          UINT64_MAX - UINT64_C(30), UINT64_MAX - UINT64_C(1), 19u,
          UINT64_MAX - UINT64_C(30), false,
          GBL_RUN_REASON_TRACE_OUTPUT_FULL, 19u },
        { "maximum descriptor refuses one-short trace sequence unchanged",
          GBL_CPU_TEST_COUNT_VALID, 30u,
          UINT64_MAX - UINT64_C(30), UINT64_MAX - UINT64_C(1), 20u,
          UINT64_MAX - UINT64_C(18), false,
          GBL_RUN_REASON_TRACE_OUTPUT_FULL, 19u },
        { "maximum descriptor rejects one-over fetch count unchanged",
          GBL_CPU_TEST_FETCH_COUNT_OVERFLOW, 30u,
          UINT64_MAX - UINT64_C(30), UINT64_MAX - UINT64_C(1), 20u,
          UINT64_MAX - UINT64_C(30), false,
          GBL_RUN_REASON_INVALID_CPU_STATE, 0u },
        { "maximum descriptor rejects one-over data count unchanged",
          GBL_CPU_TEST_DATA_COUNT_OVERFLOW, 30u,
          UINT64_MAX - UINT64_C(30), UINT64_MAX - UINT64_C(1), 20u,
          UINT64_MAX - UINT64_C(30), false,
          GBL_RUN_REASON_INVALID_CPU_STATE, 0u },
        { "maximum descriptor rejects one-over result count unchanged",
          GBL_CPU_TEST_RESULT_COUNT_OVERFLOW, 30u,
          UINT64_MAX - UINT64_C(30), UINT64_MAX - UINT64_C(1), 20u,
          UINT64_MAX - UINT64_C(30), false,
          GBL_RUN_REASON_INVALID_CPU_STATE, 0u },
        { "maximum descriptor rejects one-over register-effect count unchanged",
          GBL_CPU_TEST_REGISTER_EFFECT_COUNT_OVERFLOW, 30u,
          UINT64_MAX - UINT64_C(30), UINT64_MAX - UINT64_C(1), 20u,
          UINT64_MAX - UINT64_C(30), false,
          GBL_RUN_REASON_INVALID_CPU_STATE, 0u },
        { "maximum descriptor rejects one-over status-effect count unchanged",
          GBL_CPU_TEST_STATUS_EFFECT_COUNT_OVERFLOW, 30u,
          UINT64_MAX - UINT64_C(30), UINT64_MAX - UINT64_C(1), 20u,
          UINT64_MAX - UINT64_C(30), false,
          GBL_RUN_REASON_INVALID_CPU_STATE, 0u }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        test_case(maximum_reservation_case_passes(&cases[index]),
                  cases[index].description);
    }
}

static void test_trace_store_capacity(void)
{
    const gbl_trace_record prior = {
        UINT64_C(16), UINT64_C(3), GBL_TRACE_BUS,
        UINT32_C(0x08000040), UINT32_C(0xE1A00000),
        UINT32_C(0x08000044), UINT32_C(0xE1A01000), 4u,
        GBL_BUS_CLASS_SEQUENTIAL, GBL_BUS_OUTCOME_ROM, GBL_EXCEPTION_NONE,
        GBL_MACHINE_BUS_OWNER_CPU, GBL_DMA_STATUS_NONE, 0u, 0u, 0u, 0u,
        GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_CLASS_NONSEQUENTIAL, 0u, 0u,
        false, GBL_DMA_VALUE_PROVENANCE_NONE,
        GBL_DMA_RESULT_CLASSIFICATION_NONE, GBL_DMA_DISPUTE_NONE,
        GBL_HARDWARE_QUALIFICATION_UNSPECIFIED, 0u, 0u, 0u, 0u
    };
    gbl_trace_record short_records[4] = { prior, { 0 } };
    gbl_trace_record exact_records[4] = { prior, { 0 }, { 0 }, { 0 } };
    gbl_trace_buffer short_trace = { short_records, 3u, 1u, UINT64_C(17) };
    gbl_trace_buffer exact_trace = { exact_records, 4u, 1u, UINT64_C(17) };
    gbl_machine short_machine = { 0 };
    gbl_machine exact_machine = { 0 };
    gbl_run_result short_result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, UINT64_C(0xA5),
        UINT64_C(0x5A), UINT64_C(0xB6), UINT64_C(0xC7)
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    gbl_run_result exact_result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool short_loaded;
    bool exact_loaded;

    seed_trace_store_machine(&short_machine);
    seed_trace_store_machine(&exact_machine);
    short_loaded = short_machine.initialized && short_machine.rom != NULL;
    exact_loaded = exact_machine.initialized && exact_machine.rom != NULL;
    if (short_loaded) {
        const gbl_machine before = short_machine;
        const gbl_trace_record prior_before = short_records[0];
        const bool ran = run_traced_units(
            &short_machine, 7u, 1u, GBL_TRACE_CATEGORY_MASK,
            &short_trace, &short_result);

        test_case(ran &&
                      short_result.termination == GBL_RUN_TRACE_OUTPUT_FULL &&
                      short_result.reason ==
                          GBL_RUN_REASON_TRACE_OUTPUT_FULL &&
                      short_result.cycles == 0u &&
                      short_result.instructions == 0u &&
                      short_trace.count == 1u &&
                      short_trace.next_sequence == UINT64_C(17) &&
                      trace_record_is(&short_records[0], prior_before.sequence,
                                      prior_before.guest_cycle,
                                      prior_before.category,
                                      prior_before.instruction_address,
                                      prior_before.opcode, prior_before.address,
                                      prior_before.value, prior_before.width,
                                      prior_before.access_class,
                                      prior_before.bus_outcome,
                                      prior_before.exception_kind) &&
                      gbl_test_canonical_equal(&before, &short_machine) &&
                      gbl_test_canonical_digest(&before) ==
                          gbl_test_canonical_digest(&short_machine) &&
                      gbl_test_same_instance_identity_equal(&before,
                                                            &short_machine),
                  "one-short trace capacity preserves full machine and prior records");
    } else {
        test_case(false,
                  "one-short trace capacity preserves full machine and prior records");
    }

    if (exact_loaded) {
        const bool ran = run_traced_units(
            &exact_machine, 7u, 1u, GBL_TRACE_CATEGORY_MASK,
            &exact_trace, &exact_result);
        const uint8_t *ewram = exact_machine.ewram;

        test_case(ran && exact_result.termination == GBL_RUN_PROGRESS &&
                      exact_result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                      exact_result.cycles == 7u &&
                      exact_result.instructions == 1u &&
                      exact_trace.count == 4u &&
                      exact_trace.next_sequence == UINT64_C(20) &&
                      trace_record_is(&exact_records[0], UINT64_C(16), 3u,
                                      GBL_TRACE_BUS, UINT32_C(0x08000040),
                                      UINT32_C(0xE1A00000),
                                      UINT32_C(0x08000044),
                                      UINT32_C(0xE1A01000), 4u,
                                      GBL_BUS_CLASS_SEQUENTIAL,
                                      GBL_BUS_OUTCOME_ROM,
                                      GBL_EXCEPTION_NONE) &&
                      trace_record_is(&exact_records[1], UINT64_C(17), 0u,
                                      GBL_TRACE_INSTRUCTION,
                                      UINT32_C(0x08000000),
                                      UINT32_C(0xE5810000), 0u, 0u, 0u,
                                      GBL_BUS_CLASS_NONSEQUENTIAL,
                                      GBL_BUS_OUTCOME_NONE,
                                      GBL_EXCEPTION_NONE) &&
                      trace_record_is(&exact_records[2], UINT64_C(18), 1u,
                                      GBL_TRACE_BUS,
                                      UINT32_C(0x08000000),
                                      UINT32_C(0xE5810000),
                                      UINT32_C(0x02000000),
                                      0u, 4u,
                                      GBL_BUS_CLASS_NONSEQUENTIAL,
                                      GBL_BUS_OUTCOME_RAM,
                                      GBL_EXCEPTION_NONE) &&
                      trace_record_is(&exact_records[3], UINT64_C(19), 7u,
                                      GBL_TRACE_BUS,
                                      UINT32_C(0x08000000),
                                      UINT32_C(0xE5810000),
                                      UINT32_C(0x08000008), 0u, 4u,
                                      GBL_BUS_CLASS_SEQUENTIAL,
                                      GBL_BUS_OUTCOME_ROM,
                                      GBL_EXCEPTION_NONE) &&
                      ewram[0] == UINT8_C(0x78) &&
                      ewram[1] == UINT8_C(0x56) &&
                      ewram[2] == UINT8_C(0x34) &&
                      ewram[3] == UINT8_C(0x12),
                  "exact trace capacity records instruction, data and refill order");
    } else {
        test_case(false,
                  "exact trace capacity records instruction, data and refill order");
    }

    gbl_machine_dispose(&short_machine);
    gbl_machine_dispose(&exact_machine);
}

static void prime_trace_arm_instruction(gbl_machine *machine,
                                        uint32_t opcode)
{
    const uint32_t address = UINT32_C(0x08000000);

    machine->cpu.execution_address = address;
    machine->cpu.cpsr = TEST_CPSR_SYSTEM;
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        address, opcode, 4u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        address + UINT32_C(4), UINT32_C(0xE1A00000), 4u, true
    };
    machine->cpu.next_fetch_sequential = true;
}

static gbl_run_result trace_result_sentinel(void)
{
    const gbl_run_result sentinel = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, UINT64_C(0xA5),
        UINT64_C(0x5A), UINT64_C(0xB6), UINT64_C(0xC7)
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };

    return sentinel;
}

static bool trace_result_is_sentinel(const gbl_run_result *result)
{
    return result->termination == GBL_RUN_TIMEOUT &&
           result->reason == GBL_RUN_REASON_NONE &&
           result->cycles == UINT64_C(0xA5) &&
           result->instructions == UINT64_C(0x5A);
}

static void test_trace_refill_capacity(void)
{
    const gbl_trace_record prior = {
        UINT64_C(91), UINT64_C(73), GBL_TRACE_INSTRUCTION,
        UINT32_C(0x08000020), UINT32_C(0xE1A00000), 0u, 0u, 0u,
        GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_OUTCOME_NONE,
        GBL_EXCEPTION_NONE, GBL_MACHINE_BUS_OWNER_CPU, GBL_DMA_STATUS_NONE,
        0u, 0u, 0u, 0u, GBL_BUS_CLASS_NONSEQUENTIAL,
        GBL_BUS_CLASS_NONSEQUENTIAL, 0u, 0u, false,
        GBL_DMA_VALUE_PROVENANCE_NONE,
        GBL_DMA_RESULT_CLASSIFICATION_NONE, GBL_DMA_DISPUTE_NONE,
        GBL_HARDWARE_QUALIFICATION_UNSPECIFIED, 0u, 0u, 0u, 0u
    };
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_trace_record records[2] = { prior, { 0 } };
    gbl_trace_buffer trace = { records, 1u, 0u, UINT64_C(91) };
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;

    make_empty_image(image);
    write_word(image, 0u, UINT32_C(0xE1A00000));
    write_word(image, 4u, UINT32_C(0xE1A01000));
    loaded = machine_load(&machine, image);
    if (loaded) {
        const gbl_machine before = machine;
        const bool short_run = run_traced_units(
            &machine, 14u, 1u, (uint32_t)GBL_TRACE_BUS, &trace, &result);

        test_case(short_run &&
                      result.termination == GBL_RUN_TRACE_OUTPUT_FULL &&
                      result.reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL &&
                      result.cycles == 0u && result.instructions == 0u &&
                      trace.count == 0u &&
                      trace.next_sequence == UINT64_C(91) &&
                      trace_record_is(&records[0], prior.sequence,
                                      prior.guest_cycle, prior.category,
                                      prior.instruction_address, prior.opcode,
                                      prior.address, prior.value, prior.width,
                                      prior.access_class, prior.bus_outcome,
                                      prior.exception_kind) &&
                      gbl_test_canonical_equal(&before, &machine) &&
                      gbl_test_canonical_digest(&before) ==
                          gbl_test_canonical_digest(&machine),
                  "initial refill refuses one-short bus capacity without effects");
    } else {
        test_case(false,
                  "initial refill refuses one-short bus capacity without effects");
    }

    trace.capacity = 2u;
    if (loaded) {
        const bool exact_run = run_traced_units(
            &machine, 14u, 1u, (uint32_t)GBL_TRACE_BUS, &trace, &result);

        test_case(exact_run && result.termination == GBL_RUN_PROGRESS &&
                      result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                      result.cycles == 14u && result.instructions == 0u &&
                      trace.count == 2u &&
                      trace.next_sequence == UINT64_C(93) &&
                      trace_record_is(&records[0], UINT64_C(91), 8u,
                                      GBL_TRACE_BUS,
                                      UINT32_C(0x08000000), 0u,
                                      UINT32_C(0x08000000),
                                      UINT32_C(0xE1A00000), 4u,
                                      GBL_BUS_CLASS_NONSEQUENTIAL,
                                      GBL_BUS_OUTCOME_ROM,
                                      GBL_EXCEPTION_NONE) &&
                      trace_record_is(&records[1], UINT64_C(92), 14u,
                                      GBL_TRACE_BUS,
                                      UINT32_C(0x08000000), 0u,
                                      UINT32_C(0x08000004),
                                      UINT32_C(0xE1A01000), 4u,
                                      GBL_BUS_CLASS_SEQUENTIAL,
                                      GBL_BUS_OUTCOME_ROM,
                                      GBL_EXCEPTION_NONE),
                  "initial refill emits both real fetches at exact capacity");
    } else {
        test_case(false,
                  "initial refill emits both real fetches at exact capacity");
    }
    gbl_machine_dispose(&machine);
}

static void test_trace_category_masks(void)
{
    static const struct trace_mask_case {
        uint32_t mask;
        size_t expected_count;
        const char *description;
    } cases[] = {
        { 0u, 0u, "zero trace mask emits no records" },
        { (uint32_t)GBL_TRACE_INSTRUCTION, 1u,
          "instruction-only mask emits only the instruction" },
        { (uint32_t)GBL_TRACE_BUS, 2u,
          "bus-only mask emits only data and sequential fetch" },
        { (uint32_t)GBL_TRACE_EXCEPTION, 0u,
          "exception-only mask emits no phantom event" },
        { (uint32_t)(GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS), 3u,
          "instruction and bus mask preserve their order" },
        { (uint32_t)(GBL_TRACE_INSTRUCTION | GBL_TRACE_EXCEPTION), 1u,
          "instruction and exception mask excludes bus events" },
        { (uint32_t)(GBL_TRACE_BUS | GBL_TRACE_EXCEPTION), 2u,
          "bus and exception mask excludes instruction events" },
        { GBL_TRACE_CATEGORY_MASK, 3u,
          "all trace categories emit their selected events" }
    };
    size_t case_index;

    for (case_index = 0u;
         case_index < sizeof(cases) / sizeof(cases[0]); ++case_index) {
        gbl_trace_record records[3] = { { 0 } };
        gbl_trace_buffer trace = { records, 3u, 0u, 0u };
        gbl_machine machine = { 0 };
        gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        gbl_trace_buffer *trace_pointer =
            cases[case_index].mask == 0u ? NULL : &trace;
        bool loaded;
        bool ran;
        bool categories_match = true;
        size_t record_index;
        size_t expected_index = 0u;

        seed_trace_store_machine(&machine);
        loaded = machine.initialized && machine.rom != NULL;
        ran = loaded && run_traced_units(
            &machine, 7u, 1u, cases[case_index].mask, trace_pointer, &result);
        if ((cases[case_index].mask & (uint32_t)GBL_TRACE_INSTRUCTION) != 0u) {
            categories_match = trace.count > expected_index &&
                records[expected_index].category == GBL_TRACE_INSTRUCTION;
            expected_index++;
        }
        if ((cases[case_index].mask & (uint32_t)GBL_TRACE_BUS) != 0u) {
            categories_match = categories_match &&
                trace.count >= expected_index + 2u &&
                records[expected_index].category == GBL_TRACE_BUS &&
                records[expected_index + 1u].category == GBL_TRACE_BUS;
            expected_index += 2u;
        }
        for (record_index = 0u; record_index < trace.count; ++record_index) {
            if ((cases[case_index].mask &
                 (uint32_t)records[record_index].category) == 0u ||
                records[record_index].sequence != (uint64_t)record_index) {
                categories_match = false;
            }
        }
        test_case(ran && result.termination == GBL_RUN_PROGRESS &&
                      result.cycles == 7u &&
                      trace.count == cases[case_index].expected_count &&
                      trace.next_sequence ==
                          (uint64_t)cases[case_index].expected_count &&
                      categories_match &&
                      (trace_pointer != NULL ||
                       (trace.count == 0u && trace.next_sequence == 0u)),
                  cases[case_index].description);
        gbl_machine_dispose(&machine);
    }
}

static void test_trace_control_flow(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_trace_record records[3] = { { 0 } };
    gbl_trace_buffer trace = { records, 3u, 0u, 0u };
    gbl_machine branch_machine = { 0 };
    gbl_run_result branch_result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool branch_loaded;
    bool branch_ran;

    make_empty_image(image);
    write_word(image, 0u, UINT32_C(0xEA000002));
    write_word(image, 0x10u, UINT32_C(0xE1A00000));
    write_word(image, 0x14u, UINT32_C(0xE1A01000));
    branch_loaded = machine_load(&branch_machine, image);
    if (branch_loaded) {
        prime_trace_arm_instruction(&branch_machine, UINT32_C(0xEA000002));
    }
    branch_ran = branch_loaded && run_traced_units(
        &branch_machine, 14u, 1u, GBL_TRACE_CATEGORY_MASK, &trace,
        &branch_result);
    test_case(branch_ran && branch_result.termination == GBL_RUN_PROGRESS &&
                  branch_result.cycles == 14u &&
                  branch_machine.cpu.execution_address ==
                      UINT32_C(0x08000010) &&
                  trace.count == 3u &&
                  trace_record_is(&records[0], 0u, 0u,
                                  GBL_TRACE_INSTRUCTION,
                                  UINT32_C(0x08000000),
                                  UINT32_C(0xEA000002), 0u, 0u, 0u,
                                  GBL_BUS_CLASS_NONSEQUENTIAL,
                                  GBL_BUS_OUTCOME_NONE,
                                  GBL_EXCEPTION_NONE) &&
                  trace_record_is(&records[1], 1u, 8u, GBL_TRACE_BUS,
                                  UINT32_C(0x08000000),
                                  UINT32_C(0xEA000002),
                                  UINT32_C(0x08000010),
                                  UINT32_C(0xE1A00000), 4u,
                                  GBL_BUS_CLASS_NONSEQUENTIAL,
                                  GBL_BUS_OUTCOME_ROM,
                                  GBL_EXCEPTION_NONE) &&
                  trace_record_is(&records[2], 2u, 14u, GBL_TRACE_BUS,
                                  UINT32_C(0x08000000),
                                  UINT32_C(0xEA000002),
                                  UINT32_C(0x08000014),
                                  UINT32_C(0xE1A01000), 4u,
                                  GBL_BUS_CLASS_SEQUENTIAL,
                                  GBL_BUS_OUTCOME_ROM,
                                  GBL_EXCEPTION_NONE),
              "branch instruction precedes both real refill reads");
    gbl_machine_dispose(&branch_machine);

    {
        gbl_trace_record bx_records[3] = { { 0 } };
        gbl_trace_buffer bx_trace = { bx_records, 3u, 0u, 0u };
        gbl_machine bx_machine = { 0 };
        gbl_run_result bx_result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        bool bx_loaded;
        bool bx_ran;

        make_empty_image(image);
        write_halfword(image, 0x10u, UINT16_C(0x2001));
        write_halfword(image, 0x12u, UINT16_C(0x2102));
        bx_loaded = machine_load(&bx_machine, image);
        if (bx_loaded) {
            prime_trace_arm_instruction(&bx_machine,
                                        UINT32_C(0xE12FFF10));
            bx_machine.cpu.r0_7[0] = UINT32_C(0x08000011);
        }
        bx_ran = bx_loaded && run_traced_units(
            &bx_machine, 8u, 1u, GBL_TRACE_CATEGORY_MASK, &bx_trace,
            &bx_result);
        test_case(bx_ran && bx_result.termination == GBL_RUN_PROGRESS &&
                      bx_result.cycles == 8u && bx_trace.count == 3u &&
                      bx_machine.cpu.execution_address ==
                          UINT32_C(0x08000010) &&
                      (bx_machine.cpu.cpsr & UINT32_C(0x20)) != 0u &&
                      trace_record_is(&bx_records[0], 0u, 0u,
                                      GBL_TRACE_INSTRUCTION,
                                      UINT32_C(0x08000000),
                                      UINT32_C(0xE12FFF10), 0u, 0u, 0u,
                                      GBL_BUS_CLASS_NONSEQUENTIAL,
                                      GBL_BUS_OUTCOME_NONE,
                                      GBL_EXCEPTION_NONE) &&
                      trace_record_is(&bx_records[1], 1u, 5u, GBL_TRACE_BUS,
                                      UINT32_C(0x08000000),
                                      UINT32_C(0xE12FFF10),
                                      UINT32_C(0x08000010),
                                      UINT32_C(0x2001), 2u,
                                      GBL_BUS_CLASS_NONSEQUENTIAL,
                                      GBL_BUS_OUTCOME_ROM,
                                      GBL_EXCEPTION_NONE) &&
                      trace_record_is(&bx_records[2], 2u, 8u, GBL_TRACE_BUS,
                                      UINT32_C(0x08000000),
                                      UINT32_C(0xE12FFF10),
                                      UINT32_C(0x08000012),
                                      UINT32_C(0x2102), 2u,
                                      GBL_BUS_CLASS_SEQUENTIAL,
                                      GBL_BUS_OUTCOME_ROM,
                                      GBL_EXCEPTION_NONE),
                  "BX state switch records two halfword refill reads");
        gbl_machine_dispose(&bx_machine);
    }

    {
        gbl_trace_record load_records[3] = { { 0 } };
        gbl_trace_buffer load_trace = { load_records, 3u, 0u, 0u };
        gbl_machine load_machine = { 0 };
        gbl_run_result load_result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        bool load_loaded;
        bool load_ran;

        make_empty_image(image);
        write_word(image, 0u, UINT32_C(0xE5912000));
        load_loaded = machine_load(&load_machine, image);
        if (load_loaded) {
            prime_trace_arm_instruction(&load_machine,
                                        UINT32_C(0xE5912000));
            load_machine.cpu.r0_7[1] = UINT32_C(0x02000000);
            load_machine.ewram[0] = UINT8_C(0x78);
            load_machine.ewram[1] = UINT8_C(0x56);
            load_machine.ewram[2] = UINT8_C(0x34);
            load_machine.ewram[3] = UINT8_C(0x12);
        }
        load_ran = load_loaded && run_traced_units(
            &load_machine, 7u, 1u, GBL_TRACE_CATEGORY_MASK, &load_trace,
            &load_result);
        test_case(load_ran &&
                      load_result.termination == GBL_RUN_PROGRESS &&
                      load_result.cycles == 7u &&
                      load_result.instructions == 1u &&
                      load_machine.cpu.r0_7[2] == UINT32_C(0x12345678) &&
                      load_trace.count == 3u &&
                      trace_record_is(&load_records[0], 0u, 0u,
                                      GBL_TRACE_INSTRUCTION,
                                      UINT32_C(0x08000000),
                                      UINT32_C(0xE5912000), 0u, 0u, 0u,
                                      GBL_BUS_CLASS_NONSEQUENTIAL,
                                      GBL_BUS_OUTCOME_NONE,
                                      GBL_EXCEPTION_NONE) &&
                      trace_record_is(&load_records[1], 1u, 1u,
                                      GBL_TRACE_BUS,
                                      UINT32_C(0x08000000),
                                      UINT32_C(0xE5912000),
                                      UINT32_C(0x02000000),
                                      UINT32_C(0x12345678), 4u,
                                      GBL_BUS_CLASS_NONSEQUENTIAL,
                                      GBL_BUS_OUTCOME_RAM,
                                      GBL_EXCEPTION_NONE) &&
                      trace_record_is(&load_records[2], 2u, 7u,
                                      GBL_TRACE_BUS,
                                      UINT32_C(0x08000000),
                                      UINT32_C(0xE5912000),
                                      UINT32_C(0x08000008), 0u, 4u,
                                      GBL_BUS_CLASS_SEQUENTIAL,
                                      GBL_BUS_OUTCOME_ROM,
                                      GBL_EXCEPTION_NONE),
                  "load trace records the real read value and refill order");
        gbl_machine_dispose(&load_machine);
    }
}

static void test_trace_exception_order(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_trace_record records[2] = { { 0 } };
    gbl_trace_buffer trace = { records, 2u, 0u, 0u };
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;
    bool ran;

    make_empty_image(image);
    write_word(image, 0u, UINT32_C(0xEF000000));
    loaded = machine_load(&machine, image);
    if (loaded) {
        prime_trace_arm_instruction(&machine, UINT32_C(0xEF000000));
    }
    ran = loaded && run_traced_units(
        &machine, 1u, 1u, GBL_TRACE_CATEGORY_MASK, &trace, &result);
    test_case(ran && result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.cycles == 1u && result.instructions == 1u &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_SWI_NO_BIOS &&
                  trace.count == 2u &&
                  trace_record_is(&records[0], 0u, 0u,
                                  GBL_TRACE_INSTRUCTION,
                                  UINT32_C(0x08000000),
                                  UINT32_C(0xEF000000), 0u, 0u, 0u,
                                  GBL_BUS_CLASS_NONSEQUENTIAL,
                                  GBL_BUS_OUTCOME_NONE,
                                  GBL_EXCEPTION_NONE) &&
                  trace_record_is(&records[1], 1u, 1u,
                                  GBL_TRACE_EXCEPTION,
                                  UINT32_C(0x08000000),
                                  UINT32_C(0xEF000000), 0u, 0u, 0u,
                                  GBL_BUS_CLASS_NONSEQUENTIAL,
                                  GBL_BUS_OUTCOME_NONE, GBL_EXCEPTION_SWI),
              "exception record follows entry cycle without vector fetch");
    gbl_machine_dispose(&machine);
}

static void test_trace_after_mailbox_pass(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result completed = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    gbl_trace_buffer trace = { NULL, 0u, 0u, 0u };
    gbl_run_result exhausted = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    gbl_mailbox_result mailbox;
    bool loaded;
    bool completed_run;
    bool exhausted_run;

    make_mailbox_guest(image, GBL_MAILBOX_STATE_PASS,
                       TEST_MAILBOX_PASS_CASE);
    loaded = machine_load(&machine, image);
    completed_run = loaded && run_units(&machine, 512u, 0u, &completed);
    mailbox = loaded ? gbl_mailbox_read(&machine)
                     : (gbl_mailbox_result){ GBL_MAILBOX_MALFORMED, 0u };
    if (loaded) {
        const gbl_machine before = machine;

        exhausted_run = run_traced_units(
            &machine, 7u, 1u, (uint32_t)GBL_TRACE_INSTRUCTION, &trace,
            &exhausted);
        test_case(completed_run && mailbox.status == GBL_MAILBOX_PASS &&
                      mailbox.case_id == TEST_MAILBOX_PASS_CASE &&
                      exhausted_run &&
                      exhausted.termination == GBL_RUN_TRACE_OUTPUT_FULL &&
                      exhausted.reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL &&
                      exhausted.cycles == 0u && exhausted.instructions == 0u &&
                      gbl_mailbox_read(&machine).status == GBL_MAILBOX_PASS &&
                      gbl_mailbox_read(&machine).case_id ==
                          TEST_MAILBOX_PASS_CASE &&
                      gbl_test_canonical_equal(&before, &machine) &&
                      trace.count == 0u && trace.next_sequence == 0u,
                  "trace exhaustion stays visible after a complete PASS mailbox");
    } else {
        test_case(false,
                  "trace exhaustion stays visible after a complete PASS mailbox");
    }
    gbl_machine_dispose(&machine);
}

static void test_trace_invalid_options(void)
{
    const gbl_trace_record marker = {
        UINT64_C(33), UINT64_C(29), GBL_TRACE_BUS,
        UINT32_C(0x08000020), UINT32_C(0xE1A00000),
        UINT32_C(0x08000024), UINT32_C(0xE1A01000), 4u,
        GBL_BUS_CLASS_SEQUENTIAL, GBL_BUS_OUTCOME_ROM, GBL_EXCEPTION_NONE,
        GBL_MACHINE_BUS_OWNER_CPU, GBL_DMA_STATUS_NONE, 0u, 0u, 0u, 0u,
        GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_CLASS_NONSEQUENTIAL, 0u, 0u,
        false, GBL_DMA_VALUE_PROVENANCE_NONE,
        GBL_DMA_RESULT_CLASSIFICATION_NONE, GBL_DMA_DISPUTE_NONE,
        GBL_HARDWARE_QUALIFICATION_UNSPECIFIED, 0u, 0u, 0u, 0u
    };
    gbl_trace_record records[2] = { marker, marker };
    gbl_trace_buffer trace = { records, 2u, 1u, UINT64_C(34) };
    gbl_machine machine = { 0 };
    gbl_run_options options = {
        .cycle_budget = 2u,
        .unit_limit = 1u,
        .category_mask = (uint32_t)GBL_TRACE_INSTRUCTION,
        .trace_buffer = &trace
    };
    gbl_run_result result = trace_result_sentinel();
    bool loaded;

    seed_trace_store_machine(&machine);
    loaded = machine.initialized && machine.rom != NULL;
    if (loaded) {
        const gbl_machine before = machine;
        bool valid;

        options.category_mask = UINT32_C(0x80000000);
        result = trace_result_sentinel();
        valid = gbl_cpu_run(&machine, &options, &result) ==
                    GBL_RUN_STATUS_INVALID_ARGUMENT &&
                trace_result_is_sentinel(&result) &&
                gbl_test_canonical_equal(&before, &machine) &&
                trace.count == 1u && trace.next_sequence == UINT64_C(34) &&
                trace_record_is(&records[0], marker.sequence,
                                marker.guest_cycle, marker.category,
                                marker.instruction_address, marker.opcode,
                                marker.address, marker.value, marker.width,
                                marker.access_class, marker.bus_outcome,
                                marker.exception_kind);
        test_case(valid, "unknown trace category mask is refused before effects");

        options.category_mask = (uint32_t)GBL_TRACE_INSTRUCTION;
        options.trace_buffer = NULL;
        result = trace_result_sentinel();
        valid = gbl_cpu_run(&machine, &options, &result) ==
                    GBL_RUN_STATUS_INVALID_ARGUMENT &&
                trace_result_is_sentinel(&result) &&
                gbl_test_canonical_equal(&before, &machine);
        test_case(valid, "selected trace category requires a buffer");

        options.trace_buffer = &trace;
        trace.capacity = 0u;
        trace.count = 1u;
        result = trace_result_sentinel();
        valid = gbl_cpu_run(&machine, &options, &result) ==
                    GBL_RUN_STATUS_INVALID_ARGUMENT &&
                trace_result_is_sentinel(&result) &&
                gbl_test_canonical_equal(&before, &machine) &&
                trace.count == 1u;
        test_case(valid, "trace count above capacity is refused unchanged");

        trace.records = NULL;
        trace.capacity = 1u;
        trace.count = 0u;
        result = trace_result_sentinel();
        valid = gbl_cpu_run(&machine, &options, &result) ==
                    GBL_RUN_STATUS_INVALID_ARGUMENT &&
                trace_result_is_sentinel(&result) &&
                gbl_test_canonical_equal(&before, &machine) &&
                trace.count == 0u;
        test_case(valid, "null trace storage with positive capacity is refused");

        trace.records = (gbl_trace_record *)(uintptr_t)1u;
        trace.capacity = SIZE_MAX / sizeof(*trace.records) + 1u;
        result = trace_result_sentinel();
        valid = gbl_cpu_run(&machine, &options, &result) ==
                    GBL_RUN_STATUS_INVALID_ARGUMENT &&
                trace_result_is_sentinel(&result) &&
                gbl_test_canonical_equal(&before, &machine);
        test_case(valid, "trace extent multiplication overflow is refused");

        trace.records = (gbl_trace_record *)(uintptr_t)(
            UINTPTR_MAX - sizeof(*trace.records) + 1u);
        trace.capacity = 1u;
        trace.count = 0u;
        result = trace_result_sentinel();
        valid = gbl_cpu_run(&machine, &options, &result) ==
                    GBL_RUN_STATUS_INVALID_ARGUMENT &&
                trace_result_is_sentinel(&result) &&
                gbl_test_canonical_equal(&before, &machine) &&
                trace.count == 0u;
        test_case(valid, "trace pointer extent wrap is refused before effects");

        trace.records = (gbl_trace_record *)(void *)&machine;
        trace.capacity = 1u;
        trace.count = 0u;
        result = trace_result_sentinel();
        valid = gbl_cpu_run(&machine, &options, &result) ==
                    GBL_RUN_STATUS_INVALID_ARGUMENT &&
                trace_result_is_sentinel(&result) &&
                gbl_test_canonical_equal(&before, &machine);
        test_case(valid, "trace records may not alias canonical machine storage");

        options.trace_buffer = (gbl_trace_buffer *)(void *)&machine;
        result = trace_result_sentinel();
        valid = gbl_cpu_run(&machine, &options, &result) ==
                    GBL_RUN_STATUS_INVALID_ARGUMENT &&
                trace_result_is_sentinel(&result) &&
                gbl_test_canonical_equal(&before, &machine);
        test_case(valid, "trace buffer object may not alias machine storage");

        options.trace_buffer = &trace;
        trace.records = (gbl_trace_record *)(void *)&options;
        result = trace_result_sentinel();
        valid = gbl_cpu_run(&machine, &options, &result) ==
                    GBL_RUN_STATUS_INVALID_ARGUMENT &&
                trace_result_is_sentinel(&result) &&
                gbl_test_canonical_equal(&before, &machine);
        trace.records = (gbl_trace_record *)(void *)&result;
        result = trace_result_sentinel();
        valid = valid &&
                gbl_cpu_run(&machine, &options, &result) ==
                    GBL_RUN_STATUS_INVALID_ARGUMENT &&
                trace_result_is_sentinel(&result) &&
                gbl_test_canonical_equal(&before, &machine);
        test_case(valid, "trace record storage may not alias options or result");
    } else {
        test_case(false, "unknown trace category mask is refused before effects");
        test_case(false, "selected trace category requires a buffer");
        test_case(false, "trace count above capacity is refused unchanged");
        test_case(false, "null trace storage with positive capacity is refused");
        test_case(false, "trace extent multiplication overflow is refused");
        test_case(false, "trace pointer extent wrap is refused before effects");
        test_case(false, "trace records may not alias canonical machine storage");
        test_case(false, "trace buffer object may not alias machine storage");
        test_case(false, "trace record storage may not alias options or result");
    }
    gbl_machine_dispose(&machine);
}

static void test_trace_sequence_and_untraced_parity(void)
{
    const gbl_trace_record marker = {
        UINT64_C(3), UINT64_C(2), GBL_TRACE_INSTRUCTION,
        UINT32_C(0x08000020), UINT32_C(0xE1A00000), 0u, 0u, 0u,
        GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_OUTCOME_NONE,
        GBL_EXCEPTION_NONE, GBL_MACHINE_BUS_OWNER_CPU, GBL_DMA_STATUS_NONE,
        0u, 0u, 0u, 0u, GBL_BUS_CLASS_NONSEQUENTIAL,
        GBL_BUS_CLASS_NONSEQUENTIAL, 0u, 0u, false,
        GBL_DMA_VALUE_PROVENANCE_NONE,
        GBL_DMA_RESULT_CLASSIFICATION_NONE, GBL_DMA_DISPUTE_NONE,
        GBL_HARDWARE_QUALIFICATION_UNSPECIFIED, 0u, 0u, 0u, 0u
    };
    gbl_trace_record records[2] = { marker, { 0 } };
    gbl_trace_buffer trace = { records, 2u, 0u, UINT64_MAX };
    gbl_machine exhausted_machine = { 0 };
    gbl_run_result exhausted = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool loaded;

    seed_trace_store_machine(&exhausted_machine);
    loaded = exhausted_machine.initialized && exhausted_machine.rom != NULL;
    if (loaded) {
        const gbl_machine before = exhausted_machine;
        const bool ran = run_traced_units(
            &exhausted_machine, 7u, 1u,
            (uint32_t)GBL_TRACE_INSTRUCTION, &trace, &exhausted);

        test_case(ran &&
                      exhausted.termination == GBL_RUN_TRACE_OUTPUT_FULL &&
                      exhausted.reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL &&
                      exhausted.cycles == 0u && exhausted.instructions == 0u &&
                      trace.count == 0u && trace.next_sequence == UINT64_MAX &&
                      trace_record_is(&records[0], marker.sequence,
                                      marker.guest_cycle, marker.category,
                                      marker.instruction_address, marker.opcode,
                                      marker.address, marker.value, marker.width,
                                      marker.access_class, marker.bus_outcome,
                                      marker.exception_kind) &&
                      gbl_test_canonical_equal(&before, &exhausted_machine),
                  "sequence overflow refuses the whole instruction unit");
    } else {
        test_case(false,
                  "sequence overflow refuses the whole instruction unit");
    }
    gbl_machine_dispose(&exhausted_machine);

    {
        gbl_machine traced = { 0 };
        gbl_machine plain = { 0 };
        gbl_trace_buffer ignored = { NULL, 0u, 0u, UINT64_MAX };
        gbl_run_result traced_result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        gbl_run_result plain_result = {
            GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
        , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
        bool traced_loaded;
        bool plain_loaded;
        bool traced_ran;
        bool plain_ran;

        seed_trace_store_machine(&traced);
        seed_trace_store_machine(&plain);
        traced_loaded = traced.initialized && traced.rom != NULL;
        plain_loaded = plain.initialized && plain.rom != NULL;
        traced_ran = traced_loaded && run_traced_units(
            &traced, 7u, 1u, 0u, &ignored, &traced_result);
        plain_ran = plain_loaded && run_units(&plain, 7u, 1u, &plain_result);
        test_case(traced_ran && plain_ran &&
                      traced_result.termination == plain_result.termination &&
                      traced_result.reason == plain_result.reason &&
                      traced_result.cycles == plain_result.cycles &&
                      traced_result.instructions == plain_result.instructions &&
                      gbl_test_canonical_equal(&traced, &plain) &&
                      gbl_test_canonical_digest(&traced) ==
                          gbl_test_canonical_digest(&plain) &&
                      ignored.count == 0u &&
                      ignored.next_sequence == UINT64_MAX,
                  "zero mask matches untraced execution without sequence overflow");
        gbl_machine_dispose(&traced);
        gbl_machine_dispose(&plain);
    }
}

static void test_trace_unit_limit(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_trace_record records[32] = { { 0 } };
    gbl_trace_buffer trace = { records, 32u, 0u, 0u };
    gbl_machine traced = { 0 };
    gbl_machine plain = { 0 };
    gbl_run_result traced_result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    gbl_run_result plain_result = {
        GBL_RUN_TIMEOUT, GBL_RUN_REASON_NONE, 0u, 0u, 0u, 0u
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool traced_loaded;
    bool plain_loaded;
    bool traced_ran;
    bool plain_ran;

    make_empty_image(image);
    write_word(image, 0u, UINT32_C(0xE5810000));
    write_word(image, 4u, UINT32_C(0xE1A02000));
    write_word(image, 8u, UINT32_C(0xE1A03000));
    traced_loaded = machine_load(&traced, image);
    plain_loaded = machine_load(&plain, image);
    if (traced_loaded) {
        prime_trace_arm_instruction(&traced, UINT32_C(0xE5810000));
        traced.cpu.r0_7[0] = UINT32_C(0x12345678);
        traced.cpu.r0_7[1] = UINT32_C(0x02000000);
    }
    if (plain_loaded) {
        prime_trace_arm_instruction(&plain, UINT32_C(0xE5810000));
        plain.cpu.r0_7[0] = UINT32_C(0x12345678);
        plain.cpu.r0_7[1] = UINT32_C(0x02000000);
    }
    traced_ran = traced_loaded && run_traced_units(
        &traced, 7u, 1u, GBL_TRACE_CATEGORY_MASK, &trace, &traced_result);
    plain_ran = plain_loaded && run_units(&plain, 7u, 1u, &plain_result);
    test_case(traced_ran && plain_ran &&
                  traced_result.termination == GBL_RUN_PROGRESS &&
                  traced_result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  traced_result.cycles == 7u &&
                  traced_result.instructions == 1u && trace.count == 3u &&
                  gbl_test_canonical_equal(&traced, &plain) &&
                  gbl_test_canonical_digest(&traced) ==
                      gbl_test_canonical_digest(&plain),
              "unit limit stops after one instruction despite spare cycle budget");
    gbl_machine_dispose(&traced);
    gbl_machine_dispose(&plain);
}

/* DDI0100I A7 BL: H=0 writes signed high offset + visible PC to LR;
 * H=1 uses the current architectural LR, then links (next address | 1).
 * Literal expectations deliberately do not reuse the interpreter's helpers. */
static void test_thumb_bl_halves(void)
{
    static const struct {
        uint16_t opcode;
        uint32_t lr;
        uint32_t expected_lr;
        uint32_t expected_pc;
    } cases[] = {
        { 0xF000u, 0xDEADBEEFu, 0x08000004u, 0x08000002u },
        { 0xF3FFu, 0xDEADBEEFu, 0x083FF004u, 0x08000002u },
        { 0xF400u, 0xDEADBEEFu, 0x07C00004u, 0x08000002u },
        { 0xF7FFu, 0xDEADBEEFu, 0x07FFF004u, 0x08000002u },
        { 0xF800u, 0x03000021u, 0x08000003u, 0x03000020u },
        { 0xFFFFu, 0x02FFF022u, 0x08000003u, 0x03000020u },
        { 0xF801u, 0x0300001Eu, 0x08000003u, 0x03000020u },
        { 0xFFFFu, 0xFFFFFFF0u, 0x08000003u, 0x00000FEEu }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        gbl_trace_record records[3];
        gbl_trace_buffer trace = { records, 3u, 0u, 71u };
        const bool suffix = index >= 4u;
        const uint64_t cost = suffix ? 2u : 3u;
        bool valid = prepare_thumb_transfer(&machine, cases[index].opcode,
                                            UINT32_C(0x08000000), image);
        char description[128];

        if (valid) {
            machine.cpu.cpsr = UINT32_C(0xB0000031); /* FIQ, Thumb, NZCV */
            machine.cpu.fiq_r8_14[6] = cases[index].lr;
            write_halfword(machine.iwram, 0x20u, UINT16_C(0x2742));
            write_halfword(machine.iwram, 0x22u, UINT16_C(0x46C0));
            valid = run_traced_units(&machine, cost, 1u,
                        GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS, &trace, &result) &&
                result.termination == GBL_RUN_PROGRESS &&
                result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                result.instructions == 1u && result.cycles == cost &&
                machine.master_cycles == 19u + cost &&
                machine.cpu.retired_instructions == UINT64_C(0x12345678A) &&
                machine.cpu.execution_address == cases[index].expected_pc &&
                machine.cpu.fiq_r8_14[6] == cases[index].expected_lr &&
                machine.cpu.usr_r8_14[6] == UINT32_C(0x22000006) &&
                machine.cpu.cpsr == UINT32_C(0xB0000031) &&
                trace.count == (suffix ? 3u : 2u) &&
                records[0].category == GBL_TRACE_INSTRUCTION &&
                records[0].instruction_address == UINT32_C(0x08000000) &&
                records[0].opcode == cases[index].opcode &&
                records[0].sequence == 71u &&
                records[1].address == (suffix ? cases[index].expected_pc
                                                     : UINT32_C(0x08000004)) &&
                records[1].width == 2u &&
                records[1].access_class == (suffix ? GBL_BUS_CLASS_NONSEQUENTIAL
                                                   : GBL_BUS_CLASS_SEQUENTIAL);
            if (suffix) {
                valid = valid && records[2].address ==
                    cases[index].expected_pc + 2u &&
                    records[2].access_class == GBL_BUS_CLASS_SEQUENTIAL;
            }
            if (suffix && index < 7u) {
                valid = valid && run_units(&machine, 1u, 1u, &result) &&
                    machine.cpu.r0_7[7] == UINT32_C(0x42) &&
                    machine.cpu.execution_address == UINT32_C(0x03000022);
            }
        }
        (void)snprintf(description, sizeof(description),
                       "Thumb BL isolated %s literal vector %zu uses banked LR and exact fetches",
                       suffix ? "suffix" : "prefix", index);
        test_case(valid, description);
        gbl_machine_dispose(&machine);
    }
}

static void test_thumb_bl_stream_boundary(void)
{
    static const uint16_t opcodes[] = {
        0xF000u, 0xF802u, 0x20EEu, 0x46C0u, 0x2543u, 0x46C0u
    };
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_trace_record records[7];
    gbl_trace_buffer trace = { records, 7u, 0u, 0u };
    bool valid = prepare_thumb_stream(&machine, image, UINT32_C(0x08000000),
                    UINT32_C(0xA000003F), opcodes, 6u);

    if (valid) {
        /* Start with empty pipeline: the initial refill must not retire BL. */
        machine.cpu.pipeline[0] = (gbl_cpu_pipeline_entry){ 0 };
        machine.cpu.pipeline[1] = (gbl_cpu_pipeline_entry){ 0 };
        machine.cpu.next_fetch_sequential = false;
        valid = run_traced_units(&machine, 8u, 1u, GBL_TRACE_CATEGORY_MASK,
                                &trace, &result) &&
            result.instructions == 0u && result.cycles == 8u && trace.count == 2u;
        valid = valid && run_traced_units(&machine, 3u, 0u,
                        GBL_TRACE_CATEGORY_MASK, &trace, &result) &&
            result.termination == GBL_RUN_TIMEOUT &&
            result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
            result.instructions == 1u && result.cycles == 3u &&
            machine.cpu.usr_r8_14[6] == UINT32_C(0x08000004) &&
            machine.cpu.execution_address == UINT32_C(0x08000002) &&
            machine.cpu.pipeline[0].opcode == UINT32_C(0xF802) &&
            machine.cpu.pipeline[1].address == UINT32_C(0x08000004) &&
            trace.count == 4u && records[2].opcode == UINT32_C(0xF000) &&
            records[3].address == UINT32_C(0x08000004);
    }
    test_case(valid, "Thumb BL cycle budget stops after prefix without executing suffix");
    if (valid) {
        valid = run_traced_units(&machine, 8u, 1u, GBL_TRACE_CATEGORY_MASK,
                                &trace, &result) &&
            result.instructions == 1u && result.cycles == 8u &&
            machine.cpu.usr_r8_14[6] == UINT32_C(0x08000005) &&
            machine.cpu.execution_address == UINT32_C(0x08000008) &&
            trace.count == 7u && records[4].opcode == UINT32_C(0xF802) &&
            records[4].instruction_address == UINT32_C(0x08000002) &&
            records[5].address == UINT32_C(0x08000008) &&
            records[6].address == UINT32_C(0x0800000A) &&
            machine.cpu.cpsr == UINT32_C(0xA000003F);
    }
    test_case(valid, "Thumb BL suffix retires separately with Thumb link and target refill");
    valid = valid && run_units(&machine, 3u, 1u, &result) &&
        machine.cpu.r0_7[5] == UINT32_C(0x43) &&
        machine.cpu.execution_address == UINT32_C(0x0800000A);
    test_case(valid, "Thumb BL target is consumed by the next actual run call");
    gbl_machine_dispose(&machine);
}

static bool thumb_control_resource_case(uint16_t opcode, uint64_t cost,
                                       size_t count, bool exception,
                                       unsigned int boundary)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine *before = NULL;
    gbl_run_result result = { 0 };
    gbl_trace_record records[4];
    gbl_trace_record saved_records[4];
    gbl_trace_buffer trace = { records, count + 1u, 1u, 100u };
    gbl_run_options options = { cost, 1u, GBL_TRACE_CATEGORY_MASK, &trace };
    gbl_run_reason reason = GBL_RUN_REASON_NONE;
    bool valid = prepare_thumb_transfer(&machine, opcode,
                                        UINT32_C(0x08000000), image);

    if (!valid) {
        return false;
    }
    machine.cpu.usr_r8_14[6] = UINT32_C(0x03000020);
    memset(records, 0xA5, sizeof(records));
    memcpy(saved_records, records, sizeof(records));
    switch (boundary) {
    case 1u: options.cycle_budget = cost - 1u;
             reason = GBL_RUN_REASON_CYCLE_BUDGET; break;
    case 2u: trace.capacity--; reason = GBL_RUN_REASON_TRACE_OUTPUT_FULL; break;
    case 3u: trace.next_sequence = UINT64_MAX - (uint64_t)count + 1u;
             reason = GBL_RUN_REASON_TRACE_OUTPUT_FULL; break;
    case 4u: machine_set_synthetic_cpu_clock(
                 &machine, UINT64_MAX - cost + 1u);
             reason = GBL_RUN_REASON_COUNTER_OVERFLOW; break;
    case 5u: machine.cpu.retired_instructions = UINT64_MAX;
             reason = GBL_RUN_REASON_COUNTER_OVERFLOW; break;
    default: machine_set_synthetic_cpu_clock(
                 &machine, UINT64_MAX - cost);
             machine.cpu.retired_instructions = UINT64_MAX - 1u;
             trace.next_sequence = UINT64_MAX - (uint64_t)count; break;
    }
    before = malloc(sizeof(*before));
    if (before != NULL) {
        const gbl_trace_buffer saved_trace = trace;
        *before = machine;
        valid = gbl_cpu_run(&machine, &options, &result) == GBL_RUN_STATUS_OK;
        if (boundary == 0u) {
            valid = valid && result.termination ==
                    (exception ? GBL_RUN_STOPPED : GBL_RUN_PROGRESS) &&
                result.reason == (exception ? GBL_RUN_REASON_GUEST_STOP
                                             : GBL_RUN_REASON_UNIT_LIMIT) &&
                result.instructions == 1u && result.cycles == cost &&
                machine.master_cycles == UINT64_MAX &&
                machine.cpu.retired_instructions == UINT64_MAX &&
                trace.count == trace.capacity && trace.next_sequence == UINT64_MAX;
        } else {
            valid = valid && result.reason == reason &&
                result.termination == (reason == GBL_RUN_REASON_CYCLE_BUDGET
                    ? GBL_RUN_TIMEOUT : reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL
                    ? GBL_RUN_TRACE_OUTPUT_FULL : GBL_RUN_STOPPED) &&
                result.cycles == 0u && result.instructions == 0u &&
                gbl_test_canonical_equal(before, &machine) &&
                gbl_test_same_instance_identity_equal(before, &machine) &&
                trace.count == saved_trace.count &&
                trace.next_sequence == saved_trace.next_sequence &&
                trace.capacity == saved_trace.capacity && trace.records == records &&
                gbl_test_trace_equal(records, saved_records,
                                 sizeof(records) / sizeof(records[0]));
        }
    } else {
        valid = false;
    }
    free(before);
    gbl_machine_dispose(&machine);
    return valid;
}

static void test_thumb_bl_preflight(void)
{
    unsigned int half;
    unsigned int boundary;
    for (half = 0u; half < 2u; ++half) {
        for (boundary = 0u; boundary < 6u; ++boundary) {
            char description[112];
            (void)snprintf(description, sizeof(description),
                           "Thumb BL %s whole-unit resource boundary %u preserves refusal postconditions",
                           half == 0u ? "prefix" : "suffix", boundary);
            test_case(thumb_control_resource_case(
                          half == 0u ? UINT16_C(0xF000) : UINT16_C(0xF800),
                          half == 0u ? 3u : 2u, half == 0u ? 2u : 3u,
                          false, boundary),
                      description);
        }
    }
}

static void test_thumb_bl_irq_boundary(void)
{
    static const uint16_t opcodes[] = { 0xF000u, 0xF802u };
    const gbl_cpu_exception_context context = {
        UINT32_C(0x08000000), UINT32_C(0x08000002),
        UINT32_C(0x08000000), true
    };
    unsigned int masked;

    for (masked = 0u; masked < 2u; ++masked) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_machine *expected = malloc(sizeof(*expected));
        gbl_run_result result = { 0 };
        gbl_trace_record records[5];
        gbl_trace_record saved_records[5];
        gbl_trace_buffer trace = { records, 5u, 0u, 31u };
        const uint32_t cpsr = masked == 0u ? UINT32_C(0xB000007F)
                                           : UINT32_C(0xB00000FF);
        uint32_t spsr = 0u;
        bool valid = prepare_thumb_stream(&machine, image,
            UINT32_C(0x08000000), UINT32_C(0xB00000FF), opcodes, 2u);

        memset(records, 0xA5, sizeof(records));
        if (valid && expected != NULL) {
            /* The public status API explicitly clears I in privileged System
             * mode before the prefix. Direct-start normally masks IRQ. */
            valid = gbl_cpu_set_cpsr(&machine, cpsr) == GBL_CPU_STATUS_OK &&
                run_traced_units(&machine, 3u, 1u, GBL_TRACE_CATEGORY_MASK,
                                 &trace, &result) &&
                result.instructions == 1u && result.cycles == 3u &&
                machine.cpu.usr_r8_14[6] == UINT32_C(0x08000004) &&
                machine.cpu.execution_address == UINT32_C(0x08000002) &&
                machine.cpu.pipeline[0].opcode == UINT32_C(0xF802) &&
                trace.count == 2u;
            *expected = machine;
            memcpy(saved_records, records, sizeof(records));
            if (masked == 0u) {
                expected->master_cycles++;
                expected->cpu.spsr[1] = cpsr;
                expected->cpu.cpsr = UINT32_C(0xB00000D2);
                expected->cpu.irq_r13_14[1] = UINT32_C(0x08000006);
                expected->cpu.execution_address = UINT32_C(0x18);
                expected->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){ 0 };
                expected->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){ 0 };
                expected->cpu.next_fetch_sequential = false;
                expected->cpu.stopped = true;
                expected->cpu.stop_reason = GBL_CPU_STOP_IRQ_NO_BIOS;
                expected->cpu.last_exception = (gbl_cpu_last_exception){
                    GBL_EXCEPTION_IRQ, UINT32_C(0x08000000),
                    UINT32_C(0x08000002), UINT32_C(0x08000000), true
                };
                valid = valid && gbl_cpu_enter_exception(
                    &machine, GBL_EXCEPTION_IRQ, &context) == GBL_CPU_STATUS_OK &&
                    gbl_cpu_get_spsr(&machine, &spsr) == GBL_CPU_STATUS_OK &&
                    spsr == cpsr && gbl_test_canonical_equal(expected, &machine) &&
                    gbl_test_same_instance_identity_equal(expected, &machine) &&
                    run_traced_units(&machine, 100u, 1u, GBL_TRACE_CATEGORY_MASK,
                                     &trace, &result) &&
                    result.termination == GBL_RUN_STOPPED &&
                    result.reason == GBL_RUN_REASON_GUEST_STOP &&
                    result.instructions == 0u && result.cycles == 0u &&
                    gbl_test_canonical_equal(expected, &machine);
            } else {
                valid = valid && gbl_cpu_enter_exception(
                    &machine, GBL_EXCEPTION_IRQ, &context) == GBL_CPU_STATUS_MASKED &&
                    gbl_test_canonical_equal(expected, &machine) &&
                    gbl_test_same_instance_identity_equal(expected, &machine);
            }
            valid = valid && trace.count == 2u && trace.next_sequence == 33u &&
                gbl_test_trace_equal(records, saved_records,
                                 sizeof(records) / sizeof(records[0]));
        } else {
            valid = false;
        }
        test_case(valid, masked == 0u
            ? "unmasked real IRQ API between BL halves saves Thumb state and banks then stops before BIOS fetch"
            : "masked real IRQ API between BL halves preserves full machine and caller trace");
        free(expected);
        gbl_machine_dispose(&machine);
    }
}

static void test_thumb_conditional_matrix(void)
{
    /* Bit i is the literal expected condition result for NZCV=i. */
    static const uint16_t truth[] = {
        0xF0F0u, 0x0F0Fu, 0xCCCCu, 0x3333u, 0xFF00u, 0x00FFu, 0xAAAAu,
        0x5555u, 0x0C0Cu, 0xF3F3u, 0xAA55u, 0x55AAu, 0x0A05u, 0xF5FAu
    };
    static const struct { uint16_t immediate; uint32_t target; } offsets[] = {
        { 0x80u, 0x03000F04u }, { 0xFFu, 0x03001002u },
        { 0x00u, 0x03001004u }, { 0x7Fu, 0x03001102u }
    };
    unsigned int condition;
    for (condition = 0u; condition < 14u; ++condition) {
        unsigned int flags;
        size_t offset;
        bool valid = true;
        char description[112];
        for (flags = 0u; flags < 16u; ++flags) {
            for (offset = 0u; offset < 4u; ++offset) {
                uint8_t image[TEST_IMAGE_SIZE];
                gbl_machine machine = { 0 };
                gbl_run_result result = { 0 };
                gbl_trace_record records[3];
                gbl_trace_buffer trace = { records, 3u, 0u, 11u };
                const uint16_t opcode = (uint16_t)(UINT32_C(0xD000) |
                    (condition << 8u) | offsets[offset].immediate);
                const bool taken = ((uint32_t)truth[condition] &
                                     (UINT32_C(1) << flags)) != 0u;
                const uint32_t cpsr = ((uint32_t)flags << 28u) | UINT32_C(0x7F);
                bool sample = prepare_thumb_transfer(&machine, opcode,
                                        UINT32_C(0x03001000), image);
                if (sample) {
                    machine.cpu.cpsr = cpsr;
                    write_halfword(machine.iwram,
                        (size_t)(offsets[offset].target - UINT32_C(0x03000000)),
                        UINT16_C(0x2759));
                    sample = run_traced_units(&machine, 2u, 1u,
                        GBL_TRACE_CATEGORY_MASK, &trace, &result) &&
                        result.termination == GBL_RUN_PROGRESS &&
                        result.instructions == 1u &&
                        result.cycles == (taken ? 2u : 1u) &&
                        machine.cpu.cpsr == cpsr &&
                        machine.cpu.execution_address == (taken
                            ? offsets[offset].target : UINT32_C(0x03001002)) &&
                        trace.count == (taken ? 3u : 2u) &&
                        records[0].opcode == opcode &&
                        records[0].instruction_address == UINT32_C(0x03001000) &&
                        records[1].address == (taken ? offsets[offset].target
                                                    : UINT32_C(0x03001004)) &&
                        records[1].access_class == (taken
                            ? GBL_BUS_CLASS_NONSEQUENTIAL : GBL_BUS_CLASS_SEQUENTIAL);
                    if (taken) {
                        sample = sample && records[2].address ==
                            offsets[offset].target + 2u &&
                            run_units(&machine, 1u, 1u, &result) &&
                            machine.cpu.r0_7[7] == UINT32_C(0x59);
                    }
                }
                valid = sample && valid;
                gbl_machine_dispose(&machine);
            }
        }
        (void)snprintf(description, sizeof(description),
            "Thumb condition %u covers all NZCV values and signed imm8 endpoints with next-call target execution",
            condition);
        test_case(valid, description);
    }
}

static void test_thumb_unconditional_endpoints(void)
{
    static const struct { uint16_t opcode; uint32_t target; } cases[] = {
        { 0xE000u, 0x03001004u }, { 0xE3FFu, 0x03001802u },
        { 0xE400u, 0x03000804u }, { 0xE7FFu, 0x03001002u }
    };
    size_t index;
    for (index = 0u; index < 4u; ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        gbl_trace_record records[3];
        gbl_trace_buffer trace = { records, 3u, 0u, 7u };
        bool valid = prepare_thumb_transfer(&machine, cases[index].opcode,
                                            UINT32_C(0x03001000), image);
        if (valid) {
            machine.cpu.cpsr = UINT32_C(0xF000007F);
            write_halfword(machine.iwram,
                (size_t)(cases[index].target - UINT32_C(0x03000000)),
                UINT16_C(0x2759));
            valid = run_traced_units(&machine, 2u, 1u, GBL_TRACE_CATEGORY_MASK,
                                    &trace, &result) &&
                result.instructions == 1u && result.cycles == 2u &&
                machine.cpu.execution_address == cases[index].target &&
                machine.cpu.cpsr == UINT32_C(0xF000007F) && trace.count == 3u &&
                records[1].address == cases[index].target &&
                records[1].access_class == GBL_BUS_CLASS_NONSEQUENTIAL &&
                records[2].address == cases[index].target + 2u &&
                records[2].access_class == GBL_BUS_CLASS_SEQUENTIAL &&
                run_units(&machine, 1u, 1u, &result) &&
                machine.cpu.r0_7[7] == UINT32_C(0x59);
        }
        test_case(valid, "Thumb unconditional B signed imm11 endpoint refills and executes actual target");
        gbl_machine_dispose(&machine);
    }
}

static void test_thumb_exception_immediates(void)
{
    unsigned int reserved;
    for (reserved = 0u; reserved < 2u; ++reserved) {
        unsigned int immediate;
        bool valid = true;
        for (immediate = 0u; immediate < 256u; ++immediate) {
            uint8_t image[TEST_IMAGE_SIZE];
            gbl_machine machine = { 0 };
            gbl_run_result result = { 0 };
            gbl_trace_record records[2];
            gbl_trace_buffer trace = { records, 2u, 0u, 17u };
            const uint16_t opcode = (uint16_t)((reserved != 0u ? 0xDE00u : 0xDF00u)
                                               | immediate);
            bool sample = prepare_thumb_transfer(&machine, opcode,
                                    UINT32_C(0x08000000), image);
            if (sample) {
                machine.cpu.cpsr = UINT32_C(0xA000007F);
                sample = run_traced_units(&machine, 1u, 1u,
                    GBL_TRACE_CATEGORY_MASK, &trace, &result) &&
                    result.termination == GBL_RUN_STOPPED &&
                    result.reason == GBL_RUN_REASON_GUEST_STOP &&
                    result.instructions == 1u && result.cycles == 1u &&
                    machine.cpu.execution_address == (reserved != 0u ? 4u : 8u) &&
                    machine.cpu.cpsr == (reserved != 0u ? UINT32_C(0xA00000DB)
                                                       : UINT32_C(0xA00000D3)) &&
                    machine.cpu.spsr[reserved != 0u ? 4u : 2u] == UINT32_C(0xA000007F) &&
                    (reserved != 0u ? machine.cpu.und_r13_14[1]
                                    : machine.cpu.svc_r13_14[1]) == UINT32_C(0x08000002) &&
                    machine.cpu.usr_r8_14[6] == UINT32_C(0x22000006) &&
                    !machine.cpu.pipeline[0].valid && !machine.cpu.pipeline[1].valid &&
                    trace.count == 2u && records[0].opcode == opcode &&
                    records[1].category == GBL_TRACE_EXCEPTION &&
                    records[1].exception_kind == (reserved != 0u
                        ? GBL_EXCEPTION_UNDEFINED : GBL_EXCEPTION_SWI) &&
                    machine.cpu.stop_reason == (reserved != 0u
                        ? GBL_CPU_STOP_UNDEFINED_NO_BIOS : GBL_CPU_STOP_SWI_NO_BIOS);
            }
            valid = sample && valid;
            gbl_machine_dispose(&machine);
        }
        test_case(valid, reserved != 0u
            ? "all 256 reserved Thumb condition14 encodings enter UND before BIOS fetch"
            : "all 256 Thumb SWI imm8 encodings enter SVC with saved Thumb CPSR and link");
    }
}

static void test_thumb_control_static_guards(void)
{
    static const struct { uint16_t opcode; uint32_t pc; uint32_t operand; } cases[] = {
        { 0xE001u, 0xFFFFFFF8u, 0u },
        { 0x4700u, 0x08000000u, 0x03000022u },
        { 0x4700u, 0x08000000u, 0xFFFFFFFFu },
        { 0xF800u, 0x08000000u, 0xFFFFFFFFu }
    };
    size_t index;
    for (index = 0u; index < 4u; ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_machine *expected = malloc(sizeof(*expected));
        gbl_run_result result = { 0 };
        gbl_trace_record records[3];
        gbl_trace_record saved_records[3];
        gbl_trace_buffer trace = { records, 3u, 1u, 23u };
        bool valid = prepare_thumb_transfer(&machine, cases[index].opcode,
                                            cases[index].pc, image);
        memset(records, 0xA5, sizeof(records));
        memcpy(saved_records, records, sizeof(records));
        if (valid && expected != NULL) {
            machine.cpu.r0_7[0] = cases[index].operand;
            machine.cpu.usr_r8_14[6] = cases[index].operand;
            *expected = machine;
            expected->cpu.stopped = true;
            expected->cpu.stop_reason = GBL_CPU_STOP_UNSUPPORTED_INSTRUCTION;
            valid = run_traced_units(&machine, 10u, 1u, GBL_TRACE_CATEGORY_MASK,
                                     &trace, &result) &&
                result.termination == GBL_RUN_STOPPED &&
                result.reason == GBL_RUN_REASON_UNSUPPORTED_INSTRUCTION &&
                result.cycles == 0u && result.instructions == 0u &&
                gbl_test_canonical_equal(expected, &machine) &&
                gbl_test_same_instance_identity_equal(expected, &machine) &&
                trace.count == 1u && trace.next_sequence == 23u &&
                gbl_test_trace_equal(records, saved_records,
                                 sizeof(records) / sizeof(records[0]));
        } else {
            valid = false;
        }
        test_case(valid, "static Thumb B/BX/BL target guard stops before effects and retains caller buffer");
        free(expected);
        gbl_machine_dispose(&machine);
    }
}

static void test_thumb_control_preflight(void)
{
    static const struct { uint16_t opcode; uint64_t cost; size_t records; bool exception; } cases[] = {
        { 0xD100u, 8u, 3u, false }, { 0xE000u, 8u, 3u, false },
        { 0xDF7Fu, 1u, 2u, true }, { 0xD000u, 3u, 2u, false }
    };
    size_t index;
    unsigned int boundary;
    for (index = 0u; index < 4u; ++index) {
        for (boundary = 0u; boundary < 6u; ++boundary) {
            char description[112];
            (void)snprintf(description, sizeof(description),
                "Thumb control form %zu resource boundary %u preflights whole unit with unchanged refusal",
                index, boundary);
            test_case(thumb_control_resource_case(cases[index].opcode,
                cases[index].cost, cases[index].records, cases[index].exception,
                boundary), description);
        }
    }
}

/* Independent maximum-unit witnesses. Data slots remain in one-cycle non-ROM
 * regions; refill totals include literal reset WAITCNT quotes at Game Pak
 * addresses. Costs are source-derived rather than read back from the unit. */
typedef struct unit_boundary_case {
    const char *name;
    uint32_t opcode;
    uint64_t cost;
    size_t records;
    uint8_t transfers;
    bool load;
    bool thumb;
    bool user_bank;
    bool restore;
    bool swap;
    bool wrap_data;
    bool wrap_target;
} unit_boundary_case;

static void unit_boundary_seed_memory(gbl_machine *machine)
{
    uint8_t *const regions[] = {
        machine->ewram, machine->iwram, machine->pram,
        machine->vram, machine->oam
    };
    const size_t sizes[] = {
        GBL_EWRAM_SIZE, GBL_IWRAM_SIZE, GBL_PRAM_SIZE,
        GBL_VRAM_SIZE, GBL_OAM_SIZE
    };
    size_t region;
    size_t index;

    for (region = 0u; region < 5u; ++region) {
        for (index = 0u; index < sizes[region]; ++index) {
            regions[region][index] =
                (uint8_t)((index * 37u + region * 17u + 91u) & 255u);
        }
    }
    machine->dispcnt = UINT16_C(0x1234);
    machine->ppu.dispcnt = machine->dispcnt;
    machine->open_bus = UINT32_C(0xD00DF00D);
}

static void unit_boundary_seed_ppu_time(gbl_machine *machine,
                                        uint64_t cycle)
{
    const uint64_t line_offset = cycle % GBL_PPU_LINE_CYCLES;
    const uint64_t line_origin = cycle - line_offset;
    const uint16_t line = (uint16_t)(
        (cycle / GBL_PPU_LINE_CYCLES) % GBL_PPU_TOTAL_LINES);
    uint64_t boundary_cycle;
    uint64_t boundary_generation = UINT64_C(2);
    size_t index;

    machine->ppu = (gbl_ppu_timing_state){ 0 };
    machine->ppu.line_origin = line_origin;
    machine->ppu.generation = UINT64_C(2);
    machine->ppu.frame_epoch = cycle / GBL_PPU_FRAME_CYCLES;
    machine->ppu.line = line;
    machine->ppu.dispcnt = machine->dispcnt;
    machine->ppu.frame_started = true;
    machine->ppu.next_boundary_hblank =
        line_offset < GBL_PPU_HBLANK_CYCLES;
    if (machine->ppu.next_boundary_hblank) {
        machine->ppu.scheduled_line = line;
        if (line_origin > UINT64_MAX - GBL_PPU_HBLANK_CYCLES) {
            boundary_cycle = UINT64_MAX;
            boundary_generation = UINT64_C(1);
        } else {
            boundary_cycle = line_origin + GBL_PPU_HBLANK_CYCLES;
        }
    } else {
        machine->ppu.scheduled_line = (uint16_t)(
            (line + 1u) % GBL_PPU_TOTAL_LINES);
        if (line_origin > UINT64_MAX - GBL_PPU_LINE_CYCLES) {
            boundary_cycle = UINT64_MAX;
            boundary_generation = UINT64_C(1);
        } else {
            boundary_cycle = line_origin + GBL_PPU_LINE_CYCLES;
        }
        machine->ppu.dispstat |= UINT16_C(0x0001);
    }
    /* Near UINT64_MAX there is no representable successor after the next
     * raster edge. Keep one stale terminal event queued so CPU overflow and
     * counter-boundary tests do not bypass or invent PPU timing. */
    if (cycle > UINT64_MAX - GBL_PPU_LINE_CYCLES) {
        boundary_cycle = UINT64_MAX;
        boundary_generation = machine->ppu.generation - UINT64_C(1);
    }
    if (line >= GBL_PPU_VISIBLE_LINES) {
        machine->ppu.dispstat |= UINT16_C(0x0002);
    }
    if (line == machine->ppu.compare) {
        machine->ppu.dispstat |= UINT16_C(0x0004);
    }
    for (index = 0u; index < GBL_EVENT_CAPACITY; ++index) {
        machine->events[index] = (gbl_event){ 0 };
    }
    machine->events[0] = (gbl_event){
        .cycle = boundary_cycle,
        .sequence = 0u,
        .generation = boundary_generation,
        .priority = 9u,
        .kind = (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY,
        .live = true
    };
    machine->event_count = 1u;
    machine->next_event_sequence = 1u;
}

static bool unit_boundary_run(const unit_boundary_case *spec,
                              unsigned int boundary)
{
    struct {
        uint8_t left[8];
        uint8_t image[TEST_IMAGE_SIZE];
        uint8_t right[8];
    } caller;
    uint8_t original_image[TEST_IMAGE_SIZE];
    uint8_t original_rom[TEST_IMAGE_SIZE];
    cpu_test_allocator_state allocations = { 0 };
    cpu_test_allocator_state allocations_before;
    gbl_machine machine = { 0 };
    gbl_machine *before = NULL;
    gbl_trace_record records[23];
    gbl_trace_record prior[23];
    const uint32_t base = spec->wrap_data ? UINT32_C(0xFFFFFFE0)
                                         : UINT32_C(0x03000800);
    const uint32_t target = spec->wrap_target ? UINT32_C(0xFFFFFFFC)
                                              : UINT32_C(0x08000040);
    const uint32_t mode = spec->user_bank || spec->restore
                              ? TEST_CPSR_FIQ : TEST_CPSR_SYSTEM;
    const uint32_t cpsr = mode | TEST_CPSR_N | TEST_CPSR_C |
                          (spec->thumb ? TEST_CPSR_T : 0u);
    const uint64_t start_cycles = boundary == 4u
        ? UINT64_MAX - spec->cost + 1u
        : boundary == 6u ? UINT64_MAX - spec->cost : UINT64_C(123);
    const uint64_t retired = boundary == 5u ? UINT64_MAX
        : boundary == 6u ? UINT64_MAX - 1u : UINT64_C(456);
    const uint64_t sequence = boundary == 3u
        ? UINT64_MAX - (uint64_t)spec->records + 1u
        : boundary == 6u ? UINT64_MAX - (uint64_t)spec->records : 700u;
    const size_t capacity = spec->records + (boundary == 2u ? 0u : 1u);
    gbl_trace_buffer trace = { &records[1], capacity, 1u, sequence };
    gbl_run_options options = {
        .cycle_budget = spec->cost - (boundary == 1u ? 1u : 0u),
        .unit_limit = 1u,
        .category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
        .trace_buffer = &trace
    };
    const gbl_run_options prior_options = options;
    struct {
        uint64_t left;
        gbl_run_result result;
        uint64_t right;
    } output = { UINT64_C(0x1020304050607080),
        { GBL_RUN_STOPPED, GBL_RUN_REASON_NONE, 91u, 73u, 79u, 83u,
          0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u,
          false, { 0 }, false, { 0 } },
        UINT64_C(0x8877665544332211) };
    const bool exact = boundary == 0u || boundary == 6u;
    bool valid;
    size_t index;
    uint32_t values[16];

    memset(caller.left, 0xA6, sizeof(caller.left));
    memset(caller.right, 0x5B, sizeof(caller.right));
    make_empty_image(caller.image);
    for (index = 0u; index < TEST_IMAGE_SIZE; index += 4u) {
        write_word(caller.image, index, UINT32_C(0xE1A00000));
    }
    if (spec->thumb || spec->restore) {
        write_halfword(caller.image, 0x40u, UINT16_C(0x2735));
        write_halfword(caller.image, 0x42u, UINT16_C(0x46C0));
    }
    memcpy(original_image, caller.image, TEST_IMAGE_SIZE);
    if (!machine_load_with_allocator(&machine, caller.image, &allocations)) {
        return false;
    }
    unit_boundary_seed_memory(&machine);
    seed_nondefault_cpu_state(&machine.cpu);
    prepare_arm_instruction(&machine, spec->opcode, cpsr);
    machine.cpu.cpsr = cpsr;
    if (spec->thumb) {
        machine.cpu.pipeline[0].width = 2u;
        machine.cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
            UINT32_C(0x08000002), UINT16_C(0x46C0), 2u, true
        };
    }
    machine.cpu.r0_7[0] = base;
    machine.cpu.usr_r8_14[5] = spec->thumb && !spec->load
        ? base + 36u : base;
    machine.cpu.spsr[0] = TEST_CPSR_SYSTEM | TEST_CPSR_T | TEST_CPSR_V;
    for (index = 0u; index < 16u; ++index) {
        values[index] = UINT32_C(0xA1000000) + (uint32_t)index * 257u;
    }
    values[spec->transfers - 1u] = target | 1u;
    if (spec->load && !spec->wrap_data) {
        for (index = 0u; index < spec->transfers; ++index) {
            write_word(machine.iwram, 0x800u + index * 4u, values[index]);
        }
    }
    if (spec->swap) {
        machine.cpu.r0_7[1] = UINT32_C(0xDEADBEEF);
        machine.cpu.r0_7[2] = UINT32_C(0x12345678);
        write_word(machine.iwram, 0x800u, UINT32_C(0x87654321));
    }
    machine_set_synthetic_cpu_clock(&machine, start_cycles);
    unit_boundary_seed_ppu_time(&machine, start_cycles);
    machine.cpu.retired_instructions = retired;
    memcpy(original_rom, machine.rom, TEST_IMAGE_SIZE);
    for (index = 0u; index < 23u; ++index) {
        records[index] = arm_block_trace_marker(900u + (uint64_t)index);
        prior[index] = records[index];
    }
    before = malloc(sizeof(*before));
    if (before == NULL) {
        gbl_machine_dispose(&machine);
        return false;
    }
    *before = machine;
    allocations_before = allocations;
    valid = gbl_cpu_run(&machine, &options, &output.result) == GBL_RUN_STATUS_OK &&
        output.left == UINT64_C(0x1020304050607080) &&
        output.right == UINT64_C(0x8877665544332211) &&
        allocations.fail_next_allocation == allocations_before.fail_next_allocation &&
        allocations.successful_allocation_count == allocations_before.successful_allocation_count &&
        allocations.live_allocation_count == allocations_before.live_allocation_count &&
        allocations.live_bytes == allocations_before.live_bytes &&
        trace.records == &records[1] && trace.capacity == capacity &&
        gbl_test_same_instance_identity_equal(before, &machine) &&
        gbl_test_bytes_equal(original_image, caller.image, TEST_IMAGE_SIZE) &&
        gbl_test_bytes_equal(original_rom, machine.rom, TEST_IMAGE_SIZE) &&
        options.cycle_budget == prior_options.cycle_budget &&
        options.unit_limit == prior_options.unit_limit &&
        options.category_mask == prior_options.category_mask &&
        options.trace_buffer == prior_options.trace_buffer;
    for (index = 0u; index < 8u; ++index) {
        valid = valid && caller.left[index] == UINT8_C(0xA6) &&
                         caller.right[index] == UINT8_C(0x5B);
    }
    if (!exact) {
        const gbl_run_reason reason = boundary == 1u
            ? GBL_RUN_REASON_CYCLE_BUDGET
            : boundary == 2u || boundary == 3u
                ? GBL_RUN_REASON_TRACE_OUTPUT_FULL
                : GBL_RUN_REASON_COUNTER_OVERFLOW;
        const gbl_run_termination termination = boundary == 1u
            ? GBL_RUN_TIMEOUT
            : boundary == 2u || boundary == 3u
                ? GBL_RUN_TRACE_OUTPUT_FULL : GBL_RUN_STOPPED;

        valid = valid && output.result.reason == reason &&
            output.result.termination == termination && output.result.cycles == 0u &&
            output.result.instructions == 0u &&
            output.result.bus_cycles == 0u &&
            output.result.internal_cycles == 0u && trace.count == 1u &&
            trace.next_sequence == sequence &&
            gbl_test_trace_equal(records, prior, 23u) &&
            gbl_test_canonical_equal(before, &machine) &&
            gbl_test_canonical_digest(before) ==
                gbl_test_canonical_digest(&machine);
    } else {
        const bool pc_load = spec->load && !spec->user_bank && !spec->swap;
        const bool target_thumb = spec->thumb || spec->restore;
        const uint32_t width = target_thumb ? 2u : 4u;
        const uint32_t next = pc_load ? target
            : spec->thumb ? UINT32_C(0x08000002) : UINT32_C(0x08000004);

        valid = valid && output.result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
            output.result.termination == GBL_RUN_PROGRESS &&
            output.result.cycles == spec->cost && output.result.instructions == 1u &&
            output.result.bus_cycles ==
                spec->cost - (spec->load ? UINT64_C(1) : UINT64_C(0)) &&
            output.result.internal_cycles ==
                (spec->load ? UINT64_C(1) : UINT64_C(0)) &&
            machine.master_cycles == start_cycles + spec->cost &&
            machine.cpu.retired_instructions == retired + 1u &&
            machine.cpu.execution_address == next &&
            !machine.cpu.stopped && machine.cpu.next_fetch_sequential &&
            trace.count == spec->records + 1u &&
            trace.next_sequence == sequence + (uint64_t)spec->records &&
            gbl_test_trace_equal(records, prior, 2u) &&
            gbl_test_trace_equal(&records[spec->records + 2u],
                                 &prior[spec->records + 2u],
                                 21u - spec->records);
        for (index = 0u; index < spec->records; ++index) {
            valid = valid && records[index + 2u].sequence == sequence + index;
        }
        if (pc_load) {
            valid = valid && machine.cpu.pipeline[0].address == target &&
                machine.cpu.pipeline[1].address == target + width &&
                machine.cpu.pipeline[0].width == width &&
                machine.cpu.pipeline[1].width == width &&
                records[spec->records].address == target &&
                records[spec->records + 1u].address == target + width;
        }
        for (index = 0u; index < spec->transfers && !spec->swap; ++index) {
            const gbl_trace_record *record = &records[index + 3u];
            const uint32_t address = base + (uint32_t)index * 4u;
            uint32_t expected_value;

            if (spec->load) {
                expected_value = values[index];
                if (index < 8u) {
                    valid = valid && machine.cpu.r0_7[index] == values[index];
                } else if (index < 15u && !spec->thumb) {
                    valid = valid &&
                        (spec->restore ? machine.cpu.fiq_r8_14[index - 8u]
                                       : machine.cpu.usr_r8_14[index - 8u]) ==
                            values[index];
                }
            } else {
                const uint8_t reg = spec->thumb && index == 8u
                    ? 14u : (uint8_t)index;

                expected_value = reg == 15u ? UINT32_C(0x0800000C)
                    : arm_block_read_system_register(&before->cpu, reg);
                if (!spec->wrap_data) {
                    valid = valid && read_test_word(machine.iwram,
                        0x800u + index * 4u) == expected_value;
                }
            }
            valid = valid && record->address == address &&
                record->width == 4u && record->category == GBL_TRACE_BUS &&
                record->guest_cycle == start_cycles + index + 1u &&
                record->access_class == (index == 0u
                    ? GBL_BUS_CLASS_NONSEQUENTIAL : GBL_BUS_CLASS_SEQUENTIAL) &&
                (spec->load ? record->value == expected_value
                            : record->value == 0u);
        }
        if (spec->thumb) {
            valid = valid && machine.cpu.usr_r8_14[5] ==
                (spec->load ? base + 36u : base);
        } else if (!spec->load && !spec->swap) {
            valid = valid && machine.cpu.r0_7[0] == base + 64u;
        }
        if (spec->restore) {
            valid = valid && machine.cpu.cpsr == before->cpu.spsr[0] &&
                gbl_test_u32_array_equal(machine.cpu.usr_r8_14,
                                         before->cpu.usr_r8_14, 7u);
        } else if (spec->user_bank) {
            valid = valid && machine.cpu.cpsr == cpsr &&
                gbl_test_u32_array_equal(machine.cpu.fiq_r8_14,
                                         before->cpu.fiq_r8_14, 7u);
        } else if (spec->swap) {
            valid = valid && machine.cpu.r0_7[1] == UINT32_C(0x87654321) &&
                machine.cpu.r0_7[2] == UINT32_C(0x12345678) &&
                read_test_word(machine.iwram, 0x800u) == UINT32_C(0x12345678) &&
                records[3].value == UINT32_C(0x87654321) &&
                records[4].address == base;
        }
    }
    free(before);
    gbl_machine_dispose(&machine);
    return valid;
}

static bool cpu_timer_refusal_is_atomic(uint32_t opcode,
                                        uint8_t exhausted_generation_timer,
                                        bool timer_due,
                                        bool trace_refusal,
                                        bool loaded_pc)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine *before = NULL;
    gbl_trace_record records[8];
    gbl_trace_record prior_records[8];
    gbl_trace_buffer trace = {
        records, trace_refusal ? 1u : 8u, 1u, UINT64_C(700)
    };
    gbl_run_result result = {
        GBL_RUN_PROGRESS, GBL_RUN_REASON_NONE, UINT64_C(71), UINT64_C(73),
        UINT64_C(79), UINT64_C(83)
    , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    uint64_t start_cycles = UINT64_MAX - UINT64_C(32);
    size_t index;
    bool valid;

    make_empty_image(image);
    for (index = 0u; index < TEST_IMAGE_SIZE; index += 4u) {
        write_word(image, index, UINT32_C(0xE1A00000));
    }
    if (!machine_load(&machine, image)) {
        return false;
    }
    for (index = 0u; index < 8u; ++index) {
        records[index] = (gbl_trace_record){
            .sequence = UINT64_C(900) + (uint64_t)index,
            .guest_cycle = UINT64_C(1000) + (uint64_t)index,
            .category = GBL_TRACE_INSTRUCTION,
            .instruction_address = UINT32_C(0x08000040) +
                                   (uint32_t)(index * 4u),
            .opcode = UINT32_C(0xE1A00000)
        };
    }
    memcpy(prior_records, records, sizeof(records));
    machine_set_synthetic_cpu_clock(&machine, start_cycles);
    if (loaded_pc) {
        machine.cpu.r0_7[0] = UINT32_C(0x03000040);
        write_word(machine.iwram, 0x40u, UINT32_C(0x08000080));
    } else if (exhausted_generation_timer != UINT8_MAX) {
        machine.cpu.r0_7[0] = UINT32_C(0x04000100);
        machine.cpu.r0_7[1] = UINT32_C(0x00C0FFFE);
        machine.cpu.r0_7[2] = UINT32_C(0x0080FFFF);
        machine.timers[exhausted_generation_timer].generation = UINT64_MAX;
        machine.next_event_sequence = UINT64_MAX - UINT64_C(1);
    }
    prepare_arm_instruction(&machine, opcode, TEST_CPSR_SYSTEM);
    machine_set_synthetic_cpu_clock(&machine, start_cycles);
    if (timer_due) {
        machine.timers[0] = (gbl_timer_state){
            .reload = UINT16_MAX,
            .counter = UINT16_MAX,
            .divisor = 1u,
            .anchor_cycle = start_cycles,
            .generation = UINT64_C(7),
            .enabled = true,
            .irq_enabled = true,
            .cascade = false
        };
        machine.events[0] = (gbl_event){
            .cycle = start_cycles + UINT64_C(1),
            .sequence = 0u,
            .generation = UINT64_C(7),
            .priority = 0u,
            .kind = (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW,
            .timer_index = 0u,
            .live = true
        };
        machine.event_count = 1u;
        machine.next_event_sequence =
            trace_refusal ? UINT64_C(1) : UINT64_MAX;
    }
    before = malloc(sizeof(*before));
    if (before == NULL) {
        gbl_machine_dispose(&machine);
        return false;
    }
    *before = machine;

    valid = run_traced_units(&machine, UINT64_C(16), 1u,
                             GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
                             &trace, &result) &&
        result.cycles == 0u && result.instructions == 0u &&
        gbl_test_canonical_equal(before, &machine) &&
        gbl_test_canonical_digest(before) ==
            gbl_test_canonical_digest(&machine) &&
        trace.count == 1u && trace.next_sequence == UINT64_C(700) &&
        gbl_test_trace_equal(records, prior_records, 8u);
    if (trace_refusal) {
        valid = valid && result.termination == GBL_RUN_TRACE_OUTPUT_FULL &&
                result.reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL;
    } else {
        valid = valid && result.termination == GBL_RUN_STOPPED &&
                result.reason == GBL_RUN_REASON_TIME_REFUSAL;
    }
    free(before);
    gbl_machine_dispose(&machine);
    return valid;
}

static bool cpu_time_operations_match_commit(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine *before = NULL;
    gbl_machine_time_preview preview = { 0 };
    gbl_time_operation operations[GBL_TIME_OPERATION_MAX] = {
        { GBL_TIME_OPERATION_BUS_WRITE, 4u, UINT32_C(0x0400010C),
          UINT32_C(0x00C4FFFF), UINT64_C(1) },
        { GBL_TIME_OPERATION_BUS_WRITE, 4u, UINT32_C(0x04000108),
          UINT32_C(0x00C4FFFF), UINT64_C(1) },
        { GBL_TIME_OPERATION_BUS_WRITE, 4u, UINT32_C(0x04000104),
          UINT32_C(0x00C4FFFF), UINT64_C(1) },
        { GBL_TIME_OPERATION_BUS_WRITE, 4u, UINT32_C(0x04000100),
          UINT32_C(0x00C0FFFE), UINT64_C(1) },
        { GBL_TIME_OPERATION_INTERNAL, 0u, 0u, 0u, UINT64_C(2) },
        { GBL_TIME_OPERATION_BUS_WRITE, 2u, UINT32_C(0x04000202),
          UINT32_C(0x0078), UINT64_C(1) }
    };
    bool valid;

    make_empty_image(image);
    if (!machine_load(&machine, image)) {
        return false;
    }
    before = malloc(sizeof(*before));
    if (before == NULL) {
        gbl_machine_dispose(&machine);
        return false;
    }
    *before = machine;
    valid = gbl_machine_prepare_operations(
                &machine, operations, 6u, &preview) == GBL_TIME_STATUS_OK &&
            gbl_test_canonical_equal(before, &machine);
    if (valid) {
        valid = gbl_bus_write(&machine, UINT32_C(0x0400010C), 4u,
                              GBL_BUS_CLASS_NONSEQUENTIAL,
                              UINT32_C(0x00C4FFFF)).status ==
                    GBL_BUS_STATUS_OK &&
                gbl_bus_write(&machine, UINT32_C(0x04000108), 4u,
                              GBL_BUS_CLASS_NONSEQUENTIAL,
                              UINT32_C(0x00C4FFFF)).status ==
                    GBL_BUS_STATUS_OK &&
                gbl_bus_write(&machine, UINT32_C(0x04000104), 4u,
                              GBL_BUS_CLASS_NONSEQUENTIAL,
                              UINT32_C(0x00C4FFFF)).status ==
                    GBL_BUS_STATUS_OK &&
                gbl_bus_write(&machine, UINT32_C(0x04000100), 4u,
                              GBL_BUS_CLASS_NONSEQUENTIAL,
                              UINT32_C(0x00C0FFFE)).status ==
                    GBL_BUS_STATUS_OK &&
                gbl_bus_internal(&machine, UINT64_C(2)).status ==
                    GBL_BUS_STATUS_OK &&
                gbl_bus_write(&machine, UINT32_C(0x04000202), 2u,
                              GBL_BUS_CLASS_NONSEQUENTIAL,
                              UINT32_C(0x0078)).status ==
                    GBL_BUS_STATUS_OK &&
                gbl_test_time_preview_matches_machine(&preview, &machine);
    }
    free(before);
    gbl_machine_dispose(&machine);
    return valid;
}

static bool cpu_time_zero_and_invalid_operations_preserve_state(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine *before = NULL;
    gbl_machine_time_preview preview = { 0 };
    gbl_machine_time_preview sentinel = { 0 };
    const gbl_time_operation zero_internal = {
        GBL_TIME_OPERATION_INTERNAL, 0u, 0u, 0u, 0u
    };
    bool valid;

    make_empty_image(image);
    if (!machine_load(&machine, image)) {
        return false;
    }
    machine.timers[0] = (gbl_timer_state){
        .reload = UINT16_MAX,
        .counter = UINT16_MAX,
        .divisor = 1u,
        .generation = 1u,
        .enabled = true
    };
    machine.events[0] = (gbl_event){
        .cycle = 0u,
        .sequence = 0u,
        .generation = 1u,
        .priority = 0u,
        .kind = (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW,
        .timer_index = 0u,
        .live = true
    };
    machine.event_count = 1u;
    machine.next_event_sequence = 1u;
    before = malloc(sizeof(*before));
    if (before == NULL) {
        gbl_machine_dispose(&machine);
        return false;
    }
    *before = machine;
    sentinel.master_cycles = UINT64_C(73);
    sentinel.next_event_sequence = UINT64_C(91);
    sentinel.interrupt_flags = UINT16_C(0x1234);
    sentinel.event_count = 1u;
    sentinel.events[0].cycle = UINT64_C(99);
    sentinel.timers[0].reload = UINT16_C(0x4567);
    valid = gbl_machine_prepare_operations(
                &machine, &zero_internal, 1u, &preview) ==
                GBL_TIME_STATUS_OK &&
            gbl_test_time_preview_matches_machine(&preview, &machine) &&
            gbl_test_canonical_equal(before, &machine);
    preview = sentinel;
    valid = valid && gbl_machine_prepare_operations(
                         &machine, NULL, 1u, &preview) ==
                         GBL_TIME_STATUS_INVALID_ARGUMENT &&
                    gbl_test_time_preview_equal(&preview, &sentinel) &&
                    gbl_test_canonical_equal(before, &machine);
    free(before);
    gbl_machine_dispose(&machine);
    return valid;
}

static bool cpu_ppu_budget_refusal_is_atomic(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine *machine = calloc(1u, sizeof(*machine));
    gbl_machine *before = NULL;
    gbl_machine *clean_twin = calloc(1u, sizeof(*clean_twin));
    gbl_run_result refusal_result = { 0 };
    gbl_run_result clean_result = { 0 };
    bool refusal_run_ok = false;
    bool clean_run_ok = false;
    bool loaded = false;
    bool valid = false;

    make_program(image);
    if (machine == NULL || clean_twin == NULL) {
        goto done;
    }
    loaded = machine_load_with_allocator(machine, image, NULL) &&
             machine_load_with_allocator(clean_twin, image, NULL);
    if (!loaded) {
        goto done;
    }
    machine->dispcnt = UINT16_C(0x0403);
    machine->ppu.dispcnt = UINT16_C(0x0403);
    machine->vram[GBL_PPU_ROW_BYTES] = UINT8_C(0x67);
    machine->vram[GBL_PPU_ROW_BYTES + 1u] = UINT8_C(0x45);
    machine->video_frame[GBL_PPU_ROW_BYTES] = UINT8_C(0xA5);
    machine->open_bus = UINT32_C(0xCAFEBABE);
    machine->interrupt_flags = UINT16_C(0x0008);
    if (gbl_machine_advance_to(machine, UINT64_C(1231)) !=
        GBL_TIME_STATUS_OK) {
        goto done;
    }
    before = malloc(sizeof(*before));
    if (before == NULL) {
        goto done;
    }
    *before = *machine;
    refusal_run_ok = run_units(machine, UINT64_C(1), UINT64_C(1),
                               &refusal_result);
    valid = refusal_run_ok &&
        refusal_result.termination == GBL_RUN_TIMEOUT &&
        refusal_result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
        gbl_test_canonical_equal(before, machine) &&
        gbl_test_same_instance_identity_equal(before, machine);

    clean_twin->dispcnt = UINT16_C(0x0403);
    clean_twin->ppu.dispcnt = UINT16_C(0x0403);
    clean_twin->vram[GBL_PPU_ROW_BYTES] = UINT8_C(0x67);
    clean_twin->vram[GBL_PPU_ROW_BYTES + 1u] = UINT8_C(0x45);
    if (gbl_machine_advance_to(clean_twin, UINT64_C(1231)) !=
        GBL_TIME_STATUS_OK) {
        valid = false;
        goto done;
    }
    clean_run_ok = run_units(clean_twin, UINT64_C(64), UINT64_C(2),
                             &clean_result);
    valid = valid && clean_run_ok &&
        clean_result.termination == GBL_RUN_PROGRESS &&
        clean_result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
        clean_result.instructions == UINT64_C(1) &&
        clean_twin->master_cycles > UINT64_C(1232) &&
        clean_twin->ppu.line == 1u &&
        clean_twin->ppu.captured_rows >= 2u &&
        clean_twin->video_frame[GBL_PPU_ROW_BYTES] == UINT8_C(0x67) &&
        clean_twin->video_frame[GBL_PPU_ROW_BYTES + 1u] == UINT8_C(0x45);
done:
    free(before);
    if (machine != NULL) {
        if (loaded) gbl_machine_dispose(machine);
        free(machine);
    }
    if (clean_twin != NULL) {
        if (loaded) gbl_machine_dispose(clean_twin);
        free(clean_twin);
    }
    return valid;
}

static bool cpu_ppu_trace_refusal_is_atomic(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine *machine = calloc(1u, sizeof(*machine));
    gbl_machine *before = NULL;
    gbl_machine *clean_twin = calloc(1u, sizeof(*clean_twin));
    gbl_run_result refusal_result = { 0 };
    gbl_run_result clean_result = { 0 };
    const uint32_t address = UINT32_C(0x060001E0);
    const uint32_t opcode = encode_arm_subword(
        false, true, true, false, false, false, true, 0u, 1u, 0u);
    gbl_trace_record refusal_record = {
        .sequence = UINT64_C(41),
        .guest_cycle = UINT64_C(42),
        .category = GBL_TRACE_DMA,
        .address = UINT32_C(0x03000020),
        .value = UINT32_C(0xAABBCCDD),
        .width = 4u,
        .bus_outcome = GBL_BUS_OUTCOME_RAM
    };
    gbl_trace_record refusal_records[1] = { refusal_record };
    gbl_trace_record clean_records[16] = { { 0 } };
    gbl_trace_buffer refusal_trace = {
        refusal_records, 0u, 0u, UINT64_C(71)
    };
    gbl_trace_buffer clean_trace = {
        clean_records, 16u, 0u, UINT64_C(71)
    };
    bool loaded = false;
    bool valid = false;

    make_empty_image(image);
    if (machine == NULL || clean_twin == NULL) {
        goto done;
    }
    loaded = machine_load_with_allocator(machine, image, NULL) &&
             machine_load_with_allocator(clean_twin, image, NULL);
    if (!loaded) {
        goto done;
    }
    machine->dispcnt = UINT16_C(0x0403);
    machine->ppu.dispcnt = machine->dispcnt;
    machine->vram[GBL_PPU_ROW_BYTES] = UINT8_C(0x34);
    machine->vram[GBL_PPU_ROW_BYTES + 1u] = UINT8_C(0x12);
    clean_twin->dispcnt = machine->dispcnt;
    clean_twin->ppu.dispcnt = clean_twin->dispcnt;
    clean_twin->vram[GBL_PPU_ROW_BYTES] = UINT8_C(0x34);
    clean_twin->vram[GBL_PPU_ROW_BYTES + 1u] = UINT8_C(0x12);
    if (gbl_machine_advance_to(machine, UINT64_C(1230)) !=
            GBL_TIME_STATUS_OK ||
        gbl_machine_advance_to(clean_twin, UINT64_C(1230)) !=
            GBL_TIME_STATUS_OK) {
        goto done;
    }
    machine->cpu.r0_7[0] = address;
    machine->cpu.r0_7[1] = UINT32_C(0x2345);
    clean_twin->cpu.r0_7[0] = address;
    clean_twin->cpu.r0_7[1] = UINT32_C(0x2345);
    prepare_arm_instruction(machine, opcode, TEST_CPSR_SYSTEM);
    prepare_arm_instruction(clean_twin, opcode, TEST_CPSR_SYSTEM);
    before = malloc(sizeof(*before));
    if (before == NULL) {
        goto done;
    }
    *before = *machine;
    valid = run_traced_units(
                machine, UINT64_C(64), 1u,
                GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
                &refusal_trace, &refusal_result) &&
            refusal_result.termination == GBL_RUN_TRACE_OUTPUT_FULL &&
            refusal_result.reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL &&
            gbl_test_canonical_equal(before, machine) &&
            refusal_trace.records == refusal_records &&
            refusal_trace.capacity == 0u && refusal_trace.count == 0u &&
            refusal_trace.next_sequence == UINT64_C(71) &&
            memcmp(refusal_records, &refusal_record,
                   sizeof(refusal_record)) == 0;
    valid = valid && run_traced_units(
                         clean_twin, UINT64_C(64), 1u,
                         GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
                         &clean_trace, &clean_result) &&
            clean_result.instructions == 1u &&
            clean_result.termination == GBL_RUN_PROGRESS &&
            clean_twin->video_frame[GBL_PPU_ROW_BYTES] == UINT8_C(0x45) &&
            clean_twin->video_frame[GBL_PPU_ROW_BYTES + 1u] ==
                UINT8_C(0x23) &&
            clean_trace.count > 1u && clean_records[1].category ==
                GBL_TRACE_BUS && clean_records[1].address == address &&
            clean_records[1].width == 2u &&
            clean_records[1].bus_outcome == GBL_BUS_OUTCOME_RAM;
done:
    free(before);
    if (machine != NULL) {
        if (loaded) gbl_machine_dispose(machine);
        free(machine);
    }
    if (clean_twin != NULL) {
        if (loaded) gbl_machine_dispose(clean_twin);
        free(clean_twin);
    }
    return valid;
}

static bool cpu_ppu_dma_pause_resume(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_options options = { 0 };
    gbl_run_result result = { 0 };
    gbl_trace_record records[2] = { { 0 }, { 0 } };
    gbl_trace_buffer trace = { records, 2u, 0u, 0u };
    gbl_input_event input;
    gbl_bus_result bus_result;
    bool valid;

    make_empty_image(image);
    write_word(image, 0u, UINT32_C(0xE3A07042));
    write_word(image, 4u, UINT32_C(0xEAFFFFFE));
    valid = machine_load_with_allocator(&machine, image, NULL);
    if (valid) {
        machine.dispcnt = UINT16_C(0x0403);
        machine.ppu.dispcnt = machine.dispcnt;
    }
    machine.ewram[0x80u] = UINT8_C(0x10);
    machine.ewram[0x81u] = UINT8_C(0x42);
    if (valid) {
        bus_result = gbl_bus_write(&machine, UINT32_C(0x040000B0), 4u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT32_C(0x02000080));
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    if (valid) {
        bus_result = gbl_bus_write(&machine, UINT32_C(0x040000B4), 4u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT32_C(0x060001E0));
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    if (valid) {
        bus_result = gbl_bus_write(&machine, UINT32_C(0x040000B8), 2u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL, 1u);
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    if (valid) {
        bus_result = gbl_bus_write(&machine, UINT32_C(0x040000BA), 2u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT16_C(0xA000));
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    valid = valid &&
            gbl_machine_advance_to(&machine, GBL_PPU_HBLANK_CYCLES) ==
                GBL_TIME_STATUS_OK &&
            machine.dma_channels[0].pending;
    input = (gbl_input_event){ machine.master_cycles + 4u,
                               UINT16_C(0x0010) };
    valid = valid && gbl_machine_set_input_timeline(&machine, &input, 1u) ==
                         GBL_TIME_STATUS_OK;
    options.cycle_budget = UINT64_C(64);
    options.unit_limit = 1u;
    options.category_mask = (uint32_t)GBL_TRACE_DMA;
    options.trace_buffer = &trace;
    valid = valid &&
            gbl_cpu_run(&machine, &options, &result) == GBL_RUN_STATUS_OK &&
            result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
            result.instructions == 0u && machine.cpu.r0_7[7] == 0u &&
            machine.dma_channels[0].completed_units == 1u &&
            machine.dma_channels[0].trigger_origin ==
                GBL_DMA_TRIGGER_ORIGIN_HBLANK &&
            machine.dma_channels[0].trigger_cycle ==
                GBL_PPU_HBLANK_CYCLES &&
            machine.dma_channels[0].trigger_dispute ==
                GBL_DMA_DISPUTE_HBLANK_FLAG_EDGE &&
            machine.pressed_keys == UINT16_C(0x0010) &&
            machine.input_event_cursor == 1u && trace.count == 2u &&
            records[0].dma_channel == 0u &&
            records[0].dma_startup_cycles == GBL_DMA_STARTUP_CYCLES &&
            records[1].dma_destination_address == UINT32_C(0x060001E0) &&
            records[1].dma_value == UINT32_C(0x4210) &&
            gbl_machine_advance_to(&machine, GBL_PPU_LINE_CYCLES) ==
                GBL_TIME_STATUS_OK &&
            machine.video_frame[GBL_PPU_ROW_BYTES] == UINT8_C(0x10) &&
            machine.video_frame[GBL_PPU_ROW_BYTES + 1u] == UINT8_C(0x42);
    if (valid) {
        options.unit_limit = 1u;
        valid = gbl_cpu_run(&machine, &options, &result) == GBL_RUN_STATUS_OK &&
                result.instructions == 1u && machine.cpu.r0_7[7] == 0x42u &&
                machine.cpu.retired_instructions == 1u &&
                machine.bus_owner == GBL_MACHINE_BUS_OWNER_CPU;
    }
    gbl_machine_dispose(&machine);
    return valid;
}

static void test_ppu_dma(void)
{
    test_case(cpu_ppu_dma_pause_resume(),
              "PPU-triggered DMA advances input and VRAM while the CPU pauses, then the CPU resumes through the canonical coordinator");
}

static bool cpu_ppu_vblank_dma_defers_irq_acceptance(void);

static void test_ppu_refusal(void)
{
    test_case(cpu_ppu_budget_refusal_is_atomic(),
              "CPU budget refusal before a PPU row preserves machine and captured video; a clean twin commits it");
    test_case(cpu_ppu_trace_refusal_is_atomic(),
              "CPU trace-capacity refusal preserves complete state and a sentinel record; a clean twin commits the row store");
    test_case(cpu_ppu_vblank_dma_defers_irq_acceptance(),
              "VBlank DMA owns the bus before the CPU accepts the same-cycle IRQ request");
}

static void test_time_preflight_unit_boundaries(void)
{
    test_case(cpu_timer_refusal_is_atomic(TEST_MOV_R1_R0, UINT8_MAX, true,
                                          false, false),
              "normal instruction refuses a due timer event before register, trace, or clock effects");
    test_case(cpu_timer_refusal_is_atomic(
                  encode_arm_transfer(false, true, true, false, false, true,
                                      0u, 15u, 0u),
                  UINT8_MAX, true, false, true),
              "loaded-PC read reserves refill time without reading before event refusal");
}

static void test_cycle_attribution_api(void)
{
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    const bool prepared = prepare_arm_multiply_machine(
        &machine, UINT32_C(0xE0000293));
    const bool ran = prepared && run_units(&machine, 7u, 1u, &result);
    const bool valid = ran && result.termination == GBL_RUN_PROGRESS &&
                       result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                       result.cycles == 7u && result.bus_cycles == 6u &&
                       result.internal_cycles == 1u;

    test_case(valid,
              "CPU result separates six reset-quoted WS0 fetch cycles from one internal multiply cycle");
    gbl_machine_dispose(&machine);
}

static void test_timer_write_and_trace_refusals(void)
{
    test_case(cpu_timer_refusal_is_atomic(
                  encode_arm_block(false, true, true, false, 0u,
                                   UINT16_C(0x0006)),
                  1u, false, false, false),
              "multi-transfer timer writes refuse before the first timer changes");
    test_case(cpu_timer_refusal_is_atomic(TEST_MOV_R1_R0, UINT8_MAX, true,
                                          true, false),
              "trace refusal leaves a due timer event and every caller record untouched");
    test_case(cpu_time_operations_match_commit(),
              "prepared internal, timer, cascade, and IF operations match committed state");
    test_case(cpu_time_zero_and_invalid_operations_preserve_state(),
              "zero-cycle time operation is a no-op and invalid preparation preserves preview");
}

static void test_unit_boundaries(void)
{
    static const unit_boundary_case cases[] = {
        { "LDM16-PC", 0xE8B0FFFFu, 32u, 19u, 16u,
          true, false, false, false, false, false, false },
        { "STM16-PC", 0xE8A0FFFFu, 24u, 18u, 16u,
          false, false, false, false, false, false, false },
        { "LDM16-SPSR", 0xE8D0FFFFu, 26u, 19u, 16u,
          true, false, false, true, false, false, false },
        { "LDM15-user", 0xE8D07FFFu, 22u, 17u, 15u,
          true, false, true, false, false, false, false },
        { "SWP", 0xE1001092u, 8u, 4u, 1u,
          false, false, false, false, true, false, false },
        { "PUSH9", 0xB5FFu, 14u, 11u, 9u,
          false, true, false, false, false, false, false },
        { "POP9-PC", 0xBDFFu, 19u, 12u, 9u,
          true, true, false, false, false, false, false },
        { "STM16-data-wrap", 0xE8A0FFFFu, 24u, 18u, 16u,
          false, false, false, false, false, true, false },
        { "LDM16-target-wrap", 0xE8B0FFFFu, 20u, 19u, 16u,
          true, false, false, false, false, false, true }
    };
    size_t index;
    unsigned int boundary;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        for (boundary = 0u; boundary < 7u; ++boundary) {
            char description[160];

            (void)snprintf(description, sizeof(description),
                "maximum %s boundary %u preserves whole-unit effects and caller guards",
                cases[index].name, boundary);
            test_case(unit_boundary_run(&cases[index], boundary), description);
        }
    }
}

static bool prepare_irq_boundary_machine_internal(gbl_machine *machine,
                                                  bool thumb,
                                                  bool dispatch_initial_ppu)
{
    uint8_t image[TEST_IMAGE_SIZE];

    make_empty_image(image);
    if (!(dispatch_initial_ppu
              ? machine_load(machine, image)
              : machine_load_with_allocator(machine, image, NULL))) {
        return false;
    }
    machine->cpu.execution_address = UINT32_C(0x08000000);
    machine->cpu.cpsr = TEST_CPSR_SYSTEM | (thumb ? TEST_CPSR_T : 0u);
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000000), thumb ? 0u : UINT32_C(0xE1A00000),
        (uint8_t)(thumb ? 2u : 4u), true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000000) + (thumb ? 2u : 4u),
        thumb ? 0u : UINT32_C(0xE1A00000),
        (uint8_t)(thumb ? 2u : 4u), true
    };
    machine->cpu.next_fetch_sequential = true;
    return true;
}

static bool prepare_irq_boundary_machine(gbl_machine *machine, bool thumb)
{
    return prepare_irq_boundary_machine_internal(machine, thumb, true);
}

static bool prepare_irq_boundary_machine_before_ppu(
    gbl_machine *machine, bool thumb)
{
    return prepare_irq_boundary_machine_internal(machine, thumb, false);
}

static bool cpu_ppu_vblank_dma_defers_irq_acceptance(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine *machine = calloc(1u, sizeof(*machine));
    gbl_bus_result bus_result;
    gbl_run_options options = { 0 };
    gbl_run_result result = { 0 };
    const uint64_t vblank_cycle =
        (uint64_t)GBL_PPU_VISIBLE_LINES * GBL_PPU_LINE_CYCLES;
    bool loaded = false;
    bool valid = machine != NULL;

    if (!valid) {
        return false;
    }
    make_empty_image(image);
    write_word(image, 0u, UINT32_C(0xE1A00000));
    write_word(image, 4u, UINT32_C(0xEAFFFFFE));
    loaded = machine_load(machine, image);
    if (!loaded) {
        free(machine);
        return false;
    }
    machine->cpu.execution_address = UINT32_C(0x08000000);
    machine->cpu.cpsr = TEST_CPSR_SYSTEM;
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000000), UINT32_C(0xE1A00000), 4u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000004), UINT32_C(0xEAFFFFFE), 4u, true
    };
    machine->cpu.next_fetch_sequential = true;
    machine->interrupt_enable = UINT16_C(0x0001);
    machine->interrupt_master_enable = 1u;
    machine->ewram[0x80u] = UINT8_C(0x5A);
    machine->ewram[0x81u] = UINT8_C(0xA5);

    bus_result = gbl_bus_write(machine, UINT32_C(0x040000B0), 4u,
                               GBL_BUS_CLASS_NONSEQUENTIAL,
                               UINT32_C(0x02000080));
    valid = bus_result.status == GBL_BUS_STATUS_OK;
    bus_result = valid
        ? gbl_bus_write(machine, UINT32_C(0x040000B4), 4u,
                        GBL_BUS_CLASS_NONSEQUENTIAL,
                        UINT32_C(0x03000100))
        : (gbl_bus_result){ 0 };
    valid = valid && bus_result.status == GBL_BUS_STATUS_OK;
    bus_result = valid
        ? gbl_bus_write(machine, UINT32_C(0x040000B8), 2u,
                        GBL_BUS_CLASS_NONSEQUENTIAL, 1u)
        : (gbl_bus_result){ 0 };
    valid = valid && bus_result.status == GBL_BUS_STATUS_OK;
    bus_result = valid
        ? gbl_bus_write(machine, UINT32_C(0x040000BA), 2u,
                        GBL_BUS_CLASS_NONSEQUENTIAL, UINT16_C(0x9000))
        : (gbl_bus_result){ 0 };
    valid = valid && bus_result.status == GBL_BUS_STATUS_OK;
    bus_result = valid
        ? gbl_bus_write(machine, UINT32_C(0x04000004), 2u,
                        GBL_BUS_CLASS_NONSEQUENTIAL, UINT16_C(0x0008))
        : (gbl_bus_result){ 0 };
    valid = valid && bus_result.status == GBL_BUS_STATUS_OK &&
            gbl_machine_advance_to(machine, vblank_cycle) ==
                GBL_TIME_STATUS_OK &&
            machine->ppu.line == GBL_PPU_VISIBLE_LINES &&
            (machine->interrupt_flags & UINT16_C(0x0001)) != 0u &&
            machine->dma_channels[0].pending &&
            machine->dma_channels[0].trigger_origin ==
                GBL_DMA_TRIGGER_ORIGIN_VBLANK &&
            machine->dma_channels[0].trigger_cycle == vblank_cycle &&
            !machine->cpu.irq_observation.accepted &&
            !machine->cpu.irq_observation.entered;

    options.cycle_budget = 1u;
    valid = valid &&
            gbl_cpu_run(machine, &options, &result) == GBL_RUN_STATUS_OK &&
            result.termination == GBL_RUN_TIMEOUT &&
            result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
            machine->master_cycles == vblank_cycle &&
            machine->dma_channels[0].pending &&
            !machine->cpu.irq_observation.accepted &&
            !machine->cpu.irq_observation.entered;
    options.cycle_budget = 64u;
    options.unit_limit = 1u;
    valid = valid &&
            gbl_cpu_run(machine, &options, &result) == GBL_RUN_STATUS_OK &&
            result.termination == GBL_RUN_STOPPED &&
            result.reason == GBL_RUN_REASON_GUEST_STOP &&
            result.instructions == 0u && result.dma_completed_units == 1u &&
            machine->dma_channels[0].completed_units == 1u &&
            machine->iwram[0x100u] == UINT8_C(0x5A) &&
            machine->iwram[0x101u] == UINT8_C(0xA5) &&
            machine->cpu.irq_observation.accepted &&
            machine->cpu.irq_observation.entered &&
            machine->cpu.irq_observation.interrupt_flags ==
                UINT16_C(0x0001) &&
            machine->cpu.irq_observation.sample_cycle >=
                vblank_cycle + GBL_DMA_STARTUP_CYCLES;

    gbl_machine_dispose(machine);
    free(machine);
    return valid;
}

static bool run_irq_mask_case(uint16_t flags, uint16_t enable, uint16_t ime,
                              uint32_t cpsr, gbl_cpu_irq_observation *out)
{
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool valid = prepare_irq_boundary_machine(&machine, false);

    if (valid) {
        machine.interrupt_flags = flags;
        machine.interrupt_enable = enable;
        machine.interrupt_master_enable = ime;
        machine.cpu.cpsr = cpsr;
        valid = run_units(&machine, 8u, 1u, &result) &&
                result.instructions == 1u &&
                result.termination == GBL_RUN_PROGRESS &&
                machine.cpu.irq_observation.sampled &&
                !machine.cpu.irq_observation.accepted &&
                !machine.cpu.irq_observation.entered &&
                machine.cpu.last_exception.kind == GBL_EXCEPTION_NONE;
        if (valid && out != NULL) {
            *out = machine.cpu.irq_observation;
        }
    }
    gbl_machine_dispose(&machine);
    return valid;
}

static void test_irq_boundary_contract(void)
{
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_cpu_irq_observation masks[4] = { { 0 } };
    bool ready = prepare_irq_boundary_machine(&machine, false);
    bool first_instruction = ready && run_units(&machine, 8u, 1u, &result) &&
        result.instructions == 1u && machine.cpu.retired_instructions == 1u;

    if (first_instruction) {
        machine.interrupt_flags = UINT16_C(0x0008);
        machine.interrupt_enable = UINT16_C(0x0008);
        machine.interrupt_master_enable = 1u;
        ready = run_units(&machine, 8u, 0u, &result);
    } else {
        ready = false;
    }
    test_case(ready && result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.instructions == 0u && result.internal_cycles == 1u &&
                  machine.cpu.retired_instructions == 1u &&
                  machine.cpu.last_exception.kind == GBL_EXCEPTION_IRQ &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_IRQ_NO_BIOS &&
                  machine.cpu.irq_observation.accepted &&
                  machine.cpu.irq_observation.entered &&
                  machine.cpu.irq_observation.sampled &&
                  machine.cpu.irq_observation.interrupt_flags == 8u &&
                  machine.cpu.irq_observation.interrupt_enable == 8u &&
                  machine.cpu.irq_observation.interrupt_master_enable == 1u &&
                  machine.cpu.irq_observation.eligible_sources == 8u &&
                  machine.cpu.irq_observation.sample_cycle + 1u ==
                      machine.cpu.irq_observation.entry_cycle &&
                  machine.cpu.irq_observation.next_instruction_address ==
                      UINT32_C(0x08000004) &&
                  machine.cpu.irq_observation.following_instruction_address ==
                      UINT32_C(0x08000008),
              "eligible ARM IRQ enters at the next boundary without retiring a second instruction");

    test_case(run_irq_mask_case(0u, 8u, 1u, TEST_CPSR_SYSTEM, &masks[0]) &&
                  run_irq_mask_case(8u, 0u, 1u, TEST_CPSR_SYSTEM, &masks[1]) &&
                  run_irq_mask_case(8u, 8u, 0u, TEST_CPSR_SYSTEM, &masks[2]) &&
                  run_irq_mask_case(8u, 8u, 1u,
                                    TEST_CPSR_SYSTEM | UINT32_C(0x80),
                                    &masks[3]),
              "IF, IE, IME and CPSR.I independently suppress IRQ entry");

    {
        gbl_machine thumb = { 0 };
        gbl_run_result thumb_result = { 0 };
        bool valid = prepare_irq_boundary_machine(&thumb, true) &&
            run_units(&thumb, 8u, 1u, &thumb_result) &&
            thumb_result.instructions == 1u;
        if (valid) {
            thumb.interrupt_flags = 8u;
            thumb.interrupt_enable = 8u;
            thumb.interrupt_master_enable = 1u;
            valid = run_units(&thumb, 8u, 0u, &thumb_result) &&
                thumb_result.reason == GBL_RUN_REASON_GUEST_STOP &&
                thumb_result.instructions == 0u &&
                thumb.cpu.last_exception.kind == GBL_EXCEPTION_IRQ &&
                thumb.cpu.last_exception.thumb_state &&
                (thumb.cpu.spsr[1] & TEST_CPSR_T) != 0u &&
                thumb.cpu.irq_r13_14[1] == UINT32_C(0x08000006);
        }
        test_case(valid,
                  "Thumb IRQ preserves the interrupted state and return address");
        gbl_machine_dispose(&thumb);
    }

    if (ready && machine.cpu.irq_observation.entered) {
        phase8_observation = machine.cpu.irq_observation;
        phase8_mask_if = masks[0].interrupt_flags;
        phase8_mask_ie = masks[1].interrupt_enable;
        phase8_mask_ime = masks[2].interrupt_master_enable;
        phase8_mask_cpsr_i = masks[3].cpu_masked;
        phase8_observation_ready = true;
    }
    gbl_machine_dispose(&machine);
}

static bool prepare_ppu_vblank_irq_machine(gbl_machine *machine,
                                           uint16_t interrupt_enable,
                                           uint16_t interrupt_master_enable,
                                           uint32_t cpsr)
{
    const gbl_bus_result display = gbl_bus_write(
        machine, UINT32_C(0x04000004), 2u,
        GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0x0008));

    machine->interrupt_enable = interrupt_enable;
    machine->interrupt_master_enable = interrupt_master_enable;
    machine->cpu.cpsr = cpsr;
    return display.status == GBL_BUS_STATUS_OK &&
           gbl_machine_advance_to(machine, UINT64_C(197120)) ==
               GBL_TIME_STATUS_OK;
}

static void test_ppu_irq_projection(void)
{
    static const struct {
        uint16_t ie;
        uint16_t ime;
        uint32_t cpsr;
        bool accepted;
        const char *name;
    } cases[] = {
        { UINT16_C(0x0001), 1u, TEST_CPSR_SYSTEM, true,
          "eligible VBlank request is accepted at the next CPU boundary" },
        { 0u, 1u, TEST_CPSR_SYSTEM, false,
          "IE masks CPU acceptance but retains the PPU IF request" },
        { UINT16_C(0x0001), 0u, TEST_CPSR_SYSTEM, false,
          "IME masks CPU acceptance but retains the PPU IF request" },
        { UINT16_C(0x0001), 1u,
          TEST_CPSR_SYSTEM | UINT32_C(0x80), false,
          "CPSR.I masks CPU acceptance but retains the PPU IF request" }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        const bool ready = prepare_irq_boundary_machine(&machine, false) &&
            prepare_ppu_vblank_irq_machine(
                &machine, cases[index].ie, cases[index].ime,
                cases[index].cpsr);
        const bool requested = ready &&
            (machine.interrupt_flags & UINT16_C(0x0001)) != 0u &&
            (machine.ppu.dispstat & UINT16_C(0x0001)) != 0u &&
            !machine.cpu.irq_observation.accepted &&
            !machine.cpu.irq_observation.entered;
        bool cpu_result = false;

        if (requested && cases[index].accepted) {
            cpu_result = run_units(&machine, 8u, 0u, &result) &&
                result.reason == GBL_RUN_REASON_GUEST_STOP &&
                machine.cpu.irq_observation.accepted &&
                machine.cpu.irq_observation.entered &&
                machine.cpu.irq_observation.interrupt_flags == 1u;
        } else if (requested) {
            cpu_result = run_units(&machine, 8u, 1u, &result) &&
                result.instructions == 1u &&
                machine.cpu.irq_observation.sampled &&
                !machine.cpu.irq_observation.accepted &&
                !machine.cpu.irq_observation.entered;
        }
        test_case(requested && cpu_result, cases[index].name);
        gbl_machine_dispose(&machine);
    }

    {
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        bool ready = prepare_irq_boundary_machine(&machine, false) &&
            gbl_bus_write(&machine, UINT32_C(0x04000004), 2u,
                          GBL_BUS_CLASS_NONSEQUENTIAL,
                          UINT32_C(0x0008)).status == GBL_BUS_STATUS_OK;

        if (ready) {
            machine.interrupt_enable = UINT16_C(0x0001);
            machine.interrupt_master_enable = 0u;
            machine.cpu.cpsr |= UINT32_C(0x80);
            ready = gbl_machine_advance_to(
                        &machine, UINT64_C(197119)) == GBL_TIME_STATUS_OK &&
                    gbl_machine_set_power_state(
                        &machine, GBL_MACHINE_POWER_HALTED) ==
                        GBL_TIME_STATUS_OK;
        }
        ready = ready && run_units(&machine, 8u, 1u, &result);
        test_case(ready && result.wake_cycle == UINT64_C(197120) &&
                      result.wake_source_mask == UINT16_C(0x0001) &&
                      result.wait_cycles == 1u &&
                      machine.power_state == GBL_MACHINE_POWER_RUNNING &&
                      (machine.interrupt_flags & UINT16_C(0x0001)) != 0u &&
                      !machine.cpu.irq_observation.accepted &&
                      !machine.cpu.irq_observation.entered,
                  "masked PPU request wakes HALT without IRQ acceptance");
        gbl_machine_dispose(&machine);
    }
}

static uint32_t cpu_ppu_store_opcode(uint8_t width)
{
    if (width == 1u) {
        return encode_arm_transfer(false, true, true, true, false, false,
                                   0u, 1u, 0u);
    }
    if (width == 2u) {
        return encode_arm_subword(false, true, true, false, false, false,
                                  true, 0u, 1u, 0u);
    }
    return encode_arm_transfer(false, true, true, false, false, false,
                               0u, 1u, 0u);
}

static uint32_t cpu_ppu_access_opcode(bool write, uint8_t width)
{
    const uint8_t data_register = write ? 1u : 2u;
    const bool load = !write;

    if (width == 2u) {
        return encode_arm_subword(false, true, true, false, load, false,
                                  true, 0u, data_register, 0u);
    }
    return encode_arm_transfer(false, true, true, width == 1u, false, load,
                               0u, data_register, 0u);
}

static uint8_t *cpu_ppu_video_memory(gbl_machine *machine, size_t region)
{
    if (region == 0u) {
        return machine->pram;
    }
    if (region == 1u) {
        return machine->vram;
    }
    return machine->oam;
}

static void test_ppu_cpu_access_matrix(void)
{
    static const struct {
        const char *name;
        uint64_t cycle;
        uint16_t dispcnt;
        uint16_t line;
        uint16_t status_mask;
        uint16_t status_value;
        bool forced_blank;
    } states[] = {
        { "drawing", UINT64_C(100), UINT16_C(0x0403), 0u,
          UINT16_C(0x0003), 0u, false },
        { "hblank", GBL_PPU_HBLANK_CYCLES, UINT16_C(0x0403), 0u,
          UINT16_C(0x0003), UINT16_C(0x0002), false },
        { "vblank",
          (uint64_t)GBL_PPU_VISIBLE_LINES * GBL_PPU_LINE_CYCLES,
          UINT16_C(0x0403), GBL_PPU_VISIBLE_LINES,
          UINT16_C(0x0003), UINT16_C(0x0001), false },
        { "forced-blank", UINT64_C(100), UINT16_C(0x0483), 0u,
          UINT16_C(0x0003), 0u, true }
    };
    static const struct {
        const char *name;
        uint32_t address;
        uint8_t initial[4];
    } regions[] = {
        { "PRAM", UINT32_C(0x05000000),
          { UINT8_C(0x11), UINT8_C(0x22), UINT8_C(0x33), UINT8_C(0x44) } },
        { "VRAM", UINT32_C(0x06000000),
          { UINT8_C(0x55), UINT8_C(0x66), UINT8_C(0x77), UINT8_C(0x88) } },
        { "OAM", UINT32_C(0x07000000),
          { UINT8_C(0x99), UINT8_C(0xAA), UINT8_C(0xBB), UINT8_C(0xCC) } }
    };
    static const uint8_t widths[] = { 1u, 2u, 4u };
    static const char *const width_names[] = { "byte", "halfword", "word" };
    static const char *const operation_names[] = { "LDR", "STR" };
    bool seen[4][3][2][3] = { false };
    unsigned int emitted = 0u;
    size_t state_index;

    for (state_index = 0u;
         state_index < sizeof(states) / sizeof(states[0]);
         ++state_index) {
        size_t region_index;

        for (region_index = 0u;
             region_index < sizeof(regions) / sizeof(regions[0]);
             ++region_index) {
            size_t operation_index;

            for (operation_index = 0u; operation_index < 2u;
                 ++operation_index) {
                size_t width_index;

                for (width_index = 0u;
                     width_index < sizeof(widths) / sizeof(widths[0]);
                     ++width_index) {
                    uint8_t image[TEST_IMAGE_SIZE];
                    gbl_machine machine = { 0 };
                    gbl_run_result result = { 0 };
                    gbl_trace_record records[8] = { { 0 } };
                    gbl_trace_buffer trace = { records, 8u, 0u, 1u };
                    uint8_t expected_memory[4];
                    uint8_t *memory = NULL;
                    uint64_t data_cycle = 0u;
                    const uint8_t width = widths[width_index];
                    const bool write = operation_index != 0u;
                    const uint32_t store_value = UINT32_C(0xA1B2C3D4);
                    uint64_t start_cycle = 0u;
                    unsigned int matching_records = 0u;
                    unsigned int fetch_records = 0u;
                    bool fetch_matches = true;
                    size_t trace_index;
                    bool loaded;
                    bool ready;
                    bool ran = false;
                    bool state_observed = false;
                    bool memory_matches = false;
                    bool data_matches = true;
                    char description[160];

                    seen[state_index][region_index][operation_index]
                        [width_index] = true;
                    ++emitted;
                    make_empty_image(image);
                    loaded = machine_load_with_allocator(&machine, image,
                                                         NULL);
                    ready = loaded;
                    if (ready) {
                        memory = cpu_ppu_video_memory(&machine,
                                                      region_index);
                        memcpy(memory, regions[region_index].initial,
                               sizeof(regions[region_index].initial));
                        ready = gbl_bus_write(
                                    &machine, UINT32_C(0x04000000), 2u,
                                    GBL_BUS_CLASS_NONSEQUENTIAL,
                                    UINT32_C(0x0403)).status ==
                                GBL_BUS_STATUS_OK;
                    }
                    if (ready &&
                        gbl_machine_advance_to(&machine,
                                               states[state_index].cycle) !=
                            GBL_TIME_STATUS_OK) {
                        ready = false;
                    }
                    if (ready && states[state_index].forced_blank) {
                        const gbl_bus_result blank_write = gbl_bus_write(
                            &machine, UINT32_C(0x04000000), 2u,
                            GBL_BUS_CLASS_NONSEQUENTIAL,
                            states[state_index].dispcnt);

                        ready = blank_write.status == GBL_BUS_STATUS_OK &&
                                blank_write.outcome ==
                                    GBL_BUS_OUTCOME_IO_MODE_SUBSET &&
                                blank_write.cycles == 1u;
                    }
                    if (ready) {
                        memcpy(expected_memory,
                               regions[region_index].initial,
                               sizeof(expected_memory));
                        machine.cpu.r0_7[0] = regions[region_index].address;
                        machine.cpu.r0_7[1] = store_value;
                        machine.cpu.r0_7[2] = UINT32_C(0xDEADBEEF);
                        start_cycle = machine.master_cycles;
                        ran = run_arm_instruction_with_trace(
                            &machine,
                            cpu_ppu_access_opcode(write, width),
                            TEST_CPSR_SYSTEM, UINT64_C(64), &trace, &result) &&
                            result.instructions == 1u &&
                            result.termination == GBL_RUN_PROGRESS;
                    }
                    if (ran) {
                        for (trace_index = 0u; trace_index < trace.count;
                             ++trace_index) {
                            const gbl_trace_record *record =
                                &records[trace_index];

                            if (record->category == GBL_TRACE_BUS &&
                                record->instruction_address ==
                                    UINT32_C(0x08000000) &&
                                record->address ==
                                    regions[region_index].address &&
                                record->width == width) {
                                ++matching_records;
                                data_cycle = record->guest_cycle;
                                data_matches =
                                    record->bus_outcome ==
                                        GBL_BUS_OUTCOME_RAM &&
                                    record->access_class ==
                                        GBL_BUS_CLASS_NONSEQUENTIAL &&
                                    (!write
                                         ? record->value ==
                                               machine.cpu.r0_7[2]
                                         : true);
                            } else if (record->category == GBL_TRACE_BUS &&
                                       record->instruction_address ==
                                           UINT32_C(0x08000000)) {
                                ++fetch_records;
                                fetch_matches = fetch_matches &&
                                    record->address ==
                                        UINT32_C(0x08000008) &&
                                    record->width == 4u &&
                                    record->bus_outcome ==
                                        GBL_BUS_OUTCOME_ROM &&
                                    record->access_class ==
                                        GBL_BUS_CLASS_SEQUENTIAL &&
                                    record->guest_cycle ==
                                        start_cycle + UINT64_C(7);
                            }
                        }
                        if (write &&
                            !(width == 1u && region_index == 2u)) {
                            expected_memory[0] = UINT8_C(0xD4);
                            if (width == 1u) {
                                expected_memory[1] = UINT8_C(0xD4);
                            } else {
                                expected_memory[1] = UINT8_C(0xC3);
                            }
                            if (width == 4u) {
                                expected_memory[2] = UINT8_C(0xB2);
                                expected_memory[3] = UINT8_C(0xA1);
                            }
                        }
                        memory_matches = memory != NULL &&
                            memcmp(memory, expected_memory,
                                   sizeof(expected_memory)) == 0;
                        if (!write) {
                            const uint32_t expected_value =
                                (uint32_t)regions[region_index].initial[0] |
                                ((uint32_t)regions[region_index].initial[1]
                                 << 8u) |
                                ((uint32_t)regions[region_index].initial[2]
                                 << 16u) |
                                ((uint32_t)regions[region_index].initial[3]
                                 << 24u);
                            const uint32_t mask = width == 1u
                                ? UINT32_C(0x000000FF)
                                : width == 2u ? UINT32_C(0x0000FFFF)
                                              : UINT32_MAX;

                            data_matches = data_matches &&
                                machine.cpu.r0_7[2] ==
                                    (expected_value & mask);
                        }
                        state_observed =
                            machine.ppu.line == states[state_index].line &&
                            (machine.ppu.dispstat &
                             states[state_index].status_mask) ==
                                states[state_index].status_value &&
                            (((machine.ppu.dispcnt & UINT16_C(0x0080)) != 0u)
                             == states[state_index].forced_blank);
                    }
                    (void)printf(
                        "# ppu.access cell=%u state=%s region=%s operation=%s width=%u data_completion_cycle=%llu total_cycles=%llu\n",
                        emitted, states[state_index].name,
                        regions[region_index].name,
                        operation_names[operation_index], (unsigned int)width,
                        (unsigned long long)data_cycle,
                        (unsigned long long)result.cycles);
                    {
                        /* The real PPU request completes one cycle after
                         * instruction start. The separately traced next
                         * sequential ROM word fetch accounts for six more
                         * cycles at reset WAITCNT, per the profile's
                         * contextual WAITCNT beat formula. */
                        const bool passed = ran && matching_records == 1u &&
                            data_cycle == start_cycle + UINT64_C(1) &&
                            fetch_records == 1u && fetch_matches &&
                            result.bus_cycles == UINT64_C(7) &&
                            result.internal_cycles == 0u &&
                            result.cycles == machine.master_cycles - start_cycle &&
                            result.cycles == result.bus_cycles +
                                                 result.internal_cycles &&
                            data_matches && memory_matches && state_observed;

                        (void)snprintf(
                            description, sizeof(description),
                            "CPU %s %s %s preserves literal lanes and one bus cycle in %s",
                            operation_names[operation_index],
                            regions[region_index].name,
                            width_names[width_index], states[state_index].name);
                        test_case(passed, description);
                    }
                    if (loaded) {
                        gbl_machine_dispose(&machine);
                    }
                }
            }
        }
    }

    {
        bool complete = emitted == 72u;
        size_t state_index_check;

        for (state_index_check = 0u;
             state_index_check < 4u; ++state_index_check) {
            size_t region_index;

            for (region_index = 0u; region_index < 3u; ++region_index) {
                size_t operation_index;

                for (operation_index = 0u; operation_index < 2u;
                     ++operation_index) {
                    size_t width_index;

                    for (width_index = 0u; width_index < 3u; ++width_index) {
                        complete = complete &&
                            seen[state_index_check][region_index]
                                [operation_index][width_index];
                    }
                }
            }
        }
        test_case(complete,
                  "CPU PPU matrix reports each of the 72 state/region/direction/width cells exactly once");
    }
}

static bool cpu_ppu_store_trace_cycle(gbl_trace_buffer *trace,
                                      uint32_t address, uint8_t width,
                                      uint64_t *cycle)
{
    const gbl_bus_outcome expected_outcome =
        address == UINT32_C(0x04000000)
            ? GBL_BUS_OUTCOME_IO_MODE_SUBSET
            : GBL_BUS_OUTCOME_RAM;
    size_t index;

    for (index = 0u; index < trace->count; ++index) {
        const gbl_trace_record *record = &trace->records[index];

        if (record->category == GBL_TRACE_BUS &&
            record->address == address && record->width == width &&
            record->bus_outcome == expected_outcome) {
            *cycle = record->guest_cycle;
            return true;
        }
    }
    return false;
}

static bool cpu_ppu_run_store_at_cycle(uint32_t address, uint8_t width,
                                       uint32_t value,
                                       uint64_t completion_cycle,
                                       uint64_t cost,
                                       uint16_t *sampled_pixel,
                                       uint64_t *actual_cycle)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_trace_record records[16] = { { 0 } };
    gbl_trace_buffer trace = { records, 16u, 0u, 1u };
    const uint32_t row_offset = GBL_PPU_ROW_BYTES;
    const uint16_t initial_pixel = UINT16_C(0x1234);
    const uint64_t start_cycle = completion_cycle - cost;
    bool loaded;
    bool ran = false;
    bool stored = false;
    uint64_t observed_cycle = 0u;

    make_empty_image(image);
    loaded = machine_load_with_allocator(&machine, image, NULL);
    if (loaded) {
        machine.dispcnt = UINT16_C(0x0403);
        machine.ppu.dispcnt = machine.dispcnt;
        machine.vram[row_offset] = (uint8_t)(initial_pixel & UINT16_C(0x00FF));
        machine.vram[row_offset + 1u] =
            (uint8_t)(initial_pixel >> 8u);
        ran = start_cycle <= completion_cycle &&
              gbl_machine_advance_to(&machine, start_cycle) ==
                  GBL_TIME_STATUS_OK;
    }
    if (ran) {
        machine.cpu.r0_7[0] = address;
        machine.cpu.r0_7[1] = value;
        ran = run_arm_instruction_with_trace(
            &machine, cpu_ppu_store_opcode(width), TEST_CPSR_SYSTEM,
            UINT64_C(64), &trace, &result) &&
            result.instructions == 1u &&
            result.termination == GBL_RUN_PROGRESS;
    }
    if (ran) {
        stored = cpu_ppu_store_trace_cycle(
            &trace, address, width, &observed_cycle) &&
            observed_cycle == completion_cycle;
        if (sampled_pixel != NULL) {
            *sampled_pixel = (uint16_t)(
                (uint16_t)machine.video_frame[row_offset] |
                (uint16_t)((uint16_t)machine.video_frame[row_offset + 1u]
                           << 8u));
        }
        if (actual_cycle != NULL) {
            *actual_cycle = observed_cycle;
        }
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return ran && stored;
}

static bool cpu_ppu_store_cost(uint32_t address, uint8_t width,
                               uint32_t value, uint64_t *cost)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_trace_record records[16] = { { 0 } };
    gbl_trace_buffer trace = { records, 16u, 0u, 1u };
    uint64_t cycle = 0u;
    bool loaded;
    bool ran = false;

    make_empty_image(image);
    loaded = machine_load_with_allocator(&machine, image, NULL);
    if (loaded) {
        machine.dispcnt = UINT16_C(0x0403);
        machine.ppu.dispcnt = machine.dispcnt;
        machine.cpu.r0_7[0] = address;
        machine.cpu.r0_7[1] = value;
        ran = run_arm_instruction_with_trace(
            &machine, cpu_ppu_store_opcode(width), TEST_CPSR_SYSTEM,
            UINT64_C(64), &trace, &result) &&
            result.instructions == 1u &&
            result.termination == GBL_RUN_PROGRESS;
        ran = ran && cpu_ppu_store_trace_cycle(
                         &trace, address, width, &cycle);
    }
    if (ran && cost != NULL) {
        /* Calibration starts from cycle zero, so the bus completion cycle is
         * the measured instruction-to-store latency for the same vector. */
        *cost = cycle;
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return ran && cycle != 0u;
}

static void cpu_ppu_store_u16(uint8_t *bytes, size_t offset, uint16_t value)
{
    bytes[offset] = (uint8_t)(value & UINT16_C(0x00FF));
    bytes[offset + 1u] = (uint8_t)(value >> 8u);
}

static bool cpu_ppu_prepare_boundary_scene(gbl_machine *machine,
                                           size_t region)
{
    size_t row;

    if (machine == NULL || region > 2u) {
        return false;
    }
    if (region == 1u) {
        machine->dispcnt = UINT16_C(0x0403);
        machine->ppu.dispcnt = machine->dispcnt;
        machine->ppu.affine[0].pa = 256;
        machine->ppu.affine[0].pb = 0;
        machine->ppu.affine[0].pc = 0;
        machine->ppu.affine[0].pd = 0;
        machine->ppu.affine[0].programmed_reference_x = 0u;
        machine->ppu.affine[0].programmed_reference_y = 0u;
        machine->ppu.affine[0].origin_x = 0u;
        machine->ppu.affine[0].origin_y = 0u;
        machine->ppu.affine[0].origin_valid = true;
        cpu_ppu_store_u16(machine->vram, 0u, UINT16_C(0x1234));
        return true;
    }
    machine->dispcnt = UINT16_C(0x0100);
    machine->ppu.dispcnt = machine->dispcnt;
    machine->ppu.bg_register_bytes[0] = 0u;
    machine->ppu.bg_register_bytes[1] = UINT8_C(0x01);
    cpu_ppu_store_u16(machine->vram, UINT32_C(0x0800), UINT16_C(1));
    cpu_ppu_store_u16(machine->pram, 0u, UINT16_C(0x4210));
    cpu_ppu_store_u16(machine->pram, 2u, UINT16_C(0x1234));
    cpu_ppu_store_u16(machine->pram, 4u, UINT16_C(0x5678));
    for (row = 0u; row < 8u; ++row) {
        machine->vram[UINT32_C(0x0020) + (uint32_t)row * 4u] =
            UINT8_C(0x11);
        machine->vram[UINT32_C(0x0040) + (uint32_t)row * 4u] =
            UINT8_C(0x22);
        machine->vram[UINT32_C(0x2020) + (uint32_t)row * 4u] =
            UINT8_C(0x22);
    }
    if (region == 2u) {
        size_t object;

        machine->dispcnt = UINT16_C(0x1140);
        machine->ppu.dispcnt = machine->dispcnt;
        cpu_ppu_store_u16(machine->pram, 2u, UINT16_C(0x4210));
        cpu_ppu_store_u16(machine->pram, UINT32_C(0x0202),
                          UINT16_C(0x7C00));
        for (object = 0u; object < 128u; ++object) {
            cpu_ppu_store_u16(machine->oam, object * 8u,
                              UINT16_C(0x0200));
        }
        cpu_ppu_store_u16(machine->oam, 0u, UINT16_C(1));
        cpu_ppu_store_u16(machine->oam, 2u, 0u);
        cpu_ppu_store_u16(machine->oam, 4u, UINT16_C(1));
        memset(&machine->vram[UINT32_C(0x10020)], UINT8_C(0x11), 32u);
    }
    return true;
}

static uint32_t cpu_ppu_boundary_address(size_t region, uint8_t width)
{
    if (region == 0u) {
        return width == 4u ? UINT32_C(0x05000000)
                           : UINT32_C(0x05000002);
    }
    if (region == 1u) {
        return UINT32_C(0x06000000);
    }
    return UINT32_C(0x07000000);
}

static uint32_t cpu_ppu_boundary_value(size_t region, uint8_t width)
{
    if (region == 0u) {
        return width == 1u ? UINT32_C(0x5A)
                           : width == 2u ? UINT32_C(0x2345)
                                         : UINT32_C(0x62341234);
    }
    if (region == 1u) {
        return width == 1u ? UINT32_C(0x5A)
                           : width == 2u ? UINT32_C(0x2345)
                                         : UINT32_C(0x21234321);
    }
    return UINT32_C(10);
}

static bool cpu_ppu_run_boundary_store_at_cycle(
    size_t region, uint8_t width, uint64_t completion_cycle, uint64_t cost,
    uint16_t *row1_pixel, uint16_t *row2_pixel,
    uint8_t observed_memory[4], uint64_t *actual_cycle)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_trace_record records[16] = { { 0 } };
    gbl_trace_buffer trace = { records, 16u, 0u, 1u };
    uint8_t *memory;
    uint64_t observed_cycle = 0u;
    bool loaded;
    bool ran = false;
    bool stored = false;

    make_empty_image(image);
    loaded = machine_load_with_allocator(&machine, image, NULL);
    if (loaded) {
        ran = cpu_ppu_prepare_boundary_scene(&machine, region) &&
              completion_cycle >= cost &&
              gbl_machine_advance_to(&machine, completion_cycle - cost) ==
                  GBL_TIME_STATUS_OK;
    }
    if (ran) {
        machine.cpu.r0_7[0] = cpu_ppu_boundary_address(region, width);
        machine.cpu.r0_7[1] = cpu_ppu_boundary_value(region, width);
        ran = run_arm_instruction_with_trace(
            &machine, cpu_ppu_store_opcode(width), TEST_CPSR_SYSTEM,
            UINT64_C(64), &trace, &result) &&
            result.instructions == 1u &&
            result.termination == GBL_RUN_PROGRESS;
    }
    if (ran) {
        stored = cpu_ppu_store_trace_cycle(
            &trace, cpu_ppu_boundary_address(region, width), width,
            &observed_cycle) && observed_cycle == completion_cycle;
        if (row1_pixel != NULL) {
            *row1_pixel = (uint16_t)(
                (uint16_t)machine.video_frame[GBL_PPU_ROW_BYTES] |
                (uint16_t)((uint16_t)machine.video_frame[
                               GBL_PPU_ROW_BYTES + 1u]
                           << 8u));
        }
        if (actual_cycle != NULL) {
            *actual_cycle = observed_cycle;
        }
        if (gbl_machine_advance_to(
                &machine, UINT64_C(2) * GBL_PPU_LINE_CYCLES) !=
            GBL_TIME_STATUS_OK) {
            ran = false;
        }
        if (ran) {
            ran = (machine.ppu.row_coverage[0] & UINT8_C(0x06)) ==
                  UINT8_C(0x06);
        }
        if (ran && row2_pixel != NULL) {
            const size_t row2 = (size_t)GBL_PPU_ROW_BYTES * 2u;

            *row2_pixel = (uint16_t)(
                (uint16_t)machine.video_frame[row2] |
                (uint16_t)((uint16_t)machine.video_frame[row2 + 1u] << 8u));
        }
        if (ran && observed_memory != NULL) {
            if (region == 0u) {
                memory = &machine.pram[2u];
            } else if (region == 1u) {
                memory = machine.vram;
            } else {
                memory = machine.oam;
            }
            memcpy(observed_memory, memory, 4u);
        }
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return ran && stored;
}

typedef enum cpu_ppu_lane_expectation {
    CPU_PPU_LANE_DIRECT = 0,
    CPU_PPU_LANE_DUPLICATED = 1,
    CPU_PPU_LANE_IGNORED = 2
} cpu_ppu_lane_expectation;

typedef struct cpu_ppu_access_evidence_row {
    uint8_t state;
    uint8_t region;
    bool write;
    uint8_t width;
    uint64_t bus_cycles;
    gbl_bus_outcome outcome;
    cpu_ppu_lane_expectation lane;
} cpu_ppu_access_evidence_row;

typedef enum cpu_ppu_access_verdict {
    CPU_PPU_ACCESS_ACCEPT = 0,
    CPU_PPU_ACCESS_INVALID_CELL = 1,
    CPU_PPU_ACCESS_DUPLICATE_CELL = 2,
    CPU_PPU_ACCESS_MISSING_CELL = 3,
    CPU_PPU_ACCESS_COST_MISMATCH = 4,
    CPU_PPU_ACCESS_OUTCOME_MISMATCH = 5,
    CPU_PPU_ACCESS_LANE_MISMATCH = 6
} cpu_ppu_access_verdict;

static cpu_ppu_lane_expectation cpu_ppu_expected_lane(
    size_t region, bool write, uint8_t width)
{
    if (!write || width != 1u) {
        return CPU_PPU_LANE_DIRECT;
    }
    if (region == 2u) {
        return CPU_PPU_LANE_IGNORED;
    }
    return CPU_PPU_LANE_DUPLICATED;
}

static cpu_ppu_access_verdict cpu_ppu_evaluate_access_matrix(
    const cpu_ppu_access_evidence_row *rows, size_t row_count)
{
    static const uint8_t widths[] = { 1u, 2u, 4u };
    bool seen[4][3][2][3] = { false };
    size_t row_index;

    if (rows == NULL && row_count != 0u) {
        return CPU_PPU_ACCESS_INVALID_CELL;
    }
    for (row_index = 0u; row_index < row_count; ++row_index) {
        const cpu_ppu_access_evidence_row *row = &rows[row_index];
        size_t width_index;
        const size_t operation_index = row->write ? 1u : 0u;

        for (width_index = 0u; width_index < 3u; ++width_index) {
            if (widths[width_index] == row->width) {
                break;
            }
        }
        if (row->state >= 4u || row->region >= 3u || width_index == 3u) {
            return CPU_PPU_ACCESS_INVALID_CELL;
        }
        if (seen[row->state][row->region][operation_index][width_index]) {
            return CPU_PPU_ACCESS_DUPLICATE_CELL;
        }
        seen[row->state][row->region][operation_index][width_index] = true;
        if (row->bus_cycles != UINT64_C(1)) {
            return CPU_PPU_ACCESS_COST_MISMATCH;
        }
        if (row->outcome != GBL_BUS_OUTCOME_RAM) {
            return CPU_PPU_ACCESS_OUTCOME_MISMATCH;
        }
        if (row->lane != cpu_ppu_expected_lane(row->region, row->write,
                                               row->width)) {
            return CPU_PPU_ACCESS_LANE_MISMATCH;
        }
    }
    {
        size_t state;

        for (state = 0u; state < 4u; ++state) {
            size_t region;

            for (region = 0u; region < 3u; ++region) {
                size_t operation;

                for (operation = 0u; operation < 2u; ++operation) {
                    size_t width;

                    for (width = 0u; width < 3u; ++width) {
                        if (!seen[state][region][operation][width]) {
                            return CPU_PPU_ACCESS_MISSING_CELL;
                        }
                    }
                }
            }
        }
    }
    return row_count == 72u ? CPU_PPU_ACCESS_ACCEPT
                            : CPU_PPU_ACCESS_MISSING_CELL;
}

static bool cpu_ppu_boundary_pixels_match(uint16_t actual_row1,
                                          uint16_t actual_row2,
                                          uint16_t expected_row1,
                                          uint16_t expected_row2)
{
    return actual_row1 == expected_row1 && actual_row2 == expected_row2;
}

static bool cpu_ppu_execute_quoted_store(gbl_machine *machine,
                                         uint32_t address, uint8_t width,
                                         uint32_t value,
                                         gbl_bus_outcome expected_outcome)
{
    gbl_run_result result = { 0 };
    gbl_trace_record records[16] = { { 0 } };
    gbl_trace_buffer trace = { records, 16u, 0u, 1u };
    gbl_cycle_cost quote = { 0 };
    const uint64_t start_cycle = machine->master_cycles;
    bool found = false;
    size_t index;

    if (!gbl_bus_quote(machine, address, GBL_BUS_DIRECTION_WRITE, width,
                       GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_ROLE_DATA,
                       &quote) || quote.cycles != UINT64_C(1)) {
        return false;
    }
    machine->cpu.r0_7[0] = address;
    machine->cpu.r0_7[1] = value;
    if (!run_arm_instruction_with_trace(
            machine, cpu_ppu_store_opcode(width), TEST_CPSR_SYSTEM,
            UINT64_C(64), &trace, &result) ||
        result.instructions != 1u ||
        result.termination != GBL_RUN_PROGRESS) {
        return false;
    }
    for (index = 0u; index < trace.count; ++index) {
        const gbl_trace_record *record = &records[index];

        if (record->category == GBL_TRACE_BUS &&
            record->address == address && record->width == width) {
            found = record->guest_cycle == start_cycle + quote.cycles &&
                    record->access_class == GBL_BUS_CLASS_NONSEQUENTIAL &&
                    record->bus_outcome == expected_outcome;
            break;
        }
    }
    return found;
}

static bool cpu_ppu_lane_and_sample_integration(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine_time_preview preview = { 0 };
    gbl_ppu_row_capture capture = { 0 };
    uint8_t palette_sample[2] = { 0u, 0u };
    uint8_t oam_sample[2] = { 0u, 0u };
    bool loaded;

    make_empty_image(image);
    loaded = machine_load_with_allocator(&machine, image, NULL);
    if (!loaded) {
        return false;
    }
    machine.dispcnt = UINT16_C(0x0403);
    machine.ppu.dispcnt = machine.dispcnt;
    machine.pram[0] = UINT8_C(0x11);
    machine.pram[1] = UINT8_C(0x22);
    machine.vram[GBL_PPU_ROW_BYTES] = UINT8_C(0x34);
    machine.vram[GBL_PPU_ROW_BYTES + 1u] = UINT8_C(0x12);
    machine.vram[GBL_PPU_ROW_BYTES + 2u] = UINT8_C(0x56);
    machine.vram[GBL_PPU_ROW_BYTES + 3u] = UINT8_C(0x78);
    machine.vram[GBL_PPU_ROW_BYTES + 4u] = UINT8_C(0x9A);
    machine.vram[GBL_PPU_ROW_BYTES + 5u] = UINT8_C(0xBC);
    machine.oam[0] = UINT8_C(0x33);
    machine.oam[1] = UINT8_C(0x44);
    if (gbl_machine_advance_to(&machine, GBL_PPU_LINE_CYCLES) !=
        GBL_TIME_STATUS_OK) {
        gbl_machine_dispose(&machine);
        return false;
    }
    {
        const bool stores =
            cpu_ppu_execute_quoted_store(
                &machine, UINT32_C(0x05000001), 1u, UINT32_C(0xA5),
                GBL_BUS_OUTCOME_RAM) &&
            cpu_ppu_execute_quoted_store(
                &machine, UINT32_C(0x07000001), 1u, UINT32_C(0xB6),
                GBL_BUS_OUTCOME_RAM) &&
            cpu_ppu_execute_quoted_store(
                &machine, UINT32_C(0x060001E0), 1u, UINT32_C(0xAB),
                GBL_BUS_OUTCOME_RAM) &&
            cpu_ppu_execute_quoted_store(
                &machine, UINT32_C(0x060001E0), 2u, UINT32_C(0x2345),
                GBL_BUS_OUTCOME_RAM) &&
            cpu_ppu_execute_quoted_store(
                &machine, UINT32_C(0x060001E4), 4u,
                UINT32_C(0xA1B2C3D4), GBL_BUS_OUTCOME_RAM);

        if (!stores) {
            gbl_machine_dispose(&machine);
            return false;
        }
    }
    capture.cycle = GBL_PPU_LINE_CYCLES;
    capture.frame_epoch = machine.ppu.frame_epoch;
    capture.line = 1u;
    if (gbl_machine_prepare_time(&machine, machine.master_cycles,
                                 &preview) != GBL_TIME_STATUS_OK ||
        gbl_ppu_sample_read(&machine, &preview, &capture,
                            GBL_BUS_REGION_PRAM, 0u, 2u, 2u,
                            palette_sample, sizeof(palette_sample)) !=
            GBL_PPU_SAMPLE_STATUS_OK ||
        gbl_ppu_sample_read(&machine, &preview, &capture,
                            GBL_BUS_REGION_OAM, 0u, 2u, 2u, oam_sample,
                            sizeof(oam_sample)) !=
            GBL_PPU_SAMPLE_STATUS_OK) {
        gbl_machine_dispose(&machine);
        return false;
    }
    {
        const bool valid = machine.pram[0] == UINT8_C(0xA5) &&
            machine.pram[1] == UINT8_C(0xA5) &&
            machine.oam[0] == UINT8_C(0x33) &&
            machine.oam[1] == UINT8_C(0x44) &&
            machine.vram[GBL_PPU_ROW_BYTES] == UINT8_C(0x45) &&
            machine.vram[GBL_PPU_ROW_BYTES + 1u] == UINT8_C(0x23) &&
            machine.vram[GBL_PPU_ROW_BYTES + 4u] == UINT8_C(0xD4) &&
            machine.vram[GBL_PPU_ROW_BYTES + 5u] == UINT8_C(0xC3) &&
            machine.vram[GBL_PPU_ROW_BYTES + 6u] == UINT8_C(0xB2) &&
            machine.vram[GBL_PPU_ROW_BYTES + 7u] == UINT8_C(0xA1) &&
            palette_sample[0] == UINT8_C(0xA5) &&
            palette_sample[1] == UINT8_C(0xA5) &&
            oam_sample[0] == UINT8_C(0x33) &&
            oam_sample[1] == UINT8_C(0x44) &&
            machine.video_frame[GBL_PPU_ROW_BYTES] == UINT8_C(0x34) &&
            machine.video_frame[GBL_PPU_ROW_BYTES + 1u] == UINT8_C(0x12);

        gbl_machine_dispose(&machine);
        return valid;
    }
}

static bool cpu_ppu_access_policy_quotes(void)
{
    static const struct {
        uint64_t cycle;
        uint16_t dispcnt;
    } states[] = {
        { UINT64_C(100), UINT16_C(0x0403) },
        { GBL_PPU_HBLANK_CYCLES, UINT16_C(0x0403) },
        { (uint64_t)GBL_PPU_VISIBLE_LINES * GBL_PPU_LINE_CYCLES,
          UINT16_C(0x0403) },
        { UINT64_C(100), UINT16_C(0x0483) }
    };
    static const uint32_t addresses[] = {
        UINT32_C(0x05000000), UINT32_C(0x06000000), UINT32_C(0x07000000)
    };
    size_t state_index;
    bool valid = true;

    for (state_index = 0u;
         valid && state_index < sizeof(states) / sizeof(states[0]);
         ++state_index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        bool loaded;
        size_t region_index;

        make_empty_image(image);
        loaded = machine_load_with_allocator(&machine, image, NULL);
        valid = loaded;
        if (valid) {
            machine.dispcnt = states[state_index].dispcnt;
            machine.ppu.dispcnt = machine.dispcnt;
            valid = gbl_machine_advance_to(
                        &machine, states[state_index].cycle) ==
                    GBL_TIME_STATUS_OK;
        }
        for (region_index = 0u;
             valid && region_index <
                          sizeof(addresses) / sizeof(addresses[0]);
             ++region_index) {
            gbl_cycle_cost quote = { 0 };
            const gbl_bus_result write = gbl_bus_write(
                &machine, addresses[region_index], 2u,
                GBL_BUS_CLASS_NONSEQUENTIAL,
                UINT32_C(0x1234) + (uint32_t)region_index);

            valid = gbl_bus_quote(
                        &machine, addresses[region_index],
                        GBL_BUS_DIRECTION_WRITE, 2u,
                        GBL_BUS_CLASS_NONSEQUENTIAL, GBL_BUS_ROLE_DATA,
                        &quote) && quote.cycles == UINT64_C(1) &&
                    write.status == GBL_BUS_STATUS_OK &&
                    write.outcome == GBL_BUS_OUTCOME_RAM;
        }
        if (loaded) {
            gbl_machine_dispose(&machine);
        }
    }
    return valid;
}

static void test_ppu_cpu_access_boundaries(void)
{
    static const int8_t offsets[] = { -1, 0, 1 };
    static const char *const timing_names[] = { "before", "on", "after" };
    static const char *const region_names[] = { "PRAM", "VRAM", "OAM" };
    static const uint8_t widths[] = { 1u, 2u, 4u };
    const uint64_t row_start = GBL_PPU_LINE_CYCLES;
    size_t region;

    for (region = 0u; region < 3u; ++region) {
        size_t width_index;

        for (width_index = 0u; width_index < 3u; ++width_index) {
            const uint8_t width = widths[width_index];
            const uint32_t address =
                cpu_ppu_boundary_address(region, width);
            const uint32_t value = cpu_ppu_boundary_value(region, width);
            uint64_t cost = 0u;
            const bool calibrated = cpu_ppu_store_cost(
                                        address, width, value, &cost) &&
                                    cost == UINT64_C(1);
            size_t timing;

            for (timing = 0u; timing < 3u; ++timing) {
                const uint64_t completion = (uint64_t)(
                    (int64_t)row_start + (int64_t)offsets[timing]);
                uint16_t row1_pixel = UINT16_MAX;
                uint16_t row2_pixel = UINT16_MAX;
                uint8_t observed_memory[4] = { 0u, 0u, 0u, 0u };
                uint8_t expected_memory[4] = { 0u, 0u, 0u, 0u };
                uint16_t old_pixel;
                uint16_t new_pixel;
                uint16_t expected_row1;
                uint16_t expected_row2;
                uint64_t actual_cycle = 0u;
                char description[160];
                const bool ran = calibrated &&
                    cpu_ppu_run_boundary_store_at_cycle(
                        region, width, completion, cost, &row1_pixel,
                        &row2_pixel, observed_memory, &actual_cycle);

                if (region == 0u) {
                    old_pixel = UINT16_C(0x1234);
                    new_pixel = width == 1u
                                    ? UINT16_C(0x5A5A)
                                    : width == 2u ? UINT16_C(0x2345)
                                                  : UINT16_C(0x6234);
                    if (width == 1u) {
                        expected_memory[0] = UINT8_C(0x5A);
                        expected_memory[1] = UINT8_C(0x5A);
                        expected_memory[2] = UINT8_C(0x78);
                        expected_memory[3] = UINT8_C(0x56);
                    } else if (width == 2u) {
                        expected_memory[0] = UINT8_C(0x45);
                        expected_memory[1] = UINT8_C(0x23);
                        expected_memory[2] = UINT8_C(0x78);
                        expected_memory[3] = UINT8_C(0x56);
                    } else {
                        expected_memory[0] = UINT8_C(0x34);
                        expected_memory[1] = UINT8_C(0x62);
                        expected_memory[2] = UINT8_C(0x78);
                        expected_memory[3] = UINT8_C(0x56);
                    }
                } else if (region == 1u) {
                    old_pixel = UINT16_C(0x1234);
                    new_pixel = width == 1u
                                    ? UINT16_C(0x5A5A)
                                    : width == 2u ? UINT16_C(0x2345)
                                                  : UINT16_C(0x4321);
                    if (width == 1u) {
                        expected_memory[0] = UINT8_C(0x5A);
                        expected_memory[1] = UINT8_C(0x5A);
                    } else if (width == 2u) {
                        expected_memory[0] = UINT8_C(0x45);
                        expected_memory[1] = UINT8_C(0x23);
                    } else {
                        expected_memory[0] = UINT8_C(0x21);
                        expected_memory[1] = UINT8_C(0x43);
                        expected_memory[2] = UINT8_C(0x23);
                        expected_memory[3] = UINT8_C(0x21);
                    }
                } else {
                    const bool write_applies = width != 1u;

                    old_pixel = UINT16_C(0x7C00);
                    new_pixel = UINT16_C(0x4210);
                    expected_memory[0] = write_applies
                                             ? UINT8_C(10)
                                             : UINT8_C(1);
                    expected_memory[1] = 0u;
                }
                if (region != 2u) {
                    expected_row1 = timing == 0u ? new_pixel : old_pixel;
                    expected_row2 = new_pixel;
                } else if (width == 1u) {
                    expected_row1 = old_pixel;
                    expected_row2 = old_pixel;
                } else {
                    expected_row1 = timing == 0u ? new_pixel : old_pixel;
                    expected_row2 = new_pixel;
                }
                if (region == 2u && width == 1u) {
                    (void)snprintf(
                        description, sizeof(description),
                        "CPU OAM byte %s line start keeps ignored lanes and both OBJ pixels",
                        timing_names[timing]);
                } else {
                    (void)snprintf(
                        description, sizeof(description),
                        "CPU %s width %u %s line start samples old/new pixels and later row",
                        region_names[region], (unsigned int)width,
                        timing_names[timing]);
                }
                test_case(ran && actual_cycle == completion &&
                              row1_pixel == expected_row1 &&
                              row2_pixel == expected_row2 &&
                              memcmp(observed_memory, expected_memory,
                                     sizeof(expected_memory)) == 0,
                          description);
                (void)printf(
                    "# ppu.access-boundary region=%s width=%u timing=%s completion_cycle=%llu row1=%04X row2=%04X\n",
                    region_names[region], (unsigned int)width,
                    timing_names[timing],
                    (unsigned long long)actual_cycle,
                    (unsigned int)row1_pixel, (unsigned int)row2_pixel);
            }
        }
    }
}

static void test_ppu_cpu_access_controls(void)
{
    cpu_ppu_access_evidence_row rows[72];
    cpu_ppu_access_evidence_row mutant[72];
    static const uint8_t widths[] = { 1u, 2u, 4u };
    size_t row_index = 0u;
    size_t state;
    uint16_t row1_pixel = 0u;
    uint16_t row2_pixel = 0u;
    uint8_t observed_memory[4] = { 0u, 0u, 0u, 0u };
    uint64_t actual_cycle = 0u;
    bool clean_pixels;

    for (state = 0u; state < 4u; ++state) {
        size_t region;

        for (region = 0u; region < 3u; ++region) {
            size_t operation;

            for (operation = 0u; operation < 2u; ++operation) {
                size_t width_index;

                for (width_index = 0u; width_index < 3u; ++width_index) {
                    rows[row_index++] = (cpu_ppu_access_evidence_row){
                        (uint8_t)state, (uint8_t)region, operation != 0u,
                        widths[width_index], UINT64_C(1),
                        GBL_BUS_OUTCOME_RAM,
                        cpu_ppu_expected_lane(region, operation != 0u,
                                              widths[width_index])
                    };
                }
            }
        }
    }
    test_case(row_index == 72u &&
                  cpu_ppu_evaluate_access_matrix(rows, row_index) ==
                      CPU_PPU_ACCESS_ACCEPT,
              "clean CPU PPU access matrix evidence is accepted");
    test_case(cpu_ppu_evaluate_access_matrix(rows, row_index - 1u) ==
                  CPU_PPU_ACCESS_MISSING_CELL,
              "one missing CPU access cell is rejected as incomplete coverage");

    memcpy(mutant, rows, sizeof(rows));
    mutant[71] = mutant[70];
    test_case(cpu_ppu_evaluate_access_matrix(mutant, row_index) ==
                  CPU_PPU_ACCESS_DUPLICATE_CELL,
              "one duplicated CPU access cell is rejected as a duplicate");

    memcpy(mutant, rows, sizeof(rows));
    mutant[3].bus_cycles = UINT64_C(2);
    test_case(cpu_ppu_evaluate_access_matrix(mutant, row_index) ==
                  CPU_PPU_ACCESS_COST_MISMATCH,
              "one altered CPU video bus cost is rejected for its cost mismatch");

    memcpy(mutant, rows, sizeof(rows));
    mutant[3].lane = CPU_PPU_LANE_DIRECT;
    test_case(cpu_ppu_evaluate_access_matrix(mutant, row_index) ==
                  CPU_PPU_ACCESS_LANE_MISMATCH,
              "one wrong PRAM byte-lane expectation is rejected for its lane mismatch");

    clean_pixels = cpu_ppu_run_boundary_store_at_cycle(
        1u, 2u, GBL_PPU_LINE_CYCLES, UINT64_C(1), &row1_pixel,
        &row2_pixel, observed_memory, &actual_cycle) &&
        actual_cycle == GBL_PPU_LINE_CYCLES;
    test_case(clean_pixels &&
                  cpu_ppu_boundary_pixels_match(
                      row1_pixel, row2_pixel, UINT16_C(0x1234),
                      UINT16_C(0x2345)),
              "clean same-cycle CPU VRAM pixel evidence is accepted");
    test_case(clean_pixels &&
                  !cpu_ppu_boundary_pixels_match(
                      row1_pixel, row2_pixel, UINT16_C(0x1235),
                      UINT16_C(0x5678)),
              "one wrong expected boundary pixel is rejected semantically");
}

static void test_ppu_cpu_store_boundaries(void)
{
    static const int8_t offsets[] = { -1, 0, 1 };
    static const uint16_t expected_pixels[] = {
        UINT16_C(0x2345), UINT16_C(0x1234), UINT16_C(0x1234)
    };
    const uint32_t vram_address = UINT32_C(0x060001E0);
    const uint64_t row_start = GBL_PPU_LINE_CYCLES;
    uint64_t vram_cost = 0u;
    size_t index;
    bool calibrated = cpu_ppu_store_cost(
        vram_address, 2u, UINT32_C(0x2345), &vram_cost);

    calibrated = calibrated && vram_cost < row_start;
    for (index = 0u; index < sizeof(offsets) / sizeof(offsets[0]); ++index) {
        const uint64_t completion = (uint64_t)((int64_t)row_start +
                                                offsets[index]);
        uint16_t sampled_pixel = 0u;
        uint64_t actual_cycle = 0u;
        const bool ran = calibrated && cpu_ppu_run_store_at_cycle(
            vram_address, 2u, UINT32_C(0x2345), completion, vram_cost,
            &sampled_pixel, &actual_cycle);

        test_case(ran && actual_cycle == completion &&
                      sampled_pixel == expected_pixels[index],
                  "real STRH completion before, on, and after line start has the selected row visibility");
    }

    {
        const uint32_t dispcnt_address = UINT32_C(0x04000000);
        uint64_t register_cost = 0u;
        const bool register_calibrated = cpu_ppu_store_cost(
            dispcnt_address, 2u, UINT32_C(0x0483), &register_cost);


        for (index = 0u; index < sizeof(offsets) / sizeof(offsets[0]);
             ++index) {
            const uint64_t completion = (uint64_t)((int64_t)row_start +
                                                    offsets[index]);
            uint16_t sampled_pixel = UINT16_MAX;
            uint64_t actual_cycle = 0u;
            const bool ran = register_calibrated &&
                cpu_ppu_run_store_at_cycle(
                    dispcnt_address, 2u, UINT32_C(0x0483), completion,
                    register_cost, &sampled_pixel, &actual_cycle);
            const uint16_t expected = index == 0u
                                          ? UINT16_C(0x7FFF)
                                          : UINT16_C(0x1234);

            test_case(ran && actual_cycle == completion &&
                          sampled_pixel == expected,
                      "real DISPCNT STRH keeps the same-cycle line sample ahead of the register write");
        }
    }
    test_case(cpu_ppu_lane_and_sample_integration(),
              "CPU byte, halfword, and word stores keep PRAM/VRAM/OAM lanes and sampled memory canonical");
    test_case(cpu_ppu_access_policy_quotes(),
              "CPU video-memory requests keep one-cycle RAM access in drawing, HBlank, VBlank, and forced blank");
}

static void test_ppu_latch_cpu_paths(void)
{
    {
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        gbl_trace_record records[32] = { { 0 } };
        gbl_trace_buffer trace = { records, 32u, 0u, 1u };
        const uint64_t row_start = UINT64_C(159) * UINT64_C(1232);
        const uint32_t row_address =
            UINT32_C(0x06000000) + UINT32_C(159) * UINT32_C(480);
        const uint64_t cpu_start = row_start - UINT64_C(2);
        bool valid = prepare_irq_boundary_machine_before_ppu(&machine, false);

        if (valid) {
            machine.dispcnt = UINT16_C(0x0403);
            machine.ppu.dispcnt = UINT16_C(0x0403);
            valid = gbl_machine_advance_to(&machine, cpu_start) ==
                    GBL_TIME_STATUS_OK;
        }
        if (valid) {
            machine.cpu.r0_7[0] = row_address;
            machine.cpu.r0_7[1] = UINT32_C(0x22222222);
            machine.cpu.r0_7[2] = UINT32_C(0x33333333);
            valid = run_arm_instruction_with_trace(
                &machine, UINT32_C(0xE8A00006), TEST_CPSR_SYSTEM,
                UINT64_C(64), &trace, &result);
        }
        test_case(valid && result.instructions == 1u &&
                      result.termination == GBL_RUN_PROGRESS &&
                      machine.master_cycles < UINT64_C(197120) &&
                      machine.ppu.capture_state ==
                          GBL_VIDEO_CAPTURE_INCOMPLETE &&
                      machine.video_frame[
                          (size_t)159u * GBL_PPU_ROW_BYTES] ==
                          UINT8_C(0x22) &&
                      machine.video_frame[
                          (size_t)159u * GBL_PPU_ROW_BYTES + 1u] ==
                          UINT8_C(0x22) &&
                      machine.video_frame[
                          (size_t)159u * GBL_PPU_ROW_BYTES + 4u] == 0u &&
                      machine.video_frame[
                          (size_t)159u * GBL_PPU_ROW_BYTES + 5u] == 0u,
                  "ARM STM crossing the final visible row keeps the frame incomplete until line 160");
        gbl_machine_dispose(&machine);
    }

    {
        gbl_machine machine = { 0 };
        gbl_machine_time_preview preview = { 0 };
        const gbl_time_operation operations[3] = {
            { GBL_TIME_OPERATION_BUS_WRITE, 2u,
              UINT32_C(0x060001E0), UINT32_C(0x2468), UINT64_C(1) },
            { GBL_TIME_OPERATION_INTERNAL, 0u, 0u, 0u, UINT64_C(1) },
            { GBL_TIME_OPERATION_BUS_WRITE, 2u,
              UINT32_C(0x060001E2), UINT32_C(0xACE0), UINT64_C(1) }
        };
        bool valid = prepare_irq_boundary_machine_before_ppu(&machine, false);

        if (valid) {
            machine.dispcnt = UINT16_C(0x0403);
            machine.ppu.dispcnt = UINT16_C(0x0403);
            machine.vram[GBL_PPU_ROW_BYTES] = UINT8_C(0xAA);
            machine.vram[GBL_PPU_ROW_BYTES + 1u] = UINT8_C(0xAA);
            machine.vram[GBL_PPU_ROW_BYTES + 2u] = UINT8_C(0xBB);
            machine.vram[GBL_PPU_ROW_BYTES + 3u] = UINT8_C(0xBB);
            valid = gbl_machine_advance_to(&machine, UINT64_C(1230)) ==
                    GBL_TIME_STATUS_OK;
        }
        valid = valid &&
            gbl_machine_prepare_operations(&machine, operations, 3u,
                                           &preview) == GBL_TIME_STATUS_OK;
        if (valid) {
            gbl_machine_commit_time(&machine, &preview);
        }
        test_case(valid &&
                      machine.video_frame[GBL_PPU_ROW_BYTES] ==
                          UINT8_C(0x68) &&
                      machine.video_frame[GBL_PPU_ROW_BYTES + 1u] ==
                          UINT8_C(0x24) &&
                      machine.video_frame[GBL_PPU_ROW_BYTES + 2u] ==
                          UINT8_C(0xBB) &&
                      machine.video_frame[GBL_PPU_ROW_BYTES + 3u] ==
                          UINT8_C(0x3B),
                  "ordered preflight exposes earlier writes and excludes later writes at row sampling");
        gbl_machine_dispose(&machine);
    }
}

static void test_irq_refusal_contract(void)
{
    gbl_machine machine = { 0 };
    gbl_run_result result = { GBL_RUN_PROGRESS, GBL_RUN_REASON_UNIT_LIMIT,
                              71u, 72u, 73u, 74u , 0u, 0u, 0u, GBL_CPU_POWER_CAUSE_NONE, 0u, 0u, 0u, 0u, 0u, 0u, false, { 0 }, false, { 0 } };
    bool valid = prepare_irq_boundary_machine(&machine, false);
    gbl_trace_record records[1] = { { 0 } };
    gbl_trace_buffer trace = { records, 0u, 0u, UINT64_C(19) };

    if (valid) {
        machine.interrupt_flags = 8u;
        machine.interrupt_enable = 8u;
        machine.interrupt_master_enable = 1u;
    }
    if (valid) {
        const gbl_machine before = machine;
        const bool zero = run_units(&machine, 0u, 0u, &result);
        test_case(zero && result.cycles == 0u &&
                      gbl_test_canonical_equal(&before, &machine) &&
                      !machine.cpu.irq_observation.sampled,
                  "zero cycle budget leaves the pending IRQ boundary unsampled");
    } else {
        test_case(false, "zero cycle budget leaves the pending IRQ boundary unsampled");
    }

    if (valid) {
        const gbl_machine before = machine;
        const bool refused = run_traced_units(
            &machine, 8u, 0u, GBL_TRACE_EXCEPTION, &trace, &result);
        test_case(refused && result.termination == GBL_RUN_TRACE_OUTPUT_FULL &&
                      result.reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL &&
                      gbl_test_canonical_equal(&before, &machine) &&
                      trace.count == 0u && trace.next_sequence == 19u &&
                      records[0].opcode == 0u,
                  "trace-capacity refusal preserves machine, trace bytes and sequence");
    } else {
        test_case(false, "trace-capacity refusal preserves machine, trace bytes and sequence");
    }

    if (valid) {
        gbl_trace_record sequence_record;
        gbl_trace_record sequence_before;
        gbl_trace_buffer sequence_trace = {
            &sequence_record, 1u, 0u, UINT64_MAX
        };
        const gbl_machine before = machine;
        gbl_run_result sequence_result = { 0 };
        memset(&sequence_record, 0xA5, sizeof(sequence_record));
        memcpy(&sequence_before, &sequence_record, sizeof(sequence_record));
        {
            const bool refused = run_traced_units(
                &machine, 8u, 0u, GBL_TRACE_EXCEPTION, &sequence_trace,
                &sequence_result);
            test_case(refused &&
                          sequence_result.reason ==
                              GBL_RUN_REASON_TRACE_OUTPUT_FULL &&
                          gbl_test_canonical_equal(&before, &machine) &&
                          sequence_trace.count == 0u &&
                          sequence_trace.next_sequence == UINT64_MAX &&
                          memcmp(&sequence_record, &sequence_before,
                                 sizeof(sequence_record)) == 0,
                      "trace-sequence overflow preserves entry and caller record bytes");
        }
    } else {
        test_case(false, "trace-sequence overflow preserves entry and caller record bytes");
    }

    if (valid) {
        machine_set_synthetic_cpu_clock(&machine, UINT64_MAX);
        {
            const gbl_machine before = machine;
            const bool refused = run_units(&machine, 1u, 0u, &result);
            test_case(refused && result.reason == GBL_RUN_REASON_COUNTER_OVERFLOW &&
                          gbl_test_canonical_equal(&before, &machine),
                      "IRQ cycle overflow refuses the whole asynchronous entry");
        }
    } else {
        test_case(false, "IRQ cycle overflow refuses the whole asynchronous entry");
    }

    {
        gbl_machine split_machine = { 0 };
        gbl_machine unsplit_machine = { 0 };
        gbl_run_result split_result = { 0 };
        gbl_run_result unsplit_result = { 0 };
        gbl_bus_result split_timer = { 0 };
        gbl_bus_result unsplit_timer = { 0 };
        bool split = prepare_irq_boundary_machine(&split_machine, false) &&
            prepare_irq_boundary_machine(&unsplit_machine, false);
        if (split) {
            split_timer = gbl_bus_write(&split_machine,
                UINT32_C(0x04000100), 4u, GBL_BUS_CLASS_NONSEQUENTIAL,
                UINT32_C(0x00C0FFFF));
            unsplit_timer = gbl_bus_write(&unsplit_machine,
                UINT32_C(0x04000100), 4u, GBL_BUS_CLASS_NONSEQUENTIAL,
                UINT32_C(0x00C0FFFF));
            split = split_timer.status == GBL_BUS_STATUS_OK &&
                    unsplit_timer.status == GBL_BUS_STATUS_OK;
        }
        if (split) {
            split_machine.interrupt_enable = 8u;
            split_machine.interrupt_master_enable = 1u;
            unsplit_machine.interrupt_enable = 8u;
            unsplit_machine.interrupt_master_enable = 1u;
        }
        split = split && run_units(&split_machine, 6u, 0u, &split_result) &&
            split_result.termination == GBL_RUN_TIMEOUT &&
            split_result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
            split_result.instructions == 1u;
        if (split) {
            split = run_units(&split_machine, 1u, 0u, &split_result) &&
                split_result.reason == GBL_RUN_REASON_GUEST_STOP &&
                split_result.instructions == 0u &&
                split_machine.cpu.last_exception.kind == GBL_EXCEPTION_IRQ &&
                split_machine.cpu.irq_observation.entered;
        }
        if (split) {
            split = run_units(&unsplit_machine, 7u, 0u, &unsplit_result) &&
                unsplit_result.reason == GBL_RUN_REASON_GUEST_STOP &&
                unsplit_result.instructions == 1u &&
                unsplit_machine.cpu.last_exception.kind == GBL_EXCEPTION_IRQ &&
                gbl_test_canonical_equal(&split_machine, &unsplit_machine);
        }
        test_case(split,
                  "timer IRQ split-run resumes the same pending boundary as an unsplit run");
        gbl_machine_dispose(&split_machine);
        gbl_machine_dispose(&unsplit_machine);
    }
    gbl_machine_dispose(&machine);
}

static void test_irq_timer_boundary_adjacency(void)
{
    gbl_machine probe = { 0 };
    gbl_machine before = { 0 };
    gbl_machine exact = { 0 };
    gbl_machine after = { 0 };
    gbl_run_result result = { 0 };
    uint64_t instruction_cycles = 0u;
    uint64_t cpu_start_cycle = 0u;
    bool valid = prepare_irq_boundary_machine(&probe, false) &&
                 run_units(&probe, UINT64_C(64), 1u, &result) &&
                 result.instructions == 1u && result.cycles != 0u;

    if (valid) {
        instruction_cycles = result.cycles;
        valid = prepare_irq_boundary_machine(&before, false) &&
                prepare_irq_boundary_machine(&exact, false) &&
                prepare_irq_boundary_machine(&after, false);
        cpu_start_cycle = before.master_cycles + 1u;
    }
    if (valid && instruction_cycles > 2u) {
        const uint64_t event_cycles[3] = {
            cpu_start_cycle + instruction_cycles - 1u,
            cpu_start_cycle + instruction_cycles,
            cpu_start_cycle + instruction_cycles + 1u
        };
        gbl_machine *machines[3] = { &before, &exact, &after };
        uint8_t index;

        for (index = 0u; index < 3u && valid; ++index) {
            const uint16_t reload = (uint16_t)(UINT32_C(0x10000) -
                (event_cycles[index] - cpu_start_cycle));
            const uint32_t timer_value =
                ((uint32_t)UINT8_C(0xC0) << 16u) | reload;
            const gbl_bus_result timer_write = gbl_bus_write(
                machines[index], UINT32_C(0x04000100), 4u,
                GBL_BUS_CLASS_NONSEQUENTIAL, timer_value);

            valid = timer_write.status == GBL_BUS_STATUS_OK &&
                    machines[index]->events[0].cycle == event_cycles[index];
            machines[index]->interrupt_enable = 8u;
            machines[index]->interrupt_master_enable = 1u;
        }
    } else {
        valid = false;
    }
    if (valid) {
        valid = run_units(&before, instruction_cycles, 1u, &result) &&
                result.instructions == 1u && before.master_cycles ==
                    cpu_start_cycle + instruction_cycles &&
                before.interrupt_flags == 8u &&
                run_units(&exact, instruction_cycles, 1u, &result) &&
                result.instructions == 1u && exact.master_cycles ==
                    cpu_start_cycle + instruction_cycles &&
                exact.interrupt_flags == 8u &&
                run_units(&after, instruction_cycles, 1u, &result) &&
                result.instructions == 1u && after.master_cycles ==
                    cpu_start_cycle + instruction_cycles &&
                after.interrupt_flags == 0u;
    }
    if (valid) {
        valid = run_units(&before, 1u, 0u, &result) &&
                result.reason == GBL_RUN_REASON_GUEST_STOP &&
                before.cpu.irq_observation.sample_cycle ==
                    cpu_start_cycle + instruction_cycles &&
                before.cpu.irq_observation.interrupt_flags == 8u &&
                before.cpu.irq_observation.entered &&
                run_units(&exact, 1u, 0u, &result) &&
                result.reason == GBL_RUN_REASON_GUEST_STOP &&
                exact.cpu.irq_observation.sample_cycle ==
                    cpu_start_cycle + instruction_cycles &&
                exact.cpu.irq_observation.interrupt_flags == 8u &&
                exact.cpu.irq_observation.entered;
    }
    if (valid) {
        valid = run_units(&after, instruction_cycles, 1u, &result) &&
                result.instructions == 1u &&
                after.interrupt_flags == 8u &&
                after.master_cycles ==
                    cpu_start_cycle + instruction_cycles * 2u &&
                run_units(&after, 1u, 0u, &result) &&
                result.reason == GBL_RUN_REASON_GUEST_STOP &&
                after.cpu.irq_observation.sample_cycle ==
                    cpu_start_cycle + instruction_cycles * 2u &&
                after.cpu.irq_observation.interrupt_flags == 8u &&
                after.cpu.irq_observation.entered;
    }
    test_case(valid,
              "timer IF is sampled one cycle before, at, and after a measured CPU boundary");
    gbl_machine_dispose(&probe);
    gbl_machine_dispose(&before);
    gbl_machine_dispose(&exact);
    gbl_machine_dispose(&after);
}

static void test_power_boundary(void)
{
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool prepared = prepare_irq_boundary_machine(&machine, false);

    if (prepared) {
        const gbl_bus_result timer = gbl_bus_write(
            &machine, UINT32_C(0x04000100), 4u,
            GBL_BUS_CLASS_NONSEQUENTIAL, UINT32_C(0x00C0FFFE));
        prepared = timer.status == GBL_BUS_STATUS_OK &&
                   machine.event_count == 2u &&
                   machine.events[0].kind ==
                       (uint8_t)GBL_EVENT_KIND_TIMER_OVERFLOW &&
                   machine.events[0].cycle == UINT64_C(3) &&
                   machine.events[0].priority == 0u &&
                   machine.events[0].live &&
                   machine.events[1].kind ==
                       (uint8_t)GBL_EVENT_KIND_PPU_BOUNDARY &&
                   machine.events[1].cycle == GBL_PPU_HBLANK_CYCLES &&
                   machine.events[1].priority == 9u &&
                   machine.events[1].live &&
                   machine.events[1].generation == machine.ppu.generation;
    }
    test_case(prepared,
              "Timer 0 is scheduled at the exact cycle for a HALT wake");

    if (prepared) {
        prepared = gbl_machine_set_power_state(
                       &machine, GBL_MACHINE_POWER_HALTED) ==
                   GBL_TIME_STATUS_OK;
    }
    test_case(prepared && machine.power_state == GBL_MACHINE_POWER_HALTED,
              "internal power seam establishes HALT");
    {
        const gbl_machine_power_state before = machine.power_state;
        const gbl_time_status invalid = gbl_machine_set_power_state(
            &machine, (gbl_machine_power_state)99);
        test_case(prepared && invalid == GBL_TIME_STATUS_INVALID_ARGUMENT &&
                      machine.power_state == before,
                  "invalid internal power state is refused atomically");
    }
    {
        gbl_machine uninitialized = { 0 };
        test_case(gbl_machine_set_power_state(
                      &uninitialized, GBL_MACHINE_POWER_HALTED) ==
                      GBL_TIME_STATUS_INVALID_ARGUMENT &&
                      gbl_machine_set_power_state(
                          NULL, GBL_MACHINE_POWER_HALTED) ==
                          GBL_TIME_STATUS_INVALID_ARGUMENT,
                  "power seam rejects null and uninitialized machines");
    }
    if (prepared) {
        machine.interrupt_enable = UINT16_C(0x0008);
        machine.interrupt_master_enable = 0u;
        machine.cpu.cpsr |= UINT32_C(0x00000080);
    }
    {
        const bool ran = prepared &&
            run_units(&machine, UINT64_C(2), 0u, &result);
        test_case(ran && result.termination == GBL_RUN_TIMEOUT &&
                      result.cycles == UINT64_C(2) &&
                      result.wait_cycles == UINT64_C(2) &&
                      machine.master_cycles == UINT64_C(3),
                  "HALT wait advances to the event within the exact budget");
        test_case(ran && result.instructions == 0u &&
                      machine.cpu.retired_instructions == 0u &&
                      (machine.interrupt_flags & UINT16_C(0x0008)) != 0u &&
                      result.wake_cycle == UINT64_C(3) &&
                      result.wake_source_mask == UINT16_C(0x0008) &&
                      result.power_cause == GBL_CPU_POWER_CAUSE_WAKE_EVENT &&
                      machine.power_state == GBL_MACHINE_POWER_RUNNING &&
                      machine.cpu.last_exception.kind == GBL_EXCEPTION_NONE &&
                      !machine.cpu.irq_observation.accepted &&
                      !machine.cpu.irq_observation.entered,
                  "masked Timer 0 request wakes without retirement or IRQ entry");
    }
    gbl_machine_dispose(&machine);
}

static void test_dma_tracer(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_options options = { 0 };
    gbl_run_result result = { 0 };
    gbl_cycle_cost source_quote = { 0 };
    gbl_cycle_cost destination_quote = { 0 };
    gbl_trace_record records[2] = { { 0 }, { 0 } };
    gbl_trace_buffer trace = { records, 2u, 0u, 0u };
    gbl_bus_result bus_result;
    gbl_input_event input_event;
    bool valid;

    make_empty_image(image);
    write_word(image, 0u, UINT32_C(0xE3A07042));
    write_word(image, 4u, UINT32_C(0xEAFFFFFE));
    write_halfword(image, 0x80u, UINT16_C(0xBEEF));
    valid = machine_load(&machine, image);
    if (valid) {
        machine.iwram[0x20u] = UINT8_C(0xA5);
        machine.iwram[0x21u] = UINT8_C(0x5A);
        machine.iwram[0x22u] = UINT8_C(0xC3);
        bus_result = gbl_bus_write(&machine, UINT32_C(0x040000D4), 4u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT32_C(0x08000080));
        valid = bus_result.status == GBL_BUS_STATUS_OK &&
                bus_result.outcome == GBL_BUS_OUTCOME_IO_DMA_SUBSET;
    }
    if (valid) {
        bus_result = gbl_bus_write(&machine, UINT32_C(0x040000D8), 4u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT32_C(0x03000020));
        valid = bus_result.status == GBL_BUS_STATUS_OK &&
                bus_result.outcome == GBL_BUS_OUTCOME_IO_DMA_SUBSET;
    }
    if (valid) {
        bus_result = gbl_bus_write(&machine, UINT32_C(0x040000DC), 2u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL, 1u);
        valid = bus_result.status == GBL_BUS_STATUS_OK &&
                bus_result.outcome == GBL_BUS_OUTCOME_IO_DMA_SUBSET;
    }
    if (valid) {
        bus_result = gbl_bus_write(&machine, UINT32_C(0x040000DE), 2u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT16_C(0x8000));
        valid = bus_result.status == GBL_BUS_STATUS_OK &&
                bus_result.outcome == GBL_BUS_OUTCOME_IO_DMA_SUBSET;
    }
    if (valid) {
        bus_result = gbl_bus_write(&machine, UINT32_C(0x04000100), 4u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT32_C(0x00C0FFFC));
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    if (valid) {
        input_event = (gbl_input_event){ machine.master_cycles + 4u, 1u };
        valid = gbl_machine_set_input_timeline(&machine, &input_event, 1u) ==
                GBL_TIME_STATUS_OK;
    }
    options.cycle_budget = UINT64_C(64);
    options.unit_limit = UINT64_C(2);
    options.category_mask = (uint32_t)GBL_TRACE_DMA;
    options.trace_buffer = &trace;
    if (valid) {
        valid = gbl_bus_quote(&machine, UINT32_C(0x08000080),
                              GBL_BUS_DIRECTION_READ, 2u,
                              GBL_BUS_CLASS_NONSEQUENTIAL,
                              GBL_BUS_ROLE_DATA, &source_quote) &&
                source_quote.cycles == UINT64_C(5) &&
                source_quote.provenance == GBL_CYCLE_COST_SOURCE_BACKED &&
                strcmp(source_quote.model,
                       "nintendo-agb-programming-manual-v1.1") == 0 &&
                gbl_bus_quote(&machine, UINT32_C(0x03000020),
                              GBL_BUS_DIRECTION_WRITE, 2u,
                              GBL_BUS_CLASS_NONSEQUENTIAL,
                              GBL_BUS_ROLE_DATA, &destination_quote) &&
                destination_quote.cycles == UINT64_C(1) &&
                destination_quote.provenance ==
                    GBL_CYCLE_COST_PROJECT_SELECTED;
    }
    if (valid) {
        valid = gbl_cpu_run(&machine, &options, &result) ==
                    GBL_RUN_STATUS_OK &&
                result.instructions == 1u &&
                machine.cpu.r0_7[7] == UINT32_C(0x42) &&
                machine.iwram[0x20u] == UINT8_C(0xEF) &&
                machine.iwram[0x21u] == UINT8_C(0xBE) &&
                machine.iwram[0x22u] == UINT8_C(0xC3) &&
                machine.pressed_keys == UINT16_C(1) &&
                (machine.interrupt_flags & UINT16_C(8)) != 0u &&
                result.dma_startup_cycles == UINT64_C(2) &&
                result.dma_source_cycles == UINT64_C(5) &&
                result.dma_destination_cycles == UINT64_C(1) &&
                result.dma_completed_units == UINT64_C(1) &&
                result.dma_pause_cycles == UINT64_C(8) &&
                result.cycles == result.bus_cycles + result.internal_cycles +
                                     result.wait_cycles &&
                trace.count == 2u && trace.next_sequence == UINT64_C(2) &&
                records[0].category == GBL_TRACE_DMA &&
                records[0].bus_owner == GBL_MACHINE_BUS_OWNER_DMA &&
                records[0].dma_channel == 3u &&
                records[0].dma_startup_cycles == UINT64_C(2) &&
                records[0].dma_remaining == 1u &&
                records[0].dma_completed == 0u &&
                records[1].category == GBL_TRACE_DMA &&
                records[1].dma_source_cycles == UINT64_C(5) &&
                records[1].dma_destination_cycles == UINT64_C(1) &&
                records[1].dma_source_sequence ==
                    GBL_BUS_CLASS_NONSEQUENTIAL &&
                records[1].dma_destination_sequence ==
                    GBL_BUS_CLASS_NONSEQUENTIAL &&
                records[1].dma_remaining == 0u &&
                records[1].dma_completed == UINT64_C(1);
    }
    test_case(valid,
              "DMA3 copies one ROM halfword, advances live devices, pauses CPU, then resumes it");
    gbl_machine_dispose(&machine);
}

static bool prepare_sound_dma_trace_machine(
    gbl_machine *machine, const uint32_t source_words[4])
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_bus_result bus_result;
    size_t index;
    bool valid;

    make_empty_image(image);
    write_word(image, 0u, UINT32_C(0xE3A07042));
    write_word(image, 4u, UINT32_C(0xEAFFFFFE));
    valid = machine_load(machine, image);
    for (index = 0u; valid && index < 4u; ++index) {
        const size_t offset = 0x100u + index * 4u;
        const uint32_t word = source_words[index];

        machine->ewram[offset] = (uint8_t)word;
        machine->ewram[offset + 1u] = (uint8_t)(word >> 8u);
        machine->ewram[offset + 2u] = (uint8_t)(word >> 16u);
        machine->ewram[offset + 3u] = (uint8_t)(word >> 24u);
    }
    for (index = 0u; valid && index < 4u; ++index) {
        bus_result = gbl_bus_write(
            machine, UINT32_C(0x040000A0), 4u,
            GBL_BUS_CLASS_NONSEQUENTIAL,
            UINT32_C(0x01020304) + (uint32_t)index * UINT32_C(0x10101010));
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    if (valid) {
        bus_result = gbl_bus_write(machine, UINT32_C(0x040000A0), 1u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT32_C(0x7E));
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    if (valid) {
        bus_result = gbl_bus_write(machine, UINT32_C(0x040000BC), 4u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT32_C(0x02000100));
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    if (valid) {
        bus_result = gbl_bus_write(machine, UINT32_C(0x040000C0), 4u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT32_C(0x03000100));
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    if (valid) {
        bus_result = gbl_bus_write(machine, UINT32_C(0x040000C4), 2u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL, 1u);
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    if (valid) {
        bus_result = gbl_bus_write(machine, UINT32_C(0x040000C6), 2u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT16_C(0xB000));
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    if (valid) {
        bus_result = gbl_bus_write(machine, UINT32_C(0x04000100), 2u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT16_C(0xFFFC));
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    if (valid) {
        bus_result = gbl_bus_write(machine, UINT32_C(0x04000102), 2u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT16_C(0x0080));
        valid = bus_result.status == GBL_BUS_STATUS_OK &&
                gbl_machine_advance_to(
                    machine, machine->master_cycles + UINT64_C(16)) ==
                    GBL_TIME_STATUS_OK &&
                machine->audio.fifo[0].count == 16u &&
                machine->dma_channels[1].pending;
    }
    if (valid) {
        bus_result = gbl_bus_write(machine, UINT32_C(0x04000102), 2u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL, 0u);
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    return valid;
}

static void test_sound_dma_tracer(void)
{
    static const uint32_t source_words[4] = {
        UINT32_C(0xA1A2A3A4), UINT32_C(0xB1B2B3B4),
        UINT32_C(0xC1C2C3C4), UINT32_C(0xD1D2D3D4)
    };
    gbl_machine machine = { 0 };
    gbl_run_options options = { 0 };
    gbl_run_result result = { 0 };
    gbl_trace_record records[5] = { { 0 } };
    gbl_trace_buffer trace = { records, 5u, 0u, 0u };
    uint64_t source_cycles = 0u;
    uint64_t destination_cycles = 0u;
    size_t index;
    bool valid;

    valid = prepare_sound_dma_trace_machine(&machine, source_words);
    options.cycle_budget = UINT64_C(128);
    options.unit_limit = UINT64_C(2);
    options.category_mask = (uint32_t)GBL_TRACE_DMA;
    options.trace_buffer = &trace;
    if (valid) {
        valid = gbl_cpu_run(&machine, &options, &result) ==
                    GBL_RUN_STATUS_OK &&
                result.termination == GBL_RUN_PROGRESS &&
                result.instructions == UINT64_C(1) &&
                result.dma_completed_units == UINT64_C(4) &&
                trace.count == 5u && trace.next_sequence == UINT64_C(5) &&
                records[0].dma_channel == 1u &&
                records[0].dma_startup_cycles == UINT64_C(2) &&
                records[0].dma_remaining == 4u &&
                records[0].dma_completed == 0u;
    }
    for (index = 0u; valid && index < 4u; ++index) {
        const gbl_trace_record *record = &records[index + 1u];

        source_cycles += record->dma_source_cycles;
        destination_cycles += record->dma_destination_cycles;
        valid = record->dma_channel == 1u && record->dma_width == 4u &&
                record->dma_source_address ==
                    UINT32_C(0x02000100) + (uint32_t)index * 4u &&
                record->dma_destination_address == UINT32_C(0x040000A0) &&
                record->dma_value == source_words[index] &&
                record->dma_remaining == 3u - (uint32_t)index &&
                record->dma_completed == index + 1u;
    }
    valid = valid && result.dma_startup_cycles == UINT64_C(2) &&
            result.dma_source_cycles == source_cycles &&
            result.dma_destination_cycles == destination_cycles &&
            result.dma_pause_cycles ==
                UINT64_C(2) + source_cycles + destination_cycles &&
            machine.audio.fifo[0].count == 32u;
    test_case(valid,
              "CPU scheduling accounts and traces sound startup and all four ordered FIFO words");
    gbl_machine_dispose(&machine);

    {
        gbl_machine limited_machine = { 0 };
        gbl_run_options limited_options = { 0 };
        gbl_run_result limited_result = { 0 };
        gbl_trace_record limited_records[4] = {
            { .sequence = 91u, .guest_cycle = 92u },
            { .sequence = 93u, .guest_cycle = 94u },
            { .sequence = 95u, .guest_cycle = 96u },
            { .sequence = 97u, .guest_cycle = 98u }
        };
        gbl_trace_record limited_before[4];
        gbl_trace_buffer limited_trace = { limited_records, 4u, 0u, 7u };
        const bool prepared = prepare_sound_dma_trace_machine(
            &limited_machine, source_words);
        const uint64_t snapshot = gbl_test_canonical_digest(&limited_machine);
        bool refused;

        memcpy(limited_before, limited_records, sizeof(limited_before));
        limited_options.cycle_budget = UINT64_C(128);
        limited_options.unit_limit = UINT64_C(2);
        limited_options.category_mask = (uint32_t)GBL_TRACE_DMA;
        limited_options.trace_buffer = &limited_trace;
        refused = prepared &&
                  gbl_cpu_run(&limited_machine, &limited_options,
                              &limited_result) == GBL_RUN_STATUS_OK &&
                  limited_result.termination == GBL_RUN_TRACE_OUTPUT_FULL &&
                  limited_result.reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL &&
                  limited_result.cycles == 0u && limited_trace.count == 0u &&
                  limited_trace.next_sequence == 7u &&
                  gbl_test_trace_equal(limited_records, limited_before, 4u) &&
                  gbl_test_canonical_digest(&limited_machine) == snapshot;
        test_case(refused,
                  "sound DMA trace-capacity preflight preserves machine and caller slots");
        gbl_machine_dispose(&limited_machine);
    }

    {
        gbl_machine limited_machine = { 0 };
        gbl_run_options limited_options = { 0 };
        gbl_run_result limited_result = { 0 };
        gbl_trace_record limited_records[5] = {
            { .sequence = 101u, .guest_cycle = 102u },
            { .sequence = 103u, .guest_cycle = 104u },
            { .sequence = 105u, .guest_cycle = 106u },
            { .sequence = 107u, .guest_cycle = 108u },
            { .sequence = 109u, .guest_cycle = 110u }
        };
        gbl_trace_record limited_before[5];
        gbl_trace_buffer limited_trace = {
            limited_records, 5u, 0u, UINT64_MAX - UINT64_C(4)
        };
        const bool prepared = prepare_sound_dma_trace_machine(
            &limited_machine, source_words);
        const uint64_t snapshot = gbl_test_canonical_digest(&limited_machine);
        bool refused;

        memcpy(limited_before, limited_records, sizeof(limited_before));
        limited_options.cycle_budget = UINT64_C(128);
        limited_options.unit_limit = UINT64_C(2);
        limited_options.category_mask = (uint32_t)GBL_TRACE_DMA;
        limited_options.trace_buffer = &limited_trace;
        refused = prepared &&
                  gbl_cpu_run(&limited_machine, &limited_options,
                              &limited_result) == GBL_RUN_STATUS_OK &&
                  limited_result.termination == GBL_RUN_TRACE_OUTPUT_FULL &&
                  limited_result.reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL &&
                  limited_result.cycles == 0u && limited_trace.count == 0u &&
                  limited_trace.next_sequence ==
                      UINT64_MAX - UINT64_C(4) &&
                  gbl_test_trace_equal(limited_records, limited_before, 5u) &&
                  gbl_test_canonical_digest(&limited_machine) == snapshot;
        test_case(refused,
                  "sound DMA trace-sequence preflight preserves machine and caller slots");
        gbl_machine_dispose(&limited_machine);
    }
}

static void test_nested_sound_dma_tracer(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_options options = { 0 };
    gbl_run_result result = { 0 };
    gbl_trace_record records[10] = { { 0 } };
    gbl_trace_buffer trace = { records, 10u, 0u, 0u };
    gbl_bus_result bus_result;
    static const uint8_t channels[10] = {
        2u, 1u, 1u, 1u, 1u, 1u, 2u, 2u, 2u, 2u
    };
    size_t index;
    bool valid;

    make_empty_image(image);
    write_word(image, 0u, UINT32_C(0xE3A07042));
    write_word(image, 4u, UINT32_C(0xEAFFFFFE));
    valid = machine_load(&machine, image);
    for (index = 0u; valid && index < 8u; ++index) {
        const uint32_t address = UINT32_C(0x02000100) +
                                 (uint32_t)index * 4u;
        const uint32_t word = UINT32_C(0x10111213) +
                              (uint32_t)index * UINT32_C(0x10101010);
        const size_t offset = (size_t)(address - UINT32_C(0x02000000));

        machine.ewram[offset] = (uint8_t)word;
        machine.ewram[offset + 1u] = (uint8_t)(word >> 8u);
        machine.ewram[offset + 2u] = (uint8_t)(word >> 16u);
        machine.ewram[offset + 3u] = (uint8_t)(word >> 24u);
    }
    for (index = 0u; valid && index < 2u; ++index) {
        size_t lane;

        for (lane = 0u; valid && lane < 5u; ++lane) {
            const uint32_t address = UINT32_C(0x040000A0) +
                                     (uint32_t)index * 4u;
            const uint32_t value = UINT32_C(0x01020304) +
                                   (uint32_t)lane * UINT32_C(0x10101010);

            bus_result = gbl_bus_write(
                &machine, address, lane == 4u ? 1u : 4u,
                GBL_BUS_CLASS_NONSEQUENTIAL,
                lane == 4u ? UINT32_C(0x7E) : value);
            valid = bus_result.status == GBL_BUS_STATUS_OK;
        }
    }
    for (index = 1u; valid && index <= 2u; ++index) {
        const uint32_t base = UINT32_C(0x040000B0) +
                              (uint32_t)index * UINT32_C(12);

        bus_result = gbl_bus_write(
            &machine, base, 4u, GBL_BUS_CLASS_NONSEQUENTIAL,
            UINT32_C(0x02000100) + (uint32_t)(index - 1u) * 0x100u);
        valid = bus_result.status == GBL_BUS_STATUS_OK;
        if (valid) {
            bus_result = gbl_bus_write(
                &machine, base + 4u, 4u, GBL_BUS_CLASS_NONSEQUENTIAL,
                UINT32_C(0x03000100) + (uint32_t)(index - 1u) * 0x20u);
            valid = bus_result.status == GBL_BUS_STATUS_OK;
        }
        if (valid) {
            bus_result = gbl_bus_write(&machine, base + 8u, 2u,
                                       GBL_BUS_CLASS_NONSEQUENTIAL, 1u);
            valid = bus_result.status == GBL_BUS_STATUS_OK;
        }
        if (valid) {
            bus_result = gbl_bus_write(&machine, base + 10u, 2u,
                                       GBL_BUS_CLASS_NONSEQUENTIAL,
                                       UINT16_C(0xB000));
            valid = bus_result.status == GBL_BUS_STATUS_OK;
        }
    }
    if (valid) {
        gbl_dma_channel_state *channel = &machine.dma_channels[2];

        channel->pending = true;
        channel->armed = false;
        channel->active = false;
        channel->startup_complete = false;
        channel->remaining = 0u;
        channel->trigger_origin = GBL_DMA_TRIGGER_ORIGIN_SOUND_FIFO_B;
        channel->trigger_cycle = machine.master_cycles;
        valid = gbl_machine_dma_request(
                    &machine, 1u, machine.master_cycles + 1u,
                    machine.dma_channels[1].generation) ==
                GBL_TIME_STATUS_OK;
        machine.dma_channels[1].trigger_origin =
            GBL_DMA_TRIGGER_ORIGIN_SOUND_FIFO_A;
    }
    options.cycle_budget = UINT64_C(256);
    options.unit_limit = UINT64_C(2);
    options.category_mask = (uint32_t)GBL_TRACE_DMA;
    options.trace_buffer = &trace;
    if (valid) {
        valid = gbl_cpu_run(&machine, &options, &result) ==
                    GBL_RUN_STATUS_OK &&
                result.termination == GBL_RUN_PROGRESS &&
                result.instructions == UINT64_C(1) &&
                result.dma_completed_units == UINT64_C(8) &&
                result.dma_startup_cycles == UINT64_C(4) &&
                trace.count == 10u && trace.next_sequence == UINT64_C(10);
    }
    for (index = 0u; valid && index < 10u; ++index) {
        const bool startup = index < 2u;
        const unsigned word_index = index < 2u ? 0u
                                    : index < 6u ? (unsigned)(index - 2u) + 1u
                                                 : (unsigned)(index - 6u) + 1u;

        valid = records[index].category == GBL_TRACE_DMA &&
                records[index].dma_channel == channels[index] &&
                records[index].dma_width == (startup ? 0u : 4u) &&
                (startup
                     ? records[index].dma_startup_cycles ==
                           GBL_DMA_STARTUP_CYCLES
                     : records[index].dma_completed == word_index);
    }
    test_case(valid,
              "CPU tracing retains startup and all four words for both sound channels when DMA1 preempts DMA2");
    gbl_machine_dispose(&machine);
}

static void test_dma_cpu_pause_resume(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_options options = { 0 };
    gbl_run_result result = { 0 };
    gbl_trace_record records[2] = { { 0 }, { 0 } };
    gbl_trace_buffer trace = { records, 2u, 0u, 0u };
    gbl_bus_result bus_result;
    bool valid;

    make_empty_image(image);
    write_word(image, 0u, UINT32_C(0xE3A07042));
    write_word(image, 4u, UINT32_C(0xEAFFFFFE));
    valid = machine_load(&machine, image);
    machine.ewram[0x80u] = UINT8_C(0x5A);
    machine.ewram[0x81u] = UINT8_C(0xA5);
    if (valid) {
        bus_result = gbl_bus_write(&machine, UINT32_C(0x040000B0), 4u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT32_C(0x02000080));
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    if (valid) {
        bus_result = gbl_bus_write(&machine, UINT32_C(0x040000B4), 4u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT32_C(0x03000100));
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    if (valid) {
        bus_result = gbl_bus_write(&machine, UINT32_C(0x040000B8), 2u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL, 1u);
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    if (valid) {
        bus_result = gbl_bus_write(&machine, UINT32_C(0x040000BA), 2u,
                                   GBL_BUS_CLASS_NONSEQUENTIAL,
                                   UINT16_C(0xC000));
        valid = bus_result.status == GBL_BUS_STATUS_OK;
    }
    machine.interrupt_flags = UINT16_C(0x0100);
    machine.interrupt_enable = UINT16_C(0x0100);
    machine.interrupt_master_enable = 1u;
    options.cycle_budget = UINT64_C(64);
    options.unit_limit = 1u;
    options.category_mask = (uint32_t)GBL_TRACE_DMA;
    options.trace_buffer = &trace;
    if (valid) {
        valid = gbl_cpu_run(&machine, &options, &result) == GBL_RUN_STATUS_OK &&
                result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                result.instructions == 0u &&
                machine.cpu.retired_instructions == 0u &&
                machine.cpu.r0_7[7] == 0u &&
                machine.cpu.last_exception.kind == GBL_EXCEPTION_NONE &&
                !machine.cpu.irq_observation.accepted &&
                machine.dma_channels[0].completed_units == 1u &&
                (machine.interrupt_flags & UINT16_C(0x0100)) != 0u &&
                machine.iwram[0x100u] == UINT8_C(0x5A) &&
                machine.iwram[0x101u] == UINT8_C(0xA5) &&
                machine.bus_owner == GBL_MACHINE_BUS_OWNER_CPU &&
                trace.count == 2u && records[0].dma_startup_cycles == 2u &&
                records[1].dma_source_cycles == 1u &&
                records[1].dma_destination_cycles == 1u;
    }
    if (valid) {
        options.unit_limit = 1u;
        valid = gbl_cpu_run(&machine, &options, &result) == GBL_RUN_STATUS_OK &&
                result.instructions == 1u && machine.cpu.r0_7[7] == 0x42u &&
                machine.cpu.retired_instructions == 1u &&
                machine.bus_owner == GBL_MACHINE_BUS_OWNER_CPU;
    }
    test_case(valid,
              "CPU retirement and IRQ acceptance pause during DMA, then resume through the canonical run loop");
    gbl_machine_dispose(&machine);
}

static void test_dma_refusal_state_comparator(void)
{
    gbl_machine before = { 0 };
    gbl_machine after;
    bool detects_new_time_state = true;

#define GBL_CHECK_DMA_STATE_CHANGE(statement) \
    do { \
        after = before; \
        statement; \
        detects_new_time_state = detects_new_time_state && \
                                 !gbl_test_time_state_equal(&before, &after); \
    } while (0)

    GBL_CHECK_DMA_STATE_CHANGE(after.waitcnt = 1u);
    GBL_CHECK_DMA_STATE_CHANGE(after.cpu.force_nonsequential_fetch = true);
    GBL_CHECK_DMA_STATE_CHANGE(after.bus_owner = GBL_MACHINE_BUS_OWNER_DMA);
    GBL_CHECK_DMA_STATE_CHANGE(after.dma_channels[3].source_address = 1u);
    GBL_CHECK_DMA_STATE_CHANGE(after.dma_channels[3].destination_address = 1u);
    GBL_CHECK_DMA_STATE_CHANGE(after.dma_channels[3].current_source = 1u);
    GBL_CHECK_DMA_STATE_CHANGE(after.dma_channels[3].current_destination = 1u);
    GBL_CHECK_DMA_STATE_CHANGE(after.dma_channels[3].read_latch =
                               UINT32_C(0xBEEF));
    GBL_CHECK_DMA_STATE_CHANGE(after.dma_channels[3].completed_units = 1u);
    GBL_CHECK_DMA_STATE_CHANGE(after.dma_channels[3].count = 1u);
    GBL_CHECK_DMA_STATE_CHANGE(after.dma_channels[3].control = 1u);
    GBL_CHECK_DMA_STATE_CHANGE(after.dma_channels[3].remaining = 1u);
    GBL_CHECK_DMA_STATE_CHANGE(after.dma_channels[3].pending = true);
    GBL_CHECK_DMA_STATE_CHANGE(after.dma_channels[3].active = true);
    GBL_CHECK_DMA_STATE_CHANGE(after.dma_channels[3].startup_complete = true);
#undef GBL_CHECK_DMA_STATE_CHANGE

    test_case(detects_new_time_state,
              "named time-state comparison detects WAITCNT, owner, channel, and latch changes");
}

static bool prepare_dma_refusal_machine(gbl_machine *machine,
                                        uint32_t destination)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_bus_result bus_result;

    make_empty_image(image);
    write_word(image, 0u, UINT32_C(0xE1A00000));
    write_word(image, 4u, UINT32_C(0xEAFFFFFE));
    write_halfword(image, 0x80u, UINT16_C(0xBEEF));
    if (!machine_load(machine, image)) {
        return false;
    }
    bus_result = gbl_bus_write(machine, UINT32_C(0x040000D4), 4u,
                               GBL_BUS_CLASS_NONSEQUENTIAL,
                               UINT32_C(0x08000080));
    if (bus_result.status != GBL_BUS_STATUS_OK) {
        return false;
    }
    bus_result = gbl_bus_write(machine, UINT32_C(0x040000D8), 4u,
                               GBL_BUS_CLASS_NONSEQUENTIAL, destination);
    if (bus_result.status != GBL_BUS_STATUS_OK) {
        return false;
    }
    bus_result = gbl_bus_write(machine, UINT32_C(0x040000DC), 2u,
                               GBL_BUS_CLASS_NONSEQUENTIAL, 1u);
    if (bus_result.status != GBL_BUS_STATUS_OK) {
        return false;
    }
    bus_result = gbl_bus_write(machine, UINT32_C(0x040000DE), 2u,
                               GBL_BUS_CLASS_NONSEQUENTIAL,
                               UINT16_C(0x8000));
    return bus_result.status == GBL_BUS_STATUS_OK;
}

static int dma_semantic_check(uint16_t expected_value,
                              uint16_t observed_value,
                              gbl_machine_bus_owner expected_owner,
                              gbl_machine_bus_owner observed_owner,
                              const char **reason)
{
    if (reason == NULL) {
        return 1;
    }
    *reason = NULL;
    if (expected_value != observed_value) {
        *reason = "dma-transfer-value";
        return 1;
    }
    if (expected_owner != observed_owner) {
        *reason = "dma-cpu-pause";
        return 1;
    }
    return 0;
}

static void test_dma_refusal_transactions(void)
{
    gbl_machine machine = { 0 };
    gbl_dma_step_result step = { 0 };
    uint64_t snapshot;
    bool prepared = prepare_dma_refusal_machine(
        &machine, UINT32_C(0x03000020));

    snapshot = gbl_test_canonical_digest(&machine);
    if (prepared) {
        const gbl_dma_status status =
            gbl_machine_dma_step(&machine, 1u, &step);
        test_case(status == GBL_DMA_STATUS_BUDGET_REFUSAL &&
                      gbl_test_canonical_digest(&machine) == snapshot,
                  "short DMA startup budget preserves the pending request");
    } else {
        test_case(false, "short DMA startup budget preserves the pending request");
    }
    if (prepared) {
        const gbl_dma_status startup =
            gbl_machine_dma_step(&machine, 2u, &step);
        const uint64_t after_startup = gbl_test_canonical_digest(&machine);
        const gbl_dma_status short_unit =
            gbl_machine_dma_step(&machine, 5u, &step);
        test_case(startup == GBL_DMA_STATUS_OK && step.startup_cycles == 0u &&
                      short_unit == GBL_DMA_STATUS_BUDGET_REFUSAL &&
                      gbl_test_canonical_digest(&machine) == after_startup &&
                      machine.bus_owner == GBL_MACHINE_BUS_OWNER_DMA &&
                      machine.dma_channels[3].startup_complete,
                  "short DMA unit budget preserves startup and remains resumable");
    } else {
        test_case(false,
                  "short DMA unit budget preserves startup and remains resumable");
    }
    if (prepared) {
        const uint64_t before_unit = gbl_test_canonical_digest(&machine);
        const gbl_dma_status status =
            gbl_machine_dma_step(&machine, 6u, &step);
        test_case(status == GBL_DMA_STATUS_OK && step.unit_completed &&
                      step.startup_cycles == 0u && step.source_cycles == 5u &&
                      step.destination_cycles == 1u &&
                      machine.iwram[0x20u] == UINT8_C(0xEF) &&
                      machine.iwram[0x21u] == UINT8_C(0xBE) &&
                      machine.iwram[0x22u] == 0u &&
                      machine.bus_owner == GBL_MACHINE_BUS_OWNER_CPU &&
                      before_unit != gbl_test_canonical_digest(&machine),
                  "exact DMA unit budget commits one halfword without replaying startup");
    } else {
        test_case(false,
                  "exact DMA unit budget commits one halfword without replaying startup");
    }
    gbl_machine_dispose(&machine);

    {
        gbl_machine above_budget_machine = { 0 };
        const bool above_prepared = prepare_dma_refusal_machine(
            &above_budget_machine, UINT32_C(0x03000020));
        const uint64_t start_cycle = above_budget_machine.master_cycles;
        const gbl_dma_status startup = above_prepared
            ? gbl_machine_dma_step(&above_budget_machine, 3u, &step)
            : GBL_DMA_STATUS_INVALID_ARGUMENT;
        const gbl_dma_status unit = above_prepared
            ? gbl_machine_dma_step(&above_budget_machine, 7u, &step)
            : GBL_DMA_STATUS_INVALID_ARGUMENT;
        test_case(above_prepared && startup == GBL_DMA_STATUS_OK &&
                      unit == GBL_DMA_STATUS_OK && step.unit_completed &&
                      step.startup_cycles == 0u && step.source_cycles == 5u &&
                      step.destination_cycles == 1u &&
                      above_budget_machine.master_cycles - start_cycle ==
                          UINT64_C(8),
                  "above-budget startup and DMA unit commit with exact costs");
        gbl_machine_dispose(&above_budget_machine);
    }

    {
        gbl_machine io_machine = { 0 };
        const bool io_prepared = prepare_dma_refusal_machine(
            &io_machine, UINT32_C(0x04000100));
        const gbl_dma_status startup = io_prepared
            ? gbl_machine_dma_step(&io_machine, 2u, &step)
            : GBL_DMA_STATUS_INVALID_ARGUMENT;
        const gbl_machine identity_before = io_machine;
        const uint64_t before_io = gbl_test_canonical_digest(&io_machine);
        const gbl_dma_status refusal = io_prepared
            ? gbl_machine_dma_step(&io_machine, 6u, &step)
            : GBL_DMA_STATUS_INVALID_ARGUMENT;
        test_case(io_prepared && startup == GBL_DMA_STATUS_OK &&
                      refusal == GBL_DMA_STATUS_UNIT_REFUSAL &&
                      gbl_test_same_instance_identity_equal(
                          &identity_before, &io_machine) &&
                      gbl_test_canonical_digest(&io_machine) == before_io,
                  "late timer destination refusal leaves source and device state untouched");
        gbl_machine_dispose(&io_machine);
    }

    {
        gbl_machine overflow_machine = { 0 };
        const bool overflow_prepared = prepare_dma_refusal_machine(
            &overflow_machine, UINT32_C(0x03000020));
        const gbl_dma_status startup = overflow_prepared
            ? gbl_machine_dma_step(&overflow_machine, 2u, &step)
            : GBL_DMA_STATUS_INVALID_ARGUMENT;
        if (overflow_prepared) {
            machine_set_synthetic_cpu_clock(
                &overflow_machine, UINT64_MAX - 2u);
        }
        const uint64_t before_overflow =
            gbl_test_canonical_digest(&overflow_machine);
        const gbl_dma_status refusal = overflow_prepared
            ? gbl_machine_dma_step(&overflow_machine, 6u, &step)
            : GBL_DMA_STATUS_INVALID_ARGUMENT;
        test_case(overflow_prepared && startup == GBL_DMA_STATUS_OK &&
                      refusal == GBL_DMA_STATUS_TIME_OVERFLOW &&
                      gbl_test_canonical_digest(&overflow_machine) ==
                          before_overflow,
                  "DMA clock overflow refuses the unit without partial progress");
        gbl_machine_dispose(&overflow_machine);
    }

    {
        gbl_machine event_machine = { 0 };
        gbl_machine_time_preview preview = { 0 };
        gbl_machine_time_preview sentinel = { 0 };
        const gbl_time_operation operations[GBL_TIME_OPERATION_MAX] = {
            { .kind = GBL_TIME_OPERATION_INTERNAL,
              .cycles = GBL_MACHINE_MAX_EVENT_DISPATCH },
            { .kind = GBL_TIME_OPERATION_INTERNAL, .cycles = 1u }
        };
        const bool event_prepared = prepare_dma_refusal_machine(
            &event_machine, UINT32_C(0x03000020));
        const gbl_bus_result timer_write = event_prepared
            ? gbl_bus_write(&event_machine, UINT32_C(0x04000100), 4u,
                            GBL_BUS_CLASS_NONSEQUENTIAL,
                            UINT32_C(0x00C0FFFF))
            : (gbl_bus_result){ 0 };
        const uint64_t before_events =
            gbl_test_canonical_digest(&event_machine);

        sentinel.master_cycles = UINT64_C(17);
        sentinel.waitcnt = UINT16_C(4);
        sentinel.bus_owner = GBL_MACHINE_BUS_OWNER_DMA;
        preview = sentinel;
        const gbl_time_status event_status =
            event_prepared && timer_write.status == GBL_BUS_STATUS_OK
                ? gbl_machine_prepare_operations(&event_machine, operations,
                                                 2u, &preview)
                : GBL_TIME_STATUS_INVALID_ARGUMENT;
        test_case(event_prepared && timer_write.status == GBL_BUS_STATUS_OK &&
                      event_status == GBL_TIME_STATUS_EVENT_DISPATCH_LIMIT &&
                      gbl_test_time_preview_equal(&preview, &sentinel) &&
                      gbl_test_canonical_digest(&event_machine) ==
                          before_events,
                  "DMA-pending candidate refuses event-dispatch exhaustion atomically");
        gbl_machine_dispose(&event_machine);
    }

    {
        const char *clean_reason = NULL;
        const char *fault_reason = NULL;
        const int clean = dma_semantic_check(
            UINT16_C(0xBEEF), UINT16_C(0xBEEF),
            GBL_MACHINE_BUS_OWNER_DMA, GBL_MACHINE_BUS_OWNER_DMA,
            &clean_reason);
        const int fault = dma_semantic_check(
            UINT16_C(0xBEEF), UINT16_C(0xBEEE),
            GBL_MACHINE_BUS_OWNER_DMA, GBL_MACHINE_BUS_OWNER_DMA,
            &fault_reason);
        test_case(clean == 0 && clean_reason == NULL && fault != 0 &&
                      fault_reason != NULL &&
                      strcmp(fault_reason, "dma-transfer-value") == 0,
                  "semantic fault twin rejects a corrupted transfer value with dma-transfer-value");
    }
}

static void test_dma_cpu_trace_refusals(void)
{
    gbl_machine machine = { 0 };
    gbl_run_options options = { 0 };
    gbl_run_result result = { 0 };
    gbl_trace_record record = { .sequence = 41u, .guest_cycle = 42u };
    gbl_trace_record record_before = record;
    gbl_trace_buffer trace = { &record, 0u, 0u, 0u };
    uint64_t snapshot;
    bool prepared = prepare_dma_refusal_machine(
        &machine, UINT32_C(0x03000020));

    options.cycle_budget = 64u;
    options.unit_limit = 2u;
    options.category_mask = (uint32_t)GBL_TRACE_DMA;
    options.trace_buffer = &trace;
    const gbl_machine identity_before = machine;
    snapshot = gbl_test_canonical_digest(&machine);
    test_case(prepared && gbl_cpu_run(&machine, &options, &result) ==
                              GBL_RUN_STATUS_OK &&
                  result.termination == GBL_RUN_TRACE_OUTPUT_FULL &&
                  result.reason == GBL_RUN_REASON_TRACE_OUTPUT_FULL &&
                  trace.count == 0u && trace.next_sequence == 0u &&
                  gbl_test_trace_equal(&record, &record_before, 1u) &&
                  gbl_test_same_instance_identity_equal(&identity_before,
                                                        &machine) &&
                  gbl_test_canonical_digest(&machine) == snapshot,
              "DMA trace-capacity refusal leaves startup and trace unchanged");
    gbl_machine_dispose(&machine);

    {
        gbl_machine sequence_machine = { 0 };
        gbl_run_options sequence_options = { 0 };
        gbl_run_result sequence_result = { 0 };
        gbl_trace_record sequence_record = {
            .sequence = 99u, .guest_cycle = 100u
        };
        const gbl_trace_record sequence_before = sequence_record;
        gbl_trace_buffer sequence_trace = {
            &sequence_record, 1u, 0u, UINT64_MAX
        };
        const bool sequence_prepared = prepare_dma_refusal_machine(
            &sequence_machine, UINT32_C(0x03000020));
        const uint64_t sequence_snapshot =
            gbl_test_canonical_digest(&sequence_machine);

        sequence_options.cycle_budget = 64u;
        sequence_options.unit_limit = 2u;
        sequence_options.category_mask = (uint32_t)GBL_TRACE_DMA;
        sequence_options.trace_buffer = &sequence_trace;
        test_case(sequence_prepared &&
                      gbl_cpu_run(&sequence_machine, &sequence_options,
                                  &sequence_result) == GBL_RUN_STATUS_OK &&
                      sequence_result.termination ==
                          GBL_RUN_TRACE_OUTPUT_FULL &&
                      sequence_trace.count == 0u &&
                      sequence_trace.next_sequence == UINT64_MAX &&
                      gbl_test_trace_equal(&sequence_record,
                                           &sequence_before, 1u) &&
                      gbl_test_canonical_digest(&sequence_machine) ==
                          sequence_snapshot,
                  "DMA trace-sequence exhaustion refuses before startup mutation");
        gbl_machine_dispose(&sequence_machine);
    }

    {
        gbl_machine continuation_machine = { 0 };
        gbl_run_options continuation_options = { 0 };
        gbl_run_result first_result = { 0 };
        gbl_run_result resume_result = { 0 };
        gbl_trace_record records[2] = { { 0 }, { 0 } };
        gbl_trace_buffer continuation_trace = { records, 1u, 0u, 0u };
        const bool continuation_prepared = prepare_dma_refusal_machine(
            &continuation_machine, UINT32_C(0x03000020));

        continuation_options.cycle_budget = 64u;
        continuation_options.unit_limit = 2u;
        continuation_options.category_mask = (uint32_t)GBL_TRACE_DMA;
        continuation_options.trace_buffer = &continuation_trace;
        const gbl_run_status first_run = continuation_prepared
            ? gbl_cpu_run(&continuation_machine, &continuation_options,
                          &first_result)
            : GBL_RUN_STATUS_INVALID_ARGUMENT;
        const bool retained_startup =
            first_run == GBL_RUN_STATUS_OK &&
            first_result.termination == GBL_RUN_TRACE_OUTPUT_FULL &&
            first_result.cycles == UINT64_C(2) &&
            continuation_trace.count == 1u &&
            continuation_machine.dma_channels[3].startup_complete &&
            continuation_machine.dma_channels[3].remaining == 1u;

        continuation_trace.capacity = 2u;
        continuation_options.cycle_budget = UINT64_C(8);
        continuation_options.unit_limit = 1u;
        const gbl_run_status resume = retained_startup
            ? gbl_cpu_run(&continuation_machine, &continuation_options,
                          &resume_result)
            : GBL_RUN_STATUS_INVALID_ARGUMENT;
        test_case(retained_startup && resume == GBL_RUN_STATUS_OK &&
                      resume_result.dma_startup_cycles == 0u &&
                      resume_result.dma_source_cycles == UINT64_C(5) &&
                      resume_result.dma_destination_cycles == UINT64_C(1) &&
                      resume_result.dma_completed_units == 1u &&
                      continuation_trace.count == 2u &&
                      records[0].dma_startup_cycles == UINT64_C(2) &&
                      records[1].dma_startup_cycles == 0u &&
                      records[1].dma_source_cycles == UINT64_C(5) &&
                      records[1].dma_destination_cycles == UINT64_C(1),
                  "trace-capacity retry retains startup and does not charge it twice");
        gbl_machine_dispose(&continuation_machine);
    }

    {
        gbl_machine zero_budget_machine = { 0 };
        gbl_run_options zero_options = { .cycle_budget = 0u,
                                         .unit_limit = 2u };
        gbl_run_result zero_result = { 0 };
        const bool zero_prepared = prepare_dma_refusal_machine(
            &zero_budget_machine, UINT32_C(0x03000020));
        const uint64_t zero_snapshot =
            gbl_test_canonical_digest(&zero_budget_machine);
        test_case(zero_prepared &&
                      gbl_cpu_run(&zero_budget_machine, &zero_options,
                                  &zero_result) == GBL_RUN_STATUS_OK &&
                      zero_result.cycles == 0u &&
                      gbl_test_canonical_digest(&zero_budget_machine) ==
                          zero_snapshot,
                  "zero-budget CPU run performs no DMA mutation");
        gbl_machine_dispose(&zero_budget_machine);
    }

    {
        const gbl_trace_record left = {
            .category = GBL_TRACE_DMA,
            .dma_source_sequence = GBL_BUS_CLASS_NONSEQUENTIAL
        };
        gbl_trace_record right = left;

        right.dma_destination_sequence = GBL_BUS_CLASS_SEQUENTIAL;
        test_case(!gbl_test_trace_equal(&left, &right, 1u),
                  "trace equality detects DMA sequence observation changes");
    }
}

static void test_cpu_refreshes_bus_quotes_from_waitcnt(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_options options = { .cycle_budget = 64u, .unit_limit = 2u };
    gbl_run_result result = { 0 };
    gbl_bus_result waitcnt_write;
    uint64_t start_cycle;
    gbl_run_status run_status = GBL_RUN_STATUS_INVALID_ARGUMENT;
    bool reconciled = false;
    bool loaded;

    make_empty_image(image);
    write_word(image, 0u, UINT32_C(0xE1A00000));
    write_word(image, 4u, UINT32_C(0xEAFFFFFE));
    loaded = machine_load(&machine, image);
    waitcnt_write = loaded
        ? gbl_bus_write(&machine, UINT32_C(0x04000204), 2u,
                        GBL_BUS_CLASS_NONSEQUENTIAL, UINT16_C(0x0004))
        : (gbl_bus_result){ 0 };
    start_cycle = machine.master_cycles;
    if (loaded && waitcnt_write.status == GBL_BUS_STATUS_OK &&
        machine.waitcnt == UINT16_C(4)) {
        run_status = gbl_cpu_run(&machine, &options, &result);
        reconciled = result.cycles == machine.master_cycles - start_cycle &&
                     result.cycles == UINT64_C(19) &&
                     result.bus_cycles == UINT64_C(19) &&
                     result.cycles == result.bus_cycles +
                                          result.internal_cycles +
                                          result.wait_cycles;
    }
    if (run_status != GBL_RUN_STATUS_OK || result.instructions != 1u ||
        !reconciled) {
        printf("# waitcnt cpu diagnostic: loaded=%u bus=%u waitcnt=%u run=%u term=%u reason=%u instructions=%llu cycles=%llu elapsed=%llu buscycles=%llu internal=%llu wait=%llu\n",
               loaded ? 1u : 0u, (unsigned int)waitcnt_write.status,
               (unsigned int)machine.waitcnt, (unsigned int)run_status,
               (unsigned int)result.termination,
               (unsigned int)result.reason,
               (unsigned long long)result.instructions,
               (unsigned long long)result.cycles,
               (unsigned long long)(machine.master_cycles - start_cycle),
               (unsigned long long)result.bus_cycles,
               (unsigned long long)result.internal_cycles,
               (unsigned long long)result.wait_cycles);
    }
    test_case(loaded && waitcnt_write.status == GBL_BUS_STATUS_OK &&
                  machine.waitcnt == UINT16_C(4) &&
                  run_status == GBL_RUN_STATUS_OK &&
                  result.instructions == 1u &&
                  reconciled,
              "CPU unit preflight and accounting use the active WAITCNT quote");
    gbl_machine_dispose(&machine);
}

/* One Thumb STMIA r3!, {r0,r1,r2} over the DMA0 registers. The third word is
 * the DMA0 control value, so it decides whether the unit is accepted. */
static bool run_dma0_control_stmia(gbl_machine *machine, gbl_machine *before,
                                   uint32_t control, uint64_t clock,
                                   gbl_run_result *result)
{
    uint8_t image[TEST_IMAGE_SIZE];

    make_empty_image(image);
    if (!machine_load(machine, image)) {
        return false;
    }
    machine->cpu.execution_address = UINT32_C(0x08000000);
    machine->cpu.cpsr = TEST_CPSR_SYSTEM | UINT32_C(0x00000020);
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000000), UINT32_C(0x0000C307), 2u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000002), UINT32_C(0x000046C0), 2u, true
    };
    machine->cpu.next_fetch_sequential = true;
    machine->cpu.stopped = false;
    machine->cpu.stop_reason = GBL_CPU_STOP_NONE;
    machine->cpu.r0_7[0] = UINT32_C(0x02000000);
    machine->cpu.r0_7[1] = UINT32_C(0x03000100);
    machine->cpu.r0_7[2] = control;
    machine->cpu.r0_7[3] = UINT32_C(0x040000B0);
    if (clock != 0u) {
        machine_set_synthetic_cpu_clock(machine, clock);
    }
    *before = *machine;
    return run_units(machine, 64u, 1u, result);
}

static void test_cpu_time_refusal_operation(void)
{
    {
        gbl_machine machine = { 0 };
        gbl_machine before = { 0 };
        gbl_run_result result = { 0 };
        const bool ran = run_dma0_control_stmia(
            &machine, &before, UINT32_C(0xA7800001), 0u, &result);

        test_case(ran && result.termination == GBL_RUN_STOPPED &&
                      result.time_refusal_status ==
                          GBL_TIME_STATUS_INVALID_ARGUMENT &&
                      result.has_time_refusal_operation &&
                      result.time_refusal_operation.kind ==
                          GBL_TIME_OPERATION_BUS_WRITE &&
                      result.time_refusal_operation.address ==
                          UINT32_C(0x040000B8) &&
                      result.time_refusal_operation.width == 4u &&
                      result.time_refusal_operation.value ==
                          UINT32_C(0xA7800001) &&
                      machine.cpu.execution_address == UINT32_C(0x08000000) &&
                      gbl_test_canonical_equal(&before, &machine) &&
                      gbl_test_same_instance_identity_equal(&before, &machine),
                  "time-operation names the refused DMA0 control write atomically");
        gbl_machine_dispose(&machine);
    }

    {
        gbl_machine machine = { 0 };
        gbl_machine before = { 0 };
        gbl_run_result result = { 0 };
        const bool ran = run_dma0_control_stmia(
            &machine, &before, UINT32_C(0xA6400001), 0u, &result);

        test_case(ran && result.termination == GBL_RUN_PROGRESS &&
                      result.instructions == 1u &&
                      result.time_refusal_status == GBL_TIME_STATUS_OK &&
                      !result.has_time_refusal_operation,
                  "time-operation is absent from a successful unit");
        gbl_machine_dispose(&machine);
    }

    {
        gbl_machine machine = { 0 };
        gbl_machine before = { 0 };
        gbl_run_result result = { 0 };
        const bool ran = run_dma0_control_stmia(
            &machine, &before, UINT32_C(0xA6400001), UINT64_MAX - 2u,
            &result);

        test_case(ran && result.termination == GBL_RUN_STOPPED &&
                      result.time_refusal_status ==
                          GBL_TIME_STATUS_CYCLE_OVERFLOW &&
                      !result.has_time_refusal_operation,
                  "time-operation is absent from a non-invalid-argument refusal");
        gbl_machine_dispose(&machine);
    }

    {
        gbl_machine machine = { 0 };
        gbl_machine before = { 0 };
        gbl_run_result result = { 0 };
        uint8_t image[TEST_IMAGE_SIZE];
        bool ran = false;

        make_empty_image(image);
        if (machine_load(&machine, image)) {
            /* STRB r2,[r3,#0xB]: DMA0 start mode 3 is always refused. */
            prepare_arm_instruction(&machine, UINT32_C(0xE5C3200B),
                                    TEST_CPSR_SYSTEM);
            machine.cpu.r0_7[2] = UINT32_C(0xDEADBE30);
            machine.cpu.r0_7[3] = UINT32_C(0x040000B0);
            before = machine;
            ran = run_units(&machine, 64u, 1u, &result);
        }

        test_case(ran && result.termination == GBL_RUN_STOPPED &&
                      result.has_time_refusal_operation &&
                      result.time_refusal_operation.kind ==
                          GBL_TIME_OPERATION_BUS_WRITE &&
                      result.time_refusal_operation.address ==
                          UINT32_C(0x040000BB) &&
                      result.time_refusal_operation.width == 1u &&
                      result.time_refusal_operation.value ==
                          UINT32_C(0x30) &&
                      gbl_test_canonical_equal(&before, &machine),
                  "time-operation value holds only the bytes of a byte write");
        gbl_machine_dispose(&machine);
    }
}

static bool arm_loaded_pc_waitcnt_target(uint32_t target,
                                         uint64_t cycle_budget,
                                         uint64_t expected_cycles,
                                         gbl_run_reason expected_reason)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine before;
    gbl_trace_record records[4] = { 0 };
    gbl_trace_record records_before[4];
    gbl_trace_buffer trace = { records, 4u, 0u, UINT64_C(20) };
    const gbl_trace_buffer trace_before = trace;
    gbl_run_result result = { 0 };
    bool loaded;
    bool ran = false;
    bool matched;

    make_empty_image(image);
    write_word(image, 0x40u, UINT32_C(0xE1A0A00A));
    write_word(image, 0x44u, UINT32_C(0xE1A0B00B));
    loaded = machine_load(&machine, image);
    memset(records, 0xA5, sizeof(records));
    memcpy(records_before, records, sizeof(records_before));
    if (loaded) {
        machine.cpu.r0_7[0] = UINT32_C(0x03000100);
        write_word(machine.iwram, 0x100u, target);
        prepare_arm_instruction(&machine, UINT32_C(0xE590F000),
                                TEST_CPSR_SYSTEM);
        before = machine;
        ran = run_traced_units(
            &machine, cycle_budget, 1u,
            GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS, &trace, &result);
    }
    if (expected_reason == GBL_RUN_REASON_CYCLE_BUDGET) {
        matched = loaded && ran &&
                  result.termination == GBL_RUN_TIMEOUT &&
                  result.reason == expected_reason && result.cycles == 0u &&
                  result.instructions == 0u &&
                  gbl_test_canonical_equal(&before, &machine) &&
                  gbl_test_same_instance_identity_equal(&before, &machine) &&
                  trace.count == trace_before.count &&
                  trace.next_sequence == trace_before.next_sequence &&
                  gbl_test_trace_equal(records, records_before, 4u);
    } else {
        matched = loaded && ran &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == 1u &&
                  result.cycles == expected_cycles &&
                  result.bus_cycles == expected_cycles &&
                  result.internal_cycles == 0u && trace.count == 4u &&
                  trace.next_sequence == trace_before.next_sequence + 4u &&
                  records[1].address == UINT32_C(0x03000100) &&
                  records[1].value == target &&
                  records[2].address == target &&
                  records[3].address == target + UINT32_C(4) &&
                  records[3].guest_cycle == expected_cycles &&
                  machine.master_cycles == before.master_cycles +
                                               expected_cycles &&
                  machine.cpu.execution_address == target &&
                  machine.cpu.pipeline[1].address == target + UINT32_C(4);
    }
    if (loaded) {
        gbl_machine_dispose(&machine);
    }
    return matched;
}

static void test_cpu_waitcnt_loaded_pc_cost(void)
{
    test_case(arm_loaded_pc_waitcnt_target(
                  UINT32_C(0x08000040), UINT64_C(15), UINT64_C(15),
                  GBL_RUN_REASON_NONE),
              "LDR PC reserves the exact reset WAITCNT cost in WS0");
    test_case(arm_loaded_pc_waitcnt_target(
                  UINT32_C(0x0A000040), UINT64_C(21), UINT64_C(21),
                  GBL_RUN_REASON_NONE),
              "LDR PC reserves the exact reset WAITCNT cost in WS1");
    test_case(arm_loaded_pc_waitcnt_target(
                  UINT32_C(0x0C000040), UINT64_C(33), UINT64_C(33),
                  GBL_RUN_REASON_NONE),
              "LDR PC reserves the exact reset WAITCNT cost in WS2");
    test_case(arm_loaded_pc_waitcnt_target(
                  UINT32_C(0x08000040), UINT64_C(14), UINT64_C(15),
                  GBL_RUN_REASON_CYCLE_BUDGET),
              "LDR PC one-cycle-short variable refill refuses before source read");
}

static bool cpu_waitcnt_loaded_pc_window_case(bool thumb, uint32_t opcode,
                                               uint32_t target,
                                               uint64_t expected_cycles)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_trace_record records[4];
    gbl_trace_buffer trace = { records, 4u, 0u, UINT64_C(20) };
    gbl_run_result result = { 0 };
    const uint32_t width = thumb ? 2u : 4u;
    const uint32_t aligned_target = thumb ? target & ~UINT32_C(1) : target;
    const uint32_t loaded_target = thumb ? target | UINT32_C(1) : target;
    const uint64_t budget = expected_cycles;
    bool loaded;
    bool ran = false;
    bool matched;

    make_empty_image(image);
    if (thumb) {
        write_halfword(image, 0u, (uint16_t)opcode);
        write_halfword(image, 2u, UINT16_C(0x46C0));
    } else {
        write_word(image, 0u, opcode);
        write_word(image, 4u, UINT32_C(0xE1A00000));
    }
    loaded = machine_load(&machine, image);
    memset(records, 0xA5, sizeof(records));
    if (loaded) {
        write_word(machine.iwram, 0x100u, loaded_target);
        if (thumb) {
            machine.cpu.execution_address = UINT32_C(0x08000000);
            machine.cpu.cpsr = TEST_CPSR_SYSTEM | TEST_CPSR_T;
            machine.cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
                UINT32_C(0x08000000), opcode, 2u, true
            };
            machine.cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
                UINT32_C(0x08000002), UINT32_C(0x46C0), 2u, true
            };
            machine.cpu.usr_r8_14[5] = UINT32_C(0x03000100);
        } else {
            prepare_arm_instruction(&machine, opcode, TEST_CPSR_SYSTEM);
            machine.cpu.r0_7[0] = UINT32_C(0x03000100);
        }
        machine.cpu.next_fetch_sequential = true;
        ran = run_traced_units(
            &machine, budget, 1u,
            GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS, &trace, &result);
    }
    matched = loaded && ran &&
              result.termination == GBL_RUN_PROGRESS &&
              result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
              result.instructions == 1u && result.cycles == expected_cycles &&
              result.bus_cycles + result.internal_cycles + result.wait_cycles ==
                  result.cycles &&
              machine.master_cycles == result.cycles && trace.count == 4u &&
              trace.next_sequence == UINT64_C(24) &&
              records[1].category == GBL_TRACE_BUS &&
              records[1].address == UINT32_C(0x03000100) &&
              records[1].value == loaded_target &&
              records[2].address == aligned_target &&
              records[2].width == width &&
              records[2].access_class == GBL_BUS_CLASS_NONSEQUENTIAL &&
              records[3].address == aligned_target + width &&
              records[3].width == width &&
              records[3].access_class == GBL_BUS_CLASS_SEQUENTIAL &&
              records[3].guest_cycle == expected_cycles &&
              machine.cpu.execution_address == aligned_target &&
              machine.cpu.pipeline[0].address == aligned_target &&
              machine.cpu.pipeline[1].address == aligned_target + width;

    gbl_machine_dispose(&machine);
    return matched;
}

static void test_cpu_waitcnt_block_and_pop_pc_cost(void)
{
    static const uint32_t targets[3] = {
        UINT32_C(0x08000040), UINT32_C(0x0A000040), UINT32_C(0x0C000040)
    };
    size_t window;

    for (window = 0u; window < 3u; ++window) {
        char description[120];

        (void)snprintf(description, sizeof(description),
                       "ARM LDM PC refills through Game Pak window %zu", window);
        test_case(cpu_waitcnt_loaded_pc_window_case(
                      false,
                      encode_arm_block(false, true, false, true, 0u,
                                       UINT16_C(0x8000)),
                      targets[window],
                      window == 0u ? UINT64_C(17)
                                   : window == 1u ? UINT64_C(23)
                                                  : UINT64_C(35)),
                  description);
        (void)snprintf(description, sizeof(description),
                       "Thumb POP PC refills through Game Pak window %zu", window);
        test_case(cpu_waitcnt_loaded_pc_window_case(
                      true, UINT32_C(0xBD00), targets[window],
                      window == 0u ? UINT64_C(11)
                                   : window == 1u ? UINT64_C(13)
                                                  : UINT64_C(17)),
                  description);
    }
}

static bool prepare_waitcnt_resume_machine(gbl_machine *machine)
{
    uint8_t image[TEST_IMAGE_SIZE];

    make_empty_image(image);
    write_word(image, 0u, UINT32_C(0xE1A00000));
    if (!machine_load(machine, image)) {
        return false;
    }
    machine->cpu.r0_7[0] = UINT32_C(0x03000100);
    write_word(machine->iwram, 0x100u, UINT32_C(0x0A000040));
    prepare_arm_instruction(machine, UINT32_C(0xE590F000),
                            TEST_CPSR_SYSTEM);
    return true;
}

static bool cpu_waitcnt_resume_matches_uninterrupted(void)
{
    gbl_machine resumed = { 0 };
    gbl_machine uninterrupted = { 0 };
    gbl_machine before;
    gbl_trace_record resumed_records[4] = { 0 };
    gbl_trace_record uninterrupted_records[4] = { 0 };
    gbl_trace_buffer resumed_trace = {
        resumed_records, 4u, 0u, UINT64_C(20)
    };
    gbl_trace_buffer uninterrupted_trace = {
        uninterrupted_records, 4u, 0u, UINT64_C(20)
    };
    gbl_run_result short_result = { 0 };
    gbl_run_result resumed_result = { 0 };
    gbl_run_result uninterrupted_result = { 0 };
    const bool loaded = prepare_waitcnt_resume_machine(&resumed) &&
                        prepare_waitcnt_resume_machine(&uninterrupted);
    bool matched = false;

    if (loaded) {
        before = resumed;
        matched = run_traced_units(
                      &resumed, UINT64_C(20), 1u,
                      GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
                      &resumed_trace, &short_result) &&
                  short_result.termination == GBL_RUN_TIMEOUT &&
                  short_result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
                  short_result.instructions == 0u && short_result.cycles == 0u &&
                  gbl_test_canonical_equal(&before, &resumed) &&
                  resumed_trace.count == 0u &&
                  resumed_trace.next_sequence == UINT64_C(20);
    }
    if (matched) {
        matched = run_traced_units(
                      &resumed, UINT64_C(21), 1u,
                      GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
                      &resumed_trace, &resumed_result) &&
                  run_traced_units(
                      &uninterrupted, UINT64_C(21), 1u,
                      GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS,
                      &uninterrupted_trace, &uninterrupted_result) &&
                  resumed_result.cycles == UINT64_C(21) &&
                  uninterrupted_result.cycles == UINT64_C(21) &&
                  resumed_result.instructions == 1u &&
                  uninterrupted_result.instructions == 1u &&
                  gbl_test_canonical_equal(&resumed, &uninterrupted) &&
                  resumed_trace.count == uninterrupted_trace.count &&
                  resumed_trace.next_sequence ==
                      uninterrupted_trace.next_sequence &&
                  gbl_test_trace_equal(resumed_records,
                                       uninterrupted_records, 4u);
    }
    gbl_machine_dispose(&resumed);
    gbl_machine_dispose(&uninterrupted);
    return loaded && matched;
}

static bool cpu_waitcnt_dma_breaks_fetch_sequence(void)
{
    gbl_machine machine = { 0 };
    gbl_run_options options = { 0 };
    gbl_run_result result = { 0 };
    gbl_trace_record records[8] = { 0 };
    gbl_trace_buffer trace = { records, 8u, 0u, 0u };
    gbl_run_status run_status = GBL_RUN_STATUS_INVALID_ARGUMENT;
    size_t index;
    bool saw_nonsequential_refill = false;
    bool prepared = prepare_dma_refusal_machine(
        &machine, UINT32_C(0x03000020));

    if (prepared) {
        machine.cpu.execution_address = UINT32_C(0x08000000);
        machine.cpu.cpsr = TEST_CPSR_SYSTEM;
        machine.cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
            UINT32_C(0x08000000), UINT32_C(0xE1A00000), 4u, true
        };
        machine.cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
            UINT32_C(0x08000004), UINT32_C(0xE1A00000), 4u, true
        };
        machine.cpu.next_fetch_sequential = true;
        options.cycle_budget = UINT64_C(64);
        options.unit_limit = UINT64_C(1);
        options.category_mask = GBL_TRACE_INSTRUCTION | GBL_TRACE_BUS |
                                GBL_TRACE_DMA;
        options.trace_buffer = &trace;
        run_status = gbl_cpu_run(&machine, &options, &result);
        prepared = run_status == GBL_RUN_STATUS_OK &&
                   result.instructions == 1u &&
                   result.dma_completed_units == UINT64_C(1) &&
                   machine.bus_owner == GBL_MACHINE_BUS_OWNER_CPU;
        for (index = 0u; prepared && index < trace.count; ++index) {
            if (records[index].category == GBL_TRACE_BUS &&
                records[index].address == UINT32_C(0x08000008)) {
                saw_nonsequential_refill =
                    records[index].access_class ==
                    GBL_BUS_CLASS_NONSEQUENTIAL;
            }
        }
    }
    gbl_machine_dispose(&machine);
    return prepared && saw_nonsequential_refill;
}

static void test_cpu_waitcnt_resume_and_dma_sequence(void)
{
    test_case(cpu_waitcnt_resume_matches_uninterrupted(),
              "variable WAITCNT refill resumes to the same state as uninterrupted execution");
    test_case(cpu_waitcnt_dma_breaks_fetch_sequence(),
              "DMA interposition forces the next CPU Game Pak fetch to nonsequential");
}

static void test_dma_waitcnt_quote_agreement(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_bus_result waitcnt_write;
    gbl_dma_step_result dma_step = { 0 };
    gbl_cycle_cost cpu_quote = { 0u, GBL_CYCLE_COST_PROJECT_SELECTED, NULL };
    const uint32_t rom_address = UINT32_C(0x08000040);
    bool loaded;
    bool matched;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    waitcnt_write = loaded
        ? gbl_bus_write(&machine, UINT32_C(0x04000204), 2u,
                        GBL_BUS_CLASS_NONSEQUENTIAL, UINT16_C(0x0008))
        : (gbl_bus_result){ 0 };
    matched = loaded && waitcnt_write.status == GBL_BUS_STATUS_OK &&
              gbl_bus_quote(&machine, rom_address, GBL_BUS_DIRECTION_READ,
                            2u, GBL_BUS_CLASS_NONSEQUENTIAL,
                            GBL_BUS_ROLE_DATA, &cpu_quote) &&
              cpu_quote.cycles == UINT64_C(3);
    if (matched) {
        gbl_dma_channel_state *channel = &machine.dma_channels[3];

        channel->source_address = rom_address;
        channel->destination_address = UINT32_C(0x03000020);
        channel->current_source = rom_address;
        channel->current_destination = UINT32_C(0x03000020);
        channel->count = 1u;
        channel->remaining = 1u;
        channel->control = UINT16_C(0x8000);
        channel->active = true;
        channel->startup_complete = true;
        machine.bus_owner = GBL_MACHINE_BUS_OWNER_DMA;
    }
    matched = matched &&
              gbl_machine_dma_step(&machine, UINT64_C(4), &dma_step) ==
                  GBL_DMA_STATUS_OK &&
              dma_step.unit_completed &&
              dma_step.source_cycles == cpu_quote.cycles &&
              dma_step.destination_cycles == UINT64_C(1);
    test_case(matched,
              "CPU quote and DMA source read share the contextual WAITCNT authority");
    gbl_machine_dispose(&machine);
}

static void test_hle_setter_refusal(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    bool loaded;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    test_case(loaded, "HLE setter test image loads through the canonical ROM bus");
    if (!loaded) {
        return;
    }
    test_case(machine.hle_service_mask == 0u,
              "HLE mask starts cleared after machine load");
    test_case(gbl_machine_set_hle_services(&machine,
                                           GBL_HLE_SERVICE_CPUSET) ==
                  GBL_TIME_STATUS_OK &&
                  machine.hle_service_mask == GBL_HLE_SERVICE_CPUSET,
              "HLE setter accepts the registered cpuset mask bit");
    test_case(gbl_machine_set_hle_services(
                  &machine,
                  GBL_HLE_SERVICE_MASK_ALL | UINT32_C(0x80000000)) ==
                  GBL_TIME_STATUS_INVALID_ARGUMENT &&
                  machine.hle_service_mask == GBL_HLE_SERVICE_CPUSET,
              "HLE setter refuses an unknown mask bit without mutation");
    test_case(gbl_machine_set_hle_services(&machine, 0u) ==
                  GBL_TIME_STATUS_OK &&
                  machine.hle_service_mask == 0u,
              "HLE setter accepts zero to restore the no-BIOS path");
    test_case(gbl_machine_set_hle_services(NULL, GBL_HLE_SERVICE_CPUSET) ==
                  GBL_TIME_STATUS_INVALID_ARGUMENT,
              "HLE setter refuses a null machine");
    gbl_machine_dispose(&machine);
}

static void test_hle_boot_state_apply(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    uint8_t flag_bytes[4] = { 0xFFu, 0xFFu, 0xFFu, 0xFFu };
    uint8_t handler_bytes[4] = { 0xFFu, 0xFFu, 0xFFu, 0xFFu };
    bool loaded;
    bool peeked = true;
    bool seeded = true;
    uint32_t index;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    test_case(loaded, "boot-state apply test image loads");
    if (!loaded) {
        return;
    }
    /* Seed both 32-bit words so a partial clear is observable: a fresh machine
     * already has zero IWRAM, which would hide a missing byte write. */
    for (index = 0u; index < 4u; index++) {
        machine.iwram[0x7FF8u + index] = 0xFFu;
        machine.iwram[0x7FFCu + index] = 0xFFu;
    }
    for (index = 0u; index < 4u; index++) {
        seeded = seeded && machine.iwram[0x7FF8u + index] == 0xFFu &&
                 machine.iwram[0x7FFCu + index] == 0xFFu;
    }
    test_case(seeded, "boot-state apply test seeds all eight word bytes");
    test_case(gbl_machine_apply_hle_boot_state(&machine) ==
                  GBL_TIME_STATUS_OK,
              "boot-state apply succeeds on a freshly loaded machine");
    for (index = 0u; index < 4u; index++) {
        peeked = peeked &&
                 gbl_machine_peek(&machine,
                                  GBL_HLE_BOOT_FLAG_WORD_ADDRESS + index,
                                  &flag_bytes[index], 1u) ==
                     GBL_PEEK_STATUS_OK &&
                 gbl_machine_peek(&machine,
                                  GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS + index,
                                  &handler_bytes[index], 1u) ==
                     GBL_PEEK_STATUS_OK;
    }
    test_case(machine.cpu.usr_r8_14[5] == GBL_HLE_BOOT_SP_USR &&
                  machine.cpu.irq_r13_14[0] == GBL_HLE_BOOT_SP_IRQ &&
                  machine.cpu.svc_r13_14[0] == GBL_HLE_BOOT_SP_SVC,
              "boot-state apply writes the User, IRQ, and SVC stack pointers");
    test_case(peeked && flag_bytes[0] == 0u && flag_bytes[1] == 0u &&
                  flag_bytes[2] == 0u && flag_bytes[3] == 0u &&
                  handler_bytes[0] == 0u && handler_bytes[1] == 0u &&
                  handler_bytes[2] == 0u && handler_bytes[3] == 0u,
              "boot-state apply zeroes all four bytes of the flag word and "
              "handler pointer");
    gbl_machine_dispose(&machine);
}

static void test_hle_boot_state_guard(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine uninitialized = { 0 };
    bool loaded;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    test_case(loaded, "boot-state guard test image loads");
    if (!loaded) {
        return;
    }
    test_case(gbl_machine_apply_hle_boot_state(NULL) ==
                  GBL_TIME_STATUS_INVALID_ARGUMENT,
              "boot-state apply refuses a null machine");
    test_case(gbl_machine_apply_hle_boot_state(&uninitialized) ==
                  GBL_TIME_STATUS_INVALID_ARGUMENT,
              "boot-state apply refuses an uninitialized machine");

    machine.cpu.usr_r8_14[5] = UINT32_C(0x11111111);
    machine.cpu.irq_r13_14[0] = UINT32_C(0x22222222);
    machine.cpu.svc_r13_14[0] = UINT32_C(0x33333333);
    machine.master_cycles = UINT64_C(1);
    test_case(gbl_machine_apply_hle_boot_state(&machine) ==
                  GBL_TIME_STATUS_INVALID_ARGUMENT &&
                  machine.cpu.usr_r8_14[5] == UINT32_C(0x11111111) &&
                  machine.cpu.irq_r13_14[0] == UINT32_C(0x22222222) &&
                  machine.cpu.svc_r13_14[0] == UINT32_C(0x33333333),
              "boot-state apply refuses a clocked machine without mutation");

    machine.master_cycles = UINT64_C(0);
    machine.cpu.retired_instructions = UINT64_C(1);
    test_case(gbl_machine_apply_hle_boot_state(&machine) ==
                  GBL_TIME_STATUS_INVALID_ARGUMENT &&
                  machine.cpu.usr_r8_14[5] == UINT32_C(0x11111111) &&
                  machine.cpu.irq_r13_14[0] == UINT32_C(0x22222222) &&
                  machine.cpu.svc_r13_14[0] == UINT32_C(0x33333333),
              "boot-state apply refuses a retired machine without mutation");
    gbl_machine_dispose(&machine);
}

static void test_hle_boot_state_reset_reapply(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    bool loaded;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    test_case(loaded, "boot-state reset test image loads");
    if (!loaded) {
        return;
    }
    test_case(gbl_machine_set_hle_services(&machine,
                                           GBL_HLE_SERVICE_MASK_ALL) ==
                  GBL_TIME_STATUS_OK &&
                  gbl_machine_apply_hle_boot_state(&machine) ==
                      GBL_TIME_STATUS_OK,
              "boot-state reset test applies the mask and boot state");
    gbl_machine_reset(&machine);
    test_case(machine.hle_service_mask == 0u &&
                  machine.cpu.irq_r13_14[0] == 0u &&
                  machine.cpu.svc_r13_14[0] == 0u &&
                  machine.cpu.usr_r8_14[5] == 0u,
              "reset clears the mask and every boot-state register");
    test_case(gbl_machine_set_hle_services(&machine,
                                           GBL_HLE_SERVICE_MASK_ALL) ==
                  GBL_TIME_STATUS_OK &&
                  gbl_machine_apply_hle_boot_state(&machine) ==
                      GBL_TIME_STATUS_OK &&
                  machine.cpu.usr_r8_14[5] == GBL_HLE_BOOT_SP_USR &&
                  machine.cpu.irq_r13_14[0] == GBL_HLE_BOOT_SP_IRQ &&
                  machine.cpu.svc_r13_14[0] == GBL_HLE_BOOT_SP_SVC,
              "reset, set-mask, apply restores the boot state");
    gbl_machine_dispose(&machine);
}

static void test_hle_boot_state_mailbox(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    uint8_t mailbox_start = 0u;
    uint8_t mailbox_end = 0u;
    bool loaded;

    make_empty_image(image);
    loaded = machine_load(&machine, image);
    test_case(loaded, "boot-state mailbox test image loads");
    if (!loaded) {
        return;
    }
    machine.iwram[0x7FC0] = UINT8_C(0xA5);
    machine.iwram[0x7FD3] = UINT8_C(0x5A);
    test_case(gbl_machine_apply_hle_boot_state(&machine) ==
                  GBL_TIME_STATUS_OK,
              "boot-state apply succeeds before the mailbox check");
    test_case(gbl_machine_peek(&machine, GBL_MAILBOX_ADDRESS,
                               &mailbox_start, 1u) == GBL_PEEK_STATUS_OK &&
                  gbl_machine_peek(&machine, GBL_MAILBOX_ADDRESS + 0x13u,
                                   &mailbox_end, 1u) == GBL_PEEK_STATUS_OK &&
                  mailbox_start == UINT8_C(0xA5) &&
                  mailbox_end == UINT8_C(0x5A),
              "boot-state apply leaves the guest mailbox bytes unchanged");
    gbl_machine_dispose(&machine);
}

static void test_hle_thumb_cpuset_copy(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    gbl_trace_record records[8] = { { 0 } };
    gbl_trace_buffer trace = { records, 8u, 0u, 0u };
    const uint16_t program[2] = { UINT16_C(0xDF0B), UINT16_C(0x46C0) };
    uint32_t svc_lr_before;
    uint32_t spsr_before;
    bool prepared;
    bool ran;
    bool saw_exception = false;
    size_t index;

    prepared = prepare_thumb_stream(&machine, image, UINT32_C(0x08000000),
                                    TEST_CPSR_SYSTEM | TEST_CPSR_T, program,
                                    2u);
    test_case(prepared, "HLE Thumb SWI image prepares");
    if (!prepared) {
        return;
    }
    machine.ewram[0x10u] = 0x34u;
    machine.ewram[0x11u] = 0x12u;
    machine.cpu.r0_7[0] = UINT32_C(0x02000010);
    machine.cpu.r0_7[1] = UINT32_C(0x03000020);
    machine.cpu.r0_7[2] = UINT32_C(1); /* control: one 16-bit unit, copy */
    svc_lr_before = machine.cpu.svc_r13_14[1];
    spsr_before = machine.cpu.spsr[2];
    test_case(gbl_machine_set_hle_services(&machine,
                                           GBL_HLE_SERVICE_CPUSET) ==
                  GBL_TIME_STATUS_OK,
              "HLE mask enables cpuset before the Thumb SWI");
    ran = run_traced_units(&machine, UINT64_C(64), 2u,
                           GBL_TRACE_CATEGORY_MASK, &trace, &result);
    for (index = 0u; index < trace.count; ++index) {
        if (records[index].category == GBL_TRACE_EXCEPTION) {
            saw_exception = true;
        }
    }
    test_case(ran && result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(2) &&
                  !machine.cpu.stopped &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_NONE,
              "Thumb DF0B retires as a sequential HLE unit and continues");
    test_case(machine.iwram[0x20u] == 0x34u &&
                  machine.iwram[0x21u] == 0x12u,
              "CpuSet copies the 16-bit source unit into the destination");
    test_case(!saw_exception &&
                  machine.cpu.execution_address == UINT32_C(0x08000004),
              "HLE SWI fetches the next instruction instead of vector 8");
    test_case((machine.cpu.cpsr & TEST_CPSR_MODE_MASK) == TEST_CPSR_SYSTEM &&
                  (machine.cpu.cpsr & TEST_CPSR_T) != 0u &&
                  machine.cpu.svc_r13_14[1] == svc_lr_before &&
                  machine.cpu.spsr[2] == spsr_before,
              "HLE SWI leaves the mode, SVC bank, and SPSR unchanged");
    gbl_machine_dispose(&machine);
}

static void test_hle_arm_dispatch(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    uint32_t svc_lr_before;
    uint32_t spsr_before;
    bool loaded;

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xE1A00000));
    write_word(image, 0x04u, UINT32_C(0xEF0B0000));
    loaded = machine_load(&machine, image);
    test_case(loaded, "ARM HLE image loads through the canonical ROM bus");
    if (!loaded) {
        return;
    }
    prepare_arm_instruction(&machine, UINT32_C(0xE1A00000),
                            TEST_CPSR_SYSTEM);
    machine.cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000004), UINT32_C(0xEF0B0000), 4u, true
    };
    machine.ewram[0x10u] = 0x78u;
    machine.ewram[0x11u] = 0x56u;
    machine.cpu.r0_7[0] = UINT32_C(0x02000010);
    machine.cpu.r0_7[1] = UINT32_C(0x03000020);
    machine.cpu.r0_7[2] = UINT32_C(1); /* control: one 16-bit unit, copy */
    svc_lr_before = machine.cpu.svc_r13_14[1];
    spsr_before = machine.cpu.spsr[2];
    test_case(gbl_machine_set_hle_services(&machine,
                                           GBL_HLE_SERVICE_CPUSET) ==
                  GBL_TIME_STATUS_OK,
              "HLE mask enables cpuset before the ARM SWI");
    test_case(run_units(&machine, UINT64_C(64), 2u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(2) &&
                  !machine.cpu.stopped &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_NONE &&
                  machine.cpu.execution_address == UINT32_C(0x08000008),
              "ARM EF0B0000 dispatches to cpuset and returns to SWI PC plus four");
    test_case(machine.iwram[0x20u] == 0x78u &&
                  machine.iwram[0x21u] == 0x56u,
              "ARM CpuSet copies the 16-bit source unit");
    test_case((machine.cpu.cpsr & TEST_CPSR_T) == 0u &&
                  (machine.cpu.cpsr & TEST_CPSR_MODE_MASK) ==
                      TEST_CPSR_SYSTEM &&
                  machine.cpu.svc_r13_14[1] == svc_lr_before &&
                  machine.cpu.spsr[2] == spsr_before,
              "ARM HLE SWI keeps the ARM ISA and leaves the SVC bank and SPSR");
    gbl_machine_dispose(&machine);
}

static void test_hle_arm_unsupported_stop(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool loaded;

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xEF00000B));
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    loaded = machine_load(&machine, image);
    test_case(loaded, "ARM unsupported-SWI image loads");
    if (!loaded) {
        return;
    }
    prepare_arm_instruction(&machine, UINT32_C(0xEF00000B),
                            TEST_CPSR_SYSTEM);
    machine.iwram[0x20u] = 0xA5u;
    test_case(gbl_machine_set_hle_services(&machine,
                                           GBL_HLE_SERVICE_CPUSET) ==
                  GBL_TIME_STATUS_OK,
              "HLE mask enables cpuset before the unregistered ARM SWI");
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.cycles == 0u && result.instructions == 0u &&
                  machine.cpu.stopped &&
                  machine.cpu.stop_reason ==
                      GBL_CPU_STOP_UNSUPPORTED_HLE_SWI &&
                  machine.cpu.execution_address == UINT32_C(0x08000000),
              "ARM EF00000B stops unsupported-hle-swi at the SWI PC with zero cycles");
    test_case(machine.iwram[0x20u] == 0xA5u,
              "unsupported ARM SWI writes no memory");
    gbl_machine_dispose(&machine);
}

/* The G4 authorized batch refuses any SWI outside the closed registry with a
 * named terminal stop. SWI #0x0A has no registry row, so the full authorized
 * mask must stop `unsupported-hle-swi` with zero effects, while mask 0 keeps the
 * exact no-BIOS SWI path. */
static void test_hle_g4_unregistered_swi_is_refused(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_machine zero_machine = { 0 };
    gbl_run_result result;
    bool loaded;

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xEF0A0000)); /* SWI #0x0A: unregistered */
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    loaded = machine_load(&machine, image);
    test_case(loaded, "g4 unregistered-SWI image loads");
    if (!loaded) {
        return;
    }
    test_case(gbl_machine_set_hle_services(&machine,
                                           GBL_HLE_SERVICE_MASK_ALL) ==
                  GBL_TIME_STATUS_OK,
              "full authorized mask installs before the unregistered SWI");
    prepare_arm_instruction(&machine, UINT32_C(0xEF0A0000),
                            TEST_CPSR_SYSTEM);
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.cycles == 0u && result.instructions == 0u &&
                  machine.cpu.stopped &&
                  machine.cpu.stop_reason ==
                      GBL_CPU_STOP_UNSUPPORTED_HLE_SWI &&
                  strcmp(gbl_stop_name(machine.cpu.stop_reason),
                         "unsupported-hle-swi") == 0,
              "unregistered SWI under the full mask stops unsupported-hle-swi with zero effects");
    test_case(machine.cpu.execution_address == UINT32_C(0x08000000),
              "unregistered SWI refusal leaves the PC at the SWI");
    gbl_machine_dispose(&machine);

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xEF0A0000));
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    loaded = machine_load(&zero_machine, image);
    test_case(loaded, "g4 mask-zero control image loads");
    if (!loaded) {
        return;
    }
    prepare_arm_instruction(&zero_machine, UINT32_C(0xEF0A0000),
                            TEST_CPSR_SYSTEM);
    test_case(zero_machine.hle_service_mask == 0u,
              "mask-zero control leaves HLE disabled");
    test_case(run_units(&zero_machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_STOPPED &&
                  zero_machine.cpu.stop_reason == GBL_CPU_STOP_SWI_NO_BIOS &&
                  strcmp(gbl_stop_name(zero_machine.cpu.stop_reason),
                         "swi-no-bios") == 0,
              "mask-zero unregistered SWI keeps the swi-no-bios stop");
    gbl_machine_dispose(&zero_machine);

    test_case(strcmp(gbl_stop_name(GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED),
                     "hle-service-not-implemented") == 0,
              "named stop table keeps hle-service-not-implemented");
}

/* Load an ARM EF0C0000 (SWI #0x0C0000 -> cpufastset) image and prime r0/r1/r2.
 * prepare_arm_instruction preloads the pipeline so one unit retires the SWI
 * and the next instruction is fetched but not executed. */
static bool hle_prepare_arm_cpufastset(gbl_machine *machine,
                                       uint8_t image[TEST_IMAGE_SIZE],
                                       uint32_t r0, uint32_t r1, uint32_t r2,
                                       uint32_t cpsr)
{
    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xEF0C0000));
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    if (!machine_load(machine, image)) {
        return false;
    }
    prepare_arm_instruction(machine, UINT32_C(0xEF0C0000), cpsr);
    machine->cpu.r0_7[0] = r0;
    machine->cpu.r0_7[1] = r1;
    machine->cpu.r0_7[2] = r2;
    return gbl_machine_set_hle_services(machine,
                                        GBL_HLE_SERVICE_CPUFASTSET) ==
           GBL_TIME_STATUS_OK;
}

static void test_hle_cpufastset_arm_copy_rounds(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    uint8_t expected[32];
    uint32_t index;
    bool prepared;
    const uint32_t control = UINT32_C(1); /* count 1, no fill, no bit 26 */

    prepared = hle_prepare_arm_cpufastset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        control, TEST_CPSR_SYSTEM | TEST_CPSR_N | TEST_CPSR_C);
    test_case(prepared, "ARM cpufastset copy image prepares");
    if (!prepared) {
        return;
    }
    for (index = 0u; index < 32u; ++index) {
        expected[index] = (uint8_t)(0x21u + index);
        machine.ewram[0x10u + index] = expected[index];
    }
    machine.cpu.r0_7[3] = UINT32_C(0xDEADBEEF);
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(1) &&
                  result.internal_cycles == UINT64_C(20) &&
                  !machine.cpu.stopped,
              "CpuFastSet copy charges 4 + 2 x 8 internal cycles once");
    test_case(gbl_test_bytes_equal(&machine.iwram[0x20], expected, 32u),
              "CpuFastSet count 1 rounds up to eight 32-bit words");
    test_case(machine.cpu.r0_7[0] == UINT32_C(0x02000030) &&
                  machine.cpu.r0_7[1] == UINT32_C(0x03000040) &&
                  machine.cpu.r0_7[2] == control &&
                  machine.cpu.r0_7[3] == UINT32_C(0xDEADBEEF) &&
                  (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_C)) ==
                      (TEST_CPSR_N | TEST_CPSR_C),
              "CpuFastSet copy advances r0/r1, preserves r2/r3/flags");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpufastset_count_zero_guard(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_cpufastset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        UINT32_C(0), TEST_CPSR_SYSTEM);
    test_case(prepared, "cpufastset count-zero image prepares");
    if (!prepared) {
        return;
    }
    machine.iwram[0x20u] = 0xA5u;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.cycles == 0u && result.instructions == 0u &&
                  machine.cpu.stopped &&
                  machine.cpu.stop_reason ==
                      GBL_CPU_STOP_HLE_CPUFASTSET_GUARD &&
                  machine.cpu.execution_address == UINT32_C(0x08000000),
              "count 0 stops hle-cpufastset-guard at the SWI PC");
    test_case(machine.iwram[0x20u] == 0xA5u,
              "count 0 writes no memory");
    test_case((machine.cpu.cpsr & TEST_CPSR_Z) != 0u,
              "count 0 sets Z before the terminal stop");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpufastset_guard_start(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_cpufastset(
        &machine, image, UINT32_C(0x01000000), UINT32_C(0x03000020),
        UINT32_C(1), TEST_CPSR_SYSTEM);
    test_case(prepared, "guard-start cpufastset image prepares");
    if (!prepared) {
        return;
    }
    machine.iwram[0x20u] = 0xA5u;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.cycles == 0u && result.instructions == 0u &&
                  machine.cpu.stopped &&
                  machine.cpu.stop_reason ==
                      GBL_CPU_STOP_HLE_CPUFASTSET_GUARD &&
                  machine.cpu.execution_address == UINT32_C(0x08000000),
              "source start below 0x02000000 stops hle-cpufastset-guard at the SWI PC");
    test_case(machine.iwram[0x20u] == 0xA5u,
              "cpufastset guard on source start writes no memory");
    test_case((machine.cpu.cpsr & TEST_CPSR_Z) != 0u,
              "cpufastset guard sets Z before the terminal stop");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpufastset_guard_wrapped_end(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    /* Source start is high, but the rounded eight-word span wraps its end
     * below 0x02000000. */
    prepared = hle_prepare_arm_cpufastset(
        &machine, image, UINT32_C(0xFFFFFFF0), UINT32_C(0x03000020),
        UINT32_C(1), TEST_CPSR_SYSTEM);
    test_case(prepared, "guard-wrapped-end cpufastset image prepares");
    if (!prepared) {
        return;
    }
    machine.iwram[0x20u] = 0xA5u;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.cycles == 0u && result.instructions == 0u &&
                  machine.cpu.stopped &&
                  machine.cpu.stop_reason ==
                      GBL_CPU_STOP_HLE_CPUFASTSET_GUARD,
              "wrapped rounded source end below 0x02000000 stops hle-cpufastset-guard");
    test_case(machine.iwram[0x20u] == 0xA5u &&
                  (machine.cpu.cpsr & TEST_CPSR_Z) != 0u,
              "cpufastset guard on wrapped end writes nothing and sets Z");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpufastset_register_policy(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;
    const uint32_t control = UINT32_C(1);

    prepared = hle_prepare_arm_cpufastset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        control, TEST_CPSR_SYSTEM | TEST_CPSR_N | TEST_CPSR_C);
    test_case(prepared, "cpufastset register-policy image prepares");
    if (!prepared) {
        return;
    }
    machine.cpu.r0_7[3] = UINT32_C(0xDEADBEEF);
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.instructions == UINT64_C(1) &&
                  result.internal_cycles == UINT64_C(20) &&
                  !machine.cpu.stopped &&
                  machine.cpu.r0_7[0] == UINT32_C(0x02000030) &&
                  machine.cpu.r0_7[1] == UINT32_C(0x03000040) &&
                  machine.cpu.r0_7[2] == control &&
                  machine.cpu.r0_7[3] == UINT32_C(0xDEADBEEF),
              "CpuFastSet advances r0/r1, preserves r2, and leaves r3 unchanged");
    test_case((machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_C)) ==
                  (TEST_CPSR_N | TEST_CPSR_C),
              "CpuFastSet preserves the caller flags");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpufastset_thumb_dispatch(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    uint8_t expected[32];
    uint32_t index;
    bool prepared;
    const uint16_t program[2] = { UINT16_C(0xDF0C), UINT16_C(0x46C0) };

    prepared = prepare_thumb_stream(&machine, image, UINT32_C(0x08000000),
                                    TEST_CPSR_SYSTEM | TEST_CPSR_T,
                                    program, 2u);
    test_case(prepared, "Thumb cpufastset dispatch image prepares");
    if (!prepared) {
        return;
    }
    for (index = 0u; index < 32u; ++index) {
        expected[index] = (uint8_t)(0x41u + index);
        machine.ewram[0x10u + index] = expected[index];
    }
    machine.cpu.r0_7[0] = UINT32_C(0x02000010);
    machine.cpu.r0_7[1] = UINT32_C(0x03000020);
    machine.cpu.r0_7[2] = UINT32_C(1);
    test_case(gbl_machine_set_hle_services(&machine,
                                           GBL_HLE_SERVICE_CPUFASTSET) ==
                  GBL_TIME_STATUS_OK,
              "HLE mask enables cpufastset before the Thumb SWI");
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(1) &&
                  result.internal_cycles == UINT64_C(20) &&
                  !machine.cpu.stopped,
              "Thumb DF0C dispatches the CpuFastSet planner and charges eight rounded words");
    test_case(gbl_test_bytes_equal(&machine.iwram[0x20], expected, 32u),
              "Thumb DF0C performs the same rounded 32-bit copy");
    test_case(machine.cpu.r0_7[0] == UINT32_C(0x02000030) &&
                  machine.cpu.r0_7[1] == UINT32_C(0x03000040),
              "Thumb DF0C advances r0/r1 to the rounded end");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpufastset_mask_zero_control(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool loaded;

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xEF0C0000));
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    loaded = machine_load(&machine, image);
    test_case(loaded, "mask-zero cpufastset control image loads");
    if (!loaded) {
        return;
    }
    prepare_arm_instruction(&machine, UINT32_C(0xEF0C0000),
                            TEST_CPSR_SYSTEM);
    test_case(machine.hle_service_mask == 0u,
              "mask-zero cpufastset control leaves HLE disabled");
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.cycles == 1u && result.instructions == 1u &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_SWI_NO_BIOS &&
                  machine.cpu.execution_address == UINT32_C(0x00000008) &&
                  machine.cpu.last_exception.kind == GBL_EXCEPTION_SWI,
              "mask-zero EF0C0000 keeps the no-BIOS SWI stop at vector 8");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpufastset_copy_overshoot(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    uint8_t expected[64];
    uint32_t index;
    bool prepared;
    const uint32_t control = UINT32_C(12); /* count 12, copy, no bit 26 */

    prepared = hle_prepare_arm_cpufastset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        control, TEST_CPSR_SYSTEM);
    test_case(prepared, "cpufastset overshoot image prepares");
    if (!prepared) {
        return;
    }
    for (index = 0u; index < 64u; ++index) {
        expected[index] = (uint8_t)(0x61u + index);
        machine.ewram[0x10u + index] = expected[index];
    }
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(1) &&
                  result.internal_cycles == UINT64_C(36) &&
                  !machine.cpu.stopped,
              "CpuFastSet count 12 copy charges 4 + 2 x 16 rounded words once");
    test_case(gbl_test_bytes_equal(&machine.iwram[0x20], expected, 64u),
              "CpuFastSet count 12 writes sixteen words, overshooting by four");
    test_case(machine.cpu.r0_7[0] == UINT32_C(0x02000050) &&
                  machine.cpu.r0_7[1] == UINT32_C(0x03000060) &&
                  machine.cpu.r0_7[2] == control,
              "CpuFastSet count 12 advances r0/r1 to the rounded end and preserves r2");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpufastset_fill_rounds(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    const uint8_t fixed[4] = { 0xEFu, 0xBEu, 0xADu, 0xDEu };
    uint8_t expected[32];
    uint32_t index;
    bool prepared;
    const uint32_t control = UINT32_C(0x01000001); /* fill, count 1 */

    prepared = hle_prepare_arm_cpufastset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        control, TEST_CPSR_SYSTEM);
    test_case(prepared, "cpufastset fill-rounds image prepares");
    if (!prepared) {
        return;
    }
    for (index = 0u; index < 4u; ++index) {
        machine.ewram[0x10u + index] = fixed[index];
    }
    for (index = 0u; index < 8u; ++index) {
        expected[index * 4u] = fixed[0];
        expected[index * 4u + 1u] = fixed[1];
        expected[index * 4u + 2u] = fixed[2];
        expected[index * 4u + 3u] = fixed[3];
    }
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(1) &&
                  result.internal_cycles == UINT64_C(20) &&
                  !machine.cpu.stopped,
              "CpuFastSet fill count 1 charges 4 + 2 x 8 rounded words once");
    test_case(gbl_test_bytes_equal(&machine.iwram[0x20], expected, 32u),
              "CpuFastSet fill replicates the fixed word across eight rounded words");
    test_case(machine.cpu.r0_7[0] == UINT32_C(0x02000014) &&
                  machine.cpu.r0_7[1] == UINT32_C(0x03000040) &&
                  machine.cpu.r0_7[2] == control,
              "CpuFastSet fill advances r0 by 4 and r1 by the rounded span");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpufastset_bit26_ignored(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    uint8_t expected[32];
    uint32_t index;
    bool prepared;
    const uint32_t control = UINT32_C(0x04000001); /* bit 26 set, count 1 */

    prepared = hle_prepare_arm_cpufastset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        control, TEST_CPSR_SYSTEM);
    test_case(prepared, "cpufastset bit-26 image prepares");
    if (!prepared) {
        return;
    }
    for (index = 0u; index < 32u; ++index) {
        expected[index] = (uint8_t)(0x81u + index);
        machine.ewram[0x10u + index] = expected[index];
    }
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(1) &&
                  result.internal_cycles == UINT64_C(20) &&
                  !machine.cpu.stopped,
              "bit 26 does not change the CpuFastSet 32-bit cycle policy");
    test_case(gbl_test_bytes_equal(&machine.iwram[0x20], expected, 32u),
              "bit 26 set still performs the same eight-word 32-bit copy");
    gbl_machine_dispose(&machine);
}

static void test_hle_arm_condition_false_noop(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool loaded;

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0x0F0B0000));
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    loaded = machine_load(&machine, image);
    test_case(loaded, "condition-false ARM SWI image loads");
    if (!loaded) {
        return;
    }
    prepare_arm_instruction(&machine, UINT32_C(0x0F0B0000),
                            TEST_CPSR_SYSTEM);
    machine.iwram[0x20u] = 0xA5u;
    machine.cpu.r0_7[0] = UINT32_C(0x02000010);
    machine.cpu.r0_7[1] = UINT32_C(0x03000020);
    test_case(gbl_machine_set_hle_services(&machine,
                                           GBL_HLE_SERVICE_CPUSET) ==
                  GBL_TIME_STATUS_OK,
              "HLE mask enables cpuset before the condition-false ARM SWI");
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(1) &&
                  !machine.cpu.stopped &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_NONE &&
                  machine.cpu.execution_address == UINT32_C(0x08000004),
              "condition-false ARM SWI retires as a sequential no-op");
    test_case(machine.iwram[0x20u] == 0xA5u,
              "condition-false ARM SWI performs no CpuSet memory effect");
    gbl_machine_dispose(&machine);
}

static void test_hle_mask_zero_no_bios_control(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool loaded;

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xEF0B0000));
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    loaded = machine_load(&machine, image);
    test_case(loaded, "mask-zero HLE control image loads");
    if (!loaded) {
        return;
    }
    prepare_arm_instruction(&machine, UINT32_C(0xEF0B0000),
                            TEST_CPSR_SYSTEM);
    test_case(machine.hle_service_mask == 0u,
              "mask-zero control leaves HLE disabled");
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.cycles == 1u && result.instructions == 1u &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_SWI_NO_BIOS &&
                  machine.cpu.execution_address == UINT32_C(0x00000008) &&
                  machine.cpu.last_exception.kind == GBL_EXCEPTION_SWI,
              "mask-zero EF0B0000 keeps the no-BIOS SWI stop at vector 8");
    gbl_machine_dispose(&machine);
}

/* Load an ARM EF0B0000 (SWI #0x0B0000 -> cpuset) image and prime r0/r1/r2.
 * prepare_arm_instruction preloads the pipeline so one unit retires the SWI
 * and the next instruction is fetched but not executed. */
static bool hle_prepare_arm_cpuset(gbl_machine *machine,
                                   uint8_t image[TEST_IMAGE_SIZE],
                                   uint32_t r0, uint32_t r1, uint32_t r2,
                                   uint32_t cpsr)
{
    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xEF0B0000));
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    if (!machine_load(machine, image)) {
        return false;
    }
    prepare_arm_instruction(machine, UINT32_C(0xEF0B0000), cpsr);
    machine->cpu.r0_7[0] = r0;
    machine->cpu.r0_7[1] = r1;
    machine->cpu.r0_7[2] = r2;
    return gbl_machine_set_hle_services(machine,
                                        GBL_HLE_SERVICE_CPUSET) ==
           GBL_TIME_STATUS_OK;
}

static bool hle_prepare_arm_swi(gbl_machine *machine,
                                uint8_t image[TEST_IMAGE_SIZE],
                                uint32_t opcode, uint32_t service_mask,
                                uint32_t r0, uint32_t r1, uint32_t cpsr)
{
    make_empty_image(image);
    write_word(image, 0x00u, opcode);
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    if (!machine_load(machine, image)) {
        return false;
    }
    prepare_arm_instruction(machine, opcode, cpsr);
    machine->cpu.r0_7[0] = r0;
    machine->cpu.r0_7[1] = r1;
    machine->cpu.r0_7[2] = UINT32_C(0x12345678);
    return gbl_machine_set_hle_services(machine, service_mask) ==
           GBL_TIME_STATUS_OK;
}

static void test_hle_div_truncates_toward_zero(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_swi(
        &machine, image, UINT32_C(0xEF060000), GBL_HLE_SERVICE_DIV,
        UINT32_C(10), UINT32_C(3), TEST_CPSR_SYSTEM | TEST_CPSR_N);
    test_case(prepared, "Div image prepares");
    if (!prepared) {
        return;
    }
    test_case(run_units(&machine, UINT64_C(256), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.internal_cycles == UINT64_C(69) &&
                  machine.cpu.r0_7[0] == UINT32_C(3) &&
                  machine.cpu.r0_7[1] == UINT32_C(1) &&
                  machine.cpu.r0_7[3] == UINT32_C(3) &&
                  machine.cpu.r0_7[2] == UINT32_C(0x12345678) &&
                  (machine.cpu.cpsr & TEST_CPSR_N) == TEST_CPSR_N,
              "Div returns q=3 r=1 r3=3, preserves r2/flags, charges 69");
    gbl_machine_dispose(&machine);
}

static void test_hle_div_negative_remainder(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_swi(
        &machine, image, UINT32_C(0xEF060000), GBL_HLE_SERVICE_DIV,
        UINT32_C(0xFFFFFFF6), UINT32_C(3), TEST_CPSR_SYSTEM);
    test_case(prepared, "negative Div image prepares");
    if (!prepared) {
        return;
    }
    test_case(run_units(&machine, UINT64_C(256), 1u, &result) &&
                  machine.cpu.r0_7[0] == UINT32_C(0xFFFFFFFD) &&
                  machine.cpu.r0_7[1] == UINT32_C(0xFFFFFFFF) &&
                  machine.cpu.r0_7[3] == UINT32_C(3),
              "Div truncates toward zero and keeps the numerator's remainder sign");
    gbl_machine_dispose(&machine);
}

static void test_hle_div_int_min_by_minus_one(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_swi(
        &machine, image, UINT32_C(0xEF060000), GBL_HLE_SERVICE_DIV,
        UINT32_C(0x80000000), UINT32_C(0xFFFFFFFF), TEST_CPSR_SYSTEM);
    test_case(prepared, "INT_MIN Div image prepares");
    if (!prepared) {
        return;
    }
    test_case(run_units(&machine, UINT64_C(256), 1u, &result) &&
                  machine.cpu.r0_7[0] == UINT32_C(0x80000000) &&
                  machine.cpu.r0_7[1] == 0u &&
                  machine.cpu.r0_7[3] == UINT32_C(0x80000000),
              "INT_MIN / -1 returns the documented wrapped quotient");
    gbl_machine_dispose(&machine);
}

static void test_hle_div_zero_stops(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_swi(
        &machine, image, UINT32_C(0xEF060000), GBL_HLE_SERVICE_DIV,
        UINT32_C(69), 0u, TEST_CPSR_SYSTEM);
    test_case(prepared, "zero-divisor Div image prepares");
    if (!prepared) {
        return;
    }
    test_case(run_units(&machine, UINT64_C(256), 1u, &result) &&
                  result.termination == GBL_RUN_STOPPED &&
                  machine.cpu.stopped &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_HLE_DIV_ZERO &&
                  machine.cpu.r0_7[0] == UINT32_C(69) &&
                  machine.cpu.r0_7[1] == 0u,
              "a zero divisor takes the named hle-div-zero stop");
    gbl_machine_dispose(&machine);
}

static void test_hle_sqrt_floor(void)
{
    static const struct {
        uint32_t input;
        uint32_t root;
    } cases[] = {
        { UINT32_C(0), UINT32_C(0) },
        { UINT32_C(1), UINT32_C(1) },
        { UINT32_C(0x7FFFFFFF), UINT32_C(46340) },
        { UINT32_C(0xFFFFFFFF), UINT32_C(0xFFFF) }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result;
        bool prepared;

        prepared = hle_prepare_arm_swi(
            &machine, image, UINT32_C(0xEF080000), GBL_HLE_SERVICE_SQRT,
            cases[index].input, 0u, TEST_CPSR_SYSTEM);
        test_case(prepared && run_units(&machine, UINT64_C(256), 1u, &result) &&
                      result.internal_cycles == UINT64_C(98) &&
                      machine.cpu.r0_7[0] == cases[index].root &&
                      machine.cpu.r0_7[1] == cases[index].root &&
                      machine.cpu.r0_7[3] == cases[index].root &&
                      machine.cpu.r0_7[2] == UINT32_C(0x12345678),
                  "Sqrt returns the floor root and the observed r1/r3 copies");
        gbl_machine_dispose(&machine);
    }
}

static bool hle_prepare_arm_lz77(gbl_machine *machine,
                                 uint8_t image[TEST_IMAGE_SIZE],
                                 uint32_t source, uint32_t destination)
{
    if (!hle_prepare_arm_swi(machine, image, UINT32_C(0xEF120000),
                             GBL_HLE_SERVICE_LZ77UNCOMPVRAM, source,
                             destination, TEST_CPSR_SYSTEM)) {
        return false;
    }
    return true;
}

static void test_hle_lz77_literals(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_lz77(&machine, image, UINT32_C(0x02000100),
                                    UINT32_C(0x02000200));
    test_case(prepared, "LZ77 literal image prepares");
    if (!prepared) {
        return;
    }
    write_word(machine.ewram, 0x100u, UINT32_C(0x00000410));
    machine.ewram[0x104u] = 0x00u; /* flags: four literals */
    machine.ewram[0x105u] = 'A';
    machine.ewram[0x106u] = 'B';
    machine.ewram[0x107u] = 'C';
    machine.ewram[0x108u] = 'D';
    test_case(run_units(&machine, UINT64_C(256), 1u, &result) &&
                  machine.ewram[0x200u] == 'A' &&
                  machine.ewram[0x201u] == 'B' &&
                  machine.ewram[0x202u] == 'C' &&
                  machine.ewram[0x203u] == 'D' &&
                  machine.cpu.r0_7[0] == UINT32_C(0x02000109) &&
                  machine.cpu.r0_7[1] == UINT32_C(0x02000208) &&
                  machine.cpu.r0_7[3] == 0u &&
                  machine.cpu.r0_7[2] == UINT32_C(0x12345678),
              "LZ77 copies literals, advances r0/r1, and zeroes r3");
    gbl_machine_dispose(&machine);
}

static void test_hle_lz77_back_reference(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_lz77(&machine, image, UINT32_C(0x02000100),
                                    UINT32_C(0x02000200));
    test_case(prepared, "LZ77 back-reference image prepares");
    if (!prepared) {
        return;
    }
    write_word(machine.ewram, 0x100u, UINT32_C(0x00000810));
    machine.ewram[0x104u] = 0x20u; /* literal, literal, back-reference */
    machine.ewram[0x105u] = 'A';
    machine.ewram[0x106u] = 'B';
    machine.ewram[0x107u] = 0x30u; /* length 6 */
    machine.ewram[0x108u] = 0x01u; /* distance 2 */
    test_case(run_units(&machine, UINT64_C(256), 1u, &result) &&
                  gbl_test_bytes_equal(&machine.ewram[0x200],
                                       (const uint8_t *)"ABABABAB", 8u),
              "LZ77 expands an overlapping back-reference byte-serially");
    gbl_machine_dispose(&machine);
}

static void test_hle_lz77_odd_size_drops_last_byte(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_lz77(&machine, image, UINT32_C(0x02000100),
                                    UINT32_C(0x02000200));
    test_case(prepared, "LZ77 odd-size image prepares");
    if (!prepared) {
        return;
    }
    write_word(machine.ewram, 0x100u, UINT32_C(0x00000310));
    machine.ewram[0x104u] = 0x00u;
    machine.ewram[0x105u] = 'X';
    machine.ewram[0x106u] = 'Y';
    machine.ewram[0x107u] = 'Z';
    machine.ewram[0x202u] = 0xA5u;
    test_case(run_units(&machine, UINT64_C(256), 1u, &result) &&
                  machine.ewram[0x200u] == 'X' &&
                  machine.ewram[0x201u] == 'Y' &&
                  machine.ewram[0x202u] == 0xA5u,
              "LZ77 leaves the trailing odd byte unwritten");
    gbl_machine_dispose(&machine);
}

static void test_hle_lz77_guard_stops(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_lz77(&machine, image, UINT32_C(0x01000000),
                                    UINT32_C(0x02000200));
    test_case(prepared, "LZ77 BIOS-source image prepares");
    if (!prepared) {
        return;
    }
    test_case(run_units(&machine, UINT64_C(256), 1u, &result) &&
                  result.termination == GBL_RUN_STOPPED &&
                  machine.cpu.stopped &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_HLE_LZ77_GUARD,
              "a BIOS-region source takes the named hle-lz77-guard stop");
    gbl_machine_dispose(&machine);
}

static void test_hle_lz77_pending_halfword_is_stale(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;
    static const uint8_t expected[8] = {
        0x41u, 0x00u, 0x00u, 0x00u, 0x00u, 0x00u, 0x00u, 0x00u
    };

    prepared = hle_prepare_arm_lz77(&machine, image, UINT32_C(0x02000100),
                                    UINT32_C(0x02000200));
    test_case(prepared, "LZ77 distance-1 image prepares");
    if (!prepared) {
        return;
    }
    write_word(machine.ewram, 0x100u, UINT32_C(0x00000810));
    machine.ewram[0x104u] = 0x40u; /* literal, then back-reference */
    machine.ewram[0x105u] = 'A';
    machine.ewram[0x106u] = 0x40u; /* length 7 */
    machine.ewram[0x107u] = 0x00u; /* distance 1 */
    test_case(run_units(&machine, UINT64_C(256), 1u, &result) &&
                  gbl_test_bytes_equal(&machine.ewram[0x200], expected, 8u),
              "LZ77 distance-1 reads the stale pending halfword");
    gbl_machine_dispose(&machine);
}

static bool hle_prepare_arm_rlvram(gbl_machine *machine,
                                   uint8_t image[TEST_IMAGE_SIZE],
                                   uint32_t service_mask, uint32_t size)
{
    /* One run of five 'A', then three literals. */
    static const uint8_t stream[6] = {
        0x82u, 'A', 0x02u, 'B', 'C', 'D'
    };
    size_t index;

    if (!hle_prepare_arm_swi(machine, image, UINT32_C(0xEF150000),
                             service_mask, UINT32_C(0x02000100),
                             UINT32_C(0x06000000), TEST_CPSR_SYSTEM)) {
        return false;
    }
    write_word(machine->ewram, 0x100u, UINT32_C(0x30) | (size << 8));
    for (index = 0u; index < sizeof(stream); ++index) {
        machine->ewram[0x104u + index] = stream[index];
    }
    for (index = 0u; index < 8u; ++index) {
        machine->vram[index] = 0xA5u;
    }
    return true;
}

static void test_hle_rlvram_vector(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;

    test_case(hle_prepare_arm_rlvram(&machine, image,
                                     GBL_HLE_SERVICE_MASK_ALL, 8u) &&
                  run_units(&machine, UINT64_C(256), 1u, &result) &&
                  result.internal_cycles == UINT64_C(8) &&
                  gbl_test_bytes_equal(machine.vram,
                                       (const uint8_t *)"AAAAABCD", 8u) &&
                  machine.cpu.r0_7[0] == UINT32_C(0x02000100) &&
                  machine.cpu.r0_7[1] == UINT32_C(0x06000000) &&
                  machine.cpu.r0_7[2] == UINT32_C(0x12345678) &&
                  machine.cpu.r0_7[3] == 0u &&
                  machine.cpu.cpsr == TEST_CPSR_SYSTEM,
              "RLUnCompVram writes runs and literals and keeps r0-r3 and flags");
    gbl_machine_dispose(&machine);
}

static void test_hle_rlvram_odd_size_stops(void)
{
    static const uint8_t sentinel[8] = {
        0xA5u, 0xA5u, 0xA5u, 0xA5u, 0xA5u, 0xA5u, 0xA5u, 0xA5u
    };
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;

    test_case(hle_prepare_arm_rlvram(&machine, image,
                                     GBL_HLE_SERVICE_MASK_ALL, 7u) &&
                  run_units(&machine, UINT64_C(256), 1u, &result) &&
                  result.termination == GBL_RUN_STOPPED &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_HLE_RL_GUARD &&
                  gbl_test_bytes_equal(machine.vram, sentinel, 8u),
              "an odd size takes hle-rl-guard and writes nothing");
    gbl_machine_dispose(&machine);
}

static void test_hle_rlvram_masked_off(void)
{
    static const struct {
        uint32_t mask;
        gbl_cpu_stop_reason reason;
    } cases[] = {
        { 0u, GBL_CPU_STOP_SWI_NO_BIOS },
        { GBL_HLE_SERVICE_MASK_ALL & ~GBL_HLE_SERVICE_RLUNCOMPVRAM,
          GBL_CPU_STOP_UNSUPPORTED_HLE_SWI }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result;

        test_case(hle_prepare_arm_rlvram(&machine, image, cases[index].mask,
                                         8u) &&
                      run_units(&machine, UINT64_C(256), 1u, &result) &&
                      machine.cpu.stop_reason == cases[index].reason &&
                      machine.vram[0] == 0xA5u,
                  "a masked-off RLUnCompVram keeps its named refusal");
        gbl_machine_dispose(&machine);
    }
}

static bool hle_prepare_arm_rrr(gbl_machine *machine,
                                uint8_t image[TEST_IMAGE_SIZE],
                                uint32_t flags)
{
    return hle_prepare_arm_swi(machine, image, UINT32_C(0xEF010000),
                               GBL_HLE_SERVICE_REGISTERRAMRESET, flags, 0u,
                               TEST_CPSR_SYSTEM);
}

static void test_hle_rrr_clears_selected_regions(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_rrr(&machine, image, UINT32_C(0x01));
    test_case(prepared, "RegisterRamReset EWRAM image prepares");
    if (!prepared) {
        return;
    }
    machine.ewram[0x10u] = 0xA5u;
    machine.iwram[0x10u] = 0x5Au;
    machine.dispcnt = 0u;
    test_case(run_units(&machine, UINT64_C(512), 1u, &result) &&
                  machine.ewram[0x10u] == 0u &&
                  machine.iwram[0x10u] == 0x5Au &&
                  machine.dispcnt == UINT16_C(0x0080),
              "RegisterRamReset clears only the selected region and forces blank");
    gbl_machine_dispose(&machine);
}

static void test_hle_rrr_preserves_iwram_top(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_rrr(&machine, image, UINT32_C(0x02));
    test_case(prepared, "RegisterRamReset IWRAM image prepares");
    if (!prepared) {
        return;
    }
    machine.iwram[0x10u] = 0xA5u;
    machine.iwram[GBL_IWRAM_SIZE - 1u] = 0x5Au;
    test_case(run_units(&machine, UINT64_C(512), 1u, &result) &&
                  machine.iwram[0x10u] == 0u &&
                  machine.iwram[GBL_IWRAM_SIZE - 1u] == 0x5Au,
              "RegisterRamReset preserves the top 0x200 bytes of IWRAM");
    gbl_machine_dispose(&machine);
}

static void test_hle_rrr_resets_io_state(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_rrr(&machine, image, UINT32_C(0x80));
    test_case(prepared, "RegisterRamReset I/O image prepares");
    if (!prepared) {
        return;
    }
    machine.interrupt_enable = UINT16_C(0x0001);
    machine.interrupt_master_enable = 1u;
    machine.waitcnt = UINT16_C(0x4317);
    test_case(run_units(&machine, UINT64_C(512), 1u, &result) &&
                  machine.interrupt_enable == 0u &&
                  machine.interrupt_master_enable == 0u &&
                  machine.waitcnt == 0u &&
                  machine.dispcnt == UINT16_C(0x0080),
              "RegisterRamReset bit 7 resets the modeled I/O state");
    gbl_machine_dispose(&machine);
}

static void test_hle_rrr_zero_flags_only_blanks(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_rrr(&machine, image, 0u);
    test_case(prepared, "RegisterRamReset zero-flag image prepares");
    if (!prepared) {
        return;
    }
    machine.ewram[0x10u] = 0xA5u;
    test_case(run_units(&machine, UINT64_C(512), 1u, &result) &&
                  machine.ewram[0x10u] == 0xA5u &&
                  machine.dispcnt == UINT16_C(0x0080),
              "RegisterRamReset with zero flags only forces the display blank");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpuset_16bit_copy(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;
    uint32_t index;

    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        UINT32_C(3), /* count 3, 16-bit, copy */
        TEST_CPSR_SYSTEM | TEST_CPSR_N | TEST_CPSR_C);
    test_case(prepared, "16-bit copy CpuSet image prepares");
    if (!prepared) {
        return;
    }
    for (index = 0u; index < 6u; ++index) {
        machine.ewram[0x10u + index] = (uint8_t)(0x11u + index);
    }
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(1) &&
                  result.internal_cycles == UINT64_C(7) &&
                  !machine.cpu.stopped,
              "16-bit CpuSet copy charges 4 + 3 x 1 internal cycles once");
    test_case(gbl_test_bytes_equal(&machine.iwram[0x20], &machine.ewram[0x10],
                                   6u),
              "16-bit CpuSet copy transfers count units in order");
    test_case(machine.cpu.r0_7[3] == UINT32_C(0x170) &&
                  machine.cpu.r0_7[0] == UINT32_C(0x02000010) &&
                  machine.cpu.r0_7[1] == UINT32_C(0x03000020) &&
                  machine.cpu.r0_7[2] == UINT32_C(3) &&
                  (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_C)) ==
                      (TEST_CPSR_N | TEST_CPSR_C),
              "16-bit copy sets r3=0x170, preserves r2/flags, leaves r0/r1");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpuset_io_destination_noop(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;
    uint32_t dispcnt_before;
    uint32_t ppu_dispcnt_before;

    /* A CpuSet destination in the IO region is a documented project-selected
     * no-op; 0x04000000/0x04000001 must not mutate DISPCNT or trip the unit
     * time-preview consistency check. */
    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x04000000),
        UINT32_C(2), TEST_CPSR_SYSTEM);
    test_case(prepared, "IO-destination CpuSet image prepares");
    if (!prepared) {
        return;
    }
    machine.ewram[0x10u] = 0xFFu;
    machine.ewram[0x11u] = 0xFFu;
    machine.ewram[0x12u] = 0xFFu;
    machine.ewram[0x13u] = 0xFFu;
    dispcnt_before = machine.dispcnt;
    ppu_dispcnt_before = machine.ppu.dispcnt;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(1) &&
                  !machine.cpu.stopped &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_NONE,
              "IO-destination CpuSet retires without an internal-error stop");
    test_case(machine.dispcnt == dispcnt_before &&
                  machine.ppu.dispcnt == ppu_dispcnt_before,
              "IO-destination CpuSet leaves DISPCNT unchanged");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpuset_bus_side_effects(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        UINT32_C(2), TEST_CPSR_SYSTEM);
    test_case(prepared, "bus-side-effect CpuSet image prepares");
    if (!prepared) {
        return;
    }
    /* Move the SWI to the last ROM word so its trailing fetch falls off the
     * ROM tail and, like any fallback read, leaves the open-bus latch alone.
     * That makes the HLE-published latch observable after the unit. */
    machine.cpu.execution_address = UINT32_C(0x080000BC);
    machine.cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x080000BC), UINT32_C(0xEF0B0000), 4u, true
    };
    machine.cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x080000C0), UINT32_C(0xE1A00000), 4u, true
    };
    machine.ewram[0x10u] = 0x11u;
    machine.ewram[0x11u] = 0x22u;
    machine.ewram[0x12u] = 0x33u;
    machine.ewram[0x13u] = 0x44u;
    machine.open_bus = UINT32_C(0xDEADBEEF);
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  gbl_test_bytes_equal(&machine.iwram[0x20],
                                       &machine.ewram[0x10], 4u),
              "bus-side-effect CpuSet still copies in order");
    test_case(machine.open_bus == UINT32_C(0x44334433),
              "HLE source reads chain the normal open-bus latch");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpuset_source_samples_charge_point(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    gbl_bus_result timer_write;
    bool prepared;
    uint32_t copied;

    /* A time-dependent I/O source (timer 0 counter, divisor 1) must be sampled
     * at the HLE-charge point, before the trailing fetch advances machine
     * time. If the end-of-unit preview were used the copy would equal the
     * counter at unit completion instead. */
    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x04000100), UINT32_C(0x03000020),
        UINT32_C(1), TEST_CPSR_SYSTEM);
    test_case(prepared, "time-dependent-source CpuSet image prepares");
    if (!prepared) {
        return;
    }
    timer_write = gbl_bus_write(&machine, UINT32_C(0x04000102), 2u,
                                GBL_BUS_CLASS_NONSEQUENTIAL,
                                UINT32_C(0x0080));
    test_case(timer_write.status == GBL_BUS_STATUS_OK,
              "timer 0 enables with divisor 1 before the CpuSet");
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  !machine.cpu.stopped,
              "time-dependent-source CpuSet retires");
    copied = (uint32_t)machine.iwram[0x20] |
             ((uint32_t)machine.iwram[0x21] << 8u);
    {
        gbl_machine_time_preview end_preview = { 0 };
        uint32_t counter_at_end = 0u;

        test_case(gbl_machine_prepare_time(&machine, machine.master_cycles,
                                           &end_preview) ==
                      GBL_TIME_STATUS_OK,
                  "end-of-unit timer preview prepares");
        counter_at_end =
            (uint32_t)gbl_timer_read(&end_preview, UINT32_C(0x04000100)) |
            ((uint32_t)gbl_timer_read(&end_preview,
                                      UINT32_C(0x04000101))
             << 8u);
        test_case(copied > 0u && copied < counter_at_end,
                  "HLE source read samples before the trailing fetch");
    }
    gbl_machine_dispose(&machine);
}

static void test_hle_cpuset_32bit_copy(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;
    uint32_t index;
    const uint32_t control = UINT32_C(0x04000002); /* count 2, 32-bit copy */

    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        control, TEST_CPSR_SYSTEM | TEST_CPSR_N | TEST_CPSR_C);
    test_case(prepared, "32-bit copy CpuSet image prepares");
    if (!prepared) {
        return;
    }
    for (index = 0u; index < 8u; ++index) {
        machine.ewram[0x10u + index] = (uint8_t)(0x21u + index);
    }
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(1) &&
                  result.internal_cycles == UINT64_C(8) &&
                  !machine.cpu.stopped,
              "32-bit CpuSet copy charges 4 + 2 x 2 internal cycles once");
    test_case(gbl_test_bytes_equal(&machine.iwram[0x20], &machine.ewram[0x10],
                                   8u),
              "32-bit CpuSet copy transfers count word units in order");
    test_case(machine.cpu.r0_7[3] == UINT32_C(0x170) &&
                  machine.cpu.r0_7[0] == UINT32_C(0x02000018) &&
                  machine.cpu.r0_7[1] == UINT32_C(0x03000028) &&
                  machine.cpu.r0_7[2] == control &&
                  (machine.cpu.cpsr & (TEST_CPSR_N | TEST_CPSR_C)) ==
                      (TEST_CPSR_N | TEST_CPSR_C),
              "32-bit copy advances r0/r1 past the region, preserving r2/flags");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpufastset_cpuset_unchanged(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    uint32_t index;
    bool prepared;
    const uint32_t control = UINT32_C(0x04000002); /* count 2, 32-bit copy */

    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        control, TEST_CPSR_SYSTEM);
    test_case(prepared, "CpuSet isolation image prepares");
    if (!prepared) {
        return;
    }
    for (index = 0u; index < 8u; ++index) {
        machine.ewram[0x10u + index] = (uint8_t)(0x21u + index);
    }
    machine.iwram[0x28u] = 0xA5u;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(1) &&
                  result.internal_cycles == UINT64_C(8) &&
                  !machine.cpu.stopped,
              "CpuSet still charges exactly 4 + 2 x 2 cycles after the CpuFastSet decode");
    test_case(gbl_test_bytes_equal(&machine.iwram[0x20], &machine.ewram[0x10],
                                   8u) &&
                  machine.iwram[0x28u] == 0xA5u,
              "CpuSet copies exactly two words and leaves the next word untouched");
    test_case(machine.cpu.r0_7[3] == UINT32_C(0x170) &&
                  machine.cpu.r0_7[0] == UINT32_C(0x02000018) &&
                  machine.cpu.r0_7[1] == UINT32_C(0x03000028) &&
                  machine.cpu.r0_7[2] == control,
              "CpuSet still advances r0/r1 by count, preserves r2, and pins r3");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpuset_16bit_fill(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;
    const uint32_t control = UINT32_C(0x01000002); /* count 2, fill, 16-bit */
    const uint8_t expected[4] = { 0xEFu, 0xBEu, 0xEFu, 0xBEu };

    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        control, TEST_CPSR_SYSTEM);
    test_case(prepared, "16-bit fill CpuSet image prepares");
    if (!prepared) {
        return;
    }
    machine.ewram[0x10u] = 0xEFu;
    machine.ewram[0x11u] = 0xBEu;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(1) &&
                  result.internal_cycles == UINT64_C(6) &&
                  !machine.cpu.stopped,
              "16-bit CpuSet fill charges 4 + 2 x 1 internal cycles once");
    test_case(gbl_test_bytes_equal(&machine.iwram[0x20], expected, 4u),
              "16-bit CpuSet fill writes the fixed source unit count times");
    test_case(machine.cpu.r0_7[3] == UINT32_C(0x170) &&
                  machine.cpu.r0_7[0] == UINT32_C(0x02000010) &&
                  machine.cpu.r0_7[1] == UINT32_C(0x03000020) &&
                  machine.cpu.r0_7[2] == control,
              "16-bit fill leaves r0/r1 unchanged (project-selected)");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpuset_32bit_fill(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;
    const uint32_t control = UINT32_C(0x05000002); /* count 2, fill, 32-bit */
    const uint8_t expected[8] = { 0xEFu, 0xBEu, 0xADu, 0xDEu,
                                  0xEFu, 0xBEu, 0xADu, 0xDEu };

    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        control, TEST_CPSR_SYSTEM);
    test_case(prepared, "32-bit fill CpuSet image prepares");
    if (!prepared) {
        return;
    }
    machine.ewram[0x10u] = 0xEFu;
    machine.ewram[0x11u] = 0xBEu;
    machine.ewram[0x12u] = 0xADu;
    machine.ewram[0x13u] = 0xDEu;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(1) &&
                  result.internal_cycles == UINT64_C(8) &&
                  !machine.cpu.stopped,
              "32-bit CpuSet fill charges 4 + 2 x 2 internal cycles once");
    test_case(gbl_test_bytes_equal(&machine.iwram[0x20], expected, 8u),
              "32-bit CpuSet fill writes the fixed word count times");
    test_case(machine.cpu.r0_7[3] == UINT32_C(0x170) &&
                  machine.cpu.r0_7[0] == UINT32_C(0x02000014) &&
                  machine.cpu.r0_7[1] == UINT32_C(0x03000028) &&
                  machine.cpu.r0_7[2] == control,
              "32-bit fill advances r0 by 4 and r1 past the written region");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpuset_ignored_bits(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;
    uint32_t index;
    /* count 2, 16-bit copy, with ignored bits 21-23/25/30/31 set. */
    const uint32_t control =
        UINT32_C(0x42E00002);

    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        control, TEST_CPSR_SYSTEM);
    test_case(prepared, "ignored-control-bits CpuSet image prepares");
    if (!prepared) {
        return;
    }
    for (index = 0u; index < 4u; ++index) {
        machine.ewram[0x10u + index] = (uint8_t)(0x31u + index);
    }
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(1) &&
                  result.internal_cycles == UINT64_C(6),
              "ignored control bits do not change the 16-bit copy cost");
    test_case(gbl_test_bytes_equal(&machine.iwram[0x20], &machine.ewram[0x10],
                                   4u) &&
                  machine.cpu.r0_7[0] == UINT32_C(0x02000010) &&
                  machine.cpu.r0_7[1] == UINT32_C(0x03000020) &&
                  machine.cpu.r0_7[3] == UINT32_C(0x170),
              "ignored control bits do not change the transfer or registers");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpuset_unaligned(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;
    uint32_t index;

    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x02000011), UINT32_C(0x03000021),
        UINT32_C(2), TEST_CPSR_SYSTEM);
    test_case(prepared, "unaligned CpuSet image prepares");
    if (!prepared) {
        return;
    }
    for (index = 0u; index < 4u; ++index) {
        machine.ewram[0x10u + index] = (uint8_t)(0x51u + index);
    }
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(1),
              "unaligned CpuSet copy retires");
    test_case(gbl_test_bytes_equal(&machine.iwram[0x20], &machine.ewram[0x10],
                                   4u),
              "unaligned source/destination align down to the unit width");
    test_case(machine.cpu.r0_7[0] == UINT32_C(0x02000011) &&
                  machine.cpu.r0_7[1] == UINT32_C(0x03000021),
              "unaligned 16-bit copy leaves r0/r1 unchanged");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpuset_overlap(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;
    const uint8_t expected[8] = { 0x01u, 0x02u, 0x01u, 0x02u,
                                  0x01u, 0x02u, 0x01u, 0x02u };

    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x02000012),
        UINT32_C(4), TEST_CPSR_SYSTEM);
    test_case(prepared, "overlapping CpuSet image prepares");
    if (!prepared) {
        return;
    }
    machine.ewram[0x10u] = 0x01u;
    machine.ewram[0x11u] = 0x02u;
    machine.ewram[0x12u] = 0x03u;
    machine.ewram[0x13u] = 0x04u;
    machine.ewram[0x14u] = 0x05u;
    machine.ewram[0x15u] = 0x06u;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT,
              "overlapping CpuSet copy retires");
    test_case(gbl_test_bytes_equal(&machine.ewram[0x12], expected, 8u),
              "overlapping copy proceeds in ascending unit order");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpuset_cycle_budget(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        UINT32_C(2), TEST_CPSR_SYSTEM);
    test_case(prepared, "cycle-budget CpuSet image prepares");
    if (!prepared) {
        return;
    }
    machine.ewram[0x10u] = 0x11u;
    machine.ewram[0x11u] = 0x22u;
    machine.ewram[0x12u] = 0x33u;
    machine.ewram[0x13u] = 0x44u;
    machine.iwram[0x20u] = 0xA5u;
    /* The fixed 4 + 2 x 1 internal cycles alone exceed this budget. */
    test_case(run_units(&machine, UINT64_C(5), 1u, &result) &&
                  result.termination == GBL_RUN_TIMEOUT &&
                  result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
                  result.cycles == 0u && result.instructions == 0u,
              "a too-small budget refuses the CpuSet before any work");
    test_case(machine.iwram[0x20u] == 0xA5u && !machine.cpu.stopped,
              "the refused CpuSet leaves the destination unchanged");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpuset_count_zero(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        UINT32_C(0), TEST_CPSR_SYSTEM);
    test_case(prepared, "count-0 CpuSet image prepares");
    if (!prepared) {
        return;
    }
    machine.iwram[0x20u] = 0xA5u;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == UINT64_C(1) &&
                  result.internal_cycles == UINT64_C(4) &&
                  !machine.cpu.stopped,
              "count 0 continues, retires one instruction, and charges dispatch");
    test_case(machine.iwram[0x20u] == 0xA5u &&
                  machine.cpu.r0_7[0] == UINT32_C(0x02000010) &&
                  machine.cpu.r0_7[1] == UINT32_C(0x03000020) &&
                  machine.cpu.r0_7[3] == 0u,
              "count 0 writes nothing and leaves r0/r1/r3 unchanged");
    test_case((machine.cpu.cpsr & TEST_CPSR_Z) != 0u,
              "count 0 sets Z");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpuset_guard_start(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x01000000), UINT32_C(0x03000020),
        UINT32_C(2), TEST_CPSR_SYSTEM);
    test_case(prepared, "guard-start CpuSet image prepares");
    if (!prepared) {
        return;
    }
    machine.iwram[0x20u] = 0xA5u;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.cycles == 0u && result.instructions == 0u &&
                  machine.cpu.stopped &&
                  machine.cpu.stop_reason ==
                      GBL_CPU_STOP_HLE_CPUSET_GUARD &&
                  machine.cpu.execution_address == UINT32_C(0x08000000),
              "source start below 0x02000000 stops hle-cpuset-guard at the SWI PC");
    test_case(machine.iwram[0x20u] == 0xA5u &&
                  machine.cpu.r0_7[3] == 0u,
              "guard on source start writes no memory and sets no r3");
    test_case((machine.cpu.cpsr & TEST_CPSR_Z) != 0u,
              "guard sets Z before the terminal stop");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpuset_guard_end(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool prepared;

    /* Source start is high, but the wrapped end lands below 0x02000000. */
    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0xFFFFFFFE), UINT32_C(0x03000020),
        UINT32_C(2), TEST_CPSR_SYSTEM);
    test_case(prepared, "guard-end CpuSet image prepares");
    if (!prepared) {
        return;
    }
    machine.iwram[0x20u] = 0xA5u;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.cycles == 0u && result.instructions == 0u &&
                  machine.cpu.stop_reason ==
                      GBL_CPU_STOP_HLE_CPUSET_GUARD,
              "wrapped source end below 0x02000000 stops hle-cpuset-guard");
    test_case(machine.iwram[0x20u] == 0xA5u &&
                  (machine.cpu.cpsr & TEST_CPSR_Z) != 0u,
              "guard on source end writes nothing and sets Z");
    gbl_machine_dispose(&machine);
}

static void test_hle_cpuset_mode_effects(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    gbl_trace_record records[8] = { { 0 } };
    gbl_trace_buffer trace = { records, 8u, 0u, 0u };
    uint32_t svc_lr_before;
    uint32_t spsr_before;
    bool prepared;
    bool saw_exception = false;
    size_t index;

    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        UINT32_C(1), TEST_CPSR_SYSTEM);
    test_case(prepared, "mode-effects CpuSet image prepares");
    if (!prepared) {
        return;
    }
    machine.ewram[0x10u] = 0x5Au;
    machine.ewram[0x11u] = 0xA5u;
    svc_lr_before = machine.cpu.svc_r13_14[1];
    spsr_before = machine.cpu.spsr[2];
    test_case(run_traced_units(&machine, UINT64_C(64), 1u,
                               GBL_TRACE_CATEGORY_MASK, &trace, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.instructions == UINT64_C(1) &&
                  machine.cpu.execution_address == UINT32_C(0x08000004),
              "successful HLE SWI retires and fetches the next instruction");
    for (index = 0u; index < trace.count; ++index) {
        if (records[index].category == GBL_TRACE_EXCEPTION) {
            saw_exception = true;
        }
    }
    test_case(!saw_exception &&
                  machine.cpu.last_exception.kind == GBL_EXCEPTION_NONE &&
                  (machine.cpu.cpsr & TEST_CPSR_MODE_MASK) ==
                      TEST_CPSR_SYSTEM &&
                  (machine.cpu.cpsr & TEST_CPSR_T) == 0u,
              "HLE SWI takes no exception and keeps the caller mode");
    test_case(machine.cpu.svc_r13_14[1] == svc_lr_before &&
                  machine.cpu.spsr[2] == spsr_before,
              "HLE SWI leaves the SVC bank and SPSR unchanged");
    gbl_machine_dispose(&machine);
}

static void test_hle_no_bios_control_image(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool loaded;
    bool exact;

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xEF0B0000));
    write_word(image, 0x04u, UINT32_C(0xE3A0002A));
    write_word(image, 0x08u, UINT32_C(0xE3A00063));
    loaded = machine_load(&machine, image);
    test_case(loaded, "mask-zero no-BIOS control image loads");
    if (!loaded) {
        return;
    }
    machine.cpu.cpsr = UINT32_C(0xA000001F);
    exact = gbl_machine_set_hle_services(&machine, 0u) == GBL_TIME_STATUS_OK &&
            run_units(&machine, UINT64_C(15), 0u, &result);
    test_case(exact && result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.cycles == UINT64_C(15) &&
                  result.instructions == UINT64_C(1) &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_SWI_NO_BIOS,
              "mask 0 keeps the no-BIOS SWI stop at 15 cycles / one instruction");
    test_case(machine.cpu.cpsr == UINT32_C(0xA0000093) &&
                  machine.cpu.svc_r13_14[1] == UINT32_C(0x08000004) &&
                  machine.cpu.spsr[2] == UINT32_C(0xA000001F) &&
                  machine.cpu.execution_address == UINT32_C(0x00000008) &&
                  machine.cpu.last_exception.kind == GBL_EXCEPTION_SWI,
              "mask 0 still enters SVC and selects vector 8");
    gbl_machine_dispose(&machine);
}

/* Load a synthetic ARM image, apply the project-selected HLE boot state, and
 * stage an EWRAM `BX LR` handler with its pointer word at 0x03007FFC. The
 * boundary pipeline is primed at 0x08000000 with IF/IE/IME set and CPSR.I
 * clear so the first boundary accepts an IRQ. */
static bool prepare_hle_irq_machine(gbl_machine *machine,
                                    uint8_t image[TEST_IMAGE_SIZE])
{
    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xE1A00000));
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    if (!machine_load(machine, image)) {
        return false;
    }
    if (gbl_machine_apply_hle_boot_state(machine) != GBL_TIME_STATUS_OK ||
        gbl_machine_set_hle_services(machine, GBL_HLE_SERVICE_IRQ) !=
            GBL_TIME_STATUS_OK) {
        return false;
    }
    write_word(machine->ewram, 0x00u, UINT32_C(0xE12FFF1E));
    write_word(machine->iwram, 0x7FFCu, UINT32_C(0x02000000));
    machine->cpu.execution_address = UINT32_C(0x08000000);
    machine->cpu.cpsr = TEST_CPSR_SYSTEM;
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000000), UINT32_C(0xE1A00000), 4u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000004), UINT32_C(0xE1A00000), 4u, true
    };
    machine->cpu.next_fetch_sequential = true;
    machine->cpu.r0_7[0] = UINT32_C(0x11111111);
    machine->cpu.r0_7[1] = UINT32_C(0x22222222);
    machine->cpu.r0_7[2] = UINT32_C(0x33333333);
    machine->cpu.r0_7[3] = UINT32_C(0x44444444);
    machine->cpu.usr_r8_14[4] = UINT32_C(0x55555555); /* r12 */
    machine->interrupt_flags = UINT16_C(0x0008);
    machine->interrupt_enable = UINT16_C(0x0008);
    machine->interrupt_master_enable = 1u;
    return true;
}

static void test_hle_irq_round_trip(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_run_result resumed = { 0 };
    const uint32_t frame_base = GBL_HLE_BOOT_SP_IRQ - UINT32_C(24);
    const size_t frame = (size_t)(frame_base - UINT32_C(0x03000000));
    bool prepared = prepare_hle_irq_machine(&machine, image);

    test_case(prepared,
              "HLE IRQ fixture loads, applies the boot state, and installs the handler");
    if (!prepared) {
        return;
    }
    test_case(run_units(&machine, UINT64_C(64), 3u, &result) &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == 1u &&
                  !machine.cpu.stopped,
              "IRQ entry, guest handler, and sentinel epilogue complete without retiring a second instruction");
    test_case(machine.cpu.spsr[1] == TEST_CPSR_SYSTEM &&
                  machine.cpu.cpsr == TEST_CPSR_SYSTEM,
              "the epilogue restores CPSR from SPSR_irq");
    test_case(read_test_word(machine.iwram, frame) == UINT32_C(0x11111111) &&
                  read_test_word(machine.iwram, frame + 4u) ==
                      UINT32_C(0x22222222) &&
                  read_test_word(machine.iwram, frame + 8u) ==
                      UINT32_C(0x33333333) &&
                  read_test_word(machine.iwram, frame + 12u) ==
                      UINT32_C(0x44444444) &&
                  read_test_word(machine.iwram, frame + 16u) ==
                      UINT32_C(0x55555555) &&
                  read_test_word(machine.iwram, frame + 20u) ==
                      GBL_HLE_IRQ_RETURN_SENTINEL,
              "the entry pushes the six-word r0-r3/r12/return frame to the IRQ stack");
    test_case(machine.cpu.irq_r13_14[0] == GBL_HLE_BOOT_SP_IRQ &&
                  machine.cpu.irq_r13_14[1] == UINT32_C(0x08000004),
              "the epilogue restores SP_irq and LR_irq");
    test_case(machine.cpu.execution_address == UINT32_C(0x08000000) &&
                  !machine.cpu.irq_trampoline_active &&
                  !machine.cpu.pipeline[0].valid &&
                  !machine.cpu.pipeline[1].valid,
              "the epilogue resumes at the interrupted instruction and clears the active flag");
    /* The trampoline never acknowledges IF; the guest handler owns that. Clear
     * the pending flag here so the resume path is not immediately re-entered. */
    machine.interrupt_flags = 0u;
    test_case(run_units(&machine, UINT64_C(64), 2u, &resumed) &&
                  resumed.termination == GBL_RUN_PROGRESS &&
                  resumed.instructions == 1u &&
                  machine.cpu.execution_address == UINT32_C(0x08000004),
              "the interrupted instruction resumes and retires exactly once");
    gbl_machine_dispose(&machine);
}

/* Load a synthetic ARM image, apply the project-selected HLE boot state, install
 * `service_mask`, and stage an EWRAM wait handler with its pointer word at
 * 0x03007FFC. The handler always increments the counter at r12 (0x02000100) and
 * returns through BX LR. With `write_flag_word` it stores the serviced halfword
 * (1) into the guest flag word at 0x03007FF8; with `ack_if` it acknowledges IF
 * at 0x04000202. The full handler is 13 instructions. IF/IE/IME are cleared so a
 * test can control exactly when an interrupt becomes pending; the pipeline is
 * primed at 0x08000000 with `swi_word` followed by a no-op. */
static bool prepare_hle_wait_machine(gbl_machine *machine,
                                     uint8_t image[TEST_IMAGE_SIZE],
                                     uint32_t service_mask,
                                     uint32_t swi_word, bool ack_if,
                                     bool write_flag_word)
{
    uint32_t handler_words[16];
    size_t handler_count = 0u;
    size_t index;

    handler_words[handler_count++] = UINT32_C(0xE59C0000); /* LDR  r0, [r12] */
    handler_words[handler_count++] = UINT32_C(0xE2800001); /* ADD  r0, r0, #1 */
    handler_words[handler_count++] = UINT32_C(0xE58C0000); /* STR  r0, [r12] */
    if (write_flag_word) {
        handler_words[handler_count++] = UINT32_C(0xE3A01403); /* MOV r1,#0x03000000 */
        handler_words[handler_count++] = UINT32_C(0xE2811C7F); /* ADD r1,#0x7F00 */
        handler_words[handler_count++] = UINT32_C(0xE28110F8); /* ADD r1,#0xF8 */
    }
    if (write_flag_word || ack_if) {
        handler_words[handler_count++] = UINT32_C(0xE3A02001); /* MOV r2, #1 */
    }
    if (write_flag_word) {
        handler_words[handler_count++] = UINT32_C(0xE1C120B0); /* STRH r2,[r1] */
    }
    if (ack_if) {
        handler_words[handler_count++] = UINT32_C(0xE3A03301); /* MOV r3,#0x04000000 */
        handler_words[handler_count++] = UINT32_C(0xE2833C02); /* ADD r3,#0x200 */
        handler_words[handler_count++] = UINT32_C(0xE2833002); /* ADD r3,#0x02 */
        handler_words[handler_count++] = UINT32_C(0xE1C320B0); /* STRH r2,[r3] */
    }
    handler_words[handler_count++] = UINT32_C(0xE12FFF1E); /* BX   LR */

    make_empty_image(image);
    write_word(image, 0x00u, swi_word);
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    if (!machine_load(machine, image)) {
        return false;
    }
    if (gbl_machine_apply_hle_boot_state(machine) != GBL_TIME_STATUS_OK ||
        gbl_machine_set_hle_services(machine, service_mask) !=
            GBL_TIME_STATUS_OK) {
        return false;
    }
    for (index = 0u; index < handler_count; ++index) {
        write_word(machine->ewram, index * 4u, handler_words[index]);
    }
    write_word(machine->iwram, 0x7FFCu, UINT32_C(0x02000000));
    machine->cpu.execution_address = UINT32_C(0x08000000);
    machine->cpu.cpsr = TEST_CPSR_SYSTEM;
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000000), swi_word, 4u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000004), UINT32_C(0xE1A00000), 4u, true
    };
    machine->cpu.next_fetch_sequential = true;
    machine->cpu.usr_r8_14[4] = UINT32_C(0x02000100); /* r12: counter address */
    machine->interrupt_flags = 0u;
    machine->interrupt_enable = 0u;
    machine->interrupt_master_enable = 0u;
    return true;
}

static void test_hle_halt_round_trip(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_run_result resumed = { 0 };
    bool prepared = prepare_hle_wait_machine(
        &machine, image, GBL_HLE_SERVICE_HALT, UINT32_C(0xEF020000), true,
        true);

    test_case(prepared,
              "HLE halt fixture loads, applies the boot state, and installs the handler");
    if (!prepared) {
        return;
    }
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  machine.power_state == GBL_MACHINE_POWER_HALTED &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == 1u &&
                  machine.cpu.execution_address == UINT32_C(0x08000004) &&
                  !machine.cpu.stopped,
              "Halt enters HALTED when no interrupt is pending and retires exactly one instruction");
    machine.interrupt_flags = UINT16_C(0x0008);
    machine.interrupt_enable = UINT16_C(0x0008);
    machine.cpu.cpsr = TEST_CPSR_SYSTEM | UINT32_C(0x00000080);
    test_case(run_units(&machine, UINT64_C(64), 2u, &resumed) &&
                  machine.power_state == GBL_MACHINE_POWER_RUNNING &&
                  resumed.power_cause == GBL_CPU_POWER_CAUSE_WAKE_PENDING &&
                  machine.interrupt_flags == UINT16_C(0x0008),
              "a pending (IE & IF) wakes HALTED with IME=0 and CPSR.I=1, leaving IF unchanged");
    gbl_machine_dispose(&machine);
}

static void test_hle_halt_immediate_pending(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool prepared = prepare_hle_wait_machine(
        &machine, image, GBL_HLE_SERVICE_HALT, UINT32_C(0xEF020000), true,
        true);

    test_case(prepared,
              "HLE halt immediate-pending fixture loads and installs the handler");
    if (!prepared) {
        return;
    }
    machine.interrupt_flags = UINT16_C(0x0008);
    machine.interrupt_enable = UINT16_C(0x0008);
    machine.interrupt_master_enable = 0u;
    machine.cpu.cpsr = TEST_CPSR_SYSTEM | UINT32_C(0x00000080);
    test_case(run_units(&machine, UINT64_C(64), 2u, &result) &&
                  machine.power_state == GBL_MACHINE_POWER_RUNNING &&
                  result.wait_cycles == 0u &&
                  machine.interrupt_flags == UINT16_C(0x0008) &&
                  !machine.cpu.stopped,
              "Halt returns immediately when an interrupt is already pending and leaves IF unchanged");
    gbl_machine_dispose(&machine);
}

static void test_hle_halt_mask_zero_control(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result;
    bool loaded;
    bool exact;

    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xEF020000));
    write_word(image, 0x04u, UINT32_C(0xE3A0002A));
    loaded = machine_load(&machine, image);
    test_case(loaded, "mask-zero halt control image loads");
    if (!loaded) {
        return;
    }
    machine.cpu.cpsr = UINT32_C(0xA000001F);
    exact = gbl_machine_set_hle_services(&machine, 0u) == GBL_TIME_STATUS_OK &&
            run_units(&machine, UINT64_C(15), 0u, &result);
    test_case(exact && result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.cycles == UINT64_C(15) &&
                  result.instructions == UINT64_C(1) &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_SWI_NO_BIOS,
              "SWI 0x02 with mask 0 takes the no-BIOS SVC stop at 15 cycles / one instruction");
    test_case(machine.cpu.cpsr == UINT32_C(0xA0000093) &&
                  machine.cpu.last_exception.kind == GBL_EXCEPTION_SWI,
              "SWI 0x02 with mask 0 enters SVC and records the SWI exception");
    gbl_machine_dispose(&machine);
}

/* Build the owned HALTCNT fixture: a STRB r1,[r0] at 0x08000000 followed by a
 * NOP at 0x08000004, with r0 set to the register address and r1 to the written
 * byte. The image is loaded before the CPU is primed so the store has a real
 * backing instruction. */
static bool hle_prepare_haltcnt_store(gbl_machine *machine,
                                      uint8_t image[TEST_IMAGE_SIZE],
                                      uint32_t service_mask, uint8_t value)
{
    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xE5C01000)); /* STRB r1, [r0] */
    write_word(image, 0x04u, UINT32_C(0xE1A00000)); /* NOP */
    if (!machine_load(machine, image)) {
        return false;
    }
    if (gbl_machine_set_hle_services(machine, service_mask) !=
        GBL_TIME_STATUS_OK) {
        return false;
    }
    prepare_arm_instruction(machine, UINT32_C(0xE5C01000), TEST_CPSR_SYSTEM);
    machine->cpu.r0_7[0] = GBL_HLE_HALTCNT_ADDRESS;
    machine->cpu.r0_7[1] = value;
    return true;
}

static void test_hle_haltcnt_halt_wakes_on_pending(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_run_result resumed = { 0 };
    bool prepared = hle_prepare_haltcnt_store(
        &machine, image, GBL_HLE_SERVICE_HALTCNT, UINT8_C(0x00));

    test_case(prepared,
              "HALTCNT halt fixture loads and installs the store");
    if (!prepared) {
        return;
    }
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  machine.power_state == GBL_MACHINE_POWER_HALTED &&
                  result.termination == GBL_RUN_PROGRESS &&
                  result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  result.instructions == 1u &&
                  !machine.cpu.stopped,
              "a HALTCNT 0x00 byte write enters HALTED and retires the store");
    machine.interrupt_flags = UINT16_C(0x0008);
    machine.interrupt_enable = UINT16_C(0x0008);
    machine.interrupt_master_enable = 0u;
    machine.cpu.cpsr = TEST_CPSR_SYSTEM | UINT32_C(0x00000080);
    test_case(run_units(&machine, UINT64_C(64), 1u, &resumed) &&
                  machine.power_state == GBL_MACHINE_POWER_RUNNING &&
                  resumed.power_cause == GBL_CPU_POWER_CAUSE_WAKE_PENDING &&
                  resumed.wake_source_mask == UINT16_C(0x0008) &&
                  resumed.wait_cycles == 0u,
              "a pending (IE & IF) wakes HALTCNT with IME=0 and CPSR.I=1 and zero wait cycles");
    gbl_machine_dispose(&machine);
}

static void test_hle_haltcnt_stop_records_named_stop(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_stop_record record = { 0 };
    bool prepared = hle_prepare_haltcnt_store(
        &machine, image, GBL_HLE_SERVICE_HALTCNT, UINT8_C(0x80));

    test_case(prepared,
              "HALTCNT stop fixture loads and installs the store");
    if (!prepared) {
        return;
    }
    /* The run loop checks the STOPPED power state at the top of the next
     * iteration, so the store and the named stop are observed in one run:
     * the store retires and the following step records the stop. */
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  machine.power_state == GBL_MACHINE_POWER_STOPPED &&
                  result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.power_cause == GBL_CPU_POWER_CAUSE_STOP_REQUESTED &&
                  result.instructions == 1u &&
                  machine.cpu.stopped &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_STOP_REQUESTED,
              "a HALTCNT 0x80 byte write retires the store and the next step records stop-requested");
    gbl_stop_capture(&record, &machine, true, "guest-stop",
                     GBL_TIME_STATUS_OK);
    test_case(record.present &&
                  strcmp(record.kind, "stop-requested") == 0 &&
                  strcmp(record.subreason, "none") == 0 &&
                  record.cpsr_mode == UINT8_C(0x1F) &&
                  record.pc == UINT32_C(0x08000004) &&
                  record.opcode_valid &&
                  record.opcode == UINT32_C(0xE1A00000) &&
                  record.width == 4u,
              "the shared stop record names stop-requested at the next instruction");
    gbl_machine_dispose(&machine);
}

static void test_hle_haltcnt_mask_zero_control(void)
{
    static const uint8_t values[] = { UINT8_C(0x00), UINT8_C(0x80) };
    size_t index;

    for (index = 0u; index < sizeof(values) / sizeof(values[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        bool prepared = hle_prepare_haltcnt_store(
            &machine, image, 0u, values[index]);

        test_case(prepared &&
                      run_units(&machine, UINT64_C(64), 2u, &result) &&
                      machine.power_state == GBL_MACHINE_POWER_RUNNING &&
                      !machine.cpu.stopped &&
                      result.instructions == 2u,
                  "a mask-0 HALTCNT write is inert and two instructions retire");
        gbl_machine_dispose(&machine);
    }
}

static void test_hle_haltcnt_bit_isolation(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_stop_record record = { 0 };
    bool prepared = hle_prepare_haltcnt_store(
        &machine, image, GBL_HLE_SERVICE_HALT, UINT8_C(0x00));

    test_case(prepared && run_units(&machine, UINT64_C(64), 1u, &result) &&
                  machine.power_state == GBL_MACHINE_POWER_RUNNING &&
                  result.instructions == 1u,
              "the Halt SWI bit alone does not honor the HALTCNT register write");
    gbl_machine_dispose(&machine);

    machine = (gbl_machine){ 0 };
    prepared = hle_prepare_haltcnt_store(
        &machine, image, GBL_HLE_SERVICE_HALTCNT, UINT8_C(0x00));
    test_case(prepared && run_units(&machine, UINT64_C(64), 1u, &result) &&
                  machine.power_state == GBL_MACHINE_POWER_HALTED,
              "the haltcnt bit alone honors the HALTCNT register write");
    gbl_machine_dispose(&machine);

    machine = (gbl_machine){ 0 };
    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xEF020000)); /* Halt SWI */
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    prepared = machine_load(&machine, image) &&
               gbl_machine_set_hle_services(
                   &machine, GBL_HLE_SERVICE_HALTCNT) == GBL_TIME_STATUS_OK;
    if (prepared) {
        prepare_arm_instruction(&machine, UINT32_C(0xEF020000),
                                TEST_CPSR_SYSTEM);
    }
    test_case(prepared && run_units(&machine, UINT64_C(64), 1u, &result) &&
                  result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  machine.cpu.stopped &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_UNSUPPORTED_HLE_SWI,
              "the haltcnt bit alone does not dispatch the Halt SWI");
    if (prepared) {
        gbl_stop_capture(&record, &machine, true, "guest-stop",
                         GBL_TIME_STATUS_OK);
    }
    test_case(prepared && record.present &&
                  strcmp(record.kind, "unsupported-hle-swi") == 0,
              "the Halt SWI without its bit is named unsupported-hle-swi");
    gbl_machine_dispose(&machine);
}

static void test_hle_haltcnt_trace_outcome(void)
{
    static const struct {
        uint32_t service_mask;
        gbl_bus_outcome outcome;
        const char *description;
    } cases[] = {
        { GBL_HLE_SERVICE_HALTCNT, GBL_BUS_OUTCOME_IO_POWER_SUBSET,
          "an honored HALTCNT store traces IO_POWER_SUBSET" },
        { 0u, GBL_BUS_OUTCOME_IO_UNIMPLEMENTED,
          "a mask-0 HALTCNT store traces IO_UNIMPLEMENTED" }
    };
    size_t index;

    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        gbl_trace_record records[8] = { { 0 } };
        gbl_trace_buffer trace = { records, 8u, 0u, UINT64_C(17) };
        bool prepared = hle_prepare_haltcnt_store(
            &machine, image, cases[index].service_mask, UINT8_C(0x00));
        bool found = false;
        size_t record_index;

        if (prepared &&
            run_traced_units(&machine, UINT64_C(64), 1u, GBL_TRACE_BUS,
                             &trace, &result)) {
            for (record_index = 0u; record_index < trace.count;
                 ++record_index) {
                const gbl_trace_record *record = &records[record_index];

                if (record->category == GBL_TRACE_BUS &&
                    record->address == GBL_HLE_HALTCNT_ADDRESS) {
                    found = record->width == 1u &&
                            record->bus_outcome == cases[index].outcome;
                }
            }
        }
        test_case(prepared && found, cases[index].description);
        gbl_machine_dispose(&machine);
    }
}

static void test_hle_intrwait_discards_and_waits(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_run_result resumed = { 0 };
    bool prepared = prepare_hle_wait_machine(
        &machine, image,
        GBL_HLE_SERVICE_INTRWAIT | GBL_HLE_SERVICE_VBLANKINTRWAIT |
            GBL_HLE_SERVICE_IRQ,
        UINT32_C(0xEF040000), true, true);

    test_case(prepared,
              "HLE IntrWait fixture loads, applies the boot state, and installs the handler");
    if (!prepared) {
        return;
    }
    write_halfword(machine.iwram, 0x7FF8u, UINT16_C(0x0003));
    machine.iwram[0x7FFAu] = UINT8_C(0xAB);
    machine.iwram[0x7FFBu] = UINT8_C(0xCD);
    machine.cpu.r0_7[0] = 1u;
    machine.cpu.r0_7[1] = 1u;
    machine.interrupt_master_enable = 0u;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  machine.cpu.intrwait_active &&
                  machine.power_state == GBL_MACHINE_POWER_HALTED &&
                  machine.interrupt_master_enable == 1u &&
                  (machine.cpu.cpsr & UINT32_C(0x00000080)) == 0u &&
                  machine.interrupt_enable == 0u &&
                  (read_test_word(machine.iwram, 0x7FF8u) &
                   UINT32_C(0xFFFF)) == UINT32_C(0x0002) &&
                  machine.iwram[0x7FFAu] == UINT8_C(0xAB) &&
                  machine.iwram[0x7FFBu] == UINT8_C(0xCD),
              "IntrWait clears flag_word & r1 before waiting, preserves CPSR.I and IE, and forces IME=1 through the data slot");
    machine.interrupt_flags = UINT16_C(0x0001);
    machine.interrupt_enable = UINT16_C(0x0001);
    test_case(run_units(&machine, UINT64_C(256), 16u, &resumed) &&
                  read_test_word(machine.ewram, 0x100u) == 1u &&
                  (read_test_word(machine.iwram, 0x7FF8u) &
                   UINT32_C(0xFFFF)) == 0u &&
                  !machine.cpu.intrwait_active &&
                  (machine.cpu.cpsr & UINT32_C(0x00000080)) == 0u &&
                  machine.interrupt_enable == UINT16_C(0x0001) &&
                  !machine.cpu.stopped &&
                  machine.iwram[0x7FFAu] == UINT8_C(0xAB) &&
                  machine.iwram[0x7FFBu] == UINT8_C(0xCD),
              "the handler runs during the wait and the flag-word completion clears the matched bit without touching the upper halfword");
    gbl_machine_dispose(&machine);
}

static void test_hle_intrwait_immediate_r0_zero(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool prepared = prepare_hle_wait_machine(
        &machine, image, GBL_HLE_SERVICE_INTRWAIT, UINT32_C(0xEF040000),
        true, true);

    test_case(prepared,
              "HLE IntrWait immediate fixture loads and installs the handler");
    if (!prepared) {
        return;
    }
    write_halfword(machine.iwram, 0x7FF8u, UINT16_C(0x0001));
    machine.cpu.r0_7[0] = 0u;
    machine.cpu.r0_7[1] = 1u;
    test_case(run_units(&machine, UINT64_C(64), 2u, &result) &&
                  (read_test_word(machine.iwram, 0x7FF8u) &
                   UINT32_C(0xFFFF)) == 0u &&
                  !machine.cpu.intrwait_active &&
                  machine.power_state == GBL_MACHINE_POWER_RUNNING &&
                  result.wait_cycles == 0u,
              "r0=0 with an already-matched flag clears the matched bits and returns without entering HALTED or charging wait cycles");
    gbl_machine_dispose(&machine);
}

static void test_hle_vblankintrwait_is_intrwait_1_1(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_run_result resumed = { 0 };
    bool prepared = prepare_hle_wait_machine(
        &machine, image,
        GBL_HLE_SERVICE_VBLANKINTRWAIT | GBL_HLE_SERVICE_IRQ,
        UINT32_C(0xEF050000), true, true);

    test_case(prepared,
              "HLE VBlankIntrWait fixture loads and installs the handler");
    if (!prepared) {
        return;
    }
    write_halfword(machine.iwram, 0x7FF8u, UINT16_C(0x0003));
    machine.iwram[0x7FFAu] = UINT8_C(0xAB);
    machine.iwram[0x7FFBu] = UINT8_C(0xCD);
    machine.cpu.r0_7[0] = 0u;
    machine.cpu.r0_7[1] = 0u;
    machine.interrupt_master_enable = 0u;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  machine.cpu.intrwait_active &&
                  machine.cpu.intrwait_flags == 1u &&
                  machine.power_state == GBL_MACHINE_POWER_HALTED &&
                  machine.interrupt_master_enable == 1u &&
                  (read_test_word(machine.iwram, 0x7FF8u) &
                   UINT32_C(0xFFFF)) == UINT32_C(0x0002) &&
                  machine.iwram[0x7FFAu] == UINT8_C(0xAB) &&
                  machine.iwram[0x7FFBu] == UINT8_C(0xCD),
              "VBlankIntrWait ignores r0/r1, clears the VBlank bit, and waits");
    machine.interrupt_flags = UINT16_C(0x0001);
    machine.interrupt_enable = UINT16_C(0x0001);
    test_case(run_units(&machine, UINT64_C(256), 16u, &resumed) &&
                  read_test_word(machine.ewram, 0x100u) == 1u &&
                  (read_test_word(machine.iwram, 0x7FF8u) &
                   UINT32_C(0xFFFF)) == 0u &&
                  !machine.cpu.intrwait_active &&
                  machine.iwram[0x7FFAu] == UINT8_C(0xAB) &&
                  machine.iwram[0x7FFBu] == UINT8_C(0xCD),
              "VBlankIntrWait completes on the handler's flag-word write and preserves the upper halfword");
    gbl_machine_dispose(&machine);
}

static void test_hle_intrwait_cpsr_i_times_out(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool prepared = prepare_hle_wait_machine(
        &machine, image, GBL_HLE_SERVICE_INTRWAIT, UINT32_C(0xEF040000),
        true, true);

    test_case(prepared,
              "HLE IntrWait CPSR.I fixture loads and installs the handler");
    if (!prepared) {
        return;
    }
    machine.cpu.r0_7[0] = 1u;
    machine.cpu.r0_7[1] = 1u;
    machine.cpu.cpsr = TEST_CPSR_SYSTEM | UINT32_C(0x00000080);
    machine.interrupt_master_enable = 0u;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  machine.cpu.intrwait_active &&
                  machine.power_state == GBL_MACHINE_POWER_HALTED,
              "IntrWait enters the wait with CPSR.I set");
    machine.interrupt_flags = UINT16_C(0x0001);
    machine.interrupt_enable = UINT16_C(0x0001);
    test_case(run_units(&machine, UINT64_C(256), 0u, &result) &&
                  result.termination == GBL_RUN_TIMEOUT &&
                  result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
                  result.power_cause == GBL_CPU_POWER_CAUSE_WAIT_TIMEOUT,
              "a CPSR.I=1 wait cannot take the IRQ and ends in the bounded CYCLE_BUDGET/WAIT_TIMEOUT stop");
    gbl_machine_dispose(&machine);
}

static void test_hle_intrwait_ack_without_flag_times_out(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool prepared = prepare_hle_wait_machine(
        &machine, image, GBL_HLE_SERVICE_INTRWAIT | GBL_HLE_SERVICE_IRQ,
        UINT32_C(0xEF040000), true, false);

    test_case(prepared,
              "HLE IntrWait ack-only fixture loads and installs the handler");
    if (!prepared) {
        return;
    }
    machine.cpu.r0_7[0] = 1u;
    machine.cpu.r0_7[1] = 1u;
    machine.interrupt_master_enable = 0u;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  machine.cpu.intrwait_active &&
                  machine.power_state == GBL_MACHINE_POWER_HALTED,
              "IntrWait enters the wait before the ack-only handler runs");
    machine.interrupt_flags = UINT16_C(0x0001);
    machine.interrupt_enable = UINT16_C(0x0001);
    test_case(run_units(&machine, UINT64_C(256), 0u, &result) &&
                  read_test_word(machine.ewram, 0x100u) == 1u &&
                  result.termination == GBL_RUN_TIMEOUT &&
                  result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
                  result.power_cause == GBL_CPU_POWER_CAUSE_WAIT_TIMEOUT,
              "a handler that acks IF without writing the flag word still times out, so completion is the flag word not IF");
    gbl_machine_dispose(&machine);
}

static void test_hle_intrwait_no_progress_times_out(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool prepared = prepare_hle_wait_machine(
        &machine, image, GBL_HLE_SERVICE_INTRWAIT | GBL_HLE_SERVICE_IRQ,
        UINT32_C(0xEF040000), false, false);

    test_case(prepared,
              "HLE IntrWait no-progress fixture loads and installs the handler");
    if (!prepared) {
        return;
    }
    machine.cpu.r0_7[0] = 1u;
    machine.cpu.r0_7[1] = 1u;
    machine.interrupt_master_enable = 0u;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  machine.cpu.intrwait_active &&
                  machine.power_state == GBL_MACHINE_POWER_HALTED,
              "IntrWait enters the wait before the no-progress handler runs");
    machine.interrupt_flags = UINT16_C(0x0001);
    machine.interrupt_enable = UINT16_C(0x0001);
    test_case(run_units(&machine, UINT64_C(256), 0u, &result) &&
                  read_test_word(machine.ewram, 0x100u) == 1u &&
                  machine.interrupt_flags == UINT16_C(0x0001) &&
                  result.termination == GBL_RUN_TIMEOUT &&
                  result.reason == GBL_RUN_REASON_CYCLE_BUDGET &&
                  result.power_cause == GBL_CPU_POWER_CAUSE_WAIT_TIMEOUT,
              "an empty-pipeline wait that never acks IF charges time and ends in the bounded wait timeout instead of spinning");
    gbl_machine_dispose(&machine);
}

/* A bounded run of exactly 15 units stops on the unit limit right after the IRQ
 * epilogue commits: IRQ entry + 13 handler instructions + epilogue. The
 * completion must have run as part of the return commit, so the matched flag
 * bits and the wait state are already cleared at the run boundary rather than
 * waiting for the next gbl_cpu_run call. */
static void test_hle_intrwait_completion_at_unit_limit(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_run_result resumed = { 0 };
    bool prepared = prepare_hle_wait_machine(
        &machine, image,
        GBL_HLE_SERVICE_INTRWAIT | GBL_HLE_SERVICE_IRQ,
        UINT32_C(0xEF040000), true, true);

    test_case(prepared,
              "HLE IntrWait unit-limit fixture loads and installs the handler");
    if (!prepared) {
        return;
    }
    write_halfword(machine.iwram, 0x7FF8u, UINT16_C(0x0003));
    machine.iwram[0x7FFAu] = UINT8_C(0xAB);
    machine.iwram[0x7FFBu] = UINT8_C(0xCD);
    machine.cpu.r0_7[0] = 1u;
    machine.cpu.r0_7[1] = 1u;
    machine.interrupt_master_enable = 0u;
    test_case(run_units(&machine, UINT64_C(64), 1u, &result) &&
                  machine.cpu.intrwait_active &&
                  machine.power_state == GBL_MACHINE_POWER_HALTED,
              "IntrWait enters the wait before the bounded unit-limit run");
    machine.interrupt_flags = UINT16_C(0x0001);
    machine.interrupt_enable = UINT16_C(0x0001);
    test_case(run_units(&machine, UINT64_C(256), 15u, &resumed) &&
                  resumed.termination == GBL_RUN_PROGRESS &&
                  resumed.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                  read_test_word(machine.ewram, 0x100u) == 1u &&
                  (read_test_word(machine.iwram, 0x7FF8u) &
                   UINT32_C(0xFFFF)) == 0u &&
                  !machine.cpu.intrwait_active &&
                  machine.cpu.intrwait_flags == 0u &&
                  machine.power_state == GBL_MACHINE_POWER_RUNNING &&
                  machine.iwram[0x7FFAu] == UINT8_C(0xAB) &&
                  machine.iwram[0x7FFBu] == UINT8_C(0xCD),
              "a bounded run that stops on the unit limit right after the IRQ epilogue still clears the matched bits and the wait state");
    gbl_machine_dispose(&machine);
}

static void test_hle_wait_state_helpers(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine fresh = { 0 };
    gbl_machine machine = { 0 };
    gbl_machine modified = { 0 };
    bool loaded = false;
    bool detected = false;

    make_empty_image(image);
    loaded = machine_load(&fresh, image);
    test_case(loaded && gbl_test_cpu_is_direct_start(&fresh.cpu),
              "the direct-start helper requires zero intrwait wait fields");
    if (!loaded) {
        gbl_machine_dispose(&fresh);
        return;
    }
    machine = fresh;
    modified = fresh;
    modified.cpu.intrwait_active = true;
    modified.cpu.intrwait_flags = 1u;
    detected = !gbl_test_cpu_is_direct_start(&modified.cpu) &&
               !gbl_test_canonical_equal(&machine, &modified) &&
               gbl_test_canonical_digest(&machine) !=
                   gbl_test_canonical_digest(&modified);
    test_case(detected,
              "a wait-state change breaks direct-start, canonical equality, and the digest");
    gbl_machine_dispose(&fresh);
}

static bool run_hle_irq_mask_control(gbl_machine *machine, uint32_t mask)
{
    gbl_run_result result = { 0 };
    bool ready = prepare_irq_boundary_machine(machine, false);

    if (ready && mask != 0u) {
        ready = gbl_machine_set_hle_services(machine, mask) ==
                GBL_TIME_STATUS_OK;
    }
    if (ready) {
        machine->interrupt_flags = UINT16_C(0x0008);
        machine->interrupt_enable = UINT16_C(0x0008);
        machine->interrupt_master_enable = 1u;
        ready = run_units(machine, 8u, 0u, &result) &&
                result.termination == GBL_RUN_STOPPED &&
                result.reason == GBL_RUN_REASON_GUEST_STOP &&
                result.cycles == 1u &&
                result.instructions == 0u &&
                result.internal_cycles == 1u &&
                machine->cpu.last_exception.kind == GBL_EXCEPTION_IRQ &&
                machine->cpu.stop_reason == GBL_CPU_STOP_IRQ_NO_BIOS &&
                machine->cpu.irq_observation.sampled &&
                machine->cpu.irq_observation.accepted &&
                machine->cpu.irq_observation.entered;
    }
    return ready;
}

static void test_hle_irq_mask_zero_control(void)
{
    gbl_machine mask_zero = { 0 };
    gbl_machine mask_cpuset = { 0 };
    bool zero_ok = run_hle_irq_mask_control(&mask_zero, 0u);
    bool cpuset_ok = run_hle_irq_mask_control(&mask_cpuset,
                                              GBL_HLE_SERVICE_CPUSET);

    test_case(zero_ok,
              "mask 0 keeps the exact no-bios-irq stop for an accepted boundary IRQ");
    test_case(cpuset_ok,
              "a mask without the IRQ bit keeps the exact no-bios-irq stop");
    test_case(zero_ok && cpuset_ok &&
                  mask_zero.cpu.irq_observation.sample_cycle ==
                      mask_cpuset.cpu.irq_observation.sample_cycle &&
                  mask_zero.cpu.irq_observation.entry_cycle ==
                      mask_cpuset.cpu.irq_observation.entry_cycle &&
                  mask_zero.cpu.irq_observation.entry_internal_cycles ==
                      mask_cpuset.cpu.irq_observation.entry_internal_cycles &&
                  mask_zero.cpu.irq_observation.next_instruction_address ==
                      mask_cpuset.cpu.irq_observation
                          .next_instruction_address &&
                  mask_zero.cpu.irq_observation.following_instruction_address ==
                      mask_cpuset.cpu.irq_observation
                          .following_instruction_address &&
                  mask_zero.cpu.irq_r13_14[0] ==
                      mask_cpuset.cpu.irq_r13_14[0] &&
                  !mask_zero.cpu.irq_trampoline_active &&
                  !mask_cpuset.cpu.irq_trampoline_active,
              "mask 0 and IRQ-bit-clear controls match field for field");
    gbl_machine_dispose(&mask_zero);
    gbl_machine_dispose(&mask_cpuset);
}

/* The new active bit is part of the canonical CPU comparison and the
 * direct-start predicate, so a state-diff test cannot pass silently. */
static void test_hle_irq_state_helpers(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine fresh = { 0 };
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    bool loaded = false;
    bool prepared;

    make_empty_image(image);
    loaded = machine_load(&fresh, image);
    test_case(loaded && gbl_test_cpu_is_direct_start(&fresh.cpu),
              "the direct-start helper requires an inactive IRQ trampoline");
    gbl_machine_dispose(&fresh);

    prepared = prepare_hle_irq_machine(&machine, image) &&
               run_units(&machine, UINT64_C(64), 3u, &result);
    test_case(prepared && !machine.cpu.irq_trampoline_active,
              "the IRQ trampoline active flag is false after the round trip");
    gbl_machine_dispose(&machine);
}

/* Table-driven handler-pointer class matrix for HLE-16. Every refusal must stop
 * with its exact named reason at zero cycles with no frame, bank, or SPSR
 * effect; every accepted pointer must enter the trampoline and force ARM. */
static void test_hle_irq_pointer_classes(void)
{
    static const struct {
        uint32_t handler_word;
        gbl_cpu_stop_reason reason;
        const char *description;
    } cases[] = {
        { UINT32_C(0x00000000), GBL_CPU_STOP_HLE_IRQ_HANDLER_ZERO,
          "a zero handler word stops hle-irq-handler-zero before any effect" },
        { UINT32_C(0x00000010), GBL_CPU_STOP_HLE_IRQ_HANDLER_BIOS,
          "a BIOS handler word stops hle-irq-handler-bios before any effect" },
        { UINT32_C(0x04000000), GBL_CPU_STOP_HLE_IRQ_HANDLER_IO,
          "an I/O handler word stops hle-irq-handler-io before any effect" },
        { UINT32_C(0x02000002), GBL_CPU_STOP_HLE_IRQ_HANDLER_UNALIGNED,
          "a bit-1 handler word stops hle-irq-handler-unaligned before any effect" },
        { UINT32_C(0x05000000), GBL_CPU_STOP_HLE_IRQ_HANDLER_UNMAPPED,
          "an unmapped handler word stops hle-irq-handler-unmapped before any effect" },
        { UINT32_C(0x08000100), GBL_CPU_STOP_HLE_IRQ_HANDLER_UNMAPPED,
          "a ROM-tail handler word stops hle-irq-handler-unmapped before any effect" },
        { UINT32_C(0x02000001), GBL_CPU_STOP_NONE,
          "a bit-0 handler word is accepted and forced to ARM" },
        { UINT32_C(0x02000000), GBL_CPU_STOP_NONE,
          "an EWRAM handler word is accepted" },
        { UINT32_C(0x03000000), GBL_CPU_STOP_NONE,
          "an IWRAM handler word is accepted" }
    };
    const uint32_t frame_base = GBL_HLE_BOOT_SP_IRQ - UINT32_C(24);
    const size_t frame = (size_t)(frame_base - UINT32_C(0x03000000));
    uint8_t image[TEST_IMAGE_SIZE];
    size_t index;

    for (index = 0u; index < sizeof cases / sizeof cases[0]; ++index) {
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        uint32_t frame_before[6] = { 0 };
        uint32_t sp_before = 0;
        uint32_t spsr_before = 0;
        uint32_t lr_before = 0;
        bool prepared = prepare_hle_irq_machine(&machine, image);
        bool ran = false;
        bool okay = false;
        size_t word_index;

        if (prepared) {
            write_word(machine.iwram, 0x7FFCu, cases[index].handler_word);
            sp_before = machine.cpu.irq_r13_14[0];
            spsr_before = machine.cpu.spsr[1];
            lr_before = machine.cpu.irq_r13_14[1];
            for (word_index = 0u; word_index < 6u; ++word_index) {
                frame_before[word_index] =
                    read_test_word(machine.iwram,
                                   frame + (size_t)word_index * 4u);
            }
            ran = run_units(&machine, UINT64_C(64), 1u, &result);
        }
        if (cases[index].reason == GBL_CPU_STOP_NONE) {
            const uint32_t handler = cases[index].handler_word & ~UINT32_C(1);

            okay = prepared && ran &&
                   result.termination == GBL_RUN_PROGRESS &&
                   result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                   result.instructions == 0u && !machine.cpu.stopped &&
                   machine.cpu.irq_trampoline_active &&
                   machine.cpu.execution_address == handler;
        } else {
            bool frame_unchanged = true;

            for (word_index = 0u; word_index < 6u; ++word_index) {
                if (read_test_word(machine.iwram,
                                   frame + (size_t)word_index * 4u) !=
                    frame_before[word_index]) {
                    frame_unchanged = false;
                    break;
                }
            }
            okay = prepared && ran &&
                   result.termination == GBL_RUN_STOPPED &&
                   result.reason == GBL_RUN_REASON_GUEST_STOP &&
                   result.cycles == 0u && result.bus_cycles == 0u &&
                   result.internal_cycles == 0u &&
                   result.instructions == 0u && machine.cpu.stopped &&
                   machine.cpu.stop_reason == cases[index].reason &&
                   !machine.cpu.irq_trampoline_active &&
                   machine.cpu.irq_r13_14[0] == sp_before &&
                   machine.cpu.irq_r13_14[1] == lr_before &&
                   machine.cpu.spsr[1] == spsr_before && frame_unchanged;
        }
        test_case(okay, cases[index].description);
        gbl_machine_dispose(&machine);
    }
}

/* A second accepted boundary IRQ while the trampoline is active is refused
 * before the pointer read or the stack touch, leaving SPSR_irq, LR_irq, and the
 * saved frame intact. */
static void test_hle_irq_nested_refusal(void)
{
    const uint32_t frame_base = GBL_HLE_BOOT_SP_IRQ - UINT32_C(24);
    const size_t frame = (size_t)(frame_base - UINT32_C(0x03000000));
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    uint32_t frame_before[6] = { 0 };
    uint32_t sp_before = 0;
    uint32_t spsr_before = 0;
    uint32_t lr_before = 0;
    bool frame_unchanged = true;
    bool prepared = prepare_hle_irq_machine(&machine, image);
    bool ran = false;
    size_t word_index;

    test_case(prepared,
              "the nested refusal fixture prepares an accepted boundary IRQ");
    if (prepared) {
        machine.cpu.irq_trampoline_active = true;
        sp_before = machine.cpu.irq_r13_14[0];
        spsr_before = machine.cpu.spsr[1];
        lr_before = machine.cpu.irq_r13_14[1];
        for (word_index = 0u; word_index < 6u; ++word_index) {
            frame_before[word_index] =
                read_test_word(machine.iwram,
                               frame + (size_t)word_index * 4u);
        }
        ran = run_units(&machine, UINT64_C(64), 1u, &result);
        for (word_index = 0u; word_index < 6u; ++word_index) {
            if (read_test_word(machine.iwram,
                               frame + (size_t)word_index * 4u) !=
                frame_before[word_index]) {
                frame_unchanged = false;
            }
        }
    }
    test_case(prepared && ran && result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.cycles == 0u && result.instructions == 0u &&
                  machine.cpu.stopped &&
                  machine.cpu.stop_reason == GBL_CPU_STOP_HLE_IRQ_NESTED,
              "an active trampoline refuses a second entry with hle-irq-nested at zero cycles");
    test_case(prepared && machine.cpu.spsr[1] == spsr_before &&
                  machine.cpu.irq_r13_14[0] == sp_before &&
                  machine.cpu.irq_r13_14[1] == lr_before,
              "the nested refusal leaves SPSR_irq, SP_irq, and LR_irq untouched");
    test_case(prepared && frame_unchanged,
              "the nested refusal leaves the frame bytes untouched");
    gbl_machine_dispose(&machine);
}

/* The boot state supplies SP_irq; when it is absent the stack guard must stop
 * with hle-irq-stack-invalid before scheduling a frame write at 0xFFFFFFxx. */
static bool prepare_hle_irq_without_boot_state(gbl_machine *machine,
                                               uint8_t image[TEST_IMAGE_SIZE])
{
    make_empty_image(image);
    write_word(image, 0x00u, UINT32_C(0xE1A00000));
    write_word(image, 0x04u, UINT32_C(0xE1A00000));
    if (!machine_load(machine, image)) {
        return false;
    }
    if (gbl_machine_set_hle_services(machine, GBL_HLE_SERVICE_IRQ) !=
        GBL_TIME_STATUS_OK) {
        return false;
    }
    write_word(machine->ewram, 0x00u, UINT32_C(0xE12FFF1E));
    write_word(machine->iwram, 0x7FFCu, UINT32_C(0x02000000));
    machine->cpu.execution_address = UINT32_C(0x08000000);
    machine->cpu.cpsr = TEST_CPSR_SYSTEM;
    machine->cpu.pipeline[0] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000000), UINT32_C(0xE1A00000), 4u, true
    };
    machine->cpu.pipeline[1] = (gbl_cpu_pipeline_entry){
        UINT32_C(0x08000004), UINT32_C(0xE1A00000), 4u, true
    };
    machine->cpu.next_fetch_sequential = true;
    machine->interrupt_flags = UINT16_C(0x0008);
    machine->interrupt_enable = UINT16_C(0x0008);
    machine->interrupt_master_enable = 1u;
    return true;
}

static void test_hle_irq_stack_invalid(void)
{
    const uint64_t digest_seed = UINT64_C(14695981039346656037);
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    uint64_t iwram_before = 0;
    bool prepared = prepare_hle_irq_without_boot_state(&machine, image);
    bool ran = false;
    bool iwram_unchanged = false;

    test_case(prepared,
              "the stack-invalid fixture skips the boot state so SP_irq is zero");
    if (prepared) {
        iwram_before = gbl_test_digest_bytes(digest_seed, machine.iwram,
                                             GBL_IWRAM_SIZE);
        ran = run_units(&machine, UINT64_C(64), 1u, &result);
        iwram_unchanged =
            gbl_test_digest_bytes(digest_seed, machine.iwram,
                                  GBL_IWRAM_SIZE) == iwram_before;
    }
    test_case(prepared && ran && result.termination == GBL_RUN_STOPPED &&
                  result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  result.cycles == 0u && result.bus_cycles == 0u &&
                  result.instructions == 0u && machine.cpu.stopped &&
                  machine.cpu.stop_reason ==
                      GBL_CPU_STOP_HLE_IRQ_STACK_INVALID,
              "a zero SP_irq stops hle-irq-stack-invalid with zero cycles and no bus work");
    test_case(prepared && machine.cpu.irq_r13_14[0] == 0u &&
                  !machine.cpu.irq_trampoline_active,
              "the stack-invalid refusal leaves SP_irq zero and the trampoline inactive");
    test_case(prepared && iwram_unchanged,
              "the stack-invalid refusal writes no IWRAM bytes");
    gbl_machine_dispose(&machine);
}

/* CR-01: the entry stack guard must reject a frame whose physical IWRAM
 * offsets intersect the reserved tail [0x7FF4, 0x7FFF]. SP_irq 0x03007FFC and
 * 0x03008000 place the frame's last words over the flag word and handler
 * pointer; 0x03FFFFFC is the same physical span through the IWRAM mirror. The
 * positive control SP_irq 0x03007FF4 is the highest frame top that still ends
 * below the sentinel word. */
static void test_hle_irq_reserved_tail_guard(void)
{
    static const struct {
        uint32_t sp_irq;
        bool accepted;
        const char *description;
    } cases[] = {
        { UINT32_C(0x03007FFC), false,
          "SP_irq 0x03007FFC is refused before the frame overwrites the flag word" },
        { UINT32_C(0x03008000), false,
          "SP_irq 0x03008000 is refused before the frame overwrites the flag word and handler pointer" },
        { UINT32_C(0x03FFFFFC), false,
          "a mirrored SP_irq 0x03FFFFFC is refused by the physical IWRAM offset" },
        { UINT32_C(0x03007FF4), true,
          "SP_irq 0x03007FF4 is the highest accepted frame top below the sentinel" }
    };
    const size_t flag_offset =
        (size_t)(GBL_HLE_BOOT_FLAG_WORD_ADDRESS - UINT32_C(0x03000000));
    const size_t handler_offset =
        (size_t)(GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS - UINT32_C(0x03000000));
    const uint32_t flag_word = UINT32_C(0xDEADBEEF);
    const uint32_t handler_word = UINT32_C(0x02000000);
    uint8_t image[TEST_IMAGE_SIZE];
    size_t index;

    for (index = 0u; index < sizeof cases / sizeof cases[0]; ++index) {
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        bool prepared = prepare_hle_irq_machine(&machine, image);
        bool ran = false;

        if (prepared) {
            machine.cpu.irq_r13_14[0] = cases[index].sp_irq;
            write_word(machine.iwram, flag_offset, flag_word);
            write_word(machine.iwram, handler_offset, handler_word);
            ran = run_units(&machine, UINT64_C(64), 1u, &result);
        }
        if (cases[index].accepted) {
            test_case(prepared && ran &&
                          result.termination == GBL_RUN_PROGRESS &&
                          result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                          machine.cpu.irq_trampoline_active &&
                          read_test_word(machine.iwram, flag_offset) ==
                              flag_word &&
                          read_test_word(machine.iwram, handler_offset) ==
                              handler_word,
                      cases[index].description);
        } else {
            test_case(prepared && ran &&
                          result.termination == GBL_RUN_STOPPED &&
                          result.reason == GBL_RUN_REASON_GUEST_STOP &&
                          result.cycles == 0u && result.instructions == 0u &&
                          machine.cpu.stopped &&
                          machine.cpu.stop_reason ==
                              GBL_CPU_STOP_HLE_IRQ_STACK_INVALID &&
                          !machine.cpu.irq_trampoline_active &&
                          machine.cpu.irq_r13_14[0] == cases[index].sp_irq &&
                          read_test_word(machine.iwram, flag_offset) ==
                              flag_word &&
                          read_test_word(machine.iwram, handler_offset) ==
                              handler_word,
                      cases[index].description);
        }
        gbl_machine_dispose(&machine);
    }
}

/* WR-01: the sentinel epilogue validates the live SP_irq before reading the
 * frame. A handler that leaves SP unaligned or outside EWRAM/IWRAM stops with
 * the named IRQ stack reason instead of resuming with a corrupted stack. The
 * frame is read from the entry-recorded base, so the reserved words stay
 * intact even though the handler moved SP. */
static void test_hle_irq_epilogue_stack_guard(void)
{
    static const struct {
        uint32_t word0;
        uint32_t expected_sp_irq;
        const char *description;
    } cases[] = {
        { UINT32_C(0xE28DD002), UINT32_C(0x03007F8A),
          "an unaligned handler SP stops hle-irq-stack-invalid in the epilogue" },
        { UINT32_C(0xE3A0D301), UINT32_C(0x04000000),
          "an I/O-region handler SP stops hle-irq-stack-invalid in the epilogue" }
    };
    const uint32_t frame_base = GBL_HLE_BOOT_SP_IRQ - UINT32_C(24);
    const size_t frame = (size_t)(frame_base - UINT32_C(0x03000000));
    const size_t flag_offset =
        (size_t)(GBL_HLE_BOOT_FLAG_WORD_ADDRESS - UINT32_C(0x03000000));
    const size_t handler_offset =
        (size_t)(GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS - UINT32_C(0x03000000));
    const uint32_t flag_word = UINT32_C(0xDEADBEEF);
    uint8_t image[TEST_IMAGE_SIZE];
    size_t index;

    for (index = 0u; index < sizeof cases / sizeof cases[0]; ++index) {
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        uint32_t frame_before[6] = { 0 };
        bool frame_unchanged = true;
        bool prepared = prepare_hle_irq_machine(&machine, image);
        bool ran = false;
        size_t word_index;

        if (prepared) {
            gbl_run_result entry_result = { 0 };

            write_word(machine.ewram, 0x00u, cases[index].word0);
            write_word(machine.ewram, 0x04u, UINT32_C(0xE12FFF1E));
            write_word(machine.iwram, flag_offset, flag_word);
            /* Enter the trampoline first so the captured frame is the entry
             * frame, then run the handler and the epilogue refusal. */
            ran = run_units(&machine, UINT64_C(64), 1u, &entry_result) &&
                  machine.cpu.irq_trampoline_active;
            if (ran) {
                for (word_index = 0u; word_index < 6u; ++word_index) {
                    frame_before[word_index] =
                        read_test_word(machine.iwram,
                                       frame + (size_t)word_index * 4u);
                }
                ran = run_units(&machine, UINT64_C(64), 8u, &result);
            }
            for (word_index = 0u; word_index < 6u; ++word_index) {
                if (read_test_word(machine.iwram,
                                   frame + (size_t)word_index * 4u) !=
                    frame_before[word_index]) {
                    frame_unchanged = false;
                }
            }
        }
        test_case(prepared && ran &&
                      result.termination == GBL_RUN_STOPPED &&
                      result.reason == GBL_RUN_REASON_GUEST_STOP &&
                      machine.cpu.stopped &&
                      machine.cpu.stop_reason ==
                          GBL_CPU_STOP_HLE_IRQ_STACK_INVALID &&
                      machine.cpu.irq_trampoline_active &&
                      machine.cpu.irq_r13_14[0] ==
                          cases[index].expected_sp_irq &&
                      read_test_word(machine.iwram, flag_offset) ==
                          flag_word &&
                      read_test_word(machine.iwram, handler_offset) ==
                          UINT32_C(0x02000000) &&
                      frame_unchanged,
                  cases[index].description);
        gbl_machine_dispose(&machine);
    }
}

/* HLE-15/HLE-16 return contract. Every documented handler return form reaches
 * the sentinel (or sentinel - 4) and the epilogue restores the frame, banks, and
 * CPSR and resumes at the interrupted instruction. Each handler uses real ARM
 * encodings and keeps its own stack words below frame_base so the 24-byte entry
 * frame survives. */
static void test_hle_irq_return_forms(void)
{
    static const struct {
        uint32_t word0;
        uint32_t word1;
        uint64_t units;
        const char *description;
    } cases[] = {
        { UINT32_C(0xE12FFF1E), UINT32_C(0xE1A00000), 3u,
          "BX LR reaches the sentinel and resumes the interrupted instruction" },
        { UINT32_C(0xE25EF004), UINT32_C(0xE1A00000), 3u,
          "SUBS PC, LR, #4 reaches sentinel - 4 and resumes the interrupted instruction" },
        { UINT32_C(0xE52DE004), UINT32_C(0xE8BD8000), 4u,
          "POP {pc} reaches the sentinel and balances SP_irq" },
        { UINT32_C(0xE92D500F), UINT32_C(0xE8BD900F), 4u,
          "LDMFD sp!, {r0-r3,r12,pc} reaches the sentinel and balances SP_irq" },
        { UINT32_C(0xE8BD900F), UINT32_C(0xE1A00000), 3u,
          "a direct LDMFD sp!, {r0-r3,r12,pc} over the entry frame reaches the sentinel" },
        { UINT32_C(0xE8FD900F), UINT32_C(0xE1A00000), 3u,
          "a direct LDMFD sp!, {r0-r3,r12,pc}^ over the entry frame reaches the sentinel" }
    };
    const uint32_t frame_base = GBL_HLE_BOOT_SP_IRQ - UINT32_C(24);
    const size_t frame = (size_t)(frame_base - UINT32_C(0x03000000));
    uint8_t image[TEST_IMAGE_SIZE];
    size_t index;

    for (index = 0u; index < sizeof cases / sizeof cases[0]; ++index) {
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        bool prepared = prepare_hle_irq_machine(&machine, image);
        bool ran = false;
        bool frame_ok = true;
        size_t word_index;

        if (prepared) {
            write_word(machine.ewram, 0x00u, cases[index].word0);
            write_word(machine.ewram, 0x04u, cases[index].word1);
            ran = run_units(&machine, UINT64_C(64), cases[index].units,
                            &result);
        }
        for (word_index = 0u; word_index < 6u; ++word_index) {
            const uint32_t expected =
                word_index < 4u
                    ? UINT32_C(0x11111111) * (uint32_t)(word_index + 1u)
                    : word_index == 4u ? UINT32_C(0x55555555)
                                       : GBL_HLE_IRQ_RETURN_SENTINEL;

            if (read_test_word(machine.iwram,
                               frame + (size_t)word_index * 4u) != expected) {
                frame_ok = false;
            }
        }
        test_case(prepared && ran &&
                      result.termination == GBL_RUN_PROGRESS &&
                      result.reason == GBL_RUN_REASON_UNIT_LIMIT &&
                      !machine.cpu.stopped &&
                      machine.cpu.execution_address == UINT32_C(0x08000000) &&
                      !machine.cpu.irq_trampoline_active &&
                      machine.cpu.cpsr == TEST_CPSR_SYSTEM &&
                      machine.cpu.spsr[1] == TEST_CPSR_SYSTEM &&
                      machine.cpu.irq_r13_14[0] == GBL_HLE_BOOT_SP_IRQ &&
                      machine.cpu.irq_r13_14[1] == UINT32_C(0x08000004) &&
                      machine.cpu.r0_7[0] == UINT32_C(0x11111111) &&
                      machine.cpu.r0_7[1] == UINT32_C(0x22222222) &&
                      machine.cpu.r0_7[2] == UINT32_C(0x33333333) &&
                      machine.cpu.r0_7[3] == UINT32_C(0x44444444) &&
                      machine.cpu.usr_r8_14[4] == UINT32_C(0x55555555) &&
                      frame_ok,
                  cases[index].description);
        gbl_machine_dispose(&machine);
    }
}

/* HLE-15 negative control: a no-op handler round trip must leave IF, the flag
 * word, IME, IE, and the handler pointer untouched and must not touch the
 * interrupt-control registers. The before/after flag-word capture is the
 * no-write proof; a trace address at 0x03007FF8 cannot distinguish the BX LR
 * sentinel refill read from a write because a record carries no direction. */
static void test_hle_irq_must_not_effects(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_trace_record records[64] = { { 0 } };
    gbl_trace_buffer trace = { records, 64u, 0u, 0u };
    const uint32_t flag_word = UINT32_C(0xDEADBEEF);
    const size_t flag_offset =
        (size_t)(GBL_HLE_BOOT_FLAG_WORD_ADDRESS - UINT32_C(0x03000000));
    const size_t handler_offset =
        (size_t)(GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS - UINT32_C(0x03000000));
    uint32_t flag_before = 0u;
    uint32_t handler_before = 0u;
    uint16_t if_before = 0u;
    uint16_t ie_before = 0u;
    uint16_t ime_before = 0u;
    bool prepared = prepare_hle_irq_machine(&machine, image);
    bool ran = false;
    bool no_forbidden_bus = true;
    size_t record_index;

    if (prepared) {
        write_word(machine.iwram, flag_offset, flag_word);
        flag_before = read_test_word(machine.iwram, flag_offset);
        handler_before = read_test_word(machine.iwram, handler_offset);
        if_before = machine.interrupt_flags;
        ie_before = machine.interrupt_enable;
        ime_before = machine.interrupt_master_enable;
        ran = run_traced_units(&machine, UINT64_C(64), 3u,
                               (uint32_t)GBL_TRACE_CATEGORY_MASK, &trace,
                               &result);
        for (record_index = 0u; record_index < trace.count; ++record_index) {
            const uint32_t address = records[record_index].address;

            if (records[record_index].category == GBL_TRACE_BUS &&
                (address == UINT32_C(0x04000200) ||
                 address == UINT32_C(0x04000202) ||
                 address == UINT32_C(0x04000208))) {
                no_forbidden_bus = false;
            }
        }
    }
    test_case(prepared && ran,
              "the must-not fixture completes a traced no-op handler round trip");
    test_case(prepared &&
                  read_test_word(machine.iwram, flag_offset) == flag_before &&
                  read_test_word(machine.iwram, handler_offset) ==
                      handler_before &&
                  machine.interrupt_flags == if_before &&
                  machine.interrupt_enable == ie_before &&
                  machine.interrupt_master_enable == ime_before,
              "the trampoline leaves IF, the flag word, IME, IE, and the handler pointer unchanged");
    test_case(prepared && no_forbidden_bus,
              "no bus trace record addresses REG_IE, REG_IF, or REG_IME");
    test_case(prepared && !machine.cpu.stopped &&
                  !machine.cpu.irq_trampoline_active &&
                  machine.cpu.execution_address == UINT32_C(0x08000000),
              "the no-op round trip returns without servicing the interrupt");
    gbl_machine_dispose(&machine);
}

/* HLE-17 trace/instruction stability. Asynchronous entry and epilogue units
 * never retire an instruction or emit a GBL_TRACE_INSTRUCTION record, so the
 * instruction trace count equals result.instructions and the retired delta. The
 * sentinel is intercepted before decode, so it never appears as an instruction
 * record; the resumed instruction is an ordinary retired record. */
static void test_hle_irq_trace_count_stability(void)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine entry_machine = { 0 };
    gbl_machine round_machine = { 0 };
    gbl_run_result entry_result = { 0 };
    gbl_run_result round_result = { 0 };
    gbl_run_result resumed_result = { 0 };
    gbl_trace_record entry_records[32] = { { 0 } };
    gbl_trace_record round_records[64] = { { 0 } };
    gbl_trace_record resumed_records[16] = { { 0 } };
    gbl_trace_buffer entry_trace = { entry_records, 32u, 0u, 0u };
    gbl_trace_buffer round_trace = { round_records, 64u, 0u, 0u };
    gbl_trace_buffer resumed_trace = { resumed_records, 16u, 0u, 0u };
    const uint32_t sentinel = GBL_HLE_IRQ_RETURN_SENTINEL;
    uint64_t entry_retired_before = 0u;
    uint64_t round_retired_before = 0u;
    uint64_t resumed_retired_before = 0u;
    uint64_t entry_instruction_records = 0u;
    uint64_t round_instruction_records = 0u;
    uint64_t resumed_instruction_records = 0u;
    bool entry_prepared = prepare_hle_irq_machine(&entry_machine, image);
    bool entry_ran = false;
    bool round_prepared = false;
    bool round_ran = false;
    bool resumed_ran = false;
    bool sentinel_recorded = false;
    bool resumed_recorded = false;
    size_t index;

    if (entry_prepared) {
        entry_retired_before = entry_machine.cpu.retired_instructions;
        entry_ran = run_traced_units(&entry_machine, UINT64_C(64), 1u,
                                     GBL_TRACE_CATEGORY_MASK, &entry_trace,
                                     &entry_result);
        for (index = 0u; index < entry_trace.count; ++index) {
            if (entry_records[index].category == GBL_TRACE_INSTRUCTION) {
                entry_instruction_records++;
            }
        }
    }
    test_case(entry_prepared && entry_ran &&
                  entry_result.instructions == 0u &&
                  entry_machine.cpu.retired_instructions ==
                      entry_retired_before &&
                  entry_instruction_records == 0u,
              "an entry-only async unit retires no instruction and emits no instruction record");
    gbl_machine_dispose(&entry_machine);

    round_prepared = prepare_hle_irq_machine(&round_machine, image);
    if (round_prepared) {
        round_retired_before = round_machine.cpu.retired_instructions;
        round_ran = run_traced_units(&round_machine, UINT64_C(64), 3u,
                                     GBL_TRACE_CATEGORY_MASK, &round_trace,
                                     &round_result);
        for (index = 0u; index < round_trace.count; ++index) {
            if (round_records[index].category == GBL_TRACE_INSTRUCTION) {
                round_instruction_records++;
                if (round_records[index].instruction_address == sentinel ||
                    round_records[index].instruction_address ==
                        sentinel - UINT32_C(4)) {
                    sentinel_recorded = true;
                }
            }
        }
    }
    test_case(round_prepared && round_ran &&
                  round_result.instructions == 1u &&
                  round_instruction_records == round_result.instructions &&
                  round_machine.cpu.retired_instructions -
                          round_retired_before ==
                      round_result.instructions,
              "a full round trip instruction-record count equals the retired instruction count");
    test_case(round_prepared && round_ran && !sentinel_recorded,
              "the sentinel and sentinel - 4 never appear as instruction records");

    if (round_prepared) {
        /* Clear the pending source so the resume boundary does not re-enter the
         * trampoline; the interrupted instruction then retires normally. */
        round_machine.interrupt_flags = 0u;
        resumed_retired_before = round_machine.cpu.retired_instructions;
        resumed_ran = run_traced_units(&round_machine, UINT64_C(64), 2u,
                                       GBL_TRACE_CATEGORY_MASK,
                                       &resumed_trace, &resumed_result);
        for (index = 0u; index < resumed_trace.count; ++index) {
            if (resumed_records[index].category == GBL_TRACE_INSTRUCTION) {
                resumed_instruction_records++;
                if (resumed_records[index].instruction_address ==
                    UINT32_C(0x08000000)) {
                    resumed_recorded = true;
                }
            }
        }
    }
    test_case(round_prepared && resumed_ran &&
                  resumed_result.instructions == 1u &&
                  resumed_instruction_records ==
                      resumed_result.instructions &&
                  round_machine.cpu.retired_instructions -
                          resumed_retired_before ==
                      resumed_result.instructions &&
                  resumed_recorded,
              "the resumed interrupted instruction retires once and appears in the instruction trace");
    gbl_machine_dispose(&round_machine);
}

static bool run_hle_irq_mask_control_traced(gbl_machine *machine,
                                            uint32_t mask,
                                            gbl_trace_buffer *trace,
                                            gbl_run_result *result)
{
    bool ready = prepare_irq_boundary_machine(machine, false);

    if (ready && mask != 0u) {
        ready = gbl_machine_set_hle_services(machine, mask) ==
                GBL_TIME_STATUS_OK;
    }
    if (ready) {
        machine->interrupt_flags = UINT16_C(0x0008);
        machine->interrupt_enable = UINT16_C(0x0008);
        machine->interrupt_master_enable = 1u;
        ready = run_traced_units(machine, 8u, 0u, GBL_TRACE_CATEGORY_MASK,
                                 trace, result);
    }
    return ready;
}

/* HLE-14/HLE-17 mask gate: with the IRQ bit clear the existing no-bios-irq
 * stop must be byte-identical to mask 0, including every trace record. */
static void test_hle_irq_mask_irq_bit_clear_control(void)
{
    gbl_machine mask_zero = { 0 };
    gbl_machine mask_cpuset = { 0 };
    gbl_run_result zero_result = { 0 };
    gbl_run_result cpuset_result = { 0 };
    gbl_trace_record zero_records[16] = { { 0 } };
    gbl_trace_record cpuset_records[16] = { { 0 } };
    gbl_trace_buffer zero_trace = { zero_records, 16u, 0u, 0u };
    gbl_trace_buffer cpuset_trace = { cpuset_records, 16u, 0u, 0u };
    bool zero_ok = run_hle_irq_mask_control_traced(
        &mask_zero, 0u, &zero_trace, &zero_result);
    bool cpuset_ok = run_hle_irq_mask_control_traced(
        &mask_cpuset, GBL_HLE_SERVICE_CPUSET, &cpuset_trace, &cpuset_result);
    bool records_equal = zero_trace.count == cpuset_trace.count;
    size_t index;

    for (index = 0u; records_equal && index < zero_trace.count; ++index) {
        records_equal = arm_block_trace_record_equal(
            &zero_records[index], &cpuset_records[index]);
    }
    test_case(zero_ok && zero_result.termination == GBL_RUN_STOPPED &&
                  zero_result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  zero_result.cycles == 1u &&
                  zero_result.instructions == 0u &&
                  mask_zero.cpu.stop_reason == GBL_CPU_STOP_IRQ_NO_BIOS,
              "mask 0 keeps the no-bios-irq stop with a traced run");
    test_case(cpuset_ok && cpuset_result.termination == GBL_RUN_STOPPED &&
                  cpuset_result.reason == GBL_RUN_REASON_GUEST_STOP &&
                  cpuset_result.cycles == 1u &&
                  cpuset_result.instructions == 0u &&
                  mask_cpuset.cpu.stop_reason == GBL_CPU_STOP_IRQ_NO_BIOS,
              "the IRQ-bit-clear mask keeps the no-bios-irq stop with a traced run");
    test_case(zero_ok && cpuset_ok && records_equal &&
                  zero_result.cycles == cpuset_result.cycles &&
                  zero_result.instructions == cpuset_result.instructions &&
                  zero_result.bus_cycles == cpuset_result.bus_cycles &&
                  zero_result.internal_cycles ==
                      cpuset_result.internal_cycles &&
                  zero_result.termination == cpuset_result.termination &&
                  zero_result.reason == cpuset_result.reason &&
                  mask_zero.cpu.last_exception.kind ==
                      mask_cpuset.cpu.last_exception.kind &&
                  mask_zero.cpu.stop_reason == mask_cpuset.cpu.stop_reason &&
                  mask_zero.cpu.irq_observation.sample_cycle ==
                      mask_cpuset.cpu.irq_observation.sample_cycle &&
                  mask_zero.cpu.irq_observation.entry_cycle ==
                      mask_cpuset.cpu.irq_observation.entry_cycle &&
                  mask_zero.cpu.irq_observation.entry_internal_cycles ==
                      mask_cpuset.cpu.irq_observation
                          .entry_internal_cycles &&
                  mask_zero.cpu.irq_observation.next_instruction_address ==
                      mask_cpuset.cpu.irq_observation
                          .next_instruction_address &&
                  mask_zero.cpu.irq_observation.following_instruction_address ==
                      mask_cpuset.cpu.irq_observation
                          .following_instruction_address &&
                  mask_zero.cpu.irq_observation.interrupt_flags ==
                      mask_cpuset.cpu.irq_observation.interrupt_flags &&
                  mask_zero.cpu.irq_observation.interrupt_enable ==
                      mask_cpuset.cpu.irq_observation.interrupt_enable &&
                  mask_zero.cpu.irq_observation.eligible_sources ==
                      mask_cpuset.cpu.irq_observation.eligible_sources &&
                  mask_zero.cpu.irq_observation.interrupt_master_enable ==
                      mask_cpuset.cpu.irq_observation
                          .interrupt_master_enable &&
                  mask_zero.cpu.irq_observation.sampled ==
                      mask_cpuset.cpu.irq_observation.sampled &&
                  mask_zero.cpu.irq_observation.eligible ==
                      mask_cpuset.cpu.irq_observation.eligible &&
                  mask_zero.cpu.irq_observation.master_enabled ==
                      mask_cpuset.cpu.irq_observation.master_enabled &&
                  mask_zero.cpu.irq_observation.cpu_masked ==
                      mask_cpuset.cpu.irq_observation.cpu_masked &&
                  mask_zero.cpu.irq_observation.accepted ==
                      mask_cpuset.cpu.irq_observation.accepted &&
                  mask_zero.cpu.irq_observation.entered ==
                      mask_cpuset.cpu.irq_observation.entered,
              "mask 0 and IRQ-bit-clear runs are byte-identical no-bios-irq stops");
    gbl_machine_dispose(&mask_zero);
    gbl_machine_dispose(&mask_cpuset);
}

/* Build the fixed CpuSet determinism fixture. The optional mutation flips one
 * source byte so the printed destination digest must differ; the trace,
 * cycle, instruction, and mailbox fields stay identical. */
static uint64_t hle_determinism_digest(bool mutate)
{
    uint8_t image[TEST_IMAGE_SIZE];
    gbl_machine machine = { 0 };
    gbl_run_result result = { 0 };
    gbl_trace_record records[16] = { { 0 } };
    gbl_trace_buffer trace = { records, 16u, 0u, 0u };
    gbl_mailbox_result mailbox = { GBL_MAILBOX_ABSENT, 0u };
    uint64_t digest = UINT64_C(14695981039346656037);
    uint64_t trace_digest = UINT64_C(14695981039346656037);
    bool prepared;
    bool ran = false;
    size_t index;

    prepared = hle_prepare_arm_cpuset(
        &machine, image, UINT32_C(0x02000010), UINT32_C(0x03000020),
        UINT32_C(4), TEST_CPSR_SYSTEM);
    if (prepared) {
        for (index = 0u; index < 8u; ++index) {
            machine.ewram[0x10u + index] = (uint8_t)(0x40u + index);
        }
        if (mutate) {
            machine.ewram[0x13u] ^= UINT8_C(0xFF);
        }
        ran = run_traced_units(&machine, UINT64_C(64), 1u,
                               GBL_TRACE_CATEGORY_MASK, &trace, &result);
        mailbox = gbl_mailbox_read(&machine);
    }
    digest = gbl_test_digest_u64(digest, ran ? 1u : 0u);
    for (index = 0u; index < trace.count; ++index) {
        const gbl_trace_record *record = &records[index];

        trace_digest =
            gbl_test_digest_u64(trace_digest, (uint64_t)record->category);
        trace_digest = gbl_test_digest_u64(trace_digest, record->guest_cycle);
        trace_digest =
            gbl_test_digest_u64(trace_digest, record->instruction_address);
        trace_digest = gbl_test_digest_u64(trace_digest, record->opcode);
        trace_digest = gbl_test_digest_u64(trace_digest, record->address);
        trace_digest = gbl_test_digest_u64(trace_digest, record->value);
        trace_digest = gbl_test_digest_u64(trace_digest, (uint64_t)record->width);
        trace_digest = gbl_test_digest_u64(
            trace_digest, (uint64_t)record->access_class);
        trace_digest = gbl_test_digest_u64(
            trace_digest, (uint64_t)record->bus_outcome);
    }
    digest = gbl_test_digest_u64(digest, trace_digest);
    digest = gbl_test_digest_u64(digest, result.cycles);
    digest = gbl_test_digest_u64(digest, result.instructions);
    digest = gbl_test_digest_u64(digest, (uint64_t)mailbox.status);
    digest = gbl_test_digest_u64(digest, mailbox.case_id);
    digest = gbl_test_digest_bytes(digest, &machine.iwram[0x20], 8u);
    printf("{\"type\":\"hle-determinism\",\"digest\":%llu,"
           "\"trace_digest\":%llu,\"trace_records\":%llu,"
           "\"cycles\":%llu,\"instructions\":%llu,\"mailbox_status\":%u,"
           "\"mailbox_case_id\":%u}\n",
           (unsigned long long)digest, (unsigned long long)trace_digest,
           (unsigned long long)trace.count,
           (unsigned long long)result.cycles,
           (unsigned long long)result.instructions,
           (unsigned int)mailbox.status, mailbox.case_id);
    test_case(ran && trace.count != 0u, "HLE determinism fixture runs");
    gbl_machine_dispose(&machine);
    return digest;
}

static void test_hle_determinism(void)
{
    (void)hle_determinism_digest(false);
}

static void test_hle_determinism_mutated(void)
{
    (void)hle_determinism_digest(true);
}

typedef void (*cpu_test_function)(void);

typedef struct cpu_test_group {
    const char *selector;
    unsigned int assertion_count;
    size_t function_count;
    const cpu_test_function *functions;
} cpu_test_group;

#define CPU_TEST_ARRAY_COUNT(functions) \
    (sizeof(functions) / sizeof((functions)[0]))
#define CPU_TEST_GROUP(selector_name, assertions, function_list) \
    { selector_name, assertions, CPU_TEST_ARRAY_COUNT(function_list), function_list }

static const cpu_test_function arm_subword_functions[] = {
    test_arm_subword_address_matrix,
    test_arm_subword_pc_and_alias_rules,
    test_arm_subword_architectural_refusals
};
static const cpu_test_function arm_subword_alignment_functions[] = {
    test_arm_subword_actual_bus_outcomes,
    test_arm_subword_byte_lanes,
    test_arm_subword_odd_stores,
    test_arm_subword_address_wrap,
    test_arm_subword_preflight_boundaries
};
static const cpu_test_function arm_block_functions[] = {
    test_arm_block_stmia_then_ldmia_stream,
    test_arm_block_all_modes,
    test_arm_block_pc_store_source
};
static const cpu_test_function arm_block_bounds_functions[] = {
    test_arm_block_maximum_pc_trace_fit,
    test_arm_block_exact_preflight_refusals,
    test_arm_block_store_refusal_is_atomic,
    test_arm_block_alignment_policy,
    test_arm_block_address_wraps_modulo32
};
static const cpu_test_function arm_block_banks_functions[] = {
    test_arm_block_user_bank_transfers,
    test_arm_block_user_bank_banked_base,
    test_arm_block_spsr_return_modes,
    test_arm_block_spsr_return_trace_capacity,
    test_arm_block_user_bank_invalid_forms,
    test_arm_block_thumb_wrap_return
};
static const cpu_test_function arm_block_edges_functions[] = {
    test_arm_block_empty_list_mode_matrix,
    test_arm_block_base_alias_matrix,
    test_arm_block_empty_list_s_mode_forms,
    test_arm_block_edge_atomic_refusals,
    test_arm_block_full_wrap_capacity
};
static const cpu_test_function lifecycle_functions[] = { test_lifecycle };
static const cpu_test_function arm_alu_functions[] = {
    test_arm_adc_carry_in,
    test_arm_alu_vectors,
    test_arm_alu_without_s_preserves_flags
};
static const cpu_test_function multiply_unsigned_functions[] = {
    test_multiply_unsigned
};
static const cpu_test_function multiply_signed_timing_functions[] = {
    test_multiply_signed_vectors,
    test_multiply_operand_restrictions,
    test_multiply_timing_table,
    test_multiply_preflight_boundaries
};
static const cpu_test_function arm_shifts_conditions_functions[] = {
    test_arm_register_shifted_pc_operand_uses_plus_twelve,
    test_arm_operand2_shift_vectors,
    test_arm_condition_predicates,
    test_arm_condition_failed_classification_order,
    test_arm_al_ignores_nzcv,
    test_arm_condition_1111_is_unpredictable,
    test_arm_register_shift_cycle_preflight
};
static const cpu_test_function arm_transfer_functions[] = {
    test_arm_transfer_preindexed_writeback,
    test_arm_transfer_immediate_matrix,
    test_arm_transfer_scaled_register_matrix,
    test_arm_transfer_word_and_byte_lanes,
    test_arm_transfer_pc_contexts,
    test_arm_transfer_store_source_snapshot,
    test_arm_transfer_unpredictable_refusals,
    test_arm_transfer_preflight_boundaries,
    test_arm_transfer_unmodeled_bus_results,
    test_arm_transfer_modulo_address_wrap
};
static const cpu_test_function loaded_pc_functions[] = { test_loaded_pc };
static const cpu_test_function arm_pc_return_functions[] = {
    test_arm_pc_operand_contexts,
    test_thumb_pc_operand_contexts,
    test_pc_return_condition_and_refusal,
    test_arm_pc_return
};
static const cpu_test_function psr_functions[] = {
    test_psr_mrs_forms,
    test_psr_register_field_masks,
    test_psr_immediate_field_masks,
    test_psr_saved_register_and_immediate_effects,
    test_psr_zero_field_masks,
    test_psr_composed_field_masks,
    test_psr_mode_reads_and_banks,
    test_psr_privilege_and_saved_state,
    test_psr_unpredictable_refusals
};
static const cpu_test_function tracer_functions[] = { test_tracer };
static const cpu_test_function dma_tracer_functions[] = {
    test_dma_tracer,
    test_sound_dma_tracer,
    test_nested_sound_dma_tracer
};
static const cpu_test_function dma_cpu_functions[] = {
    test_dma_cpu_pause_resume
};
static const cpu_test_function dma_refusal_functions[] = {
    test_dma_refusal_state_comparator,
    test_dma_refusal_transactions,
    test_dma_cpu_trace_refusals,
    test_cpu_refreshes_bus_quotes_from_waitcnt,
    test_cpu_time_refusal_operation
};
static const cpu_test_function waitcnt_cpu_functions[] = {
    test_cpu_waitcnt_loaded_pc_cost,
    test_cpu_waitcnt_block_and_pop_pc_cost,
    test_cpu_waitcnt_resume_and_dma_sequence
};
static const cpu_test_function dma_waitcnt_functions[] = {
    test_dma_waitcnt_quote_agreement
};
static const cpu_test_function exception_functions[] = {
    test_exceptions,
    test_irq_timer_tracer,
    test_masked_requests,
    test_exception_matrix,
    test_exception_refusals,
    test_exception_restore_and_overwrite
};
static const cpu_test_function modes_functions[] = { test_modes };
static const cpu_test_function no_bios_functions[] = { test_no_bios };
static const cpu_test_function peek_functions[] = { test_guest_mailbox_and_peek };
static const cpu_test_function mailbox_functions[] = { test_mailbox_statuses };
static const cpu_test_function trace_functions[] = {
    test_trace_store_capacity,
    test_trace_refill_capacity,
    test_trace_category_masks,
    test_trace_control_flow,
    test_trace_exception_order,
    test_trace_after_mailbox_pass,
    test_trace_invalid_options,
    test_trace_sequence_and_untraced_parity,
    test_trace_unit_limit
};
static const cpu_test_function trace_capacity_functions[] = {
    test_trace_store_capacity,
    test_trace_refill_capacity
};
static const cpu_test_function budget_functions[] = { test_budget };
static const cpu_test_function arithmetic_functions[] = { test_arithmetic };
static const cpu_test_function thumb_functions[] = { test_thumb };
static const cpu_test_function thumb_bl_functions[] = {
    test_thumb_bl_halves, test_thumb_bl_stream_boundary, test_thumb_bl_preflight
};
static const cpu_test_function thumb_control_functions[] = {
    test_thumb_bl_irq_boundary, test_thumb_conditional_matrix,
    test_thumb_unconditional_endpoints, test_thumb_exception_immediates,
    test_thumb_control_static_guards, test_thumb_control_preflight
};
static const cpu_test_function thumb_alu_functions[] = { test_thumb_alu_vectors };
static const cpu_test_function thumb_high_functions[] = {
    test_thumb_high_matrix, test_thumb_high_pc, test_thumb_shift_boundaries,
    test_thumb_unit_bounds, test_thumb_high_restrictions,
    test_thumb_bx_sources, test_thumb_flag_consumers,
    test_thumb_pc_destination_sources
};
static const cpu_test_function thumb_transfer_functions[] = {
    test_thumb_pc_literal_matrix,
    test_thumb_register_offset_matrix,
    test_thumb_transfer_operand_capture,
    test_thumb_immediate_transfer_matrix,
    test_thumb_transfer_modulo_address,
    test_thumb_transfer_preflight
};
static const cpu_test_function thumb_sp_functions[] = {
    test_thumb_halfword_immediate_matrix,
    test_thumb_halfword_alignment,
    test_thumb_sp_relative_matrix,
    test_thumb_sp_alignment_and_banks,
    test_thumb_address_generation,
    test_thumb_sp_adjust,
    test_thumb_sp_preflight
};
static const cpu_test_function thumb_stack_functions[] = {
    test_thumb_stack_maximum_roundtrip,
    test_thumb_stack_banked_lr,
    test_thumb_stack_low_register_lists,
    test_thumb_stack_empty_lists,
    test_thumb_stack_preflight
};
static const cpu_test_function thumb_multiple_functions[] = {
    test_thumb_multiple_store_base_first,
    test_thumb_multiple_store_base_absent,
    test_thumb_multiple_load_base_aliases,
    test_thumb_multiple_load_base_absent,
    test_thumb_multiple_empty_and_unpredictable,
    test_thumb_multiple_preflight,
    test_thumb_multiple_wrapped_writeback
};
/* Numeric expectations pin the append-only public ABI before the new enum
 * names exist. These are classification witnesses, not ISA diagnostic ROMs. */
static void test_isa_classification(void)
{
    static const struct {
        uint32_t opcode;
        bool thumb;
        unsigned int reason;
        unsigned int stop;
    } cases[] = {
        { 0xF1A00000u, false, 10u, 12u }, /* NV */
        { 0xE1A00F10u, false, 10u, 12u }, /* shift count R15 */
        { 0xE10F0800u, false, 10u, 12u }, /* malformed allocated MRS */
        { 0xE1200010u, false, 10u, 12u }, /* malformed allocated BX */
        { 0xE1A10000u, false, 10u, 12u }, /* MOV reserved Rn */
        { 0xE1101000u, false, 10u, 12u }, /* TST reserved Rd */
        { 0xE1000190u, false, 10u, 12u }, /* SWP reserved bits */
        { 0xE10FF000u, false, 10u, 12u }, /* MRS PC */
        { 0xE590F001u, false, 10u, 12u }, /* unaligned LDR PC */
        { 0x00004340u, true, 10u, 12u }, /* MUL same register */
        { 0x0000B400u, true, 10u, 12u }, /* empty PUSH */
        { 0x0000C000u, true, 10u, 12u }, /* empty STMIA */
        { 0x00004701u, true, 10u, 12u }, /* malformed BX */
        { 0xE12FFF30u, false, 11u, 13u }, /* BLX register */
        { 0xFA000000u, false, 11u, 13u }, /* BLX immediate */
        { 0xE12FFF20u, false, 11u, 13u }, /* BXJ */
        { 0xE1200070u, false, 11u, 13u }, /* BKPT */
        { 0xE16F0F10u, false, 11u, 13u }, /* CLZ */
        { 0xE1000050u, false, 11u, 13u }, /* QADD */
        { 0xE1000080u, false, 11u, 13u }, /* SMLABB */
        { 0xE0400090u, false, 11u, 13u }, /* UMAAL */
        { 0xEC400000u, false, 11u, 13u }, /* MCRR */
        { 0xEC500000u, false, 11u, 13u }, /* MRRC */
        { 0xE6BF0F30u, false, 11u, 13u }, /* REV */
        { 0xE1C000D0u, false, 11u, 13u }, /* LDRD */
        { 0xE1C000F0u, false, 11u, 13u }, /* STRD */
        { 0x00004780u, true, 11u, 13u }, /* BLX register */
        { 0x0000E800u, true, 11u, 13u }, /* BLX suffix */
        { 0x0000BE42u, true, 11u, 13u }, /* BKPT */
        { 0xE7F000F0u, false, 8u, 5u },  /* architectural UND */
        { 0xE6000010u, false, 8u, 5u },  /* reserved media slot */
        { 0x0000DE42u, true, 8u, 5u },
        { 0x0000B100u, true, 8u, 5u }   /* reserved ARMv4T Thumb */
    };
    size_t index;
    for (index = 0u; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        uint8_t image[TEST_IMAGE_SIZE];
        gbl_machine machine = { 0 };
        gbl_run_result result = { 0 };
        gbl_trace_record records[3];
        gbl_trace_buffer trace = { records, 3u, 0u, 11u };
        bool valid;
        char description[96];
        if (cases[index].thumb) {
            valid = prepare_thumb_transfer(&machine, (uint16_t)cases[index].opcode,
                                            UINT32_C(0x08000000), image);
        } else {
            make_empty_image(image);
            valid = machine_load(&machine, image);
            if (valid) prepare_arm_instruction(&machine, cases[index].opcode, 0u);
        }
        if (valid) {
            const uint32_t old_cpsr = machine.cpu.cpsr;
            const gbl_exception_kind old_exception = machine.cpu.last_exception.kind;
            machine.cpu.r0_7[0] = UINT32_C(0x03000000);
            valid = run_traced_units(&machine, 10u, 1u, GBL_TRACE_CATEGORY_MASK,
                                     &trace, &result) &&
                result.termination == GBL_RUN_STOPPED &&
                (unsigned int)result.reason == cases[index].reason &&
                (unsigned int)machine.cpu.stop_reason == cases[index].stop;
            if (cases[index].reason == 8u) {
                valid = valid && result.instructions == 1u && result.cycles == 1u &&
                    machine.cpu.last_exception.kind == GBL_EXCEPTION_UNDEFINED &&
                    machine.cpu.spsr[4] == old_cpsr &&
                    machine.cpu.und_r13_14[1] == (cases[index].thumb
                        ? UINT32_C(0x08000002) : UINT32_C(0x08000004)) &&
                    machine.cpu.execution_address == 4u && trace.count == 2u &&
                    records[0].opcode == cases[index].opcode &&
                    records[1].opcode == cases[index].opcode &&
                    !machine.cpu.pipeline[0].valid && !machine.cpu.pipeline[1].valid;
            } else {
                valid = valid && result.instructions == 0u && result.cycles == 0u &&
                    trace.count == 0u && machine.cpu.cpsr == old_cpsr &&
                    machine.cpu.execution_address == UINT32_C(0x08000000) &&
                    machine.cpu.pipeline[0].opcode == cases[index].opcode &&
                    machine.cpu.last_exception.kind == old_exception;
            }
        }
        (void)snprintf(description, sizeof(description),
            "exact ISA classification %08X keeps exception and refusal causes distinct",
            (unsigned int)cases[index].opcode);
        test_case(valid, description);
        gbl_machine_dispose(&machine);
    }
    test_case(GBL_RUN_REASON_TRACE_OUTPUT_FULL == 9 &&
              GBL_CPU_STOP_COPROCESSOR_NO_BIOS == 11,
              "existing public stop and run reason values retain ABI numbers");
    test_case(run_guest_exception_case(false, UINT32_C(0xEFABCDEF),
        GBL_EXCEPTION_SWI, GBL_CPU_STOP_SWI_NO_BIOS, 8u, UINT32_C(0x08000004)),
        "ARM SWI full 24-bit comment enters SVC and stops before vector fetch");
}

static const cpu_test_function isa_classification_functions[] = {
    test_isa_classification, test_no_bios, test_thumb_exception_immediates
};
static const cpu_test_function decode_functions[] = { test_decode };
static const cpu_test_function alignment_functions[] = { test_alignment };
static const cpu_test_function slots_functions[] = {
    test_word_swp_stream_setup,
    test_word_swp_read_write_trace,
    test_word_swp_cycle_refusal,
    test_word_swp_trace_refusal,
    test_word_swp_sequence_refusal
};
static const cpu_test_function slots_bounds_functions[] = {
    test_swp_register_aliases,
    test_swp_word_lane_results,
    test_swpb_read_write_trace,
    test_swpb_register_aliases,
    test_swp_pc_restrictions,
    test_swp_selected_trace_boundaries,
    test_swp_counter_headroom,
    test_maximum_unit_reservations,
    test_timer_write_and_trace_refusals
};

static const cpu_test_function unit_boundaries_functions[] = {
    test_unit_boundaries,
    test_time_preflight_unit_boundaries,
    test_cycle_attribution_api
};
static const cpu_test_function ppu_dma_functions[] = {
    test_ppu_dma
};
static const cpu_test_function ppu_refusal_functions[] = {
    test_ppu_refusal
};
static const cpu_test_function irq_boundary_functions[] = {
    test_irq_boundary_contract,
    test_irq_timer_boundary_adjacency
};
static const cpu_test_function irq_refusal_functions[] = {
    test_irq_refusal_contract
};
static const cpu_test_function ppu_irq_functions[] = {
    test_ppu_irq_projection
};
static const cpu_test_function ppu_latch_functions[] = {
    test_ppu_latch_cpu_paths,
    test_ppu_cpu_store_boundaries
};
static const cpu_test_function ppu_access_functions[] = {
    test_ppu_cpu_access_matrix,
    test_ppu_cpu_access_boundaries
};
static const cpu_test_function ppu_access_controls_functions[] = {
    test_ppu_cpu_access_controls
};
static const cpu_test_function power_boundary_functions[] = {
    test_power_boundary
};
static const cpu_test_function hle_boot_state_functions[] = {
    test_hle_boot_state_apply,
    test_hle_boot_state_guard,
    test_hle_boot_state_reset_reapply,
    test_hle_boot_state_mailbox
};
static const cpu_test_function hle_functions[] = {
    test_hle_setter_refusal,
    test_hle_thumb_cpuset_copy,
    test_hle_arm_dispatch,
    test_hle_arm_unsupported_stop,
    test_hle_arm_condition_false_noop,
    test_hle_mask_zero_no_bios_control,
    test_hle_cpuset_16bit_copy,
    test_hle_cpuset_io_destination_noop,
    test_hle_cpuset_bus_side_effects,
    test_hle_cpuset_source_samples_charge_point,
    test_hle_cpuset_32bit_copy,
    test_hle_cpuset_16bit_fill,
    test_hle_cpuset_32bit_fill,
    test_hle_cpuset_ignored_bits,
    test_hle_cpuset_unaligned,
    test_hle_cpuset_overlap,
    test_hle_cpuset_cycle_budget,
    test_hle_cpuset_count_zero,
    test_hle_cpuset_guard_start,
    test_hle_cpuset_guard_end,
    test_hle_cpuset_mode_effects,
    test_hle_no_bios_control_image
};
static const cpu_test_function hle_cpufastset_functions[] = {
    test_hle_cpufastset_arm_copy_rounds,
    test_hle_cpufastset_count_zero_guard,
    test_hle_cpufastset_guard_start,
    test_hle_cpufastset_guard_wrapped_end,
    test_hle_cpufastset_register_policy,
    test_hle_cpufastset_thumb_dispatch,
    test_hle_cpufastset_mask_zero_control,
    test_hle_cpufastset_copy_overshoot,
    test_hle_cpufastset_fill_rounds,
    test_hle_cpufastset_bit26_ignored,
    test_hle_cpufastset_cpuset_unchanged
};
static const cpu_test_function hle_irq_functions[] = {
    test_hle_irq_round_trip,
    test_hle_irq_mask_zero_control,
    test_hle_irq_state_helpers,
    test_hle_irq_pointer_classes,
    test_hle_irq_nested_refusal,
    test_hle_irq_stack_invalid,
    test_hle_irq_reserved_tail_guard,
    test_hle_irq_epilogue_stack_guard,
    test_hle_irq_return_forms,
    test_hle_irq_must_not_effects,
    test_hle_irq_trace_count_stability,
    test_hle_irq_mask_irq_bit_clear_control
};
static const cpu_test_function hle_determinism_functions[] = {
    test_hle_determinism
};static const cpu_test_function hle_determinism_mutated_functions[] = {
    test_hle_determinism_mutated
};
static const cpu_test_function hle_wait_functions[] = {
    test_hle_halt_round_trip,
    test_hle_halt_immediate_pending,
    test_hle_halt_mask_zero_control,
    test_hle_intrwait_discards_and_waits,
    test_hle_intrwait_immediate_r0_zero,
    test_hle_vblankintrwait_is_intrwait_1_1,
    test_hle_intrwait_cpsr_i_times_out,
    test_hle_intrwait_ack_without_flag_times_out,
    test_hle_intrwait_no_progress_times_out,
    test_hle_intrwait_completion_at_unit_limit,
    test_hle_wait_state_helpers
};

static const cpu_test_function hle_div_functions[] = {
    test_hle_div_truncates_toward_zero,
    test_hle_div_negative_remainder,
    test_hle_div_int_min_by_minus_one,
    test_hle_div_zero_stops
};
static const cpu_test_function hle_sqrt_functions[] = {
    test_hle_sqrt_floor
};
static const cpu_test_function hle_rrr_functions[] = {
    test_hle_rrr_clears_selected_regions,
    test_hle_rrr_preserves_iwram_top,
    test_hle_rrr_resets_io_state,
    test_hle_rrr_zero_flags_only_blanks
};
static const cpu_test_function hle_haltcnt_functions[] = {
    test_hle_haltcnt_halt_wakes_on_pending,
    test_hle_haltcnt_stop_records_named_stop,
    test_hle_haltcnt_mask_zero_control,
    test_hle_haltcnt_bit_isolation,
    test_hle_haltcnt_trace_outcome
};
static const cpu_test_function hle_g4_functions[] = {
    test_hle_g4_unregistered_swi_is_refused
};
static const cpu_test_function hle_lz77_functions[] = {
    test_hle_lz77_literals,
    test_hle_lz77_back_reference,
    test_hle_lz77_odd_size_drops_last_byte,
    test_hle_lz77_guard_stops,
    test_hle_lz77_pending_halfword_is_stale
};
static const cpu_test_function hle_decompress_functions[] = {
    test_hle_rlvram_vector,
    test_hle_rlvram_odd_size_stops,
    test_hle_rlvram_masked_off
};

static const cpu_test_group cpu_test_groups[] = {
    CPU_TEST_GROUP("unit_boundaries", 66u, unit_boundaries_functions),
    CPU_TEST_GROUP("ppu.dma", 1u, ppu_dma_functions),
    CPU_TEST_GROUP("ppu.refusal", 3u, ppu_refusal_functions),
    CPU_TEST_GROUP("ppu.irq", 5u, ppu_irq_functions),
    CPU_TEST_GROUP("ppu.latch", 10u, ppu_latch_functions),
    CPU_TEST_GROUP("ppu.access", 100u, ppu_access_functions),
    CPU_TEST_GROUP("ppu.access-controls", 7u,
                   ppu_access_controls_functions),
    CPU_TEST_GROUP("lifecycle", 9u, lifecycle_functions),
    CPU_TEST_GROUP("multiply_signed_timing", 86u,
                   multiply_signed_timing_functions),
    CPU_TEST_GROUP("multiply_unsigned", 7u, multiply_unsigned_functions),
    CPU_TEST_GROUP("arm_alu", 18u, arm_alu_functions),
    CPU_TEST_GROUP("arm_block", 34u, arm_block_functions),
    CPU_TEST_GROUP("arm_block_banks", 21u, arm_block_banks_functions),
    CPU_TEST_GROUP("arm_block_bounds", 10u, arm_block_bounds_functions),
    CPU_TEST_GROUP("arm_block_edges", 70u, arm_block_edges_functions),
    CPU_TEST_GROUP("arm_shifts_conditions", 77u,
                   arm_shifts_conditions_functions),
    CPU_TEST_GROUP("arm_transfer", 361u, arm_transfer_functions),
    CPU_TEST_GROUP("arm_subword", 70u, arm_subword_functions),
    CPU_TEST_GROUP("arm_subword_alignment", 37u,
                   arm_subword_alignment_functions),
    CPU_TEST_GROUP("loaded_pc", 17u, loaded_pc_functions),
    CPU_TEST_GROUP("arm_pc_return", 10u, arm_pc_return_functions),
    CPU_TEST_GROUP("psr", 42u, psr_functions),
    CPU_TEST_GROUP("tracer", 4u, tracer_functions),
    CPU_TEST_GROUP("dma.tracer", 5u, dma_tracer_functions),
    CPU_TEST_GROUP("dma.cpu", 1u, dma_cpu_functions),
    CPU_TEST_GROUP("dma.refusal", 19u, dma_refusal_functions),
    CPU_TEST_GROUP("waitcnt.cpu", 12u, waitcnt_cpu_functions),
    CPU_TEST_GROUP("dma.waitcnt", 1u, dma_waitcnt_functions),
    CPU_TEST_GROUP("exceptions", 17u, exception_functions),
    CPU_TEST_GROUP("modes", 5u, modes_functions),
    CPU_TEST_GROUP("no_bios", 2u, no_bios_functions),
    CPU_TEST_GROUP("peek", 5u, peek_functions),
    CPU_TEST_GROUP("mailbox", 4u, mailbox_functions),
    CPU_TEST_GROUP("trace", 29u, trace_functions),
    CPU_TEST_GROUP("trace_capacity", 4u, trace_capacity_functions),
    CPU_TEST_GROUP("budget", 9u, budget_functions),
    CPU_TEST_GROUP("arithmetic", 28u, arithmetic_functions),
    CPU_TEST_GROUP("thumb", 8u, thumb_functions),
    CPU_TEST_GROUP("thumb_bl", 23u, thumb_bl_functions),
    CPU_TEST_GROUP("thumb_control", 50u, thumb_control_functions),
    CPU_TEST_GROUP("thumb_alu", 36u, thumb_alu_functions),
    CPU_TEST_GROUP("thumb_high", 129u, thumb_high_functions),
    CPU_TEST_GROUP("thumb_sp", 36u, thumb_sp_functions),
    CPU_TEST_GROUP("thumb_stack", 15u, thumb_stack_functions),
    CPU_TEST_GROUP("thumb_multiple", 17u, thumb_multiple_functions),
    CPU_TEST_GROUP("thumb_transfer", 31u, thumb_transfer_functions),
    CPU_TEST_GROUP("decode", 8u, decode_functions),
    CPU_TEST_GROUP("isa_classification", 39u, isa_classification_functions),
    CPU_TEST_GROUP("alignment", 11u, alignment_functions),
    CPU_TEST_GROUP("slots", 5u, slots_functions),
    CPU_TEST_GROUP("slots_bounds", 31u, slots_bounds_functions),
    CPU_TEST_GROUP("irq.boundary", 4u, irq_boundary_functions),
    CPU_TEST_GROUP("irq.refusal", 5u, irq_refusal_functions),
    CPU_TEST_GROUP("power.boundary", 6u, power_boundary_functions),
    CPU_TEST_GROUP("hle", 86u, hle_functions),
    CPU_TEST_GROUP("hle.cpufastset", 41u, hle_cpufastset_functions),
    CPU_TEST_GROUP("hle.irq", 52u, hle_irq_functions),
    CPU_TEST_GROUP("hle.wait", 30u, hle_wait_functions),
    CPU_TEST_GROUP("hle.div", 8u, hle_div_functions),
    CPU_TEST_GROUP("hle.sqrt", 4u, hle_sqrt_functions),
    CPU_TEST_GROUP("hle.lz77", 10u, hle_lz77_functions),
    CPU_TEST_GROUP("hle.rrr", 8u, hle_rrr_functions),
    CPU_TEST_GROUP("hle.decompress", 4u, hle_decompress_functions),
    CPU_TEST_GROUP("hle.haltcnt", 14u, hle_haltcnt_functions),
    CPU_TEST_GROUP("hle.g4", 8u, hle_g4_functions),
    CPU_TEST_GROUP("boot_state", 17u, hle_boot_state_functions),
    CPU_TEST_GROUP("hle.determinism", 1u, hle_determinism_functions),
    CPU_TEST_GROUP("hle.determinism.mutated", 1u,
                   hle_determinism_mutated_functions)
};

#undef CPU_TEST_GROUP
#undef CPU_TEST_ARRAY_COUNT

int main(int argc, char **argv)
{
    const cpu_test_group *selected = NULL;
    size_t group_index;
    size_t function_index;

    if (argc != 2) {
        return 2;
    }
    printf("TAP version 13\n");
    for (group_index = 0u;
         group_index < sizeof(cpu_test_groups) / sizeof(cpu_test_groups[0]);
         ++group_index) {
        if (strcmp(argv[1], cpu_test_groups[group_index].selector) == 0) {
            selected = &cpu_test_groups[group_index];
            break;
        }
    }
    if (selected == NULL) {
        return 2;
    }

    printf("1..%u\n", selected->assertion_count);
    for (function_index = 0u; function_index < selected->function_count;
         ++function_index) {
        selected->functions[function_index]();
    }
    if (strcmp(selected->selector, "irq.boundary") == 0 &&
        phase8_observation_ready) {
        printf("{\"type\":\"phase8-observation\",\"if\":%u,\"ie\":%u,\"ime\":%u,\"cpsr\":%u,\"sample_cycle\":%llu,\"entry_cycle\":%llu,\"next_address\":%llu,\"following_address\":%llu,\"internal_cycles\":%llu,\"mask_if_clear\":%u,\"mask_ie_clear\":%u,\"mask_ime_clear\":%u,\"mask_cpsr_i\":%u}\n",
               (unsigned int)phase8_observation.interrupt_flags,
               (unsigned int)phase8_observation.interrupt_enable,
               (unsigned int)phase8_observation.interrupt_master_enable,
               (unsigned int)phase8_observation.cpsr,
               (unsigned long long)phase8_observation.sample_cycle,
               (unsigned long long)phase8_observation.entry_cycle,
               (unsigned long long)phase8_observation.next_instruction_address,
               (unsigned long long)phase8_observation.following_instruction_address,
               (unsigned long long)phase8_observation.entry_internal_cycles,
               (unsigned int)phase8_mask_if,
               (unsigned int)phase8_mask_ie,
               (unsigned int)phase8_mask_ime,
               phase8_mask_cpsr_i ? 1u : 0u);
    }
    if (test_number != selected->assertion_count) {
        fprintf(stderr, "native selector assertion count mismatch: %s\n",
                selected->selector);
        return 1;
    }
    return test_failures == 0u ? 0 : 1;
}
