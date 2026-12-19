import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import phase37_arm as arm


def content(rel, tag="base"):
    return f"{rel}:{tag}\n".encode()


class Tree:
    """Temp root plus a private/ supplement holding identical owner bytes."""

    def __init__(self, tmp):
        self.root = Path(tmp)
        evidence = self.root / "private/phase35-matched-release-baseline/evidence"
        self.supplement = evidence / "source-supplement"
        rows = []
        for rel in arm.OWNER_FILES:
            data = content(rel)
            for base in (self.root, self.supplement):
                path = base / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            rows.append({"path": rel, "sha256": hashlib.sha256(data).hexdigest()})
        self.manifest = evidence / "source-supplement-manifest.json"
        self.manifest.write_text(json.dumps({"files": rows}))
        (evidence / "phase35-release-receipt.json").write_text("{}")
        patch = self.root / "private/phase36-sampled-bottleneck/evidence/candidate/candidate.patch"
        patch.parent.mkdir(parents=True, exist_ok=True)
        patch.write_text("patch\n")

    def drift_live(self, rel):
        (self.root / rel).write_bytes(content(rel, "drift"))


class OverlayTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tree = Tree(self._tmp.name)

    def test_widening_guard(self):
        self.assertEqual(arm.LIVE_UNCHECKED, frozenset({"AGENTS.md", "tests/inventory/ci.txt",
                                                     "adapters/libretro/gamebloke_libretro.c"}))

    def test_identical_tree_passes(self):
        overlays, unchecked = arm.verify_owner_overlays(self.tree.root, self.tree.supplement)
        self.assertEqual(set(overlays), set(arm.OWNER_FILES))
        self.assertEqual(set(unchecked), {"AGENTS.md", "tests/inventory/ci.txt", "adapters/libretro/gamebloke_libretro.c"})
        self.assertTrue(all(info["matches"] for info in unchecked.values()))

    def test_agents_drift_passes_and_is_recorded(self):
        self.tree.drift_live("AGENTS.md")
        overlays, unchecked = arm.verify_owner_overlays(self.tree.root, self.tree.supplement)
        info = unchecked["AGENTS.md"]
        self.assertFalse(info["matches"])
        live = hashlib.sha256(content("AGENTS.md", "drift")).hexdigest()
        pinned = hashlib.sha256(content("AGENTS.md")).hexdigest()
        self.assertEqual(info["live_sha256"], live)
        self.assertEqual(info["supplement_sha256"], pinned)
        self.assertEqual(overlays["AGENTS.md"], live)

    def test_ci_inventory_drift_passes_and_is_recorded(self):
        rel = "tests/inventory/ci.txt"
        self.tree.drift_live(rel)
        overlays, unchecked = arm.verify_owner_overlays(self.tree.root, self.tree.supplement)
        info = unchecked[rel]
        self.assertFalse(info["matches"])
        live = hashlib.sha256(content(rel, "drift")).hexdigest()
        pinned = hashlib.sha256(content(rel)).hexdigest()
        self.assertEqual(info["live_sha256"], live)
        self.assertEqual(info["supplement_sha256"], pinned)
        self.assertEqual(overlays[rel], live)

    def test_adapter_drift_passes_and_is_recorded(self):
        rel = "adapters/libretro/gamebloke_libretro.c"
        self.tree.drift_live(rel)
        overlays, unchecked = arm.verify_owner_overlays(self.tree.root, self.tree.supplement)
        info = unchecked[rel]
        self.assertFalse(info["matches"])
        live = hashlib.sha256(content(rel, "drift")).hexdigest()
        pinned = hashlib.sha256(content(rel)).hexdigest()
        self.assertEqual(info["live_sha256"], live)
        self.assertEqual(info["supplement_sha256"], pinned)
        self.assertEqual(overlays[rel], live)

    def test_first_use_doc_drift_still_refuses(self):
        rel = "docs/retroarch-first-use.md"
        self.tree.drift_live(rel)
        with self.assertRaises(arm.ArmError) as caught:
            arm.verify_owner_overlays(self.tree.root, self.tree.supplement)
        self.assertEqual(caught.exception.code, "owner-overlay-mismatch")
        self.assertEqual(caught.exception.detail, rel)

    def test_combined_adapter_and_cmakelists_drift_names_cmakelists(self):
        self.tree.drift_live("adapters/libretro/gamebloke_libretro.c")
        self.tree.drift_live("CMakeLists.txt")
        with self.assertRaises(arm.ArmError) as caught:
            arm.verify_owner_overlays(self.tree.root, self.tree.supplement)
        self.assertEqual(caught.exception.detail, "CMakeLists.txt")

    def test_every_other_owner_file_still_refuses(self):
        for rel in arm.OWNER_FILES:
            if rel in arm.LIVE_UNCHECKED:
                continue
            with self.subTest(rel=rel):
                self.tree.drift_live(rel)
                with self.assertRaises(arm.ArmError) as caught:
                    arm.verify_owner_overlays(self.tree.root, self.tree.supplement)
                self.assertEqual(caught.exception.code, "owner-overlay-mismatch")
                self.assertEqual(caught.exception.detail, rel)
                (self.tree.root / rel).write_bytes(content(rel))

    def test_cmakelists_is_the_build_relevant_negative_control(self):
        self.tree.drift_live("CMakeLists.txt")
        with self.assertRaises(arm.ArmError) as caught:
            arm.verify_owner_overlays(self.tree.root, self.tree.supplement)
        self.assertEqual(caught.exception.code, "owner-overlay-mismatch")
        self.assertEqual(caught.exception.detail, "CMakeLists.txt")

    def test_combined_drift_names_cmakelists_not_agents(self):
        self.tree.drift_live("AGENTS.md")
        self.tree.drift_live("CMakeLists.txt")
        with self.assertRaises(arm.ArmError) as caught:
            arm.verify_owner_overlays(self.tree.root, self.tree.supplement)
        self.assertEqual(caught.exception.detail, "CMakeLists.txt")

    def test_combined_ci_inventory_and_cmakelists_drift_names_cmakelists(self):
        self.tree.drift_live("tests/inventory/ci.txt")
        self.tree.drift_live("CMakeLists.txt")
        with self.assertRaises(arm.ArmError) as caught:
            arm.verify_owner_overlays(self.tree.root, self.tree.supplement)
        self.assertEqual(caught.exception.detail, "CMakeLists.txt")

    def test_mutation_control_widened_set_accepts_cmakelists(self):
        self.tree.drift_live("CMakeLists.txt")
        with mock.patch.object(arm, "LIVE_UNCHECKED", arm.LIVE_UNCHECKED | {"CMakeLists.txt"}):
            _overlays, unchecked = arm.verify_owner_overlays(self.tree.root, self.tree.supplement)
        self.assertFalse(unchecked["CMakeLists.txt"]["matches"])


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tree = Tree(self._tmp.name)

    def refusal(self):
        with self.assertRaises(arm.ArmError) as caught:
            arm.owner_preflight(self.tree.root)
        return caught.exception

    def test_complete_tree_passes_with_agents_drift(self):
        self.tree.drift_live("AGENTS.md")
        result = arm.owner_preflight(self.tree.root)
        self.assertEqual(result["owner_files"], len(arm.OWNER_FILES))
        self.assertFalse(result["live_unchecked"]["AGENTS.md"]["matches"])

    def test_ci_inventory_drift_passes(self):
        self.tree.drift_live("tests/inventory/ci.txt")
        result = arm.owner_preflight(self.tree.root)
        self.assertEqual(result["owner_files"], len(arm.OWNER_FILES))
        self.assertFalse(result["live_unchecked"]["tests/inventory/ci.txt"]["matches"])

    def test_adapter_drift_passes(self):
        rel = "adapters/libretro/gamebloke_libretro.c"
        self.tree.drift_live(rel)
        result = arm.owner_preflight(self.tree.root)
        self.assertEqual(result["owner_files"], len(arm.OWNER_FILES))
        self.assertFalse(result["live_unchecked"][rel]["matches"])

    def test_first_use_doc_drift_refuses(self):
        self.tree.drift_live("docs/retroarch-first-use.md")
        error = self.refusal()
        self.assertEqual(error.code, "owner-file-drifted")
        self.assertIn("docs/retroarch-first-use.md", error.detail)

    def test_build_file_drift_refuses(self):
        self.tree.drift_live("CMakeLists.txt")
        error = self.refusal()
        self.assertEqual(error.code, "owner-file-drifted")
        self.assertIn("CMakeLists.txt", error.detail)

    def test_missing_manifest_is_local_only(self):
        self.tree.manifest.unlink()
        error = self.refusal()
        self.assertEqual(error.code, "private-evidence-missing")
        self.assertTrue(error.detail.startswith("private evidence missing:"))
        self.assertIn("local-only", error.detail)

    def test_missing_supplement_file_refuses(self):
        (self.tree.supplement / "CMakeLists.txt").unlink()
        self.assertEqual(self.refusal().code, "private-evidence-missing")

    def test_altered_supplement_bytes_are_corrupt(self):
        (self.tree.supplement / "CMakeLists.txt").write_bytes(b"tampered\n")
        self.assertEqual(self.refusal().code, "owner-supplement-corrupt")


class GuardTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tree = Tree(self._tmp.name)

    def test_guard_passes_on_complete_tree(self):
        self.assertIsNone(arm.require_private_evidence(self.tree.root))

    def test_guard_names_the_missing_path(self):
        patch = self.tree.root / "private/phase36-sampled-bottleneck/evidence/candidate/candidate.patch"
        patch.unlink()
        with self.assertRaises(arm.ArmError) as ctx:
            arm.require_private_evidence(self.tree.root)
        self.assertIn(str(patch), ctx.exception.detail)
        self.assertEqual(ctx.exception.stage, "preflight")

    def test_arm_guard_refuses_missing_private(self):
        with tempfile.TemporaryDirectory() as empty:
            with self.assertRaises(arm.ArmError) as ctx:
                arm.require_private_evidence(Path(empty))
        self.assertEqual(ctx.exception.code, "private-evidence-missing")
        self.assertIn("local-only", ctx.exception.detail)


class DiagnosticsStageTests(unittest.TestCase):
    def test_junit_extracts_diagnostics_execute_seconds(self):
        raw = (b'<testsuite><testcase name="homebrew.rkanoid.gameplay" time="1.0"/>'
               b'<testcase name="diagnostics.execute" time="12.5"/></testsuite>')
        self.assertEqual(arm.junit_testcase_seconds(raw, "diagnostics.execute"), 12.5)

    def test_missing_diagnostics_execute_time_is_refused(self):
        raw = b'<testsuite><testcase name="diagnostics.execute"/></testsuite>'
        with self.assertRaises(arm.ArmError) as caught:
            arm.junit_testcase_seconds(raw, "diagnostics.execute")
        self.assertEqual(caught.exception.code, "testcase-time-missing")

    def test_non_numeric_diagnostics_execute_time_is_refused(self):
        raw = b'<testsuite><testcase name="diagnostics.execute" time="soon"/></testsuite>'
        with self.assertRaises(arm.ArmError) as caught:
            arm.junit_testcase_seconds(raw, "diagnostics.execute")
        self.assertEqual(caught.exception.code, "testcase-time-malformed")

    def test_timing_line_reports_fixture_prepare_and_diagnostics_execute(self):
        stages = {
            "setup": {"setup": {"elapsed_seconds": 1.0},
                      "check": {"elapsed_seconds": 2.0}},
            "configure": {"elapsed_seconds": 3.0},
            "fixture_prepare": {"elapsed_seconds": 4.0},
            "build": {"elapsed_seconds": 5.0},
            "ctest": {"elapsed_seconds": 6.0},
            "post": {"elapsed_seconds": 7.0},
            "postprocess": {"elapsed_seconds": 8.0},
            "selection": {"elapsed_seconds": 9.0},
            "diagnostics_execute": {"elapsed_seconds": 10.0, "status": "passed"},
        }
        receipt = {"total_elapsed_seconds": 11.0, "collection": {"guest_fps": 30.0}}
        line = arm.timing_line(stages, receipt)
        self.assertIn("fixture_prepare=4.000s", line)
        self.assertIn("diagnostics_execute=10.000s", line)
        self.assertIn("total=11.000s", line)


def diagnostics_retention_gaps(ci_text, arm_text, thumb_text):
    def names(text):
        return {line.split()[0] for line in text.splitlines()
                if line.strip() and not line.lstrip().startswith("#")}

    covered = names(arm_text) | names(thumb_text)
    gaps = []
    for line in ci_text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        if "diagnostics" in parts[1] and "skip-ok" in parts[2:] and parts[0] not in covered:
            gaps.append(parts[0])
    return gaps


class DiagnosticsRetentionTests(unittest.TestCase):
    def test_every_ci_skipped_diagnostics_test_stays_in_a_diagnostics_inventory(self):
        inventory = arm.ROOT / "tests/inventory"
        gaps = diagnostics_retention_gaps(
            (inventory / "ci.txt").read_text(),
            (inventory / "diagnostics-arm.txt").read_text(),
            (inventory / "diagnostics-thumb.txt").read_text())
        self.assertEqual(gaps, [])

    def test_a_removed_diagnostics_test_is_reported(self):
        ci_text = "diagnostics.execute diagnostics,integration skip-ok\n"
        self.assertEqual(
            diagnostics_retention_gaps(ci_text, "", ""), ["diagnostics.execute"])


if __name__ == "__main__":
    unittest.main()


class StepSummaryTest(unittest.TestCase):
    def test_timing_line_is_appended_when_hosted(self) -> None:
        stages = {
            "setup": {"setup": {"elapsed_seconds": 1.5},
                      "check": {"elapsed_seconds": 0.5}},
            "configure": {"elapsed_seconds": 2.0},
            "fixture_prepare": {"elapsed_seconds": 3.0},
            "build": {"elapsed_seconds": 4.0},
            "ctest": {"elapsed_seconds": 5.0},
            "post": {"elapsed_seconds": 0.1},
            "postprocess": {"elapsed_seconds": 0.2},
            "selection": {"elapsed_seconds": 0.3},
            "diagnostics_execute": {"elapsed_seconds": 6.0},
        }
        receipt = {"total_elapsed_seconds": 21.6,
                   "collection": {"guest_fps": 86.18}}
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "summary.md"
            with mock.patch.dict("os.environ",
                                 {"GITHUB_STEP_SUMMARY": str(summary)}):
                arm.write_step_summary(stages, receipt)
            text = summary.read_text()
        self.assertIn("### ARM lane timings", text)
        self.assertIn("fixture_prepare=3.000s", text)
        self.assertIn("total=21.600s", text)

    def test_no_summary_when_not_hosted(self) -> None:
        with mock.patch.dict("os.environ", {}, clear=True):
            arm.write_step_summary({}, {})  # must not raise or write anywhere
