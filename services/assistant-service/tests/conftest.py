import pytest
from insurance_common.testing import auth_header, set_test_env

set_test_env()

from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402
from app.service import Settings  # noqa: E402

from .fakes import FakeLLM, FakeRetriever  # noqa: E402

USER1 = auth_header("CUSTOMER", "user-1")
USER2 = auth_header("CUSTOMER", "user-2", "ravi@example.com")
ADMIN = auth_header("ADMIN", "admin-1")


@pytest.fixture
def llm():
    return FakeLLM()


@pytest.fixture
def retriever():
    return FakeRetriever()


@pytest.fixture
def client(llm, retriever):
    app = create_app(
        "sqlite://",
        llm=llm,
        retriever=retriever,
        settings=Settings(top_k=6, min_vector_score=0.55, rate_limit_per_min=5),
    )
    with TestClient(app) as c:
        yield c


def ask(client, question="When does my policy end?", headers=USER1, **kw):
    return client.post("/assistant/ask", headers=headers, json={"question": question, **kw})
