---
name: restaurant-pos-integrations
description: >-
  Integration guide and reference implementations for restaurant Point of Sale (POS) systems
  including Toast POS, Square Orders API, Clover REST API, and ESC/POS network thermal receipt
  printers. Use when mapping canonical VoiceDine orders to POS payloads, syncing menus from POS,
  checking real-time item availability (86/sold-out), or firing tickets to kitchen printers.
---

# Restaurant POS Integrations Skill

This skill provides procedures, schemas, and verification scripts for connecting VoiceDine's AI voice ordering system to real Point of Sale (POS) platforms and kitchen display systems (KDS).

## 1. Canonical POS Interface (`IPOSConnector`)

In `backend/app/integrations/base.py`, all POS systems implement `IPOSConnector`:

```python
class IPOSConnector(ABC):
    @abstractmethod
    async def test_connection(self) -> ConnectionStatus: ...
    @abstractmethod
    async def sync_menu(self) -> dict: ...
    @abstractmethod
    async def get_item_availability(self, item_ids: list[str]) -> dict[str, bool]: ...
    @abstractmethod
    async def create_order(self, order: CanonicalOrder) -> POSOrderResponse: ...
    @abstractmethod
    async def get_order_status(self, external_order_id: str) -> POSOrderStatus: ...
    @abstractmethod
    async def cancel_order(self, external_order_id: str, reason: str) -> bool: ...
```

## 2. Toast POS v2 Integration

Toast POS connects via the **Toast Orders API v2** (`https://api.toasttab.com/orders/v2/ordersBulk`):

### Mapping Principles:
1. `diningOption`: Map VoiceDine `order_type="pickup"` to Toast's GUID for "Take Out".
2. `payments`: Phone orders are submitted as unpaid (`paidStatus="UNPAID"`) until the SMS payment link is completed.
3. `server`: Set to the automated service account (e.g. "VoiceDine AI").
4. See reference payload in [toast_order_payload.json](./examples/toast_order_payload.json).

## 3. Square POS Integration

Square connects via the **Square Orders & Payments API** (`https://connect.squareup.com/v2/orders`):

### Mapping Principles:
1. `location_id`: Required on every order creation.
2. `idempotency_key`: Use `str(order.id)` to guarantee duplicate phone requests do not double-bill or double-order.
3. `line_items`: Each `CanonicalOrderItem` maps to a line item with `catalog_object_id` (if synced) or ad-hoc `name` and `base_price_money`.
4. See reference payload in [square_order_payload.json](./examples/square_order_payload.json).

## 4. Kitchen Thermal Receipt Printer (ESC/POS)

For independent restaurants without an integrated POS, VoiceDine supports direct network thermal printing (Epson / Star Micronics):
- Protocol: Raw TCP/IP over port 9100.
- Command set: ESC/POS (Paper cut `\x1d\x56\x00`, bold text, double-width header).
- Format:
  - Header: Restaurant Name, Date, Call ID, Customer Phone
  - Line Items with quantities and modifiers
  - Subtotal, Tax, and Grand Total
  - Order Type: "PHONE PICKUP" (Double Width/Height)

## 5. Testing & Verification

Run the POS simulation script to verify mapping from a canonical AI order into vendor-ready payloads:
```bash
python .agents/skills/restaurant-pos-integrations/scripts/simulate_pos_push.py
```
