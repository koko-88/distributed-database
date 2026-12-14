from uuid import UUID, uuid4

import httpx

from app import banking
from app.events import emit


def _require_response(response, status):
    if response.status_code != status:
        raise RuntimeError(
            f"{response.request.method} {response.request.url.path} returned "
            f"{response.status_code}, expected {status}: {response.text}"
        )
    return response.json()


def _create(client, balance):
    key = uuid4()
    response = client.post(
        "/accounts",
        json={"opening_balance_minor": balance},
        headers={"Idempotency-Key": str(key)},
    )
    account = _require_response(response, 201)
    if account != {"id": str(UUID(account["id"])), "balance_minor": balance}:
        raise RuntimeError(f"Unexpected account response: {account}")
    return account, key, response.headers.get("X-Trace-Id")


def _account_scenario(n, client, port):
    account, key, trace_id = _create(client, 10000)
    if n == 2:
        response = client.get(f"/accounts/{account['id']}")
        if _require_response(response, 200) != account:
            raise RuntimeError("GET account does not match the account created for this demo.")
        trace_id = response.headers.get("X-Trace-Id")

    query = "SELECT id, balance_minor, create_key FROM accounts WHERE id = %s"
    account_id = UUID(account["id"])
    with banking.connect(port) as connection:
        stored = connection.execute(query, (account_id,)).fetchone()
    if stored != (account_id, account["balance_minor"], key):
        raise RuntimeError(f"Persisted account differs from expected account {account_id}.")

    evidence = {"trace_id": trace_id, "account": account, "create_key": str(key), "sql": query}
    title = "Opening balance persisted" if n == 1 else "GET balance matches stored account"
    emit("evidence", title, evidence, trace=evidence["trace_id"] or "")
    return evidence


def _balances(client, accounts):
    balances = {}
    for account in accounts:
        response = client.get(f"/accounts/{account['id']}")
        current = _require_response(response, 200)
        if current["id"] != account["id"]:
            raise RuntimeError(f"GET account returned a different ID: {current}")
        balances[current["id"]] = current["balance_minor"]
    return balances


def _transfer_scenario(n, client, port, token):
    sender, _, _ = _create(client, 10000)
    recipient, _, _ = _create(client, 2000)
    accounts = (sender, recipient)
    before = _balances(client, accounts)
    if before != {account["id"]: account["balance_minor"] for account in accounts}:
        raise RuntimeError(f"Starting balances differ from the creation responses: {before}")

    key = uuid4()
    amount = 1500
    payload = {
        "from_account_id": sender["id"],
        "to_account_id": recipient["id"],
        "amount_minor": amount,
    }
    headers = {"Idempotency-Key": str(key)}
    fault = None
    if n in (5, 6):
        fault = "retry" if n == 5 else "disconnect"
        headers["X-Demo-Token"] = token
        headers["X-Demo-Fault"] = fault

    response = client.post("/transfers", json=payload, headers=headers)
    transfer = _require_response(response, 201)
    if transfer != {"id": str(UUID(transfer["id"])), **payload}:
        raise RuntimeError(f"Unexpected transfer response: {transfer}")
    if fault and response.headers.get("X-Demo-Fault-Applied") != fault:
        raise RuntimeError(f"The local API did not report applying the requested {fault} fault.")
    amount_by_account = {sender["id"]: -amount, recipient["id"]: amount}
    expected = {
        account: balance + amount_by_account[account] for account, balance in before.items()
    }
    after = _balances(client, accounts)

    sender_id = UUID(sender["id"])
    recipient_id = UUID(recipient["id"])
    with banking.connect(port) as connection:
        rows = connection.execute(
            """
            SELECT id, from_account_id, to_account_id, amount_minor, gateway_node_id
            FROM transfers WHERE request_key = %s
            """,
            (key,),
        ).fetchall()
        persisted_balances = {
            str(account_id): balance
            for account_id, balance in connection.execute(
                "SELECT id, balance_minor FROM accounts WHERE id IN (%s, %s)",
                (sender_id, recipient_id),
            )
        }
        stored_outcome = connection.execute(
            "SELECT response_status, response_body FROM idempotency_keys WHERE request_key = %s",
            (key,),
        ).fetchone()

    expected_row = (UUID(transfer["id"]), sender_id, recipient_id, amount)
    if [row[:4] for row in rows] != [expected_row]:
        raise RuntimeError(f"Expected one matching persisted transfer for request {key}.")
    if after != expected or persisted_balances != expected:
        raise RuntimeError(
            f"Post-transfer balances differ: expected {expected}, "
            f"HTTP {after}, SQL {persisted_balances}"
        )
    if stored_outcome != (201, transfer):
        raise RuntimeError(f"Persisted idempotency outcome differs from HTTP response for {key}.")

    evidence = {
        "trace_id": response.headers.get("X-Trace-Id"),
        "request_key": str(key),
        "transfer": transfer,
        "persisted_transfers": len(rows),
        "gateway_node_id": rows[0][-1],
        "balances_before": before,
        "balances_after": persisted_balances,
        "idempotency_status": stored_outcome[0],
    }
    if fault:
        evidence["fault_applied"] = fault
    emit(
        "evidence",
        "One stored transfer and verified balances",
        evidence,
        trace=evidence["trace_id"] or "",
    )
    return evidence


def run(n, api, port, token):
    if n not in (1, 2, 3, 5, 6):
        raise ValueError(f"Unsupported HTTP scenario: {n}")
    if n in (5, 6) and not token:
        raise RuntimeError("The local API fault token is unavailable.")
    with httpx.Client(
        base_url=api, timeout=40, trust_env=False, headers={"X-Demo-Token": token}
    ) as client:
        if n in (1, 2):
            return _account_scenario(n, client, port)
        return _transfer_scenario(n, client, port, token)
