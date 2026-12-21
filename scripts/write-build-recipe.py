#!/usr/bin/env python3
"""Write the durable build recipe for one clean build.

Reads the source revision, clean state, compiler identity and flags, the pinned
image digest, the kit hash, and the source-only build identity CMake writes for
the configure, then writes ``contracts/build-recipe.txt`` in a fixed key order
and rewrites the manifest ``build_id`` to the same value. Refuses a dirty tree
and a build identity produced at another revision. The recorded identity is
source-only, so a Linux container build at the same revision reproduces it; the
built module's compiler-specific ``library_version`` is only a sanity check. No
network, no publication, and no second copy of the image digest: it is read from
``scripts/linux-lane.sh``.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import os
import platform
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

RECIPE_DOMAIN = "gamebloke-build-recipe-1"
RECIPE_KEYS = (
    "recipe_domain",
    "source_revision",
    "source_state",
    "dirty_diff_sha256",
    "host_class",
    "build_type",
    "compiler_id",
    "compiler_version",
    "c_flags",
    "c_flags_release",
    "image_index_digest",
    "kit_sha256",
    "build_id",
    "rebuild_command",
)
REBUILD_COMMAND = (
    "cmake --preset ci && cmake --build --preset ci --target "
    "gamebloke_libretro gamebloke-run")
DEFAULT_SOURCE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = "contracts/build-recipe.txt"
DEFAULT_MANIFEST = "contracts/workload-manifest.txt"
IMAGE_RE = re.compile(r"GBL_LINUX_IMAGE=[^\n]*@sha256:([0-9a-f]{64})")
BUILD_ID_RE = re.compile(r"^([^+]+)\+g([0-9a-f]{12})\.s([0-9a-f]{12})$")
ABS_PATH_RE = re.compile(
    r"(?:^|[\s=:,;(\[{'\"])(?:/|~(?=[/\\]|$)|\.[/\\]|[A-Za-z]:[\\/])")
TRAVERSAL_RE = re.compile(r"(?:^|[/\\])\.\.(?:[/\\]|$)")
# A path separator anywhere in a recipe field is a host path: the recipe is a
# tracked contract and carries no absolute, home, relative, or parent path.
PATH_SEPARATOR_RE = re.compile(r"[/\\]")


class RecipeError(Exception):
    """A stable refusal code and a human-readable detail."""

    def __init__(self, code: str, detail: str):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail


def refuse(code: str, detail: str) -> None:
    raise RecipeError(code, detail)


def git_text(source_root: Path, args: Sequence[str], label: str) -> str:
    try:
        completed = subprocess.run(
            ["git", "-C", str(source_root)] + list(args),
            capture_output=True, timeout=60.0, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        refuse(label, "git %s failed (%s)" %
               (args[0], exc.__class__.__name__))
    if completed.returncode != 0:
        refuse(label, "git %s exited %d" % (args[0], completed.returncode))
    return completed.stdout.decode("utf-8", "replace").strip()


def atomic_write(path: Path, data: bytes) -> None:
    temp = path.with_name(path.name + ".tmp-%d" % os.getpid())
    try:
        with open(temp, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    except OSError as exc:
        try:
            temp.unlink()
        except OSError:
            pass
        refuse("output-unwritable",
               "%s: %s" % (path.name, exc.__class__.__name__))


def source_state(source_root: Path) -> str:
    status = git_text(source_root, ["status", "--porcelain"],
                      "source-state-dirty")
    if status:
        refuse("source-state-dirty",
               "the source tree has uncommitted changes")
    return "clean"


def source_revision(source_root: Path) -> str:
    value = git_text(source_root, ["rev-parse", "HEAD"],
                     "source-revision-invalid")
    if not re.fullmatch(r"[0-9a-f]{40}", value):
        refuse("source-revision-invalid",
               "git rev-parse HEAD did not return 40 lowercase hex")
    return value


def image_digest(source_root: Path) -> str:
    path = source_root / "scripts" / "linux-lane.sh"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        refuse("image-digest-missing",
               "scripts/linux-lane.sh: %s" % exc.__class__.__name__)
    match = IMAGE_RE.search(text)
    if match is None:
        refuse("image-digest-missing",
               "scripts/linux-lane.sh has no pinned GBL_LINUX_IMAGE digest")
    return "sha256:" + match.group(1)


def kit_sha256(source_root: Path) -> str:
    path = source_root / "scripts" / "deck-qualification.py"
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        refuse("kit-missing",
               "scripts/deck-qualification.py: %s" % exc.__class__.__name__)


def load_kit(source_root: Path) -> Any:
    path = source_root / "scripts" / "deck-qualification.py"
    if not path.is_file():
        refuse("kit-missing", "scripts/deck-qualification.py is missing")
    spec = importlib.util.spec_from_file_location("deck_qualification", path)
    if spec is None or spec.loader is None:
        refuse("kit-unreadable", "scripts/deck-qualification.py cannot load")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_core_build_id(kit: Any, core: Path) -> str:
    """Read the module's compiler-specific build id through the kit's reader.

    This is a sanity check on the native build host: the recorded recipe
    identity is the source-only value CMake wrote (``read_source_build_id``).
    """
    return kit.core_library_version(core)


# The source-only identity CMake writes at configure time. It covers only the
# version and the tracked source files, so it is reproducible across hosts.
SOURCE_ID_RELATIVE = Path("generated") / "libretro-source-build-id.txt"


def read_source_build_id(build_dir: Path) -> str:
    """Read the source-only build identity from the configure output."""
    path = build_dir / SOURCE_ID_RELATIVE
    try:
        value = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        refuse("build-id-missing",
               "%s: %s" % (path.name, exc.__class__.__name__))
    if not re.fullmatch(r"[^+\s]+\+g[0-9a-f]{12}\.s[0-9a-f]{12}", value):
        refuse("recipe-build-id-stale",
               "the generated source build id is malformed")
    return value


def parse_build_id(build_id: str, revision: str) -> Dict[str, str]:
    if "nogit" in build_id:
        refuse("recipe-build-id-stale",
               "the module reports nogit; build it from a git checkout")
    match = BUILD_ID_RE.match(build_id)
    if match is None:
        refuse("recipe-build-id-stale",
               "the module build id is not version+g<12hex>.s<12hex>")
    version, embedded, fingerprint = match.groups()
    if not revision.startswith(embedded):
        refuse("recipe-build-id-stale",
               "the module revision %s is not a prefix of %s" %
               (embedded, revision))
    return {"version": version, "revision": embedded,
            "fingerprint": fingerprint}


def load_build_binding(source_root: Path, build_dir: Path) -> Dict[str, str]:
    gates = str(source_root / "tests" / "gates")
    if gates not in sys.path:
        sys.path.insert(0, gates)
    try:
        import phase70_measure
    except Exception as exc:  # pragma: no cover - import failure is fatal
        refuse("gate-import-failed",
               "phase70_measure: %s" % exc.__class__.__name__)
    try:
        return phase70_measure.build_binding(build_dir, "ci")
    except Exception as exc:
        code = getattr(exc, "code", None)
        if code:
            refuse(code, getattr(exc, "detail", str(exc)))
        refuse("build-binding-failed", str(exc))


def update_manifest(kit: Any, manifest_path: Path, build_id: str) -> str:
    try:
        text = manifest_path.read_text(encoding="utf-8")
    except OSError as exc:
        refuse("manifest-build-id-stale",
               "the manifest is missing (%s)" % exc.__class__.__name__)
    try:
        values = kit.parse_manifest(text)
    except Exception as exc:
        refuse("manifest-build-id-stale",
               "the manifest is malformed (%s)" %
               getattr(exc, "code", exc.__class__.__name__))
    values["build_id"] = build_id
    lines = ["%s=%s" % (key, values[key]) for key in kit.MANIFEST_KEYS]
    atomic_write(manifest_path, ("\n".join(lines) + "\n").encode("utf-8"))
    return kit.workload_identity_from_values(values)


def check_field_paths(fields: Dict[str, str]) -> None:
    for key, value in fields.items():
        if not value:
            continue
        if (PATH_SEPARATOR_RE.search(value) or ABS_PATH_RE.search(value)
                or TRAVERSAL_RE.search(value)):
            refuse("recipe-path", "%s carries a host path" % key)


def render_recipe(fields: Dict[str, str]) -> bytes:
    lines = ["%s=%s" % (key, fields[key]) for key in RECIPE_KEYS]
    return ("\n".join(lines) + "\n").encode("utf-8")


def write_recipe(args: argparse.Namespace) -> int:
    source_root = Path(args.source_root).resolve()
    build_dir = Path(args.build_dir).resolve()
    core = Path(args.core).resolve()
    out = Path(args.out)
    if not out.is_absolute():
        out = source_root / out
    manifest = Path(args.manifest)
    if not manifest.is_absolute():
        manifest = source_root / manifest

    state = source_state(source_root)
    revision = source_revision(source_root)
    binding = load_build_binding(source_root, build_dir)
    kit_hash = kit_sha256(source_root)
    kit = load_kit(source_root)
    core_build_id = read_core_build_id(kit, core)
    core_parsed = parse_build_id(core_build_id, revision)
    build_id = read_source_build_id(build_dir)
    source_parsed = parse_build_id(build_id, revision)
    if core_parsed["revision"] != source_parsed["revision"]:
        refuse("recipe-build-id-stale",
               "the module build id and the generated source id disagree")
    fields = {
        "recipe_domain": RECIPE_DOMAIN,
        "source_revision": revision,
        "source_state": state,
        "dirty_diff_sha256": "null",
        "host_class": platform.system().lower() + "-" + platform.machine(),
        "build_type": binding["type"],
        "compiler_id": binding["compiler_id"],
        "compiler_version": binding["compiler_version"],
        "c_flags": binding["c_flags"],
        "c_flags_release": binding["c_flags_release"],
        "image_index_digest": image_digest(source_root),
        "kit_sha256": kit_hash,
        "build_id": build_id,
        "rebuild_command": REBUILD_COMMAND,
    }
    check_field_paths(fields)
    workload_id = update_manifest(kit, manifest, build_id)
    atomic_write(out, render_recipe(fields))
    print("recipe: wrote %s" % out)
    print("workload_id=%s" % workload_id)
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--source-root", default=str(DEFAULT_SOURCE_ROOT))
    parser.add_argument("--build-dir", required=True)
    parser.add_argument("--core", required=True)
    parser.add_argument("--manifest", default=DEFAULT_MANIFEST)
    args = parser.parse_args(argv)
    try:
        return write_recipe(args)
    except RecipeError as exc:
        print("%s: %s" % (exc.code, exc.detail), file=sys.stderr)
        return 2
    except Exception as exc:  # kit.KitError and other named refusals
        code = getattr(exc, "code", None)
        if code:
            print("%s: %s" % (code, getattr(exc, "detail", str(exc))),
                  file=sys.stderr)
            return 2
        raise


if __name__ == "__main__":
    sys.exit(main())
