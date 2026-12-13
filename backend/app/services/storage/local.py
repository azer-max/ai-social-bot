import asyncio
import shutil
from pathlib import Path

from app.services.storage.base import StorageBackend


class LocalStorage(StorageBackend):
    name = "local"

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "tmp").mkdir(exist_ok=True)

    def _resolve(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root not in path.parents and path != self.root:
            raise ValueError(f"Storage key escapes root: {key}")
        return path

    async def save(self, key: str, data: bytes) -> str:
        path = self._resolve(key)
        await asyncio.to_thread(self._write, path, data)
        return key

    @staticmethod
    def _write(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(data)
        tmp.replace(path)

    async def save_file(self, key: str, source: Path) -> str:
        path = self._resolve(key)

        def _move() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), path)

        await asyncio.to_thread(_move)
        return key

    async def read(self, key: str) -> bytes:
        return await asyncio.to_thread(self._resolve(key).read_bytes)

    async def delete(self, key: str) -> None:
        path = self._resolve(key)
        await asyncio.to_thread(lambda: path.unlink(missing_ok=True))

    async def exists(self, key: str) -> bool:
        return self._resolve(key).exists()

    async def size(self, key: str) -> int:
        return self._resolve(key).stat().st_size

    async def local_path(self, key: str) -> Path:
        return self._resolve(key)

    def temp_dir(self, job_key: str) -> Path:
        path = self.root / "tmp" / job_key
        path.mkdir(parents=True, exist_ok=True)
        return path
