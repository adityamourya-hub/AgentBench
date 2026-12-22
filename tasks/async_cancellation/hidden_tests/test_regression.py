import asyncio
import inspect

import pytest
from backend import run
from dispatcher import Connection, Dispatcher, DispatcherClosed


def test_signatures():
    assert list(inspect.signature(Dispatcher).parameters) == ["connect", "max_connections"]
    request = inspect.signature(Dispatcher.request).parameters
    assert list(request) == ["self", "payload", "timeout"]
    assert request["timeout"].kind is inspect.Parameter.KEYWORD_ONLY
    assert callable(Connection.send) and callable(Connection.close)


def test_healthy_connections_are_reused():
    async def scenario(dispatcher, backend):
        for _ in range(5):
            await dispatcher.request("a")
        assert len(backend.connections) == 1
        assert dispatcher.open_connections == 1

    run(scenario)


def test_concurrency_is_bounded_and_used():
    async def scenario(dispatcher, backend):
        results = await asyncio.gather(*(dispatcher.request(str(i)) for i in range(10)))
        assert results == [str(i) for i in range(10)]
        assert backend.peak == 3
        assert len(backend.connections) == 3

    run(scenario, max_connections=3)


def test_aclose_closes_idle_connections():
    async def scenario(dispatcher, backend):
        await dispatcher.request("a")
        await dispatcher.aclose()
        assert backend.connections[0].closed
        assert dispatcher.open_connections == 0
        with pytest.raises(DispatcherClosed):
            await dispatcher.request("a")

    run(scenario)


def test_invalid_size():
    with pytest.raises(ValueError):
        Dispatcher(None, 0)
