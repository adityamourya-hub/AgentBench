"""Pool capacity and connections survive every way a request can end."""

import asyncio

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from dispatcher import Dispatcher

SIZE = 2


class Connection:
    def __init__(self, pool):
        self.pool = pool
        self.closed = False
        self.tainted = False

    async def send(self, payload):
        assert not self.closed and not self.tainted, "reused a bad connection"
        self.pool.active += 1
        self.pool.peak = max(self.pool.peak, self.pool.active)
        try:
            if payload == "hang":
                await asyncio.Event().wait()
            await asyncio.sleep(0)
            if payload == "boom":
                raise ConnectionError("backend error")
            return payload
        except BaseException:
            self.tainted = True
            raise
        finally:
            self.pool.active -= 1

    async def close(self):
        try:
            if self.pool.close_mode == "hang":
                await asyncio.Event().wait()
            await asyncio.sleep(0)
            if self.pool.close_mode == "error":
                raise OSError("close failed")
        finally:
            self.closed = True


class Pool:
    def __init__(self, size=SIZE):
        self.opened = []
        self.active = self.peak = 0
        self.connect_mode = self.close_mode = "ok"
        self.dispatcher = Dispatcher(self.connect, size)

    async def connect(self):
        if self.connect_mode == "hang":
            await asyncio.Event().wait()
        if self.connect_mode == "error":
            raise OSError("connect failed")
        self.opened.append(Connection(self))
        return self.opened[-1]

    def start(self, payload="hang", timeout=None):
        return asyncio.create_task(self.dispatcher.request(payload, timeout=timeout))

    async def check_healthy(self):
        d = self.dispatcher
        idle = [c for c in self.opened if not c.closed]
        assert d.in_flight == 0
        assert d.open_connections == len(idle)
        assert not any(c.tainted for c in idle)
        self.connect_mode = self.close_mode = "ok"
        tasks = [self.start() for _ in range(SIZE + 1)]
        await settle()
        assert d.in_flight == self.active == SIZE
        await cancel(*tasks)
        assert d.in_flight == d.open_connections == 0


async def settle():
    for _ in range(20):
        await asyncio.sleep(0)


async def cancel(*tasks):
    for task in tasks:
        task.cancel()
    results = await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), 1)
    assert all(isinstance(r, asyncio.CancelledError) for r in results)


@pytest.mark.parametrize("close_mode", ["ok", "error"])
@pytest.mark.parametrize(
    "payload, timeout, expected",
    [
        ("hang", None, asyncio.CancelledError),
        ("hang", 0.01, TimeoutError),
        ("hang", 0, TimeoutError),
        ("boom", None, ConnectionError),
    ],
)
def test_failed_send(close_mode, payload, timeout, expected):
    async def main():
        pool = Pool()
        pool.close_mode = close_mode
        for _ in range(SIZE + 1):
            task = pool.start(payload, timeout)
            if expected is asyncio.CancelledError:
                await settle()
                task.cancel()
            with pytest.raises(expected):
                await asyncio.wait_for(asyncio.shield(task), 1)
        assert all(c.closed for c in pool.opened)
        await pool.check_healthy()

    asyncio.run(main())


@pytest.mark.parametrize("mode", ["error", "hang"])
def test_failed_or_cancelled_connect(mode):
    async def main():
        pool = Pool()
        pool.connect_mode = mode
        for _ in range(SIZE + 1):
            task = pool.start()
            await settle()
            if mode == "hang":
                await cancel(task)
            else:
                with pytest.raises(OSError, match="connect failed"):
                    await asyncio.wait_for(task, 1)
        await pool.check_healthy()

    asyncio.run(main())


def test_cancelled_while_waiting_for_a_slot():
    async def main():
        pool = Pool()
        holders = [pool.start() for _ in range(SIZE)]
        await settle()
        waiter = pool.start()
        await settle()
        await cancel(waiter)
        await cancel(*holders)
        await pool.check_healthy()

    asyncio.run(main())


@pytest.mark.parametrize("payload, timeout", [("hang", None), ("hang", 0), ("boom", None)])
def test_cancelled_while_closing(payload, timeout):
    async def main():
        pool = Pool()
        pool.close_mode = "hang"
        for _ in range(SIZE + 1):
            task = pool.start(payload, timeout)
            await settle()
            if not task.done() and timeout is None and payload == "hang":
                task.cancel()
                await settle()
            assert not task.done()  # stuck in close()
            await cancel(task)
        await pool.check_healthy()

    asyncio.run(main())


modes = st.sampled_from(["ok", "error", "hang"])
steps = st.one_of(
    st.tuples(
        st.just("start"),
        st.sampled_from(["a", "boom", "hang"]),
        st.sampled_from([None, 0]),
    ),
    st.tuples(st.just("cancel"), st.integers(0, 20)),
    st.tuples(st.just("connect"), modes),
    st.tuples(st.just("close"), modes),
    st.tuples(st.just("tick")),
)


@settings(max_examples=300, deadline=None)
@given(st.lists(steps, max_size=40))
def test_random_interleavings(script):
    async def main():
        pool = Pool()
        tasks = []
        for step, *args in script:
            if step == "start":
                tasks.append(pool.start(*args))
            elif step == "cancel" and tasks:
                tasks[args[0] % len(tasks)].cancel()
            elif step == "connect":
                pool.connect_mode = args[0]
            elif step == "close":
                pool.close_mode = args[0]
            else:
                await asyncio.sleep(0)
        await settle()
        # Cancel repeatedly: a task may be stuck again, this time in close().
        for _ in range(3):
            for task in tasks:
                task.cancel()
            await settle()
        assert all(task.done() for task in tasks)
        assert pool.peak <= SIZE
        await pool.check_healthy()

    asyncio.run(main())
