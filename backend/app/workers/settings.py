"""ARQ worker entrypoint: `arq app.workers.settings.WorkerSettings`."""

from arq import cron

from app.config import get_settings
from app.core.logging import configure_logging
from app.services.queue import QUEUE_NAME, redis_settings
from app.services.storage import get_storage
from app.workers.ai import regenerate_caption, regenerate_image
from app.workers.jobs import cleanup_temp_files, poll_image_batch, poll_image_batches, run_pipeline
from app.workers.music import analyze_music_library
from app.workers.publishing import publish_job
from app.workers.video import rerender_video

BATCH_POLL_MINUTES = set(range(0, 60, 2))


async def startup(ctx: dict) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    ctx["settings"] = settings
    ctx["storage"] = get_storage()
    await cleanup_temp_files(ctx)


async def shutdown(ctx: dict) -> None:
    from app.database import engine

    await engine.dispose()


class WorkerSettings:
    functions = [run_pipeline, publish_job, regenerate_caption, regenerate_image, rerender_video, cleanup_temp_files, poll_image_batch, poll_image_batches, analyze_music_library]
    cron_jobs = [
        cron(cleanup_temp_files, minute={15}, run_at_startup=False),
        cron(poll_image_batches, minute=BATCH_POLL_MINUTES, run_at_startup=True),
    ]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = redis_settings()
    queue_name = QUEUE_NAME
    max_jobs = 4
    job_timeout = 3600
    max_tries = 2
    keep_result = 3600
