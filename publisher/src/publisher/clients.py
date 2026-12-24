"""Reaches the Suppliers and QA over HTTP."""

from dataclasses import dataclass
from dataclasses import field

import httpx

from contract import InspectionRequest
from contract import OrderAttemptRequest
from contract import Verdict
from publisher.orders import SupplierFailed


@dataclass(frozen=True)
class HttpSupplier:
    name: str
    url: str
    time_limit: float
    client: httpx.Client = field(default_factory=lambda: httpx.Client(timeout=10))

    def start(self, attempt_id: str, feedback: str | None) -> None:
        request = OrderAttemptRequest(id=attempt_id, feedback=feedback)
        self._call("POST", "", request.model_dump())

    def collect(self, attempt_id: str) -> object | None:
        response = self._call("GET", f"/{attempt_id}")
        try:
            result = response.json()
        except ValueError:
            result = None
        match result:
            case {"state": "working"}:
                return None
            case {"state": "delivered", "delivery": delivery} if delivery is not None:
                return delivery
            case {"state": "failed", "reason": reason}:
                raise SupplierFailed(str(reason))
            case _:
                raise SupplierFailed(
                    "Supplier sent a result that is not in the Contract"
                )

    def _call(self, method: str, path: str, json: object = None) -> httpx.Response:
        try:
            return self.client.request(
                method, f"{self.url}/order-attempts{path}", json=json
            ).raise_for_status()
        except httpx.HTTPError as error:
            raise SupplierFailed(f"Supplier could not be reached: {error}") from error


@dataclass(frozen=True)
class HttpQA:
    url: str
    client: httpx.Client = field(default_factory=lambda: httpx.Client(timeout=30))

    def __call__(self, character: str, delivery: object) -> Verdict:
        request = InspectionRequest(character=character, delivery=delivery)
        response = self.client.post(
            f"{self.url}/inspections", json=request.model_dump()
        )
        return Verdict.model_validate(response.raise_for_status().json())
