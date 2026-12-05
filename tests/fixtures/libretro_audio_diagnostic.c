#if defined(__APPLE__) && !defined(_DARWIN_C_SOURCE)
#define _DARWIN_C_SOURCE 1
#endif
#if !defined(_WIN32)
#define _POSIX_C_SOURCE 200809L
#endif

#include <errno.h>
#include <dirent.h>
#include <fcntl.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

#ifndef GBL_LIBRETRO_AUDIO_OUTPUT_DIR
#error "Libretro diagnostic must be generated under an ignored build directory"
#endif
#ifndef GBL_LIBRETRO_AUDIO_BINARY_ROOT
#error "Libretro diagnostic requires a canonical build directory"
#endif
#ifndef GBL_LIBRETRO_AUDIO_CMAKE_COMMAND
#error "Libretro diagnostic requires its configured CMake executable"
#endif
#ifndef GBL_LIBRETRO_AUDIO_SOURCE_ROOT
#error "Libretro diagnostic requires its source root"
#endif
#ifndef GBL_LIBRETRO_AUDIO_PREFLIGHT_SCRIPT
#error "Libretro diagnostic requires its output preflight"
#endif
#ifndef GBL_LIBRETRO_AUDIO_COMPILER_ID
#error "Libretro diagnostic requires its configured compiler identity"
#endif
#ifndef GBL_LIBRETRO_AUDIO_COMPILER_VERSION
#error "Libretro diagnostic requires its configured compiler version"
#endif
#ifndef GBL_LIBRETRO_AUDIO_CMAKE_VERSION
#error "Libretro diagnostic requires its configured CMake version"
#endif
#ifndef GBL_LIBRETRO_AUDIO_C_STANDARD
#error "Libretro diagnostic requires its configured C standard"
#endif
#ifndef GBL_LIBRETRO_AUDIO_IMAGE_LEAF
#error "Libretro diagnostic requires a content-addressed image leaf"
#endif
#ifndef GBL_LIBRETRO_AUDIO_TOOLCHAIN_LEAF
#error "Libretro diagnostic requires a content-addressed toolchain leaf"
#endif

#if defined(_WIN32) || !(defined(__unix__) || defined(__APPLE__))
#error "local-libretro requires POSIX no-follow directory-relative file operations"
#endif
#if !defined(O_CLOEXEC) || !defined(O_DIRECTORY) || !defined(O_NOFOLLOW)
#error "local-libretro requires O_CLOEXEC, O_DIRECTORY, and O_NOFOLLOW"
#endif

enum {
    IMAGE_SIZE = 0x400u,
    CODE_OFFSET = 0x100u,
    CODE_LIMIT = 0x300u,
    LITERAL_CAPACITY = 32u,
    LITERAL_FIXUP_CAPACITY = 48u,
    BRANCH_FIXUP_CAPACITY = 16u
};

typedef enum label_id {
    LABEL_SCAN,
    LABEL_RIGHT,
    LABEL_SELECTED,
    LABEL_RED,
    LABEL_STORE,
    LABEL_COUNT
} label_id;

typedef struct literal_fixup {
    size_t instruction_offset;
    size_t literal_index;
    uint8_t destination_register;
} literal_fixup;

typedef struct branch_fixup {
    size_t instruction_offset;
    label_id destination;
    uint8_t condition;
} branch_fixup;

typedef struct image_builder {
    uint8_t *image;
    size_t cursor;
    uint32_t literals[LITERAL_CAPACITY];
    size_t literal_count;
    literal_fixup literal_fixups[LITERAL_FIXUP_CAPACITY];
    size_t literal_fixup_count;
    branch_fixup branch_fixups[BRANCH_FIXUP_CAPACITY];
    size_t branch_fixup_count;
    size_t labels[LABEL_COUNT];
    bool valid;
} image_builder;

static void put_u32(uint8_t *destination, uint32_t value)
{
    destination[0] = (uint8_t)value;
    destination[1] = (uint8_t)(value >> 8u);
    destination[2] = (uint8_t)(value >> 16u);
    destination[3] = (uint8_t)(value >> 24u);
}

static bool emit(image_builder *builder, uint32_t instruction)
{
    if (builder == NULL || !builder->valid ||
        builder->cursor > CODE_LIMIT - sizeof(uint32_t)) {
        if (builder != NULL) builder->valid = false;
        return false;
    }
    put_u32(builder->image + builder->cursor, instruction);
    builder->cursor += sizeof(uint32_t);
    return true;
}

static bool load_literal(image_builder *builder, uint8_t destination,
                         uint32_t value)
{
    size_t index;

    if (builder == NULL || destination > 15u || !builder->valid ||
        builder->literal_fixup_count >= LITERAL_FIXUP_CAPACITY) {
        if (builder != NULL) builder->valid = false;
        return false;
    }
    for (index = 0u; index < builder->literal_count; ++index) {
        if (builder->literals[index] == value) break;
    }
    if (index == builder->literal_count) {
        if (builder->literal_count >= LITERAL_CAPACITY) {
            builder->valid = false;
            return false;
        }
        builder->literals[index] = value;
        ++builder->literal_count;
    }
    builder->literal_fixups[builder->literal_fixup_count++] =
        (literal_fixup){ builder->cursor, index, destination };
    return emit(builder, 0u);
}

static bool branch_to(image_builder *builder, uint8_t condition,
                      label_id destination)
{
    if (builder == NULL || destination >= LABEL_COUNT || !builder->valid ||
        builder->branch_fixup_count >= BRANCH_FIXUP_CAPACITY) {
        if (builder != NULL) builder->valid = false;
        return false;
    }
    builder->branch_fixups[builder->branch_fixup_count++] =
        (branch_fixup){ builder->cursor, destination, condition };
    return emit(builder, 0u);
}

static bool mark(image_builder *builder, label_id label)
{
    if (builder == NULL || label >= LABEL_COUNT ||
        builder->labels[label] != SIZE_MAX) {
        if (builder != NULL) builder->valid = false;
        return false;
    }
    builder->labels[label] = builder->cursor;
    return true;
}

static bool store_half_constant(image_builder *builder, uint32_t address,
                                uint16_t value)
{
    return load_literal(builder, 0u, address) &&
           load_literal(builder, 1u, (uint32_t)value) &&
           emit(builder, UINT32_C(0xE1C010B0)); /* STRH r1,[r0] */
}

static bool finish(image_builder *builder)
{
    size_t literal_base;
    size_t index;

    if (builder == NULL || !builder->valid ||
        builder->cursor > CODE_LIMIT -
                              builder->literal_count * sizeof(uint32_t)) {
        return false;
    }
    literal_base = builder->cursor;
    for (index = 0u; index < builder->literal_count; ++index) {
        put_u32(builder->image + literal_base + index * sizeof(uint32_t),
                builder->literals[index]);
    }
    for (index = 0u; index < builder->literal_fixup_count; ++index) {
        const literal_fixup *fixup = &builder->literal_fixups[index];
        const size_t literal_offset = literal_base +
                                      fixup->literal_index * sizeof(uint32_t);
        const size_t pc_offset = fixup->instruction_offset + 8u;
        uint32_t instruction;

        if (literal_offset < pc_offset || literal_offset - pc_offset > 4095u)
            return false;
        instruction = UINT32_C(0xE59F0000) |
                      ((uint32_t)fixup->destination_register << 12u) |
                      (uint32_t)(literal_offset - pc_offset);
        put_u32(builder->image + fixup->instruction_offset, instruction);
    }
    for (index = 0u; index < builder->branch_fixup_count; ++index) {
        const branch_fixup *fixup = &builder->branch_fixups[index];
        const size_t target = builder->labels[fixup->destination];
        const int64_t delta = (int64_t)target -
                              (int64_t)(fixup->instruction_offset + 8u);
        const int64_t word_offset = delta / 4;
        const uint32_t instruction =
            ((uint32_t)fixup->condition << 28u) | UINT32_C(0x0A000000) |
            ((uint32_t)word_offset & UINT32_C(0x00FFFFFF));

        if (target == SIZE_MAX || (delta % 4) != 0 ||
            word_offset < -INT64_C(0x800000) ||
            word_offset > INT64_C(0x7FFFFF)) {
            return false;
        }
        put_u32(builder->image + fixup->instruction_offset, instruction);
    }
    return true;
}

static bool make_diagnostic(uint8_t image[IMAGE_SIZE])
{
    image_builder builder = { 0 };
    const uint32_t marker_left = UINT32_C(0x06000000) +
        UINT32_C(2) * (UINT32_C(80) * UINT32_C(240) + UINT32_C(64));
    const uint32_t marker_right = UINT32_C(0x06000000) +
        UINT32_C(2) * (UINT32_C(80) * UINT32_C(240) + UINT32_C(128));

    if (image == NULL) return false;
    memset(image, 0, IMAGE_SIZE);
    /* Direct-start branch from the GBA entry address to our code at 0x100. */
    put_u32(image, UINT32_C(0xEA00003E));
    builder.image = image;
    builder.cursor = CODE_OFFSET;
    builder.valid = true;
    for (size_t index = 0u; index < LABEL_COUNT; ++index)
        builder.labels[index] = SIZE_MAX;

    if (!store_half_constant(&builder, UINT32_C(0x04000000),
                             UINT16_C(0x0403)) ||
        !store_half_constant(&builder, UINT32_C(0x06000000),
                             UINT16_C(0x0842)) ||
        !store_half_constant(&builder, marker_left, UINT16_C(0x03E0)) ||
        !store_half_constant(&builder, marker_right, 0u) ||
        !store_half_constant(&builder, UINT32_C(0x04000084),
                             UINT16_C(0x0080)) ||
        !store_half_constant(&builder, UINT32_C(0x04000080),
                             UINT16_C(0x2070)) ||
        !store_half_constant(&builder, UINT32_C(0x04000068),
                             UINT16_C(0xF040)) ||
        !store_half_constant(&builder, UINT32_C(0x0400006C),
                             UINT16_C(0x8000)) ||
        !load_literal(&builder, 4u, UINT32_C(0x04000006)) ||
        !emit(&builder, UINT32_C(0xE1D470B0)) || /* LDRH r7,[r4] */
        !mark(&builder, LABEL_SCAN) ||
        !emit(&builder, UINT32_C(0xE1D460B0)) || /* LDRH r6,[r4] */
        !emit(&builder, UINT32_C(0xE1560007)) || /* CMP r6,r7 */
        !branch_to(&builder, 0u, LABEL_SCAN) || /* BEQ */
        !emit(&builder, UINT32_C(0xE1A07006)) || /* MOV r7,r6 */
        !load_literal(&builder, 0u, UINT32_C(0x04000130)) ||
        !emit(&builder, UINT32_C(0xE1D050B0)) || /* LDRH r5,[r0] */
        !store_half_constant(&builder, marker_left, 0u) ||
        !store_half_constant(&builder, marker_right, 0u) ||
        !emit(&builder, UINT32_C(0xE3150010)) || /* TST r5,#RIGHT */
        !branch_to(&builder, 0u, LABEL_RIGHT) ||
        !load_literal(&builder, 0u, marker_left) ||
        !branch_to(&builder, 14u, LABEL_SELECTED) ||
        !mark(&builder, LABEL_RIGHT) ||
        !load_literal(&builder, 0u, marker_right) ||
        !mark(&builder, LABEL_SELECTED) ||
        !emit(&builder, UINT32_C(0xE3150001)) || /* TST r5,#A */
        !branch_to(&builder, 0u, LABEL_RED) ||
        !load_literal(&builder, 1u, UINT32_C(0x03E0)) ||
        !branch_to(&builder, 14u, LABEL_STORE) ||
        !mark(&builder, LABEL_RED) ||
        !load_literal(&builder, 1u, UINT32_C(0x001F)) ||
        !mark(&builder, LABEL_STORE) ||
        !emit(&builder, UINT32_C(0xE1C010B0)) || /* STRH r1,[r0] */
        !branch_to(&builder, 14u, LABEL_SCAN) ||
        !finish(&builder)) {
        return false;
    }
    return true;
}

static int open_canonical_directory(const char *path)
{
    const int directory_flags = O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC;
    const char *cursor;
    int directory_fd;

    if (path == NULL || path[0] != '/') return -1;
    directory_fd = open("/", directory_flags);
    if (directory_fd < 0) return -1;
    cursor = path;
    while (*cursor == '/') ++cursor;
    while (*cursor != '\0') {
        const char *end = cursor;
        size_t component_length;
        char *component;
        int next_fd;

        while (*end != '\0' && *end != '/') ++end;
        component_length = (size_t)(end - cursor);
        if (component_length == 0u ||
            (component_length == 1u && cursor[0] == '.') ||
            (component_length == 2u && cursor[0] == '.' && cursor[1] == '.')) {
            (void)close(directory_fd);
            return -1;
        }
        component = malloc(component_length + 1u);
        if (component == NULL) {
            (void)close(directory_fd);
            return -1;
        }
        memcpy(component, cursor, component_length);
        component[component_length] = '\0';
        next_fd = openat(directory_fd, component, directory_flags);
        free(component);
        (void)close(directory_fd);
        if (next_fd < 0) return -1;
        directory_fd = next_fd;
        cursor = end;
        while (*cursor == '/') ++cursor;
    }
    return directory_fd;
}

static int open_directory_at(int parent_fd, const char *leaf)
{
    const int directory_flags = O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC;
    return openat(parent_fd, leaf, directory_flags);
}

static int open_or_create_directory_at(int parent_fd, const char *leaf)
{
    int directory_fd = open_directory_at(parent_fd, leaf);

    if (directory_fd >= 0) return directory_fd;
    if (errno != ENOENT ||
        (mkdirat(parent_fd, leaf, S_IRWXU) != 0 && errno != EEXIST)) {
        return -1;
    }
    return open_directory_at(parent_fd, leaf);
}

static bool open_output_directories(int *generated_fd, int *fixtures_fd)
{
    int root_fd;
    int local_generated_fd;
    int local_fixtures_fd;

    if (generated_fd == NULL || fixtures_fd == NULL) return false;
    *generated_fd = -1;
    *fixtures_fd = -1;
    root_fd = open_canonical_directory(GBL_LIBRETRO_AUDIO_BINARY_ROOT);
    if (root_fd < 0) return false;
    local_generated_fd = open_or_create_directory_at(root_fd, "generated");
    (void)close(root_fd);
    if (local_generated_fd < 0) return false;
    local_fixtures_fd = open_or_create_directory_at(local_generated_fd,
                                                     "fixtures");
    if (local_fixtures_fd < 0) {
        (void)close(local_generated_fd);
        return false;
    }
    *generated_fd = local_generated_fd;
    *fixtures_fd = local_fixtures_fd;
    return true;
}

static bool write_file_exclusive(int directory_fd, const char *leaf,
                                 const void *data, size_t size)
{
    const uint8_t *bytes = data;
    size_t offset = 0u;
    bool okay = true;
    int file_fd;

    /* Existing outputs are accepted only when they match our exact bytes. */
    file_fd = openat(directory_fd, leaf,
        O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (file_fd >= 0) {
        struct stat existing;
        uint8_t previous[IMAGE_SIZE];
        size_t previous_offset = 0u;
        uint8_t extra;
        ssize_t extra_read;
        bool matches = fstat(file_fd, &existing) == 0 &&
            S_ISREG(existing.st_mode) && existing.st_size >= 0 &&
            (uintmax_t)existing.st_size == (uintmax_t)size &&
            size <= sizeof(previous);

        while (matches && previous_offset < size) {
            const ssize_t amount = read(file_fd, previous + previous_offset,
                                        size - previous_offset);
            if (amount < 0 && errno == EINTR) continue;
            if (amount <= 0) {
                matches = false;
                break;
            }
            previous_offset += (size_t)amount;
        }
        extra_read = -1;
        if (matches) {
            do {
                extra_read = read(file_fd, &extra, sizeof(extra));
            } while (extra_read < 0 && errno == EINTR);
        }
        if (matches && (extra_read != 0 || memcmp(previous, bytes, size) != 0)) {
            matches = false;
        }
        memset(previous, 0, sizeof(previous));
        if (close(file_fd) != 0 || !matches) return false;
        return true;
    } else if (errno != ENOENT) {
        return false;
    }

    file_fd = openat(directory_fd, leaf,
        O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC,
        S_IRUSR | S_IWUSR);

    if (file_fd < 0) return false;
    while (offset < size) {
        const ssize_t written = write(file_fd, bytes + offset, size - offset);
        if (written < 0 && errno == EINTR) continue;
        if (written <= 0) {
            okay = false;
            break;
        }
        offset += (size_t)written;
    }
    if (close(file_fd) != 0) okay = false;
    return okay;
}

static bool same_object(const struct stat *left, const struct stat *right)
{
    return left != NULL && right != NULL && left->st_dev == right->st_dev &&
        left->st_ino == right->st_ino &&
        (left->st_mode & S_IFMT) == (right->st_mode & S_IFMT);
}

static bool descriptor_matches_bytes(int file_fd, const void *expected,
                                     size_t size)
{
    const uint8_t *bytes = expected;
    struct stat state;
    uint8_t actual[IMAGE_SIZE];
    uint8_t extra;
    size_t offset = 0u;
    ssize_t extra_read;
    bool matches;

    if (size > sizeof(actual) || fstat(file_fd, &state) != 0 ||
        !S_ISREG(state.st_mode) || state.st_size < 0 ||
        (uintmax_t)state.st_size != (uintmax_t)size ||
        lseek(file_fd, 0, SEEK_SET) < 0) {
        return false;
    }
    while (offset < size) {
        const ssize_t amount = read(file_fd, actual + offset, size - offset);
        if (amount < 0 && errno == EINTR) continue;
        if (amount <= 0) return false;
        offset += (size_t)amount;
    }
    do {
        extra_read = read(file_fd, &extra, sizeof(extra));
    } while (extra_read < 0 && errno == EINTR);
    matches = extra_read == 0 && memcmp(actual, bytes, size) == 0;
    memset(actual, 0, sizeof(actual));
    return matches;
}

static int create_control_file_at(int directory_fd, const char *leaf,
                                  const void *contents, size_t size,
                                  struct stat *created_state)
{
    const uint8_t *bytes = contents;
    size_t offset = 0u;
    int file_fd = openat(directory_fd, leaf,
        O_RDWR | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC,
        S_IRUSR | S_IWUSR);

    if (file_fd < 0) return -1;
    while (offset < size) {
        const ssize_t amount = write(file_fd, bytes + offset, size - offset);
        if (amount < 0 && errno == EINTR) continue;
        if (amount <= 0) {
            (void)close(file_fd);
            return -1;
        }
        offset += (size_t)amount;
    }
    if (fstat(file_fd, created_state) != 0 ||
        !S_ISREG(created_state->st_mode) ||
        (uintmax_t)created_state->st_size != (uintmax_t)size) {
        (void)close(file_fd);
        return -1;
    }
    return file_fd;
}

static bool symlink_matches_at(int directory_fd, const char *leaf,
                               const char *target,
                               const struct stat *expected_state)
{
    struct stat current_state;
    char actual_target[PATH_MAX];
    const size_t target_length = strlen(target);
    const ssize_t actual_length = readlinkat(directory_fd, leaf,
        actual_target, sizeof(actual_target));

    return fstatat(directory_fd, leaf, &current_state,
                   AT_SYMLINK_NOFOLLOW) == 0 &&
        S_ISLNK(current_state.st_mode) &&
        same_object(&current_state, expected_state) &&
        target_length < sizeof(actual_target) && actual_length >= 0 &&
        (size_t)actual_length == target_length &&
        memcmp(actual_target, target, target_length) == 0;
}

static bool create_control_symlink_at(int directory_fd, const char *leaf,
                                      const char *target,
                                      struct stat *created_state)
{
    if (symlinkat(target, directory_fd, leaf) != 0 ||
        fstatat(directory_fd, leaf, created_state, AT_SYMLINK_NOFOLLOW) != 0 ||
        !S_ISLNK(created_state->st_mode)) {
        return false;
    }
    return symlink_matches_at(directory_fd, leaf, target, created_state);
}

static bool directory_is_empty(int directory_fd)
{
    const int scan_fd = openat(directory_fd, ".",
        O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    DIR *directory;
    struct dirent *entry;
    bool empty = true;

    if (scan_fd < 0) return false;
    directory = fdopendir(scan_fd);
    if (directory == NULL) {
        (void)close(scan_fd);
        return false;
    }
    errno = 0;
    while ((entry = readdir(directory)) != NULL) {
        if (strcmp(entry->d_name, ".") != 0 &&
            strcmp(entry->d_name, "..") != 0) {
            empty = false;
            break;
        }
    }
    if (entry == NULL && errno != 0) empty = false;
    if (closedir(directory) != 0) empty = false;
    return empty;
}

static bool remove_control_file_at(int directory_fd, const char *leaf,
                                   int retained_fd,
                                   const struct stat *expected_state,
                                   const void *expected_contents,
                                   size_t expected_size)
{
    struct stat current_state;

    if (!descriptor_matches_bytes(retained_fd, expected_contents,
                                  expected_size) ||
        fstatat(directory_fd, leaf, &current_state,
                AT_SYMLINK_NOFOLLOW) != 0 ||
        !S_ISREG(current_state.st_mode) ||
        !same_object(&current_state, expected_state) ||
        unlinkat(directory_fd, leaf, 0) != 0) {
        return false;
    }
    return true;
}

static bool remove_control_symlink_at(int directory_fd, const char *leaf,
                                      const char *target,
                                      const struct stat *expected_state)
{
    return symlink_matches_at(directory_fd, leaf, target, expected_state) &&
        unlinkat(directory_fd, leaf, 0) == 0;
}

static bool remove_control_directory_at(int parent_fd, const char *leaf,
                                        int retained_fd,
                                        const struct stat *expected_state)
{
    struct stat current_state;

    if (fstatat(parent_fd, leaf, &current_state, AT_SYMLINK_NOFOLLOW) != 0 ||
        !S_ISDIR(current_state.st_mode) ||
        !same_object(&current_state, expected_state) ||
        !directory_is_empty(retained_fd) ||
        unlinkat(parent_fd, leaf, AT_REMOVEDIR) != 0) {
        return false;
    }
    return true;
}

static bool run_preflight_expected_refusal(const char *binary_directory,
                                           const char *expected_root,
                                           const char *expected_diagnostic)
{
    char source_argument[PATH_MAX + 32u];
    char binary_argument[PATH_MAX + 32u];
    char expected_root_argument[PATH_MAX + 40u];
    char artifact_argument[256];
    char toolchain_argument[256];
    char output[4096];
    size_t output_size = 0u;
    bool read_ok = true;
    int output_pipe[2];
    int child_status = 0;
    pid_t child;
    pid_t waited;
    char *const arguments[] = {
        (char *)GBL_LIBRETRO_AUDIO_CMAKE_COMMAND,
        source_argument,
        binary_argument,
        expected_root_argument,
        artifact_argument,
        toolchain_argument,
        "-P",
        (char *)GBL_LIBRETRO_AUDIO_PREFLIGHT_SCRIPT,
        NULL
    };
    int length;

    if (binary_directory == NULL || expected_root == NULL ||
        expected_diagnostic == NULL) return false;
    length = snprintf(source_argument, sizeof(source_argument),
        "-DGBL_SOURCE_DIR=%s", GBL_LIBRETRO_AUDIO_SOURCE_ROOT);
    if (length < 0 || (size_t)length >= sizeof(source_argument)) return false;
    length = snprintf(binary_argument, sizeof(binary_argument),
        "-DGBL_BINARY_DIR=%s", binary_directory);
    if (length < 0 || (size_t)length >= sizeof(binary_argument)) return false;
    length = snprintf(expected_root_argument, sizeof(expected_root_argument),
        "-DGBL_EXPECTED_BINARY_ROOT=%s", expected_root);
    if (length < 0 || (size_t)length >= sizeof(expected_root_argument)) {
        return false;
    }
    length = snprintf(artifact_argument, sizeof(artifact_argument),
        "-DGBL_ARTIFACT_LEAF=%s", GBL_LIBRETRO_AUDIO_IMAGE_LEAF);
    if (length < 0 || (size_t)length >= sizeof(artifact_argument)) return false;
    length = snprintf(toolchain_argument, sizeof(toolchain_argument),
        "-DGBL_TOOLCHAIN_LEAF=%s", GBL_LIBRETRO_AUDIO_TOOLCHAIN_LEAF);
    if (length < 0 || (size_t)length >= sizeof(toolchain_argument)) {
        return false;
    }
    if (pipe(output_pipe) != 0) return false;
    child = fork();
    if (child < 0) {
        (void)close(output_pipe[0]);
        (void)close(output_pipe[1]);
        return false;
    }
    if (child == 0) {
        (void)close(output_pipe[0]);
        if (dup2(output_pipe[1], STDOUT_FILENO) < 0 ||
            dup2(output_pipe[1], STDERR_FILENO) < 0) {
            _exit(126);
        }
        (void)close(output_pipe[1]);
        execv(GBL_LIBRETRO_AUDIO_CMAKE_COMMAND, arguments);
        _exit(127);
    }
    (void)close(output_pipe[1]);
    for (;;) {
        const ssize_t amount = read(output_pipe[0], output + output_size,
                                    sizeof(output) - output_size - 1u);
        if (amount < 0 && errno == EINTR) continue;
        if (amount < 0) {
            read_ok = false;
            break;
        }
        if (amount == 0) break;
        output_size += (size_t)amount;
        if (output_size == sizeof(output) - 1u) {
            char discard[256];
            while (read(output_pipe[0], discard, sizeof(discard)) > 0) {}
            read_ok = false;
            break;
        }
    }
    output[output_size] = '\0';
    (void)close(output_pipe[0]);
    do {
        waited = waitpid(child, &child_status, 0);
    } while (waited < 0 && errno == EINTR);
    if (!read_ok || waited != child || !WIFEXITED(child_status) ||
        WEXITSTATUS(child_status) == 0 ||
        strstr(output, expected_diagnostic) == NULL) {
        return false;
    }
    return true;
}

static bool open_created_control_directory_at(int parent_fd, const char *leaf,
                                              int *directory_fd,
                                              struct stat *created_state)
{
    struct stat named_state;
    int opened_fd;

    if (fstatat(parent_fd, leaf, &named_state, AT_SYMLINK_NOFOLLOW) != 0 ||
        !S_ISDIR(named_state.st_mode)) {
        return false;
    }
    opened_fd = open_directory_at(parent_fd, leaf);
    if (opened_fd < 0 || fstat(opened_fd, created_state) != 0 ||
        !same_object(&named_state, created_state)) {
        if (opened_fd >= 0) (void)close(opened_fd);
        return false;
    }
    *directory_fd = opened_fd;
    return true;
}

static bool create_control_directory_at(int parent_fd, const char *leaf,
                                        int *directory_fd,
                                        struct stat *created_state)
{
    return mkdirat(parent_fd, leaf, S_IRWXU) == 0 &&
        open_created_control_directory_at(parent_fd, leaf, directory_fd,
                                          created_state);
}

static bool run_symlink_controls(void)
{
    static const char canary_contents[] =
        "libretro audio generator symlink canary\n";
    static const char replacement_contents[] = "unexpected write\n";
    const size_t canary_size = sizeof(canary_contents) - 1u;
    int root_fd = -1;
    int generated_fd = -1;
    int scratch_fd = -1;
    int target_fd = -1;
    int leaf_canary_fd = -1;
    int parent_canary_fd = -1;
    char scratch_leaf[96];
    char preflight_direct_root[PATH_MAX];
    char preflight_ancestor_root[PATH_MAX];
    char preflight_ancestor_expected[PATH_MAX];
    struct stat scratch_state;
    struct stat target_state;
    struct stat leaf_canary_state;
    struct stat parent_canary_state;
    struct stat leaf_link_state;
    struct stat parent_link_state;
    struct stat preflight_direct_link_state;
    struct stat preflight_ancestor_link_state;
    bool scratch_created = false;
    bool okay = false;
    unsigned attempt;
    int path_length;

    root_fd = open_canonical_directory(GBL_LIBRETRO_AUDIO_BINARY_ROOT);
    if (root_fd < 0) goto done;
    generated_fd = open_or_create_directory_at(root_fd, "generated");
    (void)close(root_fd);
    root_fd = -1;
    if (generated_fd < 0) goto done;

    for (attempt = 0u; attempt < 1000u; ++attempt) {
        const int name_length = snprintf(scratch_leaf, sizeof(scratch_leaf),
            ".libretro-audio-symlink-control-%ld-%u",
            (long)getpid(), attempt);
        if (name_length < 0 || (size_t)name_length >= sizeof(scratch_leaf)) {
            goto done;
        }
        if (mkdirat(generated_fd, scratch_leaf, S_IRWXU) == 0) {
            scratch_created = true;
            if (!open_created_control_directory_at(generated_fd, scratch_leaf,
                    &scratch_fd, &scratch_state)) {
                goto done;
            }
            break;
        }
        if (errno != EEXIST) goto done;
    }
    if (!scratch_created || scratch_fd < 0) goto done;

    /* The leaf control exercises the production writer against a symlink. */
    leaf_canary_fd = create_control_file_at(scratch_fd, "leaf-canary",
        canary_contents, canary_size, &leaf_canary_state);
    if (leaf_canary_fd < 0 ||
        !create_control_symlink_at(scratch_fd,
                                   GBL_LIBRETRO_AUDIO_IMAGE_LEAF,
                                   "leaf-canary",
                                   &leaf_link_state) ||
        write_file_exclusive(scratch_fd, GBL_LIBRETRO_AUDIO_IMAGE_LEAF,
                             replacement_contents,
                             sizeof(replacement_contents) - 1u) ||
        !descriptor_matches_bytes(leaf_canary_fd, canary_contents,
                                  canary_size)) {
        goto done;
    }

    /* The parent control exercises the production no-follow directory open. */
    if (!create_control_directory_at(scratch_fd, "parent-target", &target_fd,
                                     &target_state)) {
        goto done;
    }
    parent_canary_fd = create_control_file_at(target_fd,
        GBL_LIBRETRO_AUDIO_IMAGE_LEAF, canary_contents, canary_size,
        &parent_canary_state);
    if (parent_canary_fd < 0 ||
        !create_control_symlink_at(scratch_fd, "fixtures", "parent-target",
                                   &parent_link_state)) {
        goto done;
    }
    {
        int followed_fd;
        followed_fd = open_or_create_directory_at(scratch_fd, "fixtures");
        if (followed_fd >= 0) {
            (void)close(followed_fd);
            goto done;
        }
        if (errno != ELOOP && errno != ENOTDIR) goto done;
    }
    if (!descriptor_matches_bytes(parent_canary_fd, canary_contents,
                                  canary_size)) {
        goto done;
    }

    path_length = snprintf(preflight_direct_root,
        sizeof(preflight_direct_root), "%s/generated/%s/preflight-root",
        GBL_LIBRETRO_AUDIO_BINARY_ROOT, scratch_leaf);
    if (path_length < 0 ||
        (size_t)path_length >= sizeof(preflight_direct_root)) goto done;
    path_length = snprintf(preflight_ancestor_root,
        sizeof(preflight_ancestor_root),
        "%s/generated/%s/preflight-ancestor/generated",
        GBL_LIBRETRO_AUDIO_BINARY_ROOT, scratch_leaf);
    if (path_length < 0 ||
        (size_t)path_length >= sizeof(preflight_ancestor_root)) goto done;
    path_length = snprintf(preflight_ancestor_expected,
        sizeof(preflight_ancestor_expected), "%s/generated",
        GBL_LIBRETRO_AUDIO_BINARY_ROOT);
    if (path_length < 0 ||
        (size_t)path_length >= sizeof(preflight_ancestor_expected) ||
        !create_control_symlink_at(scratch_fd, "preflight-root",
            GBL_LIBRETRO_AUDIO_BINARY_ROOT, &preflight_direct_link_state) ||
        !create_control_symlink_at(scratch_fd, "preflight-ancestor",
            GBL_LIBRETRO_AUDIO_BINARY_ROOT,
            &preflight_ancestor_link_state) ||
        !run_preflight_expected_refusal(preflight_direct_root,
            GBL_LIBRETRO_AUDIO_BINARY_ROOT,
            "configured binary directory is a symlink") ||
        !run_preflight_expected_refusal(preflight_ancestor_root,
            preflight_ancestor_expected,
            "binary path contains a symlinked directory")) {
        goto done;
    }

    /* Refuse cleanup unless every relative entry still has its expected type,
       identity, target, and contents. Unlinkat never follows a symlink. */
    if (!remove_control_symlink_at(scratch_fd,
                                   GBL_LIBRETRO_AUDIO_IMAGE_LEAF,
                                   "leaf-canary",
                                   &leaf_link_state) ||
        !remove_control_symlink_at(scratch_fd, "fixtures", "parent-target",
                                   &parent_link_state) ||
        !remove_control_symlink_at(scratch_fd, "preflight-root",
            GBL_LIBRETRO_AUDIO_BINARY_ROOT, &preflight_direct_link_state) ||
        !remove_control_symlink_at(scratch_fd, "preflight-ancestor",
            GBL_LIBRETRO_AUDIO_BINARY_ROOT,
            &preflight_ancestor_link_state) ||
        !remove_control_file_at(scratch_fd, "leaf-canary", leaf_canary_fd,
                                &leaf_canary_state, canary_contents,
                                canary_size) ||
        !remove_control_file_at(target_fd, GBL_LIBRETRO_AUDIO_IMAGE_LEAF,
                                parent_canary_fd, &parent_canary_state,
                                canary_contents, canary_size) ||
        !remove_control_directory_at(scratch_fd, "parent-target", target_fd,
                                     &target_state) ||
        !remove_control_directory_at(generated_fd, scratch_leaf, scratch_fd,
                                     &scratch_state)) {
        goto done;
    }
    okay = true;

done:
    if (parent_canary_fd >= 0) (void)close(parent_canary_fd);
    if (leaf_canary_fd >= 0) (void)close(leaf_canary_fd);
    if (target_fd >= 0) (void)close(target_fd);
    if (scratch_fd >= 0) (void)close(scratch_fd);
    if (generated_fd >= 0) (void)close(generated_fd);
    if (root_fd >= 0) (void)close(root_fd);
    return okay;
}

static bool write_diagnostic(const char *image_leaf, const char *toolchain_leaf)
{
    char toolchain[512];
    uint8_t image[IMAGE_SIZE];
    int generated_fd = -1;
    int fixtures_fd = -1;
    int toolchain_length;
    bool okay = false;

    if (!make_diagnostic(image) ||
        !open_output_directories(&generated_fd, &fixtures_fd)) {
        memset(image, 0, sizeof(image));
        return false;
    }
    toolchain_length = snprintf(toolchain, sizeof(toolchain),
        "%s %s; CMake %s; C%u host generator\n",
        GBL_LIBRETRO_AUDIO_COMPILER_ID,
        GBL_LIBRETRO_AUDIO_COMPILER_VERSION,
        GBL_LIBRETRO_AUDIO_CMAKE_VERSION,
        (unsigned)GBL_LIBRETRO_AUDIO_C_STANDARD);
    if (toolchain_length >= 0 && (size_t)toolchain_length < sizeof(toolchain)) {
        if (write_file_exclusive(fixtures_fd, image_leaf,
                image, sizeof(image))) {
            okay = write_file_exclusive(generated_fd,
                toolchain_leaf, toolchain, (size_t)toolchain_length);
        }
    }
    (void)close(fixtures_fd);
    (void)close(generated_fd);
    memset(toolchain, 0, sizeof(toolchain));
    memset(image, 0, sizeof(image));
    return okay;
}

int main(int argc, char **argv)
{
    if (argc == 2 && argv[1] != NULL &&
        strcmp(argv[1], "--symlink-controls") == 0) {
        if (!run_symlink_controls()) {
            fputs("libretro-audio-image: symlink controls failed; unexpected "
                  "scratch entries, if any, were left untouched\n", stderr);
            return 1;
        }
        return 0;
    }
    if (argc != 4 || argv[1] == NULL || argv[2] == NULL || argv[3] == NULL ||
        strcmp(argv[1], GBL_LIBRETRO_AUDIO_OUTPUT_DIR) != 0 ||
        strcmp(argv[2], GBL_LIBRETRO_AUDIO_IMAGE_LEAF) != 0 ||
        strcmp(argv[3], GBL_LIBRETRO_AUDIO_TOOLCHAIN_LEAF) != 0 ||
        !write_diagnostic(argv[2], argv[3])) {
        fputs("libretro-audio-image: could not generate local diagnostic\n",
              stderr);
        return 1;
    }
    return 0;
}
