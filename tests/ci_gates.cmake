# CI routing gates (VERIF-05). Included from the top-level CMakeLists.txt for
# BOTH the `ci` and `hygiene` lanes, so lane membership has one rule:
#
#   Every registration below is wrapped in if(GBL_LANE STREQUAL "ci") unless a
#   comment marks it hygiene-safe (no build targets, cheap, meaningful on a
#   .planning/-only pull request) AND it is also listed in
#   tests/inventory/hygiene.txt.
#
# The hygiene lane builds nothing, so any test that needs a build tree or a
# compiler stays in the ci guard.
# hygiene-safe: cheap, no build targets, and meaningful on a .planning/-only
# pull request. Every action in the workflow is pinned to a commit SHA with a
# version comment (D-10); runs in both lanes and is listed in both inventories.
gbl_add_test(
  NAME ci.actions.pinned
  LABELS ci gate
  COMMAND sh scripts/check-action-pins.sh
  WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

# hygiene-safe: static policy gate over every real workflow file (moving labels, path
# filters, pull_request_target, CI required needs, expressions in run blocks,
# preset-only heavy lanes, timeouts, credentials, permissions). Reads text and
# asks cmake only for preset names, so it needs no build tree; WORKING_DIRECTORY
# is the source root because CTest otherwise runs in the build directory.
gbl_add_test(
  NAME ci.yml.policy
  LABELS ci gate
  COMMAND sh scripts/check-workflow.sh
  WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

# hygiene-safe: .planning must stay a private submodule gitlink, with no tracked
# file under it. Cheap, needs no build tree, and fails closed if planning prose
# is ever committed to the public tree again.
gbl_add_test(
  NAME ci.planning.submodule
  LABELS gate hygiene
  COMMAND sh scripts/check-planning-submodule.sh
  WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

# hygiene-safe: the Phase 45 G4 decision and SWI 0x0B identity record gate reads
# two tracked .planning/ records and needs no build tree. A pull request whose
# every changed path is under .planning/ skips the heavy ci/asan jobs, so the
# always-on hygiene job is the only place this gate can run on exactly the
# change class it guards (CR-01). Registering it here makes Python a hygiene
# lane dependency; the record check is hermetic, so that is the whole cost.
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "hygiene")
  find_package(Python3 3.8 REQUIRED COMPONENTS Interpreter)
  gbl_add_test(
    NAME gates.phase45.records.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase45_records
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase45.records.unit PROPERTIES TIMEOUT 60)
endif()

# hygiene-safe: the Phase 48 local/private replay record gate reads one tracked
# .planning/ record and needs no build tree. A pull request whose every changed
# path is under .planning/ skips the heavy ci/asan jobs, so the always-on
# hygiene job is the only place this gate can run on exactly the change class it
# guards (CR-01, same gap Phase 45 closed). The `records` label keeps the gate
# selected by the hygiene test preset's label filter.
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "hygiene")
  find_package(Python3 3.8 REQUIRED COMPONENTS Interpreter)
  gbl_add_test(
    NAME gates.phase48.replay.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase48_replay
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase48.replay.unit PROPERTIES TIMEOUT 60)

  # The Phase 49 evidence-ceiling gate reads the tracked ceiling record, the
  # pinned profiles/agb.json bytes and the two HLE docs, and needs no build
  # tree. It shares this ci+hygiene block so a .planning/-only or docs-only
  # pull request still runs it; the `records` label keeps the hygiene preset
  # selecting it.
  gbl_add_test(
    NAME gates.phase49.evidence.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase49_evidence
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase49.evidence.unit PROPERTIES TIMEOUT 60)

  # The Phase 54 local/private replay record gate reads the tracked 54-REPLAY.md
  # and needs no build tree. It shares this ci+hygiene block so a .planning/-only
  # pull request still runs it; the `records` label keeps the hygiene preset
  # selecting it.
  gbl_add_test(
    NAME gates.phase54.replay.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase54_replay
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase54.replay.unit PROPERTIES TIMEOUT 60)

  # The Phase 54 owner-session record gate reads the tracked 54-OWNER-SESSION.md
  # and needs no build tree. It accepts the unfilled blocking-human template and
  # rejects any presentation/playability/real-time overclaim, so a .planning/-only
  # pull request still runs it; the `records` label keeps the hygiene preset
  # selecting it.
  gbl_add_test(
    NAME gates.phase54.owner-session.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase54_owner_session
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase54.owner-session.unit PROPERTIES TIMEOUT 60)

  # The Phase 55 evidence-ceiling gate reads the tracked v15.0 ceiling record,
  # the pinned profiles/agb.json bytes and the three Phase 55 lane records, and
  # needs no build tree. It shares this ci+hygiene block so a .planning/-only or
  # docs-only pull request still runs it; the `records` label keeps the hygiene
  # preset selecting it.
  gbl_add_test(
    NAME gates.phase55.evidence.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase55_evidence
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase55.evidence.unit PROPERTIES TIMEOUT 60)

  # The Phase 56 local/private replay record gate reads the tracked 56-REPLAY.md
  # and needs no build tree. It shares this ci+hygiene block so a .planning/-only
  # pull request still runs it; the `records` label keeps the hygiene preset
  # selecting it.
  gbl_add_test(
    NAME gates.phase56.replay.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase56_replay
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase56.replay.unit PROPERTIES TIMEOUT 60)

  # The Phase 61 owner-session record gate reads the tracked 61-OWNER-SESSION.md
  # and needs no build tree. It accepts the unfilled blocking-human template and
  # a fully owner-filled observed record, and rejects any synthesized session,
  # remaining placeholder, private content, or overclaim, so a .planning/-only
  # pull request still runs it; the `records` label keeps the hygiene preset
  # selecting it.
  gbl_add_test(
    NAME gates.phase61.owner-session.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase61_owner_session
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase61.owner-session.unit PROPERTIES TIMEOUT 60)

  # The Phase 61 sanitized per-title matrix gate reads the tracked
  # 61-TITLE-MATRIX.md, the 61-OWNER-SESSION.md beside it, and the shared stop
  # vocabulary in src/stop_names.h, and needs no build tree. It accepts the
  # blocking-human template and an observed matrix bound to an observed session,
  # and rejects a fabricated row, an unpinned or filename-shaped alias, a region
  # tag, an unknown stop name, and an overclaim, so a .planning/-only pull
  # request still runs it; the `records` label keeps the hygiene preset
  # selecting it.
  gbl_add_test(
    NAME gates.phase61.title-matrix.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase61_title_matrix
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase61.title-matrix.unit PROPERTIES TIMEOUT 60)

  # The Phase 61 close-out gate reads the tracked 61-CLOSE-OUT.md, the v16.0
  # milestone audit, MILESTONES.md, the archived layout and the pinned
  # profiles/agb.json bytes, and needs no build tree. It requires a passed audit
  # with 17/17 requirements and 6/6 phases, the exact evidence ceiling, the
  # observed owner-session and matrix statuses, and a complete archive, and it
  # rejects an overclaim, a private path, a non-profile digest, and an open
  # owner gate, so a .planning/-only pull request still runs it; the `records`
  # label keeps the hygiene preset selecting it.
  gbl_add_test(
    NAME gates.phase61.close-out.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase61_close_out
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase61.close-out.unit PROPERTIES TIMEOUT 60)

  # The Phase 58 local/private replay record gate reads the tracked 58-REPLAY.md
  # and needs no build tree. It shares this ci+hygiene block so a .planning/-only
  # pull request still runs it; the `records` label keeps the hygiene preset
  # selecting it.
  gbl_add_test(
    NAME gates.phase58.replay.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase58_replay
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase58.replay.unit PROPERTIES TIMEOUT 60)

  # The Phase 59 HLE authorization gate reads the tracked authorization record,
  # the registry, mask, profile, and named-stop sources, and needs no build
  # tree. It shares this ci+hygiene block so a .planning/-only or contract-only
  # pull request still runs it; the `records` label keeps the hygiene preset
  # selecting it.
  gbl_add_test(
    NAME gates.phase59.authorization.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase59_authorization
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase59.authorization.unit PROPERTIES TIMEOUT 60)

  # The Phase 62 shared DMA refusal diagnosis gate reads the tracked
  # 62-DIAGNOSIS.md and 62-OWNER-ROWS.md records and needs no build tree. It
  # shares this ci+hygiene block so a .planning/-only pull request still runs
  # it; the `records` label keeps the hygiene preset selecting it.
  gbl_add_test(
    NAME gates.phase62.diagnosis.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase62_diagnosis
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase62.diagnosis.unit PROPERTIES TIMEOUT 60)

  # The Phase 63 invalid-argument diagnosis gate reads the tracked
  # 63-DIAGNOSIS.md record and needs no build tree. It shares this ci+hygiene
  # block so a .planning/-only pull request still runs it; the `records` label
  # keeps the hygiene preset selecting it.
  gbl_add_test(
    NAME gates.phase63.diagnosis.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase63_diagnosis
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase63.diagnosis.unit PROPERTIES TIMEOUT 60)

  # The Phase 64 post-Start diagnosis gate reads the tracked 64-DIAGNOSIS.md
  # record and needs no build tree. It shares this ci+hygiene block; without the
  # private planning submodule it prints SKIPPED and reports a skip.
  gbl_add_test(
    NAME gates.phase64.diagnosis.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase64_diagnosis
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates"
    SKIPPABLE)
  set_tests_properties(gates.phase64.diagnosis.unit PROPERTIES TIMEOUT 60)

  # The Phase 66 Deck retest record gate reads the tracked 66-RETEST.md record
  # and needs no build tree. It shares this ci+hygiene block; without the
  # private planning submodule it prints SKIPPED and reports a skip.
  gbl_add_test(
    NAME gates.phase66.retest.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase66_retest
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates"
    SKIPPABLE)
  set_tests_properties(gates.phase66.retest.unit PROPERTIES TIMEOUT 60)

  # The Phase 70 SPD-03/SPD-04 deferred closure gate reads the tracked
  # REQUIREMENTS.md and 69-PROFILE.md records and needs no build tree. It
  # shares this ci+hygiene block; without the private planning submodule it
  # prints SKIPPED and reports a skip.
  gbl_add_test(
    NAME gates.phase70.deferral.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase70_deferral
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates"
    SKIPPABLE)
  set_tests_properties(gates.phase70.deferral.unit PROPERTIES TIMEOUT 60)
endif()

# hygiene-safe: the Phase 74 forward-scoped record gate scans the tracked
# contracts/*.txt manifest and recipe in every lane, and the Phase 74 planning
# records when the private submodule is checked out. It refuses absolute/home
# paths, non-pinned fixture digests, and raw frontend log lines, never rewrites
# a historical record, and needs no build tree. It shares this ci+hygiene block
# so a .planning/-only pull request still runs it; the `records` label keeps
# the hygiene test preset selecting it.
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "hygiene")
  find_package(Python3 3.8 REQUIRED COMPONENTS Interpreter)
  gbl_add_test(
    NAME gates.phase74.records.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase74_records
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  # 0.03 s observed locally on 2026-12-21 (a text scan of two contracts and the
  # Phase 74 records); 1.5x observed is 0.045 s, so 60 s bounds a hang.
  set_tests_properties(gates.phase74.records.unit PROPERTIES TIMEOUT 60)
endif()

# hygiene-safe: the Phase 71 wording gate reads only tracked public documents
# (README, release workflow, releasing guide, first-use guide, verification
# record) and needs no build tree. The notes-only classifier allowlists
# README.md and docs/releasing.md, so a pull request that edits exactly those
# files skips the heavy lanes; this always-on hygiene registration is the only
# place the gate that reads them runs (CR-01). The `records` label keeps the
# hygiene test preset selecting it.
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "hygiene")
  find_package(Python3 3.8 REQUIRED COMPONENTS Interpreter)
  gbl_add_test(
    NAME gates.phase71.wording.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase71_wording
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase71.wording.unit PROPERTIES TIMEOUT 60)
endif()

# hygiene-safe: the release-configuration gate reads only tracked text
# (version.txt, the release-please manifest/config, CMakeLists.txt, the two
# version markers, and the release-please workflow) and needs no build tree, so
# it runs in both lanes. It refuses drift between the single version source and
# everything that repeats it.
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "hygiene")
  find_package(Python3 3.8 REQUIRED COMPONENTS Interpreter)
  gbl_add_test(
    NAME gates.release-config.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_release_config
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.release-config.unit PROPERTIES TIMEOUT 60)
endif()

# hygiene-safe: the Phase 46 HLE registry parity gate compares the hand-maintained
# C table in src/hle_services.h to contracts/hle-services.json (the authority) and
# needs no build tree, so it runs in both lanes. The `records` label keeps the
# gate selected by the hygiene test preset's label filter; without it the gate
# would be registered but never run in the hygiene lane.
if(GBL_LANE STREQUAL "ci" OR GBL_LANE STREQUAL "hygiene")
  find_package(Python3 3.8 REQUIRED COMPONENTS Interpreter)
  gbl_add_test(
    NAME gates.hle.parity.unit
    LABELS gate parity records
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_hle_parity
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.hle.parity.unit PROPERTIES TIMEOUT 60)

  gbl_add_test(
    NAME gates.hle.evidence.unit
    LABELS gate records unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_hle_evidence
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.hle.evidence.unit PROPERTIES TIMEOUT 60)
endif()

# hygiene-safe routing control: the hygiene test preset selects by label, so a
# filter or inventory edit could silently drop the record gate. This fails when
# the gate is missing from the hygiene inventory or no hygiene label selects it.
gbl_add_test(
  NAME gates.phase45.records.routing
  LABELS gate hygiene
  COMMAND "${CMAKE_COMMAND}" "-DSRC=${CMAKE_SOURCE_DIR}"
    -P "${CMAKE_SOURCE_DIR}/tests/gates/phase45_routing.cmake")

if(GBL_LANE STREQUAL "ci")
  # Classifier case table (D-11): heavy=false only for a complete, .planning/-only listing.
  gbl_add_test(
    NAME ci.classify.cases
    LABELS ci unit
    COMMAND sh tests/ci/classify_cases.sh
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

  # Aggregator predicate (D-11, Pitfall 6): a heavy job skipped while HEAVY is
  # not exactly false, or any failed or cancelled lane, must fail `CI required`.
  gbl_add_test(
    NAME ci.required.cases
    LABELS ci unit
    COMMAND "${CMAKE_COMMAND}" -DCASE=needs "-DSRC=${CMAKE_SOURCE_DIR}"
      -P "${CMAKE_SOURCE_DIR}/tests/ci/ci_cases.cmake")

  # Pull request title rule (D-14): Conventional Commits, at most 100 characters.
  gbl_add_test(
    NAME ci.title.cases
    LABELS ci unit
    COMMAND sh tests/ci/title_cases.sh
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

  # The compiler-identity guard must stay live: a wrong GBL_EXPECT_C_ID fails
  # configure, so the Linux GCC leg is proven rather than assumed.
  gbl_add_test(
    NAME build.nc.compiler_id_guard
    LABELS build control
    COMMAND "${CMAKE_COMMAND}" -DCASE=compiler_id_guard "-DSRC=${CMAKE_SOURCE_DIR}"
      "-DBIN=${CMAKE_BINARY_DIR}"
      -P "${CMAKE_SOURCE_DIR}/tests/ci/ci_cases.cmake")

  # Pin-gate controls: each mutates a copy of the real ci.yml (the case driver
  # stops with `mutate: no-match` when its anchor is gone), so a gate that
  # stopped checking pins fails here.
  gbl_add_test(
    NAME ci.actions.nc.unpinned
    LABELS ci control
    COMMAND "${CMAKE_COMMAND}" -DCASE=pins_unpinned "-DSRC=${CMAKE_SOURCE_DIR}"
      "-DBIN=${CMAKE_BINARY_DIR}"
      -P "${CMAKE_SOURCE_DIR}/tests/ci/workflow_cases.cmake")
  gbl_add_test(
    NAME ci.actions.nc.no_version_comment
    LABELS ci control
    COMMAND "${CMAKE_COMMAND}" -DCASE=pins_no_version_comment "-DSRC=${CMAKE_SOURCE_DIR}"
      "-DBIN=${CMAKE_BINARY_DIR}"
      -P "${CMAKE_SOURCE_DIR}/tests/ci/workflow_cases.cmake")

  # Policy-gate controls: a clean copy of ci.yml must pass, and each mutation
  # of a copy must fail with its own reason.
  gbl_add_test(
    NAME ci.yml.pos.copy
    LABELS ci positive
    COMMAND "${CMAKE_COMMAND}" -DCASE=clean "-DSRC=${CMAKE_SOURCE_DIR}"
      "-DBIN=${CMAKE_BINARY_DIR}"
      -P "${CMAKE_SOURCE_DIR}/tests/ci/workflow_cases.cmake")
  foreach(case IN ITEMS
      moving_label path_filter pr_target needs_missing expression_in_run
      non_preset_run unknown_preset no_timeout persist_credentials continue_on_error
      permissions required_check job_permissions job_permissions_inline
      run_by_path run_script)
    gbl_add_test(
      NAME ci.yml.nc.${case}
      LABELS ci control
      COMMAND "${CMAKE_COMMAND}" -DCASE=${case} "-DSRC=${CMAKE_SOURCE_DIR}"
        "-DBIN=${CMAKE_BINARY_DIR}"
        -P "${CMAKE_SOURCE_DIR}/tests/ci/workflow_cases.cmake")
  endforeach()

  # The two workflow gates above are registered without a file argument.
  gbl_add_test(
    NAME ci.workflow.coverage
    LABELS ci unit
    COMMAND "${CMAKE_COMMAND}" -DCASE=registered_no_file_arg "-DSRC=${CMAKE_SOURCE_DIR}"
      "-DBIN=${CMAKE_BINARY_DIR}"
      -P "${CMAKE_SOURCE_DIR}/tests/ci/workflow_cases.cmake")

  # Every workflow file is covered (WR-01): sandbox roots holding a second
  # workflow, checked with no file argument exactly as the gates above run.
  foreach(case IN ITEMS extra_file extra_file_pins no_ci_yml)
    gbl_add_test(
      NAME ci.yml.nc.${case}
      LABELS ci control
      COMMAND "${CMAKE_COMMAND}" -DCASE=${case} "-DSRC=${CMAKE_SOURCE_DIR}"
        "-DBIN=${CMAKE_BINARY_DIR}"
        -P "${CMAKE_SOURCE_DIR}/tests/ci/workflow_cases.cmake")
  endforeach()
  gbl_add_test(
    NAME ci.yml.pos.all_files
    LABELS ci positive
    COMMAND "${CMAKE_COMMAND}" -DCASE=all_files_clean "-DSRC=${CMAKE_SOURCE_DIR}"
      "-DBIN=${CMAKE_BINARY_DIR}"
      -P "${CMAKE_SOURCE_DIR}/tests/ci/workflow_cases.cmake")

  # Ruleset validator (D-13, resolution 2): the committed ruleset must stay
  # inside the owner's authorization, and each refusal has its own control.
  gbl_add_test(
    NAME ci.ruleset.wellformed
    LABELS ci unit
    COMMAND "${CMAKE_COMMAND}" -DCASE=valid "-DSRC=${CMAKE_SOURCE_DIR}"
      "-DBIN=${CMAKE_BINARY_DIR}"
      -P "${CMAKE_SOURCE_DIR}/tests/ci/ruleset_cases.cmake")
  foreach(case IN ITEMS bypass extra_rule context)
    gbl_add_test(
      NAME ci.ruleset.nc.${case}
      LABELS ci control
      COMMAND "${CMAKE_COMMAND}" -DCASE=${case} "-DSRC=${CMAKE_SOURCE_DIR}"
        "-DBIN=${CMAKE_BINARY_DIR}"
        -P "${CMAKE_SOURCE_DIR}/tests/ci/ruleset_cases.cmake")
  endforeach()

  # Apply/check script (D-13, resolution 2, W4): every branch that talks to
  # GitHub runs against a stub gh on PATH, so no control needs the network and
  # a refused apply provably makes no write.
  gbl_add_test(
    NAME ci.repo_settings.usage
    LABELS ci unit
    COMMAND "${CMAKE_COMMAND}" -DCASE=usage "-DSRC=${CMAKE_SOURCE_DIR}"
      "-DBIN=${CMAKE_BINARY_DIR}"
      -P "${CMAKE_SOURCE_DIR}/tests/ci/ruleset_cases.cmake")
  foreach(case IN ITEMS ruleset_drift ruleset_missing no_ci_required_run)
    gbl_add_test(
      NAME ci.repo_settings.nc.${case}
      LABELS ci control
      COMMAND "${CMAKE_COMMAND}" -DCASE=${case} "-DSRC=${CMAKE_SOURCE_DIR}"
        "-DBIN=${CMAKE_BINARY_DIR}"
        -P "${CMAKE_SOURCE_DIR}/tests/ci/ruleset_cases.cmake")
  endforeach()
  foreach(case IN ITEMS check_ok check_server_defaults)
    gbl_add_test(
      NAME ci.repo_settings.pos.${case}
      LABELS ci positive
      COMMAND "${CMAKE_COMMAND}" -DCASE=${case} "-DSRC=${CMAKE_SOURCE_DIR}"
        "-DBIN=${CMAKE_BINARY_DIR}"
        -P "${CMAKE_SOURCE_DIR}/tests/ci/ruleset_cases.cmake")
  endforeach()

  # Python gate unit tests (GATE-01). Python is resolved above for both the ci
  # and hygiene lanes (the shared Phase 45 record gate); these remaining tests
  # run in ci only. Later plans add modules to this one-line list.
  find_package(Python3 3.8 REQUIRED COMPONENTS Interpreter)
  foreach(module IN ITEMS arm compare fresh_clone receipts)
    gbl_add_test(
      NAME gates.phase37.${module}.unit
      LABELS gate unit
      COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase37_${module}
      WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
    set_tests_properties(gates.phase37.${module}.unit PROPERTIES TIMEOUT 60)
  endforeach()

  # Phase 41 measurement script unit tests: hermetic, no private evidence, no speed check.
  gbl_add_test(
    NAME gates.phase41.measure.unit
    LABELS gate unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase41_measure
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase41.measure.unit PROPERTIES TIMEOUT 60)

  # Phase 60 portable Deck baseline receipt: a scripted ABBA run of the bounded
  # owned workload on the generated fixture. It is Linux x86_64 only; other
  # hosts print the SKIPPED line and pass, so the receipt is never fabricated
  # from a different host class.
  gbl_add_test(
    NAME perf.phase60.baseline
    LABELS core integration perf
    COMMAND "${Python3_EXECUTABLE}" -B "${CMAKE_SOURCE_DIR}/tests/gates/phase60_measure.py"
      baseline
      --runner "$<TARGET_FILE:gamebloke-run>"
      --fixture "${GBL_FIXTURE_DIR}/owned-hle-input.gba"
      --build-dir "${CMAKE_BINARY_DIR}"
      --output "${CMAKE_BINARY_DIR}/phase60/baseline-receipt.json"
      --pairs 3 --frames 6
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
    SKIPPABLE)
  set_tests_properties(perf.phase60.baseline PROPERTIES TIMEOUT 60)

  # Phase 60 audio characterization: one owned fixture and module in three
  # configurations (normal, starved sink, slow motion). It records timing and
  # queue counters only and writes a sanitized receipt with a pinned ceiling.
  gbl_add_test(
    NAME perf.phase60.audio
    LABELS audio core integration perf
    COMMAND "${Python3_EXECUTABLE}" -B "${CMAKE_SOURCE_DIR}/tests/gates/phase60_audio.py"
      characterize
      --module "$<TARGET_FILE:gamebloke_libretro>"
      --harness "$<TARGET_FILE:phase60_session>"
      --fixture "${GBL_FIXTURE_DIR}/owned-hle-input.gba"
      --output "${CMAKE_BINARY_DIR}/phase60/audio-receipt.json"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
  set_tests_properties(perf.phase60.audio PROPERTIES TIMEOUT 120)

  # Phase 60 baseline receipt validator: hermetic refusal controls for paths,
  # guest-work mismatch, ceiling claims, host class, and unknown fields.
  gbl_add_test(
    NAME gates.phase60.measure.unit
    LABELS gate perf unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase60_measure
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase60.measure.unit PROPERTIES TIMEOUT 60)

  # Phase 60 audio characterization validator: hermetic refusal controls for
  # ceiling claims, paths, configurations, and inconsistent counters.
  gbl_add_test(
    NAME gates.phase60.audio.unit
    LABELS audio gate perf unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase60_audio
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase60.audio.unit PROPERTIES TIMEOUT 60)

  # Phase 43 profile harness unit tests: hermetic, no private evidence, no speed check.
  gbl_add_test(
    NAME gates.phase43.profile.unit
    LABELS gate unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase43_profile
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase43.profile.unit PROPERTIES TIMEOUT 60)

  # Phase 69 x86_64 profile receipt: hermetic parser, dominance, claim and build controls.
  gbl_add_test(
    NAME gates.phase69.profile.unit
    LABELS gate unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase69_profile
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase69.profile.unit PROPERTIES TIMEOUT 60)

  # Phase 75 attribution profile: hermetic two-capture subtraction, cluster,
  # build-identity, pinned-fixture, path, and dominance controls.
  gbl_add_test(
    NAME gates.phase75.profile.unit
    LABELS gate unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase75_profile
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  # 0.03 s observed locally on 2026-12-21; 1.5x observed is 0.05 s, so 60 s
  # bounds a hang with headroom for load.
  set_tests_properties(gates.phase75.profile.unit PROPERTIES TIMEOUT 60)

  # Phase 75 build-configuration A/B: hermetic schema, pinned-hash, semantic,
  # one/two-flag delta, -march, ABBA, factor, path, claim, and decide controls.
  gbl_add_test(
    NAME gates.phase75.ab.unit
    LABELS gate unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase75_ab
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  # 0.04 s observed locally on 2026-12-21; 1.5x observed is 0.06 s, so 60 s
  # bounds a hang with headroom for load.
  set_tests_properties(gates.phase75.ab.unit PROPERTIES TIMEOUT 60)

  # Phase 75 Deck package: hermetic allowlist, SHA256SUMS, copied and generated
  # binding, and refusal controls over temporary stub files. No Docker, build
  # tree, or real binary.
  gbl_add_test(
    NAME gates.phase75.deck-package.unit
    LABELS gate unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_deck_package
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  # 0.16 s observed locally on 2026-12-22; 1.5x observed is 0.24 s, so 60 s
  # bounds a hang with headroom for load.
  set_tests_properties(gates.phase75.deck-package.unit PROPERTIES TIMEOUT 60)

  # Phase 70 ABBA speed receipt: hermetic schema, guest-work, revision-pin,
  # ceiling, path, and recomputed-statistic controls.
  gbl_add_test(
    NAME gates.phase70.measure.unit
    LABELS gate perf unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase70_measure
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase70.measure.unit PROPERTIES TIMEOUT 60)

  # Phase 70 identical-hash proof: hermetic schema, mismatch, ceiling, path,
  # revision-pin, and source-guard controls.
  gbl_add_test(
    NAME gates.phase70.proof.unit
    LABELS gate unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase70_proof
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase70.proof.unit PROPERTIES TIMEOUT 60)

  # Phase 71 instruction ceiling: hermetic derivation, boundary, seeded-control,
  # malformed-input, path-guard, and report-only wall-time controls.
  gbl_add_test(
    NAME gates.phase71.instructions.unit
    LABELS gate unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase71_instructions
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase71.instructions.unit PROPERTIES TIMEOUT 60)

  # Phase 72 Deck kit: hermetic self-check, package, lane-script, package-alone
  # stub-launch, refusal, and rehearsal controls. No build tree, runner,
  # fixture, Docker, or network; the one stub launch binds loopback only.
  gbl_add_test(
    NAME gates.phase72.deck-kit.unit
    LABELS gate unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_deck_qualification
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  # 54 s observed locally on 2026-12-19 (stub launches and bounded waits);
  # 1.5x observed is 81 s, so 120 s bounds a hang with headroom for load.
  # Re-measured 46 s locally on 2026-12-20 after the Phase 74 additions (264
  # tests); 1.5x observed is 69 s, so the 120 s cap still has headroom.
  # Hosted macOS on 2026-12-28/29: 74.6, 80.1, and 82.7 s; 1.5x the maximum is
  # 124 s, so the cap is 130 s. Trim or split the suite before raising it again.
  set_tests_properties(gates.phase72.deck-kit.unit PROPERTIES TIMEOUT 130)

  # Phase 74 build recipe: hermetic writer, parser, and refusal controls. No
  # build tree, runner, fixture, Docker, or network.
  gbl_add_test(
    NAME gates.phase74.recipe.unit
    LABELS gate unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_rebuild_proof
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  # 3.2 s observed locally on 2026-12-20; 1.5x observed is 4.8 s, so 60 s
  # bounds a hang with headroom for load.
  # Both this gate and the rebuild gate drive git in this checkout; run them
  # one at a time so a shared index lock cannot stall either under -j.
  set_tests_properties(gates.phase74.recipe.unit PROPERTIES
    TIMEOUT 60 RESOURCE_LOCK phase74-git)

  # Phase 74 clean-checkout rebuild: checks out the recipe revision, rebuilds,
  # regenerates the 20-frame fixture from the tracked lock and patch, and
  # compares the video/PCM hashes. A missing ARM toolchain is a visible skip.
  set(phase74_rebuild_args
    --recipe "${CMAKE_SOURCE_DIR}/contracts/build-recipe.txt"
    --source-root "${CMAKE_SOURCE_DIR}"
    --allow-skip)
  if(EXISTS "${GBL_TOOLCHAIN_ROOT_ABSOLUTE}/arm-none-eabi/${GBL_DIAGNOSTIC_HOST}-15.2.1-1.1/bin/arm-none-eabi-gcc")
    list(APPEND phase74_rebuild_args
      --toolchain-root "${GBL_TOOLCHAIN_ROOT_ABSOLUTE}/arm-none-eabi/${GBL_DIAGNOSTIC_HOST}-15.2.1-1.1")
  else()
    message(STATUS "phase74 rebuild: ARM toolchain absent; the gate prints a visible skip")
  endif()
  gbl_add_test(
    NAME gates.phase74.rebuild.unit
    LABELS gate records unit
    SKIPPABLE
    COMMAND "${Python3_EXECUTABLE}" -B "${CMAKE_SOURCE_DIR}/tests/gates/rebuild_proof.py" ${phase74_rebuild_args}
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
  # 42 s observed locally on 2026-12-20 (configure, build, fixture regeneration,
  # 20-frame run); 1.5x observed is 63 s, so 180 s bounds a hang with headroom
  # for a cold checkout and the pinned-source import.
  set_tests_properties(gates.phase74.rebuild.unit PROPERTIES
    TIMEOUT 180 RESOURCE_LOCK phase74-git)

  # Phase 44 trace record and options unit tests: hermetic, no private evidence, no Docker, no speed check.
  # 44.2 s observed locally on 2026-12-19; the previous 45 s cap timed out under
  # host load at ~1.0x. 1.5x observed is 66 s; 90 s leaves headroom for a
  # loaded host while still bounding a hang (docs/verify.md).
  gbl_add_test(
    NAME gates.phase44.trace.unit
    LABELS gate unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_phase44_trace
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.phase44.trace.unit PROPERTIES TIMEOUT 90)

  # Phase 57 feedback bundle gate: hermetic over synthetic inputs in the build
  # tree. It drives the real script and asserts the allowlist, every refusal
  # code, and a non-vacuous redaction control.
  gbl_add_test(
    NAME gates.feedback.bundle
    LABELS gate unit
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest -v test_feedback_bundle
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates")
  set_tests_properties(gates.feedback.bundle PROPERTIES TIMEOUT 60)

  # Phase 48 local/private replay record gate: hermetic over the tracked
  # 48-REPLAY.md (no private evidence, Docker, host runner or network). It runs
  # in the ci OR hygiene block above so a .planning/-only pull request runs it.

  # Deliberately-broken-gate controls: a mutated copy of the arm or compare gate must
  # fail its own unit tests for the named reason (driver never touches tracked files).
  foreach(case IN ITEMS broken_arm broken_compare broken_compare_guard broken_guard
      broken_validate_schema broken_validate_stale)
    gbl_add_test(
      NAME gates.python.nc.${case}
      LABELS control gate
      COMMAND "${Python3_EXECUTABLE}" -B "${CMAKE_SOURCE_DIR}/tests/gates/python_gate_controls.py"
        --case ${case} --scratch "${CMAKE_BINARY_DIR}/gate-controls")
    set_tests_properties(gates.python.nc.${case} PROPERTIES TIMEOUT 120)
  endforeach()
  gbl_add_test(
    NAME gates.python.pos.clean_copy
    LABELS gate positive
    COMMAND "${Python3_EXECUTABLE}" -B "${CMAKE_SOURCE_DIR}/tests/gates/python_gate_controls.py"
      --case clean_copy --scratch "${CMAKE_BINARY_DIR}/gate-controls")
  set_tests_properties(gates.python.pos.clean_copy PROPERTIES TIMEOUT 120)
endif()
