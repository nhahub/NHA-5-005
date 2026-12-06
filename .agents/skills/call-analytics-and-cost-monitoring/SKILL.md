---
name: call-analytics-and-cost-monitoring
description: >-
  Unit economics, cost monitoring, call analytics, and sentiment tracking for AI restaurant phone agents.
  Tracks Twilio SIP minutes, OpenAI Realtime tokens/audio minutes, Average Handle Time (AHT),
  order conversion rate, labor dollars saved, and sentiment escalation flags.
---

# Call Analytics & Cost Monitoring Skill

This skill calculates telephony unit economics, proves restaurant labor cost ROI, and tracks call conversation quality.

## 1. Unit Economics Formula

For every phone call:
- **Twilio Voice Cost**:
  $$\text{Minutes} \times \$0.0130/\text{min}$$
- **AI Voice Model Cost**:
  - Audio In: $\approx \$0.06/\text{min}$
  - Audio Out: $\approx \$0.12/\text{min}$
  - Total AI Voice: $\approx \$0.09/\text{min}$ blended
- **Total Operational Cost**: $\approx \$0.103/\text{minute of talk time}$
- **Average Restaurant Order Talk Time**: $2.2\text{ minutes} \implies \approx \$0.23/\text{call}$
- **Front-Desk Labor Cost**: $\$15/\text{hour} \div 60 = \$0.25/\text{minute}$ ($2.2\text{ mins} = \$0.55$)
- **Net Labor Savings**: $\approx 58\%$ direct labor cost savings + 100% missed call prevention!

## 2. Business KPI Metrics

```json
{
  "restaurant_id": "rest_tokyo_123",
  "period": "last_7_days",
  "metrics": {
    "total_inbound_calls": 412,
    "completed_orders": 318,
    "order_conversion_rate_pct": 77.2,
    "total_revenue_captured_usd": 12840.50,
    "average_order_value_usd": 40.38,
    "average_handle_time_seconds": 134,
    "total_telephony_and_ai_cost_usd": 94.60,
    "estimated_labor_hours_saved": 15.3,
    "estimated_labor_dollars_saved_usd": 229.50,
    "roi_multiple": 2.42
  }
}
```

## 3. Real-Time Sentiment & Frustration Detection
- Calls where user interrupts 3+ times or repeats phrases are flagged as `HIGH_EFFORT`.
- Sentiment classified into `POSITIVE`, `NEUTRAL`, or `FRUSTRATED`.
- Any call with `sentiment == FRUSTRATED` sends an immediate Slack/SMS alert to the store manager.
