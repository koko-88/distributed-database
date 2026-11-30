# Swagger

Swagger presents Simple Banking's live OpenAPI schema and its readiness operation.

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
    !$schema.paths.'/health/ready'.get) { throw 'Swagger or its readiness operation is missing.' }
$html.Content | Set-Content -LiteralPath (Join-Path $evidence 'swagger.html')
$schema | ConvertTo-Json -Depth 30 | Set-Content -LiteralPath (Join-Path $evidence 'openapi.json')
```

## Gotchas

FastAPI's Swagger page uses CDN assets. For a browser check, open the page and confirm that Swagger renders the readiness operation.
