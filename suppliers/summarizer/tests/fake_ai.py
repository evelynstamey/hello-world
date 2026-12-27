"""The end-to-end test's fake AI, for the summarizer."""

AI_CALLS_PER_LETTER = 1


def answer(request) -> str | None:
    if "Wikipedia" not in request.get("system", ""):
        return None
    # The first letter of the page, which shows that the page reached the AI call.
    return request["messages"][0]["content"][0]
