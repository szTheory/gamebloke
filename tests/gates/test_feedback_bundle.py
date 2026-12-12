"""Hermetic tests for the Phase 57 allowlist-only feedback bundle gate.

The tests drive the real scripts/feedback-bundle.sh with synthetic inputs in a
temporary directory under the repository build tree. Every sensitive literal is
assembled at runtime from fragments, so this tracked source stays hygiene-clean.
No private content, network, Docker or host runner is needed.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "feedback-bundle.sh"
BUILD_ROOT = REPO_ROOT / "build"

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
        self.assertEqual(
            set(files),
            {"README.txt", "manifest.txt", "build-info.txt", "core.txt",
             "options.txt", "platform.txt", "last-stop.txt", "retroarch.log"})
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


if __name__ == "__main__":
    unittest.main()
