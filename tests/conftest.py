import os

import httpx
import pytest


@pytest.fixture
def live_bank():
    url = os.environ.get("DISTDB_CHECK_API_URL")
    port = os.environ.get("DISTDB_CHECK_SQL_PORT")
    if not url or not port:
        pytest.skip("Run scripts/dev.ps1 check against the Compose cluster.")
    with httpx.Client(base_url=url, timeout=40, trust_env=False) as client:
        readiness = client.get("/health/ready")
        assert readiness.status_code == 200, readiness.text
        assert readiness.headers["X-DistDB-Instance"] == os.environ["DISTDB_CHECK_INSTANCE"]
        yield client, int(port)
