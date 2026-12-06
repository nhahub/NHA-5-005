"""Pydantic v2 schemas for Menu, MenuCategory, MenuItem, and Modifiers."""
from pydantic import BaseModel, Field
from typing import Optional
from uuid import UUID

from app.schemas.common import SanitizedStr


# ── Modifier Options ──

class ModifierOptionCreate(BaseModel):
    name: SanitizedStr
    price_adjustment: float = 0.0
    is_available: bool = True
    is_default: bool = False


class ModifierOptionResponse(BaseModel):
    id: UUID
    name: str
    price_adjustment: float
    is_available: bool
    is_default: bool

    model_config = {"from_attributes": True}


# ── Modifier Groups ──

class ModifierGroupCreate(BaseModel):
    name: SanitizedStr
    is_required: bool = False
    min_selections: int = 0
    max_selections: int = 10
    options: list[ModifierOptionCreate] = []


class ModifierGroupResponse(BaseModel):
    id: UUID
    name: str
    is_required: bool
    min_selections: int
    max_selections: int
    options: list[ModifierOptionResponse] = []

    model_config = {"from_attributes": True}


# ── Menu Items ──

class SizeVariant(BaseModel):
    size: SanitizedStr
    price: float


class MenuItemCreate(BaseModel):
    name: SanitizedStr = Field(..., min_length=1, max_length=255)
    description: Optional[SanitizedStr] = None
    ai_notes: Optional[SanitizedStr] = None
    base_price: float = Field(..., gt=0)
    station: Optional[SanitizedStr] = None
    size_variants: list[SizeVariant] = []
    allergens: list[SanitizedStr] = []
    dietary_tags: list[SanitizedStr] = []
    calories: Optional[int] = None
    tags: list[SanitizedStr] = []
    modifier_groups: list[ModifierGroupCreate] = []


class MenuItemUpdate(BaseModel):
    name: Optional[SanitizedStr] = None
    description: Optional[SanitizedStr] = None
    ai_notes: Optional[SanitizedStr] = None
    base_price: Optional[float] = None
    station: Optional[SanitizedStr] = None
    size_variants: Optional[list[SizeVariant]] = None
    is_available: Optional[bool] = None
    is_active: Optional[bool] = None
    allergens: Optional[list[SanitizedStr]] = None
    dietary_tags: Optional[list[SanitizedStr]] = None
    calories: Optional[int] = None
    tags: Optional[list[SanitizedStr]] = None


class MenuItemResponse(BaseModel):
    id: UUID
    category_id: UUID
    name: str
    description: Optional[str]
    ai_notes: Optional[str] = None
    base_price: float
    station: Optional[str] = None
    size_variants: list[dict]
    is_available: bool
    is_active: bool
    allergens: list[str]
    dietary_tags: list[str]
    calories: Optional[int]
    tags: list[str]
    modifier_groups: list[ModifierGroupResponse] = []

    model_config = {"from_attributes": True}


# ── Menu Categories ──

class MenuCategoryCreate(BaseModel):
    name: SanitizedStr
    description: Optional[SanitizedStr] = None
    station: Optional[SanitizedStr] = None


class MenuCategoryResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str]
    station: Optional[str] = None
    display_order: int
    is_active: bool
    items: list[MenuItemResponse] = []

    model_config = {"from_attributes": True}


# ── Menu ──

class MenuCreate(BaseModel):
    name: SanitizedStr
    description: Optional[SanitizedStr] = None


class MenuResponse(BaseModel):
    id: UUID
    restaurant_id: UUID
    name: str
    description: Optional[str]
    is_active: bool
    categories: list[MenuCategoryResponse] = []

    model_config = {"from_attributes": True}
