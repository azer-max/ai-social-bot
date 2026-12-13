import pytest

from app.models.enums import JobSource, MediaType
from app.services.jobs.job_service import create_job
from app.services.media_service import delete_media, extension_for, media_key, store_media_bytes
from app.services.storage import LocalStorage


async def test_local_storage_roundtrip(tmp_path):
    storage = LocalStorage(tmp_path / "store")
    key = await storage.save("jobs/JOB-1/original_image/a.jpg", b"jpeg-bytes")

    assert key == "jobs/JOB-1/original_image/a.jpg"
    assert await storage.exists(key)
    assert await storage.read(key) == b"jpeg-bytes"
    assert await storage.size(key) == 10
    assert (await storage.local_path(key)).is_file()

    await storage.delete(key)
    assert not await storage.exists(key)


async def test_local_storage_rejects_path_traversal(tmp_path):
    storage = LocalStorage(tmp_path / "store")
    with pytest.raises(ValueError):
        await storage.save("../outside.txt", b"x")


async def test_local_storage_save_file_moves_source(tmp_path):
    storage = LocalStorage(tmp_path / "store")
    source = tmp_path / "render.mp4"
    source.write_bytes(b"video")
    key = await storage.save_file("jobs/JOB-1/video/out.mp4", source)

    assert not source.exists()
    assert await storage.read(key) == b"video"


def test_media_keys_and_extensions():
    key = media_key("JOB-2026-001001", MediaType.ORIGINAL_IMAGE, ".jpg")
    assert key.startswith("jobs/JOB-2026-001001/original_image/")
    assert key.endswith(".jpg")
    assert extension_for("image/png") == ".png"
    assert extension_for("image/jpeg", "Photo.JPEG") == ".jpeg"
    assert extension_for("application/x-unknown-type") == ".bin"


async def test_store_media_bytes_creates_record_and_file(db, storage):
    job = await create_job(db, source=JobSource.DASHBOARD, language="English")
    media = await store_media_bytes(
        db,
        job_id=job.id,
        job_code=job.code,
        media_type=MediaType.ORIGINAL_IMAGE,
        data=b"\xff\xd8image",
        mime_type="image/jpeg",
        original_filename="beach.jpg",
        position=2,
        width=800,
        height=600,
        storage=storage,
    )
    await db.commit()

    assert media.id is not None
    assert media.size == 7
    assert media.position == 2
    assert media.storage_path.startswith(f"jobs/{job.code}/")
    assert await storage.read(media.storage_path) == b"\xff\xd8image"

    await delete_media(db, media, storage)
    assert media.is_deleted is True
    assert not await storage.exists(media.storage_path)
