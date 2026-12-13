"""S3-compatible storage placeholder.

The interface is fixed by StorageBackend. To enable it, add `aioboto3` to
requirements and implement the methods below; nothing else in the codebase
needs to change because every caller goes through get_storage().
"""

from pathlib import Path

from app.core.errors import NotConfiguredError
from app.services.storage.base import StorageBackend


class S3Storage(StorageBackend):
    name = "s3"

    def __init__(self, *, bucket: str, endpoint_url: str, cache_root: Path) -> None:
        if not bucket:
            raise NotConfiguredError("S3_BUCKET is not configured")
        self.bucket = bucket
        self.endpoint_url = endpoint_url
        self.cache_root = cache_root

    def _unsupported(self) -> NotConfiguredError:
        return NotConfiguredError(
            "S3 storage backend is not implemented yet. Set STORAGE_BACKEND=local."
        )

    async def save(self, key: str, data: bytes) -> str:
        raise self._unsupported()

    async def save_file(self, key: str, source: Path) -> str:
        raise self._unsupported()

    async def read(self, key: str) -> bytes:
        raise self._unsupported()

    async def delete(self, key: str) -> None:
        raise self._unsupported()

    async def exists(self, key: str) -> bool:
        raise self._unsupported()

    async def size(self, key: str) -> int:
        raise self._unsupported()

    async def local_path(self, key: str) -> Path:
        raise self._unsupported()

    def temp_dir(self, job_key: str) -> Path:
        path = self.cache_root / "tmp" / job_key
        path.mkdir(parents=True, exist_ok=True)
        return path
