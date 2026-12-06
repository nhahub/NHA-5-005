"""Pydantic v2 schemas for Orders and OrderItems."""
from pydantic import BaseModel, Field, field_validator
from typing import Optional
from uuid import UUID
from datetime import datetime

from app.schemas.common import SanitizedStr


class OrderItemModifierRequest(BaseModel):
    name: SanitizedStr
    price_adjustment: Optional[float] = None
    is_removal: bool = False
    modifier_option_id: Optional[str] = None


class AddOrderItemRequest(BaseModel):
    menu_item_id: str
    quantity: int = Field(default=1, ge=1, le=99)
    size: Optional[SanitizedStr] = None
    modifiers: list[OrderItemModifierRequest] = []
    special_instructions: Optional[SanitizedStr] = None


class ModifyOrderItemRequest(BaseModel):
    quantity: Optional[int] = Field(default=None, ge=1, le=99)
    size: Optional[SanitizedStr] = None
    modifiers: Optional[list[OrderItemModifierRequest]] = None
    special_instructions: Optional[SanitizedStr] = None


class CreateOrderRequest(BaseModel):
    restaurant_id: str
    location_id: str
    customer_name: Optional[SanitizedStr] = None
    customer_phone: Optional[str] = None
    delivery_address: Optional[SanitizedStr] = None
    order_type: str = "pickup"  # pickup | delivery | dine_in
    payment_method: str = "PAY_AT_PICKUP"


class ConfirmOrderRequest(BaseModel):
    payment_method: str = "PAY_AT_PICKUP"
    order_type: Optional[str] = None
    delivery_address: Optional[SanitizedStr] = None


class CancelOrderRequest(BaseModel):
    reason: SanitizedStr


class OrderItemModifierResponse(BaseModel):
    id: UUID
    name: str
    price_adjustment: float
    is_removal: bool

    model_config = {"from_attributes": True}


class OrderItemResponse(BaseModel):
    id: UUID
    menu_item_id: UUID
    name: str
    quantity: int
    size: Optional[str] = None
    unit_price: float
    modifier_total: float
    item_total: float
    special_instructions: Optional[str] = None
    modifiers: list[OrderItemModifierResponse] = []

    model_config = {"from_attributes": True}


class OrderResponse(BaseModel):
    id: UUID
    order_number: str
    tenant_id: UUID
    restaurant_id: UUID
    location_id: UUID
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    delivery_address: Optional[str] = None
    order_type: str
    payment_method: str
    status: str
    special_instructions: Optional[str] = None
    subtotal: float
    tax_amount: float
    tax_rate: float
    delivery_fee: float = 0.0
    discount_amount: float = 0.0
    total: float
    currency: str
    external_order_id: Optional[str] = None
    items: list[OrderItemResponse] = []
    confirmed_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    cancellation_reason: Optional[str] = None
    created_at: datetime

    @field_validator("delivery_fee", "discount_amount", mode="before")
    @classmethod
    def _coerce_optional_money(cls, v):
        return 0.0 if v is None else float(v)

    model_config = {"from_attributes": True}


class OrderListResponse(BaseModel):
    orders: list[OrderResponse]
    total: int
    page: int
    per_page: int
