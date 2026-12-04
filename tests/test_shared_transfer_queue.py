import asyncio
from types import SimpleNamespace

import pytest

from app.media.user_transfer import (SMALL_FILE_LIMIT, admit_transfer, admit_transfer_from_worker,
                                     notify_queue, queue_counts, transfer_scope)


@pytest.mark.asyncio
async def test_direct_mirror_and_media_share_slots_but_small_bypasses():
    first_three = asyncio.Event()
    release = asyncio.Event()
    queued = asyncio.Event()
    admitted = []

    @transfer_scope
    async def transfer(message, size, worker=False):
        async def waiting(position):
            assert position == 1
            queued.set()
        notify_queue(waiting)
        if worker:
            await asyncio.to_thread(admit_transfer_from_worker, size)
        else:
            await admit_transfer(size)
        admitted.append(message.from_user.id)
        if len(admitted) == 3:
            first_three.set()
        if size > SMALL_FILE_LIMIT:
            await release.wait()

    def event(i):
        return SimpleNamespace(from_user=SimpleNamespace(id=i), chat=SimpleNamespace(id=i, type="private"))

    tasks = [asyncio.create_task(transfer(event(i), SMALL_FILE_LIMIT + 1)) for i in (1, 2, 3)]
    try:
        await asyncio.wait_for(first_three.wait(), 2)
        tasks.append(asyncio.create_task(transfer(event(4), SMALL_FILE_LIMIT + 1, worker=True)))
        await asyncio.wait_for(queued.wait(), 2)
        assert queue_counts() == (3, 1)
        await transfer(event(5), SMALL_FILE_LIMIT)
        assert admitted == [1, 2, 3, 5]
        release.set()
        await asyncio.wait_for(asyncio.gather(*tasks), 2)
        assert admitted == [1, 2, 3, 5, 4]
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    assert queue_counts() == (0, 0)
