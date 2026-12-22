import asyncio

import pytest
from dispatcher import Dispatcher, DispatcherClosed


class EchoConnection:
    def __init__(self):
        self.closed = False

    async def send(self, payload):
        if payload == "boom":
            raise ConnectionError("backend error")
        return f"echo {payload}"

    async def close(self):
        self.closed = True


def make_pool(max_connections=2):
    opened = []

    async def connect():
        opened.append(EchoConnection())
        return opened[-1]

    return Dispatcher(connect, max_connections), opened


def test_connection_is_reused():
    async def main():
        dispatcher, opened = make_pool()
        assert await dispatcher.request("a") == "echo a"
        assert await dispatcher.request("b") == "echo b"
        assert len(opened) == 1

    asyncio.run(main())


def test_backend_error_reaches_the_caller():
    async def main():
        dispatcher, _ = make_pool()
        with pytest.raises(ConnectionError):
            await dispatcher.request("boom")

    asyncio.run(main())


def test_closed_dispatcher_refuses_requests():
    async def main():
        dispatcher, _ = make_pool()
        await dispatcher.aclose()
        with pytest.raises(DispatcherClosed):
            await dispatcher.request("a")

    asyncio.run(main())
