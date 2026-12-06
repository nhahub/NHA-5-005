"""Local POS Emulator: High-fidelity sandbox connector for development and testing.
Simulates a real POS system with configurable latency, error injection, and
realistic order lifecycle progression."""
import asyncio
import random
import uuid
from app.integrations.base import (
    IPOSConnector, ConnectionStatus, POSOrderResponse,
    POSOrderStatus, CanonicalOrder
)


class LocalPOSConnector(IPOSConnector):
    """In-memory POS emulator with simulated kitchen workflow."""

    def __init__(self, config: dict = None):
        self.config = config or {}
        self.orders: dict[str, dict] = {}
        self.menu_data: dict = {}
        self.latency_ms = self.config.get("latency_ms", 10)
        self.failure_rate = self.config.get("failure_rate", 0.0)  # 0.0 to 1.0

    async def _simulate_latency(self):
        """Simulate network/processing latency."""
        if self.latency_ms > 0:
            delay = self.latency_ms / 1000.0
            await asyncio.sleep(delay)

    async def _should_fail(self) -> bool:
        """Simulate random failures for chaos testing."""
        return random.random() < self.failure_rate

    async def test_connection(self) -> ConnectionStatus:
        await self._simulate_latency()
        return ConnectionStatus(
            connected=True,
            provider="local_pos",
            message="Local POS Emulator connected successfully",
        )

    async def sync_menu(self) -> dict:
        await self._simulate_latency()
        # The local POS doesn't maintain its own menu — it defers to the app's database
        return {"synced": True, "provider": "local_pos", "message": "Menu synced from application database"}

    async def get_item_availability(self, item_ids: list[str]) -> dict[str, bool]:
        await self._simulate_latency()
        # All items available in local POS unless explicitly disabled
        return {item_id: True for item_id in item_ids}

    async def create_order(self, order: CanonicalOrder) -> POSOrderResponse:
        await self._simulate_latency()

        if await self._should_fail():
            return POSOrderResponse(
                success=False,
                external_order_id=None,
                message="[Simulated] POS system temporarily unavailable",
            )

        external_id = f"LPOS-{uuid.uuid4().hex[:8].upper()}"
        self.orders[external_id] = {
            "external_id": external_id,
            "internal_order_id": order.order_id,
            "order_number": order.order_number,
            "items": [
                {
                    "name": item.name,
                    "quantity": item.quantity,
                    "price": item.unit_price,
                    "size": item.size,
                    "modifiers": item.modifiers,
                }
                for item in order.items
            ],
            "total": order.total,
            "status": "ACCEPTED",
            "created_at": asyncio.get_event_loop().time(),
        }

        return POSOrderResponse(
            success=True,
            external_order_id=external_id,
            message=f"Order accepted by Local POS: {external_id}",
            raw_response=self.orders[external_id],
        )

    async def get_order_status(self, external_order_id: str) -> POSOrderStatus:
        await self._simulate_latency()
        order = self.orders.get(external_order_id)
        if not order:
            return POSOrderStatus(
                external_order_id=external_order_id,
                status="NOT_FOUND",
                message="Order not found in local POS",
            )
        return POSOrderStatus(
            external_order_id=external_order_id,
            status=order["status"],
            message=f"Order status: {order['status']}",
        )

    async def cancel_order(self, external_order_id: str, reason: str) -> bool:
        await self._simulate_latency()
        if external_order_id in self.orders:
            self.orders[external_order_id]["status"] = "CANCELLED"
            return True
        return False
