"""Pydantic v2 schemas for Restaurant, Location, Integration, and AIConfig."""
from pydantic import BaseModel, Field, field_validator
from typing import Optional
from uuid import UUID
from datetime import datetime

from app.schemas.common import SanitizedStr


# ── Restaurant ──

class RestaurantCreate(BaseModel):
    name: SanitizedStr = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=100)
    description: Optional[SanitizedStr] = None
    cuisine_type: Optional[SanitizedStr] = None
    tax_rate: float = Field(default=0.14, ge=0, le=0.5)
    default_delivery_fee: float = Field(default=25.0, ge=0.0)
    currency: str = "EGP"


class RestaurantUpdate(BaseModel):
    name: Optional[SanitizedStr] = None
    description: Optional[SanitizedStr] = None
    cuisine_type: Optional[SanitizedStr] = None
    default_timezone: Optional[str] = None
    tax_rate: Optional[float] = None
    default_delivery_fee: Optional[float] = Field(default=None, ge=0.0)
    is_active: Optional[bool] = None


class RestaurantResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    name: str
    slug: str
    description: Optional[str]
    cuisine_type: Optional[str]
    default_timezone: Optional[str] = "Africa/Cairo"
    tax_rate: float
    default_delivery_fee: float = 25.0
    currency: str
    is_active: bool
    created_at: datetime

    @field_validator("default_delivery_fee", mode="before")
    @classmethod
    def _coerce_delivery_fee(cls, v):
        return 25.0 if v is None else float(v)

    model_config = {"from_attributes": True}


# ── Location ──

class LocationCreate(BaseModel):
    name: SanitizedStr = Field(..., min_length=1, max_length=255)
    address_line1: SanitizedStr
    address_line2: Optional[SanitizedStr] = None
    city: SanitizedStr
    state: SanitizedStr
    zip_code: SanitizedStr
    country: str = "US"
    phone: Optional[str] = None
    timezone: str = "America/New_York"
    operating_hours: dict = {}
    holiday_hours: dict = {}


class LocationUpdate(BaseModel):
    name: Optional[SanitizedStr] = None
    address_line1: Optional[SanitizedStr] = None
    city: Optional[SanitizedStr] = None
    state: Optional[SanitizedStr] = None
    zip_code: Optional[SanitizedStr] = None
    phone: Optional[str] = None
    is_active: Optional[bool] = None
    is_accepting_orders: Optional[bool] = None
    operating_hours: Optional[dict] = None
    holiday_hours: Optional[dict] = None


class LocationResponse(BaseModel):
    id: UUID
    restaurant_id: UUID
    name: str
    address_line1: str
    address_line2: Optional[str]
    city: str
    state: str
    zip_code: str
    country: str
    phone: Optional[str]
    timezone: str
    is_active: bool
    is_accepting_orders: bool
    operating_hours: dict
    created_at: datetime

    model_config = {"from_attributes": True}


# ── AI Config ──

class AIConfigUpdate(BaseModel):
    ai_name: Optional[SanitizedStr] = None
    voice_id: Optional[str] = None
    language: Optional[str] = None
    personality: Optional[SanitizedStr] = None
    greeting: Optional[SanitizedStr] = None
    upselling_enabled: Optional[bool] = None
    upselling_prompt: Optional[SanitizedStr] = None
    confirmation_required: Optional[bool] = None
    confidence_execute: Optional[float] = None
    confidence_confirm: Optional[float] = None
    max_clarification_attempts: Optional[int] = None
    cancellation_window_minutes: Optional[int] = None
    allow_cancellation_if_preparing: Optional[bool] = None
    escalation_enabled: Optional[bool] = None
    record_calls: Optional[bool] = None
    audio_retention_days: Optional[int] = None
    transcript_retention_days: Optional[int] = None


class AIConfigResponse(BaseModel):
    id: UUID
    restaurant_id: UUID
    ai_name: str
    voice_id: str
    language: str
    personality: str
    greeting: str
    upselling_enabled: bool
    confirmation_required: bool
    confidence_execute: float
    confidence_confirm: float
    max_clarification_attempts: int
    cancellation_window_minutes: int
    escalation_enabled: bool
    record_calls: bool

    model_config = {"from_attributes": True}


# ── Auth ──

class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    tenant_id: str
    role: str


class RegisterRequest(BaseModel):
    email: str
    password: str = Field(..., min_length=8)
    full_name: SanitizedStr
    tenant_name: SanitizedStr
    restaurant_name: SanitizedStr


# ── Universal Onboarding ──

class OnboardMenuItem(BaseModel):
    name: SanitizedStr
    base_price: float = 0.0
    price: Optional[float] = None
    description: Optional[SanitizedStr] = None
    station: Optional[SanitizedStr] = None
    allergens: list[SanitizedStr] = []
    dietary_tags: list[SanitizedStr] = []

    def model_post_init(self, __context):
        if self.price is not None and self.base_price == 0.0:
            self.base_price = self.price


class OnboardCategory(BaseModel):
    name: SanitizedStr
    description: Optional[SanitizedStr] = None
    station: Optional[SanitizedStr] = None
    items: list[OnboardMenuItem] = []



class RestaurantOnboardRequest(BaseModel):
    name: SanitizedStr = Field(..., min_length=1, max_length=255)
    cuisine_type: Optional[SanitizedStr] = "General"
    phone: Optional[str] = "050-2345678"
    address: Optional[SanitizedStr] = "شارع الجيش"
    city: Optional[SanitizedStr] = "المنصورة"
    state: Optional[SanitizedStr] = "الدقهلية"
    zip_code: Optional[SanitizedStr] = "35511"
    tax_rate: float = Field(default=0.14, ge=0.0, le=0.5)
    default_delivery_fee: float = Field(default=25.0, ge=0.0)
    greeting: Optional[SanitizedStr] = None
    categories: list[OnboardCategory] = []

