#!/usr/bin/env python3
"""Guardian: fail if likely secrets are committed. Complements gitleaks; no dependencies."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = {
    "private key": re.compile(r"-----BEGIN (RSA |EC |OPENSSH |)PRIVATE KEY-----"),
    "aws access key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "github token": re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"),
    "slack token": re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    "anthropic key": re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),
    "jwt secret assignment": re.compile(r"JWT_SECRET\s*[:=]\s*['\"]?(?!\$\{|<|test-only)[A-Za-z0-9_\-]{20,}"),
    "db url with password": re.compile(r"postgres(?:ql)?(?:\+\w+)?://\w+:(?!\$\{)[^@\s/]{6,}@"),
    "card number": re.compile(r"\b4[0-9]{12}(?:[0-9]{3})?\b(?!.*test)"),
}
SKIP_DIRS = {".git", "node_modules", "dist", ".venv", "venv", "__pycache__", ".pytest_cache", ".ruff_cache", ".local"}
SKIP_FILES = {".env", "package-lock.json"}
ALLOW_MARKER = "secret-scan: allow"


def tracked_files() -> list[Path]:
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout  # noqa: S603,S607
        return [ROOT / f for f in out.splitlines()]
    except (subprocess.CalledProcessError, FileNotFoundError):
        return [p for p in ROOT.rglob("*") if p.is_file() and not SKIP_DIRS & set(p.parts)]


def main() -> int:
    findings = []
    for path in tracked_files():
        if path.name in SKIP_FILES or SKIP_DIRS & set(path.parts) or not path.is_file():
            continue
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if ALLOW_MARKER in line:
                continue
            for name, pattern in PATTERNS.items():
                if pattern.search(line):
                    findings.append(f"{path.relative_to(ROOT)}:{lineno}: possible {name}")
    for f in findings:
        print(f)
    print("secret scan: " + ("FAILED" if findings else "clean"))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
