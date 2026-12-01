from uuid import UUID, uuid4

from app import banking
from tests.banking_helpers import assert_balance, open_account, post, transfer_body, transfer_rows


def test_idempotent_sends(live_bank):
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
    print(
        "Idempotent sends: same key and payload returned the same transfer; "
        "changed payload returned 409; one SQL row, balances 8500 and 3500."
    )
