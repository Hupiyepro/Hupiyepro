from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from app.media_storage import (
    ALLOWED_MEDIA_DIRECTORIES,
    LocalMediaStorage,
    content_type_for_media_key,
    validate_media_key,
)

FAILURE_STATUSES = {
    "conflict",
    "duplicate_key",
    "invalid_key",
    "missing_source",
}


def _sha256(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as media_file:
        for chunk in iter(lambda: media_file.read(1024 * 1024), b""):
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def _load_expected_keys(manifest: Path | None) -> tuple[list[str], list[str]]:
    if manifest is None:
        return [], []
    seen: set[str] = set()
    keys: list[str] = []
    duplicates: list[str] = []
    with manifest.open(encoding="utf-8") as manifest_file:
        for line_number, raw_line in enumerate(manifest_file, start=1):
            key = raw_line.strip()
            if not key or key.startswith("#"):
                continue
            try:
                validate_media_key(key)
            except ValueError as error:
                raise ValueError(
                    f"Invalid media key on manifest line {line_number}"
                ) from error
            if key in seen:
                duplicates.append(key)
            else:
                seen.add(key)
                keys.append(key)
    return keys, duplicates


def _scan_source(source: Path) -> tuple[dict[str, Path], list[dict[str, str]]]:
    storage = LocalMediaStorage(source)
    files: dict[str, Path] = {}
    invalid: list[dict[str, str]] = []
    for directory in sorted(ALLOWED_MEDIA_DIRECTORIES):
        category = source / directory
        if category.is_symlink():
            invalid.append(
                {
                    "key": directory,
                    "status": "invalid_key",
                    "detail": "Source contains a symbolic-link media directory",
                }
            )
            continue
        if not category.exists():
            continue
        for parent, directories, filenames in os.walk(category, followlinks=False):
            parent_path = Path(parent)
            for name in list(directories):
                path = parent_path / name
                if path.is_symlink():
                    directories.remove(name)
                    invalid.append(
                        {
                            "key": path.relative_to(source).as_posix(),
                            "status": "invalid_key",
                            "detail": "Source contains a symbolic-link directory",
                        }
                    )
            for name in filenames:
                path = parent_path / name
                key = path.relative_to(source).as_posix()
                try:
                    validate_media_key(key)
                    resolved = storage.path_for(key)
                    if path.is_symlink() or not resolved.is_file():
                        raise ValueError("Source file is not a regular media file")
                except ValueError as error:
                    invalid.append(
                        {"key": key, "status": "invalid_key", "detail": str(error)}
                    )
                    continue
                files[key] = path
    return files, invalid


def _copy_without_overwrite(source: Path, destination: Path) -> bool:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=".hupiye-media-migration-",
            dir=destination.parent,
            delete=False,
        ) as temporary_file:
            temporary_path = temporary_file.name
            with source.open("rb") as source_file:
                shutil.copyfileobj(source_file, temporary_file, length=1024 * 1024)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        try:
            os.link(temporary_path, destination)
        except FileExistsError:
            return False
        return True
    finally:
        if temporary_path is not None:
            try:
                os.unlink(temporary_path)
            except FileNotFoundError:
                pass


def build_report(
    source: Path,
    destination: Path,
    *,
    expected_keys: list[str],
    duplicate_keys: list[str],
    apply: bool,
) -> dict:
    if not source.is_dir():
        raise ValueError("The source media directory does not exist")
    if source == destination or source in destination.parents or destination in source.parents:
        raise ValueError("Source and destination media directories must not overlap")

    source_files, invalid_entries = _scan_source(source)
    source_storage = LocalMediaStorage(source)
    destination_storage = LocalMediaStorage(destination)
    report_entries: list[dict] = list(invalid_entries)
    expected = set(expected_keys)

    for key in sorted(expected - source_files.keys()):
        report_entries.append(
            {
                "key": key,
                "exists": False,
                "file_size": None,
                "sha256": None,
                "content_type": content_type_for_media_key(key),
                "status": "missing_source",
            }
        )

    for key, source_path in sorted(source_files.items()):
        source_size, source_hash = _sha256(source_path)
        entry = {
            "key": key,
            "exists": True,
            "file_size": source_size,
            "sha256": source_hash,
            "content_type": content_type_for_media_key(key),
        }
        destination_path = destination_storage.path_for(key)
        if destination_path.exists():
            destination_size, destination_hash = _sha256(destination_path)
            entry["destination_sha256"] = destination_hash
            entry["status"] = (
                "already_matches"
                if source_size == destination_size and source_hash == destination_hash
                else "conflict"
            )
        elif not apply:
            entry["status"] = "planned_copy"
        else:
            copied = _copy_without_overwrite(source_path, destination_path)
            if copied:
                destination_size, destination_hash = _sha256(destination_path)
                entry["destination_sha256"] = destination_hash
                entry["status"] = (
                    "copied_and_verified"
                    if source_size == destination_size and source_hash == destination_hash
                    else "verification_failed"
                )
            else:
                destination_size, destination_hash = _sha256(destination_path)
                entry["destination_sha256"] = destination_hash
                entry["status"] = (
                    "already_matches"
                    if source_size == destination_size and source_hash == destination_hash
                    else "conflict"
                )
        report_entries.append(entry)

    report_entries.extend(
        {"key": key, "status": "duplicate_key"}
        for key in duplicate_keys
    )
    return {
        "mode": "apply" if apply else "dry-run",
        "source_dir": str(source_storage.root),
        "destination_dir": str(destination_storage.root),
        "entries": report_entries,
        "summary": {
            status: sum(entry.get("status") == status for entry in report_entries)
            for status in sorted(
                {entry.get("status", "unknown") for entry in report_entries}
            )
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inventory or copy existing media to a selected destination"
    )
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--destination-dir", type=Path, required=True)
    parser.add_argument(
        "--keys-manifest",
        type=Path,
        help="Optional UTF-8 text file containing one expected relative media key per line",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Copy missing files without overwriting existing destination files",
    )
    parser.add_argument(
        "--report",
        type=Path,
        help="Write the JSON report to a new file; existing files are not overwritten",
    )
    args = parser.parse_args()

    try:
        expected_keys, duplicate_keys = _load_expected_keys(args.keys_manifest)
        report = build_report(
            args.source_dir.resolve(),
            args.destination_dir.resolve(),
            expected_keys=expected_keys,
            duplicate_keys=duplicate_keys,
            apply=args.apply,
        )
        rendered_report = json.dumps(report, indent=2, sort_keys=True)
        if args.report:
            with args.report.open("x", encoding="utf-8") as report_file:
                report_file.write(rendered_report)
                report_file.write("\n")
        print(rendered_report)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    return int(any(entry.get("status") in FAILURE_STATUSES | {"verification_failed"} for entry in report["entries"]))


if __name__ == "__main__":
    raise SystemExit(main())
