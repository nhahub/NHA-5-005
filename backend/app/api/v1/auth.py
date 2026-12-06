"""Authentication API: Register, Login, and token management."""
from datetime import timedelta
from typing import Optional
from uuid import UUID
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
    enforce_rate_limit,
)
from app.models.tenant import Tenant, User, UserRole
from app.models.restaurant import Restaurant, AIConfig
from app.schemas.restaurant import LoginRequest, TokenResponse, RegisterRequest

router = APIRouter(prefix="/auth", tags=["Authentication"])


class DemoSessionRequest(BaseModel):
    restaurant_id: Optional[UUID] = None


class DemoSessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 1800
    restaurant_id: str
    restaurant_name: str
    currency: str



@router.post("/register", response_model=TokenResponse)
async def register(
    req: RegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Register a new tenant with a restaurant owner account (Rate limited: 3 req/min)."""
    await enforce_rate_limit(request, max_requests=3, window_seconds=60, action="register")
    # Check if email exists
    existing = await db.execute(select(User).where(User.email == req.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already registered")

    # Create tenant
    tenant = Tenant(
        name=req.tenant_name,
        slug=req.tenant_name.lower().replace(" ", "-"),
    )
    db.add(tenant)
    await db.flush()

    # Create restaurant
    restaurant = Restaurant(
        tenant_id=tenant.id,
        name=req.restaurant_name,
        slug=req.restaurant_name.lower().replace(" ", "-"),
    )
    db.add(restaurant)
    await db.flush()

    # Create default AI config
    ai_config = AIConfig(
        restaurant_id=restaurant.id,
        tenant_id=tenant.id,
        greeting=f"Thanks for calling {req.restaurant_name}! How can I help you today?",
    )
    db.add(ai_config)

    # Create user
    user = User(
        tenant_id=tenant.id,
        email=req.email,
        hashed_password=hash_password(req.password),
        full_name=req.full_name,
        role=UserRole.RESTAURANT_OWNER,
        restaurant_id=restaurant.id,
    )
    db.add(user)
    await db.flush()

    token = create_access_token({"sub": str(user.id), "tenant_id": str(tenant.id), "role": user.role.value})
    return TokenResponse(
        access_token=token,
        user_id=str(user.id),
        tenant_id=str(tenant.id),
        role=user.role.value,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    req: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Login with email and password (Rate limited: 5 req/min)."""
    await enforce_rate_limit(request, max_requests=5, window_seconds=60, action="login")
    result = await db.execute(select(User).where(User.email == req.email))
    user = result.scalar_one_or_none()

    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is deactivated")

    token = create_access_token({"sub": str(user.id), "tenant_id": str(user.tenant_id), "role": user.role.value})
    return TokenResponse(
        access_token=token,
        user_id=str(user.id),
        tenant_id=str(user.tenant_id),
        role=user.role.value,
    )


@router.get("/me")
async def get_me(current_user=Depends(get_current_user)):
    """Get current authenticated user profile."""
    return {
        "id": str(current_user.id),
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role),
        "tenant_id": str(current_user.tenant_id),
        "restaurant_id": str(current_user.restaurant_id) if current_user.restaurant_id else None,
    }


@router.post("/demo-session", response_model=DemoSessionResponse)
async def create_demo_session(
    request: Request,
    body: Optional[DemoSessionRequest] = None,
    db: AsyncSession = Depends(get_db),
):
    """Issue a short-lived (30 minutes) signed JWT token scoped to the active default restaurant."""
    await enforce_rate_limit(request, max_requests=30, window_seconds=60, action="demo-session")
    settings = get_settings()
    restaurant = None

    if body and body.restaurant_id:
        result = await db.execute(
            select(Restaurant).where(Restaurant.id == body.restaurant_id, Restaurant.is_active == True)
        )
        restaurant = result.scalar_one_or_none()
        if not restaurant:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Requested demo restaurant '{body.restaurant_id}' not found or inactive",
            )
    else:
        if settings.RESTAURANT_SLUG:
            result = await db.execute(
                select(Restaurant).where(
                    Restaurant.slug == settings.RESTAURANT_SLUG,
                    Restaurant.is_active == True,
                ).limit(1)
            )
            restaurant = result.scalar_one_or_none()

        if not restaurant:
            # Fallback to newest active restaurant (matching /restaurants/venues ordering)
            result = await db.execute(
                select(Restaurant).where(Restaurant.is_active == True).order_by(Restaurant.created_at.desc()).limit(1)
            )
            restaurant = result.scalar_one_or_none()

    if not restaurant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active restaurant available for demo session. Please run seed script.",
        )

    expires_delta = timedelta(minutes=30)
    payload = {
        "sub": "demo-session",
        "restaurant_id": str(restaurant.id),
        "tenant_id": str(restaurant.tenant_id),
        "role": "DEMO_USER",
        "type": "demo_session",
        "is_demo": True,
    }
    token = create_access_token(payload, expires_delta=expires_delta)

    return DemoSessionResponse(
        access_token=token,
        token_type="bearer",
        expires_in=1800,
        restaurant_id=str(restaurant.id),
        restaurant_name=restaurant.name,
        currency=getattr(restaurant, "currency", "EGP") or "EGP",
    )

