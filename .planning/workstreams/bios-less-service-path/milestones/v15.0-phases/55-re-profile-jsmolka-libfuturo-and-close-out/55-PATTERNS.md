# Phase 55: Re-profile, jsmolka, libfuturo, and Close-out - Pattern Map

**Mapped:** 2026-12-10
**Files analyzed:** 26 (13 new, 13 modified/restored)
**Analogs found:** 26 / 26 (all analogs are git-tracked; verified with `git ls-files`)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `docs/v15.0-evidence-ceiling.md` (new) | doc / record | transform (prose checked by gate) | `docs/v14.0-evidence-ceiling.md` | exact |
| `tests/gates/phase55_evidence.py` (new) | gate module | request-response (read text, return findings) | `tests/gates/phase49_evidence.py` | exact |
| `tests/gates/test_phase55_evidence.py` (new) | test | batch (unittest negative/positive controls) | `tests/gates/test_phase49_evidence.py` | exact |
| `tests/gates/phase55_evidence.py` (lane-record checks) | gate module | transform (ordered-frontmatter parse) | `tests/gates/phase54_replay.py` | role-match |
| `55-REPROFILE.md` (new) | record | transform (sanitized transcription of private receipt) | `54-REPLAY.md` + `49-CLOSE-OUT.md` | role-match |
| `55-JSMOLKA.md` (new) | record | transform | `54-REPLAY.md` + `docs/jsmolka-source-audit.md` | role-match |
| `55-LIBFUTURO.md` (new) | record | transform | `54-REPLAY.md` + archived `LIBFUTURO-FIT.md` | role-match |
| `55-CLOSE-OUT.md` (new) | record | transform | `49-CLOSE-OUT.md` | exact |
| `examples/libfuturo-adapter/convert.c` (new) | utility (pure C) | transform (BGR555LE→RGB24) | `adapters/libretro/gamebloke_libretro.c:302-332` | role-match |
| `examples/libfuturo-adapter/convert.h` (new) | header/config | n/a | `examples/installed-consumer/consumer.c:19-28` (constant block) | partial |
| `examples/libfuturo-adapter/main.c` (new) | local driver | file-I/O + request-response | `examples/installed-consumer/consumer.c` | role-match |
| `examples/libfuturo-adapter/CMakeLists.txt` (new) | config | n/a | `examples/installed-consumer/CMakeLists.txt` | exact |
| `tests/gates/libfuturo_rgb24_test.c` (new) | test (C) | batch (owned-synthetic vectors) | `tests/hash_test.c:26-40` | role-match |
| `tests/core.cmake` (modify) | config (test registration) | n/a | `tests/core.cmake:6-12` | exact |
| `tests/ci_gates.cmake` (modify) | config (gate registration) | n/a | `tests/ci_gates.cmake:53-96` | exact |
| `tests/inventory/ci.txt`, `hygiene.txt`, `asan.txt` (modify) | config | n/a | sorted rows at `ci.txt:982-990`, `hygiene.txt:46-51`, `asan.txt:986` | exact |
| `docs/verification.md` (modify) | doc | transform | its own `## In-game measurement` / `## In-game profile` / `## Libretro session report` sections | exact |
| `docs/verify.md` (modify) | doc | transform | `## Lanes` table (`:137-148`) and `## Local jsmolka CPU suites` (`:146,172-218`) | exact |
| `docs/jsmolka-source-audit.md` (modify) | doc | transform | `## Compatibility stops under the current CPU profile` (`:90-105`) | exact |
| `docs/evidence-contract.md` (modify) | doc | n/a | v14 cross-link at `:490-491` | exact |
| `docs/profile-agb-hle.md` (modify) | doc | n/a | v14 cross-link at `:90-93` | exact |
| `REQUIREMENTS.md` (modify) | state | n/a | `:73-92` requirement lines and `:140-145` traceability table | exact |
| `ROADMAP.md` (modify) | state | n/a | `:15` checkbox and `:123` Phase 55 section | exact |
| `STATE.md` (modify) | state | n/a | frontmatter `:1-15` and `## Current Position` | exact |
| `.planning/milestones/v5.0-phases/21-installed-consumer-proof-and-libfuturo-fit/` (restore) | archive | n/a | `git show gsd/v4.0-audio:.planning/milestones/...` (tip `614d1c10`) | exact |
| `scripts/run-local-cpu-suites.sh`, `phase41_measure.py`, `phase43_profile.py` | local lane (run only, no edit) | batch / streaming | themselves | n/a |

## Pattern Assignments

### `docs/v15.0-evidence-ceiling.md` (doc, transform)

**Analog:** `docs/v14.0-evidence-ceiling.md` (34 lines, entire file)

Copy the section skeleton and the exact non-claim sentence. The v14 record is:

```markdown
# v14.0 evidence ceiling

This record states the exact v14.0 evidence ceiling for the BIOS-less service
path. It is the public evidence statement for the milestone and is enforced by
`gates.phase49.evidence.unit`.

## Ceiling
...
## Explicit non-claims

There is no Nintendo BIOS equivalence, compatibility, accuracy, playability,
real-time behavior, or presentation claim. This milestone does not claim
Nintendo BIOS equivalence, broad compatibility, hardware accuracy, interactive
playability, real-time execution, or host presentation.

## Preserved evidence

The `agb` v16 profile (`profiles/agb.json`, version 16, SHA-256
`13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d`) and its
evidence are unchanged.

## Open owner gates
...
## Scope

This milestone creates no tag and no release.
```

Conventions to copy:
- First paragraph names the gate that enforces the record.
- One `##` per checked concern (Ceiling / non-claims / Preserved evidence / Open owner gates / Scope).
- Exact phrase `There is no Nintendo BIOS equivalence, compatibility, accuracy, playability, real-time behavior, or presentation claim.` — the gate checks each noun separately, and the negation-aware matcher (`phase49_evidence.py:103-129`) passes only because the cue precedes the nouns in the same clause. Do not reorder into "compatibility ... is not claimed" forms without re-checking.
- v15 additions (RESEARCH.md Pattern 4): Phase 54 replay values (`HARNESS_FAIL`, `cpu-time-refused`, `759,909`, `no recorded next stop`, `epoch 2`), the three lane boundaries, and the Phase 54 filename policy question. Keep `version 16` and `unchanged` verbatim.

---

### `tests/gates/phase55_evidence.py` (gate module, request-response)

**Analog:** `tests/gates/phase49_evidence.py` (256 lines)

**Module docstring + imports** (`:1-31`):
```python
#!/usr/bin/env python3
"""Hermetic gate for the v14.0 evidence ceiling, non-claims and `agb` v16 pin.
...
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import List, Optional, Sequence

RECORD_NAME = "v14.0-evidence-ceiling.md"
PROFILE_NAME = "agb.json"
_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RECORD_PATH = _ROOT / "docs" / RECORD_NAME
DEFAULT_PROFILE_PATH = _ROOT / "profiles" / PROFILE_NAME
DEFAULT_DOCS_PATHS = (
    _ROOT / "docs" / "evidence-contract.md",
    _ROOT / "docs" / "profile-agb-hle.md",
)
```

**Reuse, do not duplicate, the overclaim engine.** Import it exactly as RESEARCH.md Pattern 4 recommends:
```python
import phase49_evidence as overclaim
```
Available helpers (all public, unchanged): `normalize` (`:110-112`), `_is_negated` (`:115-118`), `_sentence_overclaims` (`:121-129`), `check_docs` (`:146-153`), `SENTENCE_RE` (`:107`), and the constants `FORBIDDEN_OVERCLAIMS` (`:71-101`). The v14 module must not be edited (its test pins its behavior).

**Constants to pin** (`:33-38`):
```python
EXPECTED_PROFILE_VERSION = 16
EXPECTED_PROFILE_SHA256 = (
    "13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d"
)
EXPECTED_PROFILE_ID = "agb"
EXPECTED_PROFILE_SCHEMA = "gamebloke.profile/1"
```

**Record check shape** (`:132-143`):
```python
def check_record(text: str) -> List[str]:
    findings: List[str] = []
    flat = normalize(text)
    for phrase in REQUIRED_PHRASES:
        if phrase not in flat:
            findings.append("%s: missing phrase %r" % (RECORD_NAME, phrase))
    for sentence in SENTENCE_RE.split(flat):
        for label in _sentence_overclaims(sentence):
            findings.append("%s: assertive overclaim: %s" % (RECORD_NAME, label))
    return findings
```

**Profile pin check** (`:156-187`) — SHA-256 first, then JSON fields; keep the same finding strings so a planner can grep them.

**`validate()` aggregation** (`:190-227`): per-file `UnicodeDecodeError` / `OSError` handling with `unreadable:` findings; `--docs` **extends** the default docs set (`:242-245`).

**CLI + exit codes** (`:230-256`): `return 2` on findings, stderr prefix `phase49-evidence:`, `print("phase49-evidence ok")` and `return 0` on success. Copy the `--record` / `--profile` / `--docs` flags; the gate name becomes `phase55-evidence`.

**Additional lane-record checks (new in v15).** For `55-REPROFILE.md`, `55-JSMOLKA.md`, `55-LIBFUTURO.md`, reuse the ordered-frontmatter machinery from `tests/gates/phase54_replay.py`:
- `_resolve_phase_dir()` (`:23-44`) — **must copy verbatim**: milestone close-out moves `phases/<dir>` under `milestones/<milestone>-phases/<dir>`; the gate resolves active first, then the single archived match.
- `parse_frontmatter()` (`:150-172`) — `---` delimiters, one `key: value` line per header key, fixed ordered key set, duplicate-key refusal, trailing newline.
- `describe()` redaction (`:137-147`) — never republish a forbidden value in a finding (CI logs are public).
- `FORBIDDEN_PATTERNS` (`:92-109`) — 64-hex digest (lookarounds keep 40-hex commits valid), `/private/`, home paths, BIOS/save filenames, `owner-roms`, "BIOS bytes/file". Copy the whole tuple for every lane record; RESEARCH.md Pitfall 11 requires it.
- Wrapped-digest evasion check (`:230-233`): `DIGEST_RE.search(re.sub(r"\s+", "", text))`.

Do **not** put a `passed before a named profile stop` count check behind a hard-coded number alone — bind it to the same revision string that the table cites (`a7113b67e63f83a9b321696ddd7042ccfad6c881`).

---

### `tests/gates/test_phase55_evidence.py` (test, batch)

**Analog:** `tests/gates/test_phase49_evidence.py` (292 lines)

**Helpers** (`:24-41`):
```python
def real_record() -> str:
    return RECORD_PATH.read_text(encoding="utf-8")

def edit(text: str, old: str, new: str) -> str:
    assert old in text, old
    out = text.replace(old, new, 1)
    assert out != text
    return out

def overclaim(label: str) -> str:
    return real_record() + "\n" + label + "\n"
```

**Test classes to mirror** (`:44-292`): `RecordTests`, `ProfileTests`, `DocsTests`, `ValidateTests`, `CommandTests`.
- Every rule needs a red case: missing required phrase, each assertive overclaim form, changed profile version/hash/id/schema, invalid JSON, missing file, docs overclaim.
- Every matcher needs a green case proving it does not over-fire: negated BIOS equivalence, negated claim verb, negated non-claim list (`:125-142`).
- `CommandTests` captures stdout/stderr with `contextlib.redirect_*` and asserts exit codes 0/2 (`:247-288`); the `--docs` test monkeypatches `gate.DEFAULT_DOCS_PATHS` and restores it in `finally` (`:273-288`).
- Temporary copies use `tempfile.TemporaryDirectory(prefix="gamebloke-p49-evidence-")`; use `p55` in the new prefix.

New v15-specific negative controls (RESEARCH.md Pattern 4): wrong jsmolka count, missing `passed before a named profile stop`, full-suite overclaim ("the suite passes"), adoption claim ("libfuturo adopts"), a 64-hex digest in a lane record, a `/private/` path, and a missing `blocking-human`.

---

### `55-REPROFILE.md` (record, transform)

**Analog:** `.planning/workstreams/bios-less-service-path/phases/54-visible-retroarch-session-and-golden-sun-replay/54-REPLAY.md` (62 lines) for the ordered frontmatter + observation table, and `49-CLOSE-OUT.md:1-18` for the schema/date/branch/commit header style.

Frontmatter style (54-REPLAY.md `:1-27`): one `key: value` per line, schema `gamebloke.phase54-replay/1`, phase, identity, then observation keys, then `rom_digest: omitted`. Body style (`:29-62`): one paragraph stating exactly what was done, an `## Observations` table with `observation | result | detail`, then `## Scope` naming the ceiling and what is not claimed.

Skeleton from RESEARCH.md Code Example 2 is authoritative for fields. Bind every number to the receipt key named in `phase41_measure.py`:
- `workload` (`:809`), `guest_work` (`:833`), `variants[...].guest_fps` / `.realtime_ratio` / `.realtime_context` (`:616-626`), `task_driver_sha256` (`:1091`).
- `guest_fps = cycles / frame_cycles * 1e9 / elapsed_ns` (`:531-532`); `REALTIME_FRAME_RATE_CONTEXT = 59.7275` (`:106`).
- Guest-work identity fields are the `check_guest_work_equal` tuple (`:552-554`): `image_sha256`, `events_sha256`, `epoch_reached`, `final_cycles`, `retired_instructions`, `frame_sha256`, `ram_sha256`.

Refusal/exit conventions from the harness: findings print as `phase41-measure: refused <stage>: <code>: <detail>` and exit non-zero (`:1510-1514`); `private-evidence-missing` is the fresh-clone guard code (`:218`); `driver-missing` is the missing-build/toolchain code (`:408,461,471,867`); `stale-driver` is the binding-mismatch code (`:1312,1316,1401`). Transcribe these as observations, never as thresholds.

Do **not** use `phase43_profile.py decide` (RESEARCH.md Pattern 1: characterization-only). Record the capture count, the top exclusive leaves (`phase43_profile.py:403-404` prints `leaf N count=... total=... symbol=... image=...`), and the receipt directory.

---

### `55-JSMOLKA.md` (record, transform)

**Analog:** `54-REPLAY.md` for record shape; `docs/jsmolka-source-audit.md:90-105` for the stop language.

Required content (RESEARCH.md Pattern 2):
- Revision `a7113b67e63f83a9b321696ddd7042ccfad6c881`, the three pinned/derived digests, the eval addresses/registers, and the `cycle_limit 50000000` / `process_timeout 30` budget — cite `tests/gates/jsmolka_case.cmake:10,18-29,580-581`.
- The table with `Suite | Test labels | Named profile stop | Passed before the stop | Not run after the stop` and the exact sentence: "This is not a full-suite pass and makes no compatibility or hardware-accuracy claim."
- Local-only: not a CI gate. The refusal string from the lane is `local-cpu-suites: public-ci-refused` with exit 2 (`scripts/run-local-cpu-suites.sh:49-57`).

Exact existing stop language to reuse (audit `:90-105`): "the current CPU profile stops it as UNPREDICTABLE"; "These are actual suite outcomes, not timeout or runner failures"; "does not ... edit upstream test bodies, omit either suite, or count a stop as PASS."

---

### `55-LIBFUTURO.md` (record, transform)

**Analog:** archived `LIBFUTURO-FIT.md` (`git show gsd/v4.0-audio:.planning/milestones/v5.0-phases/21-installed-consumer-proof-and-libfuturo-fit/LIBFUTURO-FIT.md`) for the fit/evidence structure, plus `54-REPLAY.md` for the frontmatter.

Reuse the archived document's separation: **Measured Gamebloke behavior** / **Inspected LibFuturo contract** / **Fit** / **Follow-up**. The input-timing gap paragraph is the model: "Calling `lf_set_input` between frame advances cannot reproduce the measured cycle-1,536 control inside a single frame advance. This is an interface gap ... it is not a claim about every possible LibFuturo core implementation."

Record the actual local checkout HEAD (`34b77498...`, not the research's `3ff0dae...`) and the literals from RESEARCH.md Pattern 3 (fixture 1,024 bytes / `761db470...`; terminal 197,285 cycles / 17,957 instructions / 385 frames; BGR555 row 1 `1f 00 e0 03 00 00`; RGB24 row 1 `ff 00 00 00 ff 00 00 00 00`; extent 115,200, stride 720; mid-value `0x0010 -> 84 00 00`). State no link, no vendored header, no GBA profile, no extension-request filing.

---

### `55-CLOSE-OUT.md` (record, transform)

**Analog:** `.planning/workstreams/bios-less-service-path/milestones/v14.0-phases/49-evidence-ci-and-close-out/49-CLOSE-OUT.md` (89 lines)

Frontmatter (`:1-18`) — copy the key order exactly, changing schema/phase and allowing `diagnostics: skipped-arm-toolchain-absent`:
```yaml
---
schema: gamebloke.phase55-close-out/1
phase: 55
date: <date>
branch: <branch>
commit: <commit>
ci_commit: <commit>
hygiene_commit: <commit>
diagnostics_commit: <commit|none>
ci: pass
hygiene: pass
diagnostics: pass|skipped-arm-toolchain-absent
agb_profile_version: 16
agb_profile_sha256: 13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d
tags: none
releases: none
owner_gates: <list>
---
```

Body sections (`:20-89`): intro sentence ("It is a record of commands run locally; it creates no tag and no release."), `## CI workflow` (Command / Result / Details incl. test counts), `## Hygiene workflow`, `## Diagnostics workflow` (toolchain receipt check first), `## Tag and release state` (all four checks, verbatim command → result), `## Preserved agb v16 evidence`, `## Open owner gates`.

Critical honesty rules from RESEARCH.md Pitfall 7-9: state `HARNESS_FAIL`/`cpu-time-refused` at `759,909`, `no recorded next stop`, `frame_state: valid` at `epoch 2`, `presentation: not-observed`; HLE-25 stays `blocking-human`; record `Golden Sun (USA, Europe).gba` as an **open policy question**, and do not modify `54-REPLAY.md` (its gate pins the filename at `phase54_replay.py:58`).

Diagnostics: run `sh scripts/fetch-toolchain.sh --check --root build/toolchains` first (v14 recorded `toolchain-check PASSED ...` at `:44-47`). This host currently reports `install-missing`; if it is still absent, record the skip and do not call it a pass.

---

### `examples/libfuturo-adapter/convert.c` (utility, transform)

**Analog:** `adapters/libretro/gamebloke_libretro.c:302-332`

**Conversion pattern to copy exactly:**
```c
static uint8_t gbl_retro_expand_5(uint16_t component)
{
    return (uint8_t)((component << 3u) | (component >> 2u));
}
...
const uint16_t bgr555 = (uint16_t)(source[byte_index] |
    ((uint16_t)source[byte_index + 1u] << 8u));
const uint8_t red = gbl_retro_expand_5((uint16_t)(bgr555 & 31u));
const uint8_t green = gbl_retro_expand_5((uint16_t)((bgr555 >> 5u) & 31u));
const uint8_t blue = gbl_retro_expand_5((uint16_t)((bgr555 >> 10u) & 31u));
```

Differences required by the libfuturo RGB24 target:
- Write three bytes per pixel `R, G, B` at `dst[pixel*3 + 0/1/2]` (not packed XRGB8888).
- Stride 720, extent 115,200, source stride 480, source extent 76,800 (`GBL_V1_VIDEO_BYTES`, `include/gamebloke/gamebloke_v1.h:20`).
- Bit 15 is masked by the `& 31` / `>> 5 & 31` / `>> 10 & 31` extraction; do not read it.
- Refuse short input/capacity by writing nothing and setting `*dst_extent = 0`; on success write exactly 115,200 bytes and preserve any caller tail (the adapter's tail-sentinel test is the model: `consumer.c:1643-1647`, `all_bytes_equal(video_bytes + GBL_V1_VIDEO_BYTES, 4u, 0xA5u)`).
- C style: `stdint.h` fixed-width types, explicit `u` suffixes, `static` helpers, `(void)` casts, C17 no extensions (`examples/installed-consumer/CMakeLists.txt:4-6`).

---

### `examples/libfuturo-adapter/main.c` (local driver, file-I/O + request-response)

**Analog:** `examples/installed-consumer/consumer.c` (1,749 lines; read selectively)

Copy these seams:
- Public header include and feature macros (`:1-17`): `_DARWIN_C_SOURCE`, `_POSIX_C_SOURCE 200809L`, `<gamebloke/gamebloke_v1.h>`.
- ROM read: `read_rom_file()` (`:150-205`) — regular-file check, even length in `0xC0..GBL_V1_MAX_ROM_BYTES`, exact read, no trailing byte.
- Machine setup: `config.struct_size`, `GBL_V1_PROFILE_AGB`, `GBL_V1_START_DIRECT`, `GBL_V1_CARTRIDGE_ROM_ONLY`, allocator hooks (`:439-445`), then `gbl_v1_create` / `gbl_v1_load_rom` / `gbl_v1_set_input` (`:446-477`).
- Advance + read video: `gbl_v1_advance` with `units`/`cycle_budget` (`:1538-1550`), then `gbl_v1_read_video` into a `GBL_V1_VIDEO_BYTES + 4u` buffer (`:1634-1647`).
- Failure reporting: a `failure_category` string plus `snprintf` detail, printed as `installed-consumer: <category>: <detail>` on stderr, exit `EXIT_FAILURE` (`:1718-1747`). The Phase 21 diagnostic terminal literals (case 21001, cycle 197,285, row-1 pixels) are checked at `:1652-1665`.
- This driver is local-only and may link `gamebloke::api`; the conversion function must not.

---

### `examples/libfuturo-adapter/CMakeLists.txt` (config)

**Analog:** `examples/installed-consumer/CMakeLists.txt` (13 lines, entire file)

```cmake
cmake_minimum_required(VERSION 3.25)
project(gamebloke_installed_consumer LANGUAGES C)

set(CMAKE_C_STANDARD 17)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)

find_package(gamebloke CONFIG REQUIRED)

add_executable(gamebloke-installed-consumer consumer.c)
target_link_libraries(gamebloke-installed-consumer PRIVATE gamebloke::api)
target_compile_options(gamebloke-installed-consumer PRIVATE
  "$<$<C_COMPILER_ID:GNU,Clang,AppleClang>:-Wall;-Wextra;-Wpedantic;-Wconversion;-Wshadow;-Wstrict-prototypes;-Wmissing-prototypes;-Wundef;-Wcast-qual>")
```

Copy the whole file; add `convert.c` to the executable sources, add `convert.h` via `target_include_directories(... PRIVATE .)`. Do **not** add a libfuturo `find_package`/`target_link_libraries` (RESEARCH.md Pattern 3).

---

### `tests/gates/libfuturo_rgb24_test.c` (test, batch)

**Analog:** `tests/hash_test.c:26-40` (owned-synthetic known-answer test style)

```c
static unsigned int test_number;
static unsigned int test_failures;

static void test_case(bool passed, const char *description)
{
    test_number++;
    printf("%s %u - %s\n", passed ? "ok" : "not ok", test_number, description);
    if (!passed) {
        test_failures++;
    }
}
```
Conventions: known-answer vectors with their provenance commented in the file header (`hash_test.c:8-19`), `main` returns non-zero when `test_failures != 0`, no external fixtures.

Vectors to pin (RESEARCH.md Code Example 4, owned synthetic bytes):
```text
BGR555 0x001f -> RGB24 ff 00 00
BGR555 0x03e0 -> RGB24 00 ff 00
BGR555 0x0000 -> RGB24 00 00 00
BGR555 0x0010 -> RGB24 84 00 00
row 1 at byte 720 = ff 00 00 00 ff 00 00 00 00
full extent = 115200, stride = 720
byte at offset 115200 (capacity allows) is unchanged
short input / short capacity -> *dst_extent == 0 and no write
```

Alternative if a `cmake -P` driver is preferred: `tests/gates/contract_case.cmake:15-50` shows the required `-DCASE/-DSRC/-DBIN` validation, per-case dispatch, and `gbl_expect_fail(COMMAND ... REGEX <stable reason>)` negative-control helper. Prefer the plain C executable below — it is cheaper and matches `hash_test`.

---

### `tests/core.cmake` (config, test registration)

**Analog:** `tests/core.cmake:6-12`

```cmake
add_executable(hash_test tests/hash_test.c runner/sha256.c)
target_include_directories(hash_test PRIVATE runner)
target_link_libraries(hash_test PRIVATE gbl_warnings)
gbl_add_test(
  NAME runner.hash
  LABELS runner unit
  COMMAND $<TARGET_FILE:hash_test>)
```

Registration rules:
- `tests/core.cmake` is included for `GBL_LANE STREQUAL "ci" OR "asan"` (`CMakeLists.txt:729-730`), so the new test must be listed in **both** `tests/inventory/ci.txt` and `tests/inventory/asan.txt` (e.g. `runner.hash runner,unit` at `ci.txt:1279`, `asan.txt:986`).
- Test names match `^[a-z0-9][a-z0-9._-]*$` (`cmake/GblTests.cmake:24-26`); proposed name `libfuturo.rgb24` with labels `gate unit` (inventory row `libfuturo.rgb24 gate,unit`, sorted).
- The executable must compile without the archive, ROMs, network or Docker; only `convert.c` + the test main.
- `gbl_add_test` must be called at top-level directory scope via `include()` (`cmake/GblTests.cmake:16-18`).

---

### `tests/ci_gates.cmake` (config, gate registration)

**Analog:** `tests/ci_gates.cmake:53-96` (ci+hygiene block)

```cmake
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "hygiene")
  find_package(Python3 3.8 REQUIRED COMPONENTS Interpreter)
  gbl_add_test(
    NAME gates.phase54.replay.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase54_replay
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase54.replay.unit PROPERTIES TIMEOUT 60)
endif()
```

Add `gates.phase55.evidence.unit` inside this block with the same `find_package`, `LABELS gate records unit`, `WORKING_DIRECTORY`, and `TIMEOUT 60`. The comment above the block explains why (`.planning`-only PRs skip the heavy ci jobs; `records` label makes the hygiene preset select it). Follow the comment style of the surrounding entries (`:62-66`, `:74-77`).

### `tests/inventory/ci.txt` / `hygiene.txt` / `asan.txt` (config)

**Analog rows:** `ci.txt:982-990`, `hygiene.txt:46-51`, `asan.txt:986`

Rows are `<name> <labels sorted, comma-joined>`; the inventory compare fails configure with `inventory: configure-mismatch` (`cmake/InventoryCompare.cmake:21-57`, invoked from `cmake/GblTests.cmake:64-69`). New rows:
```text
# tests/inventory/ci.txt (sorted position near the phase rows)
gates.phase55.evidence.unit gate,records,unit
libfuturo.rgb24 gate,unit

# tests/inventory/hygiene.txt (sorted)
gates.phase55.evidence.unit gate,records,unit

# tests/inventory/asan.txt (sorted; only if the C test is registered in tests/core.cmake)
libfuturo.rgb24 gate,unit
```

---

### `docs/verification.md` (doc, transform)

**Analog:** the file's own established sections.

- Re-profile: extend `## In-game measurement` → `### Dated characterization` (`:608-645`). Keep the opening convention ("Dated <date>, Darwin arm64, Release build (`-O3 -DNDEBUG`), one host, one run (`run-...`, receipt `...`, accepted by `validate ...`): a characterization of this workload on this host, not a performance claim.") and the closing rule "This table is the only place measured numbers are written into tracked documentation or code; the receipt holds them in the ignored tree." (`:643-644`).
- Post-fix leaves: extend `## In-game profile` (`:673-804`) using the `### Profile claim ceiling` blockquote style (`:681-688`) and the 20 percent promotion bar wording.
- libfuturo: add a `## Libfuturo RGB24 prototype` section modeled on `## Libretro session report` (`:806-905`): Subject paragraph, `### Report shape`, `### Counters`, `### Controls`, `### Running it locally`, `### What the report does not establish` (the last always repeats the no-claim sentence, `:898-905`).
- jsmolka: cross-reference the audit and restate "passed before a named profile stop" — do not duplicate the table (it lives in `docs/jsmolka-source-audit.md`).

---

### `docs/verify.md` (doc, transform)

**Analog:** `## Lanes` table (`:137-148`) and `## Local jsmolka CPU suites` (`:172-218`).

- Add a `local libfuturo` row to the lane table in the same `| Lane | Command | Notes |` shape, e.g. `| local libfuturo RGB24 | see [verification](verification.md#...) | Local-only prototype validation; never run in hosted CI. |`
- In the jsmolka section, add the pass-count sentence after the existing stop sentence ("Under the current profile, ARM stops at test 234's malformed `CMP` and Thumb stops at test 227's empty `LDM` list. The memory suite reaches its zero evaluator.") — keep the existing wording and add counts as "passed before the stop", with a link to the audit table.

---

### `docs/jsmolka-source-audit.md` (doc, transform)

**Analog:** `## Compatibility stops under the current CPU profile` (`:90-105`) and the pinned-source table (`:23-33`).

Add a new `## Pass counts at the pinned revision` section after the compatibility stops, with the revision `a7113b67e63f83a9b321696ddd7042ccfad6c881`, the stop tests/opcodes already named there, and the counts table from RESEARCH.md Code Example 3. Close with: "This lane is local-only and is not a CI gate. It makes no compatibility, hardware-accuracy, or playability claim. A named profile stop is a deliberate policy stop, not a suite failure." Existing heading style is `##` for sections, tables with `| --- |` separators, SHA-256 in backticks.

---

### `docs/evidence-contract.md` / `docs/profile-agb-hle.md` (doc, cross-link)

**Analog:** the v14 cross-links.
- `docs/evidence-contract.md:490-491`: "The exact v14.0 evidence ceiling and its explicit non-claims are recorded in [v14.0-evidence-ceiling.md](v14.0-evidence-ceiling.md)." Add the v15 sentence immediately after, same link form.
- `docs/profile-agb-hle.md:90-93`: same pattern inside the ceiling paragraph. Do not change the v14 sentences.

---

### `REQUIREMENTS.md`, `ROADMAP.md`, `STATE.md` (state)

**Analogs:**
- `REQUIREMENTS.md:73-92` checkbox lines (`- [ ] **HLE-27**: ...`) and `:140-145` traceability table (`| HLE-27 | Phase 55 | Pending |`). Flip HLE-27..30 to `[x]` / `Complete`; leave HLE-25 `[ ]` / `Pending`.
- `ROADMAP.md:15` (`- [ ] **Phase 55: ...**`) and `:123` Phase 55 plan section. Tick the phase box and add plan rows; do not declare the milestone closed while HLE-25 is open.
- `STATE.md:1-15` frontmatter (`current_phase`, `status`, `stopped_at`, `last_updated`, `last_activity`, `progress`) and `## Current Position`. Follow the existing field order and the `Progress: [███...]` line format. Phase 54 stays `verification_deferred_human` until `/gsd-verify-work 54` passes.

Do not create `v15.0-MILESTONE-AUDIT.md` (RESEARCH.md Pattern 5: `/gsd-audit-milestone` owns it).

---

### Phase 21 archive restore (restore, not authoring)

**Source:** `gsd/v4.0-audio` tip `614d1c1082e59112699e5115d4cd92c2949558a3` (manifest SHA-256 `ffddc8684634d1f34c3584d38215cce7ddf6268f9aa282eb8057c2d953a24cc7`).

```sh
git checkout gsd/v4.0-audio -- \
  .planning/milestones/v5.0-phases/21-installed-consumer-proof-and-libfuturo-fit
sh scripts/check-installed-consumer.sh --archive-preflight
# expected: phase21-archive: references verified  (exit 0)
```

The archive tree (20 files) includes `LIBFUTURO-FIT.md`, `fixture-manifest.json`, `21-DIAGNOSTIC-NOTICE.md`, `21-VERIFICATION.md`, and the plan/summary records. `--archive-preflight` must be used alone (`scripts/check-installed-consumer.sh:16-26`); the validator lives in `scripts/check-installed-consumer.cmake` (stage `archive-preflight`, `:85-561`). Do not restore `a72dd49c` — its manifest notice path fails the current preflight.

## Shared Patterns

### Hermetic record gate (applies to `phase55_evidence.py` and its test)
**Source:** `tests/gates/phase49_evidence.py` + `tests/gates/test_phase49_evidence.py`
**Apply to:** the v15 ceiling check and the three lane records.
Rules: read only tracked text + `profiles/agb.json`; no private evidence, Docker, runner, network, or build; findings as `List[str]` with a stable prefix; exit 2 with stderr findings; `unittest` negative control per rule; `TIMEOUT 60`.

### Ordered-frontmatter record + redaction (applies to lane records)
**Source:** `tests/gates/phase54_replay.py:92-172`
**Apply to:** `55-REPROFILE.md`, `55-JSMOLKA.md`, `55-LIBFUTURO.md`.
Copy `_resolve_phase_dir`, `parse_frontmatter`, `describe`, `FORBIDDEN_PATTERNS`, and the wrapped-digest scan. Every finding must be safe for public CI logs.

### Overclaim detection (applies to the ceiling doc and the docs audit)
**Source:** `tests/gates/phase49_evidence.py:68-153`
**Apply to:** `docs/v15.0-evidence-ceiling.md`, `docs/evidence-contract.md`, `docs/profile-agb-hle.md`, `docs/verification.md`, `docs/verify.md`, `docs/jsmolka-source-audit.md`, and the lane records.
Import, never reimplement. Assertive verb forms are caught; bare nouns and negated non-claims pass.

### Local-only lane boundary
**Source:** `tests/gates/phase41_measure.py:218`, `scripts/run-local-cpu-suites.sh:49-57`
**Apply to:** all three lanes.
The re-profile refuses `private-evidence-missing`; the jsmolka script refuses `public-ci-refused`; libfuturo full validation needs the restored archive + local diagnostic. CI checks only the tracked records and the owned-synthetic conversion.

### Registration + inventory reconciliation
**Source:** `tests/ci_gates.cmake:53-96`, `cmake/GblTests.cmake:19-69`, `tests/inventory/*.txt`
**Apply to:** every new test.
`gbl_add_test` at top-level scope; labels sorted; row added to every lane inventory that includes the file (`ci`, `hygiene` for record gates; `ci`, `asan` for `tests/core.cmake` executables); configure fails on mismatch.

### Owned-synthetic C test
**Source:** `tests/hash_test.c:26-40`, `examples/installed-consumer/CMakeLists.txt:4-13`
**Apply to:** `libfuturo_rgb24_test.c`.
C17, no extensions, fixed-width types, `-Wall -Wextra -Wpedantic -Wconversion ...`, known-answer vectors with provenance comments, no external fixture.

### Sanitized transcription of private measurements
**Source:** `docs/verification.md:608-644`, `54-REPLAY.md:29-62`
**Apply to:** `55-REPROFILE.md` and the `docs/verification.md` tables.
Only sanitized fields cross into tracked text; raw receipts stay under `private/`; one dated table is the single place measured numbers are written.

## No Analog Found

| File | Role | Data Flow | Reason |
|---|---|---|---|
| `examples/libfuturo-adapter/convert.h` | header | n/a | No existing local example header; model the constant block on `examples/installed-consumer/consumer.c:19-28` and the public constants in `include/gamebloke/gamebloke_v1.h:20,124`. |

Everything else has a tracked analog. There is no prior libfuturo conversion function and no prior `examples/` driver beyond `installed-consumer`, so `convert.c`/`main.c` are role-matches (same conversion/API seams), not exact copies.

## Metadata

**Analog search scope:** `docs/`, `tests/gates/`, `tests/`, `examples/`, `adapters/libretro/`, `cmake/`, `scripts/`, `.planning/workstreams/bios-less-service-path/`, `gsd/v4.0-audio` archive.
**Files scanned:** 22 tracked files read in full or in targeted ranges; 3 inventories; 1 branch archive listing.
**Tracked-source gate:** every analog path passed `git ls-files -- <path>` (non-empty). No `.gsd/capabilities/` mirror paths are referenced.
**Pattern extraction date:** 2026-12-10.
