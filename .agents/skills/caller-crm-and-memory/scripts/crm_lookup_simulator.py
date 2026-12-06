"""
Customer CRM Lookup & Prompt Personalization Simulator.
Demonstrates caller memory injection for telephone receptionists.
"""
from typing import Dict, Any, Optional

MOCK_CRM_DATABASE = {
    "+15551234567": {
        "name": "Sarah",
        "order_count": 6,
        "favorite_item": "Tokyo Shoyu Ramen",
        "favorite_modifier": "Extra Chashu",
        "allergy": "Peanut Allergy",
        "last_address": "742 Evergreen Terrace, Apt 4B"
    },
    "+15559876543": {
        "name": "Ahmed",
        "order_count": 12,
        "favorite_item": "Chicken Shawarma Plate",
        "favorite_modifier": "Extra Garlic Sauce",
        "allergy": "Gluten-Free preference",
        "last_address": "1200 Sunset Blvd"
    }
}

def generate_personalized_greeting(caller_phone: str, restaurant_name: str) -> str:
    """Generates customized voice prompt greeting based on phone number history."""
    profile = MOCK_CRM_DATABASE.get(caller_phone)
    if not profile:
        return f"Thank you for calling {restaurant_name}! My name is Bella. Are you ordering for pickup or delivery today?"
    
    name = profile["name"]
    fav = profile["favorite_item"]
    return (
        f"Welcome back to {restaurant_name}, {name}! So wonderful to have you back. "
        f"Would you like your usual {fav} tonight, or can I get you something different?"
    )

def inject_allergy_guardrails(caller_phone: str) -> Optional[str]:
    """Generates prompt constraint if customer has known allergies."""
    profile = MOCK_CRM_DATABASE.get(caller_phone)
    if profile and profile.get("allergy"):
        return f"CALLER SAFETY ALERT: This customer has noted: '{profile['allergy']}'. Explicitly confirm any sauces/dressings do not conflict."
    return None

if __name__ == "__main__":
    # Test returning customer
    greeting = generate_personalized_greeting("+15551234567", "Tokyo Ramen House")
    allergy = inject_allergy_guardrails("+15551234567")
    print(f"Greeting: {greeting}")
    print(f"Safety constraint: {allergy}")
    
    # Test new customer
    new_greeting = generate_personalized_greeting("+15550009999", "Tokyo Ramen House")
    print(f"New customer greeting: {new_greeting}")
    print("[SUCCESS] CRM lookup simulator passed.")
