from functools import lru_cache

from app.config import get_settings
from app.services.storage.base import StorageBackend
from app.services.storage.local import LocalStorage
from app.services.storage.s3 import S3Storage


@lru_cache
def get_storage() -> StorageBackend:
    settings = get_settings()
    if settings.storage_backend == "s3":
        return S3Storage(
            bucket=settings.s3_bucket,
            endpoint_url=settings.s3_endpoint_url,
            cache_root=settings.storage_path,
        )
    return LocalStorage(settings.storage_path)


__all__ = ["StorageBackend", "LocalStorage", "S3Storage", "get_storage"]
