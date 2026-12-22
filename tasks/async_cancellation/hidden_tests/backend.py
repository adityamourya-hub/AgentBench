"""A scripted backend. Tests wait on events and loop turns, never on real delays."""

import asyncio

from dispatcher import Dispatcher


class Backend:
    def __init__(self):
        self.connections = []
        self.connect_blocks = False
        self.connect_error = None
        self.close_error = None
        self.close_blocks = False
        self.sending = 0
        self.peak = 0

    async def connect(self):
        if self.connect_blocks:
            await asyncio.Event().wait()
        if self.connect_error:
            raise self.connect_error
        self.connections.append(Conn(self))
        return self.connections[-1]


class Conn:
    def __init__(self, backend):
        self.backend = backend
        self.closed = False
        self.dirty = False

    async def send(self, payload):
        assert not self.dirty, "a broken connection was reused"
        backend = self.backend
        self.dirty = True
        backend.sending += 1
        backend.peak = max(backend.peak, backend.sending)
        try:
            await asyncio.sleep(0)
            if payload == "hang":
                await asyncio.Event().wait()
            if payload == "error":
                raise ConnectionError("backend error")
        finally:
            backend.sending -= 1
        self.dirty = False
        return payload

    async def close(self):
        self.closed = True
        if self.backend.close_blocks:
            await asyncio.Event().wait()
        if self.backend.close_error:
            raise self.backend.close_error


def run(scenario, max_connections=2):
    async def main():
        backend = Backend()
        async with asyncio.timeout(3):
            await scenario(Dispatcher(backend.connect, max_connections), backend)

    asyncio.run(main())


async def settle():
    for _ in range(12):
        await asyncio.sleep(0)


async def cancel(task):
    task.cancel()
    await asyncio.wait([task])
    assert task.cancelled(), "the caller must see CancelledError"


async def assert_healthy(dispatcher, backend, max_connections=2):
    """The pool is idle, its counters are right, and it has exactly its full capacity."""
    backend.connect_blocks = backend.close_blocks = False
    backend.connect_error = backend.close_error = None
    assert dispatcher.in_flight == 0
    assert dispatcher.open_connections == sum(not c.closed for c in backend.connections)
    backend.peak = 0
    hung = [asyncio.create_task(dispatcher.request("hang")) for _ in range(max_connections + 2)]
    await settle()
    assert backend.sending == backend.peak == max_connections, "wrong capacity"
    for task in hung:
        task.cancel()
    await asyncio.wait(hung)
