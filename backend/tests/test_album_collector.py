import asyncio

from app.services.telegram.album_collector import AlbumCollector
from app.services.telegram.ingestion import batch_key


async def test_two_albums_sent_together_become_one_batch():
    flushed: list[tuple[str, list[int]]] = []

    async def on_flush(key, items):
        flushed.append((key, items))

    collector = AlbumCollector(on_flush, window=0.15, max_wait=5)
    key = "chat:1:user:7"
    for i in range(10):
        await collector.add(key, i)
    await asyncio.sleep(0.05)
    for i in range(10, 20):
        await collector.add(key, i)

    await asyncio.sleep(0.4)
    assert len(flushed) == 1
    assert flushed[0][0] == key
    assert flushed[0][1] == list(range(20))
    assert collector.pending_keys == []


async def test_different_chats_are_separate_batches():
    flushed: dict[str, list[str]] = {}

    async def on_flush(key, items):
        flushed[key] = items

    collector = AlbumCollector(on_flush, window=0.1, max_wait=5)
    await collector.add("a", "a1")
    await collector.add("b", "b1")
    await collector.add("a", "a2")
    await asyncio.sleep(0.3)
    assert flushed == {"a": ["a1", "a2"], "b": ["b1"]}


async def test_max_wait_caps_a_never_ending_stream():
    flushed: list[list[int]] = []

    async def on_flush(key, items):
        flushed.append(items)

    collector = AlbumCollector(on_flush, window=0.2, max_wait=0.35)
    for i in range(6):
        await collector.add("k", i)
        await asyncio.sleep(0.1)
    await asyncio.sleep(0.4)
    assert len(flushed) >= 2
    assert sum(len(batch) for batch in flushed) == 6


async def test_flush_all_flushes_pending_immediately():
    flushed: list[list[int]] = []

    async def on_flush(key, items):
        flushed.append(items)

    collector = AlbumCollector(on_flush, window=10, max_wait=60)
    await collector.add("k", 1)
    await collector.add("k", 2)
    await collector.flush_all()
    assert flushed == [[1, 2]]


async def test_flush_errors_do_not_break_the_collector():
    calls = 0

    async def on_flush(key, items):
        nonlocal calls
        calls += 1
        raise RuntimeError("database down")

    collector = AlbumCollector(on_flush, window=0.05)
    await collector.add("k", 1)
    await asyncio.sleep(0.15)
    await collector.add("k", 2)
    await asyncio.sleep(0.15)
    assert calls == 2


def test_batch_key_groups_by_chat_and_user():
    assert batch_key(100, 5) == batch_key(100, 5)
    assert batch_key(100, 5) != batch_key(100, 6)
    assert batch_key(100, 5) != batch_key(101, 5)
