import hashlib
import json
import logging
import random
import time
from collections.abc import Callable
from uuid import UUID, uuid4

import psycopg
from psycopg import crdb
from psycopg.errors import SerializationFailure
from psycopg.types.json import Jsonb

from app.tracing import banking_call, demo_fault, observe, transaction

MAX_BALANCE = 2**63 - 1
MAX_ATTEMPTS = 3
RETRYABLE_SQLSTATES = {"40001", "40003", "57014", "57P01", "57P02", "57P03"}
logger = logging.getLogger(__name__)


type Result = tuple[int, dict]


def connect(port: int, *, statement_timeout_ms: int = 8000) -> crdb.CrdbConnection:
    return crdb.connect(
        host="127.0.0.1",
        port=port,
        dbname="defaultdb",
        user="root",
        sslmode="disable",
        connect_timeout=3,
        options=f"-c statement_timeout={statement_timeout_ms}",
        autocommit=True,
    )


def _error(status: int, code: str) -> Result:
    return status, {"detail": {"code": code}}


def _unavailable(request_key: UUID | None) -> Result:
    message = "Retry with the same Idempotency-Key." if request_key else "Retry later."
    return 503, {"detail": {"code": "database_unavailable", "message": message}}


def _run(
    port: int | None,
    perform: Callable[[crdb.CrdbConnection], Result],
    request_key: UUID | None = None,
) -> Result:
    if port is None:
        observe("error", "Database port unavailable")
        return _unavailable(request_key)

    for attempt in range(MAX_ATTEMPTS):
        try:
            observe("psycopg", "Opening PostgreSQL connection", attempt=attempt + 1, port=port)
            with connect(port) as connection:
                observe(
                    "haproxy",
                    "Connected through configured HAProxy listener",
                    host="127.0.0.1",
                    port=port,
                )
                marker = demo_fault.get()
                if attempt == 0 and marker:
                    fault = marker["requested"]
                    if fault == "retry":
                        connection.execute("SET inject_retry_errors_enabled = 'true'")
                    else:
                        connection.close()
                    marker["applied"] = fault
                    observe(
                        "error", "Deliberate demo fault applied", fault=fault, attempt=attempt + 1
                    )
                return perform(connection)
        except psycopg.Error as exc:
            state = exc.sqlstate
            if state is None:
                retryable = isinstance(exc, psycopg.OperationalError)
            else:
                retryable = state in RETRYABLE_SQLSTATES or state.startswith("08")
            observe(
                "error",
                "Database attempt failed",
                sqlstate=state,
                error=type(exc).__name__,
                attempt=attempt + 1,
                will_retry=retryable and attempt + 1 < MAX_ATTEMPTS,
            )
            if not retryable:
                raise
            logger.warning(
                "Database attempt %d/%d failed: state=%s request_key=%s",
                attempt + 1,
                MAX_ATTEMPTS,
                state or "connection_error",
                request_key,
            )
            if attempt < MAX_ATTEMPTS - 1:
                time.sleep(0.05 * 2**attempt + random.uniform(0, 0.05))
    return _unavailable(request_key)


def _execute(connection, statement, params, table):
    values = [value.obj if isinstance(value, Jsonb) else value for value in params]
    observe(
        "psycopg", "Executing SQL", sql=" ".join(statement.split()), parameters=values, table=table
    )
    return connection.execute(statement, params)


def _write(
    port: int | None,
    key: UUID,
    operation: str,
    payload: dict,
    apply: Callable[[crdb.CrdbConnection], Result],
) -> Result:
    normalized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    fingerprint = hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    def perform(connection: crdb.CrdbConnection) -> Result:
        with transaction(connection):
            reserved = _execute(
                connection,
                """
                INSERT INTO idempotency_keys (request_key, operation, fingerprint)
                VALUES (%s, %s, %s)
                ON CONFLICT (request_key) DO NOTHING
                RETURNING request_key
                """,
                (key, operation, fingerprint),
                "idempotency_keys",
            ).fetchone()
            if reserved is None:
                observe("database", "Existing idempotency key", key=key)
                stored = _execute(
                    connection,
                    """
                    SELECT operation, fingerprint, response_status, response_body
                    FROM idempotency_keys
                    WHERE request_key = %s
                    """,
                    (key,),
                    "idempotency_keys",
                ).fetchone()
                if stored is None:
                    raise SerializationFailure("Conflicting request key requires a fresh snapshot")
                stored_operation, stored_fingerprint, status, body = stored
                if (stored_operation, stored_fingerprint) != (operation, fingerprint):
                    return _error(409, "key_reused")
                if status is None or body is None:
                    raise RuntimeError("Committed request key has no saved outcome")
                observe("banking", "Returning saved idempotent outcome", status=status, body=body)
                return status, body

            status, body = apply(connection)
            _execute(
                connection,
                """
                UPDATE idempotency_keys
                SET response_status = %s, response_body = %s
                WHERE request_key = %s
                """,
                (status, Jsonb(body), key),
                "idempotency_keys",
            )
            return status, body

    return _run(port, perform, key)


@banking_call
def create_account(port: int | None, key: UUID, opening_balance: int) -> Result:
    def apply(connection: crdb.CrdbConnection) -> Result:
        account_id = uuid4()
        _execute(
            connection,
            """
            INSERT INTO accounts (id, balance_minor, create_key)
            VALUES (%s, %s, %s)
            """,
            (account_id, opening_balance, key),
            "accounts",
        )
        return 201, {"id": str(account_id), "balance_minor": opening_balance}

    return _write(port, key, "create_account", {"opening_balance_minor": opening_balance}, apply)


@banking_call
def get_account(port: int | None, account_id: UUID) -> Result:
    def perform(connection: crdb.CrdbConnection) -> Result:
        row = _execute(
            connection,
            "SELECT balance_minor FROM accounts WHERE id = %s",
            (account_id,),
            "accounts",
        ).fetchone()
        if row is None:
            return _error(404, "account_not_found")
        observe("database", "Account balance read", account_id=account_id, balance_minor=row[0])
        return 200, {"id": str(account_id), "balance_minor": row[0]}

    return _run(port, perform)


@banking_call
def transfer(port: int | None, key: UUID, from_id: UUID, to_id: UUID, amount: int) -> Result:
    payload = {"from_account_id": str(from_id), "to_account_id": str(to_id), "amount_minor": amount}

    def apply(connection: crdb.CrdbConnection) -> Result:
        balances = {}
        # Acquire both account locks in the same order for transfers in either direction.
        for account_id in sorted((from_id, to_id)):
            row = _execute(
                connection,
                "SELECT balance_minor FROM accounts WHERE id = %s FOR UPDATE",
                (account_id,),
                "accounts",
            ).fetchone()
            if row is None:
                return _error(404, "account_not_found")
            balances[account_id] = row[0]

        if balances[from_id] < amount:
            return _error(409, "insufficient_funds")
        if balances[to_id] > MAX_BALANCE - amount:
            return _error(409, "balance_limit")

        source_after = _execute(
            connection,
            "UPDATE accounts SET balance_minor = balance_minor - %s WHERE id = %s RETURNING balance_minor",
            (amount, from_id),
            "accounts",
        ).fetchone()[0]
        destination_after = _execute(
            connection,
            "UPDATE accounts SET balance_minor = balance_minor + %s WHERE id = %s RETURNING balance_minor",
            (amount, to_id),
            "accounts",
        ).fetchone()[0]
        observe(
            "database",
            "Account updates returned balances",
            source={"id": from_id, "before": balances[from_id], "after": source_after},
            destination={"id": to_id, "before": balances[to_id], "after": destination_after},
        )

        transfer_id = uuid4()
        gateway = _execute(
            connection,
            """
            INSERT INTO transfers (
                id, request_key, from_account_id, to_account_id, amount_minor, gateway_node_id
            )
            VALUES (%s, %s, %s, %s, %s, crdb_internal.node_id())
            RETURNING gateway_node_id
            """,
            (transfer_id, key, from_id, to_id, amount),
            "transfers",
        ).fetchone()[0]
        observe(
            "database",
            "Transfer inserted on SQL gateway",
            gateway_node_id=gateway,
            transfer_id=transfer_id,
        )
        return 201, {"id": str(transfer_id), **payload}

    return _write(port, key, "transfer", payload, apply)
