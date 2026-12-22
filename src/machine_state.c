#include "machine_state.h"

#include "audio_internal.h"

#include <limits.h>
#include <stdint.h>

typedef enum gbl_checkpoint_wire_mode {
    GBL_CHECKPOINT_MEASURE = 0,
    GBL_CHECKPOINT_ENCODE = 1,
    GBL_CHECKPOINT_DECODE = 2
} gbl_checkpoint_wire_mode;

typedef struct gbl_checkpoint_wire {
    uint8_t *output;
    const uint8_t *input;
    size_t capacity;
    size_t offset;
    gbl_checkpoint_wire_mode mode;
    bool valid;
} gbl_checkpoint_wire;

/* Measurement does not write this object. The decoder uses it to reset a
 * staging machine, including fields that have no wire representation. */
static gbl_machine checkpoint_zero_machine;

static void wire_bytes(gbl_checkpoint_wire *wire, uint8_t *bytes,
                       size_t count)
{
    if (!wire->valid || count > SIZE_MAX - wire->offset) {
        wire->valid = false;
        return;
    }
    if (wire->mode != GBL_CHECKPOINT_MEASURE &&
        (wire->offset > wire->capacity ||
         count > wire->capacity - wire->offset)) {
        wire->valid = false;
        return;
    }
    if (wire->mode == GBL_CHECKPOINT_ENCODE) {
        for (size_t index = 0u; index < count; ++index) {
            wire->output[wire->offset + index] = bytes[index];
        }
    } else if (wire->mode == GBL_CHECKPOINT_DECODE) {
        for (size_t index = 0u; index < count; ++index) {
            bytes[index] = wire->input[wire->offset + index];
        }
    }
    wire->offset += count;
}

static void wire_u8(gbl_checkpoint_wire *wire, uint8_t *value)
{
    wire_bytes(wire, value, 1u);
}

static void wire_u16(gbl_checkpoint_wire *wire, uint16_t *value)
{
    uint8_t bytes[2] = {0u, 0u};

    if (wire->mode == GBL_CHECKPOINT_ENCODE) {
        bytes[0] = (uint8_t)(*value & UINT16_C(0x00FF));
        bytes[1] = (uint8_t)(*value >> 8u);
    }
    wire_bytes(wire, bytes, sizeof bytes);
    if (wire->mode == GBL_CHECKPOINT_DECODE && wire->valid) {
        *value = (uint16_t)((uint16_t)bytes[0] |
                            ((uint16_t)bytes[1] << 8u));
    }
}

static void wire_u32(gbl_checkpoint_wire *wire, uint32_t *value)
{
    uint8_t bytes[4] = {0u, 0u, 0u, 0u};

    if (wire->mode == GBL_CHECKPOINT_ENCODE) {
        bytes[0] = (uint8_t)(*value & UINT32_C(0x000000FF));
        bytes[1] = (uint8_t)((*value >> 8u) & UINT32_C(0xFF));
        bytes[2] = (uint8_t)((*value >> 16u) & UINT32_C(0xFF));
        bytes[3] = (uint8_t)(*value >> 24u);
    }
    wire_bytes(wire, bytes, sizeof bytes);
    if (wire->mode == GBL_CHECKPOINT_DECODE && wire->valid) {
        *value = (uint32_t)bytes[0] | ((uint32_t)bytes[1] << 8u) |
                 ((uint32_t)bytes[2] << 16u) |
                 ((uint32_t)bytes[3] << 24u);
    }
}

static void wire_u64(gbl_checkpoint_wire *wire, uint64_t *value)
{
    uint8_t bytes[8] = {0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u};
    size_t index;

    if (wire->mode == GBL_CHECKPOINT_ENCODE) {
        for (index = 0u; index < sizeof bytes; ++index) {
            bytes[index] = (uint8_t)(*value >> (index * 8u));
        }
    }
    wire_bytes(wire, bytes, sizeof bytes);
    if (wire->mode == GBL_CHECKPOINT_DECODE && wire->valid) {
        *value = 0u;
        for (index = 0u; index < sizeof bytes; ++index) {
            *value |= (uint64_t)bytes[index] << (index * 8u);
        }
    }
}

static void wire_bool(gbl_checkpoint_wire *wire, bool *value)
{
    uint8_t encoded = *value ? UINT8_C(1) : UINT8_C(0);

    wire_u8(wire, &encoded);
    if (wire->mode == GBL_CHECKPOINT_DECODE && wire->valid) {
        if (encoded > UINT8_C(1)) {
            wire->valid = false;
        } else {
            *value = encoded != 0u;
        }
    }
}

static void wire_i8(gbl_checkpoint_wire *wire, int8_t *value)
{
    uint8_t encoded = (uint8_t)*value;

    wire_u8(wire, &encoded);
    if (wire->mode == GBL_CHECKPOINT_DECODE && wire->valid) {
        *value = encoded <= INT8_MAX
                     ? (int8_t)encoded
                     : (int8_t)(-(int16_t)(UINT16_C(256) - encoded));
    }
}

static void wire_i16(gbl_checkpoint_wire *wire, int16_t *value)
{
    uint16_t encoded = (uint16_t)*value;

    wire_u16(wire, &encoded);
    if (wire->mode == GBL_CHECKPOINT_DECODE && wire->valid) {
        *value = encoded <= INT16_MAX
                     ? (int16_t)encoded
                     : (int16_t)(-(int32_t)(UINT32_C(65536) - encoded));
    }
}

static void wire_count(gbl_checkpoint_wire *wire, size_t *value,
                       size_t maximum)
{
    uint32_t encoded = 0u;

    if (wire->mode != GBL_CHECKPOINT_DECODE) {
        if (*value > maximum || *value > UINT32_MAX) {
            wire->valid = false;
            return;
        }
        encoded = (uint32_t)*value;
    }
    wire_u32(wire, &encoded);
    if (wire->mode == GBL_CHECKPOINT_DECODE && wire->valid) {
        if ((size_t)encoded > maximum) {
            wire->valid = false;
        } else {
            *value = (size_t)encoded;
        }
    }
}

#define W8(value) wire_u8(wire, &(value))
#define W16(value) wire_u16(wire, &(value))
#define W32(value) wire_u32(wire, &(value))
#define W64(value) wire_u64(wire, &(value))
#define WB(value) wire_bool(wire, &(value))
#define WI8(value) wire_i8(wire, &(value))
#define WI16(value) wire_i16(wire, &(value))
#define WENUM_MAX(type, value, maximum)                                       \
    do {                                                                      \
        uint32_t gbl_wire_enum_value = (uint32_t)(value);                     \
        wire_u32(wire, &gbl_wire_enum_value);                                 \
        if (wire->mode == GBL_CHECKPOINT_DECODE && wire->valid) {             \
            if (gbl_wire_enum_value > (uint32_t)(maximum)) {                  \
                wire->valid = false;                                          \
            } else {                                                          \
            (value) = (type)gbl_wire_enum_value;                              \
            }                                                                 \
        }                                                                     \
    } while (0)

static void walk_audio(gbl_checkpoint_wire *wire, gbl_audio_state *audio)
{
    size_t index;

    W64(audio->cycle_anchor);
    W16(audio->soundbias);
    for (index = 0u; index < 19u; ++index) W16(audio->registers[index]);
    W8(audio->active_channels);
    for (index = 0u; index < 2u; ++index) W32(audio->square_phase[index]);
    for (index = 0u; index < 4u; ++index) W8(audio->channel_volume[index]);
    for (index = 0u; index < 2u; ++index) WB(audio->square_high[index]);
    for (index = 0u; index < 4u; ++index) W16(audio->length_remaining[index]);
    for (index = 0u; index < 4u; ++index) W8(audio->envelope_period[index]);
    for (index = 0u; index < 4u; ++index) W8(audio->envelope_timer[index]);
    for (index = 0u; index < 4u; ++index) WB(audio->envelope_increase[index]);
    W16(audio->sweep_frequency);
    W8(audio->sweep_period);
    W8(audio->sweep_timer);
    W8(audio->sweep_shift);
    WB(audio->sweep_decrease);
    W16(audio->noise_lfsr);
    W32(audio->noise_cycle_remainder);
    wire_bytes(wire, &audio->wave_ram[0][0], sizeof audio->wave_ram);
    W8(audio->wave_phase);
    W32(audio->wave_cycle_remainder);
    for (index = 0u; index < GBL_AUDIO_FIFO_COUNT; ++index) {
        gbl_audio_fifo_state *fifo = &audio->fifo[index];
        size_t byte_index;

        for (byte_index = 0u; byte_index < sizeof fifo->bytes; ++byte_index) {
            uint8_t unused_zero = 0u;
            const uint8_t ring_distance = (uint8_t)(
                (byte_index + GBL_AUDIO_FIFO_CAPACITY - fifo->read_cursor) &
                (GBL_AUDIO_FIFO_CAPACITY - 1u));

            if (wire->mode == GBL_CHECKPOINT_ENCODE &&
                ring_distance >= fifo->count) {
                wire_u8(wire, &unused_zero);
            } else {
                wire_u8(wire, &fifo->bytes[byte_index]);
            }
        }
        W8(fifo->read_cursor);
        W8(fifo->write_cursor);
        W8(fifo->count);
        WI8(fifo->sample);
    }
}

static void walk_affine(gbl_checkpoint_wire *wire,
                        gbl_ppu_affine_state *affine)
{
    WI16(affine->pa);
    WI16(affine->pb);
    WI16(affine->pc);
    WI16(affine->pd);
    W32(affine->programmed_reference_x);
    W32(affine->programmed_reference_y);
    W32(affine->origin_x);
    W32(affine->origin_y);
    WB(affine->origin_valid);
    WB(affine->hblank_y_suppressed);
}

static void walk_ppu(gbl_checkpoint_wire *wire,
                     gbl_ppu_timing_state *ppu)
{
    size_t index;

    W64(ppu->line_origin);
    W64(ppu->generation);
    W64(ppu->frame_epoch);
    W64(ppu->capture_epoch);
    W16(ppu->line);
    W16(ppu->scheduled_line);
    W16(ppu->dispcnt);
    W16(ppu->dispstat);
    W16(ppu->compare);
    W16(ppu->captured_rows);
    W32(ppu->unsupported_register_bytes);
    wire_bytes(wire, ppu->render_register_bytes,
               sizeof ppu->render_register_bytes);
    wire_bytes(wire, ppu->bg_register_bytes, sizeof ppu->bg_register_bytes);
    wire_bytes(wire, ppu->window_register_bytes,
               sizeof ppu->window_register_bytes);
    for (index = 0u; index < GBL_PPU_AFFINE_BACKGROUND_COUNT; ++index) {
        walk_affine(wire, &ppu->affine[index]);
    }
    WENUM_MAX(gbl_video_capture_state, ppu->capture_state,
              GBL_VIDEO_CAPTURE_VALID);
    WENUM_MAX(gbl_video_invalid_reason, ppu->capture_reason,
              GBL_VIDEO_INVALID_REASON_BG2_TRANSFORM_UNMODELED);
    WB(ppu->next_boundary_hblank);
    WB(ppu->frame_started);
    wire_bytes(wire, ppu->row_coverage, sizeof ppu->row_coverage);
}

static void walk_event(gbl_checkpoint_wire *wire, gbl_event *event)
{
    W64(event->cycle);
    W64(event->sequence);
    W64(event->generation);
    W8(event->priority);
    W8(event->kind);
    W8(event->timer_index);
    W8(event->dma_channel);
    WB(event->live);
    W16(event->input_index);
}

static void walk_timer(gbl_checkpoint_wire *wire, gbl_timer_state *timer)
{
    W16(timer->reload);
    W16(timer->counter);
    W16(timer->divisor);
    W16(timer->phase);
    W64(timer->anchor_cycle);
    W64(timer->generation);
    WB(timer->enabled);
    WB(timer->irq_enabled);
    WB(timer->cascade);
}

static void walk_dma_channel(gbl_checkpoint_wire *wire,
                             gbl_dma_channel_state *channel)
{
    W32(channel->source_address);
    W32(channel->destination_address);
    W32(channel->current_source);
    W32(channel->current_destination);
    W32(channel->read_latch);
    W64(channel->completed_units);
    W64(channel->generation);
    W64(channel->trigger_cycle);
    WENUM_MAX(gbl_dma_trigger_origin, channel->trigger_origin,
              GBL_DMA_TRIGGER_ORIGIN_SOUND_FIFO_B);
    WENUM_MAX(gbl_dma_dispute_id, channel->trigger_dispute,
              GBL_DMA_DISPUTE_HBLANK_FLAG_EDGE);
    W16(channel->count);
    W16(channel->control);
    W32(channel->remaining);
    WB(channel->pending);
    WB(channel->armed);
    WB(channel->active);
    WB(channel->startup_complete);
}

static void walk_cpu_exception(gbl_checkpoint_wire *wire,
                               gbl_cpu_last_exception *exception)
{
    WENUM_MAX(gbl_exception_kind, exception->kind,
              GBL_EXCEPTION_COPROCESSOR);
    W32(exception->current_address);
    W32(exception->next_address);
    W32(exception->fault_address);
    WB(exception->thumb_state);
}

static void walk_cpu_irq_observation(gbl_checkpoint_wire *wire,
                                     gbl_cpu_irq_observation *observation)
{
    W64(observation->sample_cycle);
    W64(observation->entry_cycle);
    W64(observation->entry_internal_cycles);
    W32(observation->cpsr);
    W32(observation->next_instruction_address);
    W32(observation->following_instruction_address);
    W16(observation->interrupt_flags);
    W16(observation->interrupt_enable);
    W16(observation->eligible_sources);
    W16(observation->interrupt_master_enable);
    WB(observation->sampled);
    WB(observation->eligible);
    WB(observation->master_enabled);
    WB(observation->cpu_masked);
    WB(observation->accepted);
    WB(observation->entered);
}

static void walk_cpu_pipeline(gbl_checkpoint_wire *wire,
                              gbl_cpu_pipeline_entry *entry)
{
    W32(entry->address);
    W32(entry->opcode);
    W8(entry->width);
    WB(entry->valid);
}

static void walk_cpu(gbl_checkpoint_wire *wire, gbl_cpu_state *cpu)
{
    size_t index;

    for (index = 0u; index < 8u; ++index) W32(cpu->r0_7[index]);
    for (index = 0u; index < 7u; ++index) W32(cpu->usr_r8_14[index]);
    for (index = 0u; index < 7u; ++index) W32(cpu->fiq_r8_14[index]);
    for (index = 0u; index < 2u; ++index) W32(cpu->irq_r13_14[index]);
    for (index = 0u; index < 2u; ++index) W32(cpu->svc_r13_14[index]);
    for (index = 0u; index < 2u; ++index) W32(cpu->abt_r13_14[index]);
    for (index = 0u; index < 2u; ++index) W32(cpu->und_r13_14[index]);
    for (index = 0u; index < 5u; ++index) W32(cpu->spsr[index]);
    W32(cpu->cpsr);
    W32(cpu->execution_address);
    for (index = 0u; index < 2u; ++index) {
        walk_cpu_pipeline(wire, &cpu->pipeline[index]);
    }
    WB(cpu->next_fetch_sequential);
    WB(cpu->force_nonsequential_fetch);
    W64(cpu->retired_instructions);
    WB(cpu->stopped);
    WENUM_MAX(gbl_cpu_stop_reason, cpu->stop_reason,
              GBL_CPU_STOP_HLE_HUFF_GUARD);
    walk_cpu_exception(wire, &cpu->last_exception);
    walk_cpu_irq_observation(wire, &cpu->irq_observation);
    WB(cpu->irq_trampoline_active);
    W32(cpu->irq_frame_base);
    W32(cpu->irq_return_address);
    WB(cpu->intrwait_active);
    W16(cpu->intrwait_flags);
}

static void walk_machine(gbl_checkpoint_wire *wire, gbl_machine *machine)
{
    size_t index;

    W64(machine->master_cycles);
    W64(machine->next_event_sequence);
    WENUM_MAX(gbl_machine_power_state, machine->power_state,
              GBL_MACHINE_POWER_STOPPED);
    W32(machine->hle_service_mask);
    W32(machine->open_bus);
    W16(machine->dispcnt);
    W16(machine->interrupt_flags);
    W16(machine->interrupt_enable);
    W16(machine->interrupt_master_enable);
    W16(machine->waitcnt);
    WENUM_MAX(gbl_machine_bus_owner, machine->bus_owner,
              GBL_MACHINE_BUS_OWNER_DMA);
    W16(machine->pressed_keys);
    W16(machine->key_control);
    WB(machine->key_condition);
    WB(machine->key_irq_condition);
    wire_count(wire, &machine->event_count, GBL_EVENT_CAPACITY);
    if (!wire->valid) return;
    for (index = 0u; index < GBL_EVENT_CAPACITY; ++index) {
        if (wire->mode == GBL_CHECKPOINT_ENCODE &&
            index >= machine->event_count) {
            gbl_event zero = { 0 };
            walk_event(wire, &zero);
        } else {
            walk_event(wire, &machine->events[index]);
        }
    }
    for (index = 0u; index < GBL_TIMER_COUNT; ++index) {
        walk_timer(wire, &machine->timers[index]);
    }
    W64(machine->input_generation);
    wire_count(wire, &machine->input_event_count,
               GBL_INPUT_EVENT_CAPACITY);
    if (!wire->valid) return;
    wire_count(wire, &machine->input_event_cursor,
               machine->input_event_count);
    if (!wire->valid) return;
    for (index = 0u; index < GBL_INPUT_EVENT_CAPACITY; ++index) {
        if (wire->mode == GBL_CHECKPOINT_ENCODE &&
            index >= machine->input_event_count) {
            gbl_input_event zero = { 0 };
            W64(zero.cycle);
            W16(zero.pressed_mask);
        } else {
            W64(machine->input_events[index].cycle);
            W16(machine->input_events[index].pressed_mask);
        }
    }
    walk_audio(wire, &machine->audio);
    walk_ppu(wire, &machine->ppu);
    W8(machine->dma_last_channel);
    W8(machine->dma_last_width);
    W32(machine->dma_last_source);
    W32(machine->dma_last_destination);
    WB(machine->dma_stream_valid);
    /* dma_transaction_active/dispatched are deliberately omitted. A published
     * checkpoint is only legal at an instruction/time-operation boundary. */
    for (index = 0u; index < GBL_DMA_CHANNEL_COUNT; ++index) {
        walk_dma_channel(wire, &machine->dma_channels[index]);
    }
    wire_bytes(wire, machine->ewram, sizeof machine->ewram);
    wire_bytes(wire, machine->iwram, sizeof machine->iwram);
    wire_bytes(wire, machine->pram, sizeof machine->pram);
    wire_bytes(wire, machine->vram, sizeof machine->vram);
    wire_bytes(wire, machine->video_frame, sizeof machine->video_frame);
    wire_bytes(wire, machine->oam, sizeof machine->oam);
    walk_cpu(wire, &machine->cpu);
}

#undef W8
#undef W16
#undef W32
#undef W64
#undef WB
#undef WI8
#undef WI16
#undef WENUM_MAX

static bool event_is_zero(const gbl_event *event)
{
    return event->cycle == 0u && event->sequence == 0u &&
           event->generation == 0u && event->priority == 0u &&
           event->kind == 0u && event->timer_index == 0u &&
           event->dma_channel == 0u && !event->live &&
           event->input_index == 0u;
}

static bool input_event_is_zero(const gbl_input_event *event)
{
    return event->cycle == 0u && event->pressed_mask == 0u;
}

static bool audio_padding_valid(const gbl_audio_state *audio)
{
    size_t fifo_index;

    for (fifo_index = 0u; fifo_index < GBL_AUDIO_FIFO_COUNT; ++fifo_index) {
        const gbl_audio_fifo_state *fifo = &audio->fifo[fifo_index];
        size_t byte_index;

        for (byte_index = 0u; byte_index < GBL_AUDIO_FIFO_CAPACITY;
             ++byte_index) {
            const uint8_t distance = (uint8_t)(
                (byte_index + GBL_AUDIO_FIFO_CAPACITY - fifo->read_cursor) &
                (GBL_AUDIO_FIFO_CAPACITY - 1u));
            if (distance >= fifo->count && fifo->bytes[byte_index] != 0u) {
                return false;
            }
        }
    }
    return true;
}

static bool cpu_mode_valid(uint32_t cpsr)
{
    switch (cpsr & UINT32_C(0x1F)) {
    case UINT32_C(0x10):
    case UINT32_C(0x11):
    case UINT32_C(0x12):
    case UINT32_C(0x13):
    case UINT32_C(0x17):
    case UINT32_C(0x1B):
    case UINT32_C(0x1F):
        return true;
    default:
        return false;
    }
}

static bool ppu_valid(const gbl_ppu_timing_state *ppu)
{
    size_t index;
    size_t covered_rows = 0u;

    if (ppu->generation == 0u || ppu->line >= GBL_PPU_TOTAL_LINES ||
        ppu->scheduled_line >= GBL_PPU_TOTAL_LINES ||
        ppu->captured_rows > GBL_PPU_VISIBLE_LINES ||
        (ppu->unsupported_register_bytes & UINT32_C(0xFF000000)) != 0u ||
        (uint32_t)ppu->capture_state > GBL_VIDEO_CAPTURE_VALID ||
        (uint32_t)ppu->capture_reason >
            GBL_VIDEO_INVALID_REASON_BG2_TRANSFORM_UNMODELED) {
        return false;
    }
    for (index = 0u; index < sizeof ppu->row_coverage; ++index) {
        uint8_t bits = ppu->row_coverage[index];
        while (bits != 0u) {
            covered_rows += (size_t)(bits & UINT8_C(1));
            bits = (uint8_t)(bits >> 1u);
        }
    }
    if (covered_rows != ppu->captured_rows ||
        (ppu->capture_state == GBL_VIDEO_CAPTURE_VALID &&
         ppu->captured_rows != GBL_PPU_VISIBLE_LINES)) {
        return false;
    }
    for (index = 0u; index < GBL_PPU_AFFINE_BACKGROUND_COUNT; ++index) {
        const gbl_ppu_affine_state *affine = &ppu->affine[index];
        if (affine->programmed_reference_x > UINT32_C(0x0FFFFFFF) ||
            affine->programmed_reference_y > UINT32_C(0x0FFFFFFF) ||
            affine->origin_x > UINT32_C(0x0FFFFFFF) ||
            affine->origin_y > UINT32_C(0x0FFFFFFF)) {
            return false;
        }
    }
    return true;
}

static bool dma_valid(const gbl_machine *machine)
{
    size_t index;

    if ((machine->dma_last_width != 0u && machine->dma_last_width != 2u &&
         machine->dma_last_width != 4u) ||
        machine->dma_last_channel >= GBL_DMA_CHANNEL_COUNT ||
        (machine->dma_stream_valid && machine->dma_last_width == 0u) ||
        machine->dma_transaction_active ||
        machine->dma_transaction_dispatched != 0u) {
        return false;
    }
    for (index = 0u; index < GBL_DMA_CHANNEL_COUNT; ++index) {
        const gbl_dma_channel_state *channel = &machine->dma_channels[index];
        const uint8_t source_mode = (uint8_t)((channel->control >> 7u) & 3u);
        const uint8_t destination_mode =
            (uint8_t)((channel->control >> 5u) & 3u);
        const uint8_t start_mode = (uint8_t)((channel->control >> 12u) & 3u);
        const uint32_t source_mask = index == 0u ? UINT32_C(0x07FFFFFF)
                                                 : UINT32_C(0x0FFFFFFF);
        const uint32_t destination_mask = index == 3u
                                             ? UINT32_C(0x0FFFFFFF)
                                             : UINT32_C(0x07FFFFFF);
        const uint32_t count_mask = index == 3u ? UINT32_C(0x10000)
                                                : UINT32_C(0x4000);
        const bool enabled =
            (channel->control & UINT16_C(0x8000)) != 0u;
        const bool drq = (channel->control & UINT16_C(0x0800)) != 0u;

        if ((uint32_t)channel->trigger_origin >
                GBL_DMA_TRIGGER_ORIGIN_SOUND_FIFO_B ||
            (uint32_t)channel->trigger_dispute >
                GBL_DMA_DISPUTE_HBLANK_FLAG_EDGE ||
            (channel->control & UINT16_C(0x001F)) != 0u || source_mode == 3u ||
            (destination_mode == 3u && machine->hle_service_mask == 0u &&
             index != 3u &&
             !((index == 1u || index == 2u) && start_mode == 3u)) ||
            (drq && index != 3u) || (start_mode == 3u && index == 0u) ||
            (index != 3u && (channel->count & UINT16_C(0xC000)) != 0u) ||
            (channel->source_address & ~source_mask) != 0u ||
            (channel->destination_address & ~destination_mask) != 0u ||
            (channel->current_source & ~source_mask) != 0u ||
            (channel->current_destination & ~destination_mask) != 0u ||
            channel->remaining > count_mask ||
            (!enabled && (channel->pending || channel->armed ||
                          channel->active || channel->remaining != 0u)) ||
            (channel->startup_complete && !channel->active) ||
            (channel->active && channel->pending) ||
            (channel->active && channel->remaining == 0u) ||
            (channel->pending && channel->remaining == 0u) ||
            (channel->pending && channel->armed) ||
            (channel->armed && (channel->pending || channel->active)) ||
            /* Register writes while enabled can change count and width
             * without changing the already latched transfer. */
            (enabled && (channel->current_source & UINT32_C(1)) != 0u) ||
            (enabled && (channel->current_destination & UINT32_C(1)) != 0u) ||
            (channel->trigger_origin == GBL_DMA_TRIGGER_ORIGIN_SOUND_FIFO_A &&
             (index != 1u || start_mode != 3u)) ||
            (channel->trigger_origin == GBL_DMA_TRIGGER_ORIGIN_SOUND_FIFO_B &&
             (index != 2u || start_mode != 3u)) ||
            (channel->trigger_origin == GBL_DMA_TRIGGER_ORIGIN_NONE &&
             (channel->trigger_cycle != 0u ||
              channel->trigger_dispute != GBL_DMA_DISPUTE_NONE))) {
            return false;
        }
    }
    return true;
}

static bool event_ordered_after(const gbl_event *left,
                                const gbl_event *right)
{
    if (left->cycle != right->cycle) return left->cycle < right->cycle;
    if (left->priority != right->priority) {
        return left->priority < right->priority;
    }
    return left->sequence < right->sequence;
}

static bool scheduler_valid(const gbl_machine *machine)
{
    size_t index;
    const uint16_t selected =
        (uint16_t)(machine->key_control & UINT16_C(0x03FF));
    const uint16_t selected_pressed =
        (uint16_t)(machine->pressed_keys & selected);
    const bool expected_condition = selected != 0u &&
        (((machine->key_control & UINT16_C(0x8000)) != 0u)
             ? selected_pressed == selected
             : selected_pressed != 0u);
    const bool expected_irq_condition =
        (machine->key_control & UINT16_C(0x4000)) != 0u &&
        expected_condition;

    if (machine->event_count > GBL_EVENT_CAPACITY ||
        machine->input_event_count > GBL_INPUT_EVENT_CAPACITY ||
        machine->input_event_cursor > machine->input_event_count ||
        machine->pressed_keys > UINT16_C(0x03FF) ||
        (machine->key_control & (uint16_t)~UINT16_C(0xC3FF)) != 0u ||
        machine->key_condition != expected_condition ||
        machine->key_irq_condition != expected_irq_condition) {
        return false;
    }
    for (index = 0u; index < machine->event_count; ++index) {
        const gbl_event *event = &machine->events[index];
        if (!event->live || event->cycle < machine->master_cycles ||
            event->sequence >= machine->next_event_sequence ||
            event->kind < GBL_EVENT_KIND_TIMER_OVERFLOW ||
            event->kind > GBL_EVENT_KIND_PPU_BOUNDARY ||
            (index != 0u &&
             !event_ordered_after(&machine->events[index - 1u], event))) {
            return false;
        }
        if ((event->kind == GBL_EVENT_KIND_TIMER_OVERFLOW &&
             (event->timer_index >= GBL_TIMER_COUNT ||
              event->generation !=
                  machine->timers[event->timer_index].generation ||
              event->priority != event->timer_index ||
              !machine->timers[event->timer_index].enabled ||
              machine->timers[event->timer_index].cascade)) ||
            (event->kind == GBL_EVENT_KIND_DMA_READY &&
             (event->dma_channel >= GBL_DMA_CHANNEL_COUNT ||
              event->generation !=
                  machine->dma_channels[event->dma_channel].generation ||
              event->priority !=
                  GBL_DMA_EVENT_PRIORITY_BASE + event->dma_channel ||
              !machine->dma_channels[event->dma_channel].armed ||
              machine->dma_channels[event->dma_channel].trigger_cycle !=
                  event->cycle)) ||
            (event->kind == GBL_EVENT_KIND_KEYPAD_INPUT &&
             (event->input_index >= machine->input_event_count ||
              event->input_index != machine->input_event_cursor ||
              event->generation != machine->input_generation ||
              event->priority != GBL_KEYPAD_EVENT_PRIORITY ||
              machine->input_events[event->input_index].cycle !=
                  event->cycle)) ||
            (event->kind == GBL_EVENT_KIND_PPU_BOUNDARY &&
             (event->generation != machine->ppu.generation ||
              event->priority != GBL_PPU_EVENT_PRIORITY))) {
            return false;
        }
    }
    for (; index < GBL_EVENT_CAPACITY; ++index) {
        if (!event_is_zero(&machine->events[index])) return false;
    }
    for (index = 0u; index < machine->input_event_count; ++index) {
        const gbl_input_event *event = &machine->input_events[index];
        if (event->pressed_mask > UINT16_C(0x03FF) ||
            (index != 0u &&
             event->cycle < machine->input_events[index - 1u].cycle) ||
            (index >= machine->input_event_cursor &&
             event->cycle < machine->master_cycles)) {
            return false;
        }
    }
    for (; index < GBL_INPUT_EVENT_CAPACITY; ++index) {
        if (!input_event_is_zero(&machine->input_events[index])) return false;
    }
    return true;
}

static bool cpu_valid(const gbl_cpu_state *cpu)
{
    size_t index;
    const bool thumb = (cpu->cpsr & UINT32_C(0x20)) != 0u;

    if (!cpu_mode_valid(cpu->cpsr) ||
        (cpu->execution_address & (thumb ? UINT32_C(1) : UINT32_C(3))) != 0u ||
        (uint32_t)cpu->stop_reason > GBL_CPU_STOP_HLE_HUFF_GUARD ||
        (cpu->stopped != (cpu->stop_reason != GBL_CPU_STOP_NONE)) ||
        (cpu->irq_trampoline_active &&
         (cpu->irq_frame_base == 0u || cpu->irq_return_address == 0u)) ||
        (cpu->intrwait_active && cpu->intrwait_flags == 0u) ||
        (!cpu->intrwait_active && cpu->intrwait_flags != 0u)) {
        return false;
    }
    for (index = 0u; index < GBL_CPU_FETCH_SLOT_MAX; ++index) {
        const gbl_cpu_pipeline_entry *entry = &cpu->pipeline[index];
        if (entry->valid &&
            ((entry->width != 2u && entry->width != 4u) ||
             (entry->address &
              (entry->width == 2u ? UINT32_C(1) : UINT32_C(3))) != 0u)) {
            return false;
        }
    }
    return true;
}

static bool machine_values_valid(const gbl_machine *machine,
                                 bool require_canonical_audio_padding)
{
    if (machine == NULL ||
        (uint32_t)machine->power_state > GBL_MACHINE_POWER_STOPPED ||
        machine->hle_service_mask == 0u ||
        (machine->hle_service_mask & ~GBL_HLE_SERVICE_MASK_ALL) != 0u ||
        (uint32_t)machine->bus_owner > GBL_MACHINE_BUS_OWNER_DMA ||
        !gbl_audio_state_valid(&machine->audio) ||
        (require_canonical_audio_padding &&
         !audio_padding_valid(&machine->audio)) ||
        machine->audio.cycle_anchor != machine->master_cycles ||
        !ppu_valid(&machine->ppu) ||
        machine->ppu.line_origin > machine->master_cycles ||
        machine->ppu.dispcnt != machine->dispcnt || !dma_valid(machine) ||
        !scheduler_valid(machine) || !cpu_valid(&machine->cpu)) {
        return false;
    }
    for (size_t index = 0u; index < GBL_TIMER_COUNT; ++index) {
        const gbl_timer_state *timer = &machine->timers[index];
        if ((timer->divisor != 1u && timer->divisor != 64u &&
             timer->divisor != 256u && timer->divisor != 1024u) ||
            timer->phase >= timer->divisor ||
            timer->anchor_cycle > machine->master_cycles) {
            return false;
        }
    }
    return true;
}

static size_t checkpoint_wire_size(void)
{
    gbl_checkpoint_wire wire = {
        NULL, NULL, SIZE_MAX, 0u, GBL_CHECKPOINT_MEASURE, true
    };

    walk_machine(&wire, &checkpoint_zero_machine);
    return wire.valid ? wire.offset : 0u;
}

static bool spans_overlap(const void *left, size_t left_size,
                          const void *right, size_t right_size);

size_t gbl_machine_checkpoint_size(const gbl_machine *machine)
{
    if (machine == NULL || !machine->initialized || machine->rom == NULL ||
        machine->rom_length < 0xC0u ||
        machine->rom_length > UINT32_C(0x02000000) ||
        machine->allocator.allocate == NULL ||
        machine->allocator.release == NULL || machine->hle_service_mask == 0u ||
        (machine->hle_service_mask & ~GBL_HLE_SERVICE_MASK_ALL) != 0u) {
        return 0u;
    }
    return checkpoint_wire_size();
}

bool gbl_machine_checkpoint_encode(const gbl_machine *machine,
                                   uint8_t *destination, size_t capacity)
{
    gbl_machine canonical;
    gbl_checkpoint_wire wire;
    const size_t required = gbl_machine_checkpoint_size(machine);

    if (required == 0u || destination == NULL || capacity < required ||
        !machine_values_valid(machine, false) ||
        spans_overlap(machine, sizeof(*machine), destination, required)) {
        return false;
    }
    canonical = *machine;
    wire.output = destination;
    wire.input = NULL;
    wire.capacity = capacity;
    wire.offset = 0u;
    wire.mode = GBL_CHECKPOINT_ENCODE;
    wire.valid = true;
    walk_machine(&wire, &canonical);
    return wire.valid && wire.offset == required;
}

static bool spans_overlap(const void *left, size_t left_size,
                          const void *right, size_t right_size)
{
    const uintptr_t left_start = (uintptr_t)left;
    const uintptr_t right_start = (uintptr_t)right;

    if (left_size > UINTPTR_MAX - left_start ||
        right_size > UINTPTR_MAX - right_start) {
        return true;
    }
    return left_start < right_start + right_size &&
           right_start < left_start + left_size;
}

bool gbl_machine_checkpoint_decode(const uint8_t *payload, size_t length,
                                   gbl_machine *staging)
{
    gbl_checkpoint_wire wire;

    if (payload == NULL || staging == NULL ||
        length != checkpoint_wire_size() ||
        spans_overlap(payload, length, staging, sizeof(*staging))) {
        return false;
    }
    *staging = checkpoint_zero_machine;
    wire.output = NULL;
    wire.input = payload;
    wire.capacity = length;
    wire.offset = 0u;
    wire.mode = GBL_CHECKPOINT_DECODE;
    wire.valid = true;
    walk_machine(&wire, staging);
    if (!wire.valid || wire.offset != length ||
        !machine_values_valid(staging, true)) {
        return false;
    }
    staging->initialized = true;
    return true;
}

bool gbl_machine_checkpoint_publish(gbl_machine *receiving,
                                    const gbl_machine *staging)
{
    uint8_t *rom;
    size_t rom_length;
    gbl_allocator allocator;
    gbl_header_diagnostics diagnostics;
    bool initialized;

    if (receiving == NULL || staging == NULL || receiving == staging ||
        spans_overlap(receiving, sizeof(*receiving), staging,
                      sizeof(*staging)) ||
        gbl_machine_checkpoint_size(receiving) == 0u ||
        receiving->hle_service_mask != staging->hle_service_mask ||
        !machine_values_valid(staging, true)) {
        return false;
    }
    rom = receiving->rom;
    rom_length = receiving->rom_length;
    allocator = receiving->allocator;
    diagnostics = receiving->header_diagnostics;
    initialized = receiving->initialized;
    *receiving = *staging;
    receiving->rom = rom;
    receiving->rom_length = rom_length;
    receiving->allocator = allocator;
    receiving->header_diagnostics = diagnostics;
    receiving->initialized = initialized;
    return true;
}

