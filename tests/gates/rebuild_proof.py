#!/usr/bin/env python3
"""Prove a clean-checkout rebuild from the tracked build recipe.

Checks out the recipe's source revision in a temporary worktree, configures and
builds the module and runner, regenerates the 20-frame fixture from the tracked
lock and patch with ``STAGE=phase70-proof``, and compares the video and PCM
hashes to the pinned Phase 70 values. The rebuilt source-only build identity is
compared unconditionally: it covers only the version and the tracked source
files, so a Linux container build at the same revision reproduces it. A missing
ARM toolchain is a visible skip; a present toolchain that fails is a refusal. No
committed ``.so``/``.gba`` and no gitignored package is read.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

from phase43_profile import remove_worktree, run_process  # noqa: E402

PINNED_VIDEO = (
    "d019495a08497d0bd61e6b510b09a9b7558bb4e80641e8bcc740717df8cf78ac")
PINNED_PCM = (
    "9bb2b6bbcd4f1973592a2dc602fa9da25af47645f2f8370df8ed160cb3ec8852")
VIDEO_RE = re.compile(r"video_sha256=([0-9a-f]{64})")
PCM_RE = re.compile(r"pcm_sha256=([0-9a-f]{64})")
CONFIGURE_TIMEOUT = 600.0
BUILD_TIMEOUT = 900.0
BUILDER_TIMEOUT = 900.0


class ProofError(Exception):
    """A stable refusal code and a human-readable detail."""

    def __init__(self, code: str, detail: str):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail


def refuse(code: str, detail: str) -> None:
    raise ProofError(code, detail)


def load_kit(source_root: Path) -> Any:
    path = source_root / "scripts" / "deck-qualification.py"
    spec = importlib.util.spec_from_file_location("deck_qualification", path)
    if spec is None or spec.loader is None:
        refuse("recipe-invalid", "scripts/deck-qualification.py cannot load")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_proof_hashes(text: str) -> Tuple[str, str]:
    video = VIDEO_RE.search(text)
    pcm = PCM_RE.search(text)
    if video is None or pcm is None:
        refuse("rebuild-mismatch",
               "the builder did not print both 20-frame hashes")
    return video.group(1), pcm.group(1)


def check_proof_hashes(text: str) -> Tuple[str, str]:
    video, pcm = parse_proof_hashes(text)
    if video != PINNED_VIDEO:
        refuse("rebuild-mismatch",
               "the rebuilt video hash differs from the pinned hash")
    if pcm != PINNED_PCM:
        refuse("rebuild-mismatch",
               "the rebuilt PCM hash differs from the pinned hash")
    return video, pcm


# The source-only identity CMake writes at configure time. It covers only the
# version and the tracked source files, so it is reproducible across hosts.
SOURCE_ID_RELATIVE = Path("generated") / "libretro-source-build-id.txt"


def read_source_build_id(build_dir: Path) -> str:
    """Read the source-only identity the clean rebuild wrote at configure time."""
    path = build_dir / SOURCE_ID_RELATIVE
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        refuse("rebuild-mismatch",
               "the rebuilt source identity is missing (%s)" %
               exc.__class__.__name__)


def compare_build_id(recipe: Dict[str, str], rebuilt: str) -> bool:
    """Compare the source-only identity; it is host-independent by design."""
    if rebuilt != recipe["build_id"]:
        refuse("rebuild-mismatch",
               "the rebuilt source build id differs from the recipe build id")
    return True


def resolve_toolchain(toolchain_root: Optional[str],
                      allow_skip: bool) -> Optional[Path]:
    if toolchain_root:
        # Resolve against the caller's cwd, not the temporary worktree: the
        # proof runs the fixture builder from the worktree, so a relative
        # toolchain path would otherwise resolve inside the checkout.
        path = Path(toolchain_root).resolve()
        compiler = path / "bin" / "arm-none-eabi-gcc"
        if path.is_dir() and compiler.is_file():
            return path
    if allow_skip:
        print("SKIP phase74-rebuild toolchain-unavailable")
        return None
    refuse("toolchain-missing",
           "the locked ARM toolchain is absent; pass --toolchain-root")


def cleanup_worktree(root: Path, src: Path) -> Optional[str]:
    """Remove the temporary worktree; a failure is reported, never raised."""
    try:
        message = remove_worktree(root, src)
    except Exception as exc:  # noqa: BLE001 - cleanup must not replace the error
        message = "%s: %s" % (exc.__class__.__name__, exc)
    if message:
        print("WARN phase74-rebuild worktree-cleanup-failed: %s" % message,
              file=sys.stderr)
    return message


def find_module(build_dir: Path) -> Path:
    for name in ("gamebloke_libretro.so", "gamebloke_libretro.dylib"):
        candidate = build_dir / name
        if candidate.is_file():
            return candidate
    refuse("rebuild-mismatch", "the rebuilt module is missing")


def run_builder(worktree: Path, build_dir: Path, toolchain_root: Path,
                runner=run_process) -> str:
    argv = [
        "cmake",
        "-DBIN=%s" % build_dir,
        "-DMANIFEST=%s" % (worktree / "tests" / "fixtures" / "manifest.json"),
        "-DTOOLCHAIN_ROOT=%s" % toolchain_root,
        "-DSTAGE=phase70-proof",
        "-P", str(worktree / "tests" / "gates" / "homebrew_rkanoid.cmake"),
    ]
    code, text = runner(argv, worktree, BUILDER_TIMEOUT)
    if code != 0:
        refuse("rebuild-mismatch",
               "the fixture builder failed: %s" % text[-300:])
    return text


def verify_builder_result(text: str) -> Tuple[str, str]:
    return check_proof_hashes(text)


def run_proof(args: argparse.Namespace) -> int:
    source_root = Path(args.source_root).resolve()
    recipe_path = Path(args.recipe)
    if not recipe_path.is_absolute():
        recipe_path = source_root / recipe_path
    kit = load_kit(source_root)
    try:
        recipe = kit.verify_recipe(recipe_path, source_root)
    except Exception as exc:
        code = getattr(exc, "code", "recipe-invalid")
        refuse(code, getattr(exc, "detail", str(exc)))
    toolchain = resolve_toolchain(args.toolchain_root, args.allow_skip)
    if toolchain is None:
        return 0
    revision = recipe["source_revision"]
    code, text = run_process(
        ["git", "-C", str(source_root), "rev-parse", "--verify",
         revision + "^{commit}"], source_root, 60.0)
    if code != 0:
        refuse("rebuild-mismatch",
               "the recipe revision does not resolve in this checkout")

    if args.build_root:
        tmp_path = Path(args.build_root).resolve()
        tmp_path.mkdir(parents=True, exist_ok=True)
        temporary_root = False
    else:
        tmp_path = Path(tempfile.mkdtemp(prefix="gamebloke-phase74-rebuild-"))
        temporary_root = True
    src = tmp_path / "src"
    build = tmp_path / "build"
    added = False
    try:
        code, text = run_process(
            ["git", "-C", str(source_root), "worktree", "add", "--detach",
             str(src), revision], source_root, 300.0)
        if code != 0:
            refuse("rebuild-mismatch",
                   "git worktree add failed: %s" % text[-300:])
        added = True
        code, text = run_process(
            ["cmake", "--preset", "ci", "-B", str(build)], src,
            CONFIGURE_TIMEOUT)
        if code != 0:
            refuse("rebuild-mismatch",
                   "the clean-checkout configure failed: %s" % text[-300:])
        code, text = run_process(
            ["cmake", "--build", str(build), "--target",
             "gamebloke_libretro", "gamebloke-run"], src, BUILD_TIMEOUT)
        if code != 0:
            refuse("rebuild-mismatch",
                   "the clean-checkout build failed: %s" % text[-300:])
        find_module(build)
        rebuilt = read_source_build_id(build)
        compare_build_id(recipe, rebuilt)
        output = run_builder(src, build, toolchain)
        video, pcm = verify_builder_result(output)
        print("PASS phase74-rebuild source_revision=%s video_sha256=%s "
              "pcm_sha256=%s" % (revision, video, pcm))
        return 0
    finally:
        if added:
            cleanup_worktree(source_root, src)
        shutil.rmtree(build, ignore_errors=True)
        if temporary_root:
            shutil.rmtree(tmp_path, ignore_errors=True)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recipe", default="contracts/build-recipe.txt")
    parser.add_argument("--source-root", default=str(ROOT))
    parser.add_argument("--build-root", default=None)
    parser.add_argument("--toolchain-root", default=None)
    parser.add_argument("--allow-skip", action="store_true")
    args = parser.parse_args(argv)
    try:
        return run_proof(args)
    except ProofError as exc:
        print("%s: %s" % (exc.code, exc.detail), file=sys.stderr)
        return 2
    except Exception as exc:  # kit refusals and other named errors
        code = getattr(exc, "code", None)
        if code:
            print("%s: %s" % (code, getattr(exc, "detail", str(exc))),
                  file=sys.stderr)
            return 2
        raise


if __name__ == "__main__":
    sys.exit(main())
