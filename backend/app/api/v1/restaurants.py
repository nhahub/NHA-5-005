"""Restaurant & Location API endpoints."""
import re
import uuid
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import get_current_user, require_role, enforce_restaurant_scope
from app.models.restaurant import Restaurant, Location, AIConfig
from app.models.menu import Menu, MenuCategory, MenuItem
from app.models.tenant import User, UserRole
from app.schemas.restaurant import (
    RestaurantCreate, RestaurantUpdate, RestaurantResponse,
    LocationCreate, LocationUpdate, LocationResponse,
    AIConfigUpdate, AIConfigResponse, RestaurantOnboardRequest,
)

router = APIRouter(tags=["Restaurants"])

_RESTAURANT_MANAGER_ROLES = (
    UserRole.PLATFORM_ADMIN,
    UserRole.RESTAURANT_OWNER,
    UserRole.RESTAURANT_MANAGER,
)


# ── Venues & Universal Onboarding ──

@router.get("/restaurants/venues")
async def list_venues(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all venues with their location, phone, address, and AI greeting for instant venue switching."""
    stmt = (
        select(Restaurant)
        .where(Restaurant.tenant_id == current_user.tenant_id)
        .options(
            selectinload(Restaurant.locations),
            selectinload(Restaurant.ai_config),
            selectinload(Restaurant.menus),
        )
        .order_by(Restaurant.created_at.desc())
    )
    result = await db.execute(stmt)
    restaurants = result.scalars().all()

    venues = []
    for r in restaurants:
        loc = r.locations[0] if r.locations else None
        ai_cfg = r.ai_config
        menu = r.menus[0] if r.menus else None
        venues.append({
            "id": str(r.id),
            "name": r.name,
            "slug": r.slug,
            "cuisine_type": r.cuisine_type or "برجر",
            "tax_rate": r.tax_rate,
            "currency": getattr(r, "currency", "EGP") or "EGP",
            "location_id": str(loc.id) if loc else None,
            "phone": (loc.phone if loc and loc.phone else ""),
            "address": (
                f"{loc.address_line1}, {loc.city}, {loc.state} {loc.zip_code}".strip(" ,")
                if loc else ""
            ),
            "greeting": (
                f"أهلاً بكم في {r.name}! معكم المساعد الصوتي الذكي من فويس داين، تفضلوا بطلبكم."
                if (
                    not ai_cfg
                    or not ai_cfg.greeting
                    or "معاك محمد" in ai_cfg.greeting
                    or "تؤمر بإيه" in ai_cfg.greeting
                    or "تُؤْمُر" in ai_cfg.greeting
                    or ("VoiceDine" not in ai_cfg.greeting and "فويس داين" not in ai_cfg.greeting and "المساعد" not in ai_cfg.greeting)
                )
                else re.sub(r"\bVoice\s*Dine\b", "فويس داين", ai_cfg.greeting, flags=re.IGNORECASE)
            ),
            "menu_id": str(menu.id) if menu else None,
        })
    return venues


@router.post("/restaurants/onboard")
async def onboard_restaurant(
    req: RestaurantOnboardRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_RESTAURANT_MANAGER_ROLES)),
):
    """Universal B2B onboarding endpoint: provisions Restaurant, Location, AI Config, and full Menu in one atomic step."""
    base_slug = re.sub(r'[^a-zA-Z0-9]+', '-', req.name.lower()).strip('-')
    if not base_slug:
        base_slug = f"restaurant-{uuid.uuid4().hex[:6]}"
    slug = f"{base_slug}-{uuid.uuid4().hex[:4]}"

    # 1. Create Restaurant
    restaurant = Restaurant(
        tenant_id=current_user.tenant_id,
        name=req.name,
        slug=slug,
        cuisine_type=req.cuisine_type or "General",
        tax_rate=req.tax_rate,
    )
    db.add(restaurant)
    await db.flush()

    # 2. Create Default Location
    default_hours = {
        "monday": {"open": "10:00", "close": "22:00"},
        "tuesday": {"open": "10:00", "close": "22:00"},
        "wednesday": {"open": "10:00", "close": "22:00"},
        "thursday": {"open": "10:00", "close": "22:00"},
        "friday": {"open": "10:00", "close": "23:00"},
        "saturday": {"open": "11:00", "close": "23:00"},
        "sunday": {"open": "11:00", "close": "21:00"},
    }
    location = Location(
        restaurant_id=restaurant.id,
        tenant_id=current_user.tenant_id,
        name="Main Location",
        address_line1=req.address or "شارع الجيش",
        city=req.city or "المنصورة",
        state=req.state or "الدقهلية",
        zip_code=req.zip_code or "35511",
        phone=req.phone or "050-2345678",
        operating_hours=default_hours,
    )
    db.add(location)
    await db.flush()

    # 3. Create AI Voice Config
    greeting = req.greeting or f"أهلاً وسهلاً بحضرتك في {req.name}! أنا المساعد الذكي الصوتي لـ VoiceDine، تؤمر بإيه النهاردة؟"
    ai_config = AIConfig(
        restaurant_id=restaurant.id,
        tenant_id=current_user.tenant_id,
        ai_name="VoiceDine AI",
        voice_id="ar-EG-SalmaNeural",
        personality=f"Friendly, upbeat, and efficient AI ordering assistant for {req.name}.",
        greeting=greeting,
        upselling_enabled=True,
        upselling_prompt="تحب تضيف مشروب أو بطاطس مع الطلب؟",
        cancellation_window_minutes=15,
    )
    db.add(ai_config)
    await db.flush()

    # 4. Create Menu
    menu = Menu(
        restaurant_id=restaurant.id,
        tenant_id=current_user.tenant_id,
        name="Main Menu",
        description=f"Full menu for {req.name}",
    )
    db.add(menu)
    await db.flush()

    # 5. Populate Categories & Items
    created_items_count = 0
    for c_idx, cat_data in enumerate(req.categories):
        cat = MenuCategory(
            menu_id=menu.id,
            tenant_id=current_user.tenant_id,
            name=cat_data.name,
            description=cat_data.description,
            station=cat_data.station,
            display_order=c_idx,
        )
        db.add(cat)
        await db.flush()

        for i_idx, item_data in enumerate(cat_data.items):
            item = MenuItem(
                category_id=cat.id,
                tenant_id=current_user.tenant_id,
                name=item_data.name,
                description=item_data.description,
                base_price=float(round(float(item_data.base_price or 0.0), 2)),
                station=item_data.station or cat_data.station,
                allergens=item_data.allergens or [],
                dietary_tags=item_data.dietary_tags or [],
                is_available=True,
                display_order=i_idx,
            )
            db.add(item)
            created_items_count += 1
        await db.flush()


    await db.commit()
    await db.refresh(restaurant)

    return {
        "id": str(restaurant.id),
        "name": restaurant.name,
        "slug": restaurant.slug,
        "cuisine_type": restaurant.cuisine_type,
        "tax_rate": restaurant.tax_rate,
        "location_id": str(location.id),
        "phone": location.phone,
        "address": f"{location.address_line1}, {location.city}, {location.state} {location.zip_code}",
        "greeting": ai_config.greeting,
        "menu_id": str(menu.id),
        "total_categories": len(req.categories),
        "total_items": created_items_count,
        "message": f"Restaurant '{restaurant.name}' onboarded successfully!",
    }


# ── Restaurants ──

@router.get("/restaurants", response_model=list[RestaurantResponse])
async def list_restaurants(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Restaurant).where(Restaurant.tenant_id == current_user.tenant_id)
    )
    return result.scalars().all()


@router.get("/restaurants/{restaurant_id}", response_model=RestaurantResponse)
async def get_restaurant(
    restaurant_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Restaurant).where(
            Restaurant.id == restaurant_id,
            Restaurant.tenant_id == current_user.tenant_id,
        )
    )
    restaurant = result.scalar_one_or_none()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return restaurant


@router.post("/restaurants", response_model=RestaurantResponse)
async def create_restaurant(
    data: RestaurantCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_RESTAURANT_MANAGER_ROLES)),
):
    restaurant = Restaurant(tenant_id=current_user.tenant_id, **data.model_dump())
    db.add(restaurant)
    # Create default AI config
    ai_config = AIConfig(
        restaurant_id=restaurant.id,
        tenant_id=current_user.tenant_id,
        greeting=f"Thanks for calling {data.name}! How can I help you today?",
    )
    db.add(ai_config)
    await db.flush()
    return restaurant


@router.patch("/restaurants/{restaurant_id}", response_model=RestaurantResponse)
async def update_restaurant(
    restaurant_id: UUID,
    data: RestaurantUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_RESTAURANT_MANAGER_ROLES)),
):
    enforce_restaurant_scope(current_user, restaurant_id)
    result = await db.execute(
        select(Restaurant).where(
            Restaurant.id == restaurant_id,
            Restaurant.tenant_id == current_user.tenant_id,
        )
    )
    restaurant = result.scalar_one_or_none()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(restaurant, field, value)
    await db.flush()
    return restaurant


# ── Locations ──

@router.get("/restaurants/{restaurant_id}/locations", response_model=list[LocationResponse])
async def list_locations(
    restaurant_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Location).where(
            Location.restaurant_id == restaurant_id,
            Location.tenant_id == current_user.tenant_id,
        )
    )
    return result.scalars().all()


@router.post("/restaurants/{restaurant_id}/locations", response_model=LocationResponse)
async def create_location(
    restaurant_id: UUID,
    data: LocationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_RESTAURANT_MANAGER_ROLES)),
):
    enforce_restaurant_scope(current_user, restaurant_id)
    location = Location(
        restaurant_id=restaurant_id,
        tenant_id=current_user.tenant_id,
        **data.model_dump(),
    )
    db.add(location)
    await db.flush()
    return location


@router.patch("/restaurants/{restaurant_id}/locations/{location_id}", response_model=LocationResponse)
async def update_location(
    restaurant_id: UUID,
    location_id: UUID,
    data: LocationUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_RESTAURANT_MANAGER_ROLES)),
):
    enforce_restaurant_scope(current_user, restaurant_id)
    result = await db.execute(
        select(Location).where(
            Location.id == location_id,
            Location.restaurant_id == restaurant_id,
            Location.tenant_id == current_user.tenant_id,
        )
    )
    location = result.scalar_one_or_none()
    if not location:
        raise HTTPException(status_code=404, detail="Location not found")
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(location, field, value)
    await db.flush()
    return location


# ── AI Config ──

@router.get("/restaurants/{restaurant_id}/ai-config", response_model=AIConfigResponse)
async def get_ai_config(
    restaurant_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(AIConfig).where(
            AIConfig.restaurant_id == restaurant_id,
            AIConfig.tenant_id == current_user.tenant_id,
        )
    )
    config = result.scalar_one_or_none()
    if not config:
        raise HTTPException(status_code=404, detail="AI config not found")
    return config


@router.patch("/restaurants/{restaurant_id}/ai-config", response_model=AIConfigResponse)
async def update_ai_config(
    restaurant_id: UUID,
    data: AIConfigUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_RESTAURANT_MANAGER_ROLES)),
):
    enforce_restaurant_scope(current_user, restaurant_id)
    result = await db.execute(
        select(AIConfig).where(
            AIConfig.restaurant_id == restaurant_id,
            AIConfig.tenant_id == current_user.tenant_id,
        )
    )
    config = result.scalar_one_or_none()
    if not config:
        raise HTTPException(status_code=404, detail="AI config not found")
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(config, field, value)
    await db.flush()
    return config
