import asyncio

import pytest
from backend import assert_healthy, cancel, run, settle


def test_cancel_during_send_restores_capacity():
    async def scenario(dispatcher, backend):
        for _ in range(5):
            task = asyncio.create_task(dispatcher.request("hang"))
            await settle()
            await cancel(task)
        await assert_healthy(dispatcher, backend)

    run(scenario)


def test_cancelled_connection_is_closed():
    async def scenario(dispatcher, backend):
        task = asyncio.create_task(dispatcher.request("hang"))
        await settle()
        await cancel(task)
        assert backend.connections[0].closed
        assert dispatcher.open_connections == 0
        assert dispatcher.in_flight == 0

    run(scenario)


def test_failed_connect_restores_capacity():
    async def scenario(dispatcher, backend):
        backend.connect_error = OSError("refused")
        for _ in range(3):
            with pytest.raises(OSError, match="refused"):
                await dispatcher.request("a")
        await assert_healthy(dispatcher, backend)

    run(scenario)


def test_cancel_during_connect_restores_capacity():
    async def scenario(dispatcher, backend):
        backend.connect_blocks = True
        for _ in range(3):
            task = asyncio.create_task(dispatcher.request("a"))
            await settle()
            await cancel(task)
        await assert_healthy(dispatcher, backend)

    run(scenario)


def test_waiting_request_proceeds_after_a_cancellation():
    async def scenario(dispatcher, backend):
        first = asyncio.create_task(dispatcher.request("hang"))
        await settle()
        second = asyncio.create_task(dispatcher.request("b"))
        await settle()
        await cancel(first)
        assert await second == "b"

    run(scenario, max_connections=1)
