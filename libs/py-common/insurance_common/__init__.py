"""Shared building blocks for the Python microservices.

Each service owns its own data and API; this package only holds cross-cutting
guardrails (auth/RBAC, audit logging, event envelope, DB helpers, contract checks)
so they are implemented once and behave identically everywhere.
"""
