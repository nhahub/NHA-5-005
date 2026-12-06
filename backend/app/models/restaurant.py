"""Restaurant, Location, PhoneNumber, Integration, and AIConfig ORM models."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Boolean, DateTime, ForeignKey, Text, Float,
    Integer, JSON, Enum as SAEnum
)
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.core.types import GUID
import enum


class IntegrationProvider(str, enum.Enum):
    LOCAL_POS = "local_pos"
    OPEN_POS = "open_pos"
    TASTY_IGNITER = "tasty_igniter"
    SQUARE_SANDBOX = "square_sandbox"


class Restaurant(Base):
    __tablename__ = "restaurants"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    slug = Column(String(100), nullable=False, index=True)
    description = Column(Text, nullable=True)
    cuisine_type = Column(String(100), nullable=True)
    logo_url = Column(String(500), nullable=True)
    tax_rate = Column(Float, default=0.14)  # 14% Egyptian VAT
    default_delivery_fee = Column(Float, default=25.0)  # Default delivery fee in EGP
    currency = Column(String(3), default="EGP")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    tenant = relationship("Tenant", back_populates="restaurants")
    locations = relationship("Location", back_populates="restaurant", cascade="all, delete-orphan")
    users = relationship("User", back_populates="restaurant")
    menus = relationship("Menu", back_populates="restaurant", cascade="all, delete-orphan")
    ai_config = relationship("AIConfig", back_populates="restaurant", uselist=False, cascade="all, delete-orphan")


class Location(Base):
    __tablename__ = "locations"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    restaurant_id = Column(GUID(), ForeignKey("restaurants.id"), nullable=False, index=True)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    address_line1 = Column(String(255), nullable=False)
    address_line2 = Column(String(255), nullable=True)
    city = Column(String(100), nullable=False)
    state = Column(String(100), nullable=False)
    zip_code = Column(String(20), nullable=False)
    country = Column(String(50), default="EG")
    phone = Column(String(20), nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    timezone = Column(String(50), default="Africa/Cairo")
    is_active = Column(Boolean, default=True)
    is_accepting_orders = Column(Boolean, default=True)

    # Operating hours as JSON: {"monday": {"open": "09:00", "close": "22:00"}, ...}
    operating_hours = Column(JSON, default=dict)
    holiday_hours = Column(JSON, default=dict)  # {"2024-12-25": {"closed": true}}

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    restaurant = relationship("Restaurant", back_populates="locations")
    phone_numbers = relationship("PhoneNumber", back_populates="location", cascade="all, delete-orphan")
    integrations = relationship("Integration", back_populates="location", cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="location")
    calls = relationship("Call", back_populates="location")


class PhoneNumber(Base):
    __tablename__ = "phone_numbers"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    location_id = Column(GUID(), ForeignKey("locations.id"), nullable=False, index=True)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False, index=True)
    number = Column(String(20), unique=True, nullable=False)
    label = Column(String(100), nullable=True)  # "Main Line", "Orders Line"
    is_active = Column(Boolean, default=True)
    after_hours_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    location = relationship("Location", back_populates="phone_numbers")


class Integration(Base):
    __tablename__ = "integrations"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    location_id = Column(GUID(), ForeignKey("locations.id"), nullable=False, index=True)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False, index=True)
    provider = Column(SAEnum(IntegrationProvider), nullable=False)
    is_active = Column(Boolean, default=True)
    config = Column(JSON, default=dict)  # Provider-specific config (encrypted in prod)
    webhook_secret = Column(String(255), nullable=True)
    last_sync_at = Column(DateTime(timezone=True), nullable=True)
    sync_status = Column(String(50), default="pending")  # pending | synced | error
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    location = relationship("Location", back_populates="integrations")


class AIConfig(Base):
    __tablename__ = "ai_configs"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    restaurant_id = Column(GUID(), ForeignKey("restaurants.id"), unique=True, nullable=False)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False)

    # Voice & Personality
    ai_name = Column(String(100), default="AI Assistant")
    voice_id = Column(String(100), default="en-US-JennyNeural")
    language = Column(String(10), default="en")
    personality = Column(Text, default="Friendly, professional, and helpful restaurant assistant")
    greeting = Column(Text, default="Thanks for calling! How can I help you today?")

    # Behavior
    upselling_enabled = Column(Boolean, default=True)
    upselling_prompt = Column(Text, default="Would you like to add a drink or side to your order?")
    confirmation_required = Column(Boolean, default=True)

    # Confidence Thresholds
    confidence_execute = Column(Float, default=0.95)
    confidence_confirm = Column(Float, default=0.80)
    max_clarification_attempts = Column(Integer, default=3)

    # Cancellation Policy
    cancellation_window_minutes = Column(Integer, default=15)
    allow_cancellation_if_preparing = Column(Boolean, default=False)

    # Escalation
    escalation_enabled = Column(Boolean, default=True)
    escalation_triggers = Column(JSON, default=list)  # List of trigger codes

    # Audio Recording
    record_calls = Column(Boolean, default=True)
    audio_retention_days = Column(Integer, default=30)
    transcript_retention_days = Column(Integer, default=90)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    restaurant = relationship("Restaurant", back_populates="ai_config")
