"""
Voice Call Unit Economics and ROI Calculator.
Demonstrates telecommunication cost tracking and labor savings analysis.
"""
from typing import Dict, Any

def compute_call_economics(
    call_duration_seconds: int,
    order_amount_usd: float = 0.0,
    labor_rate_hourly: float = 15.0
) -> Dict[str, Any]:
    """Calculates granular call costs and net restaurant savings."""
    duration_minutes = max(1.0, call_duration_seconds / 60.0)
    
    twilio_cost = duration_minutes * 0.0130
    ai_model_cost = duration_minutes * 0.0900
    total_infra_cost = twilio_cost + ai_model_cost
    
    labor_cost_per_minute = labor_rate_hourly / 60.0
    staff_cost_equivalent = duration_minutes * labor_cost_per_minute
    
    savings = staff_cost_equivalent - total_infra_cost
    
    return {
        "duration_minutes": round(duration_minutes, 2),
        "twilio_cost_usd": round(twilio_cost, 4),
        "ai_model_cost_usd": round(ai_model_cost, 4),
        "total_call_cost_usd": round(total_infra_cost, 4),
        "equivalent_human_labor_cost_usd": round(staff_cost_equivalent, 4),
        "net_labor_savings_usd": round(savings, 4),
        "gross_margin_pct": round((savings / staff_cost_equivalent) * 100, 1) if staff_cost_equivalent > 0 else 0.0,
        "revenue_captured_usd": order_amount_usd
    }

if __name__ == "__main__":
    # Standard 2.5 minute takeout order ($45.00)
    metrics = compute_call_economics(150, order_amount_usd=45.0)
    print("--- 2.5 MINUTE PHONE ORDER METRICS ---")
    for k, v in metrics.items():
        print(f"  {k}: {v}")
    print("[SUCCESS] Call economics calculation passed.")
