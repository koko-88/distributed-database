---
name: verify
description: Drive the Simple Banking boilerplate through its HTTP API, Swagger, or worktree commands and save evidence of a real run. Use after changes to the API, Docker Compose, or worktree setup.
---

# Verify Simple Banking

## Launch

Use PowerShell 7.2 or newer from the worktree root with uv and a local Linux Docker engine. On Windows the script uses Docker Desktop's `desktop-linux` context. Run each command and check its exit code.

```powershell
./scripts/dev.ps1 setup
./scripts/dev.ps1 up
```

Setup creates the local settings file when needed and synchronizes the locked Python environment. Up starts three CockroachDB nodes and HAProxy, initializes a fresh cluster, waits for SQL through the proxy, and then starts the API. The first start on empty volumes can take several minutes. The Swagger URL printed by up belongs to this worktree. The boilerplate uses the initialized `defaultdb` and needs no seed data.

Run `down` during cleanup for any stack you started. Use a dedicated worktree for a journey that stops a stack or needs empty volumes.

## Doctor

```powershell
$doctorText = ./scripts/dev.ps1 doctor -Json
if ($LASTEXITCODE -ne 0) { throw ($doctorText -join "`n") }
$doctor = $doctorText | ConvertFrom-Json
if (!$doctor.sqlReady -or !$doctor.apiReady) { throw 'The worktree is not ready.' }
```

Check that `worktree` is the intended checkout. `composeProject` identifies its three volumes and network. `apiUrl` is the URL to drive. Use the reported active ports. A zero requested port lets the service choose an available loopback port. Reserve `up -Demo` for a run that needs the fixed demo ports.

## Drive

Choose a journey from the [feature map](features/README.md). Use HTTP requests against `apiUrl` for the API. To run the complete local check command, run `./scripts/dev.ps1 check`. It checks loopback bindings and Git exclusion of local settings, runs Ruff and pytest, and audits the locked dependencies.

## Evidence

Create a run directory in the worktree under `.dev/evidence/`. Save the launch command and output, doctor JSON, the action you drove, and the result. Save a SQL result when the journey claims a database effect. Capture a browser screenshot if the claim concerns what a person sees in the browser.

```powershell
$evidence = Join-Path (Get-Location) ('.dev/evidence/' + [Guid]::NewGuid().ToString('n'))
New-Item -ItemType Directory -Path $evidence | Out-Null
$doctorText | Set-Content -LiteralPath (Join-Path $evidence 'doctor.json')
```

## Cleanup

```powershell
./scripts/dev.ps1 down
if ($LASTEXITCODE -ne 0) { throw 'The worktree did not stop.' }
if (!(Test-Path -LiteralPath (Join-Path $evidence 'doctor.json'))) {
    throw 'Cleanup removed the proof.'
}
```

Down stops the owned API process and Compose services. It keeps the worktree's database volumes for a later restart. When using a disposable worktree, move the evidence to a retained location before archiving the checkout. Remove scratch data only when it was created for this verification run and its owning Compose project is confirmed.

## Helpers

Use `scripts/dev.ps1` with `setup`, `up`, `doctor -Json`, `check`, and `down` as shown above.
