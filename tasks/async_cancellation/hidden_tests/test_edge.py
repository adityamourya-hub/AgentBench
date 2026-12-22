import asyncio

import pytest
from backend import assert_healthy, cancel, run, settle
from hypothesis import given
from hypothesis import strategies as st


def test_cancel_while_waiting_does_not_add_capacity():
    async def scenario(dispatcher, backend):
        running = [asyncio.create_task(dispatcher.request("hang")) for _ in range(2)]
        await settle()
        for _ in range(3):
            waiting = asyncio.create_task(dispatcher.request("a"))
            await settle()
            await cancel(waiting)
        assert dispatcher.in_flight == 2
        for task in running:
            await cancel(task)
        await assert_healthy(dispatcher, backend)

    run(scenario)


def test_close_failure_does_not_lose_capacity_or_hide_the_error():
    async def scenario(dispatcher, backend):
        backend.close_error = OSError("close failed")
        for _ in range(3):
            with pytest.raises(ConnectionError, match="backend error"):
                await dispatcher.request("error")
        await assert_healthy(dispatcher, backend)

    run(scenario)


def test_close_failure_does_not_hide_cancellation():
    async def scenario(dispatcher, backend):
        backend.close_error = OSError("close failed")
        task = asyncio.create_task(dispatcher.request("hang"))
        await settle()
        await cancel(task)
        await assert_healthy(dispatcher, backend)

    run(scenario)


def test_second_cancellation_during_close():
    async def scenario(dispatcher, backend):
        backend.close_blocks = True
        task = asyncio.create_task(dispatcher.request("hang"))
        await settle()
        task.cancel()
        await settle()
        await cancel(task)
        await settle()
        await assert_healthy(dispatcher, backend)

    run(scenario)


def test_timeout_closes_the_connection():
    async def scenario(dispatcher, backend):
        with pytest.raises(TimeoutError):
            await dispatcher.request("hang", timeout=0.01)
        assert backend.connections[0].closed
        await assert_healthy(dispatcher, backend)

    run(scenario)


EVENTS = ["ok", "error", "cancel_send", "cancel_connect", "connect_error", "close_error"]


@given(st.lists(st.sampled_from(EVENTS), max_size=8), st.integers(1, 3))
def test_any_history_leaves_a_healthy_pool(events, size):
    async def scenario(dispatcher, backend):
        for event in events:
            backend.connect_blocks = event == "cancel_connect"
            backend.connect_error = OSError("x") if event == "connect_error" else None
            backend.close_error = OSError("x") if event == "close_error" else None
            failing = event in ("error", "close_error")
            payload = "hang" if event == "cancel_send" else "error" if failing else "ok"
            task = asyncio.create_task(dispatcher.request(payload))
            await settle()
            task.cancel()
            await asyncio.wait([task])
        await assert_healthy(dispatcher, backend, size)

    run(scenario, size)
