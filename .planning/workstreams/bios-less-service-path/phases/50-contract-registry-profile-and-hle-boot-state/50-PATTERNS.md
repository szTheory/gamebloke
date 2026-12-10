# Phase 50: Contract, Registry, Profile, and HLE Boot State - Pattern Map

**Mapped:** 2026-12-09
**Files analyzed:** 23 (modified in place; no new files except possibly a new test selector)
**Analogs found:** 23 / 23 (this is a modification phase — every file's closest analog is its own current seam plus a named sibling pattern)

> This phase changes an existing closed contract, not a new feature. "Analog" therefore means
> *the current file/seam to preserve and extend*, plus the sibling pattern that proves the
> convention. Every path below is git-tracked (verified with `git ls-files --`).

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `contracts/hle-services.json` | config (data contract) | transform (authored JSON) | its own `/1` entry shape | exact |
| `cmake/CheckHleServices.cmake` | validator / build gate | transform (validate) | its own pin table + finding helpers | exact |
| `cmake/CheckProfile.cmake` | validator / build gate | transform (validate) | `gbl__profile_hle_closure`, `gbl__profile_doc_hle_sync` | exact |
| `profiles/agb-hle.json` | config (profile) | transform (declarative) | own head + `ppu_policy` project-selected block | exact |
| `docs/profile-agb-hle.md` | docs | transform (narrative sync) | own version lines + pinned HLE sentence | exact |
| `include/gamebloke/gamebloke.h` | config (public header) | request-response (API constants) | mask constants + register-bank struct | exact |
| `src/hle_services.h` | model (X-macro table) | transform (name→bit) | its own `GBL_HLE_SERVICE_TABLE` | exact |
| `src/cpu.c` | core / dispatcher | event-driven (decode-time dispatch) | `gbl_cpu_dispatch_swi` + `gbl_cpu_hle_service_mask` | exact |
| `src/machine.c` | core / state | request-response (setter + reset) | `gbl_machine_set_hle_services` + `gbl_machine_clear_mutable_state` | exact |
| `runner/run.c` | runner host layer | transform (provider→mask) | `gbl_runner_hle_mask_from_provider` + bounded profile scanner | exact |
| `runner/run.h` | header (API decl) | request-response | declaration at lines 269-273 | exact |
| `runner/result.c` | runner result | transform (reason token) | stop-reason mapping actually lives in `runner/run.c:1873-1909` | role-match (likely no change) |
| `tests/gates/test_hle_parity.py` | test (Python unittest) | transform (parse+compare) | its own `parse_table`/`check_parity` | exact |
| `tests/gates/hle_case.cmake` | test (negative control) | transform (mutate+expect) | its own `expect_code` cases | exact |
| `tests/gates/profile_case.cmake` | test (profile gate) | transform (mutate+expect) | `agb_hle` positive + `bad_hle_service` negatives | exact |
| `tests/gates/hle_runner.cmake` | test (integration) | request-response (CLI JSON) | its own `run_json`/`expect_json_field` | exact |
| `tests/gates/runner_relocation.cmake` | test (integration) | request-response | provider claim at line 472 | exact |
| `tests/runner_test.c` | test (C unit) | request-response | `gbl_test_hle_mask_mapping` + dispatch case table | exact |
| `tests/gates/runner_case.cmake` | test (runner boundary) | request-response | profile-provider positive block at 575-599 | exact |
| `tests/cpu_test.c` | test (C unit selector) | request-response | `hle` group + `CPU_TEST_GROUP` table | exact |
| `tests/gates/test_hle_evidence.py` | test (Python evidence gate) | transform (reconcile) | its own constants + reverse rule | exact |
| `tests/inventory/ci.txt` / `hygiene.txt` | config (inventory) | transform (sorted manifest) | existing HLE rows | exact |
| `tests/gates.cmake` / `tests/core.cmake` | build registration | transform (register tests) | `GBL_HLE_CASE` loop + selector list | exact |

---

## Pattern Assignments

### `contracts/hle-services.json` (config, transform)

**Analog:** its own current entry shape (`contracts/hle-services.json:1-26`).

**Schema + entry pattern** (lines 1-26):
```json
{
  "schema": "gamebloke.hle-services/1",
  "services": [
    {
      "name": "cpuset",
      "swi": 11,
      "encodings": { "thumb": "DF0B", "arm": "EF0B0000" },
      "identity_basis": "secondary-source-qualified",
      "identity_sources": ["GBATEK BIOS Functions", "GBA BIOS Reference, SWI 0x0B CpuSet"],
      "parameters": { "r0": "...", "r1": "...", "r2": "..." },
      "guard": "...",
      "return": "...",
      "evidence_ceiling": "secondary-source-qualified identity; specification-based semantics; no Nintendo BIOS equivalence"
    }
  ]
}
```
**What to change:** bump `schema` to `gamebloke.hle-services/2`; add `"kind": "swi"` to cpuset; append `cpufastset`, `halt`, `intrwait`, `vblankintrwait` (`kind: "swi"`, SWI 12/2/4/5) and `irq` (`kind: "irq"`, **no `swi` key**). Keep the identity/evidence-ceiling vocabulary verbatim — `CheckHleServices.cmake` pins those exact strings.

---

### `cmake/CheckHleServices.cmake` (validator, transform)

**Analog:** its own structure (`cmake/CheckHleServices.cmake:42-221`).

**Pin declarations** (lines 42-49) — replace the single-name pin with a per-service table:
```cmake
set(GBL_PIN_HLE_SERVICES cpuset)
set(GBL_PIN_HLE_IDENTITY_SOURCES
  "GBATEK BIOS Functions"
  "GBA BIOS Reference, SWI 0x0B CpuSet")
```

**Schema check** (lines 133-136):
```cmake
gbl_json_string(schema "${doc}" schema)
if(NOT "${schema}" STREQUAL "gamebloke.hle-services/1")
  gbl_finding(hle bad-schema "${file}")
endif()
```

**Per-entry validation pattern** (lines 145-204): read `name` (regex `^[A-Za-z0-9_]+$`), reject duplicates, read `swi` and pin it, read `encodings.thumb/arm` and pin them, check `identity_basis`, then `gbl__hle_identity_sources` and `gbl__hle_evidence_ceiling`. The key structural change: **look up the pinned row by name** and validate `kind`, SWI, encodings, and identity sources per row instead of the hardcoded `swi == 11` / `DF0B` / `EF0B0000`.

**Closed-set check** (lines 207-216):
```cmake
foreach(pinned IN LISTS GBL_PIN_HLE_SERVICES)
  if(NOT "${pinned}" IN_LIST names)
    gbl_finding(hle missing-field "services: ${pinned} missing")
  endif()
endforeach()
foreach(name IN LISTS names)
  if(NOT "${name}" IN_LIST GBL_PIN_HLE_SERVICES)
    gbl_finding(hle unknown-name "services: ${name}")
  endif()
endforeach()
```

**Script-mode entry** (lines 224-230) — the `ok (N entries)` string is asserted by tests:
```cmake
gbl_hle_services_read(S "${SERVICES}")
gbl_findings_finish(hle "ok (${S_COUNT} entries)")
```
Add stable reasons (`bad-kind`, `irq-with-swi`, `swi-missing-swi`) following the existing `gbl_finding(hle <code> "<path>")` convention.

---

### `cmake/CheckProfile.cmake` (validator, transform)

**Analog:** `gbl__profile_hle_closure` and `gbl__profile_doc_hle_sync`.

**Closure pattern** (lines 3458-3529) — already reports `bad-hle-service` for missing/empty/duplicate/unknown/mismatch and compares provider names to `hle.services` as a set:
```cmake
function(gbl__profile_hle_closure doc bios registry_names)
  set(provider_names "")
  if("${bios}" MATCHES "^hle:(.*)$")
    set(provider_names "${CMAKE_MATCH_1}")
    string(REPLACE "," ";" provider_names "${provider_names}")
  endif()
  ...
  gbl__profile_hle_same_set(same "${provider_names}" "${services}")
  if(NOT same)
    gbl_finding(profile bad-hle-service
      "bios_provider names [${provider_display}] do not match services [${services_display}]")
  endif()
endfunction()
```
**Doc-sync pattern** (lines 3238-3264) — pins the narrative sentence to the profile's array order:
```cmake
string(REPLACE ";" "`, `" display "${names}")
set(pinned "`hle.services` list names `${display}`")
```
**What to add:** a `bios_boot_state` validator that pins the five constants and classification/equivalence labels, plus a doc-sync helper for the boot-state table. Reuse `gbl_json_*` accessors and `gbl_finding(profile ...)`; keep the existing `-DHLE` include gate (lines 3638-3646) unchanged.

---

### `profiles/agb-hle.json` (config, transform)

**Analog:** own head (`profiles/agb-hle.json:1-11`) + `ppu_policy` project-selected block (`:72-75`).

**Head** (lines 1-11):
```json
{
  "schema": "gamebloke.profile/1",
  "profile_version": 1,
  "contract_version": 16,
  "id": "agb",
  "machine": "agb",
  "boot": "direct-start",
  "bios_provider": "hle:cpuset",
  "hle": { "services": ["cpuset"] },
```

**Project-selected labeling pattern** (lines 72-75) — copy this vocabulary for `bios_boot_state`:
```json
"ppu_policy": {
  "policy_classification": "project-selected",
  "hardware_qualification": "UNKNOWN",
```

**What to change:** `profile_version: 2`; `bios_provider: "hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq"`; `hle.services` in the same order; add `bios_boot_state` with `classification: "project-selected"`, `hardware_qualification: "UNKNOWN"`, `equivalence: "not-nintendo-bios-equivalent"`, the three SP values, the two zero words, and the apply/reapply labels. **Do not touch `contract_version` (stays 16)** and do not touch `profiles/agb.json`.

---

### `docs/profile-agb-hle.md` (docs, transform)

**Analog:** own version lines and pinned HLE sentence.

**Version lines** (lines 18-19) — must move to `profile_version: 2`, `contract_version: 16`:
```markdown
profile_version: 1
contract_version: 16
```

**Pinned HLE sentence** (lines 63-66) — the doc-sync helper matches this exactly:
```markdown
For profile validation, every name inside an `hle:` list is checked against the
closed registry in `contracts/hle-services.json`; this profile's `hle.services`
list names `cpuset`, whose SWI identity and evidence ceiling live in that
registry.
```
**What to change:** update the sentence to name all six services in profile array order; add a `## BIOS boot state` section with a pipe table for the five constants; label it project-selected, not BIOS equivalence.

---

### `include/gamebloke/gamebloke.h` (public header, request-response)

**Analog:** mask constants + register-bank struct.

**Mask constants** (lines 620-624):
```c
/* HLE activation mask. One bit per registered service; bit 0 is `cpuset`. */
#define GBL_HLE_SERVICE_CPUSET UINT32_C(1u << 0)
#define GBL_HLE_SERVICE_MASK_ALL GBL_HLE_SERVICE_CPUSET
```
**What to add:** `CPUFASTSET` bit 1, `HALT` bit 2, `INTRWAIT` bit 3, `VBLANKINTRWAIT` bit 4, `IRQ` bit 5; extend `MASK_ALL` with all six; add `GBL_HLE_BOOT_SP_IRQ/SVC/USR`, `GBL_HLE_BOOT_FLAG_WORD_ADDRESS`, `GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS`.

**Register-bank layout** (lines 708-727) — boot state writes these exact fields:
```c
typedef struct gbl_cpu_state {
    uint32_t r0_7[8];
    uint32_t usr_r8_14[7];
    ...
    uint32_t irq_r13_14[2];
    uint32_t svc_r13_14[2];
    ...
    uint64_t retired_instructions;
```
SP_usr is `usr_r8_14[5]` (r13 = index 5), SP_irq is `irq_r13_14[0]`, SP_svc is `svc_r13_14[0]`.

**Machine struct / IWRAM** (lines 848-889): `uint32_t hle_service_mask;` at line 852; `uint8_t iwram[GBL_IWRAM_SIZE];` at line 883. The boot state writes `iwram[0x7FF8]`/`[0x7FFC]` words.

**API declaration pattern** (lines 1016-1028):
```c
gbl_time_status gbl_machine_set_hle_services(
    gbl_machine *machine, uint32_t service_mask);
```
Add `gbl_time_status gbl_machine_apply_hle_boot_state(gbl_machine *machine);` beside it, with the same "internal seam / refuses without mutation" comment style. `gbl_machine_peek` is declared at lines 1087-1088 for test observation.

---

### `src/hle_services.h` (model, transform)

**Analog:** its own X-macro table (`src/hle_services.h:6-15`):
```c
/* Closed hand-maintained HLE service registry. ... Each entry is X(name, swi, mask_bit). */
#define GBL_HLE_SERVICE_TABLE(X) \
    X(cpuset, 11u, GBL_HLE_SERVICE_CPUSET)
```
**What to change:** extend to six rows; add a `kind` and a `planner`/identity tag to the row signature so `src/cpu.c` can dispatch per service and the parity gate can pin it. Keep it hand-maintained (no codegen).

---

### `src/cpu.c` (core dispatcher, event-driven)

**Analog:** `gbl_cpu_hle_service_mask` (2522-2536), `gbl_cpu_hle_plan_cpuset` (2542-2622), `gbl_cpu_dispatch_swi` (2627-2654).

**Closed-registry lookup** (lines 2525-2536):
```c
static uint32_t gbl_cpu_hle_service_mask(uint32_t service)
{
    uint32_t mask = 0u;
#define GBL_HLE_SERVICE_LOOKUP(name, swi, service_mask) \
    if (service == (uint32_t)(swi)) {                   \
        mask = (uint32_t)(service_mask);                \
    }
    GBL_HLE_SERVICE_TABLE(GBL_HLE_SERVICE_LOOKUP)
#undef GBL_HLE_SERVICE_LOOKUP
    return mask;
}
```

**Dispatch — the CP-1 leak to fix** (lines 2627-2654): after a nonzero mask match it unconditionally calls the CpuSet planner:
```c
    if (service_mask != 0u &&
        (machine->hle_service_mask & service_mask) != 0u) {
        unit->kind = GBL_CPU_UNIT_HLE_SWI;
        if (!gbl_cpu_hle_plan_cpuset(machine, unit)) {
            unit->kind = GBL_CPU_UNIT_UNSUPPORTED;
            return true;
        }
        ...
    }
    unit->kind = GBL_CPU_UNIT_HLE_STOP;
    unit->hle_stop_reason = GBL_CPU_STOP_UNSUPPORTED_HLE_SWI;
```
**What to change:** switch on the table's per-service tag; `cpuset` keeps `gbl_cpu_hle_plan_cpuset`; registered-but-unimplemented services become `GBL_CPU_UNIT_HLE_STOP` with a new named reason (e.g. `GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED`). Mask 0 keeps the `gbl_cpu_schedule_exception(unit, GBL_EXCEPTION_SWI)` path byte-identical.

**Executor assumption** (lines 5004-5025): `gbl_cpu_hle_swi_execute` reads `plan->count`, `plan->unit_width`, `plan->fill`. It is only reached for `GBL_CPU_UNIT_HLE_SWI`, so the named-stop path must set `kind = HLE_STOP` before the run loop.

**Constant style** (lines 35-51): `#define GBL_HLE_DISPATCH_CYCLES ...`, `#define GBL_HLE_CPUSET_R3_RESULT UINT32_C(0x170)`. Follow this for any new service constants.

---

### `src/machine.c` (core state, request-response)

**Analog:** `gbl_machine_set_hle_services` (5957-5966) and `gbl_machine_clear_mutable_state` (5772-5790).

**Setter guard pattern** (lines 5957-5966):
```c
gbl_time_status gbl_machine_set_hle_services(
    gbl_machine *machine, uint32_t service_mask)
{
    if (machine == NULL || !machine->initialized ||
        (service_mask & ~GBL_HLE_SERVICE_MASK_ALL) != 0u) {
        return GBL_TIME_STATUS_INVALID_ARGUMENT;
    }
    machine->hle_service_mask = service_mask;
    return GBL_TIME_STATUS_OK;
}
```
**Reset clears mask** (lines 5772-5779):
```c
static void gbl_machine_clear_mutable_state(gbl_machine *machine)
{
    machine->master_cycles = 0u;
    ...
    machine->hle_service_mask = 0u;
```
**Reset entry point** (lines 5908-5914):
```c
void gbl_machine_reset(gbl_machine *machine)
{
    if (machine == NULL || !machine->initialized) { return; }
    gbl_machine_clear_mutable_state(machine);
}
```
**What to add:** `gbl_machine_apply_hle_boot_state` modeled on the setter — validate `machine`, `initialized`, and a fresh reset (`retired_instructions == 0 && master_cycles == 0`), then write the SP banks and zero the two IWRAM words. Do **not** auto-apply inside the setter; do **not** change reset semantics (reset stays clearing).

---

### `runner/run.c` (runner, transform)

**Analog:** `gbl_runner_hle_mask_from_provider` (473-485) and the bounded scanner/grammar mirror (`gbl_runner_bios_provider_valid`, 390-470).

**Current exact compare — replace this** (lines 473-485):
```c
uint32_t gbl_runner_hle_mask_from_provider(const char *provider)
{
    if (provider != NULL && strcmp(provider, "hle:cpuset") == 0) {
        return GBL_HLE_SERVICE_CPUSET;
    }
    return 0u;
}
```
**Bounded grammar mirror to copy from** (lines 390-470): `gbl_runner_bios_provider_valid` already bounds length, splits the `hle:` comma list, and enforces `[A-Za-z0-9_]+`. Reuse that tokenization for the provider-list parser, but return a **status + mask** so unknown/malformed tokens refuse instead of mapping to 0.

**Install site** (lines 2336-2353):
```c
    if (gbl_machine_set_hle_services(
            machine, gbl_runner_hle_mask_from_provider(
                         result->bios_provider)) != GBL_TIME_STATUS_OK) {
        result->status = GBL_RUNNER_HARNESS_FAIL;
        gbl_runner_set_reason(result, "hle-service-mask-refused");
        gbl_runner_set_termination(result, "not-started");
        ...
    }
```
**What to change:** return `{status, mask_out}`; on non-OK map to `GBL_RUNNER_REFUSED`, `refusal_postcondition = "guest-not-executed"`, `termination = "refused-before-run"` (same shape as the profile-refusal path at 5615-5619). Keep `none`, `project-stub`, `replacement:*`, `user-official@*`, empty, and NULL at mask 0 with **no** refusal. Call `gbl_machine_apply_hle_boot_state(machine)` only when the installed mask is nonzero, immediately after the setter.

**Stop-reason token mapping** (lines 1873-1909): the `switch (machine->cpu.stop_reason)` block is where a new `GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED` token must be named (e.g. `hle-service-not-implemented`). This lives in `run.c`, not `result.c`.

---

### `runner/run.h` (header, request-response)

**Analog:** the declaration at lines 269-273:
```c
/* Internal host-test seam for the profile-to-HLE-mask mapping. Returns the
 * service mask for an exact `hle:cpuset` provider token and zero for every
 * other provider ... This is not a stable embedding ABI. */
uint32_t gbl_runner_hle_mask_from_provider(const char *provider);
```
**What to change:** replace with the status-returning signature and document the refusal statuses; keep the "internal host-test seam, not a stable ABI" wording.

---

### `runner/result.c` (runner result, transform)

**Analog:** stop-reason strings are mapped in `runner/run.c:1873-1909`, not here. Inspect `runner/result.c` before editing; the likely outcome is **no change**. If a refusal token is added, follow the existing `gbl_runner_set_reason` string convention.

---

### `tests/gates/test_hle_parity.py` (test, transform)

**Analog:** its own parsers and test class (`tests/gates/test_hle_parity.py`).

**Parsers** (lines 25-40) — `TABLE_RE`, `ROW_RE`, `MASK_DEF_RE` currently assume `X(name, swi, mask)`:
```python
ROW_RE = re.compile(
    r"X\(\s*([A-Za-z0-9_]+)\s*,\s*([^,()]+?)\s*,\s*([^,()]+?)\s*\)")
MASK_DEF_RE = re.compile(
    r"#define\s+GBL_HLE_SERVICE_CPUSET\s+"
    r"UINT32_C\(\s*1[uU]?\s*<<\s*(\d+)[uU]?\s*\)")
```
**Parity check** (lines 91-174): builds `expected`/`actual` name→SWI maps, then pins the cpuset row and bit 0. **What to change:** extend `ROW_RE` for the new row signature (kind/planner tag), parse `kind` from the contract, pin each service's mask bit, and add contract↔profile↔boot-state parity. Negative tests (lines 183-253) are the template for new mutation controls.

**Test class pattern** (lines 177-253): `test_real_table_matches_contract` asserts `check_parity(...) == []`; each negative edits in-memory text via `edit`/`drop_line` and asserts a finding substring.

---

### `tests/gates/hle_case.cmake` (test, transform)

**Analog:** its own `expect_code` + per-case `elseif` blocks (`tests/gates/hle_case.cmake`).

**Case helper** (lines 39-49):
```cmake
function(expect_code code file)
  ...
  gbl_expect_fail(
    COMMAND "${CMAKE_COMMAND}" "-DSERVICES=${file}" -P "${CHECK}"
    REGEX "hle: ${code}${detail}")
endfunction()
```
**`copy` positive** (lines 51-55) asserts `hle: ok \(1 entries\)` — must become `6 entries`.

**`bad_schema` control** (lines 73-76) currently mutates to `/2`; after the bump that becomes **valid**, so change it to mutate to `/1` (or `/3`):
```cmake
elseif(CASE STREQUAL "bad_schema")
  services_copy(f schema)
  gbl_json_mutate_set("${f}" "\"gamebloke.hle-services/2\"" schema)
  expect_code(bad-schema "${f}")
```
**What to add:** `bad_kind`, `irq_with_swi`, `swi_missing_swi` cases following the same mutate-copy pattern; register them in `tests/gates.cmake:253-260`.

---

### `tests/gates/profile_case.cmake` (test, transform)

**Analog:** `agb_hle` positive (2292-2315) and `bad_hle_service` negatives (2317+).

**Positive pattern** (lines 2292-2297):
```cmake
elseif(CASE STREQUAL "agb_hle")
  profile_copy_hle(p agb_hle)
  doc_copy_hle(d agb_hle)
  check_command(cmd "${p}" "${d}")
  gbl_expect_pass(COMMAND ${cmd} REGEX "profile: ok \\(agb v1,")
```
**What to change:** the positive regex becomes `profile: ok \\(agb v2,`; update the `hle:cpuset` provider mutations to the full list; add boot-state value/doc mutation controls (`expect_required_code`/`expect_detail`) following `bad_hle_service` at 2317-2324.

---

### `tests/gates/hle_runner.cmake` (test, integration)

**Analog:** its own `run_json`/`expect_json_field` (`tests/gates/hle_runner.cmake`).

**Provider claim** (line 80):
```cmake
expect_json_field("${HLE_JSON}" "hle:cpuset" claim bios_provider)
```
**What to change:** expect the full provider string; add parser controls (unknown token → `REFUSED`/`refused-before-run`; duplicate tokens idempotent) using the existing `run_json` signature (lines 36-71).

---

### `tests/gates/runner_relocation.cmake` (test, integration)

**Analog:** provider claim at line 472:
```cmake
if(NOT status STREQUAL "GUEST_STOP" OR
    NOT reason STREQUAL "unregistered-content" OR
    NOT provider STREQUAL "hle:cpuset" OR
```
**What to change:** update the expected provider to the full v2 list (or the token the fixture actually uses).

---

### `tests/runner_test.c` (test, C unit)

**Analog:** `gbl_test_hle_mask_mapping` (5622-5634) and the dispatch case table (256-261).

**Mask mapping test** (lines 5622-5634):
```c
static bool gbl_test_hle_mask_mapping(void)
{
    return gbl_runner_hle_mask_from_provider("hle:cpuset") ==
               GBL_HLE_SERVICE_CPUSET &&
           gbl_runner_hle_mask_from_provider("none") == 0u &&
           ...
           gbl_runner_hle_mask_from_provider("hle:unknown") == 0u &&
           gbl_runner_hle_mask_from_provider("hle:cpuset,cpuset") == 0u &&
           gbl_runner_hle_mask_from_provider(NULL) == 0u;
}
```
**Dispatch cases** (lines 256-261) pin `hle:cpuset` → `unsupported-hle-swi` and `hle:unknown` → `no-bios-swi`. **What to change:** move to the status-returning API; update `hle:unknown` to refuse (Pitfall 9), keep duplicates idempotent (Pitfall 8), add the full-list and boundary cases. The profile claim assertion at line 5714 also needs the new provider.

---

### `tests/gates/runner_case.cmake` (test, runner boundary)

**Analog:** profile-provider positive block at lines 575-599.

**Boundary pattern** (lines 575-590):
```cmake
# The grammar's 255-byte bound is the runner's stored-provider bound ...
string(REPEAT "a" 251 boundary_name)
set(boundary_provider "hle:${boundary_name}")
...
foreach(pair IN ITEMS
    "none;valid-none.json"
    "project-stub;valid-project-stub.json"
    "hle:cpuset;valid-hle.json"
    ...
```
**What to change:** the 255-byte boundary `hle:<unknown>` must now be a **run refusal** (not a mask-0 pass); update the expected claim for `hle:cpuset` to the full list or a single-token subset the fixture declares.

---

### `tests/cpu_test.c` (test, C unit selector)

**Analog:** the `hle` group registration (19206) and group table (18747-18759).

**Group registration** (line 19206):
```c
CPU_TEST_GROUP("hle", 86u, hle_functions),
```
**Group macro** (lines 18756-18759):
```c
#define CPU_TEST_ARRAY_COUNT(functions) \
    (sizeof(functions) / sizeof((functions)[0]))
#define CPU_TEST_GROUP(selector_name, assertions, function_list) \
    { selector_name, assertions, CPU_TEST_ARRAY_COUNT(function_list), function_list }
```
**What to add:** a `boot_state` selector group (or extend `hle`) with tests for apply, the fresh-machine guard, reset clearing, re-apply, and mailbox bytes unchanged. The existing mask-setter tests at 17822-17839 and the CpuSet tests at 18411+ are the template. Register the selector in `tests/core.cmake:434-440` and add its CI row.

---

### `tests/gates/test_hle_evidence.py` (test, transform)

**Analog:** its own constants and reverse rule.

**Pinned constants** (lines 30-40):
```python
SCHEMA = "gamebloke.hle-evidence/1"
AGB_SHA256 = ("13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d")
AGB_VERSION = 16
AGB_HLE_VERSION = 1
AGB_HLE_CONTRACT_VERSION = 16
AGB_HLE_PROVIDER = "hle:cpuset"
```
**What to change:** `AGB_HLE_VERSION = 2`, `AGB_HLE_PROVIDER` = full list; update `contracts/hle-evidence.json` `agb_hle_profile` to match. Keep `AGB_SHA256`/`AGB_VERSION` unchanged. If a new non-control HLE test id is added, it must appear in the manifest (reverse rule, lines 99-103).

---

### `tests/inventory/ci.txt` / `hygiene.txt` (config, inventory)

**Analog:** existing sorted HLE rows (`tests/inventory/ci.txt:125-126,972-1006,1176`).

Rows are `<id> <comma,labels>` in **sorted order**. Add any new test id (e.g. `cpu.boot_state`) in sorted position to **both** files; the `InventoryCompare` gate fails on drift.

---

### `tests/gates.cmake` / `tests/core.cmake` (build registration, transform)

**Analog:** `GBL_HLE_CASE` loop (`tests/gates.cmake:245-265`) and selector list (`tests/core.cmake:434-440`).

**Control loop** (lines 253-260):
```cmake
foreach(case IN ITEMS
    bad_schema missing_services empty_name duplicate_name unknown_name bad_swi
    bad_encoding bad_identity_basis bad_identity_sources bad_evidence_ceiling usage)
  gbl_add_test(
    NAME hle.nc.${case}
    LABELS control hle
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_HLE_CASE}")
endforeach()
```
**What to change:** add the new control case names here; add any new selector to the `foreach(selector IN ITEMS ...)` list in `core.cmake`.

---

## Shared Patterns

### Stable refusal codes (`gbl_finding` / `gbl_expect_fail`)
**Source:** `cmake/CheckHleServices.cmake:14-30` (reason-code table) and `tests/gates/hle_case.cmake:39-49`.
**Apply to:** every new registry/profile validator branch and every negative control.
```cmake
gbl_finding(hle bad-schema "${file}")
...
gbl_expect_fail(COMMAND ... REGEX "hle: ${code}${detail}")
```
Every new reason gets a doc-comment row at the top of the validator and a matching negative-control case.

### Mask gating (mask 0 stays byte-identical)
**Source:** `src/cpu.c:2633-2634` (`if (machine->hle_service_mask == 0u) return gbl_cpu_schedule_exception(...)`).
**Apply to:** every new dispatch branch and the runner parser. The `agb` v16 profile and no-profile runs must produce identical status/reason/cycles/instructions/trace.

### Project-selected labeling (never BIOS equivalence)
**Source:** `profiles/agb-hle.json:72-75` and `docs/profile-agb-hle.md:49-54`.
**Apply to:** `bios_boot_state` in the profile and doc; the registry `irq` entry's `evidence_ceiling`.
```json
"policy_classification": "project-selected",
"hardware_qualification": "UNKNOWN",
```
Use "project-selected BIOS-boot emulation", never "BIOS equivalent".

### Pin-drift wave (update all six pins together)
**Source:** RESEARCH Pitfall 5 / `contracts/hle-evidence.json:13-18`, `tests/gates/test_hle_evidence.py:30-35`, `tests/gates/hle_runner.cmake:80`, `tests/gates/runner_relocation.cmake:472`, `tests/runner_test.c:5714`, `tests/gates/profile_case.cmake:2297`.
**Apply to:** the `agb-hle` identity change. A partial update fails a different gate.

### Negative-control mutation idiom
**Source:** `tests/gates/hle_case.cmake:32-37` (`services_copy`) and `tests/gates/profile_case.cmake:2299-2308` (`gbl_text_mutate`).
**Apply to:** all new controls. Mutate a sandbox copy under `BIN/`, never the tracked file; assert non-zero exit plus the stable reason.

---

## No Analog Found

| File / seam | Role | Data Flow | Reason |
|-------------|------|-----------|--------|
| `gbl_machine_apply_hle_boot_state` (new API in `src/machine.c`) | core API | request-response | No existing boot-state apply seam; model it on `gbl_machine_set_hle_services` (setter guard) + `gbl_machine_clear_mutable_state` (fresh-reset detection). Design is in RESEARCH Pattern 3. |
| `bios_boot_state` JSON block / doc sync | config + validator | transform | New declarative section; shape is Claude's discretion. Follow the `ppu_policy` classification block and `gbl__profile_doc_hle_sync` pattern. |
| `GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED` | core enum + runner token | event-driven | No existing "registered-but-unimplemented" stop; add to `gbl_cpu_stop_reason` beside `GBL_CPU_STOP_UNSUPPORTED_HLE_SWI` and map in `runner/run.c:1873-1909`. |

---

## Metadata

**Analog search scope:** `contracts/`, `cmake/`, `profiles/`, `docs/`, `include/gamebloke/`, `src/`, `runner/`, `tests/`, `tests/gates/`, `tests/inventory/`
**Files scanned:** 23 primary files (plus `AGENTS.md`, `tests/core.cmake`, `tests/gates.cmake`, `tests/inventory/*`)
**Tracked-source gate:** all named analogs verified with `git ls-files --` (non-empty). No gitignored mirror paths emitted.
**Pattern extraction date:** 2026-12-09
