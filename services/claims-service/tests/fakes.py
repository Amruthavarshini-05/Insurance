"""Test doubles. FakeLLM behaves like gpt-oss-20b for documents written as 'field: value' lines."""

import json
import re
from dataclasses import dataclass

from app.llm import LLMUnavailable


@dataclass
class Result:
    text: str
    model: str = "fake-gpt-oss-20b"
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class FakeLLM:
    def __init__(self):
        self.calls: list[list[dict]] = []
        self.down = False
        self.garbage = False

    def chat(self, messages):
        self.calls.append(messages)
        if self.down:
            raise LLMUnavailable("endpoint returned 503")
        if self.garbage:
            return Result("I think this looks fine!")
        user = messages[-1]["content"]
        doc = user.split("<document>", 1)[1].rsplit("</document>", 1)[0]
        wanted = re.search(r"Fields to extract: (.*)", user).group(1).split(", ")
        values = dict(re.findall(r"(?m)^\s*([a-z_]+)\s*:\s*(.+?)\s*$", doc))
        return Result(
            json.dumps(
                {
                    "detected_document_type": values.get("document_type", "as expected"),
                    "is_expected_type": values.get("is_expected_type", "true") != "false",
                    "fields": {k: values.get(k) for k in wanted},
                    "quality_issues": [values["quality_issue"]] if "quality_issue" in values else [],
                    "suspicious_signs": [values["suspicious"]] if "suspicious" in values else [],
                }
            )
        )


class FakePolicies:
    def __init__(self, policies: dict):
        self.policies = policies

    def get(self, policy_id, request_id=None):
        return self.policies.get(policy_id)
