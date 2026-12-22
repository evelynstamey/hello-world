import httpx
import pytest


def pytest_addoption(parser):
    parser.addoption("--supplier", required=True, help="URL of the Supplier to test")
    parser.addoption("--character", required=True, help="Character it must deliver")
    parser.addoption(
        "--time-limit", type=float, default=60, help="seconds one Letter may take"
    )


@pytest.fixture
def supplier(request):
    with httpx.Client(
        base_url=request.config.getoption("--supplier"), timeout=10
    ) as client:
        yield client
