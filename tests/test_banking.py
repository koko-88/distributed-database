import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

import httpx
import pytest

from app import banking


@pytest.fixture
def live_bank():
    url = os.environ.get("DISTDB_CHECK_API_URL")
    port = os.environ.get("DISTDB_CHECK_SQL_PORT")
    if not url or not port:
        pytest.skip("Run scripts/dev.ps1 check against the Compose cluster.")
    with httpx.Client(base_url=url, timeout=40, trust_env=False) as client:
        readiness = client.get("/health/ready")
        assert readiness.status_code == 200, readiness.text
        assert readiness.headers["X-DistDB-Instance"] == os.environ["DISTDB_CHECK_INSTANCE"]
        yield client, int(port)


def post(client, route, key, body):
    return client.post(route, headers={"Idempotency-Key": str(key)}, json=body)


def open_account(client, balance=0):
    response = post(client, "/accounts", uuid4(), {"opening_balance_minor": balance})
    assert response.status_code == 201, response.text
    account = response.json()
    assert account == {"id": str(UUID(account["id"])), "balance_minor": balance}
    return account["id"]


def assert_balance(client, account_id, balance):
    response = client.get(f"/accounts/{account_id}")
    assert response.status_code == 200, response.text
    assert response.json() == {"id": account_id, "balance_minor": balance}


def transfer_body(sender, recipient, amount):
    return {"from_account_id": sender, "to_account_id": recipient, "amount_minor": amount}


def transfer_rows(connection, keys):
    return connection.execute(
        """
        SELECT request_key, id, from_account_id, to_account_id, amount_minor, gateway_node_id
        FROM transfers WHERE request_key = ANY(%s)
        """,
        (list(keys),),
    ).fetchall()


def test_live_transfer_and_replay(live_bank):
    client, port = live_bank
    sender, recipient = open_account(client, 10000), open_account(client, 2000)
    assert_balance(client, sender, 10000)
    assert_balance(client, recipient, 2000)

    key = uuid4()
    body = transfer_body(sender, recipient, 1500)
    original = post(client, "/transfers", key, body)
    assert original.status_code == 201, original.text
    transfer_id = UUID(original.json()["id"])
    assert original.json() == {"id": str(transfer_id), **body}

    replay = post(client, "/transfers", key, body)
    assert replay.status_code == 201, replay.text
    assert replay.json() == original.json()
    conflict = post(client, "/transfers", key, {**body, "amount_minor": 1600})
    assert conflict.status_code == 409, conflict.text
    assert conflict.json()["detail"]["code"] == "key_reused"
    assert_balance(client, sender, 8500)
    assert_balance(client, recipient, 3500)
    with banking.connect(port) as connection:
        [row] = transfer_rows(connection, [key])
    assert row[:5] == (key, transfer_id, UUID(sender), UUID(recipient), 1500)
    print(f"Transfer {transfer_id} persisted on SQL gateway {row[-1]} with balances 8500 and 3500")


def test_live_transfer_load_uses_all_gateways(live_bank):
    client, port = live_bank
    pairs = [(open_account(client, 10000), open_account(client, 2000)) for _ in range(6)]
    expected = {}

    def send_transfer(pair):
        sender, recipient = pair
        key = uuid4()
        response = post(client, "/transfers", key, transfer_body(sender, recipient, 100))
        assert response.status_code == 201, response.text
        return key, (UUID(response.json()["id"]), UUID(sender), UUID(recipient), 100)

    with ThreadPoolExecutor(max_workers=len(pairs)) as executor:
        for _ in range(5):
            expected.update(executor.map(send_transfer, pairs))
    with banking.connect(port) as connection:
        rows = transfer_rows(connection, expected)
    assert {row[0]: row[1:5] for row in rows} == expected
    for sender, recipient in pairs:
        assert_balance(client, sender, 9500)
        assert_balance(client, recipient, 2500)
    gateways = Counter(row[-1] for row in rows)
    assert len(gateways) == 3, gateways
    print(f"Successful transfers by SQL gateway: {dict(gateways)}")


def test_live_serialization_retry(live_bank, monkeypatch, caplog):
    client, port = live_bank
    sender, recipient = open_account(client, 10000), open_account(client, 2000)
    real_connect = banking.connect
    attempts = 0

    def connect_with_first_attempt_retry(sql_port):
        nonlocal attempts
        attempts += 1
        connection = real_connect(sql_port)
        if attempts == 1:
            connection.execute("SET inject_retry_errors_enabled = 'true'")
        return connection

    key = uuid4()
    with monkeypatch.context() as patch:
        patch.setattr(banking, "connect", connect_with_first_attempt_retry)
        status, body = banking.transfer(port, key, UUID(sender), UUID(recipient), 1500)
    assert status == 201, body
    assert attempts >= 2
    assert any("state=40001" in message and str(key) in message for message in caplog.messages)
    assert_balance(client, sender, 8500)
    assert_balance(client, recipient, 3500)
    with real_connect(port) as connection:
        [row] = transfer_rows(connection, [key])
    assert row[:5] == (key, UUID(body["id"]), UUID(sender), UUID(recipient), 1500)
    print(f"CockroachDB 40001 retried for {key}; one transfer persisted on gateway {row[-1]}")
