---
name: ai-menu-extractor
description: >-
  Procedures, prompts, and scripts for extracting structured restaurant menus from raw text,
  paper menu photos, PDF menus, or delivery platform listings. Use when a restaurant owner provides
  an unstructured menu, image, or website, and you need to automatically generate a complete
  RestaurantOnboardRequest payload to seed categories, items, prices, modifiers, and allergens.
---

# AI Menu Extractor Skill

This skill provides the extraction engine that turns unstructured restaurant menus (raw text, photographs of physical menus, PDFs, or online listings) into structured categories, items, prices, and modifiers ready for instant database onboarding.

## 1. Target Schema (`RestaurantOnboardRequest`)

The extractor converts text into the canonical format accepted by `POST /api/v1/restaurants/onboard`:

```json
{
  "restaurant_name": "Trattoria Romana",
  "phone": "+13125550199",
  "address": "456 Little Italy Way, Chicago, IL",
  "cuisine_type": "Italian",
  "categories": [
    {
      "name": "Appetizers",
      "items": [
        {
          "name": "Bruschetta al Pomodoro",
          "price": 9.50,
          "description": "Toasted sourdough, heirloom tomatoes, fresh basil, garlic, aged balsamic.",
          "category": "Appetizers",
          "modifiers": ["Add Fresh Mozzarella +$2.00", "Gluten-Free Bread +$1.50"]
        }
      ]
    }
  ]
}
```

## 2. LLM Extraction Prompt

When parsing OCR text or raw website copies, use the following system prompt:

```text
You are an expert restaurant menu digitization parser.
Given unstructured text or an image transcription of a restaurant menu, extract:
1. Restaurant Name & estimated cuisine type.
2. Categories (e.g. Starters, Entrees, Pastas, Desserts, Beverages).
3. Items under each category with:
   - name: Exact item title
   - price: Floating point numeric price (strip '$')
   - description: Brief ingredients and preparation details
   - modifiers: Optional customization choices (e.g. sizes, dressing, add-ons)
   - allergens: Mentioned allergens (gluten, nuts, dairy, shellfish)

Output strictly valid JSON matching the RestaurantOnboardRequest schema.
Do not hallucinate prices; if price is missing, use market average or 0.0.
```

## 3. Python Extraction Tool

Use the included script `extract_menu_from_text.py` to parse any text block:
```bash
python .agents/skills/ai-menu-extractor/scripts/extract_menu_from_text.py --file path/to/menu.txt
```

Or pipe text directly:
```bash
python .agents/skills/ai-menu-extractor/scripts/extract_menu_from_text.py --text "Margherita Pizza $14, Pepperoni Pizza $16, Tiramisu $8"
```
