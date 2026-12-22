"""Every Supplier must pass these before it fills a Port. They use only web requests.

uv run pytest contract-tests --supplier http://127.0.0.1:8101 --character H
"""

import time

import pytest

from contract import OrderAttemptResult


def start(supplier, feedback=None) -> str:
    response = supplier.post("/order-attempts", json={"feedback": feedback})
    assert response.status_code == 202
    return response.json()["id"]


def finish(supplier, attempt_id, time_limit) -> OrderAttemptResult:
    deadline = time.monotonic() + time_limit
    while time.monotonic() < deadline:
        response = supplier.get(f"/order-attempts/{attempt_id}")
        result = OrderAttemptResult.model_validate(response.raise_for_status().json())
        if result.state != "working":
            return result
        time.sleep(0.2)
    pytest.fail(f"No Letter within {time_limit} seconds")


@pytest.mark.parametrize("feedback", [None, "Too blurry"])
def test_delivers_its_character(supplier, request, feedback):
    limit = request.config.getoption("--time-limit")
    result = finish(supplier, start(supplier, feedback), limit)
    assert result.state == "delivered", result.reason
    assert result.delivery
    assert result.delivery.character == request.config.getoption("--character")


def test_numbers_each_order_attempt(supplier):
    assert start(supplier) != start(supplier)


def test_does_not_know_an_order_attempt_it_never_started(supplier):
    assert supplier.get("/order-attempts/never-started").status_code == 404
