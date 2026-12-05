"""Receipt validation contract: fast, lane and cost receipts of phase37_arm.py.

Hermetic: temp directories only, no git, no private/, no modules().
"""
import copy
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import phase37_arm as arm

SCHEMAS = {
    "fast": "gamebloke.phase37-arm-fast/1",
    "lane": "gamebloke.phase37-arm-lane/1",
    "cost": "gamebloke.phase37-arm-cost/1",
}
PASSING = {"fast": "passed", "lane": "passed", "cost": "measured"}
# Written out literally from 39-RESEARCH.md "Receipt kinds": an independent oracle.
REQUIRED = {
    "fast": ("schema status created_utc source host task_driver_sha256 owner_overlay_hashes "
             "toolchain_cache inherited_seconds inherited_run stages result error "
             "total_elapsed_seconds canonical_total_seconds").split(),
    "lane": ("schema status created_utc source host workflow_steps stages required_test junit "
             "collection test_log junit_path collection_path witnesses retained_reports error "
             "owner_state total_elapsed_seconds").split(),
    "cost": ("schema status created_utc baseline_ref records cleanup owner_state "
             "retained_reports error total_elapsed_seconds").split(),
}
REPORT_SUFFIX = {"collection": ".collection.json", "junit": ".junit.xml", "test_log": ".log"}


def driver_sha():
    return arm.sha_file(Path(arm.__file__).resolve())


def write_json(path, doc):
    path.write_bytes(arm.canonical(doc))
    return path


def retained_entry(path, data=b"report bytes\n", with_size=False):
    path.write_bytes(data)
    entry = {"path": str(path), "sha256": arm.sha_bytes(data)}
    if with_size:
        entry["size"] = len(data)
    return entry


def retained_set(directory, stem, with_size=False):
    return {name: retained_entry(directory / (stem + suffix),
                                 ("%s %s\n" % (stem, name)).encode(), with_size)
            for name, suffix in REPORT_SUFFIX.items()}


def lane_doc(directory, stem="lane"):
    return {
        "schema": SCHEMAS["lane"], "status": "passed", "created_utc": "2026-01-01T00:00:00+00:00",
        "source": {"head": "x"}, "host": {"machine": "arm64"}, "workflow_steps": [["a", ["b"]]],
        "stages": {}, "required_test": {"name": "t"}, "junit": {}, "collection": {},
        "test_log": {}, "junit_path": "j", "collection_path": "c", "witnesses": {},
        "retained_reports": retained_set(directory, stem),
        "error": None, "owner_state": {"before": {}, "after": {}, "unchanged": True},
        "total_elapsed_seconds": 1.5,
    }


def fast_doc(directory, stem="fast"):
    return {
        "schema": SCHEMAS["fast"], "status": "passed", "created_utc": "2026-01-01T00:00:00+00:00",
        "source": {}, "host": {}, "task_driver_sha256": driver_sha(),
        "owner_overlay_hashes": {}, "toolchain_cache": {}, "inherited_seconds": 0.0,
        "inherited_run": None, "stages": {},
        "result": {"cleanup": {}, "collection": {}, "junit": {},
                   "owner_state": {"before": {}, "after": {}, "unchanged": True},
                   "retained_reports": retained_set(directory, stem),
                   "selection": {}, "test_log": {}, "witnesses": {}},
        "error": None, "total_elapsed_seconds": 2.0, "canonical_total_seconds": 2.0,
    }


def cost_doc(directory):
    retained = {}
    for side in ("before", "after"):
        entries = retained_set(directory, "cost-" + side, with_size=True)
        lane_path = directory / ("cost-%s.lane.json" % side)
        write_json(lane_path, lane_doc(directory, "lane-" + side))
        data = lane_path.read_bytes()
        entries["lane_receipt"] = {"path": str(lane_path), "sha256": arm.sha_bytes(data),
                                   "size": len(data)}
        retained[side] = entries
    return {
        "schema": SCHEMAS["cost"], "status": "measured", "created_utc": "2026-01-01T00:00:00+00:00",
        "baseline_ref": "0" * 40,
        "records": {"local_only": True, "hosted_cost_proven": False, "source_match": True,
                    "before": {}, "after": {}},
        "cleanup": {"removed": True},
        "owner_state": {"before": {}, "after": {}, "unchanged": True},
        "retained_reports": retained, "error": None, "total_elapsed_seconds": 3.0,
    }


def build(kind, directory=None):
    """Return (receipt doc, receipt path, receipt dir) for a passing receipt of KIND."""
    if directory is None:
        tmp = tempfile.TemporaryDirectory()
        directory = Path(tmp.name)
        # Keep the temp dir alive for the interpreter lifetime of the test process.
        build._keep.append(tmp)
    directory = Path(directory)
    doc = {"fast": fast_doc, "lane": lane_doc, "cost": cost_doc}[kind](directory)
    return doc, write_json(directory / (kind + ".json"), doc), directory


build._keep = []


def rewrite(kind, doc, directory):
    return write_json(Path(directory) / (kind + ".json"), doc)


def owner_state_of(kind, doc):
    return doc["result"] if kind == "fast" else doc


class ReceiptValidationBase(unittest.TestCase):
    def assertRefused(self, code, call, *args, **kwargs):
        with self.assertRaises(arm.ArmError) as ctx:
            call(*args, **kwargs)
        self.assertEqual(ctx.exception.stage, "validate", str(ctx.exception))
        self.assertEqual(ctx.exception.code, code, str(ctx.exception))
        return ctx.exception


class TestCoreValidation(ReceiptValidationBase):
    def test_positive_each_kind_accepted(self):
        for kind in ("fast", "lane", "cost"):
            with self.subTest(kind=kind):
                _doc, path, _dir = build(kind)
                summary = arm.validate_receipt_file(kind, path)
                self.assertEqual(summary["kind"], kind)
                self.assertEqual(summary["status"], PASSING[kind])
                self.assertEqual(summary["sha256"], arm.sha_bytes(path.read_bytes()))
                self.assertEqual(Path(summary["path"]), path)

    def test_malformed_inputs_rejected(self):
        _doc, good, directory = build("lane")
        link = directory / "link.json"
        os.symlink(good, link)
        cases = [
            ("truncated", b'{"schema": ', "report-malformed"),
            ("nan", b'{"x": NaN}', "report-malformed"),
            ("infinity", b"Infinity", "report-malformed"),
            ("duplicate-key", b'{"schema": "a", "schema": "b"}', "report-malformed"),
            ("array-top-level", b"[1, 2]", "report-malformed"),
            ("not-utf8", b"\xff\xfe\x00", "report-malformed"),
        ]
        for label, data, code in cases:
            with self.subTest(case=label):
                path = directory / (label + ".json")
                path.write_bytes(data)
                self.assertRefused(code, arm.validate_receipt_file, "lane", path)
        with self.subTest(case="oversized"):
            with mock.patch.object(arm, "MAX_REPORT_BYTES", 10):
                self.assertRefused("file-too-large", arm.validate_receipt_file, "lane", good)
        with self.subTest(case="symlink"):
            self.assertRefused("unsafe-file", arm.validate_receipt_file, "lane", link)
        with self.subTest(case="missing"):
            self.assertRefused("missing-report", arm.validate_receipt_file, "lane",
                               directory / "nope.json")

    def test_wrong_schema_each_kind_pair_rejected(self):
        for have in ("fast", "lane", "cost"):
            _doc, path, _dir = build(have)
            for want in ("fast", "lane", "cost"):
                if want == have:
                    continue
                with self.subTest(have=have, want=want):
                    self.assertRefused("receipt-wrong-schema",
                                       arm.validate_receipt_file, want, path)

    def test_unknown_schema_string_rejected(self):
        for kind in ("fast", "lane", "cost"):
            with self.subTest(kind=kind):
                doc, _path, directory = build(kind)
                doc["schema"] = "gamebloke.phase37-arm-other/1"
                path = rewrite(kind, doc, directory)
                self.assertRefused("receipt-wrong-schema", arm.validate_receipt_file, kind, path)

    def test_missing_required_key_or_wrong_type_rejected(self):
        for kind in ("fast", "lane", "cost"):
            for key in REQUIRED[kind]:
                with self.subTest(kind=kind, dropped=key):
                    doc, _path, directory = build(kind)
                    del doc[key]
                    path = rewrite(kind, doc, directory)
                    self.assertRefused("receipt-malformed", arm.validate_receipt_file, kind, path)
            with self.subTest(kind=kind, wrong="status"):
                doc, _path, directory = build(kind)
                doc["status"] = 7
                path = rewrite(kind, doc, directory)
                self.assertRefused("receipt-malformed", arm.validate_receipt_file, kind, path)
            with self.subTest(kind=kind, wrong="owner_state"):
                doc, _path, directory = build(kind)
                owner_state_of(kind, doc)["owner_state"] = "unchanged"
                path = rewrite(kind, doc, directory)
                self.assertRefused("receipt-malformed", arm.validate_receipt_file, kind, path)
        with self.subTest(kind="fast", dropped="result.retained_reports"):
            doc, _path, directory = build("fast")
            del doc["result"]["retained_reports"]
            path = rewrite("fast", doc, directory)
            self.assertRefused("receipt-malformed", arm.validate_receipt_file, "fast", path)

    def test_refused_status_not_passing(self):
        for kind in ("fast", "lane", "cost"):
            for status in ("refused", "failed", "measured" if kind != "cost" else "passed"):
                with self.subTest(kind=kind, status=status):
                    doc, _path, directory = build(kind)
                    doc["status"] = status
                    path = rewrite(kind, doc, directory)
                    self.assertRefused("receipt-not-passing",
                                       arm.validate_receipt_file, kind, path)


if __name__ == "__main__":
    unittest.main()
