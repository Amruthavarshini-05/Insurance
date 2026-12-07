"""Azure Foundry client: URL shapes, auth fallback, retries, reasoning stripping (no network: httpx is patched)."""

import httpx
import pytest

from app import llm as llm_module
from app.llm import AzureFoundryLLM, LLMError, LLMUnavailable, chat_url, strip_reasoning

OK = {
    "model": "gpt-oss-20b",
    "choices": [{"message": {"role": "assistant", "content": "Answer [1]."}}],
    "usage": {"prompt_tokens": 10, "completion_tokens": 3},
}


class Recorder:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, url, json, headers, timeout):
        self.calls.append({"url": url, "json": json, "headers": headers})
        status, body = self.responses.pop(0)
        return httpx.Response(status, json=body, request=httpx.Request("POST", url))


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(llm_module.time, "sleep", lambda _s: None)


@pytest.mark.parametrize(
    "endpoint,version,expected",
    [
        (
            "https://r.services.ai.azure.com/models/chat/completions?api-version=2024-05-01-preview",
            None,
            "https://r.services.ai.azure.com/models/chat/completions?api-version=2024-05-01-preview",
        ),
        ("https://r.openai.azure.com/openai/v1/", None, "https://r.openai.azure.com/openai/v1/chat/completions"),
        (
            "https://r.openai.azure.com/openai/deployments/gpt-oss-20b",
            "2024-10-21",
            "https://r.openai.azure.com/openai/deployments/gpt-oss-20b/chat/completions?api-version=2024-10-21",
        ),
        (
            "https://e.eastus.inference.ml.azure.com/v1",
            None,
            "https://e.eastus.inference.ml.azure.com/v1/chat/completions",
        ),
    ],
)
def test_chat_url_shapes(endpoint, version, expected):
    assert chat_url(endpoint, version) == expected


def test_request_body_and_api_key_header(monkeypatch):
    rec = Recorder((200, OK))
    monkeypatch.setattr(llm_module.httpx, "post", rec)
    result = AzureFoundryLLM("https://r.openai.azure.com/openai/v1", "k", reasoning_effort="low").chat(
        [{"role": "user", "content": "hi"}]
    )
    assert result.text == "Answer [1]." and result.prompt_tokens == 10
    call = rec.calls[0]
    assert call["headers"]["api-key"] == "k" and "Authorization" not in call["headers"]
    assert call["json"]["model"] == "gpt-oss-20b" and call["json"]["reasoning_effort"] == "low"


def test_auto_auth_falls_back_to_bearer_and_remembers(monkeypatch):
    rec = Recorder((401, {"error": "no"}), (200, OK), (200, OK))
    monkeypatch.setattr(llm_module.httpx, "post", rec)
    client = AzureFoundryLLM("https://e.inference.ml.azure.com/v1", "k")
    client.chat([])
    client.chat([])
    assert rec.calls[1]["headers"]["Authorization"] == "Bearer k"
    assert rec.calls[2]["headers"]["Authorization"] == "Bearer k"  # working scheme remembered
    assert len(rec.calls) == 3


def test_retry_then_unavailable(monkeypatch):
    rec = Recorder((429, {}), (429, {}))
    monkeypatch.setattr(llm_module.httpx, "post", rec)
    with pytest.raises(LLMUnavailable):
        AzureFoundryLLM("https://x/v1", "k", auth="api-key").chat([])
    assert len(rec.calls) == 2


def test_retry_recovers(monkeypatch):
    monkeypatch.setattr(llm_module.httpx, "post", Recorder((503, {}), (200, OK)))
    assert AzureFoundryLLM("https://x/v1", "k", auth="api-key").chat([]).text == "Answer [1]."


def test_bad_deployment_is_config_error(monkeypatch):
    monkeypatch.setattr(llm_module.httpx, "post", Recorder((404, {"error": "DeploymentNotFound"})))
    with pytest.raises(LLMError, match="404"):
        AzureFoundryLLM("https://x/v1", "k", auth="api-key").chat([])


def test_missing_settings():
    with pytest.raises(LLMError):
        AzureFoundryLLM("", "")


def test_network_error_is_unavailable(monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(llm_module.httpx, "post", boom)
    with pytest.raises(LLMUnavailable):
        AzureFoundryLLM("https://x/v1", "k", auth="api-key").chat([])


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("<think>The user asks...</think>Your policy ends on 2046-11-30 [1].", "Your policy ends on 2046-11-30 [1]."),
        (
            "<|channel|>analysis<|message|>thinking<|end|><|start|>assistant"
            "<|channel|>final<|message|>Answer [1].<|return|>",
            "Answer [1].",
        ),
        ("<think>never closed", ""),
        ("Plain answer [2].", "Plain answer [2]."),
    ],
)
def test_ac_ast_11_reasoning_is_stripped(raw, expected):
    assert strip_reasoning(raw) == expected


def test_gpt5_uses_max_completion_tokens_and_no_temperature(monkeypatch):
    rec = Recorder((200, OK))
    monkeypatch.setattr(llm_module.httpx, "post", rec)
    AzureFoundryLLM("https://r.openai.azure.com/openai/v1", "k", model="gpt-5", reasoning_effort="low").chat(
        [{"role": "user", "content": "hi"}]
    )
    body = rec.calls[0]["json"]
    assert "max_tokens" not in body and "temperature" not in body
    assert body["max_completion_tokens"] >= llm_module.REASONING_MIN_TOKENS and body["reasoning_effort"] == "low"


def test_adapts_when_deployment_rejects_max_tokens(monkeypatch):
    # e.g. AZURE_AI_MODEL left as gpt-oss-20b but the deployment is GPT-5
    rejected = {"error": {"message": "Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens' instead."}}
    rec = Recorder((400, rejected), (200, OK), (200, OK))
    monkeypatch.setattr(llm_module.httpx, "post", rec)
    client = AzureFoundryLLM("https://r.openai.azure.com/openai/v1", "k")
    assert client.chat([{"role": "user", "content": "hi"}]).text == "Answer [1]."
    assert "max_completion_tokens" in rec.calls[1]["json"] and "temperature" not in rec.calls[1]["json"]
    client.chat([{"role": "user", "content": "again"}])
    assert len(rec.calls) == 3  # remembered: no second rejection


def test_drops_unsupported_reasoning_effort(monkeypatch):
    rejected = {"error": {"message": "Unrecognized request argument supplied: reasoning_effort"}}
    rec = Recorder((400, rejected), (200, OK))
    monkeypatch.setattr(llm_module.httpx, "post", rec)
    AzureFoundryLLM("https://r/v1", "k", reasoning_effort="low").chat([{"role": "user", "content": "hi"}])
    assert "reasoning_effort" not in rec.calls[1]["json"]


def test_other_400_is_still_a_config_error(monkeypatch):
    rec = Recorder((400, {"error": {"message": "The API deployment for this resource does not exist."}}))
    monkeypatch.setattr(llm_module.httpx, "post", rec)
    with pytest.raises(LLMError):
        AzureFoundryLLM("https://r/v1", "k").chat([{"role": "user", "content": "hi"}])
    assert len(rec.calls) == 1


def test_out_of_tokens_is_unavailable(monkeypatch):
    empty = {"model": "gpt-5", "choices": [{"message": {"content": ""}, "finish_reason": "length"}]}
    monkeypatch.setattr(llm_module.httpx, "post", Recorder((200, empty)))
    with pytest.raises(LLMUnavailable):
        AzureFoundryLLM("https://r/v1", "k", model="gpt-5").chat([{"role": "user", "content": "hi"}])


@pytest.mark.parametrize(
    "endpoint,expected",
    [
        (
            "https://r.cognitiveservices.azure.com/openai/responses?api-version=2025-04-01-preview",
            "https://r.cognitiveservices.azure.com/openai/deployments/gpt-5/chat/completions?api-version=2025-04-01-preview",
        ),
        ("https://r.openai.azure.com/openai/v1/responses", "https://r.openai.azure.com/openai/v1/chat/completions"),
    ],
)
def test_gpt5_responses_uri_is_converted(endpoint, expected):
    assert chat_url(endpoint, None, "gpt-5") == expected
