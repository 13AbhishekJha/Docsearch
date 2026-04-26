"""
app/core/auth/tokens.py  —  JWT creation and verification.
"""
import jwt
from datetime import datetime, timedelta, timezone

from app.config import Config


def create_token(tenant_id: str) -> str:
    payload = {
        "sub": tenant_id,
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(hours=Config.JWT_EXPIRY_HOURS),
    }
    return jwt.encode(payload, Config.SECRET_KEY, algorithm=Config.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    """Raise jwt.ExpiredSignatureError or jwt.InvalidTokenError on failure."""
    return jwt.decode(token, Config.SECRET_KEY, algorithms=[Config.JWT_ALGORITHM])
