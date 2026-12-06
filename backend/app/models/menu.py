"""Menu, MenuCategory, MenuItem, ModifierGroup, and ModifierOption ORM models."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Boolean, DateTime, ForeignKey, Text,
    Integer, JSON, Numeric
)
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.core.types import GUID


class Menu(Base):
    __tablename__ = "menus"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    restaurant_id = Column(GUID(), ForeignKey("restaurants.id"), nullable=False, index=True)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)  # "Main Menu", "Breakfast", "Lunch"
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    display_order = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    restaurant = relationship("Restaurant", back_populates="menus")
    categories = relationship("MenuCategory", back_populates="menu", cascade="all, delete-orphan",
                              order_by="MenuCategory.display_order")


class MenuCategory(Base):
    __tablename__ = "menu_categories"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    menu_id = Column(GUID(), ForeignKey("menus.id"), nullable=False, index=True)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)  # "Burgers", "Drinks", "Sides"
    description = Column(Text, nullable=True)
    station = Column(String(50), nullable=True)  # "grill" | "fryer" | "sushi" | "bar"
    display_order = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    menu = relationship("Menu", back_populates="categories")
    items = relationship("MenuItem", back_populates="category", cascade="all, delete-orphan",
                         order_by="MenuItem.display_order")


class MenuItem(Base):
    __tablename__ = "menu_items"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    category_id = Column(GUID(), ForeignKey("menu_categories.id"), nullable=False, index=True)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    ai_notes = Column(Text, nullable=True)  # Per-item custom note indexed in Menu RAG
    base_price = Column(Numeric(10, 2, asdecimal=False), nullable=False)  # Base price (JSON-safe float)
    station = Column(String(50), nullable=True)  # Optional station override ("grill" | "fryer" | "sushi" | "bar")

    # Size variants as JSON: [{"size": "small", "price": 5.99}, {"size": "large", "price": 8.99}]
    size_variants = Column(JSON, default=list)

    # Availability
    is_available = Column(Boolean, default=True)  # 86'd toggle
    is_active = Column(Boolean, default=True)

    # Dietary & Allergen info
    allergens = Column(JSON, default=list)  # ["gluten", "dairy", "nuts"]
    dietary_tags = Column(JSON, default=list)  # ["vegetarian", "vegan", "gluten-free"]
    calories = Column(Integer, nullable=True)

    # Images
    image_url = Column(String(500), nullable=True)

    # Search
    tags = Column(JSON, default=list)  # ["popular", "spicy", "new"]
    display_order = Column(Integer, default=0)

    # POS mapping
    external_id = Column(String(255), nullable=True)  # ID in connected POS system

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    category = relationship("MenuCategory", back_populates="items")
    modifier_groups = relationship("ModifierGroup", back_populates="menu_item", cascade="all, delete-orphan")


class ModifierGroup(Base):
    __tablename__ = "modifier_groups"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    menu_item_id = Column(GUID(), ForeignKey("menu_items.id"), nullable=False, index=True)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)  # "Protein Choice", "Toppings", "Extras"
    description = Column(Text, nullable=True)
    is_required = Column(Boolean, default=False)
    min_selections = Column(Integer, default=0)
    max_selections = Column(Integer, default=10)
    display_order = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    menu_item = relationship("MenuItem", back_populates="modifier_groups")
    options = relationship("ModifierOption", back_populates="group", cascade="all, delete-orphan",
                           order_by="ModifierOption.display_order")


class ModifierOption(Base):
    __tablename__ = "modifier_options"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    group_id = Column(GUID(), ForeignKey("modifier_groups.id"), nullable=False, index=True)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)  # "Extra Cheese", "No Onions"
    price_adjustment = Column(Numeric(10, 2, asdecimal=False), default=0.0)  # Additional cost (JSON-safe float)
    is_available = Column(Boolean, default=True)
    is_default = Column(Boolean, default=False)
    display_order = Column(Integer, default=0)
    external_id = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    group = relationship("ModifierGroup", back_populates="options")
