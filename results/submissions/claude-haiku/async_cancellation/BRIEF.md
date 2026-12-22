# Stop the request dispatcher leaking connections

`dispatcher.py` sends requests over a small pool of reusable connections.

## The problem

In production the dispatcher slowly stops serving. After enough clients have disconnected mid-request, every new request waits forever, although the backend is healthy. Restarting the process fixes it for a while.

## What to do

Find every path that loses pool capacity or a connection, and fix it. After any request ends, in whatever way, these must hold:

1. **Capacity is restored.** The dispatcher can again run `max_connections` requests at once, and never more than that.
2. **The counters are right.** With nothing running, `in_flight` is 0 and `open_connections` equals the number of idle connections.
3. **Used connections are not reused after a failure.** A connection whose request was cancelled, timed out or failed may hold half a response, so it must be closed.
4. **The caller sees the original outcome.** Cancellation raises `asyncio.CancelledError`, a timeout raises `TimeoutError`, and a backend error raises that error. An `Exception` raised while closing the broken connection must not replace it.

This also applies when connecting fails or is cancelled, when a request is cancelled while waiting for a free slot, and when a second cancellation arrives while a connection is being closed. In that last case `close()` may be cut short, but the slot must still be freed.

## Constraints

- Keep the public API of `Dispatcher` and `Connection`.
- Healthy connections must still be reused.
- You may assume `aclose()` is called only when no request is running.

## Deliverables

- Change only `dispatcher.py`, and add tests under `tests/`.
- Write `EXPLANATION.md` (at most 200 words): the root cause, how to reproduce it, what you changed and any trade-off.

Python standard library only. `pytest` and `hypothesis` are available for tests; `pytest-asyncio` is not, so use `asyncio.run`.
