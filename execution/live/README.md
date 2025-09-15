# Trading through a feed that breaks

This works one large order through a recorded bitcoin order book while the data feed drops messages, repeats them, stalls or disconnects. The client has to notice, stop, recover and carry on without breaking its limits. Everything runs on the recording's own clock, so the same input always gives the same orders. No order goes to an exchange.

## What it protects against

| Problem | Response |
|---|---|
| A message is missing | Each update names the one before it. On a mismatch the client stops, asks for a new snapshot and rebuilds |
| The snapshot is lost too | It asks again after a second |
| A message arrives twice | Ignored |
