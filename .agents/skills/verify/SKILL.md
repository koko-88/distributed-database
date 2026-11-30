---
name: verify
description: Verify Simple Banking through its HTTP API and CockroachDB cluster. Use after changes to accounts, transfers, transaction retries, Swagger, or Docker Compose.
---

# Verify Simple Banking

## Launch

Use PowerShell 7.2 or newer from the repository root with uv and a local Linux Docker engine. On Windows the script uses Docker Desktop's `desktop-linux` context.

```powershell
./scripts/dev.ps1 setup
if ($LASTEXITCODE -ne 0) { throw 'Setup failed.' }
$evidence = Join-Path (Get-Location) ('.dev/evidence/' + [Guid]::NewGuid().ToString('n'))
New-Item -ItemType Directory -Path $evidence | Out-Null
./scripts/dev.ps1 up
if ($LASTEXITCODE -ne 0) { throw 'Launch failed. Run down for this stack.' }
```

Setup synchronizes the locked environment. Up starts three CockroachDB nodes and HAProxy, initializes the cluster, applies `schema.sql` in `defaultdb`, and starts the API. The first start on empty volumes can take several minutes. The API is ready once it can query `accounts` through HAProxy. The checks create their own accounts through the API.

Run `down` during cleanup for any stack you started.

## Doctor

```powershell
$doctorText = ./scripts/dev.ps1 doctor -Json
if ($LASTEXITCODE -ne 0) { throw ($doctorText -join "`n") }
$doctor = $doctorText | ConvertFrom-Json
if (!$doctor.sqlReady -or !$doctor.apiReady) { throw 'The worktree is not ready.' }
$doctorText | Set-Content -LiteralPath (Join-Path $evidence 'doctor.json')
```

Check that `worktree` is the intended checkout. `composeProject` identifies its three volumes and network. `apiUrl` is the URL to drive. Use the reported active ports. A zero requested port lets the service choose an available loopback port. Reserve `up -Demo` for a run that needs the fixed demo ports.

## Drive

Run `./scripts/dev.ps1 check` for transfer replay, concurrent writes, SQL gateway counts, and serialization retry. Use the [node failure demo](features/distribution.md) for the outage check.

## Evidence

Keep the launch output, doctor JSON, and results under `.dev/evidence/`. For the outage demo, record the node status, the successful response, and the final balances.

## Cleanup

```powershell
./scripts/dev.ps1 down
if ($LASTEXITCODE -ne 0) { throw 'The worktree did not stop.' }
Get-ChildItem -LiteralPath $evidence
```

Run cleanup after a successful or failed journey. Confirm the transcript and doctor JSON still exist. Down stops the owned API process and Compose services and keeps the database volumes. Copy the evidence out before archiving a disposable worktree.

## Helpers

Use `scripts/dev.ps1` with `setup`, `up`, `doctor -Json`, `check`, and `down`.
