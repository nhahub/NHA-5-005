"""Tenant-scoped human handoff queue endpoints."""
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.tenant import User
from app.services.escalation_service import EscalationService


router = APIRouter(prefix="/escalations", tags=["Escalations"])


class EscalationResponse(BaseModel):
    id: UUID
    call_id: UUID
    restaurant_id: UUID
    location_id: UUID
    reason: str
    priority: str
    description: str | None
    ai_context: dict
    status: str
    resolution_notes: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class EscalationListResponse(BaseModel):
    escalations: list[EscalationResponse]
    total: int
    page: int
    per_page: int


class ResolveEscalationRequest(BaseModel):
    resolution_notes: str = Field(default="", max_length=2000)


@router.get("", response_model=EscalationListResponse)
async def list_escalations(
    restaurant_id: UUID | None = None,
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return only open handoffs belonging to the authenticated tenant."""
    service = EscalationService(db)
    escalations, total = await service.list_open_escalations(
        current_user.tenant_id, restaurant_id, page, per_page
    )
    return EscalationListResponse(
        escalations=[EscalationResponse.model_validate(item) for item in escalations],
        total=total,
        page=page,
        per_page=per_page,
    )


@router.patch("/{escalation_id}/resolve", response_model=EscalationResponse)
async def resolve_escalation(
    escalation_id: UUID,
    payload: ResolveEscalationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Resolve a handoff after enforcing the current user's tenant boundary."""
    service = EscalationService(db)
    try:
        escalation = await service.resolve_escalation(
            escalation_id,
            current_user.tenant_id,
            payload.resolution_notes,
            current_user.id,
        )
    except ValueError:
        raise HTTPException(status_code=404, detail="Escalation not found")
    return EscalationResponse.model_validate(escalation)
