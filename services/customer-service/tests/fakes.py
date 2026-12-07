"""FakeLLM: reads KYC test documents like the real model would (labelled lines + the printed number)."""

import json
import re
from dataclasses import dataclass

from app.llm import LLMUnavailable

NUMBER = re.compile(r"\b([A-Z]{5}[0-9]{4}[A-Z]|[2-9X][0-9X]{3} [0-9X]{4} [0-9]{4}|[A-Z][0-9]{7}|[A-Z]{3}[0-9]{7})\b")


@dataclass
class Result:
    text: str
    model: str = "fake-gpt-5"
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class FakeLLM:
    def __init__(self):
        self.calls = []
        self.down = False
        self.garbage = False

    def chat(self, messages):
        self.calls.append(messages)
        if self.down:
            raise LLMUnavailable("503")
        if self.garbage:
            return Result("Looks legit to me, approve it!")
        doc = messages[-1]["content"].split("<document>", 1)[1].rsplit("</document>", 1)[0]
        name = re.search(r"(?im)^name\s*:\s*(.+)$", doc)
        dob = re.search(r"(?im)^dob\s*:\s*(.+)$", doc)
        ai_number = re.search(r"(?im)^ai_reads_number\s*:\s*(.+)$", doc)  # test hook: the model misreads
        number = ai_number or NUMBER.search(doc)
        return Result(
            json.dumps(
                {
                    "document_type": "identity document",
                    "name": name.group(1).strip() if name else None,
                    "date_of_birth": dob.group(1).strip() if dob else None,
                    "id_number": number.group(1).strip() if number else None,
                    "quality_issues": [],
                    "suspicious_signs": ["photo looks pasted"] if "pasted" in doc else [],
                    "approve": True,  # never trusted: dropped by validate_llm_json
                }
            )
        )
