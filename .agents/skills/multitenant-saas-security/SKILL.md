---
name: multitenant-saas-security
description: >-
  Multi-tenant architecture, tenant isolation, role-based access control (RBAC), and authentication
  for restaurant SaaS. Covers Row-Level Security (RLS), JWT tokens with restaurant_id claims,
  Superadmin vs. Store Owner vs. Kitchen Staff roles, and isolated API key encryption for third-party
  POS/Twilio webhooks.
---

# Multi-Tenant SaaS Security & Isolation Skill

This skill enforces strict tenant isolation, multi-brand restaurant data partitioning, and cryptographic security across VoiceDine.

## 1. Multi-Tenant Role Hierarchy

```
[Platform Superadmin]
       │ (Manages all restaurant brands, billing tiers, global telemetry)
       ▼
[Brand / Franchise Owner]
       │ (Manages menus, brand voice guidelines, Stripe accounts, view all locations)
       ▼
[Store Manager]
       │ (Manages 1 specific location, 86s sold-out items, staff shift schedule)
       ▼
[Kitchen Staff / Expo]
       └── (Access only to KDS bump screens and thermal printers for their location)
```

## 2. Strict Tenant Scoping in FastAPI

Every protected endpoint MUST extract and validate the caller's tenant identity via dependency injection:

```python
from fastapi import Depends, HTTPException, Header
from app.core.security import verify_jwt_token

async def get_current_tenant_scope(
    authorization: str = Header(...),
    x_restaurant_id: str = Header(...)
) -> dict:
    claims = verify_jwt_token(authorization)
    # Ensure user has access to the requested restaurant_id
    if claims.get("role") != "superadmin":
        if x_restaurant_id not in claims.get("allowed_restaurants", []):
            raise HTTPException(status_code=403, detail="Cross-tenant access forbidden.")
    return {"user_id": claims["sub"], "restaurant_id": x_restaurant_id, "role": claims["role"]}
```

## 3. Database Query Isolation Rule

- **RULE 1**: Every `select`, `update`, or `delete` query MUST include `.filter(Restaurant.id == active_restaurant_id)` or child relationship equivalent (`Order.restaurant_id == active_restaurant_id`).
- **RULE 2**: Never execute raw SQL without passing `restaurant_id` as a bound parameter.
- **RULE 3**: Vendor API tokens (Twilio Account SID, Toast Client Secrets, Stripe API keys) stored per restaurant must be encrypted at rest with AES-256 / Fernet using an encryption key in `backend/.env`.
