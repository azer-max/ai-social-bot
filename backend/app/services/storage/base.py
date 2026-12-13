"""Storage interface. Media bytes live here, never in PostgreSQL."""

from abc import ABC, abstractmethod
from pathlib import Path


class StorageBackend(ABC):
    name: str

    @abstractmethod
    async def save(self, key: str, data: bytes) -> str:
        """Persist bytes under key. Returns the storage path to record in the DB."""

    @abstractmethod
    async def save_file(self, key: str, source: Path) -> str:
        """Persist an existing local file (moved or uploaded)."""

    @abstractmethod
    async def read(self, key: str) -> bytes: ...

    @abstractmethod
    async def delete(self, key: str) -> None: ...

    @abstractmethod
    async def exists(self, key: str) -> bool: ...

    @abstractmethod
    async def size(self, key: str) -> int: ...

    @abstractmethod
    async def local_path(self, key: str) -> Path:
        """Return a local filesystem path for tools like FFmpeg (downloads if remote)."""

    @abstractmethod
    def temp_dir(self, job_key: str) -> Path:
        """Scratch directory for temporary processing files."""
