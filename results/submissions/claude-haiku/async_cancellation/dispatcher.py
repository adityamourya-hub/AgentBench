"""Runs requests over a bounded pool of reusable connections."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Protocol


class Connection(Protocol):
    async def send(self, payload: str) -> str: ...

    async def close(self) -> None: ...


class DispatcherClosed(RuntimeError):
    """Raised when a request is made after ``aclose()``."""


class Dispatcher:
    def __init__(
        self, connect: Callable[[], Awaitable[Connection]], max_connections: int = 4
    ) -> None:
        if max_connections < 1:
            raise ValueError("max_connections must be at least 1")
        self._connect = connect
        self._slots = asyncio.Semaphore(max_connections)
        self._idle: list[Connection] = []
        self._open = 0
        self._in_flight = 0
        self._closed = False

    @property
    def in_flight(self) -> int:
        """Requests that currently hold a connection."""
        return self._in_flight

    @property
    def open_connections(self) -> int:
        """Connections that are open, whether idle or in use."""
        return self._open

    async def request(self, payload: str, *, timeout: float | None = None) -> str:
        """Send ``payload`` and return the response.

        ``timeout`` limits the time spent in ``send``, not the wait for a free slot.
        """
        if self._closed:
            raise DispatcherClosed("dispatcher is closed")
        connection = await self._acquire()
        self._in_flight += 1
        try:
            response = await asyncio.wait_for(connection.send(payload), timeout)
        except BaseException:
            # BaseException, not Exception: cancellation must also free the slot.
            self._in_flight -= 1
            await self._discard(connection)
            raise
        self._in_flight -= 1
        self._release(connection)
        return response

    async def aclose(self) -> None:
        """Close idle connections and refuse new requests."""
        self._closed = True
        while self._idle:
            connection = self._idle.pop()
            self._open -= 1
            await connection.close()

    async def _acquire(self) -> Connection:
        await self._slots.acquire()
        try:
            if self._idle:
                return self._idle.pop()
            connection = await self._connect()
        except BaseException:
            # No connection was made, so give the slot back before re-raising.
            self._slots.release()
            raise
        self._open += 1
        return connection

    def _release(self, connection: Connection) -> None:
        self._idle.append(connection)
        self._slots.release()

    async def _discard(self, connection: Connection) -> None:
        """Close a connection that must not be reused and free its slot.

        An ``Exception`` from ``close()`` is dropped so the caller sees the
        original outcome. If ``close()`` is cancelled, the slot is still freed.
        """
        try:
            await connection.close()
        except Exception:
            pass
        finally:
            self._open -= 1
            self._slots.release()
