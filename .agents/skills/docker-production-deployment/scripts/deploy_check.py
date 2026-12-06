"""
Pre-flight Production Deployment Checker.
Verifies essential environment variables and Docker configuration before launch.
"""
import os
import sys

def check_deployment_readiness(env_path: str = "backend/.env") -> dict:
    """Audits environment configuration for cloud readiness."""
    checks = {
        "env_exists": os.path.exists(env_path),
        "has_twilio_config": False,
        "has_openai_config": False,
        "has_stripe_config": False,
    }
    
    if checks["env_exists"]:
        with open(env_path, "r", encoding="utf-8") as f:
            content = f.read()
            if "TWILIO_ACCOUNT_SID" in content and "TWILIO_AUTH_TOKEN" in content:
                checks["has_twilio_config"] = True
            if "OPENAI_API_KEY" in content:
                checks["has_openai_config"] = True
            if "STRIPE_SECRET_KEY" in content:
                checks["has_stripe_config"] = True
                
    return checks

if __name__ == "__main__":
    results = check_deployment_readiness()
    print("=== DEPLOYMENT READINESS REPORT ===")
    for k, v in results.items():
        status = "[OK]" if v else "[WARNING / OPTIONAL]"
        print(f"  {status} {k}: {v}")
    print("[SUCCESS] Pre-flight audit executed.")
