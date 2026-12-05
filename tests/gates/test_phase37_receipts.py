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


def flip_one_byte(path):
    data = bytearray(path.read_bytes())
    data[0] = (data[0] + 1) % 256
    path.write_bytes(bytes(data))


def retained_root(kind, doc):
    return doc["result"]["retained_reports"] if kind == "fast" else doc["retained_reports"]


class TestEvidenceBoundValidation(ReceiptValidationBase):
    def test_stale_retained_report_bytes_rejected(self):
        for kind in ("fast", "lane"):
            with self.subTest(kind=kind):
                doc, path, _dir = build(kind)
                target = Path(retained_root(kind, doc)["junit"]["path"])
                size_before = target.stat().st_size
                flip_one_byte(target)  # same length: only the sha256 comparison can see it
                self.assertEqual(target.stat().st_size, size_before)
                err = self.assertRefused("stale-digest", arm.validate_receipt_file, kind, path)
                self.assertIn("junit", str(err))

    def test_stale_size_rejected(self):
        doc, _path, directory = build("cost")
        doc["retained_reports"]["before"]["junit"]["size"] += 1
        path = rewrite("cost", doc, directory)
        self.assertRefused("stale-digest", arm.validate_receipt_file, "cost", path)

    def test_stale_driver_rejected(self):
        doc, _path, directory = build("fast")
        doc["task_driver_sha256"] = "0" * 64
        path = rewrite("fast", doc, directory)
        self.assertRefused("stale-driver", arm.validate_receipt_file, "fast", path)

    def test_expect_sha256_pin(self):
        _doc, path, _dir = build("lane")
        digest = arm.sha_bytes(path.read_bytes())
        self.assertEqual(arm.validate_receipt_file("lane", path, expect_sha256=digest)["sha256"],
                         digest)
        self.assertRefused("receipt-digest-mismatch", arm.validate_receipt_file, "lane", path,
                           expect_sha256="1" * 64)

    def test_malformed_digest_field_rejected(self):
        for bad in ("zz" * 32, "abc123", "A" * 64):
            with self.subTest(digest=bad):
                doc, _path, directory = build("lane")
                doc["retained_reports"]["junit"]["sha256"] = bad
                path = rewrite("lane", doc, directory)
                self.assertRefused("receipt-malformed", arm.validate_receipt_file, "lane", path)
        with self.subTest(field="task_driver_sha256"):
            doc, _path, directory = build("fast")
            doc["task_driver_sha256"] = "short"
            path = rewrite("fast", doc, directory)
            self.assertRefused("receipt-malformed", arm.validate_receipt_file, "fast", path)

    def test_absent_report_visible_and_require_files(self):
        for kind in ("fast", "cost"):
            with self.subTest(kind=kind):
                doc, path, _dir = build(kind)
                root = retained_root(kind, doc)
                entry = root["junit"] if kind == "fast" else root["before"]["junit"]
                Path(entry["path"]).unlink()
                summary = arm.validate_receipt_file(kind, path)
                self.assertTrue(any("junit" in name for name in summary["absent"]), summary)
                self.assertRefused("retained-report-absent", arm.validate_receipt_file, kind,
                                   path, require_files=True)

    def test_path_escape_rejected_before_hashing(self):
        with tempfile.TemporaryDirectory() as other:
            outside = Path(other) / "outside.log"
            outside.write_bytes(b"secret\n")
            link_target = outside
            for label in ("absolute", "dotdot", "symlink"):
                with self.subTest(case=label):
                    doc, _path, directory = build("lane")
                    entry = doc["retained_reports"]["junit"]
                    if label == "absolute":
                        entry["path"] = str(outside)
                    elif label == "dotdot":
                        (directory / "sub").mkdir()
                        entry["path"] = str(directory / "sub" / ".." / ".." / outside.parent.name
                                            / outside.name)
                    else:
                        link = directory / "inside-link.log"
                        os.symlink(link_target, link)
                        entry["path"] = str(link)
                    entry["sha256"] = arm.sha_bytes(outside.read_bytes())
                    path = rewrite("lane", doc, directory)
                    with mock.patch.object(arm, "sha_file", side_effect=AssertionError("hashed")), \
                            mock.patch.object(arm, "sha_bytes", wraps=arm.sha_bytes) as hasher:
                        err = self.assertRefused("receipt-path-escape",
                                                 arm.validate_receipt_file, "lane", path)
                    self.assertNotIn(b"secret", b"".join(
                        str(call).encode() for call in hasher.call_args_list))
                    self.assertIn("junit", str(err))

    def test_containment_resolves_both_sides_tmp_alias(self):
        with tempfile.TemporaryDirectory() as base:
            real = Path(base).resolve() / "real"
            real.mkdir()
            alias = Path(base) / "alias"
            os.symlink(real, alias)
            doc, _path, _dir = build("lane", real)
            resolved_entries = copy.deepcopy(doc["retained_reports"])
            aliased_entries = {name: {**entry, "path": str(alias / Path(entry["path"]).name)}
                               for name, entry in resolved_entries.items()}
            relative_entries = {name: {**entry, "path": Path(entry["path"]).name}
                                for name, entry in resolved_entries.items()}
            passes = [("alias-dir-resolved-paths", alias, resolved_entries),
                      ("resolved-dir-alias-paths", real, aliased_entries),
                      ("relative-paths", real, relative_entries)]
            for label, receipt_dir, entries in passes:
                with self.subTest(case=label):
                    variant = copy.deepcopy(doc)
                    variant["retained_reports"] = entries
                    path = write_json(receipt_dir / "lane.json", variant)
                    self.assertEqual(arm.validate_receipt_file("lane", path)["status"], "passed")
            sibling = Path(base).resolve() / "sibling"
            sibling.mkdir()
            sibling_file = sibling / "x.junit.xml"
            data = b"sibling\n"
            sibling_file.write_bytes(data)
            with tempfile.TemporaryDirectory() as elsewhere:
                far = Path(elsewhere) / "far.junit.xml"
                far.write_bytes(data)
                link = real / "to-sibling.xml"
                os.symlink(sibling_file, link)
                for label, target in (("sibling", sibling_file), ("different-temp", far),
                                      ("symlink-out", link)):
                    with self.subTest(case=label):
                        variant = copy.deepcopy(doc)
                        variant["retained_reports"]["junit"] = {
                            "path": str(target), "sha256": arm.sha_bytes(data)}
                        path = write_json(real / "lane.json", variant)
                        self.assertRefused("receipt-path-escape",
                                           arm.validate_receipt_file, "lane", path)

    def test_ceiling_violations_rejected(self):
        for field, value in (("hosted_cost_proven", True), ("local_only", False),
                             ("source_match", False)):
            with self.subTest(field=field):
                doc, _path, directory = build("cost")
                doc["records"][field] = value
                path = rewrite("cost", doc, directory)
                self.assertRefused("receipt-ceiling-violated",
                                   arm.validate_receipt_file, "cost", path)
        for kind in ("fast", "lane", "cost"):
            with self.subTest(kind=kind, field="owner_state.unchanged"):
                doc, _path, directory = build(kind)
                owner_state_of(kind, doc)["owner_state"]["unchanged"] = False
                path = rewrite(kind, doc, directory)
                self.assertRefused("receipt-ceiling-violated",
                                   arm.validate_receipt_file, kind, path)
            with self.subTest(kind=kind, field="error"):
                doc, _path, directory = build(kind)
                doc["error"] = "boom"
                path = rewrite(kind, doc, directory)
                self.assertRefused("receipt-ceiling-violated",
                                   arm.validate_receipt_file, kind, path)

    def test_cost_recurses_into_lane_receipt(self):
        doc, _path, directory = build("cost")
        entry = doc["retained_reports"]["after"]["lane_receipt"]
        lane_path = Path(entry["path"])
        lane = json.loads(lane_path.read_bytes())
        lane["schema"] = SCHEMAS["fast"]
        write_json(lane_path, lane)
        data = lane_path.read_bytes()
        entry["sha256"], entry["size"] = arm.sha_bytes(data), len(data)
        path = rewrite("cost", doc, directory)
        self.assertRefused("receipt-wrong-schema", arm.validate_receipt_file, "cost", path)
        doc, path, _dir = build("cost")
        flip_one_byte(Path(doc["retained_reports"]["before"]["lane_receipt"]["path"]))
        self.assertRefused("stale-digest", arm.validate_receipt_file, "cost", path)

    def test_incomplete_retained_entry_rejected(self):
        for kind in ("lane", "fast", "cost"):
            for drop in ("sha256", "path"):
                with self.subTest(kind=kind, drop=drop):
                    doc, _path, directory = build(kind)
                    root = retained_root(kind, doc)
                    entry = root["junit"] if kind != "cost" else root["before"]["junit"]
                    del entry[drop]
                    path = rewrite(kind, doc, directory)
                    self.assertRefused("receipt-malformed", arm.validate_receipt_file, kind, path)

    def test_malformed_retained_shapes_rejected(self):
        for shape in ([], "x", None, [{"path": "a", "sha256": "0" * 64}]):
            with self.subTest(shape=shape):
                doc, _path, directory = build("lane")
                doc["retained_reports"]["junit"] = shape
                path = rewrite("lane", doc, directory)
                self.assertRefused("receipt-malformed", arm.validate_receipt_file, "lane", path)

    def test_empty_retained_reports_rejected(self):
        for kind in ("lane", "fast", "cost"):
            with self.subTest(kind=kind):
                doc, _path, directory = build(kind)
                target = doc["result"] if kind == "fast" else doc
                target["retained_reports"] = {}
                path = rewrite(kind, doc, directory)
                self.assertRefused("receipt-malformed", arm.validate_receipt_file, kind, path)
        for side in ("before", "after"):
            with self.subTest(empty_side=side):
                doc, _path, directory = build("cost")
                doc["retained_reports"][side] = {}
                path = rewrite("cost", doc, directory)
                self.assertRefused("receipt-malformed", arm.validate_receipt_file, "cost", path)

    def test_nested_lane_bytes_are_hashed_and_parsed_once(self):
        doc, path, _dir = build("cost")
        lane_paths = {Path(doc["retained_reports"][side]["lane_receipt"]["path"]).resolve()
                      for side in ("before", "after")}
        original = arm.read_regular_bytes

        def read_then_swap(target):
            data = original(target)
            if Path(target).resolve() in lane_paths:
                Path(target).write_bytes(b"{}")  # tamper after the digest-checked read
            return data

        with mock.patch.object(arm, "read_regular_bytes", side_effect=read_then_swap):
            summary = arm.validate_receipt_file("cost", path)
        self.assertEqual(summary["kind"], "cost")

    def test_nested_lane_applies_size_and_regular_file_checks(self):
        doc, _path, directory = build("cost")
        entry = doc["retained_reports"]["after"]["lane_receipt"]
        lane_path = Path(entry["path"])
        lane_path.write_bytes(b" " * (arm.MAX_REPORT_BYTES + 1))
        path = rewrite("cost", doc, directory)
        self.assertRefused("file-too-large", arm.validate_receipt_file, "cost", path)

    def test_nested_lane_keeps_the_outer_containment_root(self):
        doc, path, directory = build("cost")
        seen = []
        real = arm.validate_receipt

        def spy(kind, raw, receipt_dir, **kwargs):
            seen.append((kind, receipt_dir, kwargs.get("root_dir")))
            return real(kind, raw, receipt_dir, **kwargs)

        with mock.patch.object(arm, "validate_receipt", side_effect=spy):
            arm.validate_receipt_file("cost", path)
        nested = [item for item in seen if item[0] == "lane"]
        self.assertTrue(nested)
        for _kind, _dir, root_dir in nested:
            self.assertEqual(Path(root_dir).resolve(), directory.resolve())

    def test_validate_is_read_only_and_hermetic(self):
        _doc, path, directory = build("cost")
        listing = sorted(str(p.relative_to(directory)) for p in directory.rglob("*"))
        stamps = {p: p.stat().st_mtime_ns for p in directory.rglob("*") if p.is_file()}
        previous = Path.cwd()
        with tempfile.TemporaryDirectory() as elsewhere:
            os.chdir(elsewhere)
            try:
                with mock.patch.object(arm, "modules", side_effect=AssertionError("modules")), \
                        mock.patch.object(arm.subprocess, "run",
                                          side_effect=AssertionError("subprocess")), \
                        mock.patch.object(arm.subprocess, "Popen",
                                          side_effect=AssertionError("subprocess")):
                    arm.validate_receipt_file("cost", path)
            finally:
                os.chdir(previous)
        self.assertEqual(listing, sorted(str(p.relative_to(directory))
                                         for p in directory.rglob("*")))
        self.assertEqual(stamps, {p: p.stat().st_mtime_ns for p in stamps})

    def test_cli_exit_codes(self):
        doc, path, directory = build("fast")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = arm.main(["validate", "--kind", "fast", "--receipt", str(path)])
        self.assertEqual(code, 0, err.getvalue())
        self.assertEqual(len(out.getvalue().splitlines()), 1, out.getvalue())
        self.assertIn(arm.sha_bytes(path.read_bytes()), out.getvalue())
        Path(doc["result"]["retained_reports"]["junit"]["path"]).unlink()
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = arm.main(["validate", "--kind", "fast", "--receipt", str(path)])
        self.assertEqual(code, 0, err.getvalue())
        self.assertIn("retained-report-absent: junit", out.getvalue().splitlines())
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = arm.main(["validate", "--kind", "lane", "--receipt", str(path)])
        self.assertEqual(code, 2)
        self.assertTrue(err.getvalue().startswith("phase37-arm: refused validate:"),
                        err.getvalue())
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = arm.main(["validate", "--kind", "fast", "--receipt", str(path),
                             "--require-files"])
        self.assertEqual(code, 2)
        self.assertIn("retained-report-absent", err.getvalue())


if __name__ == "__main__":
    unittest.main()
