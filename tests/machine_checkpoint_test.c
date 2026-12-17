#include "gamebloke/gamebloke.h"
#include "machine_state.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(condition)                                                     \
    do {                                                                      \
        if (!(condition)) {                                                   \
            (void)fprintf(stderr, "machine checkpoint check failed: %s:%d: %s\n", \
                          __FILE__, __LINE__, #condition);                    \
            return 1;                                                         \
        }                                                                     \
    } while (0)

/* These offsets are part of the private machine wire layout. The first block
 * keeps queue counts and records at fixed, easily targeted parser boundaries. */
#define WIRE_POWER_STATE_OFFSET 16u
#define WIRE_EVENT_COUNT_OFFSET 48u
#define WIRE_EVENT_ARRAY_OFFSET 52u
#define WIRE_EVENT_BYTES 31u
#define WIRE_EVENT_PRIORITY_OFFSET 24u
#define WIRE_INPUT_COUNT_OFFSET 664u
#define WIRE_INPUT_ARRAY_OFFSET 672u
#define WIRE_INPUT_EVENT_BYTES 10u
#define WIRE_AUDIO_FIFO_CAPACITY 32u
#define WIRE_AUDIO_FIFO_BYTES_OFFSET \
    (WIRE_INPUT_ARRAY_OFFSET + GBL_INPUT_EVENT_CAPACITY * WIRE_INPUT_EVENT_BYTES + 132u)

static void make_cartridge(uint8_t image[192])
{
    size_t index;

    for (index = 0u; index < 192u; ++index) {
        image[index] = 0u;
    }
    /* ARM MOV r0,r0: a deterministic instruction at the direct-start entry. */
    image[0] = UINT8_C(0x00);
    image[1] = UINT8_C(0x00);
    image[2] = UINT8_C(0xA0);
    image[3] = UINT8_C(0xE1);
}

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

static bool initialize_machine(gbl_machine *machine)
{
    const gbl_allocator allocator = {
        NULL, test_allocate, test_release
    };

    return gbl_machine_init(machine, &allocator) == GBL_BUS_STATUS_OK;
}

static bool write_bus(gbl_machine *machine, uint32_t address, uint8_t width,
                      uint32_t value, gbl_bus_outcome expected)
{
    const gbl_bus_result result = gbl_bus_write(
        machine, address, width, GBL_BUS_CLASS_NONSEQUENTIAL, value);

    return result.status == GBL_BUS_STATUS_OK && result.outcome == expected;
}

static bool install_active_devices(gbl_machine *machine)
{
    gbl_input_event input[2];
    uint64_t dispatch_cycle = UINT64_MAX;
    size_t index;
    const uint32_t dma_base = UINT32_C(0x040000B0);

    if (gbl_cpu_run(machine, &(gbl_run_options){ 32u, 0u, 0u, NULL },
                    &(gbl_run_result){ 0 }) != GBL_RUN_STATUS_OK ||
        machine->cpu.retired_instructions == 0u) {
        (void)fprintf(stderr, "active fixture: CPU setup refused\n");
        return false;
    }
    if (!write_bus(machine, UINT32_C(0x04000084), 2u, UINT16_C(0x0080),
                   GBL_BUS_OUTCOME_IO_AUDIO_SUBSET) ||
        !write_bus(machine, UINT32_C(0x040000A0), 4u,
                   UINT32_C(0x12345678),
                   GBL_BUS_OUTCOME_IO_AUDIO_SUBSET)) {
        (void)fprintf(stderr, "active fixture: audio setup refused\n");
        return false;
    }
    if (!write_bus(machine, UINT32_C(0x04000100), 2u, UINT16_C(0xFFFE),
                   GBL_BUS_OUTCOME_IO_TIMER_SUBSET) ||
        !write_bus(machine, UINT32_C(0x04000102), 2u, UINT16_C(0x00C0),
                   GBL_BUS_OUTCOME_IO_TIMER_SUBSET)) {
        (void)fprintf(stderr, "active fixture: timer setup refused\n");
        return false;
    }
    machine->ewram[0] = UINT8_C(0x78);
    machine->ewram[1] = UINT8_C(0x56);
    machine->ewram[2] = UINT8_C(0x34);
    machine->ewram[3] = UINT8_C(0x12);
    if (!write_bus(machine, dma_base, 4u, UINT32_C(0x02000000),
                   GBL_BUS_OUTCOME_IO_DMA_SUBSET) ||
        !write_bus(machine, dma_base + 4u, 4u, UINT32_C(0x02000100),
                   GBL_BUS_OUTCOME_IO_DMA_SUBSET) ||
        !write_bus(machine, dma_base + 8u, 2u, UINT16_C(2),
                   GBL_BUS_OUTCOME_IO_DMA_SUBSET) ||
        !write_bus(machine, dma_base + 10u, 2u, UINT16_C(0x8000),
                   GBL_BUS_OUTCOME_IO_DMA_SUBSET) ||
        /* An enabled channel keeps its original latched count. */
        !write_bus(machine, dma_base + 8u, 2u, UINT16_C(1),
                   GBL_BUS_OUTCOME_IO_DMA_SUBSET)) {
        (void)fprintf(stderr, "active fixture: DMA setup refused\n");
        return false;
    }
    input[0].cycle = machine->master_cycles + 100u;
    input[0].pressed_mask = UINT16_C(1);
    input[1].cycle = machine->master_cycles + 200u;
    input[1].pressed_mask = 0u;
    if (gbl_machine_set_input_timeline(machine, input, 2u) !=
        GBL_TIME_STATUS_OK) {
        (void)fprintf(stderr, "active fixture: input timeline refused\n");
        return false;
    }
    for (index = 0u; index < machine->event_count; ++index) {
        const gbl_event *event = &machine->events[index];
        if (event->cycle < dispatch_cycle) {
            dispatch_cycle = event->cycle;
        }
    }
    if (dispatch_cycle == UINT64_MAX ||
        dispatch_cycle < machine->master_cycles ||
        gbl_machine_advance_to(machine, dispatch_cycle) !=
            GBL_TIME_STATUS_OK ||
        !machine->dma_channels[0].pending || !machine->timers[0].enabled ||
        machine->audio.fifo[0].count == 0u ||
        machine->input_event_cursor != 0u ||
        machine->input_event_count != 2u) {
        (void)fprintf(stderr,
                      "active fixture: dispatch refused cycle=%llu now=%llu pending=%d timer=%d fifo=%u input=%zu/%zu\n",
                      (unsigned long long)dispatch_cycle,
                      (unsigned long long)machine->master_cycles,
                      machine->dma_channels[0].pending,
                      machine->timers[0].enabled,
                      (unsigned)machine->audio.fifo[0].count,
                      machine->input_event_cursor,
                      machine->input_event_count);
        return false;
    }
    return true;
}

static int roundtrip(void)
{
    uint8_t image[192];
    uint8_t *payload;
    uint8_t *control_payload;
    size_t payload_size;
    gbl_machine source;
    gbl_machine receiving;
    gbl_machine staging;
    uint8_t *ewram_address;
    uint8_t *iwram_address;
    uint8_t *video_address;
    uint8_t *receiving_rom;
    uint64_t expected_cycles;
    uint64_t prior_dma_completed;
    gbl_allocator receiving_allocator;
    gbl_header_diagnostics receiving_diagnostics;
    gbl_run_options run_options = { 64u, 0u, 0u, NULL };
    gbl_run_result source_run;
    gbl_run_result receiving_run;

    make_cartridge(image);
    CHECK(initialize_machine(&source));
    CHECK(initialize_machine(&receiving));
    CHECK(gbl_load_rom(&source, image, sizeof image).status ==
          GBL_LOAD_STATUS_OK);
    CHECK(gbl_load_rom(&receiving, image, sizeof image).status ==
          GBL_LOAD_STATUS_OK);
    CHECK(gbl_machine_set_hle_services(&source, GBL_HLE_SERVICE_CPUSET) ==
          GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_set_hle_services(&receiving, GBL_HLE_SERVICE_CPUSET) ==
          GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_apply_hle_boot_state(&source) == GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_apply_hle_boot_state(&receiving) == GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_advance_to(&source, GBL_PPU_FRAME_CYCLES) ==
          GBL_TIME_STATUS_OK);
    CHECK(install_active_devices(&source));
    CHECK(gbl_machine_advance_to(&receiving, GBL_PPU_LINE_CYCLES) ==
          GBL_TIME_STATUS_OK);
    CHECK(receiving.master_cycles != source.master_cycles);

    CHECK(source.cpu.retired_instructions != 0u);
    CHECK(source.ppu.frame_started);
    CHECK(source.dma_channels[0].pending);
    CHECK(source.dma_channels[0].remaining == 2u);
    CHECK(source.dma_channels[0].count == 1u);
    CHECK(source.timers[0].enabled);
    CHECK(source.audio.fifo[0].count != 0u);
    CHECK(source.input_event_count == 2u && source.input_event_cursor == 0u);
    payload_size = gbl_machine_checkpoint_size(&source);
    CHECK(payload_size > 0u);
    payload = malloc(payload_size);
    control_payload = malloc(payload_size);
    CHECK(payload != NULL && control_payload != NULL);
    CHECK(gbl_machine_checkpoint_encode(&source, payload, payload_size));
    CHECK(gbl_machine_checkpoint_encode(&receiving, control_payload,
                                       payload_size));
    CHECK(memcmp(payload, control_payload, payload_size) != 0);
    ewram_address = receiving.ewram;
    iwram_address = receiving.iwram;
    video_address = receiving.video_frame;
    receiving_rom = receiving.rom;
    receiving_allocator = receiving.allocator;
    receiving_diagnostics = receiving.header_diagnostics;
    CHECK(gbl_machine_checkpoint_decode(payload, payload_size, &staging));
    CHECK(gbl_machine_checkpoint_publish(&receiving, &staging));
    CHECK(receiving.ewram == ewram_address);
    CHECK(receiving.iwram == iwram_address);
    CHECK(receiving.video_frame == video_address);
    CHECK(receiving.rom == receiving_rom);
    CHECK(receiving.rom_length == sizeof image);
    CHECK(receiving.allocator.context == receiving_allocator.context);
    CHECK(receiving.allocator.allocate == receiving_allocator.allocate);
    CHECK(receiving.allocator.release == receiving_allocator.release);
    CHECK(receiving.header_diagnostics.loaded ==
          receiving_diagnostics.loaded);
    CHECK(receiving.header_diagnostics.canonical_logo ==
          receiving_diagnostics.canonical_logo);
    CHECK(receiving.header_diagnostics.checksum ==
          receiving_diagnostics.checksum);
    prior_dma_completed = source.dma_channels[0].completed_units;
    CHECK(gbl_cpu_run(&source, &run_options, &source_run) ==
          GBL_RUN_STATUS_OK);
    CHECK(gbl_cpu_run(&receiving, &run_options, &receiving_run) ==
          GBL_RUN_STATUS_OK);
    CHECK(source_run.cycles == receiving_run.cycles);
    CHECK(source_run.instructions == receiving_run.instructions);
    CHECK(source.master_cycles == receiving.master_cycles);
    CHECK(source.dma_channels[0].completed_units > prior_dma_completed);
    CHECK(source.ewram[UINT32_C(0x100)] == UINT8_C(0x78));
    CHECK(source.ewram[UINT32_C(0x101)] == UINT8_C(0x56));
    expected_cycles = source.master_cycles + 1000u;
    CHECK(gbl_machine_advance_to(&source, expected_cycles) ==
          GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_advance_to(&receiving, expected_cycles) ==
          GBL_TIME_STATUS_OK);
    CHECK(source.input_event_cursor == 2u);
    CHECK(receiving.input_event_cursor == 2u);
    CHECK(gbl_machine_checkpoint_encode(&source, control_payload,
                                        payload_size));
    CHECK(gbl_machine_checkpoint_encode(&receiving, payload, payload_size));
    CHECK(memcmp(payload, control_payload, payload_size) == 0);
    free(control_payload);
    free(payload);
    gbl_machine_dispose(&receiving);
    gbl_machine_dispose(&source);
    return 0;
}

static void write_le32(uint8_t *bytes, size_t offset, uint32_t value)
{
    bytes[offset] = (uint8_t)value;
    bytes[offset + 1u] = (uint8_t)(value >> 8u);
    bytes[offset + 2u] = (uint8_t)(value >> 16u);
    bytes[offset + 3u] = (uint8_t)(value >> 24u);
}

static void write_le64(uint8_t *bytes, size_t offset, uint64_t value)
{
    size_t index;

    for (index = 0u; index < 8u; ++index) {
        bytes[offset + index] = (uint8_t)(value >> (index * 8u));
    }
}

static bool decode_refuses(const uint8_t *bytes, size_t length,
                           gbl_machine *staging)
{
    return !gbl_machine_checkpoint_decode(bytes, length, staging);
}

static int refusals(void)
{
    uint8_t image[192];
    uint8_t *good;
    uint8_t *bad;
    uint8_t *receiver_bytes;
    uint8_t *control_bytes;
    uint8_t *short_output;
    size_t length;
    size_t index;
    gbl_machine source;
    gbl_machine receiving;
    gbl_machine control;
    gbl_machine staging;
    gbl_run_options run_options = { 64u, 0u, 0u, NULL };
    gbl_run_result receiving_run;
    gbl_run_result control_run;

    make_cartridge(image);
    CHECK(initialize_machine(&source));
    CHECK(initialize_machine(&receiving));
    CHECK(initialize_machine(&control));
    CHECK(gbl_load_rom(&source, image, sizeof image).status ==
          GBL_LOAD_STATUS_OK);
    CHECK(gbl_load_rom(&receiving, image, sizeof image).status ==
          GBL_LOAD_STATUS_OK);
    CHECK(gbl_load_rom(&control, image, sizeof image).status ==
          GBL_LOAD_STATUS_OK);
    CHECK(gbl_machine_set_hle_services(&source, GBL_HLE_SERVICE_CPUSET) ==
          GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_set_hle_services(&receiving, GBL_HLE_SERVICE_CPUSET) ==
          GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_set_hle_services(&control, GBL_HLE_SERVICE_CPUSET) ==
          GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_apply_hle_boot_state(&source) == GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_apply_hle_boot_state(&receiving) == GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_apply_hle_boot_state(&control) == GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_advance_to(&source, GBL_PPU_FRAME_CYCLES + 128u) ==
          GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_advance_to(&receiving,
                                 GBL_PPU_FRAME_CYCLES + 128u) ==
          GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_advance_to(&control, GBL_PPU_FRAME_CYCLES + 128u) ==
          GBL_TIME_STATUS_OK);
    CHECK(install_active_devices(&source));
    CHECK(install_active_devices(&receiving));
    CHECK(install_active_devices(&control));

    length = gbl_machine_checkpoint_size(&source);
    CHECK(length > WIRE_INPUT_ARRAY_OFFSET);
    CHECK(gbl_machine_checkpoint_size(&receiving) == length);
    good = malloc(length);
    bad = malloc(length + 1u);
    receiver_bytes = malloc(length);
    control_bytes = malloc(length);
    short_output = malloc(length);
    CHECK(good != NULL && bad != NULL && receiver_bytes != NULL &&
          control_bytes != NULL && short_output != NULL);
    CHECK(gbl_machine_checkpoint_encode(&source, good, length));
    CHECK(gbl_machine_checkpoint_encode(&receiving, receiver_bytes, length));
    CHECK(gbl_machine_checkpoint_encode(&control, control_bytes, length));
    CHECK(memcmp(receiver_bytes, control_bytes, length) == 0);
    CHECK(gbl_machine_checkpoint_decode(good, length, &staging));

    CHECK(decode_refuses(good, length - 1u, &staging));
    bad[0] = 0u;
    memcpy(bad, good, length);
    bad[length] = 0u;
    CHECK(decode_refuses(bad, length + 1u, &staging));
    CHECK(!gbl_machine_checkpoint_decode(NULL, length, &staging));
    CHECK(!gbl_machine_checkpoint_decode(good, length, NULL));

    memcpy(bad, good, length);
    write_le32(bad, WIRE_POWER_STATE_OFFSET, UINT32_C(0xFFFFFFFF));
    CHECK(decode_refuses(bad, length, &staging));

    memcpy(bad, good, length);
    write_le32(bad, WIRE_EVENT_COUNT_OFFSET, GBL_EVENT_CAPACITY + 1u);
    CHECK(decode_refuses(bad, length, &staging));

    CHECK(source.event_count > 0u && source.event_count < GBL_EVENT_CAPACITY);
    memcpy(bad, good, length);
    bad[WIRE_EVENT_ARRAY_OFFSET + 28u] = UINT8_C(2);
    CHECK(decode_refuses(bad, length, &staging));

    memcpy(bad, good, length);
    write_le32(bad, WIRE_EVENT_COUNT_OFFSET, 2u);
    memcpy(bad + WIRE_EVENT_ARRAY_OFFSET + WIRE_EVENT_BYTES,
           bad + WIRE_EVENT_ARRAY_OFFSET, WIRE_EVENT_BYTES);
    CHECK(source.events[0].cycle > source.master_cycles);
    write_le64(bad, WIRE_EVENT_ARRAY_OFFSET + WIRE_EVENT_BYTES,
               source.master_cycles);
    CHECK(decode_refuses(bad, length, &staging));

    /* Each producer fixes the priority for its event kind. Raising the last
     * event's priority keeps the queue sorted, so only that rule refuses it. */
    memcpy(bad, good, length);
    bad[WIRE_EVENT_ARRAY_OFFSET +
        (source.event_count - 1u) * WIRE_EVENT_BYTES +
        WIRE_EVENT_PRIORITY_OFFSET] += UINT8_C(1);
    CHECK(decode_refuses(bad, length, &staging));

    memcpy(bad, good, length);
    bad[WIRE_EVENT_ARRAY_OFFSET +
        source.event_count * WIRE_EVENT_BYTES] = UINT8_C(1);
    CHECK(decode_refuses(bad, length, &staging));

    memcpy(bad, good, length);
    write_le32(bad, WIRE_INPUT_COUNT_OFFSET, GBL_INPUT_EVENT_CAPACITY + 1u);
    CHECK(decode_refuses(bad, length, &staging));

    memcpy(bad, good, length);
    bad[WIRE_INPUT_ARRAY_OFFSET +
        source.input_event_count * WIRE_INPUT_EVENT_BYTES] = UINT8_C(1);
    CHECK(decode_refuses(bad, length, &staging));

    memcpy(bad, good, length);
    bad[WIRE_AUDIO_FIFO_BYTES_OFFSET + WIRE_AUDIO_FIFO_CAPACITY - 1u] =
        UINT8_C(1);
    CHECK(decode_refuses(bad, length, &staging));

    memset(short_output, UINT8_C(0xA5), length);
    CHECK(!gbl_machine_checkpoint_encode(&source, short_output, length - 1u));
    for (index = 0u; index < length; ++index) {
        CHECK(short_output[index] == UINT8_C(0xA5));
    }
    CHECK(!gbl_machine_checkpoint_publish(&receiving, &receiving));

    CHECK(gbl_machine_checkpoint_encode(&receiving, receiver_bytes, length));
    CHECK(gbl_machine_checkpoint_encode(&control, control_bytes, length));
    CHECK(memcmp(receiver_bytes, control_bytes, length) == 0);
    CHECK(gbl_cpu_run(&receiving, &run_options, &receiving_run) ==
          GBL_RUN_STATUS_OK);
    CHECK(gbl_cpu_run(&control, &run_options, &control_run) ==
          GBL_RUN_STATUS_OK);
    CHECK(receiving_run.cycles == control_run.cycles);
    CHECK(receiving_run.instructions == control_run.instructions);
    CHECK(gbl_machine_advance_to(&receiving,
                                 receiving.master_cycles + 1000u) ==
          GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_advance_to(&control, control.master_cycles + 1000u) ==
          GBL_TIME_STATUS_OK);
    CHECK(gbl_machine_checkpoint_encode(&receiving, receiver_bytes, length));
    CHECK(gbl_machine_checkpoint_encode(&control, control_bytes, length));
    CHECK(memcmp(receiver_bytes, control_bytes, length) == 0);

    free(short_output);
    free(control_bytes);
    free(receiver_bytes);
    free(bad);
    free(good);
    gbl_machine_dispose(&control);
    gbl_machine_dispose(&receiving);
    gbl_machine_dispose(&source);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 2 && strcmp(argv[1], "refusals") == 0) {
        return refusals();
    }
    return roundtrip();
}
