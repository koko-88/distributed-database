CREATE TABLE IF NOT EXISTS idempotency_keys (
    request_key UUID PRIMARY KEY,
    operation STRING NOT NULL CHECK (operation IN ('create_account', 'transfer')),
    fingerprint STRING NOT NULL,
    response_status INT2 CHECK (response_status IN (201, 404, 409)),
    response_body JSONB,
    CHECK ((response_status IS NULL) = (response_body IS NULL))
);

CREATE TABLE IF NOT EXISTS accounts (
    id UUID PRIMARY KEY,
    balance_minor INT8 NOT NULL CHECK (balance_minor >= 0),
    create_key UUID NOT NULL UNIQUE REFERENCES idempotency_keys (request_key)
);

CREATE TABLE IF NOT EXISTS transfers (
    id UUID PRIMARY KEY,
    request_key UUID NOT NULL UNIQUE REFERENCES idempotency_keys (request_key),
    from_account_id UUID NOT NULL REFERENCES accounts (id),
    to_account_id UUID NOT NULL REFERENCES accounts (id),
    amount_minor INT8 NOT NULL CHECK (amount_minor > 0),
    gateway_node_id INT8 NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (from_account_id <> to_account_id)
);
