"""Menu Service: CRUD, search, availability checking, and AI-facing menu operations."""
from uuid import UUID
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.menu import Menu, MenuCategory, MenuItem, ModifierGroup, ModifierOption
from app.core.redis import cache_menu, get_cached_menu, invalidate_menu_cache
from app.core.pubsub import publish_kds_event
from app.ai.menu_rag import MenuRAGEngine


class MenuService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_full_menu(self, restaurant_id: UUID, tenant_id: UUID) -> dict:
        """Get the complete menu tree for a restaurant (used by AI and dashboard)."""
        # Check cache first
        cached = await get_cached_menu(str(restaurant_id))
        if cached:
            return cached

        result = await self.db.execute(
            select(Menu)
            .where(Menu.restaurant_id == restaurant_id, Menu.tenant_id == tenant_id, Menu.is_active == True)
            .options(
                selectinload(Menu.categories)
                .selectinload(MenuCategory.items)
                .selectinload(MenuItem.modifier_groups)
                .selectinload(ModifierGroup.options)
            )
            .order_by(Menu.display_order)
        )
        menus = result.scalars().all()

        menu_data = {
            "restaurant_id": str(restaurant_id),
            "menus": [self._serialize_menu(m) for m in menus],
        }

        # Cache for 5 minutes
        await cache_menu(str(restaurant_id), menu_data, ttl=300)
        return menu_data

    async def search_menu_items(
        self,
        restaurant_id: UUID,
        tenant_id: UUID,
        query: str,
        category: Optional[str] = None,
        top_k: int = 8,
    ) -> list[dict]:
        """Search menu items using the Hybrid Menu RAG Engine (Vector + BM25 + RapidFuzz RRF)."""
        menu_data = await self.get_full_menu(restaurant_id, tenant_id)
        return MenuRAGEngine.retrieve_from_menu_data(
            restaurant_id=restaurant_id,
            tenant_id=tenant_id,
            menu_data=menu_data,
            query=query or "",
            top_k=top_k,
            category=category,
            include_unavailable=False,
        )

    async def get_menu_item(self, item_id: UUID, tenant_id: UUID) -> Optional[dict]:
        """Get a single menu item with full details."""
        result = await self.db.execute(
            select(MenuItem)
            .where(MenuItem.id == item_id, MenuItem.tenant_id == tenant_id)
            .options(
                selectinload(MenuItem.modifier_groups)
                .selectinload(ModifierGroup.options)
            )
        )
        item = result.scalar_one_or_none()
        if not item:
            return None
        return self._serialize_item(item)

    async def check_availability(self, item_ids: list[UUID], tenant_id: UUID) -> dict[str, bool]:
        """Check availability for multiple items."""
        result = await self.db.execute(
            select(MenuItem.id, MenuItem.name, MenuItem.is_available)
            .where(MenuItem.id.in_(item_ids), MenuItem.tenant_id == tenant_id)
        )
        rows = result.all()
        return {str(row.id): row.is_available for row in rows}

    async def toggle_availability(self, item_id: UUID, tenant_id: UUID, available: bool) -> bool:
        """Toggle 86'd status for a menu item (instant cache invalidation)."""
        result = await self.db.execute(
            select(MenuItem)
            .join(MenuCategory)
            .join(Menu)
            .where(MenuItem.id == item_id, MenuItem.tenant_id == tenant_id)
        )
        item = result.scalar_one_or_none()
        if not item:
            return False

        item.is_available = available
        await self.db.flush()

        # Invalidate cache so AI context refreshes immediately
        menu_result = await self.db.execute(
            select(Menu.restaurant_id)
            .join(MenuCategory)
            .join(MenuItem)
            .where(MenuItem.id == item_id)
        )
        restaurant_id = menu_result.scalar_one_or_none()
        if restaurant_id:
            await invalidate_menu_cache(str(restaurant_id))
            MenuRAGEngine.invalidate_restaurant_index(str(restaurant_id))
            await publish_kds_event(
                restaurant_id=restaurant_id,
                event_type="ITEM_86D",
                data={
                    "item_id": str(item_id),
                    "name": getattr(item, "name", ""),
                    "is_available": available,
                    "restaurant_id": str(restaurant_id),
                },
            )

        return True

    async def create_menu(self, restaurant_id: UUID, tenant_id: UUID, name: str, description: str = None) -> Menu:
        menu = Menu(
            restaurant_id=restaurant_id,
            tenant_id=tenant_id,
            name=name,
            description=description,
        )
        self.db.add(menu)
        await self.db.flush()
        return menu

    async def create_category(self, menu_id: UUID, tenant_id: UUID, name: str, description: str = None, station: str = None) -> MenuCategory:
        cat = MenuCategory(
            menu_id=menu_id,
            tenant_id=tenant_id,
            name=name,
            description=description,
            station=station,
        )
        self.db.add(cat)
        await self.db.flush()
        return cat

    async def create_item(self, category_id: UUID, tenant_id: UUID, data: dict) -> MenuItem:
        item = MenuItem(
            category_id=category_id,
            tenant_id=tenant_id,
            name=data["name"],
            description=data.get("description"),
            ai_notes=data.get("ai_notes"),
            base_price=float(round(float(data["base_price"]), 2)),
            station=data.get("station"),
            size_variants=[sv if isinstance(sv, dict) else sv.model_dump() for sv in data.get("size_variants", [])],
            allergens=data.get("allergens", []),
            dietary_tags=data.get("dietary_tags", []),
            calories=data.get("calories"),
            tags=data.get("tags", []),
        )
        self.db.add(item)
        await self.db.flush()

        # Create modifier groups
        for mg_data in data.get("modifier_groups", []):
            mg = ModifierGroup(
                menu_item_id=item.id,
                tenant_id=tenant_id,
                name=mg_data["name"] if isinstance(mg_data, dict) else mg_data.name,
                is_required=mg_data.get("is_required", False) if isinstance(mg_data, dict) else mg_data.is_required,
                min_selections=mg_data.get("min_selections", 0) if isinstance(mg_data, dict) else mg_data.min_selections,
                max_selections=mg_data.get("max_selections", 10) if isinstance(mg_data, dict) else mg_data.max_selections,
            )
            self.db.add(mg)
            await self.db.flush()

            options = mg_data.get("options", []) if isinstance(mg_data, dict) else mg_data.options
            for opt_data in options:
                raw_adj = opt_data.get("price_adjustment", 0) if isinstance(opt_data, dict) else opt_data.price_adjustment
                opt = ModifierOption(
                    group_id=mg.id,
                    tenant_id=tenant_id,
                    name=opt_data["name"] if isinstance(opt_data, dict) else opt_data.name,
                    price_adjustment=float(round(float(raw_adj or 0.0), 2)),
                    is_available=opt_data.get("is_available", True) if isinstance(opt_data, dict) else opt_data.is_available,
                    is_default=opt_data.get("is_default", False) if isinstance(opt_data, dict) else opt_data.is_default,
                )
                self.db.add(opt)

        await self.db.flush()
        rest_res = await self.db.execute(
            select(Menu.restaurant_id).join(MenuCategory).where(MenuCategory.id == category_id)
        )
        rest_id = rest_res.scalar_one_or_none()
        if rest_id:
            await invalidate_menu_cache(str(rest_id))
            MenuRAGEngine.invalidate_restaurant_index(str(rest_id))
        return item

    async def update_item(self, item_id: UUID | str, tenant_id: UUID, data: dict) -> Optional[dict]:
        """Update menu item fields (including `ai_notes`) and invalidate Menu + RAG caches immediately."""
        resolved_id = item_id if isinstance(item_id, UUID) else UUID(str(item_id))
        result = await self.db.execute(
            select(MenuItem)
            .where(MenuItem.id == resolved_id, MenuItem.tenant_id == tenant_id)
            .options(
                selectinload(MenuItem.modifier_groups)
                .selectinload(ModifierGroup.options)
            )
        )
        item = result.scalar_one_or_none()
        if not item:
            return None

        for field_name in ("name", "description", "ai_notes", "station", "is_active", "allergens", "dietary_tags", "calories", "tags"):
            if field_name in data and data[field_name] is not None:
                setattr(item, field_name, data[field_name])

        if "ai_notes" in data and data["ai_notes"] == "":
            item.ai_notes = ""

        if "base_price" in data and data["base_price"] is not None:
            item.base_price = float(round(float(data["base_price"]), 2))

        if "size_variants" in data and data["size_variants"] is not None:
            item.size_variants = [
                sv if isinstance(sv, dict) else sv.model_dump()
                for sv in data["size_variants"]
            ]

        if "is_available" in data and data["is_available"] is not None:
            await self.toggle_availability(resolved_id, tenant_id, bool(data["is_available"]))
        else:
            await self.db.flush()
            rest_res = await self.db.execute(
                select(Menu.restaurant_id)
                .join(MenuCategory)
                .join(MenuItem)
                .where(MenuItem.id == resolved_id)
            )
            rest_id = rest_res.scalar_one_or_none()
            if rest_id:
                await invalidate_menu_cache(str(rest_id))
                MenuRAGEngine.invalidate_restaurant_index(str(rest_id))

        await self.db.commit()
        return self._serialize_item(item)

    # ── Serialization Helpers ──

    def _serialize_menu(self, menu: Menu) -> dict:
        return {
            "id": str(menu.id),
            "name": menu.name,
            "description": menu.description,
            "categories": [
                self._serialize_category(c)
                for c in menu.categories
                if c.is_active
            ],
        }

    def _serialize_category(self, cat: MenuCategory) -> dict:
        return {
            "id": str(cat.id),
            "name": cat.name,
            "description": cat.description,
            "station": getattr(cat, "station", None),
            "items": [
                self._serialize_item(item)
                for item in cat.items
                if item.is_active
            ],
        }

    def _serialize_item(self, item: MenuItem) -> dict:
        return {
            "id": str(item.id),
            "name": item.name,
            "description": item.description,
            "ai_notes": getattr(item, "ai_notes", None),
            "base_price": float(round(float(item.base_price or 0.0), 2)),
            "station": getattr(item, "station", None),
            "size_variants": item.size_variants or [],
            "is_available": item.is_available,
            "allergens": item.allergens or [],
            "dietary_tags": item.dietary_tags or [],
            "calories": item.calories,
            "tags": item.tags or [],
            "modifier_groups": [
                self._serialize_modifier_group(mg)
                for mg in (item.modifier_groups or [])
            ],
        }

    def _serialize_modifier_group(self, mg: ModifierGroup) -> dict:
        return {
            "id": str(mg.id),
            "name": mg.name,
            "is_required": mg.is_required,
            "min_selections": mg.min_selections,
            "max_selections": mg.max_selections,
            "options": [
                {
                    "id": str(opt.id),
                    "name": opt.name,
                    "price_adjustment": float(round(float(opt.price_adjustment or 0.0), 2)),
                    "is_available": opt.is_available,
                    "is_default": opt.is_default,
                }
                for opt in (mg.options or [])
            ],
        }
