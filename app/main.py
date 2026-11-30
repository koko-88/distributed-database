import argparse
import json
import socket
import time
from pathlib import Path
from typing import Annotated, Self
from uuid import UUID

import psycopg
import uvicorn
from fastapi import Body, FastAPI, Header, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator

from app import banking

app = FastAPI(
    title="Simple Banking",
    description=(
        "Use **Try it out** to create two accounts, then transfer funds using the IDs "
        "returned by account creation. Read each account to check its balance. "
        "Amounts are integers in minor currency units."
    ),
)
app.state.sql_port = None
app.state.instance = None


RequestKey = Annotated[
    UUID,
    Header(
        alias="Idempotency-Key",
        description="Use a new UUID for each new operation. Reuse it when retrying the same request.",
    ),
]


class AccountInput(BaseModel):
    opening_balance_minor: int = Field(strict=True, ge=0, le=banking.MAX_BALANCE, examples=[10000])


class AccountView(BaseModel):
    id: UUID
    balance_minor: int


class TransferInput(BaseModel):
    from_account_id: UUID
    to_account_id: UUID
    amount_minor: int = Field(strict=True, gt=0, le=banking.MAX_BALANCE)

    @model_validator(mode="after")
    def require_distinct_accounts(self) -> Self:
        if self.from_account_id == self.to_account_id:
            raise ValueError("Source and destination accounts must be different")
        return self


class TransferView(TransferInput):
    id: UUID


def bank_response(result: banking.Result) -> JSONResponse:
    status, body = result
    return JSONResponse(status_code=status, content=body)


@app.post(
    "/accounts",
    tags=["Accounts"],
    status_code=201,
    response_model=AccountView,
    responses={
        409: {"description": "The key was used for a different request"},
        503: {"description": "Database unavailable. Retry with the same key."},
    },
)
def create_account(request: Request, key: RequestKey, account: AccountInput) -> JSONResponse:
    return bank_response(
        banking.create_account(request.app.state.sql_port, key, account.opening_balance_minor)
    )


@app.get(
    "/accounts/{account_id}",
    tags=["Accounts"],
    response_model=AccountView,
    responses={
        404: {"description": "Account not found"},
        503: {"description": "Database unavailable"},
    },
)
def get_account(request: Request, account_id: UUID) -> JSONResponse:
    return bank_response(banking.get_account(request.app.state.sql_port, account_id))


@app.post(
    "/transfers",
    tags=["Transfers"],
    status_code=201,
    response_model=TransferView,
    responses={
        404: {"description": "Source or destination account not found"},
        409: {"description": "Key already used, insufficient funds, or recipient balance limit"},
        503: {"description": "Database unavailable. Retry with the same key."},
    },
)
def create_transfer(
    request: Request,
    key: RequestKey,
    transfer: Annotated[
        TransferInput,
        Body(
            openapi_examples={
                "account_transfer": {
                    "summary": "Transfer 1500 minor units",
                    "description": "Replace both UUIDs with the IDs of two existing accounts.",
                    "value": {
                        "from_account_id": "00000000-0000-4000-8000-000000000001",
                        "to_account_id": "00000000-0000-4000-8000-000000000002",
                        "amount_minor": 1500,
                    },
                }
            }
        ),
    ],
) -> JSONResponse:
    result = banking.transfer(
        request.app.state.sql_port,
        key,
        transfer.from_account_id,
        transfer.to_account_id,
        transfer.amount_minor,
    )
    return bank_response(result)


def database_ready(port: int, *, require_schema: bool = True) -> bool:
    try:
        with banking.connect(port, statement_timeout_ms=6000) as connection:
            if require_schema:
                connection.execute("SELECT 1 FROM accounts LIMIT 1")
            else:
                connection.execute("SELECT 1")
            return True
    except psycopg.Error:
        return False


@app.get("/health/ready", tags=["Health"], responses={503: {"description": "SQL is unavailable"}})
def readiness(request: Request, response: Response) -> dict[str, str]:
    if request.app.state.instance:
        response.headers["X-DistDB-Instance"] = request.app.state.instance
    port = request.app.state.sql_port
    if port is not None and database_ready(port):
        return {"status": "ready"}
    response.status_code = 503
    return {"status": "unavailable"}


def wait_for_sql(port: int, timeout: int, *, require_schema: bool = True) -> int:
    deadline = time.monotonic() + timeout
    while True:
        if database_ready(port, require_schema=require_schema):
            return 0
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            print(
                f"SQL through HAProxy is unavailable on 127.0.0.1:{port} after {timeout}s. "
                "Check the Compose init and CockroachDB logs."
            )
            return 1
        time.sleep(min(2, remaining))


def initialize_schema(port: int, timeout: int) -> int:
    if wait_for_sql(port, timeout, require_schema=False):
        return 1
    schema = Path(__file__).resolve().parents[1] / "schema.sql"
    try:
        with banking.connect(port) as connection:
            connection.execute("SET statement_timeout = '60s'")
            connection.execute(schema.read_text(encoding="utf-8"), prepare=False)
    except (OSError, psycopg.Error) as error:
        print(f"Could not apply {schema}: {error}")
        return 1
    return wait_for_sql(port, timeout)


def serve(api_port: int, sql_port: int, instance: str) -> int:
    state_path = Path(".dev/state.json")
    deadline = time.monotonic() + 15
    # Wait for the parent to record its child before opening the port.
    while time.monotonic() < deadline:
        if state_path.is_file():
            owner = json.loads(state_path.read_text(encoding="utf-8"))
            if owner["instance"] == instance:
                break
        time.sleep(0.1)
    else:
        print("The worktree did not record ownership of this API process.")
        return 1

    app.state.sql_port = sql_port
    app.state.instance = instance
    with socket.create_server(("127.0.0.1", api_port)) as listener:
        port_path = Path(f".dev/api-{instance}.port")
        temporary = port_path.with_suffix(".tmp")
        temporary.write_text(str(listener.getsockname()[1]), encoding="ascii")
        temporary.replace(port_path)
        config = uvicorn.Config(app, proxy_headers=False)
        uvicorn.Server(config).run(sockets=[listener])
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    wait = commands.add_parser("wait-for-sql")
    wait.add_argument("sql_port", type=int)
    wait.add_argument("timeout", type=int)
    initialize = commands.add_parser("initialize-schema")
    initialize.add_argument("sql_port", type=int)
    initialize.add_argument("timeout", type=int)
    start = commands.add_parser("serve")
    start.add_argument("api_port", type=int)
    start.add_argument("sql_port", type=int)
    start.add_argument("instance", type=UUID)
    args = parser.parse_args()
    if args.command == "wait-for-sql":
        return wait_for_sql(args.sql_port, args.timeout)
    if args.command == "initialize-schema":
        return initialize_schema(args.sql_port, args.timeout)
    return serve(args.api_port, args.sql_port, args.instance.hex)


if __name__ == "__main__":
    raise SystemExit(main())
