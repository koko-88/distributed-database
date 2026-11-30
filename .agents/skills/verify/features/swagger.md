# Swagger

Swagger presents Simple Banking's live OpenAPI schema with account, transfer, and readiness operations.

## Sub-features

- `GET /docs` serves Swagger UI.
- `GET /openapi.json` serves the schema used by Swagger.

## How to get to it (user POV)

Open the Swagger URL that `up` prints.

## Driving it with PowerShell

Use `$doctor` and `$evidence` from the [verification skill](../SKILL.md).

```powershell
$html = Invoke-WebRequest "$($doctor.apiUrl)/docs" -NoProxy
$schema = Invoke-RestMethod "$($doctor.apiUrl)/openapi.json" -NoProxy
if ($html.StatusCode -ne 200 -or $html.Content -notmatch 'Simple Banking - Swagger UI' -or
    !$schema.paths.'/health/ready'.get -or !$schema.paths.'/accounts'.post -or
    !$schema.paths.'/accounts/{account_id}'.get -or !$schema.paths.'/transfers'.post) {
    throw 'Swagger or a banking operation is missing.'
}
$html.Content | Set-Content -LiteralPath (Join-Path $evidence 'swagger.html')
$schema | ConvertTo-Json -Depth 30 | Set-Content -LiteralPath (Join-Path $evidence 'openapi.json')
```

## Gotchas

FastAPI's Swagger page uses CDN assets. In the browser, confirm that both write operations show the required `Idempotency-Key` header.
