# Connection leak in `Dispatcher`

## Root cause
Cleanup assumed every request either succeeds or raises `Exception`, and that cleanup itself succeeds:

- `asyncio.CancelledError` is a `BaseException`, so a cancelled `send` leaked its slot, connection and `in_flight` count.
- A failed or cancelled `connect` never released its slot.
- If `close()` raised or was cancelled, the slot stayed taken, `open_connections` stayed high, and a close error replaced the original outcome.

## Reproduce
With `max_connections=1`, make `send` hang, start a request, cancel its task, then make another request: it waits forever.

## Changes
- `request` discards the connection on any `BaseException`.
- `_acquire` releases the slot if `connect` does not succeed.
- `_discard` frees the slot and updates the count in `finally`; it logs, rather than raises, an `Exception` from `close()`.

## Trade-offs
- A second cancellation can cut `close()` short. The connection is then dropped and no longer counted, although its socket may stay open until garbage collection. Shielding `close()` would avoid that, but could leave unbounded background closes.
- `aclose()` is unchanged: if one `close()` raises, the rest stay idle until it is called again.
