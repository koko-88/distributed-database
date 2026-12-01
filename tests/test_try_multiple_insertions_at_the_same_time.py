from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

from app import banking
from tests.banking_helpers import assert_balance, open_account, post, transfer_body, transfer_rows


def test_try_multiple_insertions_at_the_same_time(live_bank):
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
