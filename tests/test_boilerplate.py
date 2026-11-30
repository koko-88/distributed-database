import asyncio
import os

import httpx
import pytest

from app.main import app


def test_readiness_reports_unavailable_when_sql_is_unconfigured():
    async def request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://api"
        ) as client:
            return await client.get("/health/ready")

    response = asyncio.run(request())
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


def test_openapi_describes_sql_readiness():
    schema = app.openapi()
    assert schema["info"]["title"] == "Simple Banking"
    responses = schema["paths"]["/health/ready"]["get"]["responses"]
    assert {"200", "503"} <= responses.keys()


@pytest.fixture
def live_api_url():
    url = os.environ.get("DISTDB_CHECK_API_URL")
    if not url:
        pytest.skip("Run scripts/dev.ps1 check to exercise the running API.")
    return url


def test_running_swagger_and_openapi(live_api_url):
    with httpx.Client(base_url=live_api_url, timeout=10, trust_env=False) as client:
        docs = client.get("/docs")
        schema = client.get("/openapi.json")

    assert docs.status_code == 200
    assert "Simple Banking - Swagger UI" in docs.text
    assert "/openapi.json" in docs.text
    assert schema.status_code == 200
    assert "/health/ready" in schema.json()["paths"]


def test_running_api_serves_overlapping_readiness_requests(live_api_url):
    async def request():
        async with httpx.AsyncClient(base_url=live_api_url, timeout=15, trust_env=False) as client:
            return await asyncio.gather(*(client.get("/health/ready") for _ in range(6)))

    for response in asyncio.run(request()):
        assert response.status_code == 200
        assert response.json() == {"status": "ready"}
        assert response.headers["X-DistDB-Instance"] == os.environ["DISTDB_CHECK_INSTANCE"]
