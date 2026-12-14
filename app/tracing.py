"""Request-scoped evidence for the local execution viewer."""

import hmac
import json
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from uuid import uuid4

from fastapi import Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute

from app.events import emit

trace_id = ContextVar("trace_id", default="")
demo_fault = ContextVar("demo_fault", default=None)
_INPUT_FIELDS = {"opening_balance_minor", "from_account_id", "to_account_id", "amount_minor"}
_VIEWER = Path(__file__).resolve().parents[1] / ".dev" / "viewer.json"


def observe(stage, title, **data):
    emit(stage, title, data, trace=trace_id.get())


def authorized_demo(request):
    token = request.headers.get("X-Demo-Token", "")
    if not token or not token.isascii():
        return False
    try:
        expected = json.loads(_VIEWER.read_text(encoding="utf-8-sig"))["token"]
        return isinstance(expected, str) and hmac.compare_digest(token, expected)
    except (OSError, ValueError, TypeError, KeyError):
        return False


def safe_input(value):
    if isinstance(value, dict):
        return {
            key: value[key] if isinstance(value[key], (str, int, float, bool)) else "<invalid type>"
            for key in _INPUT_FIELDS
            if key in value
        }
    return "<expected JSON object>"


class BankingRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def traced(request: Request):
            if self.path not in {"/accounts", "/accounts/{account_id}", "/transfers"}:
                return await handler(request)
            token = trace_id.set(uuid4().hex)
            demo = authorized_demo(request)
            fault = (
                request.headers.get("X-Demo-Fault") if demo and self.path == "/transfers" else ""
            )
            marker = (
                {"requested": fault, "applied": None} if fault in {"retry", "disconnect"} else None
            )
            setting = demo_fault.set(marker)
            try:
                actor = "Demo sidebar" if demo else "HTTP client"
                if not demo and request.headers.get("referer", "").split("?")[0].endswith("/docs"):
                    actor = "Swagger UI (Referer)"
                headers = {
                    key: request.headers[key]
                    for key in ("content-type", "idempotency-key")
                    if key in request.headers
                }
                data = {
                    "actor": actor,
                    "method": request.method,
                    "path": request.url.path,
                    "headers": headers,
                }
                if request.method == "POST":
                    try:
                        data["body"] = safe_input(await request.json())
                    except (ValueError, UnicodeError):
                        data["body"] = "<invalid JSON>"
                observe("client", "HTTP request", **data)
                observe(
                    "api",
                    "FastAPI matched endpoint",
                    endpoint=self.endpoint.__name__,
                    route=self.path,
                )
                try:
                    response = await handler(request)
                except RequestValidationError as exc:
                    issues = [
                        {"location": error["loc"], "type": error["type"]} for error in exc.errors()
                    ]
                    observe("validation", "Pydantic rejected request", issues=issues)
                    response = await request_validation_exception_handler(request, exc)
                    body = {"detail": issues}
                else:
                    body = json.loads(response.body)
                if marker and marker["applied"]:
                    response.headers["X-Demo-Fault-Applied"] = marker["applied"]
                response.headers["X-Trace-Id"] = trace_id.get()
                observe("response", "HTTP response", status=response.status_code, body=body)
                return response
            except Exception as exc:
                observe("error", "Request failed", error=type(exc).__name__)
                raise
            finally:
                demo_fault.reset(setting)
                trace_id.reset(token)

        return traced


def banking_call(function):
    @wraps(function)
    def observed(*args, **kwargs):
        direct = not trace_id.get()
        token = trace_id.set(uuid4().hex) if direct else None
        try:
            observe(
                "banking",
                f"banking.{function.__name__}",
                actor="Direct Python call" if direct else "API",
            )
            result = function(*args, **kwargs)
            if direct:
                observe("banking", "Direct call returned", status=result[0], body=result[1])
            return result
        finally:
            if direct:
                trace_id.reset(token)

    return observed


@contextmanager
def transaction(connection):
    try:
        with connection.transaction():
            observe("database", "Transaction started")
            yield
    except Exception as exc:
        observe("database", "Transaction did not complete normally", error=type(exc).__name__)
        raise
    else:
        observe("database", "Transaction committed")
