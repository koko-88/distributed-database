import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

from app import banking
from tests.banking_helpers import assert_balance, open_account, post, transfer_body, transfer_rows


def test_try_multiple_insertions_at_the_same_time(live_bank):
    client, port = live_bank
    configured_count = os.environ.get("DISTDB_DEMO_COUNT")
    count = 30 if configured_count is None else int(configured_count)
    assert 1 <= count <= 120, "DISTDB_DEMO_COUNT must be between 1 and 120."
    pairs = [
        (open_account(client, 10000), open_account(client, 2000)) for _ in range(min(count, 6))
    ]
    expected = {}

    def send_transfer(pair):
        sender, recipient = pair
        key = uuid4()
        response = post(client, "/transfers", key, transfer_body(sender, recipient, 100))
        assert response.status_code == 201, response.text
        return key, (UUID(response.json()["id"]), UUID(sender), UUID(recipient), 100)

    with ThreadPoolExecutor(max_workers=len(pairs)) as executor:
        for offset in range(0, count, len(pairs)):
            expected.update(executor.map(send_transfer, pairs[: count - offset]))
    with banking.connect(port) as connection:
        rows = transfer_rows(connection, expected)
    assert len(rows) == count
    assert {row[0]: row[1:5] for row in rows} == expected

    transfers_per_sender = Counter(row[2] for row in rows)
    balance_checks = []
    batches, remainder = divmod(count, len(pairs))
    for index, (sender, recipient) in enumerate(pairs):
        sent = batches + (index < remainder)
        assert transfers_per_sender[UUID(sender)] == sent
        sender_balance = 10000 - 100 * sent
        recipient_balance = 2000 + 100 * sent
        assert_balance(client, sender, sender_balance)
        assert_balance(client, recipient, recipient_balance)
        balance_checks.append(
            {
                "sender": sender,
                "sender_before": 10000,
                "sender_after": sender_balance,
                "recipient": recipient,
                "recipient_before": 2000,
                "recipient_after": recipient_balance,
            }
        )

    gateways = Counter(row[-1] for row in rows)
    if configured_count is not None:
        from app.events import emit

        emit(
            "evidence",
            "Concurrent transfers and SQL gateway participation",
            {
                "requested_transfers": count,
                "persisted_transfers": len(rows),
                "balances": balance_checks,
                "successful_transfers_per_gateway": dict(sorted(gateways.items())),
                "all_gateways_participated": len(gateways) == 3,
            },
        )
    if count >= 30:
        assert len(gateways) == 3, gateways
    print(f"Successful transfers by SQL gateway: {dict(gateways)}")
