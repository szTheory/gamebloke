#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum {
    IMAGE_SIZE = 0x240u,
    PLAYABLE0_IMAGE_SIZE = 0x800u,
    ARM_ENTRY_OFFSET = 0x00u,
    ARM_CODE_OFFSET = 0xC0u,
    THUMB_CODE_OFFSET = 0x1A0u,
    TIMER0_MAILBOX_OFFSET = 0x80u,
    ARM_LABEL_COUNT = 15u,
    ARM_BRANCH_CAPACITY = 48u,
    ARM_LITERAL_CAPACITY = 40u
};

#define MAILBOX_ADDRESS UINT32_C(0x03007FC0)
#define MAILBOX_MAGIC UINT32_C(0x47424C4B)
#define MAILBOX_VERSION UINT32_C(1)
#define MAILBOX_COMPLETION UINT32_C(0x434F4D50)

enum {
    ARM_LABEL_BACKGROUND_ROW = 0,
    ARM_LABEL_BACKGROUND_PIXEL,
    ARM_LABEL_INITIAL_LEAVE_VBLANK,
    ARM_LABEL_INITIAL_WAIT_VBLANK,
    ARM_LABEL_INPUT_FRAME,
    ARM_LABEL_NEXT_LEAVE_VBLANK,
    ARM_LABEL_NEXT_WAIT_VBLANK,
    ARM_LABEL_FINISH,
    ARM_LABEL_FINISH_LEAVE_VBLANK,
    ARM_LABEL_FINISH_WAIT_VBLANK,
    ARM_LABEL_DONE,
    ARM_LABEL_DRAW_RECT,
    ARM_LABEL_DRAW_ROW,
    ARM_LABEL_DRAW_PIXEL,
    ARM_LABEL_HALT_LOOP
};

typedef struct arm_branch_fixup {
    size_t instruction_offset;
    size_t label;
    uint32_t condition;
    bool link;
} arm_branch_fixup;

typedef struct arm_literal_fixup {
    size_t instruction_offset;
    size_t literal_index;
    uint32_t destination_register;
    uint32_t condition;
} arm_literal_fixup;

typedef struct arm_image_builder {
    uint8_t *image;
    size_t cursor;
    size_t capacity; /* actual target buffer size for bounds checks */
    size_t labels[ARM_LABEL_COUNT];
    bool label_is_set[ARM_LABEL_COUNT];
    arm_branch_fixup branches[ARM_BRANCH_CAPACITY];
    size_t branch_count;
    arm_literal_fixup literal_fixups[ARM_LITERAL_CAPACITY];
    size_t literal_fixup_count;
    uint32_t literal_values[ARM_LITERAL_CAPACITY];
    size_t literal_count;
    bool okay;
} arm_image_builder;

enum {
    ARM_CONDITION_EQ = 0x0u,
    ARM_CONDITION_NE = 0x1u,
    ARM_CONDITION_AL = 0xEu
};

static void put_u32(uint8_t *image, size_t offset, uint32_t value);
static void put_direct_start_branch(uint8_t *image);

static void arm_emit(arm_image_builder *builder, uint32_t instruction)
{
    if (builder->cursor + 4u > builder->capacity) {
        builder->okay = false;
        return;
    }
    put_u32(builder->image, builder->cursor, instruction);
    builder->cursor += 4u;
}

static void arm_set_label(arm_image_builder *builder, size_t label)
{
    if (label >= ARM_LABEL_COUNT || builder->label_is_set[label]) {
        builder->okay = false;
        return;
    }
    builder->labels[label] = builder->cursor;
    builder->label_is_set[label] = true;
}

static void arm_branch(arm_image_builder *builder, uint32_t condition,
                      size_t label, bool link)
{
    arm_branch_fixup *fixup;

    if (label >= ARM_LABEL_COUNT ||
        builder->branch_count >= ARM_BRANCH_CAPACITY) {
        builder->okay = false;
        return;
    }
    fixup = &builder->branches[builder->branch_count++];
    fixup->instruction_offset = builder->cursor;
    fixup->label = label;
    fixup->condition = condition;
    fixup->link = link;
    arm_emit(builder, 0u);
}

static void arm_load_literal(arm_image_builder *builder,
                             uint32_t destination_register, uint32_t value,
                             uint32_t condition)
{
    size_t index;
    arm_literal_fixup *fixup;

    for (index = 0u; index < builder->literal_count; ++index) {
        if (builder->literal_values[index] == value) {
            break;
        }
    }
    if (index == builder->literal_count) {
        if (builder->literal_count >= ARM_LITERAL_CAPACITY) {
            builder->okay = false;
            return;
        }
        builder->literal_values[index] = value;
        builder->literal_count += 1u;
    }
    if (builder->literal_fixup_count >= ARM_LITERAL_CAPACITY) {
        builder->okay = false;
        return;
    }
    fixup = &builder->literal_fixups[builder->literal_fixup_count++];
    fixup->instruction_offset = builder->cursor;
    fixup->literal_index = index;
    fixup->destination_register = destination_register;
    fixup->condition = condition;
    arm_emit(builder, 0u);
}

static bool arm_finish(arm_image_builder *builder)
{
    size_t literal_base;
    size_t index;

    if (!builder->okay) {
        return false;
    }
    literal_base = builder->cursor;
    if (literal_base + builder->literal_count * 4u > builder->capacity) {
        return false;
    }
    for (index = 0u; index < builder->literal_count; ++index) {
        put_u32(builder->image, literal_base + index * 4u,
                builder->literal_values[index]);
    }
    for (index = 0u; index < builder->literal_fixup_count; ++index) {
        const arm_literal_fixup *fixup = &builder->literal_fixups[index];
        const size_t literal_offset =
            literal_base + fixup->literal_index * 4u;
        const size_t pc_offset = fixup->instruction_offset + 8u;
        uint32_t instruction;

        if (literal_offset < pc_offset || literal_offset - pc_offset > 4095u) {
            return false;
        }
        instruction = (fixup->condition << 28u) | UINT32_C(0x059F0000) |
                      (fixup->destination_register << 12u) |
                      (uint32_t)(literal_offset - pc_offset);
        put_u32(builder->image, fixup->instruction_offset, instruction);
    }
    for (index = 0u; index < builder->branch_count; ++index) {
        const arm_branch_fixup *fixup = &builder->branches[index];
        int64_t delta;
        int64_t word_offset;
        uint32_t instruction;

        if (!builder->label_is_set[fixup->label]) {
            return false;
        }
        delta = (int64_t)builder->labels[fixup->label] -
                (int64_t)(fixup->instruction_offset + 8u);
        if ((delta % 4) != 0) {
            return false;
        }
        word_offset = delta / 4;
        if (word_offset < -INT64_C(0x800000) ||
            word_offset > INT64_C(0x7FFFFF)) {
            return false;
        }
        instruction = (fixup->condition << 28u) |
                      (fixup->link ? UINT32_C(0x0B000000)
                                   : UINT32_C(0x0A000000)) |
                      ((uint32_t)word_offset & UINT32_C(0x00FFFFFF));
        put_u32(builder->image, fixup->instruction_offset, instruction);
    }
    return true;
}

static bool make_path(char *out, size_t capacity, const char *directory,
                      const char *name);

static bool write_image_sized(const char *directory, const char *name,
                              const uint8_t *image, size_t image_size)
{
    char path[1024];
    FILE *file;
    bool okay;

    if (!make_path(path, sizeof path, directory, name)) {
        fputs("instruction-image: output path is too long\n", stderr);
        return false;
    }
    file = fopen(path, "wb");
    if (file == NULL) {
        fprintf(stderr, "instruction-image: cannot open output: %s\n", name);
        return false;
    }
    okay = fwrite(image, 1u, image_size, file) == image_size;
    if (fclose(file) != 0) {
        okay = false;
    }
    if (!okay) {
        fprintf(stderr, "instruction-image: cannot write complete image: %s\n",
                name);
    }
    return okay;
}

static bool make_playable0_image_with_boot_sp(
    uint8_t image[PLAYABLE0_IMAGE_SIZE], bool input_disabled, bool wrong_color,
    bool wrong_address, bool continuous, bool record_boot_sp,
    bool stop_after_first_frame, bool enable_audio)
{
    arm_image_builder builder = { 0 };
    const uint32_t neutral_color = wrong_color ? UINT32_C(0x001F) :
                                                 UINT32_C(0x03E0);
    const uint32_t pressed_color = wrong_color ? UINT32_C(0x03E0) :
                                                 UINT32_C(0x7C00);
    const uint32_t row_address = wrong_address ? UINT32_C(0x06009608) :
                                                 UINT32_C(0x06009600);

    memset(image, 0, PLAYABLE0_IMAGE_SIZE);
    put_direct_start_branch(image);
    builder.image = image;
    builder.cursor = ARM_CODE_OFFSET;
    builder.capacity = PLAYABLE0_IMAGE_SIZE;
    builder.okay = true;

    arm_load_literal(&builder, 4u, UINT32_C(0x0842), ARM_CONDITION_AL);
    arm_load_literal(&builder, 3u, UINT32_C(0x1084), ARM_CONDITION_AL);
    arm_load_literal(&builder, 7u, UINT32_C(0x06000000), ARM_CONDITION_AL);
    arm_load_literal(&builder, 12u, MAILBOX_ADDRESS, ARM_CONDITION_AL);
    if (record_boot_sp) {
        /* Record the System-mode stack pointer once, before the frame loop. */
        arm_emit(&builder, UINT32_C(0xE1A0000D)); /* MOV r0, sp */
        arm_emit(&builder, UINT32_C(0xE58C0024)); /* STR r0, [r12, #0x24] */
    }
    if (enable_audio) {
        /* Route PSG square channel 2 to both outputs at fixed volume. Start
         * it before drawing to exercise oscillator phase and queued samples. */
        static const struct {
            uint32_t address;
            uint32_t value;
        } audio_setup[] = {
            { UINT32_C(0x04000084), UINT32_C(0x0080) },
            { UINT32_C(0x04000080), UINT32_C(0x2277) },
            { UINT32_C(0x04000082), UINT32_C(0x0002) },
            { UINT32_C(0x04000068), UINT32_C(0xF080) },
            { UINT32_C(0x0400006C), UINT32_C(0x8500) }
        };
        for (size_t index = 0u;
             index < sizeof(audio_setup) / sizeof(audio_setup[0]); ++index) {
            arm_load_literal(&builder, 0u, audio_setup[index].address,
                             ARM_CONDITION_AL);
            arm_load_literal(&builder, 1u, audio_setup[index].value,
                             ARM_CONDITION_AL);
            arm_emit(&builder, UINT32_C(0xE1C010B0)); /* STRH r1, [r0] */
        }
    }
    arm_load_literal(&builder, 5u, UINT32_C(0x04000006), ARM_CONDITION_AL);
    arm_load_literal(&builder, 6u, UINT32_C(0x04000130), ARM_CONDITION_AL);

    /* Initialize the existing five-word mailbox before recording progress. */
    arm_load_literal(&builder, 0u, MAILBOX_MAGIC, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE58C0000));
    arm_load_literal(&builder, 0u, MAILBOX_VERSION, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE58C0004));
    arm_emit(&builder, UINT32_C(0xE3A00001));
    arm_emit(&builder, UINT32_C(0xE58C0008));

    /* Original two-tone horizontal bands fill the 240x160 mode-3 surface. */
    arm_emit(&builder, UINT32_C(0xE3A09000));
    arm_set_label(&builder, ARM_LABEL_BACKGROUND_ROW);
    arm_emit(&builder, UINT32_C(0xE2090010));
    arm_emit(&builder, UINT32_C(0xE3500000));
    arm_emit(&builder, UINT32_C(0xE1A0A004));
    arm_emit(&builder, UINT32_C(0x11A0A003));
    arm_emit(&builder, UINT32_C(0xE3A0B0F0));
    arm_set_label(&builder, ARM_LABEL_BACKGROUND_PIXEL);
    arm_emit(&builder, UINT32_C(0xE1C7A0B0));
    arm_emit(&builder, UINT32_C(0xE2877002));
    arm_emit(&builder, UINT32_C(0xE25BB001));
    arm_branch(&builder, ARM_CONDITION_NE, ARM_LABEL_BACKGROUND_PIXEL,
               false);
    arm_emit(&builder, UINT32_C(0xE2899001));
    arm_emit(&builder, UINT32_C(0xE35900A0));
    arm_branch(&builder, ARM_CONDITION_NE, ARM_LABEL_BACKGROUND_ROW, false);
    arm_emit(&builder, UINT32_C(0xE1A04003));
    arm_emit(&builder, UINT32_C(0xE3A07000));

    /* Enable mode 3 with BG2 after the background is ready. */
    arm_load_literal(&builder, 0u, UINT32_C(0x04000000), ARM_CONDITION_AL);
    arm_load_literal(&builder, 1u, UINT32_C(0x0403), ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE1C010B0));
    arm_emit(&builder, UINT32_C(0xE3A09040));
    arm_emit(&builder, UINT32_C(0xE3A0B000));

    /* Wait for a VBlank edge, then sample active-low logical KEYINPUT. */
    arm_set_label(&builder, ARM_LABEL_INITIAL_LEAVE_VBLANK);
    arm_emit(&builder, UINT32_C(0xE1D500B0));
    arm_emit(&builder, UINT32_C(0xE35000A0));
    arm_branch(&builder, ARM_CONDITION_EQ,
               ARM_LABEL_INITIAL_LEAVE_VBLANK, false);
    arm_set_label(&builder, ARM_LABEL_INITIAL_WAIT_VBLANK);
    arm_emit(&builder, UINT32_C(0xE1D500B0));
    arm_emit(&builder, UINT32_C(0xE35000A0));
    arm_branch(&builder, ARM_CONDITION_NE,
               ARM_LABEL_INITIAL_WAIT_VBLANK, false);

    if (stop_after_first_frame) {
        /* One complete frame has published by the time VCOUNT reads 160.
         * Stop deterministically on the no-BIOS path so later runs retain a
         * valid capture without publishing, exercising the capture_epoch
         * discriminator rather than only capture_state. */
        arm_emit(&builder, UINT32_C(0xEF000042)); /* SWI #0x42 */
        arm_emit(&builder, UINT32_C(0xEAFFFFFE)); /* B . (not reached) */
        return arm_finish(&builder);
    }

    arm_set_label(&builder, ARM_LABEL_INPUT_FRAME);
    arm_load_literal(&builder, 6u, UINT32_C(0x04000130), ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE1D610B0));
    arm_emit(&builder, UINT32_C(0xE58C1018));
    arm_emit(&builder, UINT32_C(0xE2010011));
    arm_emit(&builder, UINT32_C(0xE3A02000));
    arm_emit(&builder, UINT32_C(0xE3500011));
    arm_emit(&builder, UINT32_C(0x03A02001));
    arm_emit(&builder, UINT32_C(0xE3500001));
    arm_emit(&builder, UINT32_C(0x03A02002));
    arm_emit(&builder, UINT32_C(0xE3500000));
    arm_emit(&builder, UINT32_C(0x03A02004));
    arm_emit(&builder, UINT32_C(0xE3500010));
    arm_emit(&builder, UINT32_C(0x03A02008));
    arm_emit(&builder, UINT32_C(0xE1877002));
    if (input_disabled) {
        arm_emit(&builder, UINT32_C(0xE3A0A040));
        arm_emit(&builder, UINT32_C(0xE3A06000));
    } else {
        arm_emit(&builder, UINT32_C(0xE2010010));
        arm_emit(&builder, UINT32_C(0xE3500010));
        arm_emit(&builder, UINT32_C(0xE3A0A040));
        arm_emit(&builder, UINT32_C(0x13A0A080));
        arm_emit(&builder, UINT32_C(0xE2010001));
        arm_emit(&builder, UINT32_C(0xE3500001));
        arm_emit(&builder, UINT32_C(0xE3A06000));
        arm_emit(&builder, UINT32_C(0x13A06001));
    }
    arm_emit(&builder, UINT32_C(0xE1A0500A));
    arm_emit(&builder, UINT32_C(0xE1A0A009));
    arm_emit(&builder, UINT32_C(0xE1A08004));
    arm_branch(&builder, ARM_CONDITION_AL, ARM_LABEL_DRAW_RECT, true);
    arm_emit(&builder, UINT32_C(0xE1A0A005));
    if (input_disabled) {
        arm_load_literal(&builder, 8u, neutral_color, ARM_CONDITION_AL);
    } else {
        arm_emit(&builder, UINT32_C(0xE59C0018));
        arm_emit(&builder, UINT32_C(0xE2000001));
        arm_emit(&builder, UINT32_C(0xE3500001));
        arm_load_literal(&builder, 8u, neutral_color, ARM_CONDITION_AL);
        arm_load_literal(&builder, 8u, pressed_color, ARM_CONDITION_NE);
    }
    arm_branch(&builder, ARM_CONDITION_AL, ARM_LABEL_DRAW_RECT, true);
    arm_emit(&builder, UINT32_C(0xE1A0900A));
    arm_emit(&builder, UINT32_C(0xE28BB001));

    /* case_id encodes signature, iteration, right-key state, x, and color. */
    arm_load_literal(&builder, 3u, UINT32_C(0xA0000000), ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE1A00C8B));
    arm_emit(&builder, UINT32_C(0xE1833000));
    arm_emit(&builder, UINT32_C(0xE1A00A87));
    arm_emit(&builder, UINT32_C(0xE1833000));
    arm_emit(&builder, UINT32_C(0xE1A0068A));
    arm_emit(&builder, UINT32_C(0xE1833000));
    arm_emit(&builder, UINT32_C(0xE1A00506));
    arm_emit(&builder, UINT32_C(0xE1833000));
    arm_emit(&builder, UINT32_C(0xE58C300C));
    arm_emit(&builder, UINT32_C(0xE58CB014));
    arm_emit(&builder, UINT32_C(0xE58CA01C));
    arm_emit(&builder, UINT32_C(0xE58C8020));
    arm_load_literal(&builder, 5u, UINT32_C(0x04000006), ARM_CONDITION_AL);
    if (!continuous) {
        arm_emit(&builder, UINT32_C(0xE35B0005));
        arm_branch(&builder, ARM_CONDITION_EQ, ARM_LABEL_FINISH, false);
    }

    arm_set_label(&builder, ARM_LABEL_NEXT_LEAVE_VBLANK);
    arm_emit(&builder, UINT32_C(0xE1D500B0));
    arm_emit(&builder, UINT32_C(0xE35000A0));
    arm_branch(&builder, ARM_CONDITION_EQ,
               ARM_LABEL_NEXT_LEAVE_VBLANK, false);
    arm_set_label(&builder, ARM_LABEL_NEXT_WAIT_VBLANK);
    arm_emit(&builder, UINT32_C(0xE1D500B0));
    arm_emit(&builder, UINT32_C(0xE35000A0));
    arm_branch(&builder, ARM_CONDITION_NE,
               ARM_LABEL_NEXT_WAIT_VBLANK, false);
    arm_branch(&builder, ARM_CONDITION_AL, ARM_LABEL_INPUT_FRAME, false);

    /* The final marker is followed by one full supported frame before PASS. */
    arm_set_label(&builder, ARM_LABEL_FINISH);
    arm_set_label(&builder, ARM_LABEL_FINISH_LEAVE_VBLANK);
    arm_emit(&builder, UINT32_C(0xE1D500B0));
    arm_emit(&builder, UINT32_C(0xE35000A0));
    arm_branch(&builder, ARM_CONDITION_EQ,
               ARM_LABEL_FINISH_LEAVE_VBLANK, false);
    arm_set_label(&builder, ARM_LABEL_FINISH_WAIT_VBLANK);
    arm_emit(&builder, UINT32_C(0xE1D500B0));
    arm_emit(&builder, UINT32_C(0xE35000A0));
    arm_branch(&builder, ARM_CONDITION_NE,
               ARM_LABEL_FINISH_WAIT_VBLANK, false);
    arm_emit(&builder, UINT32_C(0xE3A00002));
    arm_emit(&builder, UINT32_C(0xE58C0008));
    arm_load_literal(&builder, 0u, MAILBOX_COMPLETION, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE58C0010));
    arm_set_label(&builder, ARM_LABEL_DONE);
    arm_branch(&builder, ARM_CONDITION_AL, ARM_LABEL_DONE, false);

    arm_set_label(&builder, ARM_LABEL_DRAW_RECT);
    arm_load_literal(&builder, 0u, row_address, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE080308A));
    arm_emit(&builder, UINT32_C(0xE3A01008));
    arm_set_label(&builder, ARM_LABEL_DRAW_ROW);
    arm_emit(&builder, UINT32_C(0xE3A02008));
    arm_set_label(&builder, ARM_LABEL_DRAW_PIXEL);
    arm_emit(&builder, UINT32_C(0xE1C380B0));
    arm_emit(&builder, UINT32_C(0xE2833002));
    arm_emit(&builder, UINT32_C(0xE2522001));
    arm_branch(&builder, ARM_CONDITION_NE, ARM_LABEL_DRAW_PIXEL, false);
    /* Advance by 480 bytes after the eight-pixel row has already added 16. */
    arm_emit(&builder, UINT32_C(0xE2833F74));
    arm_emit(&builder, UINT32_C(0xE2511001));
    arm_branch(&builder, ARM_CONDITION_NE, ARM_LABEL_DRAW_ROW, false);
    arm_emit(&builder, UINT32_C(0xE12FFF1E));

    return arm_finish(&builder);
}

/* Five-argument wrapper keeps every existing call site and digest unchanged. */
static bool make_playable0_image(uint8_t image[PLAYABLE0_IMAGE_SIZE],
                                bool input_disabled, bool wrong_color,
                                bool wrong_address, bool continuous)
{
    return make_playable0_image_with_boot_sp(image, input_disabled, wrong_color,
                                             wrong_address, continuous, false,
                                             false, false);
}

typedef enum progress_variant {
    PROGRESS_SLOW = 0, /* new content after a 12-frame blank */
    PROGRESS_STALL,    /* stays blank while waiting on VBlank */
    PROGRESS_UNPUBLISHED /* selects mode 6, which publishes nothing */
} progress_variant;

enum {
    PROGRESS_LABEL_DRAW = 0,
    PROGRESS_LABEL_DRAW_PIXEL,
    PROGRESS_LABEL_VBLANK,
    PROGRESS_LABEL_VBLANK_LEAVE,
    PROGRESS_LABEL_VBLANK_ENTER,
    PROGRESS_LABEL_WAIT_START,
    PROGRESS_LABEL_BLANK_WAIT,
    PROGRESS_LABEL_DONE
};

/* Draw 64 pixels of one colour at a VRAM address (two literals and a call). */
static void progress_emit_draw(arm_image_builder *builder, uint32_t address,
                               uint32_t color)
{
    arm_load_literal(builder, 8u, color, ARM_CONDITION_AL);
    arm_load_literal(builder, 9u, address, ARM_CONDITION_AL);
    arm_branch(builder, ARM_CONDITION_AL, PROGRESS_LABEL_DRAW, true);
}

static void progress_emit_vblank(arm_image_builder *builder)
{
    arm_branch(builder, ARM_CONDITION_AL, PROGRESS_LABEL_VBLANK, true);
}

static void progress_emit_dispcnt(arm_image_builder *builder, uint32_t value)
{
    arm_load_literal(builder, 1u, value, ARM_CONDITION_AL);
    arm_emit(builder, UINT32_C(0xE1C410B0)); /* STRH r1, [r4] */
}

/* Bounded progress guests. Each draws one mode-3 pattern and waits for Start.
 * The slow and stall guests then fade through two dimmer patterns into forced
 * blank. No mailbox: a run ends on its cycle budget. */
static bool make_progress_image(uint8_t image[PLAYABLE0_IMAGE_SIZE],
                                progress_variant variant)
{
    arm_image_builder builder = { 0 };

    memset(image, 0, PLAYABLE0_IMAGE_SIZE);
    put_direct_start_branch(image);
    builder.image = image;
    builder.cursor = ARM_CODE_OFFSET;
    builder.capacity = PLAYABLE0_IMAGE_SIZE;
    builder.okay = true;

    arm_load_literal(&builder, 4u, UINT32_C(0x04000000), ARM_CONDITION_AL);
    arm_load_literal(&builder, 6u, UINT32_C(0x04000130), ARM_CONDITION_AL);
    progress_emit_dispcnt(&builder, UINT32_C(0x0403)); /* mode 3, BG2 */
    progress_emit_vblank(&builder);
    progress_emit_draw(&builder, UINT32_C(0x06009600), UINT32_C(0x7FFF));

    arm_set_label(&builder, PROGRESS_LABEL_WAIT_START);
    arm_emit(&builder, UINT32_C(0xE1D600B0)); /* LDRH r0, [r6] (KEYINPUT) */
    arm_emit(&builder, UINT32_C(0xE3100008)); /* TST r0, #Start */
    arm_branch(&builder, ARM_CONDITION_NE, PROGRESS_LABEL_WAIT_START, false);

    if (variant == PROGRESS_UNPUBLISHED) {
        progress_emit_dispcnt(&builder, UINT32_C(0x0406)); /* mode 6 */
        arm_branch(&builder, ARM_CONDITION_AL, PROGRESS_LABEL_DONE, false);
    }

    /* Two fade frames one VBlank apart, then forced blank. */
    progress_emit_vblank(&builder);
    progress_emit_draw(&builder, UINT32_C(0x06009600), UINT32_C(0x3DEF));
    progress_emit_vblank(&builder);
    progress_emit_draw(&builder, UINT32_C(0x06009600), UINT32_C(0x1CE7));
    progress_emit_vblank(&builder);
    progress_emit_dispcnt(&builder, UINT32_C(0x0483));

    if (variant == PROGRESS_SLOW) {
        arm_emit(&builder, UINT32_C(0xE3A0700C)); /* MOV r7, #12 */
        arm_set_label(&builder, PROGRESS_LABEL_BLANK_WAIT);
        progress_emit_vblank(&builder);
        arm_emit(&builder, UINT32_C(0xE2577001)); /* SUBS r7, r7, #1 */
        arm_branch(&builder, ARM_CONDITION_NE, PROGRESS_LABEL_BLANK_WAIT,
                   false);
        progress_emit_dispcnt(&builder, UINT32_C(0x0403));
        progress_emit_draw(&builder, UINT32_C(0x06004B00), UINT32_C(0x001F));
    }
    arm_set_label(&builder, PROGRESS_LABEL_DONE);
    progress_emit_vblank(&builder);
    arm_branch(&builder, ARM_CONDITION_AL, PROGRESS_LABEL_DONE, false);

    /* Return at the next VCOUNT 160 edge. */
    arm_set_label(&builder, PROGRESS_LABEL_VBLANK);
    arm_set_label(&builder, PROGRESS_LABEL_VBLANK_LEAVE);
    arm_emit(&builder, UINT32_C(0xE1D400B6)); /* LDRH r0, [r4, #6] */
    arm_emit(&builder, UINT32_C(0xE35000A0)); /* CMP r0, #160 */
    arm_branch(&builder, ARM_CONDITION_EQ, PROGRESS_LABEL_VBLANK_LEAVE, false);
    arm_set_label(&builder, PROGRESS_LABEL_VBLANK_ENTER);
    arm_emit(&builder, UINT32_C(0xE1D400B6));
    arm_emit(&builder, UINT32_C(0xE35000A0));
    arm_branch(&builder, ARM_CONDITION_NE, PROGRESS_LABEL_VBLANK_ENTER, false);
    arm_emit(&builder, UINT32_C(0xE12FFF1E)); /* BX lr */

    arm_set_label(&builder, PROGRESS_LABEL_DRAW);
    arm_emit(&builder, UINT32_C(0xE3A0A040)); /* MOV r10, #64 */
    arm_set_label(&builder, PROGRESS_LABEL_DRAW_PIXEL);
    arm_emit(&builder, UINT32_C(0xE1C980B0)); /* STRH r8, [r9] */
    arm_emit(&builder, UINT32_C(0xE2899002)); /* ADD r9, r9, #2 */
    arm_emit(&builder, UINT32_C(0xE25AA001)); /* SUBS r10, r10, #1 */
    arm_branch(&builder, ARM_CONDITION_NE, PROGRESS_LABEL_DRAW_PIXEL, false);
    arm_emit(&builder, UINT32_C(0xE12FFF1E)); /* BX lr */

    return arm_finish(&builder);
}

static void put_u16(uint8_t *image, size_t offset, uint16_t value)
{
    image[offset] = (uint8_t)(value & UINT16_C(0x00FF));
    image[offset + 1u] = (uint8_t)(value >> 8u);
}

static void put_u32(uint8_t *image, size_t offset, uint32_t value)
{
    image[offset] = (uint8_t)(value & UINT32_C(0x000000FF));
    image[offset + 1u] = (uint8_t)((value >> 8u) & UINT32_C(0x000000FF));
    image[offset + 2u] = (uint8_t)((value >> 16u) & UINT32_C(0x000000FF));
    image[offset + 3u] = (uint8_t)(value >> 24u);
}

static void put_direct_start_branch(uint8_t *image)
{
    /* ARM B from ROM offset 0 to 0xC0 skips the zero-filled header area. */
    put_u32(image, ARM_ENTRY_OFFSET, UINT32_C(0xEA00002E));
}

static void put_arm_mailbox(uint8_t *image, size_t base,
                            uint32_t state, uint32_t case_id,
                            bool write_completion)
{
    put_u32(image, base + 0x00u, UINT32_C(0xE59F1038)); /* LDR r1,[pc,#0x38] */
    put_u32(image, base + 0x04u, UINT32_C(0xE59F203C)); /* LDR r2,[pc,#0x3C] */
    put_u32(image, base + 0x08u, UINT32_C(0xE5812000)); /* STR r2,[r1,#0] */
    put_u32(image, base + 0x0Cu, UINT32_C(0xE59F2040)); /* LDR r2,[pc,#0x40] */
    put_u32(image, base + 0x10u, UINT32_C(0xE5812004)); /* STR r2,[r1,#4] */
    put_u32(image, base + 0x14u, UINT32_C(0xE59F2040));
    put_u32(image, base + 0x18u, UINT32_C(0xE5812008)); /* STR state */
    put_u32(image, base + 0x1Cu, UINT32_C(0xE59F2040));
    put_u32(image, base + 0x20u, UINT32_C(0xE581200C)); /* STR case_id */

    put_u32(image, base + 0x40u, MAILBOX_ADDRESS);
    put_u32(image, base + 0x48u, MAILBOX_MAGIC);
    put_u32(image, base + 0x54u, MAILBOX_VERSION);
    put_u32(image, base + 0x5Cu, state);
    put_u32(image, base + 0x64u, case_id);

    if (write_completion) {
        put_u32(image, base + 0x24u, UINT32_C(0xE59F2040));
        put_u32(image, base + 0x28u, UINT32_C(0xE5812010)); /* final marker */
        put_u32(image, base + 0x6Cu, MAILBOX_COMPLETION);
        put_u32(image, base + 0x2Cu, UINT32_C(0xEAFFFFFE)); /* bounded loop */
    } else {
        /* Keep an intentionally partial mailbox pending without running zeros. */
        put_u32(image, base + 0x24u, UINT32_C(0xEAFFFFFE));
    }
}

static bool make_path(char *out, size_t capacity, const char *directory,
                      const char *name)
{
    const int written = snprintf(out, capacity, "%s/%s", directory, name);

    return written >= 0 && (size_t)written < capacity;
}

static bool write_image(const char *directory, const char *name,
                        const uint8_t image[IMAGE_SIZE])
{
    char path[1024];
    FILE *file;
    bool okay;

    if (!make_path(path, sizeof path, directory, name)) {
        fputs("instruction-image: output path is too long\n", stderr);
        return false;
    }
    file = fopen(path, "wb");
    if (file == NULL) {
        fprintf(stderr, "instruction-image: cannot open output: %s\n", name);
        return false;
    }
    okay = fwrite(image, 1u, IMAGE_SIZE, file) == IMAGE_SIZE;
    if (fclose(file) != 0) {
        okay = false;
    }
    if (!okay) {
        fprintf(stderr, "instruction-image: cannot write complete image: %s\n",
                name);
    }
    return okay;
}

static void make_mailbox_image(uint8_t image[IMAGE_SIZE], uint32_t state,
                               uint32_t case_id, bool write_completion)
{
    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    put_arm_mailbox(image, ARM_CODE_OFFSET, state, case_id, write_completion);
}

static void make_timer0_polling_image(uint8_t image[IMAGE_SIZE],
                                      bool timer_enabled)
{
    const uint32_t timer_control = timer_enabled ? UINT32_C(0xC0) :
                                                   UINT32_C(0x40);
    const uint32_t timer_reload_and_control =
        UINT32_C(0x0000FFFF) | (timer_control << 16u);

    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);

    /* Load Timer 0's 16-bit reload/control pair and start it (or leave only
     * its IRQ-enable bit set in the disabled control image). */
    put_u32(image, ARM_CODE_OFFSET + 0x00u, UINT32_C(0xE59F0038));
    put_u32(image, ARM_CODE_OFFSET + 0x04u, UINT32_C(0xE59F1038));
    put_u32(image, ARM_CODE_OFFSET + 0x08u, UINT32_C(0xE5801000));

    /* Poll Timer 0's IF bit directly. IE and IME are not implemented by the
     * current model and are not needed to observe the device request. */
    put_u32(image, ARM_CODE_OFFSET + 0x0Cu, UINT32_C(0xE59F303C));
    put_u32(image, ARM_CODE_OFFSET + 0x10u, UINT32_C(0xE1D340B0));
    put_u32(image, ARM_CODE_OFFSET + 0x14u, UINT32_C(0xE3140008));
    put_u32(image, ARM_CODE_OFFSET + 0x18u, UINT32_C(0x0AFFFFFC));
    put_u32(image, ARM_CODE_OFFSET + 0x1Cu, UINT32_C(0xEA000017));

    put_u32(image, ARM_CODE_OFFSET + 0x40u, UINT32_C(0x04000100));
    put_u32(image, ARM_CODE_OFFSET + 0x44u, timer_reload_and_control);
    put_u32(image, ARM_CODE_OFFSET + 0x50u, UINT32_C(0x04000202));

    put_arm_mailbox(image, ARM_CODE_OFFSET + TIMER0_MAILBOX_OFFSET,
                    UINT32_C(2), UINT32_C(7001), true);
}

static void make_loop_image(uint8_t image[IMAGE_SIZE])
{
    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    put_u32(image, ARM_CODE_OFFSET, UINT32_C(0xEAFFFFFE)); /* B . */
}

/* Project-authored, generated screen-on HALT loop for the identical-hash
 * proof. It writes a mode-3 VRAM pattern, enables the VBlank IRQ and IME,
 * then repeats `swi Halt` and an IF acknowledgement. No third-party or
 * private bytes are used and no BIOS is required. The loop is silent by
 * design, so its PCM hash proves only that silence is unchanged. */
static bool make_halt_loop_image(uint8_t image[IMAGE_SIZE])
{
    arm_image_builder builder = { 0 };

    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    builder.image = image;
    builder.cursor = ARM_CODE_OFFSET;
    builder.capacity = IMAGE_SIZE;
    builder.okay = true;

    /* DISPCNT: mode 3 plus BG2. The following halfword write leaves the
     * DISPSTAT VBlank-IRQ enable set; a word store there would clear it. */
    arm_load_literal(&builder, 0u, UINT32_C(0x04000000), ARM_CONDITION_AL);
    arm_load_literal(&builder, 1u, UINT32_C(0x0403), ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE5801000)); /* STR r1, [r0] */
    arm_load_literal(&builder, 1u, UINT32_C(0x0008), ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE1C010B4)); /* STRH r1, [r0, #4] */

    /* A non-black VRAM pattern: four words of 0x001F001F at the frame start. */
    arm_load_literal(&builder, 3u, UINT32_C(0x06000000), ARM_CONDITION_AL);
    arm_load_literal(&builder, 2u, UINT32_C(0x001F001F), ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE5832000)); /* STR r2, [r3] */
    arm_emit(&builder, UINT32_C(0xE5832004)); /* STR r2, [r3, #4] */
    arm_emit(&builder, UINT32_C(0xE5832008)); /* STR r2, [r3, #8] */
    arm_emit(&builder, UINT32_C(0xE583200C)); /* STR r2, [r3, #12] */

    /* Enable the VBlank IRQ (IE bit 0) and the interrupt master enable. */
    arm_load_literal(&builder, 2u, UINT32_C(0x04000200), ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE3A04001)); /* MOV r4, #1 */
    arm_emit(&builder, UINT32_C(0xE5824000)); /* STR r4, [r2] */
    arm_load_literal(&builder, 2u, UINT32_C(0x04000208), ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE5824000)); /* STR r4, [r2] */

    arm_set_label(&builder, ARM_LABEL_HALT_LOOP);
    arm_emit(&builder, UINT32_C(0xEF020000)); /* SWI #0x02 (Halt) */
    arm_load_literal(&builder, 2u, UINT32_C(0x04000202), ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE1C240B0)); /* STRH r4, [r2]: ack VBlank */
    arm_branch(&builder, ARM_CONDITION_AL, ARM_LABEL_HALT_LOOP, false);

    return arm_finish(&builder);
}

static void make_exception_image(uint8_t image[IMAGE_SIZE], uint32_t opcode)
{
    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    put_u32(image, ARM_CODE_OFFSET, opcode);
}

/* ARM-only owned fixture layout (0x240 bytes):
 *   0x000 entry branch -> 0x138
 *   0xC0  five-word PASS mailbox (success branch target)
 *   0x138 instruction block
 *   0x188 literal pool (eight words, 0x188..0x1A7)
 *   0x1B8 fixed copy/fill source words
 * THUMB_CODE_OFFSET (0x1A0) is reserved for the separate Thumb fixtures and is
 * intentionally unused here: this image contains no Thumb code, so the literal
 * pool overlapping 0x1A0 is harmless. make_hle_cpuset_image rejects any
 * literal pool that would reach HLE_CPUSET_DATA_OFFSET. */
enum {
    HLE_CPUSET_MAILBOX_OFFSET = 0xC0u,
    HLE_CPUSET_CODE_OFFSET = 0x138u,
    HLE_CPUSET_DATA_OFFSET = 0x1B8u
};

static void arm_emit_unconditional_branch_to(arm_image_builder *builder,
                                             size_t target)
{
    const int64_t delta =
        (int64_t)target - (int64_t)(builder->cursor + 8u);
    const int64_t word_offset = delta / 4;

    arm_emit(builder, UINT32_C(0xEA000000) |
                          ((uint32_t)word_offset & UINT32_C(0x00FFFFFF)));
}

/* ARM-only owned fixture: one 32-bit CpuSet copy and one 32-bit CpuSet fill
 * through SWI 0x0B, verified in-guest before the five-word PASS mailbox.
 * The mailbox lives first (reachable only by the success branch) and the
 * instruction block starts after it, keeping the literal pool forward of the
 * code and clear of the fixed source/fill data at HLE_CPUSET_DATA_OFFSET.
 * No Thumb code exists here; the reserved THUMB_CODE_OFFSET (0x1A0) is
 * intentionally unused by this image. */
static bool make_hle_cpuset_image(uint8_t image[IMAGE_SIZE])
{
    arm_image_builder builder = { 0 };
    const uint32_t copy_value = UINT32_C(0x55667788);
    const uint32_t fill_value = UINT32_C(0x11223344);
    const uint32_t copy_source =
        UINT32_C(0x08000000) + HLE_CPUSET_DATA_OFFSET;
    const uint32_t fill_source = copy_source + 4u;
    const uint32_t copy_destination = UINT32_C(0x03001000);
    const uint32_t fill_destination = UINT32_C(0x03001010);
    const uint32_t copy_control = UINT32_C(0x04000001); /* 32-bit, 1 unit */
    const uint32_t fill_control = UINT32_C(0x05000001); /* fill|32-bit, 1 */
    const size_t fail_label = 0u;

    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    /* Redirect the entry branch to the CpuSet block after the mailbox. */
    put_u32(image, ARM_ENTRY_OFFSET,
            UINT32_C(0xEA000000) |
                ((uint32_t)((HLE_CPUSET_CODE_OFFSET - 8u) / 4u)));
    put_u32(image, HLE_CPUSET_DATA_OFFSET, copy_value);
    put_u32(image, HLE_CPUSET_DATA_OFFSET + 4u, fill_value);

    builder.image = image;
    builder.cursor = HLE_CPUSET_CODE_OFFSET;
    builder.capacity = IMAGE_SIZE;
    builder.okay = true;

    /* CpuSet copy: r0 = ROM source, r1 = IWRAM destination, r2 = control. */
    arm_load_literal(&builder, 0u, copy_source, ARM_CONDITION_AL);
    arm_load_literal(&builder, 1u, copy_destination, ARM_CONDITION_AL);
    arm_load_literal(&builder, 2u, copy_control, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xEF0B0000)); /* SWI 0x0B CpuSet */

    /* CpuSet fill: r0 addresses the fixed fill word, not the value itself. */
    arm_load_literal(&builder, 0u, fill_source, ARM_CONDITION_AL);
    arm_load_literal(&builder, 1u, fill_destination, ARM_CONDITION_AL);
    arm_load_literal(&builder, 2u, fill_control, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xEF0B0000));

    /* In-guest verification of the copied and filled destination words. */
    arm_load_literal(&builder, 3u, copy_destination, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE5934000)); /* LDR r4, [r3] */
    arm_load_literal(&builder, 5u, copy_value, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE1540005)); /* CMP r4, r5 */
    arm_branch(&builder, ARM_CONDITION_NE, fail_label, false);

    arm_load_literal(&builder, 3u, fill_destination, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE5934000));
    arm_load_literal(&builder, 5u, fill_value, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE1540005));
    arm_branch(&builder, ARM_CONDITION_NE, fail_label, false);

    arm_emit_unconditional_branch_to(&builder, HLE_CPUSET_MAILBOX_OFFSET);

    /* A mismatch never writes PASS; it holds a bounded loop for the runner. */
    arm_set_label(&builder, fail_label);
    arm_emit(&builder, UINT32_C(0xEAFFFFFE));

    /* The literal pool is written immediately after the instruction block.
     * Refuse assembly before arm_finish writes it if the pool would reach the
     * fixed copy/fill source words at HLE_CPUSET_DATA_OFFSET. */
    if (builder.cursor + builder.literal_count * 4u > HLE_CPUSET_DATA_OFFSET) {
        return false;
    }
    if (!arm_finish(&builder)) {
        return false;
    }
    put_arm_mailbox(image, HLE_CPUSET_MAILBOX_OFFSET, UINT32_C(2),
                    UINT32_C(4801), true);
    return true;
}

enum {
    HLE_CPUFASTSET_MAILBOX_OFFSET = 0xC0u,
    HLE_CPUFASTSET_CODE_OFFSET = 0x138u,
    HLE_CPUFASTSET_DATA_OFFSET = 0x1E0u
};

/* ARM-only owned fixture: one 32-bit CpuFastSet copy and one 32-bit CpuFastSet
 * fill through SWI 0x0C, both with a non-multiple-of-8 count of 1, verified
 * in-guest before the five-word PASS mailbox. The count rounds up to eight
 * words, so the guest checks destination word 0 and the rounded word 7.
 * The instruction block and literal pool live below HLE_CPUFASTSET_DATA_OFFSET
 * (0x1E0); the eight distinct source words occupy 0x1E0..0x1FF. This image
 * contains no Thumb code, so the reserved THUMB_CODE_OFFSET (0x1A0) may be
 * overlapped by the literal pool harmlessly. */
static bool make_hle_cpufastset_image(uint8_t image[IMAGE_SIZE])
{
    arm_image_builder builder = { 0 };
    const uint32_t source_words[8] = {
        UINT32_C(0x55667788), UINT32_C(0x11223344),
        UINT32_C(0x99AABBCC), UINT32_C(0xDDEEFF00),
        UINT32_C(0x01234567), UINT32_C(0x89ABCDEF),
        UINT32_C(0xFEDCBA98), UINT32_C(0x76543210)
    };
    const uint32_t copy_source =
        UINT32_C(0x08000000) + HLE_CPUFASTSET_DATA_OFFSET;
    const uint32_t fill_source = copy_source + 4u;
    const uint32_t copy_destination = UINT32_C(0x03001000);
    const uint32_t fill_destination = UINT32_C(0x03001040);
    const uint32_t copy_control = UINT32_C(0x00000001); /* count 1, copy */
    const uint32_t fill_control = UINT32_C(0x01000001); /* fill, count 1 */
    const size_t fail_label = 0u;
    size_t index;

    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    /* Redirect the entry branch to the CpuFastSet block after the mailbox. */
    put_u32(image, ARM_ENTRY_OFFSET,
            UINT32_C(0xEA000000) |
                ((uint32_t)((HLE_CPUFASTSET_CODE_OFFSET - 8u) / 4u)));
    for (index = 0u; index < 8u; ++index) {
        put_u32(image, HLE_CPUFASTSET_DATA_OFFSET + index * 4u,
                source_words[index]);
    }

    builder.image = image;
    builder.cursor = HLE_CPUFASTSET_CODE_OFFSET;
    builder.capacity = IMAGE_SIZE;
    builder.okay = true;

    /* CpuFastSet copy: r0 = ROM source, r1 = IWRAM destination, r2 = count. */
    arm_load_literal(&builder, 0u, copy_source, ARM_CONDITION_AL);
    arm_load_literal(&builder, 1u, copy_destination, ARM_CONDITION_AL);
    arm_load_literal(&builder, 2u, copy_control, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xEF0C0000)); /* SWI 0x0C CpuFastSet */

    /* r3 is unspecified by the service contract, so reload the destination. */
    arm_load_literal(&builder, 3u, copy_destination, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE5934000)); /* LDR r4, [r3] */
    arm_load_literal(&builder, 5u, source_words[0], ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE1540005)); /* CMP r4, r5 */
    arm_branch(&builder, ARM_CONDITION_NE, fail_label, false);
    arm_emit(&builder, UINT32_C(0xE593401C)); /* LDR r4, [r3, #28] */
    arm_load_literal(&builder, 5u, source_words[7], ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE1540005));
    arm_branch(&builder, ARM_CONDITION_NE, fail_label, false);

    /* CpuFastSet fill: the fixed word at 0x1E4 replicates across eight words. */
    arm_load_literal(&builder, 0u, fill_source, ARM_CONDITION_AL);
    arm_load_literal(&builder, 1u, fill_destination, ARM_CONDITION_AL);
    arm_load_literal(&builder, 2u, fill_control, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xEF0C0000));

    arm_load_literal(&builder, 3u, fill_destination, ARM_CONDITION_AL);
    arm_load_literal(&builder, 5u, source_words[1], ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE5934000));
    arm_emit(&builder, UINT32_C(0xE1540005));
    arm_branch(&builder, ARM_CONDITION_NE, fail_label, false);
    arm_emit(&builder, UINT32_C(0xE593401C));
    arm_emit(&builder, UINT32_C(0xE1540005));
    arm_branch(&builder, ARM_CONDITION_NE, fail_label, false);

    arm_emit_unconditional_branch_to(&builder, HLE_CPUFASTSET_MAILBOX_OFFSET);

    /* A mismatch never writes PASS; it holds a bounded loop for the runner. */
    arm_set_label(&builder, fail_label);
    arm_emit(&builder, UINT32_C(0xEAFFFFFE));

    /* The literal pool is written immediately after the instruction block.
     * Refuse assembly before arm_finish writes it if the pool would reach the
     * fixed source words at HLE_CPUFASTSET_DATA_OFFSET. */
    if (builder.cursor + builder.literal_count * 4u >
        HLE_CPUFASTSET_DATA_OFFSET) {
        return false;
    }
    if (!arm_finish(&builder)) {
        return false;
    }
    put_arm_mailbox(image, HLE_CPUFASTSET_MAILBOX_OFFSET, UINT32_C(2),
                    UINT32_C(4802), true);
    return true;
}

/* ARM-only owned fixture: program DMA0 for an immediate 16-bit transfer from
 * EWRAM to the Timer 0 register window, which the transfer guard still refuses.
 * Writing DMA0CNT_H starts the transfer; the runner then stops on the named
 * dma-unit-refusal status. No mailbox is needed: the refusal is terminal. */
enum {
    DMA_UNIT_REFUSAL_CODE_OFFSET = 0x80u
};

static bool make_dma_unit_refusal_image(uint8_t image[IMAGE_SIZE])
{
    arm_image_builder builder = { 0 };
    const uint32_t dma_base = UINT32_C(0x040000B0);
    const uint32_t source_address = UINT32_C(0x02000000);
    const uint32_t destination_address = UINT32_C(0x04000100);
    const uint32_t count = UINT32_C(1);
    const uint32_t control = UINT32_C(0x8000); /* enable, 16-bit, immediate */

    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    /* Redirect the entry branch to the DMA program after the header. */
    put_u32(image, ARM_ENTRY_OFFSET,
            UINT32_C(0xEA000000) |
                ((uint32_t)((DMA_UNIT_REFUSAL_CODE_OFFSET - 8u) / 4u)));

    builder.image = image;
    builder.cursor = DMA_UNIT_REFUSAL_CODE_OFFSET;
    builder.capacity = IMAGE_SIZE;
    builder.okay = true;

    arm_load_literal(&builder, 0u, dma_base, ARM_CONDITION_AL);
    arm_load_literal(&builder, 1u, source_address, ARM_CONDITION_AL);
    arm_load_literal(&builder, 2u, destination_address, ARM_CONDITION_AL);
    arm_load_literal(&builder, 3u, count, ARM_CONDITION_AL);
    arm_load_literal(&builder, 4u, control, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE5801000)); /* STR r1, [r0] DMA0SAD */
    arm_emit(&builder, UINT32_C(0xE5802004)); /* STR r2, [r0, #4] DMA0DAD */
    arm_emit(&builder, UINT32_C(0xE5803008)); /* STR r3, [r0, #8] DMA0CNT_L */
    arm_emit(&builder, UINT32_C(0xE1C040BA)); /* STRH r4, [r0, #0xA] CNT_H */
    arm_emit(&builder, UINT32_C(0xEAFFFFFE)); /* B . */
    return arm_finish(&builder);
}

/* ARM-only owned fixtures: program DMA0 for an immediate 16-bit transfer from
 * EWRAM to a caller-supplied destination that the destination policy refuses.
 * The transfer guard refuses the unit and the runner stops on the named
 * dma-unit-refusal status. No mailbox is needed: the refusal is terminal. */
static bool make_dma_destination_refusal_image(uint8_t image[IMAGE_SIZE],
                                               uint32_t destination_address,
                                               uint32_t control)
{
    arm_image_builder builder = { 0 };
    const uint32_t dma_base = UINT32_C(0x040000B0);
    const uint32_t source_address = UINT32_C(0x02000000);
    const uint32_t count = UINT32_C(1);

    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    /* Redirect the entry branch to the DMA program after the header. */
    put_u32(image, ARM_ENTRY_OFFSET,
            UINT32_C(0xEA000000) |
                ((uint32_t)((DMA_UNIT_REFUSAL_CODE_OFFSET - 8u) / 4u)));

    builder.image = image;
    builder.cursor = DMA_UNIT_REFUSAL_CODE_OFFSET;
    builder.capacity = IMAGE_SIZE;
    builder.okay = true;

    arm_load_literal(&builder, 0u, dma_base, ARM_CONDITION_AL);
    arm_load_literal(&builder, 1u, source_address, ARM_CONDITION_AL);
    arm_load_literal(&builder, 2u, destination_address, ARM_CONDITION_AL);
    arm_load_literal(&builder, 3u, count, ARM_CONDITION_AL);
    arm_load_literal(&builder, 4u, control, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE5801000)); /* STR r1, [r0] DMA0SAD */
    arm_emit(&builder, UINT32_C(0xE5802004)); /* STR r2, [r0, #4] DMA0DAD */
    arm_emit(&builder, UINT32_C(0xE5803008)); /* STR r3, [r0, #8] DMA0CNT_L */
    arm_emit(&builder, UINT32_C(0xE1C040BA)); /* STRH r4, [r0, #0xA] CNT_H */
    arm_emit(&builder, UINT32_C(0xEAFFFFFE)); /* B . (bounded after refusal) */
    return arm_finish(&builder);
}

/* ARM-only owned fixtures: program DMA0 for one immediate transfer from EWRAM
 * to an allowed I/O destination, then branch to a five-word PASS mailbox. The
 * destination guard admits the write, the DMA unit completes, and the guest
 * continues, so the runner classifies the result as PASS. */
enum {
    DMA_DESTINATION_CODE_OFFSET = 0x80u,
    DMA_DESTINATION_MAILBOX_OFFSET = 0x100u
};

static bool make_dma_destination_pass_image(uint8_t image[IMAGE_SIZE],
                                            uint32_t destination_address,
                                            uint32_t control,
                                            uint32_t case_id)
{
    arm_image_builder builder = { 0 };
    const uint32_t dma_base = UINT32_C(0x040000B0);
    const uint32_t source_address = UINT32_C(0x02000000);
    const uint32_t count = UINT32_C(1);

    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    /* Redirect the entry branch to the DMA program after the header. */
    put_u32(image, ARM_ENTRY_OFFSET,
            UINT32_C(0xEA000000) |
                ((uint32_t)((DMA_DESTINATION_CODE_OFFSET - 8u) / 4u)));

    builder.image = image;
    builder.cursor = DMA_DESTINATION_CODE_OFFSET;
    builder.capacity = IMAGE_SIZE;
    builder.okay = true;

    arm_load_literal(&builder, 0u, dma_base, ARM_CONDITION_AL);
    arm_load_literal(&builder, 1u, source_address, ARM_CONDITION_AL);
    arm_load_literal(&builder, 2u, destination_address, ARM_CONDITION_AL);
    arm_load_literal(&builder, 3u, count, ARM_CONDITION_AL);
    arm_load_literal(&builder, 4u, control, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE5801000)); /* STR r1, [r0] DMA0SAD */
    arm_emit(&builder, UINT32_C(0xE5802004)); /* STR r2, [r0, #4] DMA0DAD */
    arm_emit(&builder, UINT32_C(0xE5803008)); /* STR r3, [r0, #8] DMA0CNT_L */
    arm_emit(&builder, UINT32_C(0xE1C040BA)); /* STRH r4, [r0, #0xA] CNT_H */
    /* Writing CNT_H starts the immediate transfer; continue to the mailbox. */
    arm_emit_unconditional_branch_to(&builder, DMA_DESTINATION_MAILBOX_OFFSET);
    if (!arm_finish(&builder)) {
        return false;
    }
    put_arm_mailbox(image, DMA_DESTINATION_MAILBOX_OFFSET, UINT32_C(2),
                    case_id, true);
    return true;
}

static bool make_dma_bg_scroll_image(uint8_t image[IMAGE_SIZE])
{
    /* BG2 horizontal/vertical scroll: 16-bit, enable, immediate. */
    return make_dma_destination_pass_image(image, UINT32_C(0x04000010),
                                           UINT32_C(0x8000),
                                           UINT32_C(0x5801));
}

static bool make_dma_sound_fifo_image(uint8_t image[IMAGE_SIZE])
{
    /* Sound FIFO A: 32-bit, enable, immediate. */
    return make_dma_destination_pass_image(image, UINT32_C(0x040000A0),
                                           UINT32_C(0x8400),
                                           UINT32_C(0x5802));
}

/* ARM-only owned fixture: program DMA0 for an immediate 16-bit transfer from
 * EWRAM to 0x04000058, the I/O gap between the PPU window end (0x04000056)
 * and the sound window start (0x04000060). The transfer guard refuses it and
 * the runner stops on the named dma-unit-refusal status. No mailbox is needed:
 * the refusal is terminal. */
static bool make_dma_unmapped_refusal_image(uint8_t image[IMAGE_SIZE])
{
    arm_image_builder builder = { 0 };
    const uint32_t dma_base = UINT32_C(0x040000B0);
    const uint32_t source_address = UINT32_C(0x02000000);
    const uint32_t destination_address = UINT32_C(0x04000058);
    const uint32_t count = UINT32_C(1);
    const uint32_t control = UINT32_C(0x8000); /* enable, 16-bit, immediate */

    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    /* Redirect the entry branch to the DMA program after the header. */
    put_u32(image, ARM_ENTRY_OFFSET,
            UINT32_C(0xEA000000) |
                ((uint32_t)((DMA_DESTINATION_CODE_OFFSET - 8u) / 4u)));

    builder.image = image;
    builder.cursor = DMA_DESTINATION_CODE_OFFSET;
    builder.capacity = IMAGE_SIZE;
    builder.okay = true;

    arm_load_literal(&builder, 0u, dma_base, ARM_CONDITION_AL);
    arm_load_literal(&builder, 1u, source_address, ARM_CONDITION_AL);
    arm_load_literal(&builder, 2u, destination_address, ARM_CONDITION_AL);
    arm_load_literal(&builder, 3u, count, ARM_CONDITION_AL);
    arm_load_literal(&builder, 4u, control, ARM_CONDITION_AL);
    arm_emit(&builder, UINT32_C(0xE5801000)); /* STR r1, [r0] DMA0SAD */
    arm_emit(&builder, UINT32_C(0xE5802004)); /* STR r2, [r0, #4] DMA0DAD */
    arm_emit(&builder, UINT32_C(0xE5803008)); /* STR r3, [r0, #8] DMA0CNT_L */
    arm_emit(&builder, UINT32_C(0xE1C040BA)); /* STRH r4, [r0, #0xA] CNT_H */
    arm_emit(&builder, UINT32_C(0xEAFFFFFE)); /* B . (bounded after refusal) */
    return arm_finish(&builder);
}

/* ARM and Thumb owned fixtures: the guest seeds four EWRAM words, switches to
 * Thumb, and programs DMA0 with one STMIA r3!, {r0,r1,r2} whose third word is
 * the caller-supplied DMA0 control word. Back in ARM state it waits for the
 * transferred value 0x33 and reports a PASS mailbox only when the destination
 * word was reloaded (0x03000104 untouched), otherwise a FAIL mailbox. A
 * refused control word stops the guest on the STMIA before any mailbox. */
enum {
    DMA_STMIA_SETUP_OFFSET = 0x80u,
    DMA_STMIA_PASS_OFFSET = 0xC0u,
    DMA_STMIA_FAIL_OFFSET = 0x130u,
    DMA_STMIA_THUMB_OFFSET = 0x1A0u,
    DMA_STMIA_POOL_OFFSET = 0x1B0u,
    DMA_STMIA_VERIFY_OFFSET = 0x1C4u,
    DMA_STMIA_CASE_ID = 0x6301u
};

static bool make_dma_stmia_image(uint8_t image[IMAGE_SIZE], uint32_t control)
{
    arm_image_builder setup = { 0 };
    arm_image_builder verify = { 0 };
    const uint32_t thumb_values[5] = {
        UINT32_C(0x02000000), /* r0: DMA0SAD */
        UINT32_C(0x03000100), /* r1: DMA0DAD */
        control,              /* r2: DMA0CNT, count 1 */
        UINT32_C(0x040000B0), /* r3: DMA0 register base */
        UINT32_C(0x08000000) + DMA_STMIA_VERIFY_OFFSET /* r4: ARM return */
    };
    const size_t wait_label = 0u;
    const size_t done_label = 1u;
    const size_t fail_label = 2u;
    uint32_t index;

    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    put_u32(image, ARM_ENTRY_OFFSET,
            UINT32_C(0xEA000000) |
                ((uint32_t)((DMA_STMIA_SETUP_OFFSET - 8u) / 4u)));

    setup.image = image;
    setup.cursor = DMA_STMIA_SETUP_OFFSET;
    setup.capacity = DMA_STMIA_PASS_OFFSET;
    setup.okay = true;
    arm_load_literal(&setup, 0u, UINT32_C(0x02000000), ARM_CONDITION_AL);
    for (index = 0u; index < 4u; ++index) {
        arm_emit(&setup, UINT32_C(0xE3A01000) |
                             (UINT32_C(0x11) * (index + 1u))); /* MOV r1 */
        arm_emit(&setup, UINT32_C(0xE5801000) | (index * 4u)); /* STR r1 */
    }
    arm_load_literal(&setup, 4u,
                     UINT32_C(0x08000001) + DMA_STMIA_THUMB_OFFSET,
                     ARM_CONDITION_AL);
    arm_emit(&setup, UINT32_C(0xE12FFF14)); /* BX r4 */
    if (!arm_finish(&setup)) {
        return false;
    }

    for (index = 0u; index < 5u; ++index) {
        const uint32_t at = DMA_STMIA_THUMB_OFFSET + index * 2u;
        const uint32_t literal = DMA_STMIA_POOL_OFFSET + index * 4u;
        const uint32_t base = (at + 4u) & ~UINT32_C(3);

        put_u16(image, at, (uint16_t)(UINT32_C(0x4800) | (index << 8u) |
                                      ((literal - base) / 4u)));
        put_u32(image, literal, thumb_values[index]);
    }
    put_u16(image, DMA_STMIA_THUMB_OFFSET + 10u,
            UINT16_C(0xC307)); /* STMIA r3!, {r0,r1,r2} */
    put_u16(image, DMA_STMIA_THUMB_OFFSET + 12u, UINT16_C(0x4720)); /* BX r4 */

    verify.image = image;
    verify.cursor = DMA_STMIA_VERIFY_OFFSET;
    verify.capacity = IMAGE_SIZE;
    verify.okay = true;
    arm_load_literal(&verify, 5u, UINT32_C(0x03000100), ARM_CONDITION_AL);
    arm_set_label(&verify, wait_label);
    arm_emit(&verify, UINT32_C(0xE5956000)); /* LDR r6, [r5] */
    arm_emit(&verify, UINT32_C(0xE3560033)); /* CMP r6, #0x33 */
    arm_branch(&verify, ARM_CONDITION_EQ, done_label, false);
    arm_emit(&verify, UINT32_C(0xE5956008)); /* LDR r6, [r5, #8] */
    arm_emit(&verify, UINT32_C(0xE3560033));
    arm_branch(&verify, ARM_CONDITION_NE, wait_label, false);
    arm_set_label(&verify, done_label);
    arm_emit(&verify, UINT32_C(0xE5956000));
    arm_emit(&verify, UINT32_C(0xE3560033));
    arm_branch(&verify, ARM_CONDITION_NE, fail_label, false);
    arm_emit(&verify, UINT32_C(0xE5956004)); /* LDR r6, [r5, #4] */
    arm_emit(&verify, UINT32_C(0xE3560000)); /* CMP r6, #0 */
    arm_branch(&verify, ARM_CONDITION_NE, fail_label, false);
    arm_emit_unconditional_branch_to(&verify, DMA_STMIA_PASS_OFFSET);
    arm_set_label(&verify, fail_label);
    arm_emit_unconditional_branch_to(&verify, DMA_STMIA_FAIL_OFFSET);
    if (!arm_finish(&verify)) {
        return false;
    }
    put_arm_mailbox(image, DMA_STMIA_PASS_OFFSET, UINT32_C(2),
                    DMA_STMIA_CASE_ID, true);
    put_arm_mailbox(image, DMA_STMIA_FAIL_OFFSET, UINT32_C(3),
                    DMA_STMIA_CASE_ID, true);
    return true;
}

static void make_register_arm_image(uint8_t image[IMAGE_SIZE], uint32_t value)
{
    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    put_u32(image, ARM_CODE_OFFSET, UINT32_C(0xE3A0C000) | (value & 0xFFu));
    put_u32(image, ARM_CODE_OFFSET + 4u, UINT32_C(0xEAFFFFFE)); /* B . */
}

static void make_register_arm_stop_image(uint8_t image[IMAGE_SIZE])
{
    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    put_u32(image, ARM_CODE_OFFSET, UINT32_C(0xEE000010)); /* coprocessor */
}

static void make_register_thumb_image(uint8_t image[IMAGE_SIZE], uint16_t value)
{
    const size_t thumb_entry_offset = 0xD0u;

    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);
    put_u32(image, ARM_CODE_OFFSET, UINT32_C(0xE59F0000)); /* LDR r0,[pc] */
    put_u32(image, ARM_CODE_OFFSET + 4u, UINT32_C(0xE12FFF10)); /* BX r0 */
    put_u32(image, ARM_CODE_OFFSET + 8u,
            UINT32_C(0x08000000) + (uint32_t)thumb_entry_offset + 1u);
    put_u16(image, thumb_entry_offset, (uint16_t)(UINT16_C(0x2700) | value));
    put_u16(image, thumb_entry_offset + 2u, UINT16_C(0xE7FE)); /* B . */
}

static void make_thumb_bx_image(uint8_t image[IMAGE_SIZE])
{
    memset(image, 0, IMAGE_SIZE);
    put_direct_start_branch(image);

    /* ARM loads a Thumb target and ARM return address, then switches via BX. */
    put_u32(image, ARM_CODE_OFFSET + 0x00u, UINT32_C(0xE59F0038));
    put_u32(image, ARM_CODE_OFFSET + 0x04u, UINT32_C(0xE59F103C));
    put_u32(image, ARM_CODE_OFFSET + 0x08u, UINT32_C(0xE12FFF10)); /* BX r0 */
    put_u32(image, ARM_CODE_OFFSET + 0x40u,
            UINT32_C(0x08000000) + (uint32_t)THUMB_CODE_OFFSET + 1u);
    put_u32(image, ARM_CODE_OFFSET + 0x48u,
            UINT32_C(0x08000000) + UINT32_C(0x120));

    /* Thumb MOV r2,#42 then BX r1 returns to the ARM mailbox program. */
    put_u16(image, THUMB_CODE_OFFSET, UINT16_C(0x222A));
    put_u16(image, THUMB_CODE_OFFSET + 2u, UINT16_C(0x4708)); /* BX r1 */
    put_arm_mailbox(image, 0x120u, UINT32_C(2), UINT32_C(0x9005), true);
}

static bool generate_all(const char *directory, bool include_local_timer0,
                         bool include_local_playable0,
                         bool include_local_playable0_interactive)
{
    uint8_t image[IMAGE_SIZE];
    uint8_t playable0_image[PLAYABLE0_IMAGE_SIZE];
    bool okay = true;

    make_mailbox_image(image, UINT32_C(2), UINT32_C(0x9001), true);
    okay = write_image(directory, "owned-arm-pass.gba", image) && okay;

    make_mailbox_image(image, UINT32_C(2), 0u, true);
    okay = write_image(directory, "owned-arm-pass-zero-case.gba", image) &&
           okay;

    make_mailbox_image(image, UINT32_C(3), UINT32_C(0x9002), true);
    okay = write_image(directory, "owned-arm-fail.gba", image) && okay;

    make_mailbox_image(image, UINT32_C(2), UINT32_C(0x9003), false);
    okay = write_image(directory, "owned-arm-partial.gba", image) && okay;

    make_loop_image(image);
    okay = write_image(directory, "owned-arm-loop.gba", image) && okay;

    if (!make_halt_loop_image(image)) {
        fputs("instruction-image: could not assemble HALT loop guest\n",
              stderr);
        return false;
    }
    okay = write_image(directory, "owned-halt-loop.gba", image) && okay;

    make_exception_image(image, UINT32_C(0xEF000042)); /* SWI #0x42 */
    okay = write_image(directory, "owned-arm-swi.gba", image) && okay;

    make_exception_image(image, UINT32_C(0xEF160000)); /* SWI #0x16 */
    okay = write_image(directory, "owned-hle-unrecorded-swi.gba", image) &&
           okay;

    if (!make_hle_cpuset_image(image)) {
        fputs("instruction-image: could not assemble HLE CpuSet guest\n",
              stderr);
        return false;
    }
    okay = write_image(directory, "owned-hle-cpuset.gba", image) && okay;

    if (!make_hle_cpufastset_image(image)) {
        fputs("instruction-image: could not assemble HLE CpuFastSet guest\n",
              stderr);
        return false;
    }
    okay = write_image(directory, "owned-hle-cpufastset.gba", image) && okay;

    if (!make_dma_unit_refusal_image(image)) {
        fputs("instruction-image: could not assemble DMA unit-refusal guest\n",
              stderr);
        return false;
    }
    okay = write_image(directory, "owned-dma-unit-refusal.gba", image) && okay;

    if (!make_dma_destination_refusal_image(image, UINT32_C(0x04000130),
                                            UINT32_C(0x8000))) {
        fputs("instruction-image: could not assemble DMA keypad-refusal guest\n",
              stderr);
        return false;
    }
    okay = write_image(directory, "owned-dma-keypad-refusal.gba", image) &&
           okay;

    if (!make_dma_destination_refusal_image(image, UINT32_C(0x040000B0),
                                            UINT32_C(0x8000))) {
        fputs("instruction-image: could not assemble DMA control-refusal guest\n",
              stderr);
        return false;
    }
    okay = write_image(directory, "owned-dma-control-refusal.gba", image) &&
           okay;

    if (!make_dma_destination_refusal_image(image, UINT32_C(0x040000AA),
                                            UINT32_C(0x8000))) {
        fputs("instruction-image: could not assemble DMA sound-gap-refusal guest\n",
              stderr);
        return false;
    }
    okay = write_image(directory, "owned-dma-sound-gap-refusal.gba", image) &&
           okay;

    if (!make_dma_bg_scroll_image(image)) {
        fputs("instruction-image: could not assemble DMA BG-scroll guest\n",
              stderr);
        return false;
    }
    okay = write_image(directory, "owned-dma-bg-scroll.gba", image) && okay;

    if (!make_dma_sound_fifo_image(image)) {
        fputs("instruction-image: could not assemble DMA sound-FIFO guest\n",
              stderr);
        return false;
    }
    okay = write_image(directory, "owned-dma-sound-fifo.gba", image) && okay;

    if (!make_dma_unmapped_refusal_image(image)) {
        fputs("instruction-image: could not assemble DMA unmapped-refusal guest\n",
              stderr);
        return false;
    }
    okay = write_image(directory, "owned-dma-unmapped-refusal.gba", image) &&
           okay;

    /* Source mode 3 (0xA7800001) stays refused on every channel and mask. */
    if (!make_dma_stmia_image(image, UINT32_C(0xA7800001))) {
        fputs("instruction-image: could not assemble DMA source-control-refusal guest\n",
              stderr);
        return false;
    }
    okay = write_image(directory, "owned-dma-source-control-refusal.gba",
                       image) && okay;

    /* HBlank window style: repeat, 32-bit, destination increment/reload. */
    if (!make_dma_stmia_image(image, UINT32_C(0xA6600001))) {
        fputs("instruction-image: could not assemble DMA HBlank-reload guest\n",
              stderr);
        return false;
    }
    okay = write_image(directory, "owned-dma-hblank-reload.gba", image) &&
           okay;

    /* Increment-mode twin: the reload check must report a FAIL mailbox. */
    if (!make_dma_stmia_image(image, UINT32_C(0xA6000001))) {
        fputs("instruction-image: could not assemble DMA HBlank-increment guest\n",
              stderr);
        return false;
    }
    okay = write_image(directory, "owned-dma-hblank-increment.gba", image) &&
           okay;

    /* Owned input-proof guests: the enabled image draws the sampled key state,
     * the disabled control writes the raw key but always draws neutral. Both
     * record the System-mode boot stack pointer once for the HLE proof. */
    if (!make_playable0_image_with_boot_sp(playable0_image, false, false, false,
                                           true, true, false, false)) {
        fputs("instruction-image: could not assemble HLE input guest\n",
              stderr);
        return false;
    }
    okay = write_image_sized(directory, "owned-hle-input.gba", playable0_image,
                             PLAYABLE0_IMAGE_SIZE) &&
           okay;
    if (!make_playable0_image_with_boot_sp(playable0_image, true, false, false,
                                           true, true, false, false)) {
        fputs("instruction-image: could not assemble input-disabled HLE control\n",
              stderr);
        return false;
    }
    okay = write_image_sized(directory, "owned-hle-input-disabled.gba",
                             playable0_image, PLAYABLE0_IMAGE_SIZE) &&
           okay;
    if (!make_playable0_image_with_boot_sp(playable0_image, false, false, false,
                                          true, true, false, true)) {
        fputs("instruction-image: could not assemble HLE checkpoint guest\n",
              stderr);
        return false;
    }
    okay = write_image_sized(directory, "owned-hle-checkpoint.gba",
                             playable0_image, PLAYABLE0_IMAGE_SIZE) && okay;

    /* Owned capture-epoch guest: draw the full background, wait for the VBlank
     * edge, then stop on the no-BIOS path. Runs before the stop publish a
     * complete frame and are fresh; later stopped runs retain
     * capture_state=VALID/captured_rows=160 but must not be fresh, so the
     * adapter's capture_epoch advance clause is exercised, not just
     * capture_state. */
    if (!make_playable0_image_with_boot_sp(playable0_image, false, false, false,
                                           false, false, true, false)) {
        fputs("instruction-image: could not assemble HLE frame-stop guest\n",
              stderr);
        return false;
    }
    okay = write_image_sized(directory, "owned-hle-frame-stop.gba",
                             playable0_image, PLAYABLE0_IMAGE_SIZE) &&
           okay;
    {
        static const struct {
            const char *name;
            progress_variant variant;
        } progress_guests[] = {
            { "owned-progress-slow.gba", PROGRESS_SLOW },
            { "owned-progress-stall.gba", PROGRESS_STALL },
            { "owned-progress-unpublished.gba", PROGRESS_UNPUBLISHED },
        };
        size_t guest;

        for (guest = 0u;
             guest < sizeof progress_guests / sizeof progress_guests[0];
             ++guest) {
            if (!make_progress_image(playable0_image,
                                     progress_guests[guest].variant)) {
                fputs("instruction-image: could not assemble progress guest\n",
                      stderr);
                return false;
            }
            okay = write_image_sized(directory, progress_guests[guest].name,
                                     playable0_image, PLAYABLE0_IMAGE_SIZE) &&
                   okay;
        }
    }

    make_exception_image(image, UINT32_C(0xE7F000F0));
    /* ARM ARM DDI0100I A3.16.5: architecturally undefined encoding. */
    okay = write_image(directory, "owned-arm-undefined.gba", image) && okay;

    make_exception_image(image, UINT32_C(0xEE000010)); /* coprocessor */
    okay = write_image(directory, "owned-arm-coprocessor.gba", image) && okay;

    make_register_arm_image(image, 0u);
    okay = write_image(directory, "owned-register-arm-zero.gba", image) &&
           okay;
    make_register_arm_image(image, 1u);
    okay = write_image(directory, "owned-register-arm-fail.gba", image) &&
           okay;
    make_register_arm_stop_image(image);
    okay = write_image(directory, "owned-register-arm-stop.gba", image) &&
           okay;
    make_register_thumb_image(image, 0u);
    okay = write_image(directory, "owned-register-thumb-zero.gba", image) &&
           okay;
    make_register_thumb_image(image, 1u);
    okay = write_image(directory, "owned-register-thumb-fail.gba", image) &&
           okay;

    make_thumb_bx_image(image);
    okay = write_image(directory, "owned-arm-thumb-bx-pass.gba", image) &&
           okay;

    if (include_local_timer0) {
        make_timer0_polling_image(image, true);
        okay = write_image(directory, "owned-timer0-pass.gba", image) &&
               okay;
        make_timer0_polling_image(image, false);
        okay = write_image(directory, "owned-timer0-disabled.gba", image) &&
               okay;
    }

    if (include_local_playable0) {
        if (!make_playable0_image(playable0_image, false, false, false,
                                  false)) {
            fputs("instruction-image: could not assemble Playable 0 guest\n",
                  stderr);
            return false;
        }
        okay = write_image_sized(directory, "owned-playable0.gba",
                                 playable0_image, PLAYABLE0_IMAGE_SIZE) &&
               okay;
        if (!make_playable0_image(playable0_image, true, false, false,
                                  false)) {
            fputs("instruction-image: could not assemble input-disabled control\n",
                  stderr);
            return false;
        }
        okay = write_image_sized(directory, "owned-playable0-input-disabled.gba",
                                 playable0_image, PLAYABLE0_IMAGE_SIZE) &&
               okay;
        if (!make_playable0_image(playable0_image, false, true, false,
                                  false)) {
            fputs("instruction-image: could not assemble wrong-color control\n",
                  stderr);
            return false;
        }
        okay = write_image_sized(directory, "owned-playable0-wrong-color.gba",
                                 playable0_image, PLAYABLE0_IMAGE_SIZE) &&
               okay;
        if (!make_playable0_image(playable0_image, false, false, true,
                                  false)) {
            fputs("instruction-image: could not assemble wrong-address control\n",
                  stderr);
            return false;
        }
        okay = write_image_sized(directory, "owned-playable0-wrong-address.gba",
                                 playable0_image, PLAYABLE0_IMAGE_SIZE) &&
               okay;
    }

    if (include_local_playable0_interactive) {
        if (!make_playable0_image(playable0_image, false, false, false, true)) {
            fputs("instruction-image: could not assemble continuous Playable 0 guest\n",
                  stderr);
            return false;
        }
        okay = write_image_sized(directory,
                                 "owned-playable0-interactive.gba",
                                 playable0_image, PLAYABLE0_IMAGE_SIZE) &&
               okay;
        if (!make_playable0_image(playable0_image, true, false, false, true)) {
            fputs("instruction-image: could not assemble input-disabled interactive control\n",
                  stderr);
            return false;
        }
        okay = write_image_sized(directory,
            "owned-playable0-interactive-input-disabled.gba",
            playable0_image, PLAYABLE0_IMAGE_SIZE) && okay;
        if (!make_playable0_image(playable0_image, false, true, false, true)) {
            fputs("instruction-image: could not assemble wrong-color interactive control\n",
                  stderr);
            return false;
        }
        okay = write_image_sized(directory,
            "owned-playable0-interactive-wrong-color.gba",
            playable0_image, PLAYABLE0_IMAGE_SIZE) && okay;
    }

    /* A generated one-byte mutation is a no-write identity negative control. */
    make_mailbox_image(image, UINT32_C(2), UINT32_C(0x9001), true);
    image[IMAGE_SIZE - 1u] ^= UINT8_C(1);
    okay = write_image(directory, "owned-arm-pass-mutated.gba", image) && okay;

    return okay;
}

int main(int argc, char **argv)
{
    bool include_local_timer0 = false;
    bool include_local_playable0 = false;
    bool include_local_playable0_interactive = false;

    if (argc < 2 || argc > 4 || argv[1][0] == '\0') {
        fputs("usage: instruction_image <build-output-directory> "
              "[--include-local-timer0] [--include-local-playable0] "
              "[--include-local-playable0-interactive]\n",
              stderr);
        return 2;
    }
    {
        int argument;
        for (argument = 2; argument < argc; ++argument) {
            if (strcmp(argv[argument], "--include-local-timer0") == 0) {
                include_local_timer0 = true;
            } else if (strcmp(argv[argument], "--include-local-playable0") == 0) {
                include_local_playable0 = true;
            } else if (strcmp(argv[argument],
                              "--include-local-playable0-interactive") == 0) {
                include_local_playable0_interactive = true;
            } else {
                fputs("instruction-image: unknown local fixture option\n",
                      stderr);
                return 2;
            }
        }
    }
    if (!generate_all(argv[1], include_local_timer0,
                      include_local_playable0,
                      include_local_playable0_interactive)) {
        return EXIT_FAILURE;
    }
    return EXIT_SUCCESS;
}
