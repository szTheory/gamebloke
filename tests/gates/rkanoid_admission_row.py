"""Select the unique rkanoid fixture row from a strict JSON manifest."""

import json
from pathlib import Path
import sys


class MalformedManifest(ValueError):
    pass


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise MalformedManifest("duplicate-key")
        obj[key] = value
    return obj


def reject_constant(_value):
    raise MalformedManifest("invalid-json-constant")


def c_string_safe(value):
    if isinstance(value, str):
        return "\0" not in value
    if isinstance(value, dict):
        return all(c_string_safe(key) and c_string_safe(item) for key, item in value.items())
    if isinstance(value, list):
        return all(map(c_string_safe, value))
    return True


def main(path):
    try:
        with Path(path).open(encoding="utf-8") as source:
            manifest = json.load(
                source, object_pairs_hook=unique_object, parse_constant=reject_constant
            )
    except FileNotFoundError:
        return "manifest-missing"
    except OSError:
        return "manifest-unreadable"
    except MalformedManifest as error:
        return str(error)
    except (ValueError, RecursionError):
        return "manifest-malformed"

    if not isinstance(manifest, dict) or manifest.get("schema") != "gamebloke.manifest/1":
        return "manifest-schema"
    rows = manifest.get("fixtures")
    if not isinstance(rows, list):
        return "fixtures-type"
    matches = [
        row for row in rows
        if isinstance(row, dict) and row.get("id") == "rkanoid-fast-smoke"
    ]
    if not matches:
        return "fixture-id-missing"
    if len(matches) != 1:
        return "fixture-id-duplicate"
    try:
        # CMake comparisons use C strings. Refuse embedded NUL before the handoff.
        if not c_string_safe(matches[0]):
            return "manifest-malformed"
        json.dumps(matches[0], allow_nan=False, ensure_ascii=False).encode("utf-8")
        print(json.dumps(matches[0], allow_nan=False))
    except (ValueError, RecursionError):
        return "manifest-malformed"
    return None


if __name__ == "__main__":
    failure = main(sys.argv[1])
    if failure is not None:
        sys.exit(failure)
