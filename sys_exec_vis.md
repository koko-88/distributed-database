# System execution visualization

This file owns the live demo requirements. [Dist DB Final Project](Dist%20DB%20Final%20Project.pdf), pages 1 and 2, defines faculty requirements. Keep the existing presentation and its visual identity. Provide a separate English screen that runs locally offline after dependencies and Docker images are available. Preserve existing banking behavior, tests and terminal commands. Extend them only where needed.

## Presenter workflow

Open the viewer before startup or attach to a running stack. Show current readiness separately from recorded history. Observe startup from either the screen or scripts/dev.ps1 up. Capture real requests from sidebar actions, Swagger and external clients. A sidebar action runs its named scenario directly and explains the requirement and expected evidence. Show failure and unavailable states honestly. Never substitute old logs or simulated successes.

Use the architecture diagram and a chronological sequence of events together. Highlight observed steps and direction. Support Live, Pause, Next Step, Replay and speed control. Playback never resends requests or pauses the database. Let the presenter inspect individual requests during concurrent runs. Include an ERD tab displaying the original local [ERD](ERD.pdf).

## What the inspector shows

Correlate events by request and time. Show actor, HTTP method, path, relevant safe headers, JSON input, endpoint, Pydantic validation, banking function, Psycopg SQL and parameters, affected tables, transaction outcome, retries, gateway when observed, persisted values or readback, response body and status. Show how balances change. Do not expose credentials.

For a transfer the client sends POST /transfers with Idempotency-Key, from_account_id, to_account_id and amount_minor. Uvicorn and FastAPI receive HTTP. Pydantic validates input before banking.transfer runs. Psycopg sends SQL over the PostgreSQL wire protocol. HAProxy routes TCP connections to a CockroachDB SQL gateway. The transaction checks funds, updates accounts and records the transfer and idempotency outcome. Results return through the application to the client. Show the actual shorter path for replays and failures.

Explain ranges, replication, Raft, quorum and leaseholders separately from measured facts. Gateway counts alone cannot prove replica placement or leadership. Label deliberate faults and direct test calls. Never invent HTTP steps for tests calling banking directly.

## Scenarios and evidence

| Action | Demonstration and acceptance evidence |
| --- | --- |
| UC-00 System startup | Compose services, three CockroachDB nodes, HAProxy, schema and API readiness |
| UC-01 Create account | POST /accounts, opening balance, generated ID and stored account |
| UC-02 Read balance | GET /accounts/{id}, matching balance and response |
| UC-03 Transfer | Successful transaction, transfer ID and both balances before and after |
| UC-04 Idempotent sends | Same key and body return the same transfer, changed body returns 409, one row and one debit |
| UC-05 Serialization retry | Deliberate first-attempt 40001, retry and one committed transfer |
| UC-06 Connection failover | Deliberately close first connection, reconnect through HAProxy and verify one transfer |
| UC-07 Node outage | Pause roach1 on the local demo stack, show service during outage, restore and verify readiness |
| UC-08 Concurrent insertions | Run the existing workload with adjustable request count, default 30. Match rows and final balances |
| Load distribution within UC-08 | Show successful transfers per SQL gateway and whether all three participated |

Keep failure injection isolated from ordinary traffic. Support real HTTP failure demonstrations while retaining the original terminal checks. No extra scenarios. Use independent demo accounts and preserve existing data.

## Local operation

Use PowerShell 7.2+ from the project root. Prepare dependencies with `./scripts/dev.ps1 setup` and cache the Compose images before going offline. Swagger UI assets ship with the pinned Python dependency.

1. Start Docker Desktop with its local Linux engine.
2. Run `.\.venv\Scripts\python.exe -m app.viewer` and open http://127.0.0.1:8765.
3. Select System startup or run `./scripts/dev.ps1 up` in another terminal. Wait for API readiness and check each HAProxy backend.
4. Choose a scenario or open Swagger to send your own requests. Select a trace to replay one request. UC-08 supports 1 to 120 transfers with up to six concurrent senders. Small samples may miss gateways. Inspect the actual counts.
5. Let any outage scenario restore the node before stopping. Use Ctrl+C in the viewer terminal and `./scripts/dev.ps1 down` to stop the stack while keeping volumes.

The viewer retains recent events in memory for the current session. Starting it after the stack shows current health and future events. It cannot reconstruct earlier startup steps.
