#ifndef GAMEBLOKE_RUNNER_SHA256_H
#define GAMEBLOKE_RUNNER_SHA256_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define GBL_SHA256_DIGEST_BYTES 32u
#define GBL_SHA256_HEX_CAPACITY 65u
#define GBL_SHA256_BLOCK_BYTES 64u

/*
 * Hashes exactly `length` caller-owned bytes and writes 64 lowercase
 * hexadecimal characters followed by NUL to `out_hex65`.
 *
 * A NULL data pointer is valid only when length is zero. The output must be a
 * writable 65-byte buffer and must not overlap the input span. Lengths whose
 * bit count cannot be represented in SHA-256's 64-bit length field are
 * rejected. On any rejected argument, the function returns false and leaves
 * the output buffer unchanged. The caller remains responsible for supplying
 * accessible objects of the declared sizes and for preventing concurrent
 * mutation of the input.
 *
 * This original host-side implementation follows NIST FIPS 180-4, Sections
 * 5.1.1, 5.2, and 6.2. It is not a FIPS-validated cryptographic module.
 */
bool gbl_sha256_span(const uint8_t *data, size_t length, char *out_hex65);

/*
 * Streaming SHA-256 over an arbitrary number of caller-owned spans.
 *
 * Initialize once with `gbl_sha256_init`, feed each span with
 * `gbl_sha256_update` in order, then call `gbl_sha256_final` once. The context
 * owns no heap memory and may be stack-allocated. `gbl_sha256_init` also
 * accepts a context whose previous use has completed.
 *
 * `gbl_sha256_update` accepts a NULL context as a no-op. A NULL data pointer
 * with a non-zero length, or a cumulative input whose SHA-256 bit length cannot
 * be represented in the 64-bit length field, marks the context invalid; all
 * later updates are ignored and `gbl_sha256_final` returns false. The final
 * output is a writable 65-byte buffer. `gbl_sha256_final` returns false and
 * leaves the output buffer unchanged when the context is invalid, the output
 * pointer is NULL, or the bit length overflowed.
 *
 * The context must not be shared between concurrent hashes. Like
 * `gbl_sha256_span`, this implementation is not a FIPS-validated module.
 */
typedef struct gbl_sha256_ctx {
    uint32_t state[8];
    uint64_t total_bytes;
    size_t block_length;
    bool overflow;
    uint8_t block[GBL_SHA256_BLOCK_BYTES];
} gbl_sha256_ctx;

void gbl_sha256_init(gbl_sha256_ctx *ctx);
void gbl_sha256_update(gbl_sha256_ctx *ctx, const uint8_t *data, size_t length);
bool gbl_sha256_final(gbl_sha256_ctx *ctx, char *out_hex65);

#endif /* GAMEBLOKE_RUNNER_SHA256_H */
