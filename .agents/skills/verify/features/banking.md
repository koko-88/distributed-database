# Accounts and transfers

Open accounts, transfer money, and read the resulting balances.

## Sub-features

- `POST /accounts` creates an account. `GET /accounts/{account_id}` returns its current balance.
- `POST /transfers` moves money between accounts.
- Reusing a UUID `Idempotency-Key` with the same request returns its saved status and body. A changed request with the same key returns `409`.

## How to get to it (user POV)

Open `/docs` at the URL printed by `up`. Use **Try it out** on `POST /accounts` twice, with opening balances of `10000` and `2000`. Generate a new UUID for each operation. Use the returned account IDs and a third UUID on `POST /transfers` to send `1500`. Read both accounts and repeat the transfer with its original key. Expect the same transfer ID and balances of `8500` and `3500`.

## Driving it with pytest and HTTP

Follow [launch and doctor](../SKILL.md). Run the banking checks against that worktree.

```powershell
./scripts/dev.ps1 check 2>&1 | Tee-Object -FilePath (Join-Path $evidence 'banking.txt')
if ($LASTEXITCODE -ne 0) { throw 'Banking checks failed.' }
```

The tests check that replay returns the original transfer and that SQL has one row for the key. A separate check injects one `40001` into CockroachDB and confirms the retried transfer changes each balance once.

## Gotchas

Reuse the original UUID when retrying a write. Generate a fresh UUID for each new operation.
