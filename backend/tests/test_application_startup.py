"""Exercise actual Sentry integration constructors in fresh processes."""
import os
import subprocess
import sys

import pytest


@pytest.mark.parametrize("enabled", [False, True])
def test_application_import_with_sentry(enabled):
    env = os.environ.copy()
    env["DATABASE_URL"] = "postgresql://test:test@127.0.0.1:1/test"
    env["SECRET_KEY"] = "synthetic-startup-test-only-not-production"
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


@pytest.mark.parametrize("enabled", [False, True])
def test_uvicorn_lifespan_and_http(enabled):
    # No inherited provider credentials or production database configuration.
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP") if k in os.environ}
    env.update(DATABASE_URL="postgresql://test:test@127.0.0.1:1/test",
               SECRET_KEY="synthetic-startup-test-only-not-production",
               SENTRY_DSN="http://public@127.0.0.1:1/1" if enabled else "")
    script = """
import asyncio
import socket
import httpx
import sentry_sdk
import uvicorn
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
from app import scheduler
calls = []
# Exercise the real lifespan but suppress scheduled database writes and messaging.
scheduler.start_scheduler = lambda: calls.append("started")
async def verify():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, lifespan="on", log_level="warning"))
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            for _ in range(200):
                if server.started:
                    break
                if task.done():
                    await task
                    raise AssertionError("server exited before startup")
                await asyncio.sleep(0.05)
            assert server.started
            assert calls == ["started"]
            async with httpx.AsyncClient(trust_env=False, timeout=5) as client:
                response = await client.get(f"http://127.0.0.1:{port}/live")
                assert response.status_code == 200
                assert response.json()["status"] == "ok"
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, timeout=10)
asyncio.run(verify())
"""
    result = subprocess.run([sys.executable, "-c", script], env=env,
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert ("[Sentry] Error tracking active" if enabled else
            "[Sentry] SENTRY_DSN not set") in result.stdout
