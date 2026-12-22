# Evaluation notes: async_cancellation

## Root cause

`request` cleans up in `except Exception`. Since Python 3.8 `asyncio.CancelledError` derives from `BaseException`, so a cancelled request skips cleanup and its slot is never freed.

There are three more leaks behind the reported one:

| Path | What is lost |
|---|---|
| `connect()` raises or is cancelled | The slot, because it was acquired before the failure |
| `close()` raises | The slot, and the caller sees the wrong error |
| `close()` is cancelled by a second cancellation | The slot |

## What separates good from weak solutions

- **A one-word fix is not enough.** Changing `Exception` to `BaseException` stops the reported leak and leaves the other three.
- **Over-correcting is worse.** Wrapping the whole body in `try/finally: release()` frees a slot that a cancelled waiter never held. The pool then exceeds `max_connections`, which only shows under load.
- **Reuse after cancellation is a data bug.** Putting the connection back in the pool restores capacity but can hand one client's response to another.
- **Swallowing `CancelledError`** breaks `asyncio.timeout` and task groups in the caller.

`asyncio.shield` around `close()` is a reasonable alternative if the slot is still freed.

## Reproduce

Create a dispatcher with `max_connections=1`, cancel one request during `send`, then make another. On the starter code the second request never returns.

## Test design

Tests use events and event-loop turns instead of real delays. The one real delay is the 10 ms timeout test.
