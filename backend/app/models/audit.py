"""AuditLog model for immutable event tracking across all tenant actions."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, ForeignKey, Text, JSON
from app.core.database import Base
from app.core.types import GUID


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(GUID(), ForeignKey("tenants.id"), nullable=False, index=True)
    actor_id = Column(GUID(), nullable=True)  # User or system
    actor_type = Column(String(50), nullable=False)  # user | system | ai | webhook
    event = Column(String(100), nullable=False, index=True)  # order.created, menu.updated, etc.
    resource_type = Column(String(100), nullable=True)  # order, menu_item, call, etc.
    resource_id = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    before_state = Column(JSON, nullable=True)
    after_state = Column(JSON, nullable=True)
    metadata_extra = Column(JSON, default=dict)  # IP, user-agent, etc.
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
