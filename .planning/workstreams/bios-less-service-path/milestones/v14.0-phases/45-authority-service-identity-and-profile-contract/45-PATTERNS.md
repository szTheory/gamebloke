# Phase 45: Authority, Service Identity, and Profile Contract - Pattern Map

**Mapped:** 2026-12-08
**Files analyzed:** 23 (7 new, 16 modified)
**Analogs found:** 23 / 23 (every target has a tracked in-repo analog)

**Locked decisions this map assumes (from 45-CONTEXT.md):**
- `contract_version: 16` + `profile_version: 1`; the four policy-version minimums read `contract_version` with a fallback to `profile_version` (45-CONTEXT.md:43-49).
- Distinct refusal codes: `profile-missing`, `profile-unreadable`, `bad-bios-provider`; all `REFUSED` + `guest-not-executed` (45-CONTEXT.md:72-75).
- Registry closure (`bad-hle-service`) is a profile-time check; `gbl_bios_provider_valid` grammar is unchanged (45-CONTEXT.md:30-36).
- Every grammar-valid provider form passes through verbatim; `machine`/`boot` stay fixed (45-CONTEXT.md:63-67).

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `.planning/.../45-G4-DECISION.md` | doc / decision record | transform (frontmatter + prose) | `.planning/workstreams/libretro-session-throughput/phases/44-golden-sun-stop-attribution/44-G4-OPTIONS.md` | role-match |
| `.planning/.../45-SWI-0B-IDENTITY.md` | doc / identity record | transform | `44-G4-OPTIONS.md` frontmatter + `tests/gates/phase44_trace.py` record schema | role-match |
| `contracts/hle-services.json` | config / authority | CRUD (typed JSON read) | `contracts/evidence.json` | exact (data shape) |
| `cmake/CheckHleServices.cmake` | validator (CMake script) | request-response (file in, findings out) | `cmake/CheckRegistry.cmake` | exact |
| `profiles/agb-hle.json` | config / profile | CRUD (typed JSON read) | `profiles/agb.json` | exact |
| `docs/profile-agb-hle.md` | doc | transform | `docs/profile-agb.md` | exact |
| `tests/gates/hle_case.cmake` | test (negative-control CMake) | batch | `tests/gates/contract_case.cmake` | exact |
| `tests/gates/phase45_decision.py` (recommended) | test (hermetic text gate) | transform | `tests/gates/phase44_trace.py` | role-match |
| `tests/gates/test_phase45_decision.py` (recommended) | test | batch | `tests/gates/test_phase44_trace.py` | exact |
| `cmake/CheckProfile.cmake` | validator | request-response | itself (version sites, doc sync) + `CheckRegistry.cmake` array idiom | exact (self) |
| `cmake/CheckContract.cmake` | validator (comment only) | request-response | itself, lines 106-131 | exact (self) |
| `docs/evidence-contract.md` | doc | transform | itself, lines 49-65 | exact (self) |
| `docs/profile-agb.md` | doc (prose only) | transform | itself, lines 29-50 | exact (self) |
| `runner/run.h` | header / model | request-response | itself, options + result struct | exact (self) |
| `runner/main.c` | controller (CLI) | request-response | itself, `parse_options` / `print_usage` | exact (self) |
| `runner/run.c` | service (reader + refusal) | file-I/O | itself, `gbl_runner_set_refusal` + `gbl_runner_read_rom` | exact (self) |
| `runner/result.c` | service (writer) | streaming | itself, claim writer + `gbl_runner_json_string` | exact (self) |
| `tests/gates/profile_case.cmake` | test | batch | itself, `bad_bios_provider` / `bad_version` branches | exact (self) |
| `tests/gates/runner_case.cmake` | test | batch | itself, `run_json` + `expect_usage` | exact (self) |
| `tests/runner_test.c` | test (C harness) | batch | itself, lines 285-319 / 2350-2365 | exact (self) |
| `tests/gates.cmake` | test config | batch | profile/registry registration blocks | exact |
| `tests/core.cmake` | test config | batch | runner test registration block | exact |
| `tests/ci_gates.cmake` | test config | batch | phase43/phase44 Python unit registration | exact |
| `tests/inventory/{ci,hygiene,asan}.txt` | config | batch | existing `profile.*` / `runner.*` lines | exact |

---

## Pattern Assignments

### `.planning/.../45-G4-DECISION.md` (doc, transform)

**Analog:** `.planning/workstreams/libretro-session-throughput/phases/44-golden-sun-stop-attribution/44-G4-OPTIONS.md`

**Frontmatter pattern** (44-G4-OPTIONS.md:1-9):
```yaml
---
schema: gamebloke.phase44-options/1
outcome_class: swi-stop
trace_outcome: executed
trace_stop: no-bios-swi
decision: owner-pending
status: blocking-human
gate: G4
---
```
Phase 45 mirrors the ordering but sets `decision: S1`, `status: authorized`,
`decided_by: owner`, `decided_at: 2026-12-08`, and keeps
`gate_class: blocking-human` (45-CONTEXT.md:51-54, 78-81). A phase-specific
schema such as `gamebloke.phase45-decision/1` is discretion, but the `---`
delimiter/ordered-key style is the established pattern.

**Evidence-bullet pattern** (44-G4-OPTIONS.md:11-21): one `- key: value` bullet per
recorded fact (`first_stop_kind`, `swi_isa`, `swi_comment`, `stop_pc`,
`backup_region_access`, `loader_admission`, `profile`, `rom_sha256`). Reuse this
shape for the "no implementation before the decision" and rights bullets.

**Ordering constraint:** commit this file before any implementation commit
(45-CONTEXT.md:88-89). No automated gate can prove git order; the plan must
sequence commits.

---

### `.planning/.../45-SWI-0B-IDENTITY.md` (doc, transform)

**Analog:** `44-G4-OPTIONS.md:1-21` (frontmatter + evidence bullets) and the
record-validation conventions in `tests/gates/phase44_trace.py:1283`,
`:1454-1470`, `:1539-1587`.

**Header key convention** (phase44_trace.py:1283):
```python
OPTIONS_HEADER_KEYS = ("schema", "outcome_class", "trace_outcome", "trace_stop", "decision",
```
The phase-45 identity record should pin an ordered header set in the same way if a
text gate is added. Required content is fixed by 45-CONTEXT.md:83-86:
Thumb `DF0B` and ARM `EF0B0000` → `CpuSet`; ARM `EF00000B` explicitly not the
same service; label `secondary-source-qualified`; no primary-source claim.

---

### `contracts/hle-services.json` (config/authority, CRUD)

**Analog:** `contracts/evidence.json` (whole file, 17 lines)

**Authority-file shape** (contracts/evidence.json:1-16):
```json
{
  "schema": "gamebloke.evidence/1",
  "source_labels": ["REF", "SRC", "IMPL", "INF", "UNK"],
  "provenance_classes": ["project-authored", "...", "disputed"],
  "claim_fields": ["machine", "boot", "bios_provider", "cart", "input_timeline", "evidence"],
  "states": [
    {"name": "PASS", "ran": "true", "digest": "required", "reason": "optional"},
    ...
  ]
}
```
Follow this exactly: top-level `schema` first, one array of objects, no comments,
2-space indent, trailing newline. `cmake/GblJson.cmake:13-27` rejects comments,
trailing commas, trailing content, and duplicate keys.

**Recommended shape** (from 45-RESEARCH.md:361-385): `schema`
`gamebloke.hle-services/1`, `services` array with one `cpuset` entry carrying
`name`, `swi: 11`, `encodings.thumb: "DF0B"`, `encodings.arm: "EF0B0000"`,
`identity_basis: "secondary-source-qualified"`, `identity_sources`,
`parameters`, `guard`, `return`, `evidence_ceiling`.

---

### `cmake/CheckHleServices.cmake` (validator, request-response)

**Analog:** `cmake/CheckRegistry.cmake` (159 lines) — the closest match: a
separate in-tree authority read by a small script-mode validator with its own
finding family.

**Header / reason-code pattern** (CheckRegistry.cmake:1-33):
```cmake
# Dispute registry validator (D-01, D-02, D-05, D-12, EVID-06).
#
#   include(cmake/CheckRegistry.cmake)
#   gbl_registry_read(<prefix> <registry-file> <vocab-prefix>)
#
# Script mode:   cmake -DREGISTRY=<registry/disputes.json> -DVOCAB=<contracts/evidence.json> \
#                      -P cmake/CheckRegistry.cmake
#
# Reason codes (printed as `registry: <code>: <detail>`, every finding reported):
#   usage             script mode without -DREGISTRY= or without -DVOCAB=
#   bad-schema        schema is not exactly gamebloke.disputes/1
#   ...
```
Mirror it with a `hle:` family: `usage`, `bad-schema`, `missing-field`,
`bad-name`, `duplicate-name`, `bad-swi`, `bad-encoding`, `bad-identity-basis`,
`bad-evidence-ceiling`, and a pinned `cpuset` membership check (the analogue of
`GBL_PIN_SEED_DISPUTES` at CheckRegistry.cmake:44-46).

**Pinned-set pattern** (CheckRegistry.cmake:44-46):
```cmake
set(GBL_PIN_SEED_DISPUTES
  disp-dma-latch disp-gbatek-errata disp-hblank-flag-edge
  disp-mgba-suite-22 disp-mgba-suite-24 disp-mgba-suite-27)
```

**Array-of-objects validation pattern** (CheckRegistry.cmake:83-137):
```cmake
set(ids "")
gbl_json_length(count "${doc}" entries)
if(count LESS 0)
  gbl_finding(registry missing-field "entries")
  set(count 0)
elseif(count GREATER 0)
  math(EXPR last "${count}-1")
  foreach(i RANGE ${last})
    gbl_json_type(ety "${doc}" entries ${i})
    if(NOT "${ety}" STREQUAL "OBJECT")
      gbl_finding(registry missing-field "entries[${i}]")
      continue()
    endif()
    gbl_json_string(id "${doc}" entries ${i} id)
    ...
```
This is the exact idiom for `services[]`: TYPE-check the row, then each field,
index with `[${i}]` in every detail string, and `continue()` after a structural
failure. Duplicate detection uses `if("${id}" IN_LIST ids)` (CheckRegistry.cmake:104-107).

**Script-mode entry pattern** (CheckRegistry.cmake:149-159):
```cmake
if(CMAKE_SCRIPT_MODE_FILE STREQUAL CMAKE_CURRENT_LIST_FILE)
  foreach(var REGISTRY VOCAB)
    if(NOT DEFINED ${var} OR "${${var}}" STREQUAL "")
      message(FATAL_ERROR "registry: usage: -D${var}= is required")
    endif()
  endforeach()
  gbl_contract_read(V "${VOCAB}")
  gbl_registry_read(R "${REGISTRY}" V)
  gbl_findings_finish(registry "ok (${R_COUNT} entries)")
endif()
```
Keep the `include_guard(GLOBAL)` + `cmake_minimum_required(VERSION 3.25)`
prologue (CheckRegistry.cmake:35-40) and make the checker callable from
`CheckProfile.cmake` without script mode (the `gbl_registry_read` include pattern).

**Finding accumulator** (cmake/GblJson.cmake:48-68): `gbl_finding(<family> <code>
<detail>)` prints `family: code: detail`; `gbl_findings_finish(<family> <ok-line>)`
prints the ok line or `FATAL_ERROR`. Never print file content or `string(JSON)`
error text (GblJson.cmake:26-27).

---

### `profiles/agb-hle.json` (config/profile, CRUD)

**Analog:** `profiles/agb.json` (4,408 lines) — clone byte-for-byte, then patch.

**Top-level shape to clone** (profiles/agb.json:1-10):
```json
{
  "schema": "gamebloke.profile/1",
  "profile_version": 16,
  "id": "agb",
  "machine": "agb",
  "boot": "direct-start",
  "bios_provider": "none",
  "cart": {
    "kind": "rom-only"
  },
```
**Exact delta only** (45-CONTEXT.md:43-49; 45-RESEARCH.md:631-639):
```json
"profile_version": 1,
"contract_version": 16,
"bios_provider": "hle:cpuset",
"hle": { "services": ["cpuset"] }
```
Every other section (`timing`, `ppu_policy`, `bus_policy`,
`initialization_policy`, `cpu_policy`, `irq_input_power_policy`, `read_policy`,
`audio_policy`, `unmodeled`, `timing_model`, `waitcnt_policy`, `dma_policy`)
must be copied unchanged; the validator compares them to the cloned narrative.
Do not touch `profiles/agb.json` (45-RESEARCH.md:440-449).

**Required-field and provider check sites the new profile must satisfy**
(CheckProfile.cmake:3330-3410): `schema` exact, `profile_version` positive
integer, `id`/`machine` `agb`, `boot` `direct-start`, `bios_provider` grammar,
`cart.kind` `rom-only`, `timing` 11 keys. The provider check is:
```cmake
gbl_json_string(bios "${doc}" bios_provider)
if("${bios}" STREQUAL "<missing>")
  gbl_finding(profile missing-field "bios_provider")
else()
  gbl_bios_provider_valid(bios_ok "${bios}")
  if(NOT bios_ok)
    gbl_finding(profile bad-bios-provider "bios_provider")
  endif()
endif()
```

---

### `docs/profile-agb-hle.md` (doc, transform)

**Analog:** `docs/profile-agb.md` (1,224 lines) — copy the full file, then patch.

**Header/version convention** (docs/profile-agb.md:1-21):
```markdown
# The `agb` profile

`profiles/agb.json` is the authority for this profile. This file is the narrative
that explains it; a check compares the two, ...

profile_version: 16
```
Patch only: title → `# The `agb-hle` profile`; the single `profile_version: 1`
line; `## Machine` prose (docs/profile-agb.md:29-32 says "There is no other
profile id"); `## BIOS provider` prose (docs/profile-agb.md:39-50); any prose
naming `agb` as the only/default profile. Do not shorten it — `gbl__profile_doc_sync`
requires the full synchronized headings/tables (CheckProfile.cmake:3221-3327).

**Doc-version rule** (CheckProfile.cmake:3122-3160): exactly one standalone
`profile_version: N` line; zero or more than one is `doc-version-mismatch`.

**Required headings** (CheckProfile.cmake:3244-3255): `## Bus policy`,
`## Initialization policy`, `## Read policy`, `## CPU direct-start policy`,
`## CPU instruction scope`, plus the tables checked at 3257-3327.

---

### `cmake/CheckProfile.cmake` (validator, modified)

**Analog:** itself.

**Reason-code header** (CheckProfile.cmake:12-77) — add `bad-hle-service` to the
alphabetized list with a one-line boundary statement (grammar failures stay
`bad-bios-provider`).

**Required-field owner** (CheckProfile.cmake:3330-3410) — add the `hle` closure
check immediately after the `bios_provider` grammar check at 3371-3379. The
closure check needs `bios_provider`'s `hle:` names and `hle.services`:
- missing/not object/not array → `bad-hle-service`
- empty string / non-string / duplicate → `bad-hle-service`
- name absent from `contracts/hle-services.json` → `bad-hle-service`
- set inequality with the `hle:` names → `bad-hle-service`
- non-empty `hle.services` with a non-`hle:` provider → `bad-hle-service`
- `bios_provider: "none"` with no `hle` key → valid (`agb` v16)

**Version-minimum sites to change to `contract_version` with fallback**
(45-CONTEXT.md:43-49). Four sites, each currently reads `profile_version`:
```cmake
# CheckProfile.cmake:1100-1103 (CPU, >=5)
string(JSON cpu_version ERROR_VARIABLE version_error GET "${doc}" profile_version)
if(NOT "${cpu_version}" MATCHES "^[1-9][0-9]*$" OR cpu_version LESS 5)
  gbl_finding(profile cpu-policy-value "profile_version: expected 5 or later for this CPU contract")
endif()
```
```cmake
# CheckProfile.cmake:1195-1201 (IRQ, >=7)
string(JSON policy_version ERROR_VARIABLE version_error GET "${doc}" profile_version)
if(NOT "${policy_version}" MATCHES "^[1-9][0-9]*$" OR policy_version LESS 7)
  gbl_finding(profile irq-policy-value "profile_version: expected 7 or later for Phase 8 policy")
endif()
```
```cmake
# CheckProfile.cmake:1479-1485 (PPU, >=15)
string(JSON policy_version ERROR_VARIABLE version_error GET "${doc}" profile_version)
if(NOT "${policy_version}" MATCHES "^[1-9][0-9]*$" OR policy_version LESS 15)
  gbl_finding(profile ppu-policy-value "profile_version: expected 15 or later ...")
endif()
```
```cmake
# CheckProfile.cmake:1562-1573 (audio, >=16)
gbl_json_type(version_type "${profile}" profile_version)
if(NOT "${version_type}" STREQUAL "NUMBER")
  gbl_finding(profile audio-policy-value "profile_version: expected 16 or later for audio policy")
else()
  string(JSON profile_version GET "${profile}" profile_version)
  if(NOT profile_version MATCHES "^[1-9][0-9]*$" OR profile_version LESS 16)
    gbl_finding(profile audio-policy-value "profile_version: expected 16 or later for audio policy")
  endif()
endif()
```
Pattern: read `contract_version` when present and numeric, else fall back to
`profile_version`; keep the finding code and message shape so existing negative
controls (`profile.nc.bad_version`, `profile.nc.cpu_policy_value`) still match.

**Script-mode entry / usage guard** (CheckProfile.cmake:3421-3428):
```cmake
if(CMAKE_SCRIPT_MODE_FILE STREQUAL CMAKE_CURRENT_LIST_FILE)
  foreach(var PROFILE DOC REGISTRY VOCAB)
    if(NOT DEFINED ${var} OR "${${var}}" STREQUAL "")
      message(FATAL_ERROR "profile: usage: -D${var}= is required")
    endif()
  endforeach()
```
A new `HLE`/registry argument must be OPTIONAL — older selection tests invoke
`CheckProfile.cmake` with exactly the four variables (45-RESEARCH.md:570-574).
Either default it to `<source>/contracts/hle-services.json` or skip closure when
absent, and only the `agb-hle` lint passes it.

**Full-run entry** (CheckProfile.cmake:3610-3633): the success line is hardcoded
`ok (agb v${version}, 11 timing constants, ${um_len} unmodeled)`. A new
`profile.lint.agb-hle` positive must match `agb v1` (not `agb-hle v1`) unless
the line is deliberately changed. Also `gbl__profile_doc_sync` is called with
`"${version}"` — decide whether it gets `profile_version` (1) or
`contract_version` (16); the doc's `profile_version:` line must match whichever
is passed.

---

### `cmake/CheckContract.cmake` (validator, comment only)

**Analog:** itself, lines 106-131.

```cmake
# SWI names inside hle: are not checked against a table of BIOS calls, and the
# retired milestone labels (M0, M1, M1b, M2) match none of the forms.
function(gbl_bios_provider_valid out value)
  string(REPEAT "[0-9a-f]" 40 hex40)
  string(REPEAT "[0-9a-f]" 64 hex64)
  set(ok FALSE)
  if("${value}" MATCHES "^none$"
      OR "${value}" MATCHES "^project-stub$"
      OR "${value}" MATCHES "^hle:[A-Za-z0-9_]+(,[A-Za-z0-9_]+)*$"
      OR "${value}" MATCHES "^replacement:[a-z0-9][a-z0-9._-]*@${hex40}$"
      OR "${value}" MATCHES "^user-official@${hex64}$")
    set(ok TRUE)
  endif()
  set(${out} ${ok} PARENT_SCOPE)
endfunction()
```
Change the COMMENT only: names are grammar-only here and in the result validator;
profile-time validation checks them against `contracts/hle-services.json`. Do not
make the function registry-aware (45-RESEARCH.md:558-562).

---

### `docs/evidence-contract.md` (doc, modified)

**Analog:** itself, lines 49-65.
```markdown
## BIOS provider

The accepted `bios_provider` forms (the R1 grammar) are:
...
Names inside an `hle:` list are not checked against a table of BIOS calls. The older
milestone labels (M0, M1, M1b, M2) are retired and match none of the forms. The one
function that decides this is `gbl_bios_provider_valid` in `cmake/CheckContract.cmake`;
the profile validator and the result validator both call it.
```
Patch the sentence at 62 to scope "not checked" to the grammar/result validator
and add that profile validation checks `hle:` names against
`contracts/hle-services.json` with `bad-hle-service`.

---

### `docs/profile-agb.md` (doc, prose only)

**Analog:** itself, lines 29-50.
```markdown
## Machine

The profile id and machine are both `agb`: the original Game Boy Advance. There is
no other profile id in v1.0.
...
## BIOS provider

The v1.0 default is `none`. The accepted provider forms are:
...
Names inside an `hle:` list are not checked against a table of BIOS calls.
```
These statements become false with `agb-hle`. Update only the false prose; do not
change any synchronized table or the `profile_version: 16` line, and do not touch
`profiles/agb.json` (45-RESEARCH.md:695-698).

---

### `runner/run.h` (header/model, modified)

**Analog:** itself.

**Options struct** (run.h:36-61) — add `const char *profile_path;` with a comment
in the existing style (NULL = no profile):
```c
typedef struct gbl_runner_options {
    const char *rom_path;
    const char *fixture_id;
    uint64_t cycle_budget;
    ...
    /* A non-NULL path requests one valid raw mode-3 frame. */
    const char *video_output_path;
```

**Result struct** (run.h:194-243) — add a bounded provider buffer near the refusal
fields:
```c
typedef struct gbl_runner_result {
    gbl_runner_status status;
    char reason[96];
    bool has_refusal;
    char refusal_code[64];
    char refusal_postcondition[96];
```
Suggested: `char bios_provider[256];` (or a `#define` capacity) initialized empty;
the writer falls back to `"none"`. Do not add a `has_` flag if the empty-string
sentinel is used — it keeps the default path simple.

**Constants** (run.h:13-23) — add e.g. `GBL_RUNNER_BIOS_PROVIDER_CAPACITY` and a
bounded profile-read cap next to `GBL_RUNNER_MAX_ROM_BYTES`. Keep
`GBL_RUNNER_PROFILE_VERSION 16` unchanged (run.h:17).

---

### `runner/main.c` (controller/CLI, modified)

**Analog:** itself.

**Usage string** (main.c:125-133):
```c
static void print_usage(FILE *out)
{
    fputs("usage: gamebloke-run --rom PATH (--cycles DECIMAL | --frames DECIMAL) "
          "[--fixture ID] [--input-script PATH] [--trace-mask INTEGER] "
          ...
          "[--audio-output PATH [--audio-cycles N]]\n",
          out);
}
```
Add `[--profile PATH]` after `[--fixture ID]`.

**Option-parsing branch pattern** (main.c:649-790). A path option is exactly:
```c
bool seen_profile = false;
...
} else if (strcmp(flag, "--profile") == 0) {
    if (seen_profile || index + 1 >= argc) return false;
    value = argv[++index];
    if (value[0] == '\0') return false;
    options->profile_path = value;
    seen_profile = true;
}
```
Mirror `--video-output` (main.c:733-738) / `--input-script` (main.c:752-757):
reject duplicate, missing value, and empty value as a usage error (exit 2).
`memset(options, 0, ...)` at main.c:670 already gives `profile_path == NULL`.

**Help text** (main.c:808-829): add one aligned line, e.g.
`"  --profile PATH         read bios_provider from a profile JSON\n"` before
`--version`.

---

### `runner/run.c` (service/reader, modified)

**Analog:** itself.

**Refusal helper** (run.c:216-231) — reuse unchanged:
```c
static void gbl_runner_set_refusal(gbl_runner_result *result,
                                   const char *code,
                                   const char *postcondition)
{
    result->has_refusal = true;
    if (!gbl_runner_copy_text(result->refusal_code,
                              sizeof result->refusal_code, code)) {
        result->refusal_code[0] = '\0';
    }
    ...
}
```

**Read + refusal pattern** (run.c:426-520) — the model for the bounded profile
read. Key behaviors: `fopen`; distinguish missing (`ENOENT`/`ENOTDIR`) from other
open failures; bounded read loop; `fclose` error treated as a read failure;
oversize and empty each produce a distinct stable code:
```c
input = fopen(options->rom_path, "rb");
if (input == NULL) {
    if (errno == ENOENT || errno == ENOTDIR) {
        result->status = GBL_RUNNER_MISSING;
        gbl_runner_set_reason(result, "rom-file-not-found");
        gbl_runner_set_termination(result, "not-started");
        return GBL_RUNNER_READ_MISSING;
    }
    ...
}
...
if (length == 0u) {
    result->status = GBL_RUNNER_REFUSED;
    gbl_runner_set_reason(result, "rom-empty");
    gbl_runner_set_refusal(result, "rom-empty", "guest-not-executed");
    gbl_runner_set_termination(result, "refused-before-run");
    return GBL_RUNNER_READ_REFUSED;
}
```
Map the profile read the same way but with the locked codes:
`profile-missing` (absent/ENOENT), `profile-unreadable` (open/read/close/oversize
failure), and `bad-bios-provider` (grammar/duplicate-key/extraction failure) — all
`REFUSED` + `guest-not-executed` + `refused-before-run` (45-CONTEXT.md:72-75).

**Execute preflight** (run.c:1098-1187) — the profile read belongs after option
validation and before `gbl_runner_read_rom` (run.c:1229):
```c
memset(result, 0, sizeof *result);
result->status = GBL_RUNNER_HARNESS_FAIL;
...
gbl_runner_set_reason(result, "runner-failed");
gbl_runner_set_termination(result, "not-started");
...
if (!input_timeline_valid) {
    result->status = GBL_RUNNER_REFUSED;
    gbl_runner_set_reason(result, "invalid-input-timeline");
    gbl_runner_set_refusal(result, "invalid-input-timeline", "guest-not-executed");
    gbl_runner_set_termination(result, "refused-before-run");
    return result->status;
}
```
Initialize `result->bios_provider` to `"none"` in this same block so the no-flag
path stays byte-identical.

**Reader requirements** (45-RESEARCH.md:472-479): bounded prefix; top-level depth
only; reject duplicate `bios_provider`; require a JSON string, reject escapes,
NUL, non-UTF-8, trailing garbage; whole-string grammar mirror of
`gbl_bios_provider_valid` (CheckContract.cmake:119-131). No general JSON parser.

---

### `runner/result.c` (service/writer, modified)

**Analog:** itself.

**Claim emission** (result.c:1853-1864):
```c
if (fputs(",\"claim\":{\"machine\":\"agb\",\"boot\":\"direct-start\","
          "\"bios_provider\":\"none\",\"cart\":{\"kind\":\"rom-only\","
          "\"rom_sha256\":",
          output) == EOF) {
    return false;
}
```
Replace only the `bios_provider` literal with a conditional write that uses
`gbl_runner_json_string(output, result->bios_provider[0] ? result->bios_provider
: "none")`. Keep field order and the surrounding literals identical so default
output is byte-identical.

**Escaping helper** (result.c:179-210):
```c
static bool gbl_runner_json_string(FILE *output, const char *value)
{
    static const char hex[] = "0123456789abcdef";
    const unsigned char *cursor = (const unsigned char *)value;

    if (fputc('"', output) == EOF) {
        return false;
    }
    while (*cursor != 0u) {
        ...
```
Never hand-escape the provider.

**Nested fields that stay fixed** (result.c:1705-1706):
```c
if (fputs("{\"model\":\"gamebloke-audio-model-4\","
          "\"profile\":{\"id\":\"agb\",\"version\":16},"
```
Do not make these profile-driven in Phase 45 (45-RESEARCH.md:485-487).

---

### `tests/gates/hle_case.cmake` (test, batch)

**Analog:** `tests/gates/contract_case.cmake` (180 lines) — a single-file authority
with `copy` + one negative case per reason code.

**Prologue** (contract_case.cmake:1-30):
```cmake
# Vocabulary-contract negative-control and positive-control cases.
#
#   cmake -DCASE=<name> -DSRC=<source dir> -DBIN=<build dir> -P tests/gates/contract_case.cmake
#
# Every input is a mutated COPY of contracts/evidence.json under
# BIN/nc/contract_<case>; ...
cmake_minimum_required(VERSION 3.25)

foreach(var CASE SRC BIN)
  if(NOT DEFINED ${var} OR "${${var}}" STREQUAL "")
    message(FATAL_ERROR "contract-case: -D${var}= is required")
  endif()
endforeach()
if(NOT CASE MATCHES "^[a-z_]+$")
  message(FATAL_ERROR "contract-case: bad case name: ${CASE}")
endif()

include("${SRC}/cmake/ExpectFail.cmake")
include("${SRC}/tests/gates/json_mutate.cmake")
```

**Sandbox copy + expect helper** (contract_case.cmake:32-50):
```cmake
function(vocab_copy out variant)
  set(path "${dir}/evidence_${variant}.json")
  file(COPY_FILE "${SRC}/contracts/evidence.json" "${path}")
  set(${out} "${path}" PARENT_SCOPE)
endfunction()

function(expect_code code file)
  set(detail "")
  if(NOT "${ARGV2}" STREQUAL "")
    set(detail ": ${ARGV2}")
  endif()
  gbl_expect_fail(
    COMMAND "${CMAKE_COMMAND}" "-DVOCAB=${file}" -P "${CHECK}"
    REGEX "contract: ${code}${detail}")
endfunction()
```

**Case branches** (contract_case.cmake:52-180): `copy` asserts the clean copy
passes with a regex on the ok line; each negative mutates ONE field with
`gbl_json_mutate_set(file value key...)` or `gbl_json_mutate_remove(file key...)`
and asserts the stable code. For `hle_case.cmake` the cases should be: `copy`,
`bad_schema`, `missing_services`, `empty_name`, `duplicate_name`, `unknown_name`,
`bad_swi`, `bad_encoding`, `bad_identity_basis`, `bad_evidence_ceiling`, `usage`.

---

### `tests/gates/phase45_decision.py` + `test_phase45_decision.py` (test, transform/batch)

**Analog:** `tests/gates/phase44_trace.py` + `tests/gates/test_phase44_trace.py`.

**Hermetic test header** (test_phase44_trace.py:1-23):
```python
"""Hermetic tests for the Phase 44 stop-attribution helper.

No private/ evidence, Docker or host runner is needed. ...
"""
from __future__ import annotations

import argparse
...
import phase44_testutil as testutil
import phase44_trace as trace
```
**Frontmatter parse pattern** (phase44_trace.py:1484-1502):
```python
if not text.endswith("\n"):
    raise bad("the note does not end in a newline")
lines = text[:-1].split("\n")
if not lines or lines[0] != "---" or "---" not in lines[1:]:
    raise bad("front matter is missing or unclosed")
close = lines.index("---", 1)
header: Dict[str, str] = {}
order: List[str] = []
for line in lines[1:close]:
    found = HEADER_RE.match(line)
    ...
if order != list(OPTIONS_HEADER_KEYS):
    raise bad("header keys differ from the fixed ordered set")
```
**Semantic validation pattern** (phase44_trace.py:1539-1587): refuse a note that
settles/recommends a choice (`options-decision-language`), claims BIOS/HLE code
was implemented (`options-bios-claim`), or differs from the recomputed text
(`options-differs`). For Phase 45 the analogous checks are: required
`gate`/`gate_class`/`decision`/`status`/`decided_by`/`decided_at` values, the
required rights phrases, and the SWI encodings in the identity record. This is
optional (45-RESEARCH.md:672) but is the established way to make a planning
record machine-checkable.

---

### `tests/gates/profile_case.cmake` (test, modified)

**Analog:** itself.

**Case prologue and version read** (profile_case.cmake:1-35, 66-70):
```cmake
set(dir "${BIN}/nc/profile_${CASE}")
file(REMOVE_RECURSE "${dir}")
file(MAKE_DIRECTORY "${dir}")
set(CHECK "${SRC}/cmake/CheckProfile.cmake")
file(COPY_FILE "${SRC}/contracts/evidence.json" "${dir}/evidence.json")
file(COPY_FILE "${SRC}/registry/disputes.json" "${dir}/disputes.json")
...
file(READ "${SRC}/profiles/agb.json" base_profile)
string(JSON PROFILE_VERSION GET "${base_profile}" profile_version)
```
Do not reuse `PROFILE_VERSION` for `agb-hle`; read the new file's
`profile_version` separately.

**Grammar negative pattern** (profile_case.cmake:1964-1982) — the exact template
for `bad_hle_service`:
```cmake
elseif(CASE STREQUAL "bad_bios_provider")
  include("${SRC}/cmake/CheckContract.cmake")
  set(i 0)
  foreach(v IN ITEMS
      "hle:" "hle:a,,b" "hle:a," "replacement:x@main" "user-official@abc" "M0" "NONE")
    gbl_bios_provider_valid(provider_valid "${v}")
    if(provider_valid)
      message(FATAL_ERROR "profile-case: malformed BIOS provider accepted: ${v}")
    endif()
    if(i EQUAL 0)
      profile_copy(p bios${i})
      gbl_json_mutate_set("${p}" "\"${v}\"" bios_provider)
      expect_code(bad-bios-provider "${p}")
    endif()
    math(EXPR i "${i}+1")
  endforeach()
```
Add an `agb_hle` positive branch (`gbl_expect_pass` on
`profile: ok (agb v1, ...)`) and a `bad_hle_service` branch with variants:
`hle:` names mismatch, duplicate service, empty service, unknown service,
`hle.services` missing, non-empty services with `bios_provider: "none"`.

**Expect helpers** (profile_case.cmake:242-255): `expect_code` runs the full
validator; `expect_required_code` uses `-DGBL_PROFILE_REQUIRED_FIELDS_ONLY=ON`
(the cheap seam for required-field cases). Use the latter for most
`bad-hle-service` variants.

---

### `tests/gates/runner_case.cmake` (test, modified)

**Analog:** itself.

**CLI invocation helper** (runner_case.cmake:487-520):
```cmake
function(run_json output_variable name cli expected_exit expected_status
    expected_reason)
  execute_process(
    COMMAND "${cli}" ${ARGN}
    RESULT_VARIABLE result
    OUTPUT_VARIABLE output
    ERROR_VARIABLE error)
  if(NOT "${result}" STREQUAL "${expected_exit}")
    message(FATAL_ERROR
      "runner-case: ${name} exit ${result}, expected ${expected_exit}; stderr=${error}")
  endif()
  string(JSON actual_status ERROR_VARIABLE json_error GET "${output}" status)
  ...
  string(REGEX MATCH "^[{][^\n]*[}]\n$" one_json_line "${output}")
  ...
```

**Usage-error helper** (runner_case.cmake:528-545):
```cmake
function(expect_usage name cli)
  execute_process(
    COMMAND "${cli}" ${ARGN}
    RESULT_VARIABLE result
    OUTPUT_VARIABLE output
    ERROR_VARIABLE error)
  if(NOT "${result}" STREQUAL "2" OR NOT "${output}" STREQUAL "" OR
      NOT "${error}" MATCHES "^usage: gamebloke-run")
    message(FATAL_ERROR
      "runner-case: ${name} was not rejected as a usage error; exit=${result}; stdout=${output}; stderr=${error}")
  endif()
endfunction()
```

**Refusal CLI pattern** (runner_case.cmake:752-765):
```cmake
run_json(missing_json missing-rom "${production}" 1 MISSING rom-file-not-found
  --rom "${scratch}/missing.gba" --cycles 0)
run_json(empty_json empty-rom "${production}" 1 REFUSED rom-empty
  --rom "${refusal_dir}/empty.gba" --cycles 0)
```
Add a `--profile` block here: valid forms pass through (`claim.bios_provider`
asserted with `expect_json_field`), missing/unreadable/invalid refuse with the
locked codes, and `--profile ""`/duplicate are usage errors via `expect_usage`.

---

### `tests/runner_test.c` (test, modified)

**Analog:** itself.

**Exact default-claim assertion** (runner_test.c:303-312):
```c
okay = result.status == GBL_RUNNER_GUEST_STOP &&
    strcmp(result.reason, cases[index].reason) == 0 &&
    strcmp(result.termination, cases[index].reason) == 0 &&
    strstr(json, "\"status\":\"GUEST_STOP\"") != NULL &&
    strstr(json, cases[index].reason) != NULL &&
    strstr(json, time) != NULL &&
    strstr(json, "\"machine\":\"agb\",\"boot\":\"direct-start\",\"bios_provider\":\"none\"") != NULL &&
```
and the second at runner_test.c:2361. These must keep passing unchanged; add
new in-process cases in the same style (construct options with `profile_path`,
call `gbl_runner_execute`, read the written JSON, assert the claim field).

---

### `tests/gates.cmake` (test config, modified)

**Analog:** itself.

**Profile/registry registration block** (gates.cmake:241-303):
```cmake
set(GBL_PROFILE_CASE "${CMAKE_SOURCE_DIR}/tests/gates/profile_case.cmake")

gbl_add_test(
  NAME profile.lint
  LABELS gate profile
  COMMAND "${CMAKE_COMMAND}" "-DPROFILE=${CMAKE_SOURCE_DIR}/profiles/agb.json"
    "-DDOC=${CMAKE_SOURCE_DIR}/docs/profile-agb.md"
    "-DREGISTRY=${CMAKE_SOURCE_DIR}/registry/disputes.json"
    "-DVOCAB=${CMAKE_SOURCE_DIR}/contracts/evidence.json"
    -P "${CMAKE_SOURCE_DIR}/cmake/CheckProfile.cmake")

foreach(case IN ITEMS
    audio_mix audio_policy bad_bios_provider ...)
  gbl_add_test(
    NAME profile.nc.${case}
    LABELS control profile
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_PROFILE_CASE}")
endforeach()

foreach(case IN ITEMS bus_policy_copy coordinated_change copy)
  gbl_add_test(
    NAME profile.pos.${case}
    LABELS positive profile
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_PROFILE_CASE}")
endforeach()
```
Add: `profile.lint.agb-hle` (gate, profile), `profile.nc.bad_hle_service`
(control, profile), `profile.pos.agb_hle` (positive, profile), `hle.lint`
(gate, hle), `hle.nc.<case>` (control, hle), `hle.pos.copy` (positive, hle).
The `profile.nc.*` list is alphabetized; insert `bad_hle_service` between
`bad_cart` and `bad_machine` to match the existing style.

---

### `tests/core.cmake` (test config, modified)

**Analog:** itself.

**Runner registration** (core.cmake:27-37):
```cmake
gbl_add_test(
  NAME runner.unit
  LABELS runner unit
  COMMAND $<TARGET_FILE:runner_test>)
gbl_add_test(
  NAME runner.result_contract
  LABELS runner integration gate
  COMMAND "${CMAKE_COMMAND}"
    "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
    -DVALIDATE_PRODUCER=ON
    -P "${CMAKE_SOURCE_DIR}/tests/gates/runner_case.cmake")
```
Add `runner.profile` (integration, gate, runner) using the `-DCASE=profile_cli`
form, following `runner.audio.cli` (core.cmake:56-63) and `runner.relocation`
(core.cmake:64-70). Keep `runner.unit`/`runner.result_contract` names unchanged.

---

### `tests/ci_gates.cmake` (test config, modified)

**Analog:** itself, lines 196-202.
```cmake
# Phase 44 trace record and options unit tests: hermetic, no private evidence, no Docker, no speed check.
gbl_add_test(
  NAME gates.phase44.trace.unit
  LABELS gate unit
  COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase44_trace
  WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
set_tests_properties(gates.phase44.trace.unit PROPERTIES TIMEOUT 60)
```
Add `gates.phase45.decision.unit` in the same block, guarded by the same
`if(GBL_LANE STREQUAL "ci")` context as the surrounding tests.

---

### `tests/inventory/{ci,hygiene,asan}.txt` (config, modified)

**Analog:** existing lines.

`tests/inventory/ci.txt:1152-1186` and `hygiene.txt:112-141` list every
`profile.*` test as `<name> <comma-separated-labels>`:
```text
profile.lint gate,profile
profile.nc.bad_bios_provider control,profile
profile.nc.bad_boot control,profile
```
`tests/inventory/ci.txt:1237-1257` and `asan.txt:990-992` list runner tests:
```text
runner.result_contract gate,integration,runner
runner.unit runner,unit
```
Every `gbl_add_test` name must appear in the inventory for the lane(s) that
register it, or configure fails with `inventory: configure-mismatch`
(45-RESEARCH.md:576-580). Add the new `hle.*`, `profile.*agb-hle*`,
`profile.nc.bad_hle_service`, `runner.profile*`, and
`gates.phase45.decision.unit` lines to the correct files.

---

## Shared Patterns

### Finding family + stable detail strings
**Source:** `cmake/GblJson.cmake:48-68`, `cmake/CheckRegistry.cmake:17-33`
**Apply to:** `CheckHleServices.cmake`, `CheckProfile.cmake`, all gate assertions
```cmake
function(gbl_finding family code detail)
  message("${family}: ${code}: ${detail}")
  get_property(n GLOBAL PROPERTY GBL_FINDINGS)
  ...
endfunction()
```
Print `hle: <code>: <detail>` and `profile: bad-hle-service: <detail>`; every
detail string in 45-RESEARCH.md:412-418 is a candidate stable assertion target.

### Strict JSON loading
**Source:** `cmake/GblJson.cmake:13-38, 157-229`
**Apply to:** every new/changed validator
Use `gbl_json_load` for whole-file parse; never `foreach` over JSON text; check
TYPE before GET; guard index loops with `LENGTH GREATER 0`. The loader already
rejects duplicate keys, comments, and trailing commas — do not re-implement.

### Negative control wrapper
**Source:** `cmake/ExpectFail.cmake:1-20`
**Apply to:** every new gate case
`gbl_expect_fail(COMMAND <cmd>... REGEX <re>)` requires non-zero exit AND the
reason code in combined output; `gbl_expect_pass` requires exit 0 AND the regex.
A control that passes, dies for the wrong reason, or leaks output fails.

### Mutation helpers
**Source:** `tests/gates/json_mutate.cmake:33-51`
**Apply to:** `hle_case.cmake`, `profile_case.cmake`
`gbl_json_mutate_set(file value key...)`, `gbl_json_mutate_remove(file key...)`,
`gbl_text_mutate(file find replace)` — all fail with `mutate: no-match` on a stale
anchor.

### Test registration + inventory
**Source:** `tests/gates.cmake:247-303`, `tests/core.cmake:27-37`,
`tests/ci_gates.cmake:196-202`, `tests/inventory/*.txt`
**Apply to:** every new test
`gbl_add_test(NAME ... LABELS ... COMMAND ...)` records the test; the lane
inventory must list the same name/labels.

### Refusal shape
**Source:** `runner/run.c:216-231`, `runner/run.c:495-519`, `runner/run.c:1249-1251`
**Apply to:** all `--profile` failures
`result->status = GBL_RUNNER_REFUSED; gbl_runner_set_reason(...);
gbl_runner_set_refusal(<code>, "guest-not-executed");
gbl_runner_set_termination("refused-before-run");` and emit a grammar-valid
`claim.bios_provider` (`"none"`) on refusal.

---

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| — | — | — | Every target file has a close tracked analog. The one genuinely new shape is the bounded C `bios_provider` extractor inside `runner/run.c`; there is no existing JSON reader in C, so follow 45-RESEARCH.md:472-479 and mirror the grammar in `cmake/CheckContract.cmake:119-131`. |

---

## Metadata

**Analog search scope:** `contracts/`, `profiles/`, `docs/`, `cmake/`, `runner/`,
`tests/gates/`, `tests/`, `tests/inventory/`, `.planning/workstreams/*/phases/`
**Files scanned:** 24 tracked files (all verified with `git ls-files`)
**Pattern extraction date:** 2026-12-08
**Note:** No analog path in this document is a gitignored install/runtime mirror.
