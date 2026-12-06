"""AI Tool Definitions: Strict schema definitions for LLM function calling.

Exports:
- `RESTAURANT_TOOLS`: Full 15-tool registry preserved for compatibility.
- `ACTIVE_VOICE_TOOLS`: Compact 10-tool subset (< 2,000 chars) used in live voice calls
  to minimize prompt tokens and stay well within cloud TPM limits.
"""

# OpenAI-compatible function/tool definitions (Full Registry)
RESTAURANT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_restaurant_info",
            "description": "Get restaurant name, address, phone, cuisine, and policies.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_restaurant_hours",
            "description": "Get operating hours.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_menu",
            "description": "Get full restaurant menu with prices and modifiers.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_menu",
            "description": "Search menu items by name, keyword, or allergen.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Food name, ingredient, or allergen"},
                    "category": {"type": ["string", "null"], "description": "Optional category or null"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_availability",
            "description": "Check if specific items are available.",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_names": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["item_names"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_order_draft",
            "description": "Create an empty order draft (optional: add_order_item creates automatically).",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_name": {"type": ["string", "null"]},
                    "order_type": {"type": "string", "enum": ["pickup", "delivery", "dine_in"]},
                    "delivery_address": {
                        "type": ["string", "null"],
                        "description": "Customer delivery address if order_type is delivery",
                    },
                },
                "required": ["order_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_order_fulfillment",
            "description": "Set whether the order is pickup from the restaurant or delivery and write the delivery address.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_type": {
                        "type": "string",
                        "enum": ["pickup", "delivery"],
                        "description": "'pickup' or 'delivery'",
                    },
                    "delivery_address": {
                        "type": ["string", "null"],
                        "description": "Delivery address when order_type is 'delivery', or null for pickup",
                    },
                },
                "required": ["order_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_order_item",
            "description": "Add an item to the order and return updated totals. Call in parallel for multiple items.",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_name": {"type": "string", "description": "Menu item name"},
                    "quantity": {"type": "integer", "minimum": 1, "maximum": 99},
                    "size": {"type": ["string", "null"], "description": "Size variant or null"},
                    "modifiers": {
                        "type": ["array", "null"],
                        "items": {"type": "string"},
                        "description": "Add-ons or removals as strings, or null",
                    },
                    "special_instructions": {"type": ["string", "null"]},
                },
                "required": ["item_name", "quantity"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remove_order_item",
            "description": "Remove an item by 1-based position or item name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_number": {"type": "integer", "minimum": 1},
                    "item_name": {"type": ["string", "null"], "description": "Optional item name in current cart"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "modify_order_item",
            "description": "Modify an item's quantity, size, modifiers, or instructions by 1-based position or item name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_number": {"type": "integer", "minimum": 1},
                    "item_name": {"type": ["string", "null"], "description": "Optional item name in current cart"},
                    "quantity": {"type": ["integer", "null"], "minimum": 1},
                    "size": {"type": ["string", "null"]},
                    "modifiers": {
                        "type": ["array", "null"],
                        "items": {"type": "string"},
                        "description": "Updated add-ons or removals as strings, or null",
                    },
                    "special_instructions": {"type": ["string", "null"]},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_order_total",
            "description": "Re-check current order subtotal, tax, and total.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "confirm_and_submit_order",
            "description": "Confirm and submit order to the kitchen after customer approval and pickup/delivery details.",
            "parameters": {
                "type": "object",
                "properties": {
                    "payment_method": {"type": ["string", "null"], "description": "PAY_AT_PICKUP, CASH, or CARD_ON_DELIVERY"},
                    "order_type": {
                        "type": ["string", "null"],
                        "description": "'pickup' or 'delivery'",
                    },
                    "delivery_address": {
                        "type": ["string", "null"],
                        "description": "Detailed customer delivery address if order_type is 'delivery'",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_order_status",
            "description": "Check order status by 4-digit order number.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_number": {"type": "string"},
                },
                "required": ["order_number"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "request_order_cancellation",
            "description": "Request cancellation of an order.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_number": {"type": "string"},
                    "reason": {"type": ["string", "null"]},
                },
                "required": ["order_number"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "escalate_to_human",
            "description": "Register a staff escalation notification on the operator/KDS screen.",
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": ["string", "null"]},
                    "priority": {"type": "string", "enum": ["NORMAL", "HIGH", "URGENT"]},
                },
                "required": ["priority"],
            },
        },
    },
]

# Compact 7-tool subset sent to live LLM (< 2,000 chars JSON) — excludes redundant read tools
# since the full menu, branch address, phone, and running totals are already in prompt/tool outputs.
ACTIVE_VOICE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_menu",
            "description": "RAG semantic search on menu items, prices, allergens, and item notes.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "category": {"type": "string"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_order_item",
            "description": "Add item to order.",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_name": {"type": "string"},
                    "quantity": {"type": "integer"},
                    "size": {"type": "string"},
                    "modifiers": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Extras, removals, or notes e.g. زيادة جبنة, بدون بصل",
                    },
                    "special_instructions": {"type": "string"},
                },
                "required": ["item_name", "quantity"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remove_order_item",
            "description": "Remove item by 1-based item_number or item_name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_number": {"type": "integer"},
                    "item_name": {"type": "string"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "modify_order_item",
            "description": "Edit item quantity, size, modifiers, or instructions by item_number or item_name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_number": {"type": "integer"},
                    "item_name": {"type": "string"},
                    "quantity": {"type": "integer"},
                    "size": {"type": "string"},
                    "modifiers": {"type": "array", "items": {"type": "string"}},
                    "special_instructions": {"type": "string"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_order_fulfillment",
            "description": "Set pickup/delivery.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_type": {"type": "string", "enum": ["pickup", "delivery"]},
                    "delivery_address": {"type": "string"},
                },
                "required": ["order_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "confirm_and_submit_order",
            "description": "Confirm order.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_type": {"type": "string", "enum": ["pickup", "delivery"]},
                    "delivery_address": {"type": "string"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "request_order_cancellation",
            "description": "Cancel order.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_number": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["order_number"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "escalate_to_human",
            "description": "Alert staff.",
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string"},
                    "priority": {"type": "string", "enum": ["NORMAL", "HIGH", "URGENT"]},
                },
                "required": ["priority"],
            },
        },
    },
]
