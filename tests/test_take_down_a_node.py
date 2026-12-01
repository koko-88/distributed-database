import csv
import os
import subprocess
from time import monotonic, sleep
from uuid import UUID, uuid4

import httpx
import psycopg
from psycopg.rows import dict_row

from app import banking
from tests.banking_helpers import assert_balance, open_account, post, transfer_body, transfer_rows

ALL_UP = {"roach1": "UP", "roach2": "UP", "roach3": "UP"}
ROACH1_DOWN = {**ALL_UP, "roach1": "DOWN"}


def wait_for_three_voters(port):
    deadline = monotonic() + 240
    observed = "No SQL response"
    while monotonic() < deadline:
        try:
            with (
                banking.connect(port) as connection,
                connection.cursor(row_factory=dict_row) as cursor,
            ):
                bank_ranges = cursor.execute("SHOW RANGES FROM DATABASE defaultdb").fetchall()
                liveness_ranges = cursor.execute(
                    "SELECT voting_replicas FROM crdb_internal.ranges_no_leases "
                    "WHERE crdb_internal.pretty_key(start_key, 0) = '/NodeLiveness' "
                    "OR crdb_internal.pretty_key(start_key, 0) LIKE '/NodeLiveness/%'"
                ).fetchall()
                bank_voters = [row["voting_replicas"] for row in bank_ranges]
                liveness_voters = [row["voting_replicas"] for row in liveness_ranges]
                observed = {"bank": bank_voters, "node_liveness": liveness_voters}
            if (
                    bank_voters
                    and liveness_voters
                    and all(
                        voters and len(set(voters)) == 3 for voters in bank_voters + liveness_voters
                    )
            ):
                return
        except psycopg.OperationalError as exc:
            observed = str(exc)
        sleep(1)
    raise AssertionError(f"Bank and NodeLiveness ranges need three voters. Last seen: {observed}")


def wait_for_gateways(stats_url, expected):
    deadline = monotonic() + 90
    observed = {}
    while monotonic() < deadline:
        response = httpx.get(stats_url, timeout=4, trust_env=False)
        response.raise_for_status()
        reader = csv.DictReader(response.text.removeprefix("# ").splitlines())
        observed = {
            row["svname"]: row["status"]
            for row in reader
            if row["pxname"] == "cockroach_nodes" and row["svname"] in expected
        }
        if observed == expected:
            return observed
        sleep(1)
    raise AssertionError(f"Expected HAProxy statuses {expected}. Last seen: {observed}")


def test_take_down_a_node(live_bank):
    client, port = live_bank
    stats_url = f"http://127.0.0.1:{os.environ['DISTDB_CHECK_STATS_PORT']}/;csv"
    compose = [
        "docker",
        "--context",
        os.environ["DISTDB_CHECK_DOCKER_CONTEXT"],
        "compose",
        "--project-name",
        os.environ["DISTDB_CHECK_COMPOSE_PROJECT"],
    ]
    wait_for_three_voters(port)
    before = wait_for_gateways(stats_url, ALL_UP)
    print(f"Before outage: {before}. Bank and NodeLiveness ranges have three voters.")
    sender = open_account(client, 10000)
    recipient = open_account(client, 2000)
    key = uuid4()
    body = transfer_body(sender, recipient, 1500)

    subprocess.run([*compose, "pause", "roach1"], check=True, timeout=30)
    try:
        during = wait_for_gateways(stats_url, ROACH1_DOWN)
        print(f"During outage: {during}")
        response = post(client, "/transfers", key, body)
        deadline = monotonic() + 45
        while response.status_code == 503 and monotonic() < deadline:
            print("API returned 503 during failover; retrying with the original request key.")
            sleep(1)
            response = post(client, "/transfers", key, body)
        assert response.status_code == 201, response.text
        transfer_id = UUID(response.json()["id"])
        assert_balance(client, sender, 8500)
        assert_balance(client, recipient, 3500)
        readiness = client.get("/health/ready")
        assert readiness.status_code == 200, readiness.text
        assert readiness.headers["X-DistDB-Instance"] == os.environ["DISTDB_CHECK_INSTANCE"]
        with banking.connect(port) as connection:
            [row] = transfer_rows(connection, [key])
        assert row[:5] == (key, transfer_id, UUID(sender), UUID(recipient), 1500)
        print(
            f"While roach1 was paused: HTTP 201, one transfer on SQL gateway {row[-1]}, "
            "balances 8500 and 3500."
        )
    finally:
        subprocess.run([*compose, "unpause", "roach1"], check=True, timeout=30)

    after = wait_for_gateways(stats_url, ALL_UP)
    readiness = client.get("/health/ready")
    assert readiness.status_code == 200, readiness.text
    assert readiness.headers["X-DistDB-Instance"] == os.environ["DISTDB_CHECK_INSTANCE"]
    print(f"After recovery: {after}. The same API returned HTTP 200 for readiness.")
