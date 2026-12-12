# Gate tests (ci and hygiene lanes). Included from the top-level CMakeLists.txt.
if(GBL_LANE STREQUAL "hygiene")
  gbl_add_test(
    NAME diagnostics.final.controls
    LABELS control diagnostics
    COMMAND "${CMAKE_COMMAND}"
      "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}/final-proof-controls"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/synthetic_diagnostic_controls.cmake")

  # hygiene-safe: admission controls use synthetic bytes, clone locally, and
  # build no target. They cover path containment and tracked mode drift.
  gbl_add_test(
    NAME artifact.admission.controls
    LABELS control manifest
    COMMAND "${CMAKE_COMMAND}"
      "-DCASE=compatibility-and-controls" "-DSRC=${CMAKE_SOURCE_DIR}"
      "-DBIN=${CMAKE_BINARY_DIR}"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/artifact_case.cmake")
endif()
# Each gate has a negative control that must fail for its stated reason, and a
# positive control on otherwise identical clean input (D-03).
set(GBL_HYGIENE_DRIVER
  "${CMAKE_COMMAND}" "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}")
set(GBL_HYGIENE_CASE "${CMAKE_SOURCE_DIR}/tests/gates/hygiene_case.cmake")

gbl_add_test(
  NAME audio.guest.local-exclusion
  LABELS audio control
  COMMAND "${CMAKE_COMMAND}"
    "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
    -DCASE=public_exclusion
    -P "${CMAKE_SOURCE_DIR}/tests/gates/audio_guest.cmake")

# ---- hygiene (VERIF-07) ---------------------------------------------------
# The real tree must be clean. Runs from the source root because --tree lists
# files with git.
gbl_add_test(
  NAME hygiene.tree
  LABELS gate hygiene
  COMMAND sh scripts/hygiene.sh --tree
  WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

foreach(case IN ITEMS
    credential credential_upper private_key email home_path home_path_encoded newline_name)
  gbl_add_test(
    NAME hygiene.nc.${case}
    LABELS control hygiene
    COMMAND ${GBL_HYGIENE_DRIVER} "-DCASE=${case}" -P "${GBL_HYGIENE_CASE}")
endforeach()

gbl_add_test(
  NAME hygiene.pos.clean
  LABELS hygiene positive
  COMMAND ${GBL_HYGIENE_DRIVER} -DCASE=clean -P "${GBL_HYGIENE_CASE}")

gbl_add_test(
  NAME hygiene.usage
  LABELS hygiene unit
  COMMAND ${GBL_HYGIENE_DRIVER} -DCASE=usage -P "${GBL_HYGIENE_CASE}")

# Staged mode scans the staged blobs and checks the commit identity.
foreach(case IN ITEMS staged_home_path staged_identity)
  gbl_add_test(
    NAME hygiene.nc.${case}
    LABELS control hygiene
    COMMAND ${GBL_HYGIENE_DRIVER} "-DCASE=${case}" -P "${GBL_HYGIENE_CASE}")
endforeach()
gbl_add_test(
  NAME hygiene.pos.staged_clean
  LABELS hygiene positive
  COMMAND ${GBL_HYGIENE_DRIVER} -DCASE=staged_clean -P "${GBL_HYGIENE_CASE}")

# The opt-in hook (D-14) stays present, executable, and wired to `--staged`.
# One control per failure reason, each on a planted copy of the real hook.
gbl_add_test(
  NAME hygiene.hook
  LABELS hygiene unit
  COMMAND ${GBL_HYGIENE_DRIVER} -DCASE=hook -P "${GBL_HYGIENE_CASE}")
foreach(case IN ITEMS hook_missing hook_not_executable hook_no_staged)
  gbl_add_test(
    NAME hygiene.nc.${case}
    LABELS control hygiene
    COMMAND ${GBL_HYGIENE_DRIVER} "-DCASE=${case}" -P "${GBL_HYGIENE_CASE}")
endforeach()

# ---- signature scan (EVID-04, VERIF-02, VERIF-03) -------------------------
# Digest-only: the lists under tests/signatures/ hold SHA-256 values, never
# bytes. The scan hashes with `cmake -E sha256sum`, so the CMake that runs the
# tests is passed through the CMAKE environment variable.
set(GBL_SIG_ENV "${CMAKE_COMMAND}" -E env "CMAKE=${CMAKE_COMMAND}")
set(GBL_SIG_CHECK "${CMAKE_SOURCE_DIR}/cmake/CheckSignatureDigests.cmake")

gbl_add_test(
  NAME signature.tree
  LABELS gate signature
  COMMAND ${GBL_SIG_ENV} sh scripts/signature-scan.sh --tree
  WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

# The committed lists are well formed and the scan reads exactly these files.
gbl_add_test(
  NAME signature.digests.wellformed
  LABELS signature unit
  COMMAND "${CMAKE_COMMAND}" -DMODE=wellformed "-DSRC=${CMAKE_SOURCE_DIR}"
    -P "${GBL_SIG_CHECK}")

# While the logo row is `owner-pending` this reports SKIPPED, never PASS.
gbl_add_test(
  NAME signature.logo.real_digest
  LABELS signature unit
  SKIPPABLE
  COMMAND "${CMAKE_COMMAND}" -DMODE=real-logo "-DSRC=${CMAKE_SOURCE_DIR}"
    -P "${GBL_SIG_CHECK}")

# Owner-local cross-check; skips unless GBL_OWNER_LOGO_FILE names a file.
gbl_add_test(
  NAME signature.owner_local
  LABELS owner signature
  SKIPPABLE
  COMMAND "${CMAKE_COMMAND}" -DMODE=owner-local "-DSRC=${CMAKE_SOURCE_DIR}"
    -P "${GBL_SIG_CHECK}")

# Controls: every matching path and every digest-list failure reason is driven
# by a synthesized stand-in or a mutated sandbox copy (D-03, D-08). Positive
# companions run the same gate on clean input.
set(GBL_SIG_DRIVER
  "${CMAKE_COMMAND}" "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}")
set(GBL_SIG_CASE "${CMAKE_SOURCE_DIR}/tests/gates/signature_case.cmake")

foreach(case IN ITEMS
    logo bios rom_ext save_ext binary_unlisted bad_digest_row
    digest_too_short digest_wrong_size
    digests_missing_list digests_bad_bios_row digests_no_gba_bios
    digests_logo_row_count digests_bad_logo_row digests_wrong_default_path
    owner_file_mismatch)
  gbl_add_test(
    NAME signature.nc.${case}
    LABELS control signature
    COMMAND ${GBL_SIG_DRIVER} "-DCASE=${case}" -P "${GBL_SIG_CASE}")
endforeach()

foreach(case IN ITEMS
    binary_allowlisted bios_unlisted_digest digests_copy owner_file_match)
  gbl_add_test(
    NAME signature.pos.${case}
    LABELS positive signature
    COMMAND ${GBL_SIG_DRIVER} "-DCASE=${case}" -P "${GBL_SIG_CASE}")
endforeach()

# ---- signal handling (CR-01) ----------------------------------------------
# A scan that is signalled must end non-zero and never print `ok`: in POSIX sh
# a trap action that returns lets the script resume with its temp dir deleted.
# The probe signals a running scan (TERM and HUP; an async job cannot trap an
# ignored INT) and the static gate covers the INT handler and every other
# script. The control puts the pre-fix idiom back and requires the probe to fail.
set(GBL_SIGNAL_PROBE "${CMAKE_SOURCE_DIR}/tests/gates/signal_probe.sh")
set(GBL_SIGNAL_CASE "${CMAKE_SOURCE_DIR}/tests/gates/signal_case.cmake")

gbl_add_test(
  NAME hygiene.signal
  LABELS hygiene unit
  COMMAND sh "${GBL_SIGNAL_PROBE}" "${CMAKE_SOURCE_DIR}/scripts/hygiene.sh"
    "hygiene: home-path" "${CMAKE_BINARY_DIR}/nc/probe_hygiene")

gbl_add_test(
  NAME signature.signal
  LABELS signature unit
  COMMAND ${GBL_SIG_ENV} sh "${GBL_SIGNAL_PROBE}"
    "${CMAKE_SOURCE_DIR}/scripts/signature-scan.sh"
    "signature: rom-extension" "${CMAKE_BINARY_DIR}/nc/probe_signature")

gbl_add_test(
  NAME traps.static
  LABELS gate traps
  COMMAND sh scripts/check-traps.sh
  WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

foreach(case IN ITEMS exit_idiom no_handler no_files resumes)
  gbl_add_test(
    NAME traps.nc.${case}
    LABELS control traps
    COMMAND ${GBL_SIG_DRIVER} "-DCASE=${case}" -P "${GBL_SIGNAL_CASE}")
endforeach()
gbl_add_test(
  NAME traps.pos.clean
  LABELS positive traps
  COMMAND ${GBL_SIG_DRIVER} -DCASE=clean -P "${GBL_SIGNAL_CASE}")

# No Docker, network, private files or runtime language dependency: exercise
# the real helper against a multi-commit synthetic Git repo and shell witness.
gbl_add_test(
  NAME linux.snapshot
  LABELS control linux
  COMMAND "${CMAKE_COMMAND}" "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
    -P "${CMAKE_SOURCE_DIR}/tests/gates/linux_snapshot.cmake")

# ---- manifest lint (VERIF-01, EVID-02) --------------------------------------
# The real manifest and pins file are linted against the real dispute registry and
# vocabulary inside the canonical command. Controls for it follow in the evidence
# section below.
gbl_add_test(
  NAME manifest.lint
  LABELS gate manifest
  COMMAND "${CMAKE_COMMAND}" -DMODE=all
    "-DMANIFEST=${CMAKE_SOURCE_DIR}/tests/fixtures/manifest.json"
    "-DPINS=${CMAKE_SOURCE_DIR}/pins.txt"
    "-DREGISTRY=${CMAKE_SOURCE_DIR}/registry/disputes.json"
    "-DVOCAB=${CMAKE_SOURCE_DIR}/contracts/evidence.json"
    -P "${CMAKE_SOURCE_DIR}/cmake/CheckManifest.cmake")

# ---- evidence contracts (Phase 2) -------------------------------------------
# The Phase 2 validator gates and their controls follow, run in the ci and
# hygiene lanes. Register only through gbl_add_test at this top-level directory
# scope (D-04): every validator reason code gets a negative control that mutates
# a copy of a real input at test time, and every validator gets a positive
# control. No bad example is committed.
set(GBL_EVID_DRIVER
  "${CMAKE_COMMAND}" "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}")
set(GBL_CONTRACT_CASE "${CMAKE_SOURCE_DIR}/tests/gates/contract_case.cmake")

# The real vocabulary passes the validator that pins the nine states.
gbl_add_test(
  NAME contract.lint
  LABELS contract gate
  COMMAND "${CMAKE_COMMAND}" "-DVOCAB=${CMAKE_SOURCE_DIR}/contracts/evidence.json"
    -P "${CMAKE_SOURCE_DIR}/cmake/CheckContract.cmake")

foreach(case IN ITEMS
    bad_schema bad_state_rule claim_set class_set label_set missing_field semicolon_item
    state_set usage weakened_state_rule)
  gbl_add_test(
    NAME contract.nc.${case}
    LABELS contract control
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_CONTRACT_CASE}")
endforeach()

gbl_add_test(
  NAME contract.pos.copy
  LABELS contract positive
  COMMAND ${GBL_EVID_DRIVER} -DCASE=copy -P "${GBL_CONTRACT_CASE}")

# ---- HLE service registry (Phase 45) ----------------------------------------
# The closed registry authority is checked by its own validator; a control per
# reason code mutates a copy of the real registry, and `copy` proves the clean
# file is accepted.
set(GBL_HLE_CASE "${CMAKE_SOURCE_DIR}/tests/gates/hle_case.cmake")

gbl_add_test(
  NAME hle.lint
  LABELS gate hle
  COMMAND "${CMAKE_COMMAND}" "-DSERVICES=${CMAKE_SOURCE_DIR}/contracts/hle-services.json"
    -P "${CMAKE_SOURCE_DIR}/cmake/CheckHleServices.cmake")

foreach(case IN ITEMS
    bad_schema bad_schema_two missing_services empty_name duplicate_name
    unknown_name bad_swi bad_kind irq_with_swi register_with_swi
    register_missing_register register_bad_address swi_missing_swi
    bad_encoding bad_identity_basis bad_identity_sources bad_evidence_ceiling usage)
  gbl_add_test(
    NAME hle.nc.${case}
    LABELS control hle
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_HLE_CASE}")
endforeach()
foreach(case IN ITEMS
    bad_schema_two register_with_swi register_missing_register
    register_bad_address)
  set_tests_properties(hle.nc.${case} PROPERTIES TIMEOUT 60)
endforeach()

gbl_add_test(
  NAME hle.pos.copy
  LABELS hle positive
  COMMAND ${GBL_EVID_DRIVER} -DCASE=copy -P "${GBL_HLE_CASE}")

# ---- agb profile (Phase 2) --------------------------------------------------
# The real profile is checked against the real document, dispute registry, and
# vocabulary; a control per reason code mutates a copy of the real profile or
# document, and the positives prove the check is not a frozen-file comparison.
set(GBL_PROFILE_CASE "${CMAKE_SOURCE_DIR}/tests/gates/profile_case.cmake")

gbl_add_test(
  NAME profile.lint
  LABELS gate profile
  COMMAND "${CMAKE_COMMAND}" "-DPROFILE=${CMAKE_SOURCE_DIR}/profiles/agb.json"
    "-DDOC=${CMAKE_SOURCE_DIR}/docs/profile-agb.md"
    "-DREGISTRY=${CMAKE_SOURCE_DIR}/registry/disputes.json"
    "-DVOCAB=${CMAKE_SOURCE_DIR}/contracts/evidence.json"
    -P "${CMAKE_SOURCE_DIR}/cmake/CheckProfile.cmake")

gbl_add_test(
  NAME profile.lint.agb-hle
  LABELS gate profile
  COMMAND "${CMAKE_COMMAND}" "-DPROFILE=${CMAKE_SOURCE_DIR}/profiles/agb-hle.json"
    "-DDOC=${CMAKE_SOURCE_DIR}/docs/profile-agb-hle.md"
    "-DREGISTRY=${CMAKE_SOURCE_DIR}/registry/disputes.json"
    "-DVOCAB=${CMAKE_SOURCE_DIR}/contracts/evidence.json"
    "-DHLE=${CMAKE_SOURCE_DIR}/contracts/hle-services.json"
    -P "${CMAKE_SOURCE_DIR}/cmake/CheckProfile.cmake")

foreach(case IN ITEMS
    audio_mix audio_policy bad_bios_boot_state bad_bios_provider bad_boot bad_cart bad_hle_service bad_machine bad_schema bad_source_label bad_version
    bus_policy_doc bus_policy_missing bus_policy_source bus_policy_value
    cpu_policy_doc cpu_policy_value
    dispute_unknown dma_sound_trigger doc_extra_id doc_missing_id doc_no_section doc_version_mismatch
    hblank_edge_hardcoded init_policy missing_field missing_source read_policy timing_arithmetic
    ppu_policy unmodeled_bad_entry unmodeled_missing usage)
  gbl_add_test(
    NAME profile.nc.${case}
    LABELS control profile
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_PROFILE_CASE}")
endforeach()

foreach(case IN ITEMS agb_hle bus_policy_copy coordinated_change copy)
  gbl_add_test(
    NAME profile.pos.${case}
    LABELS positive profile
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_PROFILE_CASE}")
endforeach()

# ---- dispute registry (Phase 2) ---------------------------------------------
# The real registry is checked against the real vocabulary; a control per reason
# code mutates a copy of the real registry (the six seed ids are pinned, so a
# well-formed extra entry is accepted but a dropped seed is not).
set(GBL_REGISTRY_CASE "${CMAKE_SOURCE_DIR}/tests/gates/registry_case.cmake")

gbl_add_test(
  NAME registry.lint
  LABELS gate registry
  COMMAND "${CMAKE_COMMAND}" "-DREGISTRY=${CMAKE_SOURCE_DIR}/registry/disputes.json"
    "-DVOCAB=${CMAKE_SOURCE_DIR}/contracts/evidence.json"
    -P "${CMAKE_SOURCE_DIR}/cmake/CheckRegistry.cmake")

foreach(case IN ITEMS
    bad_id bad_schema bad_source_label bad_status duplicate_id missing_field no_sources
    seed_missing usage)
  gbl_add_test(
    NAME registry.nc.${case}
    LABELS control registry
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_REGISTRY_CASE}")
endforeach()

foreach(case IN ITEMS copy extra_entry)
  gbl_add_test(
    NAME registry.pos.${case}
    LABELS positive registry
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_REGISTRY_CASE}")
endforeach()

# ---- fixture manifest (Phase 2) ---------------------------------------------
# A control per manifest reason code mutates a copy of the committed complete example
# row; the positives prove a complete row, the empty real manifest, and all three source
# kinds are accepted.
set(GBL_MANIFEST_CASE "${CMAKE_SOURCE_DIR}/tests/gates/manifest_case.cmake")

foreach(case IN ITEMS
    bad_bios_requirement bad_id bad_path bad_permitted_use bad_provenance_class
    bad_redistributable bad_schema bad_source_kind bad_url dispute_class_mismatch
    dispute_unknown duplicate_id missing_digest missing_field pin_cross_check pin_mismatch
    rights_mismatch unpinned_revision usage wrong_type)
  gbl_add_test(
    NAME manifest.nc.${case}
    LABELS control manifest
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_MANIFEST_CASE}")
endforeach()

foreach(case IN ITEMS complete_row empty public_ci_ok source_kinds)
  gbl_add_test(
    NAME manifest.pos.${case}
    LABELS manifest positive
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_MANIFEST_CASE}")
endforeach()

# ---- pinned fetch list (Phase 2) --------------------------------------------
# One control per pins reason code on a sandbox copy of pins.txt with two good rows; the
# header is required, so an empty or header-less file cannot pass as the zero-row state.
set(GBL_PINS_CASE "${CMAKE_SOURCE_DIR}/tests/gates/pins_case.cmake")

foreach(case IN ITEMS
    bad_dest bad_digest bad_row bad_url duplicate_dest missing_file missing_header)
  gbl_add_test(
    NAME pins.nc.${case}
    LABELS control pins
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_PINS_CASE}")
endforeach()

gbl_add_test(
  NAME pins.pos.rows
  LABELS pins positive
  COMMAND ${GBL_EVID_DRIVER} -DCASE=rows -P "${GBL_PINS_CASE}")

# ---- pinned fetch (Phase 2) -------------------------------------------------
# scripts/fetch-pin.sh is exercised only through synthesized file:// fixtures under the
# build directory (D-16: no network); each negative control asserts a non-zero exit, the
# stable reason text, and that nothing was placed.
set(GBL_FETCH_CASE "${CMAKE_SOURCE_DIR}/tests/gates/fetch_case.cmake")

foreach(case IN ITEMS
    bad_dest bad_digest bad_row bad_status bad_url dest_is_dir digest_mismatch
    digest_tool_failed download_failed empty_response missing_pins no_cmake no_curl no_row
    not_git not_ignored symlink symlink_new_subdir tracked untracked_usage usage)
  gbl_add_test(
    NAME fetch.nc.${case}
    LABELS control fetch
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_FETCH_CASE}")
endforeach()

# The real repository ignores .fixtures/ and tracks nothing under it; this runs in the
# canonical command. The controls above plant each failure in a sandbox repository.
gbl_add_test(
  NAME fetch.untracked
  LABELS fetch gate
  COMMAND "${CMAKE_COMMAND}" "-DROOT=${CMAKE_SOURCE_DIR}"
    -P "${CMAKE_SOURCE_DIR}/cmake/CheckFixtureDir.cmake")

foreach(case IN ITEMS fetch_ok idempotent)
  gbl_add_test(
    NAME fetch.pos.${case}
    LABELS fetch positive
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_FETCH_CASE}")
endforeach()

# ---- result contract (Phase 2) ----------------------------------------------
# The committed illustrative result is checked against the committed example manifest, the
# real dispute registry, and the real vocabulary inside the canonical command. A control
# per result reason code mutates a copy of that example; the positives prove all nine
# states, and every R1 BIOS provider form.
set(GBL_RESULT_CASE "${CMAKE_SOURCE_DIR}/tests/gates/result_case.cmake")

gbl_add_test(
  NAME result.example
  LABELS gate result
  COMMAND "${CMAKE_COMMAND}" "-DRESULT=${CMAKE_SOURCE_DIR}/contracts/examples/result-pass.json"
    "-DMANIFEST=${CMAKE_SOURCE_DIR}/contracts/examples/manifest.json"
    "-DREGISTRY=${CMAKE_SOURCE_DIR}/registry/disputes.json"
    "-DVOCAB=${CMAKE_SOURCE_DIR}/contracts/evidence.json"
    -P "${CMAKE_SOURCE_DIR}/cmake/CheckResult.cmake")

foreach(case IN ITEMS
    audio_policy bad_bios_provider bad_boot bad_cart bad_evidence bad_input_timeline bad_label
    bad_machine bad_schema claim_mismatch empty_limits label_without_dispute manifest_digest
    missing_digest missing_field missing_reason missing_refusal pass_without_digest pass_without_run
    ran_state_mismatch semantic_time undisclosed_dispute unknown_dispute unknown_fixture
    unknown_status usage
    phase8_stop_bad_exception phase8_stop_collapse phase8_stop_missing_field
    phase8_stop_missing_on_stop phase8_stop_null_on_stop phase8_stop_wrong_type)
  gbl_add_test(
    NAME result.nc.${case}
    LABELS control result
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_RESULT_CASE}")
endforeach()

gbl_add_test(
  NAME result.nc.phase8
  LABELS control result
  COMMAND ${GBL_EVID_DRIVER} "-DCASE=phase_negative" -P "${GBL_RESULT_CASE}")

foreach(case IN ITEMS
    all_states bios_provider_forms disputed instruction_reasons)
  gbl_add_test(
    NAME result.pos.${case}
    LABELS positive result
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_RESULT_CASE}")
endforeach()

gbl_add_test(
  NAME result.pos.phase8
  LABELS positive result
  COMMAND ${GBL_EVID_DRIVER} "-DCASE=phase_positive" -P "${GBL_RESULT_CASE}")

gbl_add_test(
  NAME result.nc.phase9
  LABELS control result
  COMMAND ${GBL_EVID_DRIVER} "-DCASE=phase9_negative" -P "${GBL_RESULT_CASE}")
gbl_add_test(
  NAME result.pos.phase9
  LABELS positive result
  COMMAND ${GBL_EVID_DRIVER} "-DCASE=phase9" -P "${GBL_RESULT_CASE}")

gbl_add_test(
  NAME result.nc.phase10
  LABELS control result
  COMMAND ${GBL_EVID_DRIVER} "-DCASE=phase10_negative" -P "${GBL_RESULT_CASE}")
gbl_add_test(
  NAME result.pos.phase10
  LABELS positive result
  COMMAND ${GBL_EVID_DRIVER} "-DCASE=phase10" -P "${GBL_RESULT_CASE}")

set(GBL_PHASE10_CLI_GATE "${CMAKE_SOURCE_DIR}/tests/gates/phase10_cli.cmake")
gbl_add_test(
  NAME phase10.cli
  LABELS gate integration ppu runner
  COMMAND "${CMAKE_COMMAND}"
    "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
    -DCASE=verify -P "${GBL_PHASE10_CLI_GATE}")
gbl_add_test(
  NAME phase10.cli.control
  LABELS control ppu runner
  COMMAND "${CMAKE_COMMAND}"
    "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
    -DCASE=control -P "${GBL_PHASE10_CLI_GATE}")

# ---- strict JSON loader (Phase 2) -------------------------------------------
# One negative control per loader reason code, plus the two helper controls
# (`mutate: no-match`, `no-echo: leaked`), and positives on tricky and real input.
set(GBL_JSON_CASE "${CMAKE_SOURCE_DIR}/tests/gates/json_case.cmake")

foreach(case IN ITEMS
    comment duplicate_key mutate_no_match no_echo_guard not_json not_object
    trailing_comma trailing_content unreadable usage)
  gbl_add_test(
    NAME json.nc.${case}
    LABELS control json
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_JSON_CASE}")
endforeach()

foreach(case IN ITEMS strict_clean real_docs)
  gbl_add_test(
    NAME json.pos.${case}
    LABELS json positive
    COMMAND ${GBL_EVID_DRIVER} "-DCASE=${case}" -P "${GBL_JSON_CASE}")
endforeach()

# ---- Deck ES-DE path (Phase 57) ---------------------------------------------
# The tracked custom-system snippet and the Steam Deck guide section are
# validated together. Five controls prove the gate rejects a missing %ROM%, a
# wrong core name, a missing extension, a missing system name, and a missing
# guide core path. The gate is hermetic: it reads SRC and writes only under BIN.
gbl_add_test(
  NAME deck.es-de.snippet
  LABELS docs gate
  COMMAND "${CMAKE_COMMAND}"
    "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
    -P "${CMAKE_SOURCE_DIR}/tests/gates/es_de_snippet.cmake")
set_tests_properties(deck.es-de.snippet PROPERTIES TIMEOUT 60)

# The digest-authority configure controls also run in the hygiene lane. CI gets
# this test from tests/core.cmake, so keep this registration lane-specific.
if(GBL_LANE STREQUAL "hygiene")
  gbl_add_test(
    NAME logo_digest.authority_cases
    LABELS control loader
    COMMAND "${CMAKE_COMMAND}"
      "-DSRC=${CMAKE_SOURCE_DIR}" "-DBIN=${CMAKE_BINARY_DIR}"
      -P "${CMAKE_SOURCE_DIR}/tests/gates/logo_digest_case.cmake")
endif()
