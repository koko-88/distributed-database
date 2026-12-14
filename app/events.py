"""Optional loopback trace sink. Never make banking depend on the viewer."""

import json
import time
from http.client import HTTPConnection, HTTPException
from pathlib import Path

VIEWER = Path(__file__).resolve().parents[1] / ".dev" / "viewer.json"


def emit(stage, title, data, trace=""):
    try:
        config = json.loads(VIEWER.read_text())
        event = {"time": time.time(), "trace": trace, "stage": stage, "title": title, "data": data}
        connection = HTTPConnection("127.0.0.1", config["port"], timeout=0.5)
        try:
            connection.request(
                "POST",
                "/capture",
                json.dumps(event, default=str).encode(),
                {"Content-Type": "application/json", "X-Token": config["token"]},
            )
            connection.getresponse().read()
        finally:
            connection.close()
    except (OSError, ValueError, KeyError, TypeError, HTTPException):
        pass
