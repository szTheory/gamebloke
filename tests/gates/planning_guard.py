"""Guard for gates that read the private planning submodule.

The planning artifacts live in a private repository mounted at `.planning/`.
CI checks out the public repository without that submodule, so record gates that
read it skip there and run in full on the owner's machine, where the submodule
is checked out (`scripts/setup-planning.sh`).
"""

from __future__ import annotations

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PLANNING = REPO / ".planning"


def planning_available() -> bool:
    return PLANNING.is_dir() and any(PLANNING.iterdir())


def require_planning() -> None:
    if not planning_available():
        raise unittest.SkipTest(
            "private planning submodule is not checked out; run scripts/setup-planning.sh"
        )
