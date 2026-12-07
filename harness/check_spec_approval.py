#!/usr/bin/env python3
"""Governance checkpoint: report spec approval status; with --require-approved, fail unless all are APPROVED."""
import re
import sys
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "docs" / "approvals" / "SPEC_APPROVAL.md"
ROW = re.compile(r"^\|\s*([\w\- ]+?)\s*\|\s*[^|]*\|\s*(DRAFT|CHANGES_REQUESTED|APPROVED)\s*\|")


def main() -> int:
    statuses = {m.group(1): m.group(2) for line in FILE.read_text().splitlines() if (m := ROW.match(line))}
    for name, status in statuses.items():
        print(f"{name:22} {status}")
    not_approved = [n for n, s in statuses.items() if s != "APPROVED"]
    if "--require-approved" in sys.argv and not_approved:
        print(f"Blocked: specs not approved: {', '.join(not_approved)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
