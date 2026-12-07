"""Section-based chunking with a context header so each chunk is self-describing in a vector store.
Long sections (uploaded policy wordings) are split into overlapping word windows."""

import re

from .guard import split_front_matter

MAX_WORDS = 300
OVERLAP_WORDS = 50


def windows(words: list[str], size: int = MAX_WORDS, overlap: int = OVERLAP_WORDS) -> list[list[str]]:
    if len(words) <= size:
        return [words]
    step = size - overlap
    return [words[i : i + size] for i in range(0, max(len(words) - overlap, 1), step)]


def chunk_document(metadata: dict, markdown: str) -> list[dict]:
    body = split_front_matter(markdown)
    reference = metadata.get("policy_number") or metadata.get("quote_id") or metadata.get("product_code")
    header = f"{metadata['title']} | {metadata['doc_type']} | {reference}"
    parts = re.split(r"^## ", body, flags=re.MULTILINE)[1:]
    chunks = []
    for part in parts:
        section, _, content = part.partition("\n")
        section = section.strip()
        pieces = windows(content.split())
        for k, words in enumerate(pieces, 1):
            name = section if len(pieces) == 1 else f"{section} (part {k})"
            chunks.append(
                {
                    "seq": len(chunks),
                    "section": name[:120],
                    "text": f"{header} — {name}\n{' '.join(words) if len(pieces) > 1 else content.strip()}",
                }
            )
    return chunks
