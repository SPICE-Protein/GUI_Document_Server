"""Content-addressed blob storage on the local filesystem."""

import contextlib
import hashlib
import os
import shutil
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path
from typing import BinaryIO


class BlobStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.blobs = self.root / "blobs"
        self.tmp = self.root / "tmp"
        self.blobs.mkdir(parents=True, exist_ok=True)
        self.tmp.mkdir(parents=True, exist_ok=True)

    def _path(self, sha256: str) -> Path:
        return self.blobs / sha256[:2] / sha256[2:4] / sha256

    def path_for(self, sha256: str) -> Path:
        path = self._path(sha256)
        if not path.exists():
            raise FileNotFoundError(sha256)
        return path

    def save_stream(self, source: BinaryIO) -> tuple[str, int]:
        digest = hashlib.sha256()
        size = 0
        fd, tmp_name = tempfile.mkstemp(dir=self.tmp)
        try:
            with os.fdopen(fd, "wb") as target:
                while chunk := source.read(1024 * 1024):
                    digest.update(chunk)
                    size += len(chunk)
                    target.write(chunk)
            sha256 = digest.hexdigest()
            final = self._path(sha256)
            if final.exists():
                os.unlink(tmp_name)
            else:
                final.parent.mkdir(parents=True, exist_ok=True)
                os.replace(tmp_name, final)
            return sha256, size
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    async def save_async_stream(self, chunks: AsyncIterator[bytes], *, max_bytes: int | None = None) -> tuple[str, int]:
        digest = hashlib.sha256()
        size = 0
        fd, tmp_name = tempfile.mkstemp(dir=self.tmp)
        try:
            with os.fdopen(fd, "wb") as target:
                async for chunk in chunks:
                    size += len(chunk)
                    if max_bytes is not None and size > max_bytes:
                        raise ValueError("upload exceeds the configured size limit")
                    digest.update(chunk)
                    target.write(chunk)
            sha256 = digest.hexdigest()
            final = self._path(sha256)
            if final.exists():
                os.unlink(tmp_name)
            else:
                final.parent.mkdir(parents=True, exist_ok=True)
                os.replace(tmp_name, final)
            return sha256, size
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    def copy_to(self, sha256: str, target: BinaryIO) -> None:
        with self.path_for(sha256).open("rb") as source:
            shutil.copyfileobj(source, target)

    def iter_blobs(self):
        if not self.blobs.exists():
            return
        for prefix in self.blobs.iterdir():
            if not prefix.is_dir():
                continue
            for bucket in prefix.iterdir():
                if not bucket.is_dir():
                    continue
                for blob in bucket.iterdir():
                    if blob.is_file():
                        yield blob.name, blob

    def remove(self, sha256: str) -> None:
        with contextlib.suppress(FileNotFoundError):
            self._path(sha256).unlink()
