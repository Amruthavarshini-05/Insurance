from app.llm import LLMResult, LLMUnavailable


def hit(
    n,
    user="user-1",
    text="Policy POL-2026-1A2B3C4D is in force from 2026-12-01 to 2046-11-30.",
    section="Period of Insurance",
    kw=2.5,
    vec=0.71,
    doc_type="POLICY_SCHEDULE",
):
    return {
        "chunk_id": f"c{n}",
        "document_id": f"d{n}",
        "seq": 0,
        "doc_type": doc_type,
        "title": "Policy Schedule POL-2026-1A2B3C4D",
        "section": section,
        "text": text,
        "metadata": {"customer_user_id": user},
        "score": 0.03,
        "keyword_score": kw,
        "vector_score": vec,
    }


class FakeRetriever:
    def __init__(self):
        self.by_user = {"user-1": [hit(1), hit(2, section="Summary", kw=0, vec=0.6)]}
        self.calls = []

    def search(self, query, token, filters, top_k, request_id=None):
        from insurance_common.auth import decode_token

        user = decode_token(token).sub
        self.calls.append({"query": query, "user": user, "filters": filters, "top_k": top_k})
        return self.by_user.get(user, [])


class FakeLLM:
    def __init__(self, reply="Your policy ends on 2046-11-30 [1]."):
        self.reply = reply
        self.calls = []
        self.fail = None

    def chat(self, messages):
        self.calls.append(messages)
        if self.fail:
            raise self.fail
        return LLMResult(text=self.reply, model="gpt-oss-20b", prompt_tokens=420, completion_tokens=35)


__all__ = ["FakeLLM", "FakeRetriever", "LLMUnavailable", "hit"]
