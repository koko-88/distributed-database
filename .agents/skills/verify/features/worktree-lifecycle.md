# Worktree lifecycle

Each checkout can prepare its own Python environment, start an API and database cluster, and stop them while retaining the database volumes.

## Sub-features

- `setup` synchronizes the environment and preserves the local settings file.
- `up` starts the worktree stack and prints its URLs.
- `down` stops the worktree's stack and retains its three database volumes.

## How to get to it (user POV)

Run the commands in `scripts/dev.ps1` from each worktree.

## Driving it with PowerShell

Follow [launch and doctor](../SKILL.md) in two worktrees. Run `doctor -Json` in each one after launch. Save both results and require different Compose project names, distinct active ports, and a ready API in each.

Run `down` in the first worktree. Run `doctor -Json` in both worktrees again and save the output. The first should have no active ports. The second should have the same active ports and a ready API. Run `up` again in the first worktree to check that it reuses its volumes.

For a persistence check, send `POST /accounts` with a fresh UUID key and an opening balance of `1234` before shutdown. Save the response. After restart, use the new doctor URL to read the same account with `GET /accounts/{account_id}`. Save the response and check that the ID and balance match.

## Gotchas

Give each worktree dynamic ports unless distinct fixed ports are required. Run checks that stop a stack on a worktree you started for verification.
