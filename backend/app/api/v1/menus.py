"""Menu API: CRUD for menus, categories, items, and availability toggling."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user, require_role, enforce_restaurant_scope
from app.models.tenant import User, UserRole
from app.services.menu_service import MenuService
from app.schemas.menu import (
    MenuCreate, MenuCategoryCreate,
    MenuItemCreate, MenuItemUpdate,
)

router = APIRouter(tags=["Menu"])

_MENU_MANAGER_ROLES = (
    UserRole.PLATFORM_ADMIN,
    UserRole.RESTAURANT_OWNER,
    UserRole.RESTAURANT_MANAGER,
)


@router.get("/restaurants/{restaurant_id}/menu")
async def get_full_menu(
    restaurant_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = MenuService(db)
    return await service.get_full_menu(restaurant_id, current_user.tenant_id)


@router.post("/restaurants/{restaurant_id}/menu")
async def create_menu(
    restaurant_id: UUID,
    data: MenuCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_MENU_MANAGER_ROLES)),
):
    enforce_restaurant_scope(current_user, restaurant_id)
    service = MenuService(db)
    menu = await service.create_menu(restaurant_id, current_user.tenant_id, data.name, data.description)
    return {"id": str(menu.id), "name": menu.name}


@router.post("/restaurants/{restaurant_id}/menu/{menu_id}/categories")
async def create_category(
    restaurant_id: UUID,
    menu_id: UUID,
    data: MenuCategoryCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_MENU_MANAGER_ROLES)),
):
    enforce_restaurant_scope(current_user, restaurant_id)
    service = MenuService(db)
    cat = await service.create_category(
        menu_id, current_user.tenant_id, data.name, data.description, station=data.station
    )
    return {"id": str(cat.id), "name": cat.name, "station": cat.station}


@router.post("/restaurants/{restaurant_id}/menu/categories/{category_id}/items")
async def create_menu_item(
    restaurant_id: UUID,
    category_id: UUID,
    data: MenuItemCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_MENU_MANAGER_ROLES)),
):
    enforce_restaurant_scope(current_user, restaurant_id)
    service = MenuService(db)
    item = await service.create_item(category_id, current_user.tenant_id, data.model_dump())
    return {
        "id": str(item.id),
        "name": item.name,
        "description": item.description,
        "ai_notes": item.ai_notes,
        "base_price": float(round(float(item.base_price or 0.0), 2)),
        "station": item.station,
    }


@router.patch("/restaurants/{restaurant_id}/menu/items/{item_id}")
@router.patch("/restaurants/{restaurant_id}/items/{item_id}", include_in_schema=False)
async def update_menu_item(
    restaurant_id: UUID,
    item_id: UUID,
    data: MenuItemUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_MENU_MANAGER_ROLES)),
):
    enforce_restaurant_scope(current_user, restaurant_id)
    service = MenuService(db)
    updated = await service.update_item(item_id, current_user.tenant_id, data.model_dump(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Menu item not found")

    return {"success": True, "message": "Item updated", "item": updated}


@router.get("/restaurants/{restaurant_id}/menu/search")
async def search_menu(
    restaurant_id: UUID,
    q: str = "",
    category: str = None,
    top_k: int = 8,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = MenuService(db)
    results = await service.search_menu_items(restaurant_id, current_user.tenant_id, q, category, top_k=top_k)
    return {"results": results, "count": len(results)}


@router.get("/restaurants/{restaurant_id}/menu/rag-search")
async def rag_search_menu(
    restaurant_id: UUID,
    q: str = "",
    category: str = None,
    top_k: int = 6,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Semantic + BM25 Hybrid Menu RAG search returning similarity scores and `ai_notes`."""
    service = MenuService(db)
    results = await service.search_menu_items(restaurant_id, current_user.tenant_id, q, category, top_k=top_k)
    return {"query": q, "results": results, "count": len(results)}


@router.post("/restaurants/{restaurant_id}/menu/items/{item_id}/toggle-availability")
@router.patch("/restaurants/{restaurant_id}/menu/items/{item_id}/toggle-availability", include_in_schema=False)
@router.patch("/restaurants/{restaurant_id}/items/{item_id}/toggle-availability", include_in_schema=False)
async def toggle_item_availability(
    restaurant_id: UUID,
    item_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_MENU_MANAGER_ROLES)),
):
    """Instant 86'ing toggle for menu items."""
    enforce_restaurant_scope(current_user, restaurant_id)
    service = MenuService(db)
    item = await service.get_menu_item(item_id, current_user.tenant_id)
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")

    new_status = not item.get("is_available", True)
    await service.toggle_availability(item_id, current_user.tenant_id, new_status)
    return {"item_id": str(item_id), "is_available": new_status}
