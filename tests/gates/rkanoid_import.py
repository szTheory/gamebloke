"""Import only the source files used by the pinned modern rkanoid build."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.client
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, HTTPRedirectHandler, Request


SOURCE_URL = "https://github.com/benoror/gbadev"
RAW_URL = "https://raw.githubusercontent.com/benoror/gbadev"
SCOPE = "@rkanoid/current-modern"
BLOB_ID = re.compile(r"[0-9a-f]{40}")
BUILD_PATH = re.compile(
    r"Makefile|[a-z_]+\.(?:c|h|s|S|ld)|bitmaps/[a-z_]+\.raw|palettes/[a-z_]+\.pal|"
    r"tests/(?:audio_stub\.c|regs\.h|test_physics\.c)|tools/generate_levels_data\.py|"
    r"tools/levels_source/(?:tiles\.map|level(?:0[1-9]|10)\.(?:level|seeds))"
)
MAX_LOCK_BYTES = 16_384
MAX_FILES = 100
MAX_FILE_BYTES = 65_536
MAX_TOTAL_BYTES = 524_288


class Refusal(ValueError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def parse_lock(data, lock_sha, origin, commit, scope):
    if hashlib.sha256(data).hexdigest() != lock_sha:
        raise Refusal("lock-digest-mismatch")
    lines = data.decode("ascii").splitlines()
    if (origin != SOURCE_URL or scope != SCOPE or not BLOB_ID.fullmatch(commit)
            or lines[:4] != ["gamebloke.rkanoid-source/1", f"source {origin}",
                              f"commit {commit}", f"scope {scope}"]
            or len(lines) < 6 or not re.fullmatch(r"tree [0-9a-f]{40}", lines[4])):
        raise Refusal("source-identity-mismatch")
    if len(lines) - 5 > MAX_FILES:
        raise Refusal("too-many-source-files")

    entries = []
    total = 0
    previous = ""
    prefix = f"{scope}/"
    for line in lines[5:]:
        fields = line.split(" ")
        if len(fields) != 4:
            raise Refusal("invalid-lock-row")
        mode, size_text, blob_id, path = fields
        if not path.startswith(prefix) or not BUILD_PATH.fullmatch(path[len(prefix):]):
            raise Refusal("path-outside-build-scope")
        if path <= previous:
            raise Refusal("unsorted-or-duplicate-path")
        if mode != "100644" or not BLOB_ID.fullmatch(blob_id) or not re.fullmatch(r"[1-9][0-9]{0,5}", size_text):
            raise Refusal("invalid-blob-metadata")
        size = int(size_text)
        total += size
        if size > MAX_FILE_BYTES or total > MAX_TOTAL_BYTES:
            raise Refusal("source-size-limit")
        previous = path
        entries.append((path, size, blob_id))
    return lines[4].split(" ")[1], entries, total


def read_blob(url, size):
    opener = build_opener(NoRedirect())
    try:
        with opener.open(Request(url, headers={"Accept-Encoding": "identity"}), timeout=8) as response:
            if response.status != 200 or response.headers.get("Content-Encoding") not in (None, "identity"):
                raise Refusal("unexpected-raw-response")
            return response.read(size + 1)
    except HTTPError as exc:
        exc.close()
        raise Refusal(f"raw-http-{exc.code}") from exc
    except (OSError, URLError, http.client.HTTPException) as exc:
        raise Refusal("raw-read-failed") from exc


def import_tree(lock_path, lock_sha, origin, commit, scope, destination, fetch=read_blob):
    with lock_path.open("rb") as lock:
        data = lock.read(MAX_LOCK_BYTES + 1)
    if len(data) > MAX_LOCK_BYTES:
        raise Refusal("source-lock-too-large")
    tree_id, entries, total = parse_lock(data, lock_sha, origin, commit, scope)
    if destination.exists() or destination.is_symlink():
        raise Refusal("source-destination-already-exists")

    def verified_blob(entry):
        path, size, blob_id = entry
        try:
            data = fetch(f"{RAW_URL}/{commit}/{path}", size)
            if len(data) != size:
                raise Refusal("blob-size-mismatch")
            digest = hashlib.sha1(f"blob {size}\0".encode("ascii"), usedforsecurity=False)
            digest.update(data)
            if digest.hexdigest() != blob_id:
                raise Refusal("blob-id-mismatch")
        except Refusal as exc:
            raise Refusal(f"{path}: {exc}") from exc
        return path, data

    # All rows and bytes must pass before creating the build tree. Keep a
    # small request pool within the gate's count, byte, and time budgets.
    with ThreadPoolExecutor(max_workers=8) as pool:
        verified = list(pool.map(verified_blob, entries))
    destination.mkdir()
    for path, data in verified:
        output = destination / path
        output.parent.mkdir(exist_ok=True, parents=True)
        with output.open("xb") as stream:
            stream.write(data)
        # Only Git mode 100644 is admitted. No symlinks or executable inputs.
        output.chmod(0o644)
    return tree_id, len(entries), total


if __name__ == "__main__":
    lock_file, lock_sha, origin, commit, scope, output = sys.argv[1:]
    try:
        tree, count, size = import_tree(Path(lock_file), lock_sha, origin, commit, scope, Path(output))
    except (OSError, UnicodeError, Refusal) as exc:
        print(f"rkanoid-source: {exc}", file=sys.stderr)
        sys.exit(1)
    print(f"source_commit={commit} source_tree={tree} source_files={count} source_bytes={size} source_lock_sha256={lock_sha}")
