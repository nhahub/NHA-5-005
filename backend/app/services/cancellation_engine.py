"""Cancellation Engine: policy evaluation and store credit management."""
from uuid import UUID
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.order import Order, OrderStatus
from app.models.restaurant import AIConfig
from app.services.audit_service import AuditService
from app.services.order_engine import OrderEngine


class CancellationEngine:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.audit = AuditService(db)
        self.order_engine = OrderEngine(db)

    async def evaluate_cancellation(self, order_id: UUID, tenant_id: UUID, reason: str) -> dict:
        """
        Evaluate whether an order can be cancelled based on restaurant policies.
        Returns: {"allowed": bool, "method": "instant"|"with_credit"|"manual_review", "reason": str}
        """
        result = await self.db.execute(
            select(Order).where(Order.id == order_id, Order.tenant_id == tenant_id)
        )
        order = result.scalar_one_or_none()
        if not order:
            return {"allowed": False, "method": None, "reason": "Order not found"}

        # Already in terminal state
        if order.status in (OrderStatus.CANCELLED, OrderStatus.CANCELLED_WITH_CREDIT, OrderStatus.COMPLETED):
            return {"allowed": False, "method": None, "reason": f"Order is already {order.status.value}"}

        # Get AI config for cancellation policy
        config_result = await self.db.execute(
            select(AIConfig).where(AIConfig.restaurant_id == order.restaurant_id)
        )
        ai_config = config_result.scalar_one_or_none()
        window_minutes = ai_config.cancellation_window_minutes if ai_config else 15
        allow_if_preparing = ai_config.allow_cancellation_if_preparing if ai_config else False

        # Orders in DRAFT or PENDING_CONFIRMATION can always be cancelled instantly
        if order.status in (OrderStatus.DRAFT, OrderStatus.PENDING_CONFIRMATION):
            return {"allowed": True, "method": "instant", "reason": "Order not yet confirmed"}

        # CONFIRMED orders within window can be cancelled
        if order.status == OrderStatus.CONFIRMED:
            return {"allowed": True, "method": "instant", "reason": "Order confirmed but not yet sent to kitchen"}

        # SENT_TO_POS or ACCEPTED — check time window
        if order.status in (OrderStatus.SENT_TO_POS, OrderStatus.ACCEPTED):
            minutes_since_confirmed = 0
            if order.confirmed_at:
                confirmed_at = order.confirmed_at if order.confirmed_at.tzinfo else order.confirmed_at.replace(tzinfo=timezone.utc)
                delta = datetime.now(timezone.utc) - confirmed_at
                minutes_since_confirmed = delta.total_seconds() / 60

            if minutes_since_confirmed <= window_minutes:
                return {"allowed": True, "method": "with_credit", "reason": f"Within {window_minutes}-minute cancellation window"}
            else:
                return {"allowed": False, "method": "manual_review", "reason": "Cancellation window expired. Requires staff review."}

        # PREPARING — depends on restaurant policy
        if order.status == OrderStatus.PREPARING:
            if allow_if_preparing:
                return {"allowed": True, "method": "with_credit", "reason": "Restaurant allows cancellation during preparation"}
            else:
                return {"allowed": False, "method": "manual_review", "reason": "Order is being prepared. Requires staff review."}

        # READY — not cancellable
        if order.status == OrderStatus.READY:
            return {"allowed": False, "method": "manual_review", "reason": "Order is ready for pickup. Contact restaurant staff."}

        return {"allowed": False, "method": "manual_review", "reason": "Cancellation requires manual review"}

    async def execute_cancellation(self, order_id: UUID, tenant_id: UUID, reason: str) -> dict:
        """Execute the cancellation after policy evaluation using OrderEngine._transition."""
        evaluation = await self.evaluate_cancellation(order_id, tenant_id, reason)

        if not evaluation["allowed"]:
            return evaluation

        result = await self.db.execute(
            select(Order).where(Order.id == order_id, Order.tenant_id == tenant_id)
        )
        order = result.scalar_one_or_none()
        if not order:
            return {"allowed": False, "method": None, "reason": "Order not found"}

        if evaluation["method"] == "instant":
            target_status = OrderStatus.CANCELLED
        elif evaluation["method"] == "with_credit":
            target_status = OrderStatus.CANCELLED_WITH_CREDIT
        else:
            target_status = OrderStatus.MANUAL_REVIEW

        await self.order_engine._transition(order, target_status)
        order.cancellation_reason = reason
        if target_status in (OrderStatus.CANCELLED, OrderStatus.CANCELLED_WITH_CREDIT):
            order.cancelled_at = datetime.now(timezone.utc)
        await self.db.flush()


        await self.audit.log(
            tenant_id=tenant_id,
            actor_type="ai",
            event="order.cancellation_executed",
            resource_type="order",
            resource_id=str(order.id),
            description=f"Order {order.order_number} cancelled via {evaluation['method']}: {reason}",
            after_state={"status": order.status.value, "method": evaluation["method"]},
        )

        return {
            "allowed": True,
            "method": evaluation["method"],
            "reason": evaluation["reason"],
            "order_number": order.order_number,
            "new_status": order.status.value,
        }
