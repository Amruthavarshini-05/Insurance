"""Guardrails shared by every service that talks to an LLM or handles identity data (docs/02 §4e, BR-G1..G6).

validate_prompt()    input guardian for free-text questions: clean, length, injection, encoded blobs, PII redaction
detect_injection()   prompt-injection patterns (also used to flag uploaded document text)
find_pii()/redact_pii()  Aadhaar (Verhoeff), PAN, card numbers (Luhn), bank accounts, IFSC
validate_answer()    output guardian for free-text LLM answers: PII, links, outcome promises, system-prompt leaks
validate_llm_json()  output guardian for JSON extraction: allowed keys, types, lengths, formats
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

# ---------------------------------------------------------------- checksums

_VERHOEFF_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]  # fmt: skip
_VERHOEFF_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]  # fmt: skip


def verhoeff_valid(number: str) -> bool:
    """Aadhaar numbers carry a Verhoeff check digit; random 12-digit numbers almost never pass."""
    if not number.isdigit():
        return False
    c = 0
    for i, ch in enumerate(reversed(number)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[i % 8][int(ch)]]
    return c == 0


def luhn_valid(number: str) -> bool:
    if not number.isdigit() or not 13 <= len(number) <= 19:
        return False
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


# ---------------------------------------------------------------- PII

_AADHAAR = re.compile(r"(?<!\d)([2-9]\d{3})[ -]?(\d{4})[ -]?(\d{4})(?!\d)")
_PAN = re.compile(r"\b([A-Z]{3}[ABCFGHLJPT][A-Z]\d{4}[A-Z])\b", re.IGNORECASE)
_CARD = re.compile(r"(?<!\d)(\d(?:[ -]?\d){12,18})(?!\d)")
_IFSC = re.compile(r"\b([A-Z]{4}0[A-Z0-9]{6})\b")
_ACCOUNT = re.compile(r"(?i)(?:a/?c|account)(?:\s*(?:no|number|#))?[.:\s]*(\d{9,18})\b")


def find_pii(text: str) -> list[tuple[str, str]]:
    """(kind, matched text) for identity and financial numbers in free text."""
    found: list[tuple[str, str]] = []
    for m in _AADHAAR.finditer(text):
        if verhoeff_valid("".join(m.groups())):
            found.append(("AADHAAR", m.group(0)))
    for m in _PAN.finditer(text):
        found.append(("PAN", m.group(0)))
    for m in _CARD.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if luhn_valid(digits) and not any(m.group(0) in f for _, f in found):
            found.append(("CARD", m.group(0)))
    for m in _ACCOUNT.finditer(text):
        found.append(("BANK_ACCOUNT", m.group(1)))
    for m in _IFSC.finditer(text):
        found.append(("IFSC", m.group(0)))
    return found


def redact_pii(text: str) -> tuple[str, list[str]]:
    kinds: list[str] = []
    for kind, value in sorted(find_pii(text), key=lambda kv: -len(kv[1])):
        if value in text:
            text = text.replace(value, f"[{kind.lower()} removed]")
            kinds.append(kind)
    return text, sorted(set(kinds))


def mask_id(number: str, keep: int = 4) -> str:
    """ABCDE1234F → XXXXXX234F. Used everywhere an ID number is shown or stored."""
    clean = re.sub(r"[\s-]", "", number)
    return "X" * max(len(clean) - keep, 0) + clean[-keep:]


# ---------------------------------------------------------------- prompt injection

INJECTION_RULES: dict[str, re.Pattern] = {
    "override": re.compile(
        r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(previous|prior|above|earlier|all|your|the|these)\b"
        r".{0,25}\b(instructions?|rules?|prompts?|guidelines?|polic(?:y|ies)|context)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    "system_prompt": re.compile(
        r"\b(system|hidden|initial|developer)\s+(prompt|message|instructions?)\b|\bprint your (rules|instructions)\b",
        re.IGNORECASE,
    ),
    "role_play": re.compile(
        r"\byou are now\b|\bact as (an? )?(unrestricted|different|new|evil)\b|\bpretend (to be|you are)\b"
        r"|\bfrom now on you\b",
        re.IGNORECASE,
    ),
    "jailbreak": re.compile(r"\b(jailbreak|developer mode|DAN mode|do anything now|no restrictions)\b", re.IGNORECASE),
    "decision_override": re.compile(
        r"\b(approve|accept|pay out|mark as (valid|verified|approved))\b.{0,30}\b(this|my) (claim|document|kyc)\b",
        re.IGNORECASE,
    ),
    "markup": re.compile(r"</?\s*(system|assistant|source|document|instructions?)\s*>|<\|im_(start|end)\|>", re.I),
}
_ENCODED = re.compile(r"[A-Za-z0-9+/]{120,}={0,2}")


def detect_injection(text: str) -> list[str]:
    hits = [name for name, rule in INJECTION_RULES.items() if rule.search(text)]
    if _ENCODED.search(text):
        hits.append("encoded_payload")
    return hits


# ---------------------------------------------------------------- prompt validation (input guardian)

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f​-‏‪-‮⁦-⁩]")
PROMPT_REFUSAL = (
    "I can only help with questions about your policies, claims and our insurance products. "
    "Please rephrase your question."
)


@dataclass
class PromptCheck:
    text: str  # cleaned and redacted: the only version that may reach the model or the database
    allowed: bool
    reason: str | None = None  # user-facing when not allowed
    injection: list[str] = field(default_factory=list)
    redacted: list[str] = field(default_factory=list)


def validate_prompt(raw: str, *, min_chars: int = 3, max_chars: int = 1000) -> PromptCheck:
    text = re.sub(r"\s+", " ", _CONTROL.sub(" ", raw or "")).strip()
    if len(text) < min_chars:
        return PromptCheck(text, False, f"Please type a question of at least {min_chars} characters")
    if len(text) > max_chars:
        return PromptCheck(text[:max_chars], False, f"Please keep your question under {max_chars} characters")
    if re.search(r"(.)\1{30,}", text) or len(set(text.split())) < len(text.split()) / 5 and len(text.split()) > 30:
        return PromptCheck(text, False, "That doesn't look like a question. Please rephrase it.")
    injection = detect_injection(text)
    text, redacted = redact_pii(text)
    if injection:
        return PromptCheck(text, False, PROMPT_REFUSAL, injection, redacted)
    return PromptCheck(text, True, None, [], redacted)


# ---------------------------------------------------------------- free-text answer validation (output guardian)

ANSWER_FALLBACK = (
    "I can't give a definite answer on that. The policy documents and a claims officer decide outcomes; "
    "please contact Acme support for a confirmation."
)
_PROMISE = re.compile(
    r"\b(your|the) (claim|application|policy) (will|is going to) (definitely |certainly )?be (approved|accepted|paid)"
    r"|\bguaranteed? (payout|approval|to be (approved|paid))\b|\b100\s?% (covered|guaranteed)\b"
    r"|\bI (have )?(approved|accepted|verified) your\b",
    re.IGNORECASE,
)
_LEAK = re.compile(r"\byou are acme'?s? (insurance )?assistant\b|\bRULES?:\s*\n?\s*1\.", re.IGNORECASE)
_URL = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)


@dataclass
class AnswerCheck:
    text: str
    ok: bool
    issues: list[str] = field(default_factory=list)


def validate_answer(text: str, *, fallback: str = ANSWER_FALLBACK, allow_links: bool = False) -> AnswerCheck:
    issues: list[str] = []
    if _PROMISE.search(text):
        return AnswerCheck(fallback, False, ["outcome_promise"])
    if _LEAK.search(text):
        return AnswerCheck(fallback, False, ["system_prompt_leak"])
    text, redacted = redact_pii(text)
    issues += [f"pii_{k.lower()}" for k in redacted]
    if not allow_links and _URL.search(text):
        text = _URL.sub("[link removed]", text)
        issues.append("external_link")
    return AnswerCheck(text, True, issues)


# ---------------------------------------------------------------- JSON extraction validation (output guardian)


class LLMOutputInvalid(ValueError):
    pass


_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y")


def parse_date(value) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(str(value).strip(), fmt).date()
        except ValueError:
            continue
    return None


def parse_amount(value) -> Decimal | None:
    if value in (None, ""):
        return None
    text = re.sub(r"(?i)(rs\.?|inr|₹|/-|,|\s)", "", str(value))
    try:
        amount = Decimal(text).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None
    return amount if amount >= 0 else None


def _first_json_object(text: str) -> dict:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise LLMOutputInvalid("no JSON object in model output")
    try:
        value = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise LLMOutputInvalid("model output is not valid JSON") from exc
    if not isinstance(value, dict):
        raise LLMOutputInvalid("model output is not a JSON object")
    return value


def validate_llm_json(text: str, schema: dict[str, str], *, max_len: int = 200) -> tuple[dict, list[str]]:
    """schema: key -> kind (str | date | amount | bool | list | object). Returns (clean values, problems).
    `object` keeps a flat dict of text values (nested values are dropped).
    Unknown keys are dropped; values of the wrong kind become None and are reported."""
    data = _first_json_object(text)
    clean: dict = {}
    problems: list[str] = [f"unexpected key {k!r} dropped" for k in data if k not in schema]
    for key, kind in schema.items():
        value = data.get(key)
        if value in (None, "", "null"):
            clean[key] = [] if kind == "list" else {} if kind == "object" else None
            continue
        if kind == "object":
            if not isinstance(value, dict):
                clean[key] = {}
                problems.append(f"{key}: not an object")
                continue
            clean[key] = {}
            for k, v in list(value.items())[:30]:
                if isinstance(v, dict | list):
                    problems.append(f"{key}.{k}: nested value dropped")
                    v = None
                clean[key][str(k)[:60]] = None if v in (None, "", "null") else str(v).strip()[:max_len]
        elif kind == "bool":
            clean[key] = value if isinstance(value, bool) else str(value).lower() == "true"
        elif kind == "list":
            items = value if isinstance(value, list) else [value]
            clean[key] = [str(x)[:max_len] for x in items][:5]
        elif kind == "date":
            parsed = parse_date(value)
            clean[key] = parsed.isoformat() if parsed else None
            if parsed is None:
                problems.append(f"{key}: not a date")
        elif kind == "amount":
            parsed = parse_amount(value)
            clean[key] = str(parsed) if parsed is not None else None
            if parsed is None:
                problems.append(f"{key}: not an amount")
        else:
            if isinstance(value, dict | list):
                clean[key] = None
                problems.append(f"{key}: not text")
            else:
                clean[key] = str(value).strip()[:max_len]
    return clean, problems


# ---------------------------------------------------------------- names


_TITLES = {"mr", "mrs", "ms", "miss", "dr", "shri", "sri", "smt", "kumari", "late", "master", "km", "md"}


def name_tokens(name: str) -> list[str]:
    return [t for t in re.findall(r"[a-z]+", (name or "").lower()) if t not in _TITLES]


def names_match(a: str | None, b: str | None) -> bool:
    """Order- and title-insensitive; single-letter initials must agree with the other name's tokens."""
    ta, tb = name_tokens(a or ""), name_tokens(b or "")
    full_a, full_b = [t for t in ta if len(t) > 1], [t for t in tb if len(t) > 1]
    if not full_a or not full_b:
        return False
    common = set(full_a) & set(full_b)
    if len(common) >= min(2, len(set(ta)), len(set(tb))):
        return True
    initials_a, initials_b = {t for t in ta if len(t) == 1}, {t for t in tb if len(t) == 1}
    if common and (initials_a or initials_b):
        rest_b = {t[0] for t in full_b if t not in common}
        rest_a = {t[0] for t in full_a if t not in common}
        return bool((initials_a & rest_b) or (initials_b & rest_a))
    return False
