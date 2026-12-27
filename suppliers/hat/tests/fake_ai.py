"""The end-to-end test's fake AI, for the hat."""

AI_CALLS_PER_LETTER = 1  # one draw, which the judge accepts


def answer(request) -> str | None:
    question = request["messages"][-1]["content"]
    return "yes" if question.startswith("Is this the letter") else None
