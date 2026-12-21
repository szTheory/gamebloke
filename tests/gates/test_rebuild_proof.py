"""Hermetic controls for the Phase 74 build recipe and rebuild proof.

Every case uses temporary directories and stub commands. The recipe controls
build a throwaway git repository with a fake CMake cache and a patched core
version reader; no real build tree, runner, fixture, Docker, or network is used.
The rebuild-proof controls exercise the pure decision helpers with a stub
builder and never run a real build.
"""
from __future__ import annotations

import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "write-build-recipe.py"
KIT = ROOT / "scripts" / "deck-qualification.py"
GATES = ROOT / "tests" / "gates"
MANIFEST = ROOT / "contracts" / "workload-manifest.txt"
LANE = ROOT / "scripts" / "linux-lane.sh"
PINNED_VIDEO = (
    "d019495a08497d0bd61e6b510b09a9b7558bb4e80641e8bcc740717df8cf78ac")
PINNED_PCM = (
    "9bb2b6bbcd4f1973592a2dc602fa9da25af47645f2f8370df8ed160cb3ec8852")


def load_writer():
    spec = importlib.util.spec_from_file_location("write_build_recipe", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_kit():
    spec = importlib.util.spec_from_file_location("deck_qualification_recipe", KIT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


writer = load_writer()
kit = load_kit()

# The writer imports phase70_measure from the source root it is given. In these
# tests that is a throwaway repository, so purge the gate modules afterwards and
# let the real suite import its own copies.
GATE_MODULES = ("phase70_measure", "phase35_benchmark", "phase60_measure")


def purge_gate_modules() -> None:
    for name in GATE_MODULES:
        sys.modules.pop(name, None)


def run_writer(argv: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = writer.main(argv)
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo)] + list(args),
        capture_output=True, text=True, check=True).stdout.strip()


def copy_tree_file(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def make_repo(root: Path) -> Path:
    """A throwaway checkout with the kit, the lane script, and the manifest."""
    repo = root / "repo"
    repo.mkdir()
    copy_tree_file(KIT, repo / "scripts" / "deck-qualification.py")
    copy_tree_file(LANE, repo / "scripts" / "linux-lane.sh")
    for name in ("phase70_measure.py", "phase35_benchmark.py",
                 "phase60_measure.py"):
        copy_tree_file(GATES / name, repo / "tests" / "gates" / name)
    copy_tree_file(MANIFEST, repo / "contracts" / "workload-manifest.txt")
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=Gamebloke Test",
        "-c", "user.email=test@example.com",
        "commit", "-q", "-m", "fixture")
    return repo


def fake_cache(root: Path) -> Path:
    build = root / "build"
    build.mkdir()
    (build / "CMakeCache.txt").write_text(
        "CMAKE_BUILD_TYPE:STRING=Release\n"
        "CMAKE_C_COMPILER:FILEPATH=%s\n"
        "CMAKE_C_FLAGS:STRING=\n"
        "CMAKE_C_FLAGS_RELEASE:STRING=-O3 -DNDEBUG\n" % sys.executable)
    return build


def build_id_for(repo: Path) -> str:
    revision = git(repo, "rev-parse", "HEAD")
    return "0.3.0+g%s.s0123456789ab" % revision[:12]


def write_source_id(build: Path, build_id: str) -> None:
    """Write the source-only identity CMake emits at configure time."""
    generated = build / "generated"
    generated.mkdir(parents=True, exist_ok=True)
    (generated / "libretro-source-build-id.txt").write_text(build_id + "\n")


class RecipeWriterTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = make_repo(self.root)
        self.build = fake_cache(self.root)
        self.out = self.root / "recipe.txt"
        self.build_id = build_id_for(self.repo)
        write_source_id(self.build, self.build_id)
        self.original = writer.read_core_build_id
        writer.read_core_build_id = lambda loaded, core: self.build_id
        self.addCleanup(setattr, writer, "read_core_build_id", self.original)
        self.addCleanup(purge_gate_modules)

    def argv(self) -> List[str]:
        return ["--out", str(self.out), "--source-root", str(self.repo),
                "--build-dir", str(self.build), "--core", str(self.root / "core"),
                "--manifest", str(self.repo / "contracts" / "workload-manifest.txt")]

    def test_clean_tree_writes_the_recipe(self) -> None:
        code, out, err = run_writer(self.argv())
        self.assertEqual(code, 0, err)
        self.assertIn("workload_id=", out)
        text = self.out.read_text()
        keys = [line.split("=", 1)[0] for line in text.splitlines()]
        self.assertEqual(tuple(keys), kit.RECIPE_KEYS)
        values = kit.parse_recipe(text)
        self.assertEqual(values["recipe_domain"], kit.RECIPE_DOMAIN)
        self.assertEqual(values["source_state"], "clean")
        self.assertEqual(values["dirty_diff_sha256"], "null")
        self.assertEqual(values["source_revision"], git(self.repo, "rev-parse", "HEAD"))
        self.assertEqual(values["build_id"], self.build_id)
        self.assertEqual(values["rebuild_command"], kit.REBUILD_COMMAND)
        self.assertRegex(values["image_index_digest"], r"^sha256:[0-9a-f]{64}$")
        self.assertRegex(values["host_class"], r"^[a-z0-9]+-.+$")
        manifest = kit.parse_manifest(
            (self.repo / "contracts" / "workload-manifest.txt").read_text())
        self.assertEqual(manifest["build_id"], self.build_id)

    def test_dirty_tree_refused(self) -> None:
        with open(self.repo / "scripts" / "linux-lane.sh", "a") as handle:
            handle.write("# dirty\n")
        code, _, err = run_writer(self.argv())
        self.assertEqual(code, 2)
        self.assertIn("source-state-dirty", err)
        self.assertFalse(self.out.exists())

    def test_build_id_from_another_revision_refused(self) -> None:
        writer.read_core_build_id = lambda loaded, core: (
            "0.3.0+g000000000000.s0123456789ab")
        code, _, err = run_writer(self.argv())
        self.assertEqual(code, 2)
        self.assertIn("recipe-build-id-stale", err)

    def test_path_in_a_field_refused(self) -> None:
        original = writer.load_build_binding
        writer.load_build_binding = lambda repo, build: {
            "type": "Release", "compiler_id": "clang",
            "compiler_version": "17.0.0", "c_flags": "-I/opt/toolchain/include",
            "c_flags_release": "-O3 -DNDEBUG"}
        self.addCleanup(setattr, writer, "load_build_binding", original)
        code, _, err = run_writer(self.argv())
        self.assertEqual(code, 2)
        self.assertIn("recipe-path", err)


class RecipeVerifyTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = make_repo(self.root)
        self.build = fake_cache(self.root)
        self.out = self.root / "recipe.txt"
        self.build_id = build_id_for(self.repo)
        write_source_id(self.build, self.build_id)
        self.original = writer.read_core_build_id
        writer.read_core_build_id = lambda loaded, core: self.build_id
        self.addCleanup(setattr, writer, "read_core_build_id", self.original)
        self.addCleanup(purge_gate_modules)
        code, _, err = run_writer([
            "--out", str(self.out), "--source-root", str(self.repo),
            "--build-dir", str(self.build), "--core", str(self.root / "core"),
            "--manifest",
            str(self.repo / "contracts" / "workload-manifest.txt")])
        self.assertEqual(code, 0, err)

    def verify(self, recipe: Optional[Path] = None,
               manifest: Optional[Path] = None) -> Dict[str, str]:
        target = manifest or (self.repo / "contracts" / "workload-manifest.txt")
        return kit.verify_recipe(recipe or self.out, self.repo, target)

    def test_round_trip_is_valid(self) -> None:
        values = self.verify()
        self.assertEqual(values["build_id"], self.build_id)
        self.assertEqual(values["source_revision"],
                         git(self.repo, "rev-parse", "HEAD"))

    def test_reordered_recipe_refused(self) -> None:
        lines = self.out.read_text().splitlines()
        lines[0], lines[1] = lines[1], lines[0]
        self.out.write_text("\n".join(lines) + "\n")
        with self.assertRaises(kit.KitError) as caught:
            self.verify()
        self.assertEqual(caught.exception.code, "recipe-order")

    def test_changed_image_digest_refused(self) -> None:
        lane = self.repo / "scripts" / "linux-lane.sh"
        lane.write_text(lane.read_text().replace(
            "6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c",
            "0" * 64))
        with self.assertRaises(kit.KitError) as caught:
            self.verify()
        self.assertEqual(caught.exception.code, "recipe-image-stale")

    def test_changed_kit_hash_refused(self) -> None:
        text = self.out.read_text()
        lines = []
        for line in text.splitlines():
            if line.startswith("kit_sha256="):
                lines.append("kit_sha256=" + "0" * 64)
            else:
                lines.append(line)
        self.out.write_text("\n".join(lines) + "\n")
        with self.assertRaises(kit.KitError) as caught:
            self.verify()
        self.assertEqual(caught.exception.code, "recipe-kit-stale")

    def test_manifest_build_id_mismatch_refused(self) -> None:
        other = self.root / "other-manifest.txt"
        text = (self.repo / "contracts" / "workload-manifest.txt").read_text()
        other.write_text(text.replace(self.build_id,
                                      "0.3.0+g000000000000.s0123456789ab"))
        with self.assertRaises(kit.KitError) as caught:
            self.verify(manifest=other)
        self.assertEqual(caught.exception.code, "recipe-manifest-mismatch")

    def test_short_revision_refused(self) -> None:
        text = self.out.read_text()
        lines = []
        for line in text.splitlines():
            if line.startswith("source_revision="):
                lines.append("source_revision=" + "a" * 12)
            else:
                lines.append(line)
        self.out.write_text("\n".join(lines) + "\n")
        with self.assertRaises(kit.KitError) as caught:
            self.verify()
        self.assertEqual(caught.exception.code, "recipe-revision-missing")


PROOF = GATES / "rebuild_proof.py"


def load_proof():
    spec = importlib.util.spec_from_file_location("rebuild_proof", PROOF)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RebuildProofTest(unittest.TestCase):
    def setUp(self) -> None:
        self.proof = load_proof()

    def test_recipe_parser_is_the_kit_parser(self) -> None:
        loaded = self.proof.load_kit(ROOT)
        text = (ROOT / "contracts" / "build-recipe.txt").read_text()
        values = loaded.parse_recipe(text)
        self.assertEqual(tuple(values), loaded.RECIPE_KEYS)
        lines = text.splitlines()
        lines[0], lines[1] = lines[1], lines[0]
        with self.assertRaises(loaded.KitError) as caught:
            loaded.parse_recipe("\n".join(lines) + "\n")
        self.assertEqual(caught.exception.code, "recipe-order")

    def test_source_identity_must_match(self) -> None:
        # The source-only identity is host-independent, so it is compared
        # unconditionally.
        recipe = {"build_id": "0.3.0+g0123456789ab.s0123456789ab"}
        self.assertTrue(self.proof.compare_build_id(recipe, recipe["build_id"]))
        with self.assertRaises(self.proof.ProofError) as caught:
            self.proof.compare_build_id(recipe, "0.3.0+gffffffffffff.s0123456789ab")
        self.assertEqual(caught.exception.code, "rebuild-mismatch")

    def test_missing_source_identity_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(self.proof.ProofError) as caught:
                self.proof.read_source_build_id(Path(tmp) / "no-build")
        self.assertEqual(caught.exception.code, "rebuild-mismatch")

    def test_pinned_hashes_pass(self) -> None:
        text = ("homebrew-rkanoid: phase70-proof frames=20 "
                "video_sha256=%s pcm_sha256=%s" % (PINNED_VIDEO, PINNED_PCM))
        self.assertEqual(self.proof.check_proof_hashes(text),
                         (PINNED_VIDEO, PINNED_PCM))

    def test_stub_builder_with_a_changed_video_hash_refused(self) -> None:
        original = self.proof.run_builder
        self.proof.run_builder = lambda *_args, **_kwargs: (
            "homebrew-rkanoid: phase70-proof frames=20 "
            "video_sha256=%s pcm_sha256=%s" % ("0" * 64, PINNED_PCM))
        self.addCleanup(setattr, self.proof, "run_builder", original)
        output = self.proof.run_builder(Path("worktree"), Path("build"),
                                        Path("toolchain"))
        with self.assertRaises(self.proof.ProofError) as caught:
            self.proof.verify_builder_result(output)
        self.assertEqual(caught.exception.code, "rebuild-mismatch")

    def test_missing_hashes_refused(self) -> None:
        with self.assertRaises(self.proof.ProofError) as caught:
            self.proof.check_proof_hashes("homebrew-rkanoid: phase70-proof")
        self.assertEqual(caught.exception.code, "rebuild-mismatch")

    def test_toolchain_absent_is_a_visible_skip(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            toolchain = self.proof.resolve_toolchain(None, allow_skip=True)
        self.assertIsNone(toolchain)
        self.assertIn("SKIP phase74-rebuild toolchain-unavailable",
                      out.getvalue())

    def test_toolchain_absent_without_allow_skip_refused(self) -> None:
        with self.assertRaises(self.proof.ProofError) as caught:
            self.proof.resolve_toolchain(None, allow_skip=False)
        self.assertEqual(caught.exception.code, "toolchain-missing")

    def test_cleanup_never_raises(self) -> None:
        original = self.proof.remove_worktree
        self.proof.remove_worktree = lambda *_args, **_kwargs: (
            _ for _ in ()).throw(RuntimeError("cleanup boom"))
        self.addCleanup(setattr, self.proof, "remove_worktree", original)
        err = io.StringIO()
        with redirect_stderr(err):
            message = self.proof.cleanup_worktree(Path("root"), Path("src"))
        self.assertIn("cleanup boom", message)
        self.assertIn("WARN phase74-rebuild worktree-cleanup-failed",
                      err.getvalue())

    def test_cleanup_reports_a_failed_removal(self) -> None:
        original = self.proof.remove_worktree
        self.proof.remove_worktree = lambda *_args, **_kwargs: "worktree remove exit 1"
        self.addCleanup(setattr, self.proof, "remove_worktree", original)
        err = io.StringIO()
        with redirect_stderr(err):
            message = self.proof.cleanup_worktree(Path("root"), Path("src"))
        self.assertEqual(message, "worktree remove exit 1")
        self.assertIn("worktree remove exit 1", err.getvalue())


if __name__ == "__main__":
    unittest.main()
