"""Audit Service: immutable event logging for all tenant actions."""
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.audit import AuditLog


class AuditService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def log(
        self,
        tenant_id: UUID,
        actor_type: str,
        event: str,
        resource_type: str = None,
        resource_id: str = None,
        description: str = None,
        actor_id: UUID = None,
        before_state: dict = None,
        after_state: dict = None,
        metadata_extra: dict = None,
    ):
        """Create an immutable audit log entry."""
        entry = AuditLog(
            tenant_id=tenant_id,
            actor_id=actor_id,
            actor_type=actor_type,
            event=event,
            resource_type=resource_type,
            resource_id=resource_id,
            description=description,
            before_state=before_state,
            after_state=after_state,
            metadata_extra=metadata_extra or {},
        )
        self.db.add(entry)
        await self.db.flush()
        return entry
