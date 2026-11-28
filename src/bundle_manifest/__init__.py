"""Create and compare SHA-256 inventories for release directories."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import stat
import sys
from os import stat_result
from pathlib import Path
from typing import TypedDict

VERSION = 1
HASH_PATTERN = re.compile(r"[0-9a-f]{64}")


class BundleError(Exception):
    """The bundle or manifest could not be processed."""


class Fingerprint(TypedDict):
    size: int
    sha256: str


def _valid_path(name: str) -> bool:
    return (
        "\\" not in name
        and "\x00" not in name
        and all(part not in ("", ".", "..") for part in name.split("/"))
    )


def _is_link(info: stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _fingerprint(path: Path) -> Fingerprint:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as source:
        while chunk := source.read(256 * 1024):
            digest.update(chunk)
            size += len(chunk)
    return {"size": size, "sha256": digest.hexdigest()}


def inventory(root: Path) -> dict[str, Fingerprint]:
    info = root.lstat()
    if _is_link(info) or not stat.S_ISDIR(info.st_mode):
        raise BundleError("The bundle root must be a real directory.")
    pending = [root]
    files: dict[str, Fingerprint] = {}
    while pending:
        for path in pending.pop().iterdir():
            name = path.relative_to(root).as_posix()
            info = path.lstat()
            if not _valid_path(name) or _is_link(info):
                raise BundleError(f"Unsupported path in bundle: {ascii(name)}.")
            if stat.S_ISDIR(info.st_mode):
                pending.append(path)
            elif stat.S_ISREG(info.st_mode):
                files[name] = _fingerprint(path)
            else:
                raise BundleError(f"Expected a regular file or directory: {ascii(name)}.")
    return files


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise BundleError("A manifest object contains a duplicate key.")
        result[key] = value
    return result


def read_manifest(path: Path) -> dict[str, Fingerprint]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
    except (ValueError, RecursionError) as exc:
        raise BundleError("Could not parse the manifest as UTF-8 JSON.") from exc
    if (
        not isinstance(data, dict)
        or data.keys() != {"version", "algorithm", "files"}
        or type(data["version"]) is not int
        or data["version"] != VERSION
        or data["algorithm"] != "sha256"
        or not isinstance(data["files"], dict)
    ):
        raise BundleError("Expected a version 1 SHA-256 manifest.")
    files: dict[str, Fingerprint] = {}
    for name, entry in data["files"].items():
        if not _valid_path(name):
            raise BundleError("The manifest contains an invalid relative path.")
        if (
            not isinstance(entry, dict)
            or entry.keys() != {"size", "sha256"}
            or type(entry["size"]) is not int
            or entry["size"] < 0
            or not isinstance(entry["sha256"], str)
            or not HASH_PATTERN.fullmatch(entry["sha256"])
        ):
            raise BundleError(f"Invalid file entry: {ascii(name)}.")
        files[name] = {"size": entry["size"], "sha256": entry["sha256"]}
    return files


def _verify(root: Path, manifest: Path, output_format: str) -> int:
    if manifest.resolve().is_relative_to(root.resolve()):
        raise BundleError("Store the manifest outside the bundle directory.")
    expected = read_manifest(manifest)
    actual = inventory(root)
    differences = {
        "missing": sorted(expected.keys() - actual.keys()),
        "extra": sorted(actual.keys() - expected.keys()),
        "changed": sorted(
            name for name in expected.keys() & actual.keys() if expected[name] != actual[name]
        ),
    }
    ok = not any(differences.values())
    if output_format == "json":
        print(json.dumps({"version": VERSION, "ok": ok, **differences}, indent=2))
    elif ok:
        print(f"PASS: verified {len(actual)} files.")
    else:
        for kind, paths in differences.items():
            for name in paths:
                print(f"{kind}: {ascii(name)}")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bundle-manifest", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    capture = sub.add_parser("snapshot", help="print a SHA-256 manifest")
    capture.add_argument("root", type=Path, metavar="DIRECTORY")
    verify = sub.add_parser("verify", help="verify a directory against a manifest")
    verify.add_argument("root", type=Path, metavar="DIRECTORY")
    verify.add_argument("manifest", type=Path, metavar="MANIFEST")
    verify.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    try:
        if args.command == "snapshot":
            files = inventory(args.root)
            manifest = {"version": VERSION, "algorithm": "sha256", "files": files}
            print(json.dumps(manifest, indent=2, sort_keys=True))
            return 0
        return _verify(args.root, args.manifest, args.format)
    except BundleError as exc:
        print(f"bundle-manifest: {exc}", file=sys.stderr)
    except (OSError, RuntimeError) as exc:
        print(f"bundle-manifest: could not read a path ({ascii(str(exc))}).", file=sys.stderr)
    return 2
