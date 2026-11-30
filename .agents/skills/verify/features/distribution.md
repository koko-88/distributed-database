# Load and node failure

Send overlapping transfers through the running API, then verify that a new transfer succeeds with one database node stopped.

## Sub-features

- Six overlapping requests per batch, with persisted transfers and reconciled balances.
- The test counts successful transfers by `transfers.gateway_node_id` and requires all three SQL gateways.
- One CockroachDB node stopped and restored during the verification run.

## How to get to it (user POV)

Send `POST /transfers` to the URL printed by `up`. Open the HAProxy stats URL printed by `up` to observe the node states. Run the fault test on a verification stack you own.

## Driving it with pytest and Docker Compose

Run `./scripts/dev.ps1 check` with all nodes up. The load check sends 30 transfers in batches of six, checks the SQL rows and balances, and prints the count per gateway.

For the outage demo, open two accounts in Swagger. Use the Compose project from [doctor](../SKILL.md) to check the `voting_replicas` column. Each banking range needs three voters for this demo.

```powershell
$compose = @('--context', $doctor.dockerContext, 'compose', '--project-name', $doctor.composeProject)
docker @compose exec -T roach1 /cockroach/cockroach sql --insecure --database=defaultdb `
    --execute 'SHOW RANGES FROM TABLE accounts; SHOW RANGES FROM TABLE transfers; SHOW RANGES FROM TABLE idempotency_keys;'
```

Keep the API running and stop one node.

```powershell
docker @compose stop roach1
```

When HAProxy shows `roach1` as `DOWN` or `MAINT`, submit a new transfer in the same Swagger tab. Save its `201` response and read both balances. Start the node again and confirm it returns to `UP`.

```powershell
docker @compose start roach1
```

## Gotchas

Run the Compose commands from the repository root. Restore the node before cleanup if the demo is interrupted.
