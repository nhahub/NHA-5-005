"""Orders API: order lifecycle, items, status, and cancellation endpoints."""
import asyncio
import json
import logging
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db, AsyncSessionLocal
from app.core.pubsub import subscribe_kds_events, serialize_order_for_kds
from app.core.security import get_current_user, decode_token, require_role, enforce_restaurant_scope
from app.models.restaurant import Restaurant
from app.models.tenant import User, UserRole

from app.services.order_engine import OrderEngine
from app.services.cancellation_engine import CancellationEngine
from app.schemas.order import (
    CreateOrderRequest, AddOrderItemRequest,
    ConfirmOrderRequest, CancelOrderRequest,
    OrderResponse, OrderListResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/orders", tags=["Orders"])

_ORDER_STAFF_ROLES = (
    UserRole.PLATFORM_ADMIN,
    UserRole.RESTAURANT_OWNER,
    UserRole.RESTAURANT_MANAGER,
    UserRole.RESTAURANT_STAFF,
)


@router.get("", response_model=OrderListResponse)
async def list_orders(
    restaurant_id: UUID = None,
    location_id: UUID = None,
    status: str = None,
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    engine = OrderEngine(db)
    orders, total = await engine.list_orders(
        current_user.tenant_id, restaurant_id, location_id, status, page, per_page
    )
    return OrderListResponse(
        orders=[OrderResponse.model_validate(o) for o in orders],
        total=total,
        page=page,
        per_page=per_page,
    )


@router.get("/kds/snapshot")
async def get_kds_snapshot(
    restaurant_id: UUID = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve open active orders snapshot for KDS (Feature 11)."""
    if current_user.restaurant_id and str(current_user.restaurant_id) != str(restaurant_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Token is not scoped to this restaurant.",
        )
    engine = OrderEngine(db)
    open_orders = await engine.list_open_kds_orders(restaurant_id)
    return {
        "type": "snapshot",
        "restaurant_id": str(restaurant_id),
        "orders": [serialize_order_for_kds(o) for o in open_orders],
    }


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    engine = OrderEngine(db)
    try:
        order = await engine.get_order(order_id, current_user.tenant_id)
        return OrderResponse.model_validate(order)
    except ValueError:
        raise HTTPException(status_code=404, detail="Order not found")


@router.post("", response_model=OrderResponse)
async def create_order(
    data: CreateOrderRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_ORDER_STAFF_ROLES)),
):
    enforce_restaurant_scope(current_user, data.restaurant_id)
    engine = OrderEngine(db)
    order = await engine.create_draft(
        tenant_id=current_user.tenant_id,
        restaurant_id=UUID(data.restaurant_id),
        location_id=UUID(data.location_id),
        customer_name=data.customer_name,
        customer_phone=data.customer_phone,
        delivery_address=data.delivery_address,
        order_type=data.order_type,
        payment_method=data.payment_method,
    )
    return OrderResponse.model_validate(order)


@router.post("/{order_id}/items")
async def add_item(
    order_id: UUID,
    data: AddOrderItemRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_ORDER_STAFF_ROLES)),
):
    engine = OrderEngine(db)
    try:
        if getattr(current_user, "restaurant_id", None):
            existing = await engine.get_order(order_id, current_user.tenant_id)
            enforce_restaurant_scope(current_user, existing.restaurant_id)
        item = await engine.add_item(
            order_id=order_id,
            tenant_id=current_user.tenant_id,
            menu_item_id=UUID(data.menu_item_id),
            quantity=data.quantity,
            size=data.size,
            modifiers=[m.model_dump() for m in data.modifiers],
            special_instructions=data.special_instructions,
        )
        return {"success": True, "item_id": str(item.id), "item_total": item.item_total}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{order_id}/items/{item_index}")
async def remove_item(
    order_id: UUID,
    item_index: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_ORDER_STAFF_ROLES)),
):
    engine = OrderEngine(db)
    try:
        if getattr(current_user, "restaurant_id", None):
            existing = await engine.get_order(order_id, current_user.tenant_id)
            enforce_restaurant_scope(current_user, existing.restaurant_id)
        await engine.remove_item(order_id, current_user.tenant_id, item_index)
        return {"success": True}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{order_id}/confirm", response_model=OrderResponse)
async def confirm_order(
    order_id: UUID,
    data: ConfirmOrderRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_ORDER_STAFF_ROLES)),
):
    engine = OrderEngine(db)
    try:
        if getattr(current_user, "restaurant_id", None):
            existing = await engine.get_order(order_id, current_user.tenant_id)
            enforce_restaurant_scope(current_user, existing.restaurant_id)
        order = await engine.confirm_order(
            order_id,
            current_user.tenant_id,
            data.payment_method,
            order_type=data.order_type,
            delivery_address=data.delivery_address,
        )
        return OrderResponse.model_validate(order)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{order_id}/cancel")
async def cancel_order(
    order_id: UUID,
    data: CancelOrderRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_ORDER_STAFF_ROLES)),
):
    if getattr(current_user, "restaurant_id", None):
        engine = OrderEngine(db)
        try:
            existing = await engine.get_order(order_id, current_user.tenant_id)
            enforce_restaurant_scope(current_user, existing.restaurant_id)
        except ValueError:
            pass
    cancel_engine = CancellationEngine(db)
    result = await cancel_engine.execute_cancellation(order_id, current_user.tenant_id, data.reason)
    return result


@router.patch("/{order_id}/status")
async def update_order_status(
    order_id: UUID,
    status: str = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    settings = get_settings()
    user_role_val = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    is_demo_user = user_role_val in ("DEMO_USER", "demo_user", "demo_guest", "DEMO_GUEST")
    is_staff = (
        current_user.role in _ORDER_STAFF_ROLES
        or user_role_val in {r.value for r in _ORDER_STAFF_ROLES}
        or user_role_val.lower() in (
            "super_admin",
            "platform_admin",
            "restaurant_owner",
            "owner",
            "restaurant_manager",
            "manager",
            "restaurant_staff",
            "staff",
        )
    )

    if is_demo_user:
        if (
            not settings.ALLOW_DEMO_AUTH
            or status not in ("PREPARING", "READY", "COMPLETED")
            or not getattr(current_user, "restaurant_id", None)
        ):
            raise HTTPException(status_code=403, detail=f"Role '{user_role_val}' not authorized")
    elif not is_staff:
        raise HTTPException(status_code=403, detail=f"Role '{user_role_val}' not authorized")

    engine = OrderEngine(db)
    try:
        existing = await engine.get_order(order_id, current_user.tenant_id)
        if is_demo_user:
            if str(current_user.restaurant_id).lower() != str(existing.restaurant_id).lower():
                raise HTTPException(
                    status_code=403,
                    detail="Access denied: Demo session is not authorized for this restaurant.",
                )
        elif getattr(current_user, "restaurant_id", None):
            enforce_restaurant_scope(current_user, existing.restaurant_id)
        order = await engine.update_status(order_id, current_user.tenant_id, status)
        return {"success": True, "status": order.status.value}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{order_id}/send-payment-link")
async def send_payment_link(
    order_id: UUID,
    phone: str = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(*_ORDER_STAFF_ROLES)),
):
    """Disabled fake Stripe SMS payment link endpoint in simulated demo mode (Feature 13)."""
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Stripe payment links are disabled in simulated demo mode. Payment method is strictly pay at pickup (simulated - no payment taken).",
    )


async def _handle_kds_ws(websocket: WebSocket, restaurant_id: str):
    await websocket.accept()

    # Initial open orders snapshot upon connect (Feature 11)
    orders_snapshot = []
    try:
        async with AsyncSessionLocal() as db:
            engine = OrderEngine(db)
            open_orders = await engine.list_open_kds_orders(UUID(str(restaurant_id)))
            orders_snapshot = [serialize_order_for_kds(o) for o in open_orders]
    except Exception as exc:
        logger.error(f"Failed to query initial KDS open orders: {exc}")

    await websocket.send_json({
        "type": "connected",
        "event": "snapshot",
        "restaurant_id": str(restaurant_id),
        "channel": f"kds:{restaurant_id}",
        "orders": orders_snapshot,
    })

    async def forward_events():
        async for event in subscribe_kds_events(restaurant_id):
            await websocket.send_json(event)

    async def listen_client():
        while True:
            try:
                data = await websocket.receive_json()
            except WebSocketDisconnect:
                raise
            except (json.JSONDecodeError, KeyError, ValueError, Exception) as e:
                try:
                    await websocket.send_json({"type": "error", "message": "Invalid message format"})
                except Exception:
                    pass
                continue

            if isinstance(data, dict):
                msg_type = data.get("type")
                if msg_type == "ping":
                    await websocket.send_json({"type": "pong"})
                elif msg_type in ("reload", "sync"):
                    try:
                        async with AsyncSessionLocal() as db:
                            engine = OrderEngine(db)
                            open_orders = await engine.list_open_kds_orders(UUID(str(restaurant_id)))
                            await websocket.send_json({
                                "type": "snapshot",
                                "restaurant_id": str(restaurant_id),
                                "orders": [serialize_order_for_kds(o) for o in open_orders],
                            })
                    except Exception as exc:
                        logger.error(f"Failed to send KDS snapshot on reload: {exc}")

    forward_task = asyncio.create_task(forward_events())
    listen_task = asyncio.create_task(listen_client())

    try:
        _, pending = await asyncio.wait(
            [forward_task, listen_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
    except (WebSocketDisconnect, Exception) as exc:
        logger.debug(f"KDS WebSocket ended: {exc}")
    finally:
        for t in [forward_task, listen_task]:
            if not t.done():
                t.cancel()
        try:
            await websocket.close()
        except Exception:
            pass


async def _validate_kds_ws_auth(websocket: WebSocket, restaurant_id: str, token: Optional[str]) -> bool:
    """Validate demo session or authenticated user JWT against restaurant_id.
    If missing, invalid, or forged, accept WS, send error JSON, close with code 1008, return False.
    If valid, return True without accepting WS."""
    auth_failed = False
    if not token or token == "demo-token":
        auth_failed = True
    else:
        try:
            payload = decode_token(token)
            token_rest_id = payload.get("restaurant_id")
            sub = payload.get("sub")
            token_tenant_id = payload.get("tenant_id")
            is_demo_token = (
                sub == "demo-session"
                or payload.get("role") in ("DEMO_USER", "demo_guest", "DEMO_GUEST")
                or payload.get("is_demo") is True
                or payload.get("type") == "demo_session"
            )
            if token_rest_id:
                if str(token_rest_id).lower() != str(restaurant_id).lower():
                    auth_failed = True
            elif not is_demo_token and sub and token_tenant_id:
                rest_uuid = UUID(str(restaurant_id))
                async with AsyncSessionLocal() as db:
                    res = await db.execute(select(Restaurant).where(Restaurant.id == rest_uuid))
                    rest = res.scalar_one_or_none()
                if rest is None or str(rest.tenant_id).lower() != str(token_tenant_id).lower():
                    auth_failed = True
            else:
                auth_failed = True
        except Exception:
            auth_failed = True

    if auth_failed:
        await websocket.accept()
        await websocket.send_json({
            "type": "error",
            "message": "Authentication failed: invalid or forged demo session token",
        })
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return False

    return True


@router.websocket("/kds/ws")
async def kds_websocket_standard(
    websocket: WebSocket,
    restaurant_id: str = Query(...),
    token: str = Query(default=None),
):
    """Real-time Kitchen Display System (KDS) WebSocket endpoint mounted at /api/v1/orders/kds/ws."""
    if not await _validate_kds_ws_auth(websocket, restaurant_id, token):
        return
    await _handle_kds_ws(websocket, restaurant_id)


@router.websocket("/orders/kds/ws")
async def kds_websocket_alias(
    websocket: WebSocket,
    restaurant_id: str = Query(...),
    token: str = Query(default=None),
):
    """Alias for KDS WebSocket matching /orders/kds/ws path."""
    if not await _validate_kds_ws_auth(websocket, restaurant_id, token):
        return
    await _handle_kds_ws(websocket, restaurant_id)


