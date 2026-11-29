import asyncio
import base64
import hashlib
import hmac
import json
import os
import subprocess
import sys
import time

import jwt
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.auth import SECRET_KEY, decode_access_token, tenant_context
from app.database import get_rls_business_id, set_rls_business_id, reset_rls_business_id
from app.middleware.rls_middleware import RLSMiddleware


def claims(**overrides):
    return dict({"sub": "synthetic-user", "user_id": 1, "role": "admin",
                 "business_id": 17, "branch_id": 18, "exp": int(time.time()) + 600},
                **overrides)


def sign(payload, key=SECRET_KEY, algorithm="HS256"):
    return jwt.encode(payload, key, algorithm=algorithm)


def test_legacy_hs256_wire_format():
    def b64(data):
        return base64.urlsafe_b64encode(data).rstrip(b"=")
    payload = claims()
    message = b64(b'{"alg":"HS256","typ":"JWT"}') + b"." + b64(json.dumps(payload).encode())
    signature = hmac.new(SECRET_KEY.encode(), message, hashlib.sha256).digest()
    assert decode_access_token((message + b"." + b64(signature)).decode()) == payload


@pytest.mark.parametrize("field,value", [("exp", 1), ("exp", "9999999999"),
    ("sub", ""), ("sub", 1), ("sub", None)])
def test_invalid_claim(field, value):
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(sign(claims(**{field: value})))


@pytest.mark.parametrize("field", ["sub", "exp"])
def test_required_claim(field):
    payload = claims()
    del payload[field]
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(sign(payload))


def test_wrong_signature_and_algorithm():
    for token in (sign(claims(), key="x" * 40), sign(claims(), algorithm="HS384"), "invalid"):
        with pytest.raises(jwt.InvalidTokenError):
            decode_access_token(token)


@pytest.mark.parametrize("value", [None, 0, -1, True, "17", 17.0, [], {}])
def test_invalid_tenant(value):
    assert tenant_context(claims(business_id=value)) == -1


@pytest.mark.parametrize("value", [None, 0, -1, True, "1"])
def test_invalid_identity(value):
    assert tenant_context(claims(user_id=value, role="superadmin")) == -1


def test_context_roles():
    assert tenant_context(claims()) == 17
    assert tenant_context(claims(role="manager")) == 17
    assert tenant_context(claims(role="cashier")) == 17
    assert tenant_context(claims(role="unknown")) == -1
    assert tenant_context(claims(role="superadmin", business_id=None)) == 0


def test_request_context_isolation():
    app = FastAPI()
    app.add_middleware(RLSMiddleware)
    @app.get("/")
    async def endpoint(request: Request):
        return {"state": request.state.business_id, "context": get_rls_business_id()}
    client = TestClient(app)
    for payload, expected in [(claims(), 17), (claims(business_id=None), -1),
                              (claims(role="superadmin", business_id=None), 0),
                              (None, -1)]:
        headers = {"Authorization": "Bearer " + sign(payload)} if payload else {}
        assert client.get("/", headers=headers).json() == {"state": expected, "context": expected}


def test_context_reset_on_exception():
    async def run():
        from starlette.requests import Request
        middleware = RLSMiddleware(lambda *args: None)
        request = Request({"type": "http", "headers": [(b"authorization", ("Bearer " + sign(claims())).encode())]})
        async def fail(request):
            assert get_rls_business_id() == 17
            raise RuntimeError("synthetic")
        outer = set_rls_business_id(99)
        try:
            with pytest.raises(RuntimeError, match="synthetic"):
                await middleware.dispatch(request, fail)
            assert get_rls_business_id() == 99
        finally:
            reset_rls_business_id(outer)
    asyncio.run(run())


@pytest.mark.parametrize("overrides", [{"SECRET_KEY": ""}, {"SECRET_KEY": "short"},
    {"ALGORITHM": "HS384"}, {"ACCESS_TOKEN_EXPIRE_MINUTES": "0"}])
def test_invalid_startup_configuration(overrides):
    env = dict(os.environ, SECRET_KEY="synthetic-test-secret-not-for-production",
               ALGORITHM="HS256", ACCESS_TOKEN_EXPIRE_MINUTES="480")
    env.update(overrides)
    result = subprocess.run([sys.executable, "-c", "import app.auth"], env=env,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode != 0


@pytest.mark.parametrize("field", ["exp", "iat", "nbf"])
@pytest.mark.parametrize("value", [None, [], {}, True, 1.5, "9999999999"])
def test_malformed_temporal_claims(field, value):
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(sign(claims(**{field: value})))


@pytest.mark.parametrize("value", [True, 18.0, "18", [], {}, 0, -1])
def test_invalid_branch_claim(value):
    assert tenant_context(claims(branch_id=value)) == -1


def test_malformed_token_middleware_fails_closed():
    app = FastAPI()
    app.add_middleware(RLSMiddleware)
    @app.get("/")
    async def endpoint(request: Request):
        return {"context": get_rls_business_id()}
    client = TestClient(app)
    for payload in (claims(exp=[]), claims(iat={}), claims(nbf=None), claims(branch_id=True)):
        response = client.get("/", headers={"Authorization": "Bearer " + sign(payload)})
        assert response.status_code == 200
        assert response.json() == {"context": -1}


def test_valid_superadmin_token():
    payload = claims(role="superadmin", business_id=None, branch_id=None)
    assert tenant_context(decode_access_token(sign(payload))) == 0
