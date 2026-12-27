from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

ALLOWED_MEDIA_DIRECTORIES = frozenset(
    {"product_images", "qr", "price_report_receipts"}
)
CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


@dataclass(frozen=True)
class StoredMedia:
    content: bytes
    content_type: str


def validate_media_key(media_key: str) -> str:
    key = PurePosixPath(media_key)
    if (
        not media_key
        or "\x00" in media_key
        or "\\" in media_key
        or key.is_absolute()
        or key.as_posix() != media_key
        or len(key.parts) < 2
        or key.parts[0] not in ALLOWED_MEDIA_DIRECTORIES
        or any(part in {"", ".", ".."} for part in key.parts)
    ):
        raise ValueError("Media storage key is invalid")
    if key.parts[0] == "qr" and key.suffix.lower() != ".png":
        raise ValueError("QR media keys must use the PNG extension")
    if key.suffix.lower() not in CONTENT_TYPES:
        raise ValueError("Media storage key has an unsupported image extension")
    return key.as_posix()


def content_type_for_media_key(media_key: str) -> str:
    key = validate_media_key(media_key)
    return CONTENT_TYPES[Path(key).suffix.lower()]


def _unescape_mount_path(value: str) -> str:
    return re.sub(
        r"\\([0-7]{3})",
        lambda match: chr(int(match.group(1), 8)),
        value,
    )


def is_mounted_path(path: Path, mountinfo_path: Path = Path("/proc/self/mountinfo")) -> bool:
    if path.is_symlink() or not path.is_dir():
        return False
    try:
        expected = os.path.normpath(os.fspath(path.resolve(strict=True)))
        with mountinfo_path.open(encoding="utf-8") as mountinfo:
            for line in mountinfo:
                fields = line.split()
                if len(fields) >= 6 and os.path.normpath(
                    _unescape_mount_path(fields[4])
                ) == expected:
                    return True
    except (OSError, RuntimeError):
        return False
    return False


def is_writable_path(path: Path) -> bool:
    if not path.is_dir() or path.is_symlink():
        return False
    descriptor: int | None = None
    probe_path: str | None = None
    try:
        descriptor, probe_path = tempfile.mkstemp(
            prefix=".hupiye-media-write-check-",
            dir=path,
        )
        with os.fdopen(descriptor, "wb") as probe_file:
            descriptor = None
            probe_file.write(b"ok")
            probe_file.flush()
            os.fsync(probe_file.fileno())
        os.unlink(probe_path)
        probe_path = None
        return True
    except OSError:
        if descriptor is not None:
            os.close(descriptor)
        if probe_path is not None:
            try:
                os.unlink(probe_path)
            except FileNotFoundError:
                pass
        return False


class LocalMediaStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def path_for(self, media_key: str) -> Path:
        key = validate_media_key(media_key)
        target = (self.root / Path(*PurePosixPath(key).parts)).resolve()
        if not target.is_relative_to(self.root):
            raise ValueError("Media storage key escapes the configured storage directory")
        return target

    def put(self, media_key: str, content: bytes, content_type: str) -> str:
        key = validate_media_key(media_key)
        expected_content_type = content_type_for_media_key(key)
        if content_type != expected_content_type:
            raise ValueError("Media content type does not match its file extension")

        destination = self.path_for(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                prefix=".hupiye-media-",
                dir=destination.parent,
                delete=False,
            ) as temporary_file:
                temporary_path = temporary_file.name
                temporary_file.write(content)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
            os.replace(temporary_path, destination)
            temporary_path = None
        finally:
            if temporary_path is not None:
                try:
                    os.unlink(temporary_path)
                except FileNotFoundError:
                    pass
        return key

    def read(self, media_key: str) -> StoredMedia | None:
        path = self.path_for(media_key)
        if not path.is_file():
            return None
        return StoredMedia(
            content=path.read_bytes(),
            content_type=content_type_for_media_key(media_key),
        )

    def exists(self, media_key: str) -> bool:
        return self.path_for(media_key).is_file()

    def delete(self, media_key: str) -> None:
        self.path_for(media_key).unlink(missing_ok=True)

