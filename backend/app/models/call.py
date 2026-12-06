"""Call, Conversation, Escalation ORM models for voice session tracking."""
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


class CallStatus(str, enum.Enum):
    RINGING = "RINGING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    ESCALATED = "ESCALATED"
    ABANDONED = "ABANDONED"


class EscalationReason(str, enum.Enum):
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    REPEATED_AMBIGUITY = "REPEATED_AMBIGUITY"
    ANGRY_CUSTOMER = "ANGRY_CUSTOMER"
    ALLERGY_ALERT = "ALLERGY_ALERT"
    COMPLEX_COMPLAINT = "COMPLEX_COMPLAINT"
    POS_OUTAGE = "POS_OUTAGE"
    CUSTOMER_REQUEST = "CUSTOMER_REQUEST"
    ORDER_DISPUTE = "ORDER_DISPUTE"
    OTHER = "OTHER"


class EscalationPriority(str, enum.Enum):
    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"
    URGENT = "URGENT"


class Call(Base):
    __tablename__ = "calls"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False, index=True)
    restaurant_id = Column(GUID(), ForeignKey("restaurants.id"), nullable=False, index=True)
    location_id = Column(GUID(), ForeignKey("locations.id"), nullable=False, index=True)

    # Caller info
    caller_number = Column(String(20), nullable=True)
    caller_name = Column(String(255), nullable=True)

    # Call metadata
    status = Column(SAEnum(CallStatus), default=CallStatus.RINGING, nullable=False, index=True)
    call_source = Column(String(50), default="web_simulator")  # web_simulator | sip | pstn
    duration_seconds = Column(Integer, nullable=True)

    # AI performance metrics
    ai_resolution = Column(Boolean, nullable=True)  # True if AI resolved without escalation
    customer_sentiment = Column(String(20), nullable=True)  # positive | neutral | negative
    avg_confidence = Column(Float, nullable=True)
    total_tool_calls = Column(Integer, default=0)
    total_clarifications = Column(Integer, default=0)

    # Audio & transcript
    audio_url = Column(String(500), nullable=True)
    transcript = Column(JSON, default=list)  # [{role, content, timestamp}, ...]

    # Timing
    started_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    answered_at = Column(DateTime(timezone=True), nullable=True)
    ended_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    # Relationships
    location = relationship("Location", back_populates="calls")
    orders = relationship("Order", back_populates="call")
    escalations = relationship("Escalation", back_populates="call")
    conversations = relationship("Conversation", back_populates="call", cascade="all, delete-orphan")


class Conversation(Base):
    """Individual message turns within a call."""
    __tablename__ = "conversations"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    call_id = Column(GUID(), ForeignKey("calls.id"), nullable=False, index=True)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False)
    turn_index = Column(Integer, nullable=False)
    role = Column(String(20), nullable=False)  # customer | assistant | system | tool
    content = Column(Text, nullable=False)
    tool_name = Column(String(100), nullable=True)
    tool_args = Column(JSON, nullable=True)
    tool_result = Column(JSON, nullable=True)
    confidence = Column(Float, nullable=True)
    latency_ms = Column(Integer, nullable=True)  # Response time in milliseconds
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    call = relationship("Call", back_populates="conversations")


class Escalation(Base):
    __tablename__ = "escalations"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    call_id = Column(GUID(), ForeignKey("calls.id"), nullable=False, index=True)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False, index=True)
    restaurant_id = Column(GUID(), ForeignKey("restaurants.id"), nullable=False, index=True)
    location_id = Column(GUID(), ForeignKey("locations.id"), nullable=False, index=True)

    reason = Column(SAEnum(EscalationReason), nullable=False)
    priority = Column(SAEnum(EscalationPriority), default=EscalationPriority.NORMAL)
    description = Column(Text, nullable=True)
    ai_context = Column(JSON, default=dict)  # Snapshot of conversation state at escalation

    status = Column(String(50), default="open")  # open | assigned | resolved | closed
    assigned_to = Column(GUID(), ForeignKey("users.id"), nullable=True)
    resolution_notes = Column(Text, nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    call = relationship("Call", back_populates="escalations")
