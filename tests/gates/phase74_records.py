#!/usr/bin/env python3
"""Forward-scoped redaction gate for the Phase 74 evidence records.

It walks only the records this phase creates or owns: the tracked
``contracts/*.txt`` manifest and recipe, and the Phase 74 plan, summary,
verification, and security records. Historical records are exempt and are never
rewritten.

Two rules keep private content out of those records:

* ``record-path`` -- a token-aware path rule. A raw Markdown record is prose, so
  the phase60 path regexes are not applied to it directly. The text is first
  tokenized on whitespace, backticks, quotes, brackets, parentheses, ``@``, and
  the key/value separators ``=``, ``,``, and ``;``; a token is also classified
  after its first ``:`` and after the arrow/pipe/angle separators ``->``,
  ``|``, and ``<``/``>``. The exact root token ``/`` and a documented set of
  system prefixes are exempt, so a record may cite ``/proc/pressure/cpu`` or
  ``~/.claude/gsd-core/`` without an over-refusal. Every other absolute, home,
  Windows drive, UNC, parent-directory, private-directory, or relative
  ``./`` path token refuses. A non-``file://`` URI (a ``https://``
  reference or ``git@host:path``) is not a private path and is exempt.
* ``record-digest`` -- a ``fixture_sha256``, ``rom_sha256``, ``bios_sha256``, or
  ``bios_digest`` value that is a 64-hex token other than the pinned public
  fixture digest refuses. Other 64-hex values (input, video, PCM, kit, core,
  build hashes) are legitimate and are not blanket-refused.
* ``record-log`` -- a timestamped frontend log line refuses, because raw Deck
  logs must never be committed.

The gate does not call ``planning_guard.require_planning()`` at import. The
contracts are scanned in every lane; the Phase 74 planning records are scanned
only when the private planning submodule is checked out, and a visible
``SKIPPED`` line is printed for that portion otherwise.
"""

from __future__ import annotations

import argparse
import re
import sys
from fnmatch import fnmatch
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

import phase60_measure as measure

try:  # pragma: no cover - the module is present in the tests/gates directory
    import planning_guard
except ImportError:  # pragma: no cover
    planning_guard = None  # type: ignore[assignment]

REPO = Path(__file__).resolve().parents[2]
WORKSTREAM = Path(".planning") / "workstreams" / "bios-less-service-path"
PHASE_DIR_NAME = "74-evidence-integrity-and-host-validity"

SKIPPED_LINE = "SKIPPED: private planning submodule is not checked out"

PINNED_FIXTURE_SHA256 = (
    "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48")

# The exact root token is the only absolute token that is always safe; ``/`` is
# never a prefix, so a startswith rule cannot exempt every absolute path.
SYSTEM_PATH_EXACT = ("/",)
# Documented system prefixes a record may cite: host probes, the Flatpak
# metadata file, and the GSD workflow paths a plan references with ``@``.
SYSTEM_PATH_PREFIXES = (
    "/proc/",
    "/sys/",
    "/run/host/",
    "/etc/",
    "/.flatpak-info",
    "/dev/",
    "/usr/",
    "/lib/",
    "~/.claude/gsd-core/",
)

FORBIDDEN_DIGEST_KEYS = (
    "fixture_sha256",
    "rom_sha256",
    "bios_sha256",
    "bios_digest",
)

# Forward-scoped record selection. A contract is any ``*.txt`` under
# ``contracts/``; a Phase 74 record is one of the named plan/summary/verification
# /security files. Research, context, patterns, discussion-log, and validation
# inputs are not evidence and are skipped, as are signature lists.
PHASE_RECORD_GLOBS = (
    "74-*-PLAN.md",
    "74-*-SUMMARY.md",
    "74-VERIFICATION.md",
    "74-SECURITY.md",
)
SKIP_DIR_NAMES = frozenset(("examples",))
SKIP_SUFFIXES = (".sha256",)
SKIP_NAME_SUFFIXES = (
    "-CONTEXT.md",
    "-RESEARCH.md",
    "-PATTERNS.md",
    "-DISCUSSION-LOG.md",
    "-VALIDATION.md",
)

# A delimiter-aware tokenizer: whitespace, backticks, quotes, brackets,
# parentheses, ``@``, and the key/value separators ``=``, ``,``, ``;`` separate
# tokens. A path with a slash stays one token, so ``key=/abs/path`` is split
# into the key and the path before classification.
TOKEN_SPLIT = re.compile(r"[\s`\"'\[\](){}@=,;]+")
WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")
UNC_SHARE = re.compile(r"^\\\\[^\\\s]+\\[^\\\s]+")
# A path-looking token, anchored on the separators a value can follow. The pipe
# separator is included so ``|/abs|`` cannot smuggle a path past the classifier;
# angle brackets are handled as delimiters in ``_classify_path_part`` because a
# ``<placeholder>/rel`` token is not a host path.
PATH_ABS = re.compile(
    r"(?:^|[\s=:,;(\[{'\"|])(?:/|~(?=[/\\]|$)|\.[/\\]|[A-Za-z]:[\\/])")
# A recognized URI scheme. ``file://`` is not exempt (a local file URI carries
# a host path), but every other scheme is a reference, not a private path.
URI_SCHEME = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://")
# Reference schemes that cite something external. Anything else (``file``,
# ``vscode``, ``cursor``, a bare drive letter) may carry a local path.
REFERENCE_SCHEMES = frozenset((
    "http", "https", "git", "ssh", "sftp", "ftp", "ftps", "irc", "ircs",
    "news", "nntp", "svn", "hg", "bzr", "gemini", "gopher", "telnet",
))
DIGEST_KEY = re.compile(
    r"\b(fixture_sha256|rom_sha256|bios_sha256|bios_digest)\b"
    r"[`'\"\s]*[=:][`'\"\s]*([0-9a-f]{64})\b")
TIMESTAMPED_LOG = (
    re.compile(r"\[[^\]]{1,40}\]\s+\d{1,2}:\d{2}:\d{2}"),
    re.compile(r"\b(?:RetroArch|retroarch)\b[^\n]{0,80}\b\d{1,2}:\d{2}:\d{2}\b"),
)


def planning_available() -> bool:
    """True when the private planning submodule is checked out."""
    if planning_guard is not None:
        return planning_guard.planning_available()
    root = REPO / ".planning"
    return root.is_dir() and any(root.iterdir())


def _resolve_phase_dir() -> Path:
    """Follow the phase directory into the archived milestone tree when moved."""
    active = REPO / WORKSTREAM / "phases" / PHASE_DIR_NAME
    if active.is_dir():
        return active
    archived = sorted(
        (REPO / WORKSTREAM / "milestones").glob(f"*-phases/{PHASE_DIR_NAME}"))
    if len(archived) == 1:
        return archived[0]
    return active


def forward_scoped_roots(repo_root: Path = REPO) -> List[Path]:
    """The roots this gate scans, forward-scoped to the Phase 74 records.

    ``contracts/*.txt`` is scanned in every lane. The Phase 74 planning records
    are added only when the private planning submodule is checked out.
    """
    roots = [repo_root / "contracts"]
    if planning_available():
        roots.append(_resolve_phase_dir())
    return roots


def _selected(path: Path) -> bool:
    """True for a forward-scoped record; false for a historical or input file."""
    name = path.name
    if name.endswith(SKIP_SUFFIXES) or name.endswith(SKIP_NAME_SUFFIXES):
        return False
    if name.endswith(".txt"):
        return True
    return any(fnmatch(name, pattern) for pattern in PHASE_RECORD_GLOBS)


def _records_under(root: Path) -> Iterable[Path]:
    if root.is_file():
        if _selected(root):
            yield root
        return
    if not root.is_dir():
        return
    for entry in sorted(root.iterdir()):
        if entry.is_dir():
            # ``contracts/examples`` holds synthetic schema examples, not
            # evidence; other subdirectories are not forward-scoped records.
            if entry.name in SKIP_DIR_NAMES:
                continue
            continue
        if _selected(entry):
            yield entry


def classify_token(token: str) -> Optional[str]:
    """Return the refusal code for one token, or ``None`` when it is safe."""
    # Split on the key/value separators first so a caller that passes a whole
    # ``key=value`` token still classifies the value. ``scan_file`` already
    # tokenizes on the same delimiters; splitting here keeps the classifier
    # correct for direct callers.
    for part in TOKEN_SPLIT.split(token):
        code = _classify_token_part(part)
        if code is not None:
            return code
    return None


def _is_reference_uri(token: str) -> bool:
    """True for a reference URL, never for a local path in disguise.

    Only a known reference scheme with a non-empty authority is exempt:
    ``https://host/...`` is a citation, while ``file://``, ``vscode://file/...``,
    a bare drive form, and an empty-authority ``https:///abs`` all carry a
    local path and must stay classifiable.
    """
    match = URI_SCHEME.match(token)
    if match is None:
        return False
    if match.group(1).lower() not in REFERENCE_SCHEMES:
        return False
    return not token[match.end():].startswith("/")


def _classify_token_part(token: str) -> Optional[str]:
    if not token or "$" in token:
        # A shell expansion is a dynamic path, not a literal one; the plan-time
        # path probe reports those separately.
        return None
    if WINDOWS_DRIVE.match(token) or UNC_SHARE.match(token):
        return "record-path"
    if _is_reference_uri(token):
        return None
    # A colon-separated value (``note:private/x``) must be classified after the
    # colon too. The drive check above ran on the unsplit token, so ``C:\...``
    # is still caught before this split. Splitting at the first colon keeps a
    # URI in the tail intact for the exemption above.
    if ":" in token:
        head, tail = token.split(":", 1)
        return (_classify_path_part(head) or _classify_path_part(tail))
    return _classify_path_part(token)


def _classify_path_part(token: str) -> Optional[str]:
    if not token or "$" in token:
        return None
    if _is_reference_uri(token):
        return None
    # A leading angle bracket or pipe is a Markdown/table/redirect delimiter,
    # and ``->`` is an arrow: classify the path after it. A
    # ``<placeholder>/rel`` token keeps its closing ``>``, which is not a path
    # start.
    candidate = token.lstrip("<>|")
    if "->" in candidate:
        candidate = candidate.rsplit("->", 1)[1]
    if measure._TRAVERSAL.search(candidate) or \
            measure._PRIVATE_PATH.search(candidate):
        return "record-path"
    if WINDOWS_DRIVE.match(candidate) or UNC_SHARE.match(candidate):
        return "record-path"
    match = PATH_ABS.search(candidate)
    if match is None:
        return None
    # ``PATH_ABS`` may anchor on a leading separator such as ``:``; classify
    # the path itself, not the key that precedes it.
    start = match.start() + (1 if match.group(0)[0] in "=:,;([{'\"|" else 0)
    path = candidate[start:]
    if path in SYSTEM_PATH_EXACT:
        return None
    if path.startswith(SYSTEM_PATH_PREFIXES):
        return None
    if path.startswith("~"):
        return "record-path"
    if path.startswith("/"):
        components = [part for part in path.split("/") if part]
        if len(components) < 2:
            # A bare directory mention such as ``/Users/`` in prose is not a
            # path to a file; the controls use real home and temp paths.
            return None
        return "record-path"
    # The match was a Windows drive or relative path reached through a
    # separator; it is still a path.
    return "record-path"


def scan_file(path: Path) -> List[str]:
    """Every finding for one record; an empty list means the record is clean."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ["%s: record-unreadable: <redacted>" % path.name]
    findings: List[str] = []
    for number, line in enumerate(text.splitlines(), 1):
        for pattern in TIMESTAMPED_LOG:
            if pattern.search(line):
                findings.append(
                    "%s:%d: record-log: <redacted-log>" % (path.name, number))
                break
        for match in DIGEST_KEY.finditer(line):
            if match.group(2) != PINNED_FIXTURE_SHA256:
                findings.append(
                    "%s:%d: record-digest: <redacted-digest>" %
                    (path.name, number))
        for token in TOKEN_SPLIT.split(line):
            if classify_token(token) == "record-path":
                findings.append(
                    "%s:%d: record-path: <redacted-path>" %
                    (path.name, number))
    return findings


def scan(roots: Sequence[Path]) -> List[str]:
    """Scan every forward-scoped record under ``roots``; return all findings."""
    findings: List[str] = []
    for root in roots:
        for path in _records_under(Path(root)):
            findings.extend(scan_file(path))
    return findings


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", action="append", default=None,
                        help="an extra root to scan (default: the phase roots)")
    args = parser.parse_args(argv)
    roots = [Path(root) for root in args.root] if args.root \
        else forward_scoped_roots()
    if not planning_available():
        print(SKIPPED_LINE)
    findings = scan(roots)
    if findings:
        for finding in findings:
            print("phase74-records: " + finding, file=sys.stderr)
        return 2
    print("phase74-records ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
