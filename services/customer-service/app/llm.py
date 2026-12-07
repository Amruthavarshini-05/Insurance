"""LLM client for an Azure AI Foundry deployment (OpenAI-compatible Chat Completions).
Works with gpt-oss-20b and with reasoning models such as GPT-5 / o-series, which need `max_completion_tokens`
and reject a custom `temperature`: these are detected from the model name, and if Azure still rejects a
setting the client adjusts the request once and remembers it.

AZURE_AI_ENDPOINT accepts the deployment's Target URI in any of these shapes:
  https://<resource>.services.ai.azure.com/models/chat/completions?api-version=2024-05-01-preview  (Foundry Models)
  https://<resource>.openai.azure.com/openai/v1                                                    (OpenAI v1 API)
  https://<resource>.openai.azure.com/openai/deployments/<name>/chat/completions?api-version=...   (Azure OpenAI)
  https://<endpoint>.<region>.inference.ml.azure.com/v1                                           (Azure ML endpoint)
  https://<resource>.openai.azure.com/openai/responses?api-version=...  (GPT-5 Responses URI: converted to the
      deployment's chat/completions URL using AZURE_AI_MODEL as the deployment name)
A base URL gets /chat/completions appended. Auth: `api-key` header (Foundry / Azure OpenAI) or
`Authorization: Bearer` (Azure ML endpoints); `auto` tries api-key first, then bearer on 401/403."""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from urllib.parse import urlencode, urlparse

import httpx


class LLMUnavailable(Exception):
    """Timeout, throttling or server error after retry."""


class LLMError(Exception):
    """Configuration or request error (bad key, wrong deployment name, ...)."""


@dataclass
class LLMResult:
    text: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


# Reasoning models: no temperature, max_completion_tokens (which also covers their hidden reasoning tokens)
_REASONING_MODEL = re.compile(r"^(gpt-5|o\d)", re.IGNORECASE)
REASONING_MIN_TOKENS = 4000

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_HARMONY_FINAL = re.compile(r"<\|channel\|>\s*final\s*<\|message\|>(.*?)(?:<\|end\|>|<\|return\|>|$)", re.DOTALL)
_HARMONY_TOKENS = re.compile(r"<\|[a-z_]+\|>")


def strip_reasoning(text: str) -> str:
    """AC-AST-11: never show the model's chain of thought."""
    final = _HARMONY_FINAL.search(text)
    if final:
        text = final.group(1)
    text = _THINK.sub("", text)
    if "<think>" in text.lower():  # unterminated reasoning block: drop everything before the answer
        text = ""
    return _HARMONY_TOKENS.sub("", text).strip()


def chat_url(endpoint: str, api_version: str | None, deployment: str | None = None) -> str:
    url = endpoint.strip()
    base, sep, query = url.partition("?")
    # GPT-5 deployments often show a Responses API Target URI; this client uses Chat Completions.
    if base.rstrip("/").endswith("/openai/v1/responses"):
        url = base.rstrip("/")[: -len("/responses")] + "/chat/completions" + sep + query
    elif base.rstrip("/").endswith("/openai/responses") and deployment:
        url = base.rstrip("/")[: -len("/responses")] + f"/deployments/{deployment}/chat/completions" + sep + query
    path = urlparse(url).path.rstrip("/")
    if not path.endswith("/chat/completions"):
        base, _, query = url.partition("?")
        url = base.rstrip("/") + "/chat/completions" + (f"?{query}" if query else "")
    if api_version and "api-version=" not in url:
        url += ("&" if "?" in url else "?") + urlencode({"api-version": api_version})
    return url


class AzureFoundryLLM:
    def __init__(
        self,
        endpoint: str,
        api_key: str,
        model: str = "gpt-oss-20b",
        auth: str = "auto",
        api_version: str | None = None,
        max_tokens: int = 1500,
        temperature: float = 0.2,
        reasoning_effort: str | None = None,
        timeout: float = 60.0,
    ):
        if not endpoint or not api_key:
            raise LLMError("AZURE_AI_ENDPOINT and AZURE_AI_API_KEY must be set")
        self.url = chat_url(endpoint, api_version, model)
        self.api_key, self.model, self.auth = api_key, model, auth
        self.max_tokens, self.temperature, self.reasoning_effort = max_tokens, temperature, reasoning_effort
        self.timeout = timeout
        self.reasoning_model = bool(_REASONING_MODEL.match(model or ""))
        self._working_scheme: str | None = None

    def _headers(self, scheme: str) -> dict:
        base = {"Content-Type": "application/json"}
        if scheme == "bearer":
            return {**base, "Authorization": f"Bearer {self.api_key}"}
        return {**base, "api-key": self.api_key}

    def _schemes(self) -> list[str]:
        if self._working_scheme:
            return [self._working_scheme]
        return ["api-key", "bearer"] if self.auth == "auto" else [self.auth]

    def _body(self, messages: list[dict]) -> dict:
        body = {"model": self.model, "messages": messages}
        if self.reasoning_model:
            body["max_completion_tokens"] = max(self.max_tokens, REASONING_MIN_TOKENS)
        else:
            body["max_tokens"] = self.max_tokens
            body["temperature"] = self.temperature
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        return body

    def _adapt(self, error_text: str) -> bool:
        """A 400 that names a parameter this deployment doesn't accept: switch style and retry once."""
        text = error_text.lower()
        if not self.reasoning_model and ("max_completion_tokens" in text or "temperature" in text):
            self.reasoning_model = True
            return True
        if self.reasoning_effort and "reasoning_effort" in text:
            self.reasoning_effort = None
            return True
        return False

    def chat(self, messages: list[dict]) -> LLMResult:
        for _ in range(3):
            response = self._send(self._body(messages))
            if isinstance(response, _Unreachable) or response.status_code != 400 or not self._adapt(response.text):
                break
        data = self._check(response)
        choice = data["choices"][0]
        text = strip_reasoning(choice["message"].get("content") or "")
        if not text and choice.get("finish_reason") == "length":
            raise LLMUnavailable("The model used all its tokens before answering; raise AZURE_AI_MAX_TOKENS")
        usage = data.get("usage") or {}
        return LLMResult(
            text=text,
            model=data.get("model") or self.model,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )

    def _send(self, body: dict):
        response = None
        error: Exception | None = None
        for attempt in range(2):  # one retry on throttling / server errors
            for scheme in self._schemes():
                try:
                    response = httpx.post(self.url, json=body, headers=self._headers(scheme), timeout=self.timeout)
                except httpx.HTTPError as exc:
                    response = None
                    error = exc
                    continue
                if response.status_code in (401, 403) and scheme != self._schemes()[-1]:
                    continue
                if response.status_code < 400:
                    self._working_scheme = scheme
                break
            if response is not None and response.status_code < 400:
                break
            if response is not None and response.status_code not in (408, 429) and response.status_code < 500:
                break
            if attempt == 0:
                time.sleep(1.0)
        if response is None:
            return _Unreachable(error)
        return response

    @staticmethod
    def _check(response) -> dict:
        if isinstance(response, _Unreachable):
            error = response.error
            raise LLMUnavailable(f"LLM endpoint unreachable: {type(error).__name__}")
        if response.status_code in (408, 429) or response.status_code >= 500:
            raise LLMUnavailable(f"LLM endpoint returned {response.status_code}")
        if response.status_code >= 400:
            raise LLMError(f"LLM endpoint returned {response.status_code}: {response.text[:300]}")
        return response.json()


@dataclass
class _Unreachable:
    error: Exception | None


def build_llm() -> AzureFoundryLLM:
    effort = os.getenv("AZURE_AI_REASONING_EFFORT") or None
    return AzureFoundryLLM(
        endpoint=os.getenv("AZURE_AI_ENDPOINT", ""),
        api_key=os.getenv("AZURE_AI_API_KEY", ""),
        model=os.getenv("AZURE_AI_MODEL", "gpt-oss-20b"),
        auth=os.getenv("AZURE_AI_AUTH", "auto"),
        api_version=os.getenv("AZURE_AI_API_VERSION") or None,
        max_tokens=int(os.getenv("AZURE_AI_MAX_TOKENS", "1500")),
        reasoning_effort=effort,
    )
