from uuid import UUID, uuid4

from app import banking
from tests.banking_helpers import assert_balance, open_account, transfer_rows


def test_connection_failover(live_bank, monkeypatch, caplog):
    client, port = live_bank
    sender = open_account(client, 10000)
    recipient = open_account(client, 2000)
    real_connect = banking.connect
    failed_once = False

    def lose_first_connection(sql_port):
        nonlocal failed_once
        connection = real_connect(sql_port)
        if not failed_once:
            failed_once = True
            connection.close()
        return connection

    key = uuid4()
    with monkeypatch.context() as patch:
        patch.setattr(banking, "connect", lose_first_connection)
        status, body = banking.transfer(port, key, UUID(sender), UUID(recipient), 1500)

    assert status == 201, body
    assert any("state=connection_error" in line and str(key) in line for line in caplog.messages)
    assert_balance(client, sender, 8500)
    assert_balance(client, recipient, 3500)
    with real_connect(port) as connection:
        [row] = transfer_rows(connection, [key])
    assert row[:5] == (key, UUID(body["id"]), UUID(sender), UUID(recipient), 1500)
    print(
        "Connection failover: first SQL connection closed; the app reconnected through "
        f"HAProxy and stored one transfer on gateway {row[-1]}; balances 8500 and 3500."
    )
