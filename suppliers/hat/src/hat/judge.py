"""Asks AI whether a drawn letter is the one wanted. Hides the Anthropic SDK."""

import anthropic

MODEL = "claude-haiku-5-5"


def client(gateway_url: str, gateway_key: str) -> anthropic.Anthropic:
    """The SDK, pointed at the AI Gateway."""
    return anthropic.Anthropic(base_url=gateway_url, api_key=gateway_key)


def is_the_letter(
    ai: anthropic.Anthropic, character: str, letter: str, attempt_id: str
) -> bool:
    """One AI call. Raises on an answer that is neither yes nor no."""
    answer = ai.messages.create(
        model=MODEL,
        max_tokens=10,
        # One word needs no thinking, which would cost more and could use up max_tokens.
        thinking={"type": "disabled"},
        system="Answer with one word: yes or no.",
        messages=[
            {"role": "user", "content": f"Is this the letter {character}?\n\n{letter}"}
        ],
        extra_headers={"Order-Attempt-Id": attempt_id},
    )
    text = "".join(block.text for block in answer.content if block.type == "text")
    match text.strip().lower().rstrip(".!"):
        case "yes":
            return True
        case "no":
            return False
        case _:
            raise ValueError(f"AI answered neither yes nor no, but {text!r}")
