from uuid import UUID, uuid4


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
