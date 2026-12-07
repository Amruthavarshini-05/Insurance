import copy

import pytest
from insurance_common.testing import set_test_env

set_test_env()

from fastapi.testclient import TestClient  # noqa: E402
from insurance_common.events import InMemoryBus  # noqa: E402

from app.main import create_app  # noqa: E402
from app.seed import SEED_RULES  # noqa: E402


@pytest.fixture
def bus():
    return InMemoryBus("premium-service")


@pytest.fixture
def client(bus):
    with TestClient(create_app("sqlite://", bus)) as c:
        yield c


@pytest.fixture
def health_rule_input():
    doc = copy.deepcopy(SEED_RULES["HEALTH"])
    return doc
