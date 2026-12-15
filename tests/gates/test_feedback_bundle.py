"""Hermetic tests for the Phase 57 allowlist-only feedback bundle gate.

The tests drive the real scripts/feedback-bundle.sh with synthetic inputs in a
temporary directory under the repository build tree. Every sensitive literal is
assembled at runtime from fragments, so this tracked source stays hygiene-clean.
No private content, network, Docker or host runner is needed.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "feedback-bundle.sh"
DOC = REPO_ROOT / "docs" / "feedback.md"
BUILD_ROOT = REPO_ROOT / "build"

BUNDLE_FILES = (
    "README.txt",
    "manifest.txt",
    "build-info.txt",
    "core.txt",
    "options.txt",
    "platform.txt",
    "last-stop.txt",
    "retroarch.log",
)

REFUSED_EXTENSIONS = (
    ".gba", ".agb", ".bin", ".sav", ".srm", ".dsv", ".state", ".st",
    ".png", ".jpg", ".jpeg", ".bmp", ".webp", ".mp4", ".webm",
)

# Built at runtime so the tracked source contains no contiguous home path,
# email address, credential shape, content file name or private-key header.
HOME_PATH = "/" + "Users" + "/" + "owner"
EMAIL = "player" + "@" + "example" + "." + "com"
CREDENTIAL = "gh" + "p_" + "A" * 36
CONTENT_NAME = "commercial" + "." + "g" + "ba"
PEM_HEADER = "-----BEGIN " + "PRIVATE KEY-----"

PLANTED = {
    "home": HOME_PATH,
    "email": EMAIL,
    "credential": CREDENTIAL,
    "content": CONTENT_NAME,
}

CORE_INFO = (
    'display_name = "Gamebloke"\n'
    'corename = "Gamebloke"\n'
    'categories = "Emulator"\n'
    'supported_extensions = "gba"\n'
    'display_version = "0.2.0-alpha.1"\n'
)

CORE_ONLY = (
    'display_name = "Gamebloke"\n'
    'corename = "Gamebloke"\n'
    'display_version = "0.2.0-alpha.1"\n'
)

OLD_STOP = "[INFO] Gamebloke guest stopped (old-marker run=9)."


def find_planted(data: bytes) -> list[str]:
    """Return the planted values present in data. Non-vacuous by construction."""
    return sorted(name for name, value in PLANTED.items() if value.encode() in data)


class BundleCase(unittest.TestCase):
    def setUp(self) -> None:
        BUILD_ROOT.mkdir(parents=True, exist_ok=True)
        self.tmp = Path(tempfile.mkdtemp(prefix="feedback-bundle-", dir=BUILD_ROOT))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.work = self.tmp / "work"
        self.work.mkdir()
        self.out = self.tmp / "bundle"

        self.build_info = self.work / "BUILD-INFO.txt"
        self.build_info.write_text(
            "version=0.2.0-alpha.1\nsource_revision=" + "a" * 40 + "\n",
            encoding="utf-8")

        self.core_info = self.work / "gamebloke_libretro.info"
        self.core_info.write_text(CORE_INFO, encoding="utf-8")

        self.stop_line = (
            "[INFO] Gamebloke guest stopped (run=0 home=" + HOME_PATH
            + "/private email=" + EMAIL + " key=" + CREDENTIAL
            + " rom=" + HOME_PATH + "/roms/" + CONTENT_NAME + ")."
        )
        self.log_text = (
            "[INFO] RetroArch 1.19.0\n"
            + OLD_STOP + "\n"
            + self.stop_line + "\n"
            "[INFO] after\n"
        )
        self.log = self.work / "retroarch.log"
        self.log.write_text(self.log_text, encoding="utf-8")

    def run_bundle(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["sh", str(SCRIPT), "--output", str(self.out),
             "--build-info", str(self.build_info), *args],
            cwd=self.work, capture_output=True, text=True, check=False)

    def run_raw(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["sh", str(SCRIPT), *args],
            cwd=self.work, capture_output=True, text=True, check=False)

    def assert_no_secret_output(self, result: subprocess.CompletedProcess[str]) -> None:
        leaked = find_planted((result.stdout + result.stderr).encode())
        self.assertEqual(leaked, [], "a planted value reached stdout/stderr")

    def bundle_files(self) -> dict[str, bytes]:
        return {path.name: path.read_bytes() for path in self.out.iterdir()}


class PositiveBundleTests(BundleCase):
    def test_positive_bundle(self) -> None:
        result = self.run_bundle(
            "--core-info", str(self.core_info), "--log", str(self.log),
            "--option", "gamebloke_foo=bar", "--option", "gamebloke_baz=qux")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_no_secret_output(result)

        files = self.bundle_files()
        self.assertEqual(set(files), set(BUNDLE_FILES))
        for path in self.out.iterdir():
            self.assertTrue(path.is_file(), path.name)
            self.assertFalse(path.is_symlink(), path.name)

        self.assertEqual(files["build-info.txt"],
                         self.build_info.read_bytes())
        self.assertEqual(files["core.txt"].decode(), CORE_ONLY)
        self.assertEqual(files["options.txt"].decode(),
                         "gamebloke_baz=qux\ngamebloke_foo=bar\n")
        self.assertRegex(files["platform.txt"].decode(),
                         r"^os=\S+ arch=\S+\n$")
        self.assertIn(b"diagnostic only", files["README.txt"])

        last_stop = files["last-stop.txt"].decode()
        self.assertIn("run=0", last_stop)
        self.assertNotIn("old-marker", last_stop)
        for marker in ("[user]", "[email]", "[redacted]", "[content]"):
            self.assertIn(marker, last_stop)

        log = files["retroarch.log"].decode()
        self.assertIn(OLD_STOP, log)
        self.assertIn("[INFO] after", log)
        self.assertEqual(len(log.splitlines()), len(self.log_text.splitlines()))

        for name, data in files.items():
            self.assertEqual(find_planted(data), [], name)

    def test_manifest_lists_sizes_without_paths(self) -> None:
        result = self.run_bundle("--log", str(self.log))
        self.assertEqual(result.returncode, 0, result.stderr)
        files = self.bundle_files()
        entries = {}
        for line in files["manifest.txt"].decode().splitlines():
            name, size = line.split(" ")
            self.assertNotIn("/", name)
            entries[name] = int(size)
        expected = {"README.txt", "build-info.txt", "core.txt", "options.txt",
                    "platform.txt", "last-stop.txt", "retroarch.log"}
        self.assertEqual(set(entries), expected)
        for name, size in entries.items():
            self.assertEqual(size, len(files[name]), name)

    def test_no_log_uses_placeholders(self) -> None:
        result = self.run_bundle()
        self.assertEqual(result.returncode, 0, result.stderr)
        files = self.bundle_files()
        self.assertNotIn("retroarch.log", files)
        self.assertEqual(files["last-stop.txt"].decode(), "last_stop=none\n")
        self.assertEqual(files["core.txt"].decode(), "core=not-provided\n")
        self.assertEqual(files["options.txt"].decode(), "options=none\n")
        self.assertNotIn("retroarch.log", files["manifest.txt"].decode())


class ProgressReportTests(BundleCase):
    LINES = (
        "[INFO] Gamebloke progress: class=guest-stall scope=within-bound "
        "window_frames=600 guest_frames=601 guest_cycles=168818489",
        "[INFO] Gamebloke progress: published=601 unsampled=0 new_content=0 "
        "black_onset=4 final_uniform=true final_uniform_since=4 "
        "static_possible=false long_load_not_excluded=true "
        "bad_video_mode=false invalid_mask=0 audio_tearing=unmeasured",
        "[INFO] Gamebloke progress: sustained_blank.min_frames=300 "
        "sustained_blank.reached=true sustained_blank.onset_frame=4 "
        "sustained_blank.onset_frame_absolute=10 "
        "sustained_blank.new_content_after=0",
    )

    def test_progress_lines_survive_the_bundle(self) -> None:
        self.log.write_text("".join(f"{line}\n" for line in self.LINES),
                            encoding="utf-8")
        result = self.run_bundle("--log", str(self.log),
                                 "--option", "gamebloke_progress=enabled")
        self.assertEqual(result.returncode, 0, result.stderr)
        files = self.bundle_files()
        bundled = files["retroarch.log"].decode().splitlines()
        self.assertEqual(bundled, list(self.LINES))
        self.assertIn("gamebloke_progress=enabled",
                      files["options.txt"].decode().splitlines())


class RedactionControlTests(BundleCase):
    def test_scanner_finds_planted_values_in_raw_input(self) -> None:
        # Negative control: the scanner must be able to see every planted value,
        # or the absence assertions below would pass vacuously.
        self.assertEqual(find_planted(self.log.read_bytes()),
                         sorted(PLANTED))

    def test_scanner_finds_no_planted_value_in_bundle(self) -> None:
        result = self.run_bundle("--log", str(self.log))
        self.assertEqual(result.returncode, 0, result.stderr)
        for name, data in self.bundle_files().items():
            self.assertEqual(find_planted(data), [], name)

    def test_markers_replace_every_planted_shape(self) -> None:
        result = self.run_bundle("--log", str(self.log))
        self.assertEqual(result.returncode, 0, result.stderr)
        last_stop = (self.out / "last-stop.txt").read_text(encoding="utf-8")
        self.assertIn("[user]", last_stop)
        self.assertIn("[email]", last_stop)
        self.assertIn("[redacted]", last_stop)
        self.assertIn("[content]", last_stop)
        self.assertNotIn("owner", last_stop)
        self.assertNotIn("commercial", last_stop)


class RefusalTests(BundleCase):
    def base_args(self) -> tuple[str, ...]:
        return ("--output", str(self.out), "--build-info", str(self.build_info))

    def refuse(self, code: str, *args: str) -> subprocess.CompletedProcess[str]:
        result = self.run_raw(*args)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("feedback-bundle: %s: " % code, result.stderr)
        self.assertEqual(len(result.stderr.splitlines()), 1, result.stderr)
        self.assert_no_secret_output(result)
        return result

    def test_refused_extensions(self) -> None:
        for ext in REFUSED_EXTENSIONS:
            with self.subTest(ext=ext):
                payload = self.work / ("payload" + ext)
                payload.write_text("not content\n", encoding="utf-8")
                self.refuse("refused-extension", *self.base_args(),
                            "--log", str(payload))
                self.assertFalse(self.out.exists(), ext)

    def test_wrong_build_info_basename(self) -> None:
        other = self.work / "build-info.txt"
        other.write_text("version=1\n", encoding="utf-8")
        self.refuse("refused-basename", "--output", str(self.out),
                    "--build-info", str(other))
        self.assertFalse(self.out.exists())

    def test_wrong_core_info_basename(self) -> None:
        other = self.work / "core.info"
        other.write_text(CORE_INFO, encoding="utf-8")
        self.refuse("refused-basename", *self.base_args(),
                    "--core-info", str(other))
        self.assertFalse(self.out.exists())

    def test_missing_input(self) -> None:
        self.refuse("input-missing", "--output", str(self.out),
                    "--build-info", str(self.work / "missing" / "BUILD-INFO.txt"))
        self.assertFalse(self.out.exists())

    def test_directory_input_is_not_regular(self) -> None:
        logs = self.work / "logs"
        logs.mkdir()
        self.refuse("input-not-regular", *self.base_args(), "--log", str(logs))
        self.assertFalse(self.out.exists())

    def test_symlinked_input(self) -> None:
        sub = self.work / "sub"
        sub.mkdir()
        link = sub / "BUILD-INFO.txt"
        os.symlink(self.build_info, link)
        self.refuse("input-symlink", "--output", str(self.out),
                    "--build-info", str(link))
        self.assertFalse(self.out.exists())

    def test_log_outside_allowed_directories(self) -> None:
        outside = self.tmp / "outside"
        outside.mkdir()
        log = outside / "retroarch.log"
        log.write_text(self.log_text, encoding="utf-8")
        self.refuse("refused-outside-allowed", *self.base_args(),
                    "--log", str(log))
        self.assertFalse(self.out.exists())

    def test_allow_dir_permits_outside_log(self) -> None:
        outside = self.tmp / "outside"
        outside.mkdir()
        log = outside / "retroarch.log"
        log.write_text(self.log_text, encoding="utf-8")
        result = self.run_raw(*self.base_args(), "--log", str(log),
                              "--allow-dir", str(outside))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.out / "retroarch.log").is_file())

    def test_oversized_log(self) -> None:
        big = self.work / "big.log"
        big.write_bytes(b"A" * (1024 * 1024 + 1))
        self.refuse("refused-too-large", *self.base_args(), "--log", str(big))
        self.assertFalse(self.out.exists())

    def test_private_key_log(self) -> None:
        pem = self.work / "pem.log"
        pem.write_text(PEM_HEADER + "\n" + "A" * 40 + "\n", encoding="utf-8")
        self.refuse("refused-credential", *self.base_args(), "--log", str(pem))
        self.assertFalse(self.out.exists())

    def test_non_empty_output(self) -> None:
        self.out.mkdir()
        keep = self.out / "keep.txt"
        keep.write_text("keep\n", encoding="utf-8")
        self.refuse("output-not-empty", *self.base_args(), "--log", str(self.log))
        self.assertEqual([path.name for path in self.out.iterdir()], ["keep.txt"])
        self.assertEqual(keep.read_text(encoding="utf-8"), "keep\n")

    def test_symlinked_output(self) -> None:
        real = self.tmp / "realout"
        real.mkdir()
        os.symlink(real, self.out)
        self.refuse("write-failed", *self.base_args())
        self.assertTrue(self.out.is_symlink())
        self.assertEqual(list(real.iterdir()), [])

    def test_unknown_option_is_usage(self) -> None:
        result = self.refuse("usage", *self.base_args(), "--bogus")
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.out.exists())

    def test_missing_option_value_is_usage(self) -> None:
        result = self.refuse("usage", "--output")
        self.assertEqual(result.returncode, 2)

    def test_invalid_option_name_is_usage(self) -> None:
        result = self.refuse("usage", *self.base_args(),
                             "--option", "Bad=value")
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.out.exists())

    def test_invalid_option_value_is_usage(self) -> None:
        result = self.refuse("usage", *self.base_args(),
                             "--option", "gamebloke_x=a b")
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.out.exists())


class DocumentationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.text = DOC.read_text(encoding="utf-8")

    def test_names_every_bundle_file(self) -> None:
        for name in BUNDLE_FILES:
            self.assertIn(name, self.text, name)

    def test_names_every_refused_extension(self) -> None:
        for ext in REFUSED_EXTENSIONS:
            pattern = (r"(?<![A-Za-z0-9_.])" + re.escape(ext)
                       + r"(?![A-Za-z0-9_])")
            self.assertRegex(self.text, pattern, ext)

    def test_contains_usage_line(self) -> None:
        self.assertIn("sh scripts/feedback-bundle.sh", self.text)

    def test_contains_residual_risk_and_evidence_ceiling(self) -> None:
        flat = " ".join(self.text.lower().split())
        self.assertIn("review the bundle before sharing it", flat)
        self.assertIn(
            "no compatibility, accuracy, playability, real-time, or "
            "presentation claim", flat)

    def test_contains_no_home_path_or_email(self) -> None:
        self.assertNotRegex(self.text, r"/(Users|home)/[A-Za-z0-9._-]+")
        self.assertNotRegex(self.text,
                            r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}")


if __name__ == "__main__":
    unittest.main()
