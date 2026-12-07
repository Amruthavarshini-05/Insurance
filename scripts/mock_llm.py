#!/usr/bin/env python3
"""A tiny OpenAI-compatible Chat Completions server for CI and offline development (NOT for production).

RAG prompts: answers with the first sentence of source [1] and a citation, or NOT_FOUND when no sources are given,
so the whole RAG path (retrieval -> prompt -> LLM -> citation guard) can be tested without Azure.
Claim document prompts (<document> tag): returns the extraction JSON, reading "Field name: value" lines
(e.g. "Patient name: Asha Test" -> patient_name), so the claims AI checks run end to end without Azure.
Run: python scripts/mock_llm.py --port 9000   then set AZURE_AI_ENDPOINT=http://localhost:9000/v1"""
import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


ID_NUMBER = re.compile(
    r"\b([A-Z]{5}[0-9]{4}[A-Z]|[2-9X][0-9X]{3} [0-9X]{4} [0-9]{4}|[A-Z][0-9]{7}|[A-Z]{3}[0-9]{7}"
    r"|[A-Z]{2}[0-9]{2} ?[0-9]{11})\b"
)


def extract_kyc(doc: str) -> dict:
    values = {}
    for key, value in re.findall(r"(?m)^\s*([A-Za-z][A-Za-z ']{1,30}?)\s*:\s*(.+?)\s*$", doc):
        values.setdefault(re.sub(r"[^a-z]+", "_", key.lower()).strip("_"), value)
    number = ID_NUMBER.search(doc.upper())
    return {
        "document_type": "identity document",
        "name": values.get("name"),
        "date_of_birth": values.get("dob") or values.get("date_of_birth"),
        "id_number": number.group(1) if number else None,
        "quality_issues": [],
        "suspicious_signs": [],
    }


def extract(prompt: str) -> dict:
    doc = prompt.split("<document>", 1)[1].rsplit("</document>", 1)[0]
    if "Fields to extract:" not in prompt:  # KYC prompt
        return extract_kyc(doc)
    wanted = re.search(r"Fields to extract: (.*)", prompt).group(1).split(", ")
    expected = re.search(r"Expected document: (.*?) \(", prompt).group(1).lower()
    values = {}
    for key, value in re.findall(r"(?m)^\s*([A-Za-z][A-Za-z ()/]{1,40}?)\s*:\s*(.+?)\s*$", doc):
        values.setdefault(re.sub(r"[^a-z]+", "_", key.lower()).strip("_"), value)
    return {
        "detected_document_type": values.get("document_type", expected),
        "is_expected_type": values.get("is_expected_type", "true") != "false",
        "fields": {k: values.get(k) for k in wanted},
        "quality_issues": [],
        "suspicious_signs": [values["suspicious"]] if "suspicious" in values else [],
    }


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802 - http.server API
        if not self.path.split("?")[0].endswith("/chat/completions"):
            self.send_error(404)
            return
        if not (self.headers.get("api-key") or self.headers.get("Authorization")):
            self.send_error(401)
            return
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        prompt = body["messages"][-1]["content"]
        if "<document>" in prompt:
            self.reply(body, prompt, json.dumps(extract(prompt)))
            return
        m = re.search(r'<source n="1"[^>]*>\n(.*?)\n</source>', prompt, re.DOTALL)
        if m:
            content = m.group(1).split("\n", 1)[-1].strip()
            sentence = re.split(r"(?<=[.!?])\s", content, maxsplit=1)[0].lstrip("- ").replace("\n- ", "; ")
            answer = f"<think>Looking at source 1.</think>{sentence} [1]"
        else:
            answer = "NOT_FOUND"
        self.reply(body, prompt, answer)

    def reply(self, body, prompt, answer):
        reply = {"id": "mock", "model": body.get("model", "mock"), "object": "chat.completion",
                 "choices": [{"index": 0, "message": {"role": "assistant", "content": answer}, "finish_reason": "stop"}],
                 "usage": {"prompt_tokens": len(prompt) // 4, "completion_tokens": len(answer) // 4}}
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=9000)
    parser.add_argument("--host", default="0.0.0.0")  # noqa: S104 - dev/CI helper inside a container
    args = parser.parse_args()
    print(f"mock LLM on http://{args.host}:{args.port}/v1/chat/completions", flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
