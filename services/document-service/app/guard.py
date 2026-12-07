"""Output guardian: a document must satisfy the contract before it is stored (AC-DOC-04)."""

import re

import jsonschema

from .doctypes import FREEFORM_TYPES, METADATA_SCHEMA, REQUIRED_SECTIONS


class DocumentValidationError(ValueError):
    pass


def split_front_matter(markdown: str) -> str:
    if not markdown.startswith("---\n"):
        raise DocumentValidationError("missing YAML front matter")
    parts = markdown.split("---\n", 2)
    if len(parts) < 3:
        raise DocumentValidationError("unterminated YAML front matter")
    return parts[2]


def validate_document(doc_type: str, metadata: dict, markdown: str) -> None:
    try:
        jsonschema.validate(metadata, METADATA_SCHEMA)
    except jsonschema.ValidationError as exc:
        raise DocumentValidationError(f"invalid metadata: {exc.message}") from exc
    if metadata["doc_type"] != doc_type:
        raise DocumentValidationError("doc_type mismatch")
    if (metadata["visibility"] == "PUBLIC") != (metadata["customer_user_id"] is None):
        raise DocumentValidationError("PUBLIC documents must have no owner and PRIVATE documents must have one")
    body = split_front_matter(markdown)
    if not body.lstrip().startswith(f"# {metadata['title']}\n"):
        raise DocumentValidationError("body must start with '# <title>'")
    headings = re.findall(r"^## (.+?)\s*$", body, re.MULTILINE)
    if doc_type in FREEFORM_TYPES:
        if metadata["visibility"] != "PUBLIC":
            raise DocumentValidationError("uploaded documents are always PUBLIC (BR-RAG6)")
        if not headings:
            raise DocumentValidationError("document has no sections")
        sections = re.split(r"^## .+$", body, flags=re.MULTILINE)[1:]
        if any(not s.strip() for s in sections):
            raise DocumentValidationError("document has an empty section")
    elif headings != REQUIRED_SECTIONS[doc_type]:
        raise DocumentValidationError(f"sections {headings} != required {REQUIRED_SECTIONS[doc_type]}")
    if any(marker in markdown for marker in ("{{", "}}", "{%", "%}")):
        raise DocumentValidationError("unrendered template markers")
    if doc_type not in FREEFORM_TYPES and re.search(r"\bNone\b", body):
        raise DocumentValidationError("document contains an empty value rendered as 'None'")
