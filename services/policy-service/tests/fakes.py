"""Test doubles for upstream services (contract-shaped responses)."""

from fastapi import HTTPException

PROFILE = {
    "id": "cust-1",
    "user_id": "user-1",
    "email": "asha@example.com",
    "full_name": "Asha Test",
    "age": 35,
    "smoker": False,
    "occupation_class": "MEDIUM",
    "kyc_status": "VERIFIED",
}


class FakeCustomers:
    def __init__(self):
        self.profiles = {
            "user-1": PROFILE,
            "user-2": {
                **PROFILE,
                "id": "cust-2",
                "user_id": "user-2",
                "email": "ravi@example.com",
                "full_name": "Ravi Test",
            },
        }

    def get_by_user(self, user_id, request_id=None):
        return self.profiles.get(user_id)


class FakePremiums:
    def __init__(self):
        self.calls = []

    def calculate(self, payload, request_id=None):
        self.calls.append(payload)
        if float(payload["sum_insured"]) < 500000:
            raise HTTPException(422, "sum_insured must be between 500000.00 and 20000000.00 (BR-Q2)")
        return {
            "calculation_id": "calc-1",
            "rule_version": 1,
            "total_premium": "2000.00",
            "breakdown": {
                "base_premium": "1200.00",
                "age_factor": "1.30",
                "risk_multiplier": "1.10",
                "loaded_premium": "1716.00",
                "min_premium_applied": True,
                "net_premium": "2000.00",
                "gst_rate": "0",
                "gst": "0.00",
                "total_premium": "2000.00",
            },
        }
