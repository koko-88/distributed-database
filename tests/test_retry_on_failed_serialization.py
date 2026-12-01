from uuid import UUID, uuid4

from app import banking
from tests.banking_helpers import assert_balance, open_account, transfer_rows


def test_retry_on_failed_serialization(live_bank, monkeypatch, caplog):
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
