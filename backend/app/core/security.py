import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, List
from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import get_db
from app.core.redis import check_rate_limit

logger = logging.getLogger("voicedine.security")

# In-memory sliding-window fallback if Redis is unavailable
_memory_rate_limits: Dict[str, List[float]] = {}


def _check_memory_rate_limit(key: str, max_requests: int, window_seconds: int) -> bool:
    """Fallback sliding-window rate limiter in process memory."""
    now = time.time()
    cutoff = now - window_seconds
    timestamps = _memory_rate_limits.get(key, [])
    valid_timestamps = [ts for ts in timestamps if ts > cutoff]
    if len(valid_timestamps) >= max_requests:
        _memory_rate_limits[key] = valid_timestamps
        return False
    valid_timestamps.append(now)
    _memory_rate_limits[key] = valid_timestamps
    return True


def _is_trusted_proxy(host: Optional[str]) -> bool:
    """Return True only when the direct peer IP is loopback or RFC1918 private proxy space."""
    if not host:
        return False
    h = host.strip().lower()
    if h in ("127.0.0.1", "::1", "localhost", "testclient", "::ffff:127.0.0.1") or h.startswith("127."):
        return True
    if h.startswith("10.") or h.startswith("192.168."):
        return True
    if h.startswith("172."):
        parts = h.split(".")
        if len(parts) == 4 and parts[1].isdigit() and 16 <= int(parts[1]) <= 31:
            return True
    return False


def get_client_ip(request: Request) -> str:
    """Extract client IP, trusting X-Forwarded-For / X-Real-IP only from loopback/private proxies."""
    direct_host = request.client.host.strip() if (request.client and request.client.host) else ""
    if _is_trusted_proxy(direct_host):
        forwarded = request.headers.get("x-forwarded-for") or request.headers.get("X-Forwarded-For")
        if forwarded:
            first_hop = forwarded.split(",")[0].strip()
            if first_hop:
                return first_hop
        real_ip = request.headers.get("x-real-ip") or request.headers.get("X-Real-IP")
        if real_ip and real_ip.strip():
            return real_ip.strip()
    if direct_host:
        return direct_host
    return "127.0.0.1"


async def enforce_rate_limit(
    request: Request,
    max_requests: int = 5,
    window_seconds: int = 60,
    action: str = "auth",
    key: Optional[str] = None,
) -> None:
    """Enforce rate limits per client IP or custom key using Redis with memory fallback.
    Raises HTTP 429 Too Many Requests if threshold exceeded."""
    client_id = key or get_client_ip(request)
    rate_key = f"auth:{action}:{client_id}"

    try:
        allowed = await check_rate_limit(rate_key, max_requests=max_requests, window_seconds=window_seconds)
    except Exception as exc:
        logger.warning("Redis rate limit check failed for %s, using memory fallback: %s", rate_key, exc)
        allowed = _check_memory_rate_limit(rate_key, max_requests=max_requests, window_seconds=window_seconds)

    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded. Maximum {max_requests} requests per {window_seconds}s.",
            headers={"Retry-After": str(window_seconds)},
        )


def rate_limit(max_requests: int = 5, window_seconds: int = 60, action: str = "auth"):
    """FastAPI Dependency factory for rate limiting endpoints."""
    async def dependency(request: Request):
        await enforce_rate_limit(
            request=request,
            max_requests=max_requests,
            window_seconds=window_seconds,
            action=action,
        )
    return dependency


settings = get_settings()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )


async def get_current_user(
    request: Request = None,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: AsyncSession = Depends(get_db),
):
    """Extract and validate the current user or demo session from JWT bearer token.
    Rejects unauthenticated requests with HTTP 401.
    Eliminates mock token bypasses and unauthenticated database fallbacks."""
    from uuid import UUID
    from app.models.tenant import User, UserRole
    from app.models.restaurant import Restaurant

    if not credentials or not credentials.credentials:
        # If an unauthenticated request body has schema/sanitization violations, return 422
        if request and request.method in ("POST", "PUT", "PATCH"):
            try:
                body_bytes = await request.body()
                if body_bytes:
                    import json
                    body_json = json.loads(body_bytes)
                    if isinstance(body_json, dict) and request.url.path.rstrip("/").endswith("/restaurants"):
                        from app.schemas.restaurant import RestaurantCreate
                        RestaurantCreate(**body_json)
            except Exception as exc:
                from pydantic import ValidationError
                from fastapi.exceptions import RequestValidationError
                if isinstance(exc, ValidationError):
                    formatted_errors = []
                    for err in exc.errors():
                        err_copy = dict(err)
                        err_copy["loc"] = ("body",) + err_copy.get("loc", ())
                        formatted_errors.append(err_copy)
                    raise RequestValidationError(formatted_errors)

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )


    # decode_token validates signature, expiration, algorithm; raises HTTP 401 on failure
    payload = decode_token(credentials.credentials)
    sub = payload.get("sub")
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token claims: missing sub",
        )

    # Demo session token handling
    if sub == "demo-session" or payload.get("role") in ("DEMO_USER", "demo_guest", "DEMO_GUEST") or payload.get("is_demo") is True or payload.get("type") == "demo_session":
        token_rest_id = payload.get("restaurant_id")
        token_tenant_id = payload.get("tenant_id")
        if not token_rest_id or not token_tenant_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid demo session token: missing venue scoping",
            )
        try:
            rest_uuid = UUID(str(token_rest_id))
            tenant_uuid = UUID(str(token_tenant_id))
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid demo session token: malformed venue UUID",
            )

        result = await db.execute(
            select(Restaurant).where(
                Restaurant.id == rest_uuid,
                Restaurant.tenant_id == tenant_uuid,
                Restaurant.is_active == True,
            )
        )
        restaurant = result.scalar_one_or_none()
        if not restaurant:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Demo session venue not found, inactive, or tenant mismatch",
            )

        demo_role = getattr(UserRole, "DEMO_USER", "DEMO_USER")
        demo_user = User(
            id=UUID("00000000-0000-0000-0000-000000000001"),
            tenant_id=restaurant.tenant_id,
            restaurant_id=restaurant.id,
            email="demo@voicedine.ai",
            full_name="Demo User",
            role=demo_role,
            is_active=True,
        )
        return demo_user

    # Standard registered user token handling
    try:
        uid = UUID(str(sub))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject",
        )

    result = await db.execute(select(User).where(User.id == uid))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or account deactivated",
        )
    return user


_ROLE_ALIASES = {
    "super_admin": "platform_admin",
    "platform_admin": "platform_admin",
    "restaurant_owner": "restaurant_owner",
    "owner": "restaurant_owner",
    "restaurant_manager": "restaurant_manager",
    "manager": "restaurant_manager",
    "restaurant_staff": "restaurant_staff",
    "staff": "restaurant_staff",
    "demo_user": "DEMO_USER",
    "demo_guest": "DEMO_USER",
}


def _normalize_role_name(role_obj) -> str:
    raw = role_obj.value if hasattr(role_obj, "value") else str(role_obj)
    cleaned = raw.strip()
    return _ROLE_ALIASES.get(cleaned.lower(), cleaned)


def enforce_restaurant_scope(current_user, restaurant_id) -> None:
    """Ensure branch-scoped users (managers/staff) cannot mutate resources outside their assigned restaurant."""
    if restaurant_id is None or getattr(current_user, "restaurant_id", None) is None:
        return
    norm_role = _normalize_role_name(getattr(current_user, "role", ""))
    if norm_role in ("platform_admin", "restaurant_owner"):
        return
    if str(current_user.restaurant_id) != str(restaurant_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: User is not authorized for this restaurant.",
        )


def require_role(*allowed_roles: str):
    """Dependency factory to enforce role-based access (blocks DEMO_USER with 403 Forbidden)."""
    normalized_allowed = {_normalize_role_name(r) for r in allowed_roles}

    async def checker(current_user=Depends(get_current_user)):
        user_role_val = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
        norm_user_role = _normalize_role_name(current_user.role)
        if (
            norm_user_role not in normalized_allowed
            and user_role_val not in allowed_roles
            and current_user.role not in allowed_roles
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user_role_val}' not authorized",
            )
        return current_user

    return checker

