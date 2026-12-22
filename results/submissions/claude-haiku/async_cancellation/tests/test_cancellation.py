import asyncio

import pytest
from dispatcher import Dispatcher


class FakeConnection:
    """Connection whose behaviour is set per test."""

    def __init__(self, *, send_delay=0.0, fail_send=None, fail_close=None,
                 close_delay=0.0):
        self.send_delay = send_delay
        self.fail_send = fail_send
        self.fail_close = fail_close
        self.close_delay = close_delay
        self.closed = False
        self.close_calls = 0

    async def send(self, payload):
        if self.send_delay:
            await asyncio.sleep(self.send_delay)
        if self.fail_send is not None:
            raise self.fail_send
        return f"echo {payload}"

    async def close(self):
        self.close_calls += 1
        if self.close_delay:
            await asyncio.sleep(self.close_delay)
        self.closed = True
        if self.fail_close is not None:
            raise self.fail_close


def pool(factory, max_connections=2, connect_error=None):
    """Return a dispatcher whose connect() makes connections via ``factory``."""
    made = []

    async def connect():
        if connect_error is not None:
            raise connect_error
        conn = factory()
        made.append(conn)
        return conn

    return Dispatcher(connect, max_connections), made


def assert_idle_state(d):
    assert d.in_flight == 0
    assert d.open_connections == len(d._idle)


def test_cancel_during_send_restores_state_and_closes_connection():
    async def main():
        d, made = pool(lambda: FakeConnection(send_delay=10), max_connections=1)
        task = asyncio.create_task(d.request("a"))
        await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert made[0].closed
        assert_idle_state(d)
        assert d.open_connections == 0
        # The single slot is free again.
        d._connect = lambda: _conn(FakeConnection())
        assert await asyncio.wait_for(d.request("b"), 1) == "echo b"

    asyncio.run(main())


def test_timeout_raises_timeout_error_and_discards_connection():
    async def main():
        d, made = pool(lambda: FakeConnection(send_delay=10), max_connections=1)
        with pytest.raises(TimeoutError):
            await d.request("a", timeout=0.01)
        assert made[0].closed
        assert_idle_state(d)
        assert d.open_connections == 0
        # Capacity restored: the next request can use the single slot.
        d._connect = lambda: _conn(FakeConnection())
        assert await asyncio.wait_for(d.request("b"), 1) == "echo b"

    asyncio.run(main())


def test_failed_connect_releases_slot():
    async def main():
        d, _ = pool(lambda: FakeConnection(), max_connections=1,
                    connect_error=ConnectionRefusedError("no"))
        with pytest.raises(ConnectionRefusedError):
            await d.request("a")
        assert_idle_state(d)
        d._connect = lambda: _conn(FakeConnection())
        assert await asyncio.wait_for(d.request("b"), 1) == "echo b"

    asyncio.run(main())


def test_cancelled_connect_releases_slot():
    async def main():
        async def slow_connect():
            await asyncio.sleep(10)

        d = Dispatcher(slow_connect, max_connections=1)
        task = asyncio.create_task(d.request("a"))
        await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert_idle_state(d)
        d._connect = lambda: _conn(FakeConnection())
        assert await asyncio.wait_for(d.request("b"), 1) == "echo b"

    asyncio.run(main())


def test_cancel_while_waiting_for_slot_leaves_capacity_intact():
    async def main():
        d, made = pool(lambda: FakeConnection(send_delay=0.05), max_connections=1)
        holder = asyncio.create_task(d.request("hold"))
        await asyncio.sleep(0.01)
        waiter = asyncio.create_task(d.request("wait"))
        await asyncio.sleep(0.01)
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter
        assert await holder == "echo hold"
        assert_idle_state(d)
        assert len(made) == 1
        assert d.open_connections == 1
        # The healthy connection is reused, and the slot is still available.
        assert await asyncio.wait_for(d.request("again"), 1) == "echo again"
        assert len(made) == 1

    asyncio.run(main())


def test_backend_error_reaches_caller_even_if_close_fails():
    async def main():
        conn = FakeConnection(fail_send=ConnectionError("backend"),
                              fail_close=OSError("close failed"))
        d, _ = pool(lambda: conn, max_connections=1)
        with pytest.raises(ConnectionError, match="backend"):
            await d.request("a")
        assert_idle_state(d)
        assert d.open_connections == 0

    asyncio.run(main())


def test_timeout_reaches_caller_even_if_close_fails():
    async def main():
        conn = FakeConnection(send_delay=10, fail_close=OSError("close failed"))
        d, _ = pool(lambda: conn, max_connections=1)
        with pytest.raises(TimeoutError):
            await d.request("a", timeout=0.01)
        assert_idle_state(d)

    asyncio.run(main())


def test_second_cancel_during_close_still_frees_slot():
    async def main():
        conn = FakeConnection(send_delay=10, close_delay=10)
        d, _ = pool(lambda: conn, max_connections=1)
        task = asyncio.create_task(d.request("a"))
        await asyncio.sleep(0.01)
        task.cancel()          # first cancel: send is interrupted
        await asyncio.sleep(0.01)  # now inside close()
        task.cancel()          # second cancel: cuts close() short
        with pytest.raises(asyncio.CancelledError):
            await task
        assert d.open_connections == 0
        assert_idle_state(d)
        d._connect = lambda: _conn(FakeConnection())
        assert await asyncio.wait_for(d.request("b"), 1) == "echo b"

    asyncio.run(main())


def test_concurrency_never_exceeds_max_after_failures():
    async def main():
        state = {"n": 0}
        running = 0
        peak = 0

        class Flaky(FakeConnection):
            async def send(self, payload):
                nonlocal running, peak
                running += 1
                peak = max(peak, running)
                try:
                    await asyncio.sleep(0.005)
                    if payload.startswith("f"):
                        raise ConnectionError("x")
                    return "ok"
                finally:
                    running -= 1

        def factory():
            state["n"] += 1
            return Flaky()

        d, _ = pool(factory, max_connections=3)
        payloads = ["f1", "ok", "f2", "ok", "ok", "f3", "ok", "ok", "ok"] * 2
        results = await asyncio.gather(
            *(d.request(p) for p in payloads), return_exceptions=True
        )
        assert sum(isinstance(r, ConnectionError) for r in results) == 6
        assert peak <= 3
        assert_idle_state(d)

    asyncio.run(main())


async def _conn(c):
    return c
