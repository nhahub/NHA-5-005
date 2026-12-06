"""Order, OrderItem, OrderItemModifier ORM models with deterministic state machine."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Boolean, DateTime, ForeignKey, Text, Float,
    Integer, Numeric, UniqueConstraint, Enum as SAEnum
)
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.core.types import GUID
import enum


class OrderStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    PENDING_CONFIRMATION = "PENDING_CONFIRMATION"
    CONFIRMED = "CONFIRMED"
    SENT_TO_POS = "SENT_TO_POS"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    READY = "READY"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"
    CANCELLATION_REQUESTED = "CANCELLATION_REQUESTED"
    CANCELLED_WITH_CREDIT = "CANCELLED_WITH_CREDIT"
    MANUAL_REVIEW = "MANUAL_REVIEW"


class OrderType(str, enum.Enum):
    PICKUP = "pickup"
    DELIVERY = "delivery"
    DINE_IN = "dine_in"


class PaymentMethod(str, enum.Enum):
    PAY_AT_PICKUP = "PAY_AT_PICKUP"
    CASH = "CASH"
    CARD_ON_DELIVERY = "CARD_ON_DELIVERY"


# Valid state transitions for the order lifecycle
VALID_TRANSITIONS = {
    OrderStatus.DRAFT: [OrderStatus.PENDING_CONFIRMATION, OrderStatus.CANCELLED],
    OrderStatus.PENDING_CONFIRMATION: [OrderStatus.CONFIRMED, OrderStatus.CANCELLED],
    OrderStatus.CONFIRMED: [
        OrderStatus.SENT_TO_POS,
        OrderStatus.PREPARING,
        OrderStatus.READY,
        OrderStatus.CANCELLED,
    ],
    OrderStatus.SENT_TO_POS: [
        OrderStatus.ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY,
        OrderStatus.FAILED,
        OrderStatus.CANCELLATION_REQUESTED,
        OrderStatus.CANCELLED_WITH_CREDIT,
        OrderStatus.MANUAL_REVIEW,
    ],
    OrderStatus.ACCEPTED: [
        OrderStatus.PREPARING,
        OrderStatus.READY,
        OrderStatus.CANCELLATION_REQUESTED,
        OrderStatus.CANCELLED_WITH_CREDIT,
        OrderStatus.MANUAL_REVIEW,
    ],
    OrderStatus.PREPARING: [
        OrderStatus.READY,
        OrderStatus.CANCELLATION_REQUESTED,
        OrderStatus.CANCELLED_WITH_CREDIT,
        OrderStatus.MANUAL_REVIEW,
    ],
    OrderStatus.READY: [OrderStatus.COMPLETED, OrderStatus.MANUAL_REVIEW],
    OrderStatus.COMPLETED: [OrderStatus.CANCELLATION_REQUESTED],
    OrderStatus.CANCELLED: [],
    OrderStatus.FAILED: [OrderStatus.SENT_TO_POS, OrderStatus.CANCELLED],  # Retry or cancel
    OrderStatus.CANCELLATION_REQUESTED: [
        OrderStatus.CANCELLED,
        OrderStatus.CANCELLED_WITH_CREDIT,
        OrderStatus.MANUAL_REVIEW,
    ],
    OrderStatus.CANCELLED_WITH_CREDIT: [],
    OrderStatus.MANUAL_REVIEW: [
        OrderStatus.PREPARING,
        OrderStatus.READY,
        OrderStatus.CANCELLED,
        OrderStatus.CANCELLED_WITH_CREDIT,
    ],
}


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "order_number", name="uq_restaurant_order_number"),
    )

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False, index=True)
    restaurant_id = Column(GUID(), ForeignKey("restaurants.id"), nullable=False, index=True)
    location_id = Column(GUID(), ForeignKey("locations.id"), nullable=False, index=True)
    call_id = Column(GUID(), ForeignKey("calls.id"), nullable=True, index=True)

    # Order number for customer-facing reference (scoped per restaurant)
    order_number = Column(String(20), nullable=False, index=True)

    # Customer info (from call)
    customer_name = Column(String(255), nullable=True)
    customer_phone = Column(String(20), nullable=True)
    delivery_address = Column(Text, nullable=True)

    # Order details
    order_type = Column(SAEnum(OrderType), default=OrderType.PICKUP, nullable=False)
    payment_method = Column(SAEnum(PaymentMethod), default=PaymentMethod.PAY_AT_PICKUP, nullable=False)
    status = Column(SAEnum(OrderStatus), default=OrderStatus.DRAFT, nullable=False, index=True)
    special_instructions = Column(Text, nullable=True)

    # Pricing (JSON-safe float return via asdecimal=False)
    subtotal = Column(Numeric(10, 2, asdecimal=False), default=0.0)
    tax_amount = Column(Numeric(10, 2, asdecimal=False), default=0.0)
    tax_rate = Column(Float, default=0.0)
    delivery_fee = Column(Numeric(10, 2, asdecimal=False), default=0.0)
    discount_amount = Column(Numeric(10, 2, asdecimal=False), default=0.0)
    total = Column(Numeric(10, 2, asdecimal=False), default=0.0)
    currency = Column(String(3), default="EGP")

    # POS integration
    external_order_id = Column(String(255), nullable=True)  # POS system order ID
    external_status = Column(String(100), nullable=True)

    # Timestamps
    confirmed_at = Column(DateTime(timezone=True), nullable=True)
    sent_to_pos_at = Column(DateTime(timezone=True), nullable=True)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    cancelled_at = Column(DateTime(timezone=True), nullable=True)
    cancellation_reason = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    location = relationship("Location", back_populates="orders")
    call = relationship("Call", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan", lazy="selectin")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    order_id = Column(GUID(), ForeignKey("orders.id"), nullable=False, index=True)
    menu_item_id = Column(GUID(), ForeignKey("menu_items.id"), nullable=False)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False)

    name = Column(String(255), nullable=False)  # Snapshot of item name
    quantity = Column(Integer, nullable=False, default=1)
    size = Column(String(50), nullable=True)
    unit_price = Column(Numeric(10, 2, asdecimal=False), nullable=False)
    modifier_total = Column(Numeric(10, 2, asdecimal=False), default=0.0)
    item_total = Column(Numeric(10, 2, asdecimal=False), nullable=False)  # (unit_price + modifier_total) * quantity
    special_instructions = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    order = relationship("Order", back_populates="items")
    modifiers = relationship("OrderItemModifier", back_populates="order_item", cascade="all, delete-orphan", lazy="selectin")


class OrderItemModifier(Base):
    __tablename__ = "order_item_modifiers"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    order_item_id = Column(GUID(), ForeignKey("order_items.id"), nullable=False, index=True)
    modifier_option_id = Column(GUID(), ForeignKey("modifier_options.id"), nullable=True)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False)

    name = Column(String(255), nullable=False)  # Snapshot: "Extra Cheese", "No Onions"
    price_adjustment = Column(Numeric(10, 2, asdecimal=False), default=0.0)
    is_removal = Column(Boolean, default=False)  # True for "No Onions" type modifiers

    order_item = relationship("OrderItem", back_populates="modifiers")
