"""Exercise actual Sentry integration constructors in fresh processes."""
import os
import subprocess
import sys

import pytest


@pytest.mark.parametrize("enabled", [False, True])
def test_application_import_with_sentry(enabled):
    env = os.environ.copy()
    env["DATABASE_URL"] = "postgresql://test:test@127.0.0.1:1/test"
    env["SECRET_KEY"] = "synthetic-startup-test-only"
    env["SENTRY_DSN"] = "http://public@127.0.0.1:1/1" if enabled else ""
    script = """
import sentry_sdk
from sentry_sdk.transport import Transport
original = sentry_sdk.init
class NoNetworkTransport(Transport):
    def capture_envelope(self, envelope):
        pass
def isolated_init(*args, **kwargs):
    kwargs["transport"] = NoNetworkTransport
    kwargs["auto_session_tracking"] = False
    return original(*args, **kwargs)
sentry_sdk.init = isolated_init
from app.main import app
from fastapi.testclient import TestClient
client = TestClient(app)
response = client.get("/live")
assert response.status_code == 200
assert response.json()["status"] == "ok"
assert "/health" in app.openapi()["paths"]
"""
    result = subprocess.run(
        [sys.executable, "-c", script], env=env,
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert ("[Sentry] Error tracking active" if enabled else
            "[Sentry] SENTRY_DSN not set") in result.stdout
