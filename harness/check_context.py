#!/usr/bin/env python3
"""Context-engineering check: every service has a complete skill.md and a complete spec set,
so an agent always has language, conventions, structure, commands and contracts before generating code."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICES = {
    "auth-service": "services/auth-service",
    "customer-service": "services/customer-service",
    "policy-service": "services/policy-service",
    "premium-service": "services/premium-service",
    "payment-service": "services/payment-service",
    "notification-service": "services/notification-service",
    "document-service": "services/document-service",
    "admin-service": "services/admin-service",
    "assistant-service": "services/assistant-service",
    "claims-service": "services/claims-service",
    "api-gateway": "gateway",
    "web": "web",
}
SKILL_SECTIONS = ["## Purpose", "## Stack", "## Conventions", "## Folder structure", "## Commands"]
SPEC_FILES = ["openapi.yaml", "data-model.md", "acceptance.md"]
SPECIAL_SPECS = {"api-gateway": ["routing.md"], "web": ["ui-spec.md"]}
CONTEXT_DOCS = ["CLAUDE.md", "docs/01-architecture.md", "docs/02-domain-context.md", "docs/03-harness.md",
                "docs/04-events.md", "docs/05-model-routing.md"]


# Modules copied between services must stay identical (a fix in one copy must reach all of them).
SHARED_COPIES = {
    "llm.py (Azure AI client + GPT-5 handling)": ["services/assistant-service/app/llm.py",
                                                  "services/claims-service/app/llm.py",
                                                  "services/customer-service/app/llm.py"],
    "reading.py (file checks + OCR)": ["services/claims-service/app/reading.py",
                                       "services/customer-service/app/reading.py"],
}


def main() -> int:
    problems = []
    for what, paths in SHARED_COPIES.items():
        texts = {p: (ROOT / p).read_text() for p in paths if (ROOT / p).exists()}
        if len(set(texts.values())) > 1:
            problems.append(f"copies of {what} differ: {', '.join(texts)}")
    for doc in CONTEXT_DOCS:
        if not (ROOT / doc).exists():
            problems.append(f"missing context doc {doc}")
    for name, path in SERVICES.items():
        skill = ROOT / path / "skill.md"
        if not skill.exists():
            problems.append(f"{name}: missing skill.md")
        else:
            text = skill.read_text()
            problems += [f"{name}: skill.md lacks '{s}'" for s in SKILL_SECTIONS if s not in text]
        for spec in SPECIAL_SPECS.get(name, SPEC_FILES):
            if not (ROOT / "specs" / name / spec).exists():
                problems.append(f"{name}: missing specs/{name}/{spec}")
    for p in problems:
        print(p)
    print("context check: " + ("FAILED" if problems else f"ok ({len(SERVICES)} components)"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
