# Trading through a feed that breaks

This works one large order through a recorded bitcoin order book while the data feed drops messages, repeats them, stalls or disconnects. The client has to notice, stop, recover and carry on without breaking its limits. Everything runs on the recording's own clock, so the same input always gives the same orders. No order goes to an exchange.

## What it protects against

| Problem | Response |
|---|---|
| A message is missing | Each update names the one before it. On a mismatch the client stops, asks for a new snapshot and rebuilds |
| The snapshot is lost too | It asks again after a second |
| A message arrives twice | Ignored |
| Data is late | No new order when the latest data is over one second old, even if the connection looks healthy |
| The connection drops | Anything still in flight on it is discarded, including old snapshots |
| An order's outcome is unknown | Nothing else is sent until the report arrives |
| The position limit is near | The order is cut to the room left, or not sent |
| Part of an order fills | The rest is cancelled, and a later order picks it up |
| Time runs out | The last five seconds accept a slightly worse price. Whatever is missing is reported |
