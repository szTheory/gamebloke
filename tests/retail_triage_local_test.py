#!/usr/bin/env python3
"""Generated-only controls for the private Phase 24 runner boundary."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify-retail-triage-local.py"
sys.dont_write_bytecode = True
SPEC = importlib.util.spec_from_file_location("retail_triage_local", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise SystemExit("retail-triage-local: helper-load-failed")
retail = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = retail
SPEC.loader.exec_module(retail)


class TestFailure(Exception):
    pass


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise TestFailure(reason)


def generated_image() -> tuple[bytes, str, str]:
    image = bytearray(256)
    # ARM B . at 0x08000000. The logo window is original deterministic data.
    image[0:4] = bytes.fromhex("feffffea")
    image[4:0xA0] = bytes((index * 37 + 11) & 0xFF for index in range(156))
    title = b"GBL LOCAL TST"
    title = title[:12].ljust(12, b" ")
    game_code = b"TST0"
    image[0xA0:0xAC] = title
    image[0xAC:0xB0] = game_code
    image[0xBC] = 0
    image[0xBD] = (-sum(image[0xA0:0xBD]) - 0x19) & 0xFF
    return bytes(image), title.hex(), game_code.hex()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def generated_workspace(build_dir: Path, runner_path: Path) -> tuple[Path, str]:
    """Create fresh source-built control metadata under ignored build output."""
    workspace = Path(tempfile.mkdtemp(prefix="retail-controls-", dir=build_dir))
    os.chmod(workspace, 0o700)
    private_root = workspace / "private"
    private_root.mkdir(mode=0o700)
    image, title_hex, game_code_hex = generated_image()
    input_data = b"0 0\n"
    image_path = private_root / "images" / "tracer.gba"
    input_path = private_root / "inputs" / "neutral.txt"
    image_path.parent.mkdir(mode=0o700)
    input_path.parent.mkdir(mode=0o700)
    image_path.write_bytes(image)
    input_path.write_bytes(input_data)
    os.chmod(image_path, 0o600)
    os.chmod(input_path, 0o600)
    logo_sha = hashlib.sha256(image[4:0xA0]).hexdigest()
    build_binding = retail._build_binding(ROOT, runner_path.resolve())
    profile_sha = hashlib.sha256((ROOT / "profiles/agb.json").read_bytes()).hexdigest()
    manifest = {
        "schema": "gamebloke.retail-probe/1",
        "build": build_binding,
        "profile": {
            "path": "profiles/agb.json",
            "sha256": profile_sha,
            "id": "agb",
            "profile_version": 16,
            "boot": "direct-start",
            "bios_provider": "none",
            "cart": {"kind": "rom-only"},
        },
        "output_root": "attempts",
        "cases": [
            {
                "id": "tracer",
                "title": "Generated local tracer",
                "region": "USA",
                "revision": 0,
                "backup_device": "unknown",
                "source": {
                    "kind": "generated-for-local-test",
                    "reference": "phase24-original-control",
                    "revision": "generated-1",
                    "permitted_use": ["local-test-only"],
                },
                "image_path": "images/tracer.gba",
                "image_sha256": hashlib.sha256(image).hexdigest(),
                "header": {
                    "title_hex": title_hex,
                    "game_code_hex": game_code_hex,
                    "revision": 0,
                },
                "input_path": "inputs/neutral.txt",
                "input_sha256": hashlib.sha256(input_data).hexdigest(),
                "cycle_budget": "4096",
            }
        ],
    }
    manifest_path = private_root / "manifest.json"
    write_json(manifest_path, manifest)
    return manifest_path, logo_sha


def run_tracer(runner_path: Path, build_dir: Path) -> dict[str, Any]:
    manifest_path, logo_sha = generated_workspace(build_dir, runner_path)
    private_root = manifest_path.parent
    workspace = private_root.parent
    sentinel = workspace / "runner-started"
    metadata = retail._preflight(
        manifest_path,
        repo_root=ROOT,
        private_root=private_root,
        selected_case_id="tracer",
        test_logo_sha256=logo_sha,
        test_mode=True,
    )
    require(not sentinel.exists(), "metadata-preflight-started-runner")
    require(metadata.selected_case is not None, "metadata-preflight-not-admitted")
    receipt = retail._test_run_case(
        manifest_path,
        repo_root=ROOT,
        private_root=private_root,
        case_id="tracer",
        logo_sha256=logo_sha,
        spawn_sentinel=sentinel,
        watchdog_seconds=8.0,
    )
    require(sentinel.is_file(), "valid-input-did-not-reach-runner")
    native = receipt.get("runner")
    require(isinstance(native, dict), "real-runner-result-missing")
    require(receipt["wrapper"]["status"] == "TIMEOUT",
            "generated-run-status-" + str(receipt["wrapper"]["status"])
            + ":" + str(receipt["wrapper"]["reason"])
            + ":" + ",".join(receipt["wrapper"]["validation_errors"])
            + ":native=" + str(native.get("status")) + "/"
            + str(native.get("reason")) + "/" + str(native.get("termination")))
    require(native.get("status") == "TIMEOUT", "native-cycle-timeout-missing")
    require(native.get("reason") == "cycle-budget", "native-timeout-reason-mismatch")
    require(native.get("termination") == "timeout", "native-termination-mismatch")
    require(native.get("fixture", {}).get("ran") is True, "generated-content-not-run")
    require(native.get("fixture", {}).get("rom_sha256") == hashlib.sha256(
        (private_root / "images/tracer.gba").read_bytes()
    ).hexdigest(), "actual-image-digest-mismatch")
    timeline = native.get("claim", {}).get("input_timeline", {})
    require(timeline.get("kind") == "script", "input-timeline-not-bound")
    require(timeline.get("sha256") == metadata.canonical_input_sha256,
            "canonical-timeline-digest-mismatch")
    time_doc = native.get("time", {})
    cycles = int(time_doc.get("cycles", "0"))
    instructions = int(time_doc.get("instructions", "0"))
    require(cycles > 0 and cycles <= 4096, "guest-progress-outside-bound")
    require(instructions > 0, "instruction-progress-missing")
    receipt_path = Path(receipt["private_receipt_path"])
    require(receipt_path.is_file(), "private-receipt-missing")
    require(stat.S_IMODE(receipt_path.stat().st_mode) == 0o600,
            "private-receipt-permissions-not-restricted")
    return receipt


def main(argv: list[str]) -> int:
    import argparse

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--runner", required=True)
    parser.add_argument("--case", required=True)
    args = parser.parse_args(argv)
    runner_path = Path(args.runner).resolve()
    build_dir = ROOT / "build" / "phase24-retail"
    workspaces_before = {path.resolve() for path in build_dir.glob("retail-controls-*")}
    try:
        require(runner_path == build_dir / "gamebloke-run", "unexpected-runner-location")
        require(runner_path.is_file(), "runner-missing")
        if args.case == "tracer":
            run_tracer(runner_path, build_dir)
        else:
            raise TestFailure("unknown-test-case")
    except Exception as error:
        # Error text may contain paths; never echo it from this local-only test.
        reason = error.code if isinstance(error, retail.RetailError) else (
            str(error) if isinstance(error, TestFailure) else type(error).__name__
        )
        print(f"retail-triage-local: failed ({reason})", file=sys.stderr)
        return 1
    finally:
        for path in build_dir.glob("retail-controls-*"):
            if path.resolve() not in workspaces_before and path.parent.resolve() == build_dir.resolve():
                shutil.rmtree(path, ignore_errors=True)
    print("retail-triage-local: generated tracer passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
