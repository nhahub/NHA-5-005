"""IPOSConnector: Abstract base class defining the canonical POS interface.
All POS integrations must implement this interface. The core application
never contains vendor-specific logic."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class ConnectionStatus:
    connected: bool
    provider: str
    message: str


@dataclass
class POSOrderResponse:
    success: bool
    external_order_id: Optional[str]
    message: str
    raw_response: Optional[dict] = None


@dataclass
class POSOrderStatus:
    external_order_id: str
    status: str  # Maps to internal OrderStatus
    message: Optional[str] = None


@dataclass
class CanonicalOrderItem:
    name: str
    quantity: int
    unit_price: float
    size: Optional[str] = None
    modifiers: list[dict] = None
    special_instructions: Optional[str] = None


@dataclass
class CanonicalOrder:
    order_id: str
    order_number: str
    items: list[CanonicalOrderItem]
    subtotal: float
    tax: float
    total: float
    order_type: str
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    delivery_address: Optional[str] = None
    special_instructions: Optional[str] = None


class IPOSConnector(ABC):
    """Canonical POS interface. Implementations must map external APIs to this contract."""

    @abstractmethod
    async def test_connection(self) -> ConnectionStatus:
        """Verify the POS connection is alive."""
        ...

    @abstractmethod
    async def sync_menu(self) -> dict:
        """Pull the full menu from the POS system and return as canonical format."""
        ...

    @abstractmethod
    async def get_item_availability(self, item_ids: list[str]) -> dict[str, bool]:
        """Check availability for a list of items by external ID."""
        ...

    @abstractmethod
    async def create_order(self, order: CanonicalOrder) -> POSOrderResponse:
        """Submit an order to the POS system."""
        ...

    @abstractmethod
    async def get_order_status(self, external_order_id: str) -> POSOrderStatus:
        """Retrieve the current status of an order from the POS."""
        ...

    @abstractmethod
    async def cancel_order(self, external_order_id: str, reason: str) -> bool:
        """Request cancellation of an order in the POS."""
        ...
