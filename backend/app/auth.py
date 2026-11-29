from datetime import datetime, timedelta
import jwt
from dotenv import load_dotenv
import bcrypt
import os

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY", "")
if len(SECRET_KEY.encode("utf-8")) < 32 or not SECRET_KEY.strip() or SECRET_KEY == "fallback-secret-change-in-production":
    raise RuntimeError("SECRET_KEY must be configured securely (at least 32 bytes)")
ALGORITHM  = os.getenv("ALGORITHM", "HS256")
if ALGORITHM != "HS256":
    raise RuntimeError("Only HS256 is supported")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 480))
if ACCESS_TOKEN_EXPIRE_MINUTES <= 0:
    raise RuntimeError("Token lifetime must be positive")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    to_encode["exp"] = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def decode_access_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM], options={"require": ["sub", "exp"]})
    except (TypeError, ValueError, OverflowError) as exc:
        raise jwt.InvalidTokenError("Invalid token claims") from exc
    if not isinstance(payload.get("sub"), str) or not payload["sub"].strip():
        raise jwt.InvalidTokenError("Invalid subject")
    for field in ("exp", "iat", "nbf"):
        if field in payload and type(payload[field]) is not int:
            raise jwt.InvalidTokenError("Invalid temporal claim")
    return payload


def tenant_context(payload: dict) -> int:
    user_id = payload.get("user_id")
    if type(user_id) is not int or user_id <= 0:
        return -1
    branch_id = payload.get("branch_id")
    if branch_id is not None and (type(branch_id) is not int or branch_id <= 0):
        return -1
    role = payload.get("role")
    if role == "superadmin":
        return 0
    business_id = payload.get("business_id")
    if role not in ("admin", "manager", "cashier") or type(business_id) is not int or business_id <= 0:
        return -1
    return business_id
