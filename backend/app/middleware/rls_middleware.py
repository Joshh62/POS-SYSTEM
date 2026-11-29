from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from jwt import InvalidTokenError
from app.auth import decode_access_token, tenant_context
from app.database import set_rls_business_id, reset_rls_business_id


class RLSMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        business_id = -1
        header = request.headers.get("Authorization", "")
        if header.startswith("Bearer "):
            try:
                business_id = tenant_context(decode_access_token(header[7:]))
            except InvalidTokenError:
                pass
        request.state.business_id = business_id
        token = set_rls_business_id(business_id)
        try:
            return await call_next(request)
        finally:
            reset_rls_business_id(token)
