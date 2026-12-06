"""Escalation Service: human handoff queue management."""
from uuid import UUID
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.models.call import Escalation, EscalationReason, EscalationPriority, Call, CallStatus
from app.services.audit_service import AuditService


class EscalationService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.audit = AuditService(db)

    async def create_escalation(
        self,
        call_id: UUID,
        tenant_id: UUID,
        restaurant_id: UUID,
        location_id: UUID,
        reason: str,
        priority: str = "NORMAL",
        description: str = None,
        ai_context: dict = None,
    ) -> Escalation:
        """Create a new escalation ticket (idempotent per open/assigned call_id)."""
        if call_id is not None:
            existing_res = await self.db.execute(
                select(Escalation)
                .where(
                    Escalation.call_id == call_id,
                    Escalation.tenant_id == tenant_id,
                    Escalation.status.in_(["open", "assigned"]),
                )
                .order_by(Escalation.created_at.desc())
                .limit(1)
            )
            existing_escalation = existing_res.scalar_one_or_none()
            if existing_escalation is not None:
                return existing_escalation

        reason_map = {
            "AGENT_UNCERTAINTY": EscalationReason.LOW_CONFIDENCE,
            "CUSTOMER_FRUSTRATION": EscalationReason.ANGRY_CUSTOMER,
            "UNSUPPORTED_REQUEST": EscalationReason.CUSTOMER_REQUEST,
            "PAYMENT_ISSUE": EscalationReason.ORDER_DISPUTE,
        }
        norm_reason = (reason or "OTHER").strip().upper()
        try:
            resolved_reason = EscalationReason(norm_reason)
        except ValueError:
            resolved_reason = reason_map.get(norm_reason, EscalationReason.OTHER)

        norm_priority = (priority or "NORMAL").strip().upper()
        try:
            resolved_priority = EscalationPriority(norm_priority)
        except ValueError:
            resolved_priority = EscalationPriority.NORMAL

        escalation = Escalation(
            call_id=call_id,
            tenant_id=tenant_id,
            restaurant_id=restaurant_id,
            location_id=location_id,
            reason=resolved_reason,
            priority=resolved_priority,
            description=description,
            ai_context=ai_context or {},
        )
        self.db.add(escalation)
        await self.db.flush()

        # Update call status
        call_result = await self.db.execute(select(Call).where(Call.id == call_id))
        call = call_result.scalar_one_or_none()
        if call:
            call.status = CallStatus.ESCALATED
            call.ai_resolution = False

        # Transition active draft order to MANUAL_REVIEW if present
        if call_id:
            try:
                from app.models.order import Order, OrderStatus
                order_res = await self.db.execute(
                    select(Order).where(Order.call_id == call_id).order_by(Order.created_at.desc()).limit(1)
                )
                order = order_res.scalar_one_or_none()
                if order and order.status in (OrderStatus.DRAFT, OrderStatus.PENDING_CONFIRMATION):
                    order.status = OrderStatus.MANUAL_REVIEW
            except Exception:
                pass

        await self.audit.log(
            tenant_id=tenant_id,
            actor_type="ai",
            event="escalation.created",
            resource_type="escalation",
            resource_id=str(escalation.id),
            description=f"Call escalated: {reason} ({priority})",
        )

        # Broadcast live escalation ticket to KDS screen
        try:
            from app.core.pubsub import publish_kds_event
            esc_ticket_id = f"ESC-{str(escalation.id)[:4].upper()}"
            await publish_kds_event(
                restaurant_id=restaurant_id,
                event_type="staff_escalation",
                data={
                    "id": str(escalation.id),
                    "order_number": esc_ticket_id,
                    "customer_name": "Customer Assistance Call",
                    "customer_phone": "Phone Caller",
                    "reason": reason,
                    "description": description or f"Customer requested staff assistance: {reason}",
                    "priority": priority,
                    "status": "MANUAL_REVIEW",
                    "order_type": "escalation",
                    "is_escalated": True,
                    "call_id": str(call_id),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                },
            )
        except Exception as pub_err:
            import logging
            logging.getLogger(__name__).warning(f"Failed to publish KDS escalation event: {pub_err}")

        return escalation

    async def list_open_escalations(
        self, tenant_id: UUID, restaurant_id: UUID = None, page: int = 1, per_page: int = 20
    ) -> tuple[list[Escalation], int]:
        stmt = select(Escalation).where(
            Escalation.tenant_id == tenant_id,
            Escalation.status.in_(["open", "assigned"]),
        )
        count_stmt = select(func.count(Escalation.id)).where(
            Escalation.tenant_id == tenant_id,
            Escalation.status.in_(["open", "assigned"]),
        )
        if restaurant_id:
            stmt = stmt.where(Escalation.restaurant_id == restaurant_id)
            count_stmt = count_stmt.where(Escalation.restaurant_id == restaurant_id)

        total = (await self.db.execute(count_stmt)).scalar()
        stmt = stmt.order_by(Escalation.created_at.desc()).offset((page - 1) * per_page).limit(per_page)
        result = await self.db.execute(stmt)
        return result.scalars().all(), total

    async def resolve_escalation(
        self, escalation_id: UUID, tenant_id: UUID, resolution_notes: str, resolved_by: UUID = None
    ) -> Escalation:
        result = await self.db.execute(
            select(Escalation).where(Escalation.id == escalation_id, Escalation.tenant_id == tenant_id)
        )
        escalation = result.scalar_one_or_none()
        if not escalation:
            raise ValueError("Escalation not found")

        escalation.status = "resolved"
        escalation.resolution_notes = resolution_notes
        escalation.resolved_at = datetime.now(timezone.utc)
        if resolved_by:
            escalation.assigned_to = resolved_by
        await self.db.flush()
        return escalation
