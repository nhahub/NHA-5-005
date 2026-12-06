"""
Kitchen Display System (KDS) Event Simulator.
Demonstrates ticket splitting by station (Grill, Fryer, Sushi, Expo)
and timer alert calculations.
"""
from typing import List, Dict, Any
from datetime import datetime, timezone

def route_ticket_by_station(ticket: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    """Splits a canonical order ticket into individual station screens."""
    stations: Dict[str, List[Dict[str, Any]]] = {
        "grill": [],
        "fryer": [],
        "sushi": [],
        "bar": [],
        "expo": []
    }
    
    for item in ticket.get("items", []):
        cat = item.get("category", "").lower()
        station = "expo"
        if any(w in cat for w in ["grill", "burger", "steak", "bbq"]):
            station = "grill"
        elif any(w in cat for w in ["fry", "appetizer", "crispy"]):
            station = "fryer"
        elif any(w in cat for w in ["roll", "sashimi", "sushi", "raw"]):
            station = "sushi"
        elif any(w in cat for w in ["drink", "beverage", "cocktail", "beer"]):
            station = "bar"
            
        stations[station].append(item)
        stations["expo"].append(item) # Expo gets everything
        
    return stations

def calculate_ticket_urgency(elapsed_seconds: int) -> str:
    """Calculates color tier for KDS ticket header based on elapsed prep time."""
    if elapsed_seconds < 600: # < 10 mins
        return "GREEN"
    elif elapsed_seconds < 900: # 10-15 mins
        return "YELLOW"
    else: # > 15 mins
        return "RED_ALARM"

if __name__ == "__main__":
    sample_order = {
        "ticket_id": "TKT-101",
        "items": [
            {"name": "Ribeye Steak 12oz", "category": "Grill Specialties", "quantity": 1},
            {"name": "Crispy French Fries", "category": "Fried Appetizers", "quantity": 1},
            {"name": "Spicy Tuna Roll", "category": "Sushi Bar", "quantity": 2},
            {"name": "Iced Matcha Latte", "category": "Beverages", "quantity": 2},
        ]
    }
    routed = route_ticket_by_station(sample_order)
    print(f"Expo items count: {len(routed['expo'])}")
    print(f"Grill items: {[i['name'] for i in routed['grill']]}")
    print(f"Sushi items: {[i['name'] for i in routed['sushi']]}")
    print(f"Urgency at 5 min: {calculate_ticket_urgency(300)}")
    print(f"Urgency at 12 min: {calculate_ticket_urgency(720)}")
    print(f"Urgency at 18 min: {calculate_ticket_urgency(1080)}")
    print("[SUCCESS] KDS routing simulator passed.")
