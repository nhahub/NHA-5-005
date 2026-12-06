"""Analytics API: KPIs, charts, and operational metrics for the dashboard."""
import json
import logging
from uuid import UUID
from typing import Optional
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.core.database import get_db
from app.core.security import get_current_user
from app.core.redis import get_redis
from app.models.tenant import User
from app.models.call import Call
from app.models.order import Order, OrderStatus
from app.models.call import Escalation

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/analytics", tags=["Analytics"])

DASHBOARD_CACHE_TTL_SECONDS = 15


@router.get("/dashboard")
async def get_dashboard_kpis(
    restaurant_id: Optional[UUID] = None,
    days: int = Query(default=7, ge=1, le=90),
    bypass_cache: bool = Query(default=False, description="Bypass Redis cache and query DB directly"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get high-level KPIs for the dashboard with 15s Redis caching."""
    cache_key = f"cache:analytics:dashboard:{current_user.tenant_id}:{restaurant_id or 'all'}:{days}"
    should_bypass = bool(bypass_cache) if isinstance(bypass_cache, bool) else False

    # 1. Attempt cache lookup if not bypassing
    if not should_bypass:
        try:
            r = await get_redis()
            cached_data = await r.get(cache_key)
            if cached_data:
                return json.loads(cached_data)
        except Exception as exc:
            logger.warning(
                "Redis read error for %s: %s (falling back to direct DB query)",
                cache_key,
                exc,
            )

    # 2. Cache miss, bypass, or Redis failure: query database
    since = datetime.now(timezone.utc) - timedelta(days=days)
    tenant_id = current_user.tenant_id

    # Calls
    calls_stmt = select(func.count(Call.id)).where(
        Call.tenant_id == tenant_id,
        Call.created_at >= since,
    )
    if restaurant_id:
        calls_stmt = calls_stmt.where(Call.restaurant_id == restaurant_id)

    total_calls = (await db.execute(calls_stmt)).scalar() or 0

    # AI Resolution Rate
    resolved_stmt = select(func.count(Call.id)).where(
        Call.tenant_id == tenant_id,
        Call.created_at >= since,
        Call.ai_resolution == True,
    )
    if restaurant_id:
        resolved_stmt = resolved_stmt.where(Call.restaurant_id == restaurant_id)
    resolved_calls = (await db.execute(resolved_stmt)).scalar() or 0
    resolution_rate = (resolved_calls / total_calls * 100) if total_calls > 0 else 0

    # Orders
    orders_stmt = select(func.count(Order.id)).where(
        Order.tenant_id == tenant_id,
        Order.created_at >= since,
        Order.status.notin_([OrderStatus.DRAFT, OrderStatus.CANCELLED]),
    )
    if restaurant_id:
        orders_stmt = orders_stmt.where(Order.restaurant_id == restaurant_id)
    total_orders = (await db.execute(orders_stmt)).scalar() or 0

    # Revenue
    revenue_stmt = select(func.coalesce(func.sum(Order.total), 0)).where(
        Order.tenant_id == tenant_id,
        Order.created_at >= since,
        Order.status.in_([OrderStatus.CONFIRMED, OrderStatus.ACCEPTED, OrderStatus.PREPARING,
                         OrderStatus.READY, OrderStatus.COMPLETED]),
    )
    if restaurant_id:
        revenue_stmt = revenue_stmt.where(Order.restaurant_id == restaurant_id)
    total_revenue = float((await db.execute(revenue_stmt)).scalar() or 0)

    # Average order value
    avg_order = total_revenue / total_orders if total_orders > 0 else 0

    # Escalations
    esc_stmt = select(func.count(Escalation.id)).where(
        Escalation.tenant_id == tenant_id,
        Escalation.created_at >= since,
    )
    if restaurant_id:
        esc_stmt = esc_stmt.where(Escalation.restaurant_id == restaurant_id)
    total_escalations = (await db.execute(esc_stmt)).scalar() or 0
    escalation_rate = (total_escalations / total_calls * 100) if total_calls > 0 else 0

    # Telephony & Voice Unit Economics computed from actual Call.duration_seconds records
    duration_stmt = select(
        func.coalesce(func.sum(Call.duration_seconds), 0),
        func.coalesce(func.avg(Call.duration_seconds), 0),
    ).where(
        Call.tenant_id == tenant_id,
        Call.created_at >= since,
        Call.duration_seconds.isnot(None),
    )
    if restaurant_id:
        duration_stmt = duration_stmt.where(Call.restaurant_id == restaurant_id)
    dur_row = (await db.execute(duration_stmt)).one()
    total_duration_seconds = float(dur_row[0] or 0.0)
    avg_duration_seconds = float(dur_row[1] or 0.0)

    avg_call_minutes = round(avg_duration_seconds / 60.0, 2) if avg_duration_seconds > 0 else 0.0
    total_minutes = round(total_duration_seconds / 60.0, 1)
    twilio_cost = round(total_minutes * 0.0130, 2)
    ai_voice_cost = round(total_minutes * 0.0900, 2)
    total_telephony_cost = round(twilio_cost + ai_voice_cost, 2)

    # Front-desk labor equivalent ($15/hr = $0.25/min)
    labor_hours_saved = round(total_minutes / 60.0, 1)
    labor_dollars_saved = round(labor_hours_saved * 15.0, 2)
    net_savings = round(max(0.0, labor_dollars_saved - total_telephony_cost), 2)
    roi_multiple = (
        round((labor_dollars_saved + total_revenue) / max(1.0, total_telephony_cost), 1)
        if total_telephony_cost > 0
        else 0.0
    )

    data = {
        "period_days": days,
        "total_calls": total_calls,
        "ai_resolution_rate": round(resolution_rate, 1),
        "total_orders": total_orders,
        "total_revenue": round(total_revenue, 2),
        "avg_order_value": round(avg_order, 2),
        "total_escalations": total_escalations,
        "escalation_rate": round(escalation_rate, 1),
        # Unit economics & Labor ROI
        "avg_call_minutes": avg_call_minutes,
        "total_call_minutes": total_minutes,
        "twilio_cost_usd": twilio_cost,
        "ai_voice_cost_usd": ai_voice_cost,
        "total_telephony_cost_usd": total_telephony_cost,
        "labor_hours_saved": labor_hours_saved,
        "labor_dollars_saved_usd": labor_dollars_saved,
        "net_labor_savings_usd": net_savings,
        "roi_multiple": roi_multiple,
    }

    # 3. Cache response in Redis with defensive error suppression
    try:
        r = await get_redis()
        await r.setex(cache_key, DASHBOARD_CACHE_TTL_SECONDS, json.dumps(data))
    except Exception as exc:
        logger.warning(
            "Redis write error for %s: %s (response returned to caller without caching)",
            cache_key,
            exc,
        )

    return data



@router.get("/orders-by-status")
async def get_orders_by_status(
    restaurant_id: UUID = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get order count grouped by status."""
    stmt = select(Order.status, func.count(Order.id)).where(
        Order.tenant_id == current_user.tenant_id
    ).group_by(Order.status)

    if restaurant_id:
        stmt = stmt.where(Order.restaurant_id == restaurant_id)

    result = await db.execute(stmt)
    rows = result.all()
    return {row[0].value: row[1] for row in rows}
