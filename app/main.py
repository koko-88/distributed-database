import argparse
import json
import socket
import time
from pathlib import Path
from uuid import UUID

import psycopg
import uvicorn
from fastapi import FastAPI, Request, Response
from psycopg import crdb

app = FastAPI(title="Simple Banking")
app.state.sql_port = None
app.state.instance = None


def database_ready(port: int) -> bool:
    try:
        with crdb.connect(
            host="127.0.0.1",
            hostaddr="127.0.0.1",
            port=port,
            dbname="defaultdb",
            user="root",
            sslmode="disable",
            connect_timeout=3,
            options="-c statement_timeout=3000",
            autocommit=True,
        ) as connection:
            return connection.execute("SELECT 1").fetchone() == (1,)
    except psycopg.Error:
        return False


@app.get("/health/ready", responses={503: {"description": "SQL is unavailable"}})
def readiness(request: Request, response: Response) -> dict[str, str]:
    if request.app.state.instance:
        response.headers["X-DistDB-Instance"] = request.app.state.instance
    port = request.app.state.sql_port
    if port is not None and database_ready(port):
        return {"status": "ready"}
    response.status_code = 503
    return {"status": "unavailable"}


def wait_for_sql(port: int, timeout: int) -> int:
    deadline = time.monotonic() + timeout
    while True:
        if database_ready(port):
            return 0
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            print(
                f"SQL through HAProxy is unavailable on 127.0.0.1:{port} after {timeout}s. "
                "Check the Compose init and CockroachDB logs."
            )
            return 1
        time.sleep(min(2, remaining))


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
    start = commands.add_parser("serve")
    start.add_argument("api_port", type=int)
    start.add_argument("sql_port", type=int)
    start.add_argument("instance", type=UUID)
    args = parser.parse_args()
    if args.command == "wait-for-sql":
        return wait_for_sql(args.sql_port, args.timeout)
    return serve(args.api_port, args.sql_port, args.instance.hex)


if __name__ == "__main__":
    raise SystemExit(main())
