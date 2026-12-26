import hashlib
from pathlib import Path

from scripts.migrate_media_to_disk import build_report


def _write(root: Path, key: str, content: bytes) -> Path:
    path = root / Path(*key.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _statuses(report: dict) -> dict[str, str]:
    return {entry["key"]: entry["status"] for entry in report["entries"]}


def test_media_migration_dry_run_reports_hashes_and_does_not_copy(tmp_path) -> None:
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    source_file = _write(source, "product_images/item.png", b"existing product image")

    report = build_report(
        source,
        destination,
        expected_keys=["product_images/item.png"],
        duplicate_keys=[],
        apply=False,
    )

    entry = report["entries"][0]
    assert entry["status"] == "planned_copy"
    assert entry["exists"] is True
    assert entry["file_size"] == source_file.stat().st_size
    assert entry["sha256"] == hashlib.sha256(source_file.read_bytes()).hexdigest()
    assert entry["content_type"] == "image/png"
    assert not destination.exists()


def test_media_migration_copies_all_categories_and_is_idempotent(tmp_path) -> None:
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    keys = [
        "product_images/item.png",
        "qr/item.png",
        "price_report_receipts/item.jpg",
    ]
    for key in keys:
        _write(source, key, key.encode())

    copied = build_report(
        source, destination, expected_keys=keys, duplicate_keys=[], apply=True
    )
    repeated = build_report(
        source, destination, expected_keys=keys, duplicate_keys=[], apply=True
    )

    assert set(_statuses(copied).values()) == {"copied_and_verified"}
    assert set(_statuses(repeated).values()) == {"already_matches"}
    for key in keys:
        assert (destination / Path(*key.split("/"))).read_bytes() == key.encode()


def test_media_migration_never_overwrites_a_mismatched_destination(tmp_path) -> None:
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    key = "qr/item.png"
    _write(source, key, b"source version")
    destination_path = _write(destination, key, b"different destination")

    report = build_report(
        source, destination, expected_keys=[key], duplicate_keys=[], apply=True
    )

    assert _statuses(report)[key] == "conflict"
    assert destination_path.read_bytes() == b"different destination"


def test_media_migration_reports_missing_and_duplicate_manifest_keys(tmp_path) -> None:
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    _write(source, "product_images/present.png", b"present")
    missing_key = "price_report_receipts/missing.jpg"

    report = build_report(
        source,
        destination,
        expected_keys=[missing_key],
        duplicate_keys=[missing_key],
        apply=False,
    )

    assert _statuses(report)[missing_key] == "duplicate_key"
    assert any(
        entry["key"] == missing_key and entry["status"] == "missing_source"
        for entry in report["entries"]
    )
