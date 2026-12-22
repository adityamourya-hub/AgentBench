# Dispatcher connection leak

## Root cause

Three paths in `dispatcher.py` lost a slot, a connection or a counter:

1. `request` caught `Exception`, so a cancelled `send` (a `BaseException`) skipped cleanup. The slot, `in_flight` and the connection leaked.
2. `_acquire` took a slot and then called `connect()`. If connecting failed or was cancelled, the slot was never returned.
3. `_discard` released the slot only after `close()` succeeded. If `close()` raised or was cancelled, the slot leaked, and a `close()` error replaced the original exception.

## Reproduce

Use `max_connections=1` with a blocking `send`. Cancel the request, then make another. Before the fix, the second request hangs. See `test_cancel_during_send_restores_state_and_closes_connection`.

## Changes

- `request` catches `BaseException`, so cancellation and timeouts discard the connection.
- `_acquire` releases the slot if `connect()` fails or is cancelled.
- `_discard` closes in `try`/`finally`, drops `close()` errors, and always frees the slot.
- `tests/test_cancellation.py` covers each path.

## Trade-off

`close()` errors are silently dropped on the failure path, since the connection is already unusable. `aclose()` is unchanged.
