# SQL readiness

The Simple Banking API reports ready after it queries `accounts` through HAProxy.

## Sub-features

- `GET /health/ready` reports whether SQL can serve the API.

## How to get to it (user POV)

Open `/docs` at the URL printed by `up`, then select the `GET /health/ready` operation. A program can request the same route directly.

## Driving it with PowerShell

Use the live worktree and `$doctor` and `$evidence` from the [verification skill](../SKILL.md).

```powershell
$uri = "$($doctor.apiUrl)/health/ready"
$reply = Invoke-WebRequest $uri -NoProxy -SkipHttpErrorCheck
@{
    request = "GET $uri"
    status = $reply.StatusCode
    body = $reply.Content | ConvertFrom-Json
    instance = $reply.Headers['X-DistDB-Instance'] | Select-Object -First 1
} | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $evidence 'readiness.json')
if ($reply.StatusCode -ne 200 -or ($reply.Content | ConvertFrom-Json).status -ne 'ready') {
    throw 'SQL readiness failed.'
}
```

## Gotchas

CockroachDB can finish `init` while its cluster migrations are still running. The application returns HTTP 503 when SQL is unavailable. Check the current worktree's Compose logs before starting another stack.
