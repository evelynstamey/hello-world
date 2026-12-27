"""Sends AI calls to Anthropic with the AI key. Hides HTTP."""

from dataclasses import dataclass
from typing import Any

import httpx

from gateway.calls import Refused

# The rest of Anthropic's headers describe the workspace, which every caller shares.
_RELAYED = ("request-id", "retry-after", "x-should-retry")


@dataclass(frozen=True)
class Answer:
    """What Anthropic answered, without anything that no caller may see."""

    status: int
    content: bytes
    headers: dict[str, str]


class Forwarding:
    def __init__(self, url: str, ai_key: str):
        self._ai_key = ai_key
        # As long as the SDK waits by default. No proxy from the environment gets the AI key.
        self._client = httpx.AsyncClient(base_url=url, timeout=600, trust_env=False)

    async def send(self, request: dict[str, Any], version: str) -> Answer:
        try:
            response = await self._client.post(
                "/v1/messages",
                json=request,
                headers={
                    "authorization": f"Bearer {self._ai_key}",
                    "anthropic-version": version,
                },
            )
        except (httpx.ReadTimeout, httpx.WriteTimeout):
            # Anthropic may have done the work, so sending it again could pay twice.
            raise Refused(
                504, "timeout_error", "Anthropic did not answer in time", retry=False
            ) from None
        except httpx.TransportError:
            raise Refused(502, "api_error", "Anthropic could not be reached") from None
        return Answer(
            response.status_code,
            response.content.replace(self._ai_key.encode(), b"[AI key]"),
            {
                name: response.headers[name]
                for name in _RELAYED
                if name in response.headers
            },
        )

    async def close(self) -> None:
        await self._client.aclose()
