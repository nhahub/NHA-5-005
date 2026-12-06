"""
Multi-Tenant Isolation Audit Script.
Validates that simulated user requests cannot bleed data across restaurant tenants.
"""
from typing import Dict, Any

class TenantContext:
    def __init__(self, user_id: str, role: str, tenant_ids: list):
        self.user_id = user_id
        self.role = role
        self.tenant_ids = tenant_ids

def assert_tenant_access(ctx: TenantContext, target_restaurant_id: str) -> bool:
    """Verifies that the user context has explicit rights to access target_restaurant_id."""
    if ctx.role == "superadmin":
        return True
    return target_restaurant_id in self_or_list(ctx.tenant_ids)

def self_or_list(val) -> list:
    return val if isinstance(val, list) else [val]

if __name__ == "__main__":
    owner_tokyo = TenantContext("usr_1", "store_owner", ["rest_tokyo_123"])
    owner_napoli = TenantContext("usr_2", "store_owner", ["rest_napoli_456"])
    superadmin = TenantContext("usr_admin", "superadmin", [])

    # Test 1: Tokyo owner accesses Tokyo
    assert assert_tenant_access(owner_tokyo, "rest_tokyo_123") == True
    # Test 2: Tokyo owner tries to access Napoli (Must fail)
    assert assert_tenant_access(owner_tokyo, "rest_napoli_456") == False
    # Test 3: Napoli owner tries to access Tokyo (Must fail)
    assert assert_tenant_access(owner_napoli, "rest_tokyo_123") == False
    # Test 4: Superadmin accesses both
    assert assert_tenant_access(superadmin, "rest_tokyo_123") == True
    assert assert_tenant_access(superadmin, "rest_napoli_456") == True

    print("[SUCCESS] Multi-tenant isolation verification tests passed with 0 leaks.")
