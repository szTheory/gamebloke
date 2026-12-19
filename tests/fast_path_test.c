/* Differential proof for the CPU direct (no-preview) path: the same machine
 * runs one unit at a time twice, once as shipped and once with the preview
 * path forced, and every unit must leave identical results, machine state,
 * video, PCM and trace records. Each control then waives one eligibility rule
 * and requires the same comparison to report a difference.
 *
 * Arguments: owned guest ROMs to compare in addition to the programs here. */
#include "check.h"
#include "gamebloke/gamebloke.h"
#include "../src/audio_internal.h"
#include "../src/machine_state.h"

#include <stdlib.h>
#include <string.h>

#define ROM_BYTES 0x2000u
#define PCM_BYTES ((size_t)131072u)
#define TRACE_RECORDS 32u

typedef struct program {
    uint8_t rom[ROM_BYTES];
    size_t at;
} program;

typedef struct side {
    gbl_machine *machine;
    gbl_audio_capture capture;
    uint8_t pcm[PCM_BYTES];
    uint8_t staging[PCM_BYTES];
    gbl_trace_record records[TRACE_RECORDS];
    gbl_trace_buffer trace;
} side;

typedef struct scenario {
    const uint8_t *rom;
    size_t rom_length;
    uint32_t hle_services;
    void (*poke)(gbl_machine *machine);
    uint64_t units;
    uint64_t unit_budget;
    bool capture;
    size_t capture_capacity;
    uint32_t categories;
    size_t trace_capacity;
} scenario;

static void *allocate(void *context, size_t size)
{
    (void)context;
    return malloc(size);
}

static void release(void *context, void *pointer, size_t size)
{
    (void)context;
    (void)size;
    free(pointer);
}

/* --- Comparison --- */

#define SAME(field) (a->field == b->field)
#define SAME_BYTES(field) (memcmp(a->field, b->field, sizeof(a->field)) == 0)

static bool same_machine(const gbl_machine *a, const gbl_machine *b)
{
    size_t index;

    if (!(SAME(master_cycles) && SAME(next_event_sequence) &&
          SAME(power_state) && SAME(hle_service_mask) && SAME(open_bus) &&
          SAME(dispcnt) && SAME(interrupt_flags) && SAME(interrupt_enable) &&
          SAME(interrupt_master_enable) && SAME(waitcnt) &&
          SAME(ppu.line) && SAME(ppu.dispcnt) && SAME(ppu.dispstat) &&
          SAME(ppu.compare) && SAME(ppu.line_origin) &&
          SAME(ppu.generation) && SAME(ppu.frame_epoch) &&
          SAME(ppu.captured_rows) && SAME(bus_owner) &&
          SAME(dma_stream_valid) && SAME(dma_last_source) &&
          SAME(dma_last_destination) && SAME(dma_transaction_active) &&
          SAME(pressed_keys) && SAME(key_control) && SAME(event_count) &&
          gbl_audio_state_equal(&a->audio, &b->audio))) {
        return false;
    }
    for (index = 0u; index < GBL_EVENT_CAPACITY; ++index) {
        if (!(SAME(events[index].cycle) && SAME(events[index].sequence) &&
              SAME(events[index].generation) && SAME(events[index].kind) &&
              SAME(events[index].priority) && SAME(events[index].live))) {
            return false;
        }
    }
    for (index = 0u; index < GBL_TIMER_COUNT; ++index) {
        if (!(SAME(timers[index].counter) && SAME(timers[index].reload) &&
              SAME(timers[index].phase) &&
              SAME(timers[index].anchor_cycle) &&
              SAME(timers[index].enabled))) {
            return false;
        }
    }
    if (!(SAME_BYTES(cpu.r0_7) && SAME_BYTES(cpu.usr_r8_14) &&
          SAME_BYTES(cpu.fiq_r8_14) && SAME_BYTES(cpu.irq_r13_14) &&
          SAME_BYTES(cpu.svc_r13_14) && SAME_BYTES(cpu.abt_r13_14) &&
          SAME_BYTES(cpu.und_r13_14) && SAME_BYTES(cpu.spsr) &&
          SAME(cpu.cpsr) && SAME(cpu.execution_address) &&
          SAME(cpu.next_fetch_sequential) &&
          SAME(cpu.force_nonsequential_fetch) &&
          SAME(cpu.retired_instructions) && SAME(cpu.stopped) &&
          SAME(cpu.stop_reason) && SAME(cpu.irq_trampoline_active) &&
          SAME(cpu.intrwait_active) &&
          SAME(cpu.irq_observation.sample_cycle) &&
          SAME(cpu.irq_observation.interrupt_flags) &&
          SAME(cpu.irq_observation.accepted))) {
        return false;
    }
    for (index = 0u; index < 2u; ++index) {
        if (!(SAME(cpu.pipeline[index].address) &&
              SAME(cpu.pipeline[index].opcode) &&
              SAME(cpu.pipeline[index].valid))) {
            return false;
        }
    }
    return SAME_BYTES(ewram) && SAME_BYTES(iwram) && SAME_BYTES(pram) &&
           SAME_BYTES(vram) && SAME_BYTES(video_frame) && SAME_BYTES(oam);
}

/* The canonical serialized state, which names every field a restore needs. */
static bool same_checkpoint(const gbl_machine *a, const gbl_machine *b)
{
    const size_t size = gbl_machine_checkpoint_size(a);
    uint8_t *left = malloc(size);
    uint8_t *right = malloc(size);
    bool same = false;

    if (left != NULL && right != NULL &&
        size == gbl_machine_checkpoint_size(b)) {
        const bool encoded = gbl_machine_checkpoint_encode(a, left, size);

        same = encoded == gbl_machine_checkpoint_encode(b, right, size) &&
               (!encoded || memcmp(left, right, size) == 0);
    }
    free(left);
    free(right);
    return same;
}

static bool same_result(const gbl_run_result *a, const gbl_run_result *b)
{
    return SAME(termination) && SAME(reason) && SAME(cycles) &&
           SAME(instructions) && SAME(bus_cycles) &&
           SAME(internal_cycles) && SAME(wait_cycles) &&
           SAME(time_refusal_status) && SAME(has_time_refusal_operation);
}

static bool same_record(const gbl_trace_record *a, const gbl_trace_record *b)
{
    return SAME(sequence) && SAME(guest_cycle) && SAME(category) &&
           SAME(instruction_address) && SAME(opcode) && SAME(address) &&
           SAME(value) && SAME(width) && SAME(access_class) &&
           SAME(bus_outcome) && SAME(exception_kind);
}

/* --- Differential run --- */

/* What the last comparison exercised, so an empty proof cannot pass. */
static bool last_heard;
static bool last_drew;

static bool side_open(side *s, const scenario *plan)
{
    const gbl_allocator allocator = { NULL, allocate, release };

    s->machine = calloc(1u, sizeof(*s->machine));
    if (s->machine == NULL ||
        gbl_machine_init(s->machine, &allocator) != GBL_BUS_STATUS_OK ||
        gbl_load_rom(s->machine, plan->rom, plan->rom_length).status !=
            GBL_LOAD_STATUS_OK ||
        gbl_machine_set_hle_services(s->machine, plan->hle_services) !=
            GBL_TIME_STATUS_OK ||
        gbl_machine_advance_to(s->machine, 0u) != GBL_TIME_STATUS_OK ||
        (plan->hle_services != 0u &&
         gbl_machine_apply_hle_boot_state(s->machine) !=
             GBL_TIME_STATUS_OK) ||
        gbl_audio_capture_begin(s->machine, &s->capture, s->pcm,
                                plan->capture_capacity) !=
            GBL_TIME_STATUS_OK) {
        return false;
    }
    if (plan->poke != NULL) {
        plan->poke(s->machine);
    }
    /* The capacity is what the run is told; the arrays are always larger, so
     * a control that overruns it stays inside the test's storage. */
    s->trace = (gbl_trace_buffer){ s->records, plan->trace_capacity, 0u, 0u };
    return true;
}

static void side_close(side *s)
{
    if (s->machine != NULL) {
        gbl_machine_dispose(s->machine);
        free(s->machine);
        s->machine = NULL;
    }
}

static bool side_step(side *s, const scenario *plan, uint32_t flags,
                      gbl_run_result *result, uint64_t *fast_units)
{
    const gbl_run_options options = {
        plan->unit_budget, 1u, plan->categories,
        plan->categories != 0u ? &s->trace : NULL
    };

    s->trace.count = 0u;
    return gbl_cpu_run_audio_path(
               s->machine, &options, result,
               plan->capture ? &s->capture : NULL,
               plan->capture ? s->staging : NULL,
               plan->capture ? sizeof(s->staging) : 0u,
               plan->capture ? GBL_AUDIO_MAX_CAPTURE_CYCLES : 0u, flags,
               fast_units) == GBL_RUN_STATUS_OK;
}

/* Returns true when some unit differs. admit 0 is the shipped path. */
static bool differs(const scenario *plan, uint32_t admit, uint64_t *units,
                    uint64_t *fast_units)
{
    static side a;
    static side b;
    bool different = false;
    uint64_t unit = 0u;

    memset(&a, 0, sizeof(a));
    memset(&b, 0, sizeof(b));
    *fast_units = 0u;
    if (!side_open(&a, plan) || !side_open(&b, plan)) {
        CHECK(false && "differential setup");
        side_close(&a);
        side_close(&b);
        *units = 0u;
        return false;
    }
    for (unit = 0u; unit < plan->units && !different; ++unit) {
        gbl_run_result left = { 0 };
        gbl_run_result right = { 0 };
        size_t index;

        CHECK(side_step(&a, plan, admit, &left, fast_units));
        CHECK(side_step(&b, plan, GBL_CPU_PATH_SLOW, &right, NULL));
        different = !same_result(&left, &right) ||
                    !same_machine(a.machine, b.machine) ||
                    a.trace.count != b.trace.count ||
                    a.capture.bytes_written != b.capture.bytes_written ||
                    memcmp(a.pcm, b.pcm, a.capture.bytes_written) != 0 ||
                    (unit % 1024u == 0u &&
                     !same_checkpoint(a.machine, b.machine));
        for (index = 0u; !different && index < a.trace.count; ++index) {
            different = !same_record(&a.records[index], &b.records[index]);
        }
        if (left.reason != GBL_RUN_REASON_UNIT_LIMIT) {
            printf("stop reason %d time %d at pc %08x after %llu cycles %llu\n",
                   left.reason, left.time_refusal_status,
                   a.machine->cpu.execution_address, (unsigned long long)unit,
                   (unsigned long long)a.machine->master_cycles);
            ++unit;
            break;
        }
    }
    *units = unit;
    different = different || !same_checkpoint(a.machine, b.machine);
    last_heard = false;
    for (unit = 0u; unit < a.capture.bytes_written; ++unit) {
        last_heard = last_heard || a.pcm[unit] != 0u;
    }
    last_drew = a.machine->ppu.frame_epoch != 0u;
    side_close(&a);
    side_close(&b);
    return different;
}

/* --- Programs --- */

static void emit(program *p, uint32_t word)
{
    size_t lane;

    for (lane = 0u; lane < 4u; ++lane) {
        p->rom[p->at + lane] = (uint8_t)(word >> (8u * lane));
    }
    p->at += 4u;
}

static void branch_to(program *p, uint32_t opcode, size_t target)
{
    emit(p, opcode | ((uint32_t)(((int64_t)target - (int64_t)p->at - 8) / 4) &
                      UINT32_C(0x00FFFFFF)));
}

/* r0 I/O, r1 EWRAM, r2 IWRAM, r3 VRAM, r4 PRAM, r8 ROM, sp IWRAM. */
static void begin(program *p)
{
    memset(p, 0, sizeof(*p));
    emit(p, UINT32_C(0xE3A00301)); /* mov r0,#0x04000000 */
    emit(p, UINT32_C(0xE3A01402)); /* mov r1,#0x02000000 */
    emit(p, UINT32_C(0xE3A02403)); /* mov r2,#0x03000000 */
    emit(p, UINT32_C(0xE3A03406)); /* mov r3,#0x06000000 */
    emit(p, UINT32_C(0xE3A04405)); /* mov r4,#0x05000000 */
    emit(p, UINT32_C(0xE3A08302)); /* mov r8,#0x08000000 */
    emit(p, UINT32_C(0xE282DC7E)); /* add sp,r2,#0x7E00 */
}

/* Sound on with one PSG tone, mode 3, and timer 0 overflowing with its IRQ
 * flag, so PCM is not silent and events keep falling between units. */
static void start_devices(program *p)
{
    emit(p, UINT32_C(0xE3A05080)); /* mov r5,#0x80 */
    emit(p, UINT32_C(0xE1C058B4)); /* strh r5,[r0,#0x84] */
    emit(p, UINT32_C(0xE3A05C77)); /* mov r5,#0x7700 */
    emit(p, UINT32_C(0xE2855077)); /* add r5,r5,#0x77 */
    emit(p, UINT32_C(0xE1C058B0)); /* strh r5,[r0,#0x80] */
    emit(p, UINT32_C(0xE3A05CF0)); /* mov r5,#0xF000 */
    emit(p, UINT32_C(0xE2855080)); /* add r5,r5,#0x80 */
    emit(p, UINT32_C(0xE1C056B2)); /* strh r5,[r0,#0x62] */
    emit(p, UINT32_C(0xE3A05C87)); /* mov r5,#0x8700 */
    emit(p, UINT32_C(0xE1C056B4)); /* strh r5,[r0,#0x64] */
    emit(p, UINT32_C(0xE3A05C04)); /* mov r5,#0x400 */
    emit(p, UINT32_C(0xE2855003)); /* add r5,r5,#3 */
    emit(p, UINT32_C(0xE5805000)); /* str r5,[r0] */
    emit(p, UINT32_C(0xE3A058C1)); /* mov r5,#0x00C10000 */
    emit(p, UINT32_C(0xE2855CFD)); /* add r5,r5,#0xFD00 */
    emit(p, UINT32_C(0xE5805100)); /* str r5,[r0,#0x100] */
}

/* Every admitted shape and each neighbouring refusal, in a loop. */
static void make_loop(program *p)
{
    size_t loop;
    size_t call;

    begin(p);
    start_devices(p);
    loop = p->at;
    emit(p, UINT32_C(0xE2866001)); /* add r6,r6,#1 */
    emit(p, UINT32_C(0xE5816000)); /* str r6,[r1] */
    emit(p, UINT32_C(0xE5917000)); /* ldr r7,[r1] */
    emit(p, UINT32_C(0xE5C26005)); /* strb r6,[r2,#5] */
    emit(p, UINT32_C(0xE1C260B8)); /* strh r6,[r2,#8] */
    emit(p, UINT32_C(0xE1D270F4)); /* ldrsh r7,[r2,#4] */
    emit(p, UINT32_C(0xE0070796)); /* mul r7,r6,r7 */
    emit(p, UINT32_C(0xE1D090B6)); /* ldrh r9,[r0,#6]: VCOUNT */
    emit(p, UINT32_C(0xE5909100)); /* ldr r9,[r0,#0x100]: timer 0 */
    emit(p, UINT32_C(0xE5909084)); /* ldr r9,[r0,#0x84]: sound status */
    emit(p, UINT32_C(0xE5909090)); /* ldr r9,[r0,#0x90]: wave RAM */
    emit(p, UINT32_C(0xE59090B8)); /* ldr r9,[r0,#0xB8]: DMA0 control */
    emit(p, UINT32_C(0xE5909130)); /* ldr r9,[r0,#0x130]: keys */
    emit(p, UINT32_C(0xE5909200)); /* ldr r9,[r0,#0x200]: IE and IF */
    emit(p, UINT32_C(0xE5939000)); /* ldr r9,[r3]: VRAM */
    emit(p, UINT32_C(0xE1D490B2)); /* ldrh r9,[r4,#2]: PRAM */
    emit(p, UINT32_C(0xE5989010)); /* ldr r9,[r8,#0x10]: ROM */
    emit(p, UINT32_C(0xE3A0A201)); /* mov r10,#0x10000000 */
    emit(p, UINT32_C(0xE59A9000)); /* ldr r9,[r10]: unmapped, open bus */
    emit(p, UINT32_C(0xE3A0A000)); /* mov r10,#0 */
    emit(p, UINT32_C(0xE59A9000)); /* ldr r9,[r10]: absent BIOS */
    emit(p, UINT32_C(0xE8A200C0)); /* stmia r2!,{r6,r7} */
    emit(p, UINT32_C(0xE9321800)); /* ldmdb r2!,{r11,r12} */
    emit(p, UINT32_C(0xE92D00C0)); /* push {r6,r7} */
    emit(p, UINT32_C(0xE8BD00C0)); /* pop {r6,r7} */
    emit(p, UINT32_C(0xE5836040)); /* str r6,[r3,#0x40]: video write */
    emit(p, UINT32_C(0xE5806010)); /* str r6,[r0,#0x10]: I/O write */
    call = p->at;
    emit(p, 0u); /* bl subroutine */
    branch_to(p, UINT32_C(0xEA000000), loop);
    {
        const size_t subroutine = p->at;
        const size_t end = p->at;

        p->at = call;
        branch_to(p, UINT32_C(0xEB000000), subroutine);
        p->at = end;
    }
    emit(p, UINT32_C(0xE92D4000)); /* push {lr} */
    emit(p, UINT32_C(0xE0266000)); /* eor r6,r6,r0 */
    emit(p, UINT32_C(0xE8BD8000)); /* pop {pc}: a loaded refill target */
}

static uint32_t next_random(uint32_t *state)
{
    *state ^= *state << 13u;
    *state ^= *state >> 17u;
    *state ^= *state << 5u;
    return *state;
}

/* A seeded stream of conditional data processing and transfers. Stores go to
 * work RAM, with one in 32 to VRAM or an I/O scroll register. */
static void make_stream(program *p, uint32_t seed)
{
    uint32_t state = seed;
    size_t loop;
    size_t count;

    begin(p);
    start_devices(p);
    loop = p->at;
    for (count = 0u; count < 600u; ++count) {
        const uint32_t pick = next_random(&state);
        const uint32_t bits = next_random(&state);
        const uint32_t cond =
            (bits & 3u) == 0u ? (bits >> 4u) % 14u : 14u;
        const uint32_t rd = 5u + (bits >> 8u) % 3u;
        const uint32_t rn = 5u + (bits >> 10u) % 3u;
        uint32_t word;

        if (pick % 4u < 2u) {
            const uint32_t opcode = (bits >> 12u) & 15u;
            const uint32_t flags =
                opcode >= 8u && opcode <= 11u ? 1u : (bits >> 16u) & 1u;

            /* Compares name no destination and moves no first operand. */
            const bool compare = opcode >= 8u && opcode <= 11u;
            const bool move = opcode == 13u || opcode == 15u;

            word = UINT32_C(0x02000000) | (opcode << 21u) | (flags << 20u) |
                   ((move ? 0u : rn) << 16u) | ((compare ? 0u : rd) << 12u) |
                   ((bits >> 20u) & 0xFFFu);
            if ((pick & 0x100u) != 0u) {
                /* Register operand with an immediate shift. */
                word = (word & UINT32_C(0xFDFFF000)) | rn |
                       ((bits >> 24u) & 0x60u) | ((bits >> 3u) & 0xF80u);
            }
        } else if (pick % 4u == 2u) {
            /* Load: word or byte from RAM, video memory, I/O or ROM. */
            static const uint32_t bases[6] = { 0u, 1u, 2u, 3u, 4u, 8u };
            const uint32_t base = bases[(pick >> 8u) % 6u];
            const uint32_t offset =
                base == 0u ? (pick >> 12u) % 0x210u
                           : (pick >> 12u) % 0x400u;

            word = UINT32_C(0x05900000) | (((pick >> 24u) & 1u) << 22u) |
                   (base << 16u) | (rd << 12u) | offset;
        } else {
            const uint32_t route = (pick >> 8u) % 32u;
            const uint32_t base = route == 0u ? 3u
                                  : route == 1u ? 0u
                                                : 1u + (route & 1u);
            const uint32_t offset = route == 1u
                                        ? 0x10u
                                        : (pick >> 16u) % 0x400u;

            word = UINT32_C(0x05800000) | (((pick >> 30u) & 1u) << 22u) |
                   (base << 16u) | (rd << 12u) | offset;
        }
        emit(p, word | (cond << 28u));
    }
    branch_to(p, UINT32_C(0xEA000000), loop);
}

/* HLE service units and asynchronous entry and return between direct ones. */
static void make_services(program *p)
{
    size_t loop;
    size_t handler;
    size_t patch;

    begin(p);
    emit(p, UINT32_C(0xE321F01F)); /* msr cpsr_c,#0x1F: unmask IRQ */
    emit(p, UINT32_C(0xE3A05008)); /* mov r5,#8 */
    emit(p, UINT32_C(0xE1C050B4)); /* strh r5,[r0,#4]: VBlank IRQ */
    emit(p, UINT32_C(0xE2809C02)); /* add r9,r0,#0x200 */
    emit(p, UINT32_C(0xE3A05001)); /* mov r5,#1 */
    emit(p, UINT32_C(0xE1C950B0)); /* strh r5,[r9]: IE */
    emit(p, UINT32_C(0xE1C950B8)); /* strh r5,[r9,#8]: IME */
    patch = p->at;
    emit(p, 0u); /* add r5,r8,#handler */
    emit(p, UINT32_C(0xE2829C7F)); /* add r9,r2,#0x7F00 */
    emit(p, UINT32_C(0xE58950FC)); /* str r5,[r9,#0xFC]: handler pointer */
    loop = p->at;
    emit(p, UINT32_C(0xE3A00064)); /* mov r0,#100 */
    emit(p, UINT32_C(0xE3A01007)); /* mov r1,#7 */
    emit(p, UINT32_C(0xEF060000)); /* swi Div */
    emit(p, UINT32_C(0xE3A00302)); /* mov r0,#0x08000000 */
    emit(p, UINT32_C(0xE3A01402)); /* mov r1,#0x02000000 */
    emit(p, UINT32_C(0xE3A02008)); /* mov r2,#8 halfwords */
    emit(p, UINT32_C(0xEF0B0000)); /* swi CpuSet */
    emit(p, UINT32_C(0xE3A02403)); /* mov r2,#0x03000000 */
    emit(p, UINT32_C(0xE5913000)); /* ldr r3,[r1] */
    emit(p, UINT32_C(0xEF050000)); /* swi VBlankIntrWait */
    branch_to(p, UINT32_C(0xEA000000), loop);
    handler = p->at;
    emit(p, UINT32_C(0xE3A00301)); /* mov r0,#0x04000000 */
    emit(p, UINT32_C(0xE2800C02)); /* add r0,r0,#0x200 */
    emit(p, UINT32_C(0xE3A01001)); /* mov r1,#1 */
    emit(p, UINT32_C(0xE1C010B2)); /* strh r1,[r0,#2]: ack */
    emit(p, UINT32_C(0xE3A02403)); /* mov r2,#0x03000000 */
    emit(p, UINT32_C(0xE2822C7F)); /* add r2,r2,#0x7F00 */
    emit(p, UINT32_C(0xE1C21FB8)); /* strh r1,[r2,#0xF8]: BIOS flags */
    emit(p, UINT32_C(0xE12FFF1E)); /* bx lr */
    {
        const size_t end = p->at;

        p->at = patch;
        emit(p, UINT32_C(0xE2885000) | (uint32_t)handler);
        p->at = end;
    }
}

static scenario plain(const program *p, uint64_t units)
{
    scenario plan = { 0 };

    plan.rom = p->rom;
    plan.rom_length = sizeof(p->rom);
    plan.units = units;
    plan.unit_budget = 100000u;
    plan.capture = true;
    plan.capture_capacity = PCM_BYTES;
    plan.categories = GBL_TRACE_CATEGORY_MASK;
    plan.trace_capacity = TRACE_RECORDS;
    return plan;
}

static void expect_same(const char *name, const scenario *plan,
                        uint64_t minimum_fast_percent)
{
    uint64_t units;
    uint64_t fast;
    const bool different = differs(plan, 0u, &units, &fast);

    printf("same %s: %llu units, %llu direct\n", name,
           (unsigned long long)units, (unsigned long long)fast);
    CHECK(!different);
    CHECK(units > 0u && fast * 100u >= units * minimum_fast_percent);
}

/* The waived rule must be the only thing between the two runs. */
static void expect_caught(const char *rule, const scenario *plan,
                          uint32_t admit)
{
    uint64_t units;
    uint64_t fast;
    const bool control = differs(plan, admit, &units, &fast);
    const unsigned long long at = units;
    const bool clean = !differs(plan, 0u, &units, &fast);

    printf("control %s: %s at unit %llu\n", rule,
           control ? "caught" : "MISSED", at);
    CHECK(control);
    CHECK(clean);
}

static void poke_interrupt_enable(gbl_machine *machine)
{
    machine->interrupt_enable = UINT16_C(0x8001);
}

static void run_controls(void)
{
    static program p;
    scenario plan;

    begin(&p);
    emit(&p, UINT32_C(0xE1A00008)); /* mov r0,r8 */
    emit(&p, UINT32_C(0xE3A02008)); /* mov r2,#8 */
    emit(&p, UINT32_C(0xEF0B0000)); /* swi CpuSet */
    emit(&p, UINT32_C(0xEAFFFFFE));
    plan = plain(&p, 24u);
    plan.hle_services = GBL_HLE_SERVICE_CPUSET;
    expect_caught("unit kind", &plan, GBL_CPU_PATH_ADMIT_KIND);

    begin(&p);
    emit(&p, UINT32_C(0xE59FF000)); /* ldr pc,[pc] */
    emit(&p, 0u);
    emit(&p, UINT32_C(0x08000028)); /* the literal it loads */
    emit(&p, UINT32_C(0xEAFFFFFE));
    plan = plain(&p, 24u);
    expect_caught("loaded refill target", &plan,
                  GBL_CPU_PATH_ADMIT_RESULT_FETCH);

    begin(&p);
    emit(&p, UINT32_C(0xE5816000)); /* str r6,[r1] */
    emit(&p, UINT32_C(0xEAFFFFFE));
    plan = plain(&p, 24u);
    plan.poke = poke_interrupt_enable;
    expect_caught("normalized state", &plan, GBL_CPU_PATH_ADMIT_STATE);

    begin(&p);
    emit(&p, UINT32_C(0xE3A05001)); /* mov r5,#1 */
    emit(&p, UINT32_C(0xE5805200)); /* str r5,[r0,#0x200]: IE */
    emit(&p, UINT32_C(0xEAFFFFFE));
    plan = plain(&p, 24u);
    expect_caught("I/O write", &plan, GBL_CPU_PATH_ADMIT_WRITE);

    begin(&p);
    emit(&p, UINT32_C(0xE3A07001)); /* mov r7,#1 */
    emit(&p, UINT32_C(0xE5837000)); /* str r7,[r3]: VRAM */
    emit(&p, UINT32_C(0xEAFFFFFE));
    plan = plain(&p, 24u);
    expect_caught("video write", &plan, GBL_CPU_PATH_ADMIT_WRITE);

    begin(&p);
    emit(&p, UINT32_C(0xEAFFFFFE));
    plan = plain(&p, 24u);
    plan.unit_budget = 1u;
    expect_caught("cycle budget", &plan, GBL_CPU_PATH_ADMIT_BUDGET);
    plan.unit_budget = 100000u;
    plan.trace_capacity = 0u;
    expect_caught("trace room", &plan, GBL_CPU_PATH_ADMIT_TRACE);
    plan = plain(&p, 400u);
    plan.capture_capacity = 0u;
    expect_caught("audio room", &plan, GBL_CPU_PATH_ADMIT_AUDIO);

    begin(&p);
    start_devices(&p);
    emit(&p, UINT32_C(0xEAFFFFFE));
    plan = plain(&p, 400u);
    expect_caught("due event", &plan, GBL_CPU_PATH_ADMIT_EVENT);

    /* The direct path must advance from the eligibility quote. A stale carried
     * cycle is invisible unless execution consumes it. */
    make_loop(&p);
    plan = plain(&p, 1000u);
    expect_caught("carried quote", &plan, GBL_CPU_PATH_STALE_QUOTE);

    /* A seeded per-unit record difference must fail the identical-hash proof,
     * and the clean run on the same scenario must not differ. */
    begin(&p);
    emit(&p, UINT32_C(0xE2866001)); /* add r6,r6,#1 */
    emit(&p, UINT32_C(0xE5816000)); /* str r6,[r1] */
    emit(&p, UINT32_C(0xEAFFFFFE)); /* b . */
    plan = plain(&p, 24u);
    expect_caught("seeded per-unit record", &plan,
                  GBL_CPU_PATH_SEED_DIFFERENCE);
}

int main(int argc, char **argv)
{
    static program p;
    static uint8_t image[1u << 20];
    scenario plan;
    uint32_t seed;
    int argument;

    make_loop(&p);
    plan = plain(&p, 6000u);
    expect_same("loop with trace", &plan, 70u);
    /* Long enough for a frame of PPU events and video rows. */
    plan = plain(&p, 45000u);
    plan.categories = 0u;
    expect_same("loop over a frame", &plan, 70u);
    CHECK(last_heard && last_drew);
    plan.capture = false;
    expect_same("loop without capture", &plan, 70u);
    for (seed = 1u; seed <= 4u; ++seed) {
        make_stream(&p, seed * UINT32_C(0x9E3779B9));
        plan = plain(&p, 3000u);
        expect_same("generated stream", &plan, 70u);
    }
    make_services(&p);
    plan = plain(&p, 4000u);
    plan.categories = 0u;
    plan.unit_budget = 400000u;
    plan.hle_services = GBL_HLE_SERVICE_DIV | GBL_HLE_SERVICE_CPUSET |
                        GBL_HLE_SERVICE_IRQ | GBL_HLE_SERVICE_VBLANKINTRWAIT;
    expect_same("services", &plan, 50u);

    for (argument = 1; argument < argc; ++argument) {
        FILE *file = fopen(argv[argument], "rb");
        size_t length = 0u;

        if (file != NULL) {
            length = fread(image, 1u, sizeof(image), file);
            fclose(file);
        }
        CHECK(length > 0u);
        if (length > 0u) {
            plan = plain(&p, 3000u);
            plan.rom = image;
            plan.rom_length = length;
            expect_same(argv[argument], &plan, 0u);
        }
    }

    run_controls();
    return CHECK_DONE();
}
