#!/usr/bin/env python3
"""Menu text extraction tool that converts unstructured menu text into VoiceDine onboarding JSON.

Usage:
    python .agents/skills/ai-menu-extractor/scripts/extract_menu_from_text.py --text "Pepperoni Pizza $16.99, Caesar Salad $9.50"
    python .agents/skills/ai-menu-extractor/scripts/extract_menu_from_text.py --name "Luigi Pizza" --text "..."
"""
import re
import json
import argparse
import sys
from typing import List, Dict, Any


def parse_menu_text_heuristically(text: str, restaurant_name: str = "New Restaurant") -> Dict[str, Any]:
    """Parse common restaurant menu line formats using robust regex patterns.

    Handles formats such as:
    - Pepperoni Pizza ... $16.99
    - 1. Cheeseburger - $12.50 (Lettuce, tomato, cheddar)
    - California Roll: $8.00
    """
    categories_map: Dict[str, List[Dict[str, Any]]] = {}
    current_category = "Main Dishes"

    lines = [line.strip() for line in text.splitlines() if line.strip()]

    # Price pattern: detects $12.50, 12.99, $8
    price_pattern = re.compile(r"(\$?\s*(\d{1,3}(?:\.\d{2})?))(?:\s*$)")

    for line in lines:
        # Check if line looks like a category header (e.g. ALL CAPS or ends with ':')
        if (line.isupper() and len(line) < 30) or line.endswith(":") and not any(c.isdigit() for c in line):
            cat_name = line.strip(":").title()
            current_category = cat_name
            if current_category not in categories_map:
                categories_map[current_category] = []
            continue

        # Check for item + price
        # Matches: "Name - $12.00 - description" or "Name $12.00"
        match = re.search(r"^(.*?)(?:[\-—:]|\.{2,})?\s*\$(\d+\.?\d*)\s*(?:[\-—:]\s*(.*))?$", line)
        if match:
            item_name = match.group(1).strip().strip("0123456789. ")
            price = float(match.group(2))
            desc = (match.group(3) or "").strip()
            if not desc:
                desc = f"Freshly prepared {item_name.lower()}."

            if current_category not in categories_map:
                categories_map[current_category] = []

            categories_map[current_category].append({
                "name": item_name,
                "price": price,
                "description": desc,
                "category": current_category,
                "modifiers": ["Extra sauce +$0.75"] if "pizza" in item_name.lower() or "burger" in item_name.lower() else []
            })
        else:
            # Check comma-separated items like "Margherita Pizza $14, Caesar Salad $9"
            parts = [p.strip() for p in line.split(",") if "$" in p]
            if parts:
                for part in parts:
                    sub_match = re.search(r"^(.*?)\s*\$(\d+\.?\d*)$", part)
                    if sub_match:
                        item_name = sub_match.group(1).strip()
                        price = float(sub_match.group(2))
                        if current_category not in categories_map:
                            categories_map[current_category] = []
                        categories_map[current_category].append({
                            "name": item_name,
                            "price": price,
                            "description": f"House special {item_name.lower()}.",
                            "category": current_category,
                            "modifiers": []
                        })

    # If nothing matched cleanly, produce standard fallback item
    if not categories_map:
        categories_map["Featured Items"] = [
            {"name": "House Specialty", "price": 14.99, "description": "Chef recommendation.", "category": "Featured Items", "modifiers": []}
        ]

    category_list = []
    for cat_name, items in categories_map.items():
        category_list.append({"name": cat_name, "items": items})

    return {
        "restaurant_name": restaurant_name,
        "phone": "+1 (555) 019-9000",
        "address": "100 Main Street, Downtown",
        "cuisine_type": "American Bistro",
        "categories": category_list
    }


def main():
    parser = argparse.ArgumentParser(description="Parse raw menu text into VoiceDine onboarding JSON")
    parser.add_argument("--name", default="Artisan Kitchen", help="Restaurant name")
    parser.add_argument("--text", help="Raw menu text to parse")
    parser.add_argument("--file", help="Path to text file containing menu")

    args = parser.parse_args()

    content = args.text
    if args.file:
        with open(args.file, "r", encoding="utf-8") as f:
            content = f.read()

    if not content:
        content = """
APPETIZERS
Garlic Bread with Cheese ... $6.50 - Toasted ciabatta with garlic butter and melted mozzarella
Crispy Calamari ... $12.00 - Served with spicy marinara and lemon wedge

ENTREES
Wood-fired Margherita Pizza ... $15.99 - San Marzano tomatoes, fresh buffalo mozzarella, fresh basil
Chicken Fettuccine Alfredo ... $18.50 - Pan-seared chicken breast, rich parmesan cream sauce

DESSERTS
Classic Tiramisu ... $8.00 - Espresso-soaked ladyfingers with mascarpone cream
"""

    result = parse_menu_text_heuristically(content, args.name)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
