"""Offline controls for the real rkanoid importer."""

import hashlib
import importlib.util
from pathlib import Path
import stat
import sys


spec = importlib.util.spec_from_file_location(
    "rkanoid_import", Path(__file__).with_name("rkanoid_import.py")
)
source = importlib.util.module_from_spec(spec)
spec.loader.exec_module(source)

work = Path(sys.argv[1])
lock = work / "source-case.lock"
commit = "1" * 40
tree = "2" * 40
prefix = f"{source.RAW_URL}/{commit}/{source.SCOPE}/"
contents = {
    prefix + "Makefile": b"build:\n",
    prefix + "tests/regs.h": b"#define TEST 1\n",
}
headers = [
    "gamebloke.rkanoid-source/1",
    f"source {source.SOURCE_URL}",
    f"commit {commit}",
    f"scope {source.SCOPE}",
    f"tree {tree}",
]


def entry(path, data):
    wrapped = f"blob {len(data)}\0".encode("ascii") + data
    digest = hashlib.sha1(wrapped, usedforsecurity=False).hexdigest()
    return f"100644 {len(data)} {digest} {source.SCOPE}/{path}"


entries = [entry(url.removeprefix(prefix), data) for url, data in contents.items()]


def run_case(label, *, rows=entries, identity=headers, expected_error=None,
             request_expected=False, damaged=None, digest_override=None):
    data = ("\n".join([*identity, *rows]) + "\n").encode("ascii")
    lock.write_bytes(data)
    digest = digest_override or hashlib.sha256(data).hexdigest()
    destination = work / ("source-case-" + label)
    calls = []

    def fetch(url, size):
        calls.append(url)
        assert url in contents
        body = contents[url]
        assert size == len(body)
        if url == prefix + "Makefile":
            if damaged == "wrong":
                return b"x" + body[1:]
            if damaged == "missing":
                raise source.Refusal("raw-http-404")
            if damaged == "short":
                return body[:-1]
            if damaged == "long":
                return body + b"x"
        return body

    try:
        result = source.import_tree(
            lock, digest, source.SOURCE_URL, commit, source.SCOPE, destination, fetch
        )
    except source.Refusal as exc:
        assert expected_error and expected_error in str(exc), (label, str(exc))
        assert not destination.exists(), label
        assert bool(calls) == request_expected, (label, calls)
    else:
        assert expected_error is None, (label, result)
        assert set(calls) == contents.keys() and len(calls) == len(contents)
        assert result == (tree, len(contents), sum(map(len, contents.values())))
        materialized = [path for path in destination.rglob("*") if path.is_file()]
        assert len(materialized) == len(contents)
        for url, body in contents.items():
            path = destination / source.SCOPE / url.removeprefix(prefix)
            assert path.read_bytes() == body
            assert stat.S_IMODE(path.stat().st_mode) == 0o644
    print(f"rkanoid-source-controls: {label} passed")


run_case("valid")
# Keep one valid entry first to prove the whole lock is checked before any URL.
for label, path in (
    ("archive", "public/roms/archive/unreviewed.gba"),
    ("other-scope", "@rkanoid/old/Makefile"),
    ("inside-scope-excluded", f"{source.SCOPE}/project/legacy/title.bmp"),
    ("prebuilt-rom", f"{source.SCOPE}/rkanoid-modern.bin"),
    ("traversal", f"{source.SCOPE}/../outside/Makefile"),
    ("encoded-traversal", f"{source.SCOPE}/%2e%2e/outside/Makefile"),
):
    bad = entries[1].rsplit(" ", 1)[0] + " " + path
    run_case(label, rows=[entries[0], bad], expected_error="path-outside-build-scope")
run_case("duplicate", rows=[entries[0], entries[0]], expected_error="unsorted-or-duplicate-path")
run_case("wrong-commit", identity=[*headers[:2], f"commit {'3' * 40}", *headers[3:]],
         expected_error="source-identity-mismatch")
run_case("wrong-lock", digest_override="9" * 64, expected_error="lock-digest-mismatch")
run_case("symlink-mode", rows=[entries[0].replace("100644", "120000", 1)],
         expected_error="invalid-blob-metadata")
run_case("wrong-blob", damaged="wrong", expected_error="blob-id-mismatch", request_expected=True)
run_case("missing-blob", damaged="missing", expected_error="raw-http-404", request_expected=True)
run_case("short-blob", damaged="short", expected_error="blob-size-mismatch", request_expected=True)
run_case("long-blob", damaged="long", expected_error="blob-size-mismatch", request_expected=True)
