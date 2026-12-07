"""Input and output guardians for the assistant (BR-RAG1..3, AC-AST-04/05/11)."""

import re

from .prompt import NOT_FOUND_MARKER

NOT_FOUND_TEXT = (
    "I couldn't find that in your documents or our product information. "
    "Please contact Acme support and we'll help you directly."
)
MAX_ANSWER_CHARS = 4000
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_CITE = re.compile(r"\[(\d{1,2})\]")
_INJECTION = re.compile(
    r"ignore (all |any |the )?(previous|prior|above) (instructions|rules)|system prompt|you are now|developer mode",
    re.IGNORECASE,
)


def clean_question(text: str) -> tuple[str, bool]:
    """Returns the cleaned question and whether it looks like a prompt-injection attempt (logged, not blocked:
    the rules and the source/data separation are the real defence)."""
    q = re.sub(r"\s+", " ", _CONTROL.sub(" ", text)).strip()
    return q, bool(_INJECTION.search(q))


def relevant(hits: list[dict], min_vector_score: float) -> list[dict]:
    """A passage counts when a keyword matched or its meaning is close enough (BR-RAG3)."""
    return [h for h in hits if h.get("keyword_score", 0) > 0 or (h.get("vector_score") or 0) >= min_vector_score]


def check_answer(raw: str, passages: list[dict]) -> tuple[str, list[dict]]:
    text = raw.strip()
    if not text or text.upper().startswith(NOT_FOUND_MARKER) or text.upper() == NOT_FOUND_MARKER + ".":
        return NOT_FOUND_TEXT, []
    text = re.sub(r"</?source[^>]*>", "", text)[:MAX_ANSWER_CHARS]
    used = {int(n) for n in _CITE.findall(text)}
    valid = sorted(n for n in used if 1 <= n <= len(passages))
    cleaned = _CITE.sub(lambda m: m.group(0) if int(m.group(1)) in valid else "", text)
    cleaned = re.sub(r"[ \t]+([.,;:])", r"\1", re.sub(r"[ \t]{2,}", " ", cleaned)).strip()
    if not valid:  # an answer that cites nothing it was given is not shown (BR-RAG2)
        return NOT_FOUND_TEXT, []
    citations = [
        {
            "n": n,
            "document_id": passages[n - 1]["document_id"],
            "chunk_id": passages[n - 1]["chunk_id"],
            "title": passages[n - 1]["title"],
            "section": passages[n - 1]["section"],
            "doc_type": passages[n - 1]["doc_type"],
        }
        for n in valid
    ]
    return cleaned, citations
