"""Measures how often the hat's AI judge is wrong. Run by hand with `mise run eval hat`."""

import json
import os
from collections import Counter
from pathlib import Path
from uuid import uuid4

from hat import judge


def main() -> None:
    gateway_key = Path(os.environ["GATEWAY_KEY_FILE"]).read_text().strip()
    ai = judge.client(os.environ["GATEWAY_URL"], gateway_key)
    cases = json.loads((Path(__file__).parent / "letters.json").read_text())
    attempt_id = f"eval-hat-{uuid4().hex}"
    asked, wrong = Counter(), Counter()
    for case in cases["letters"]:
        drawn, expected = case["letter"], case["is_w"]
        for _ in range(cases["repeats"]):
            try:
                verdict = (
                    "yes" if judge.is_the_letter(ai, "W", drawn, attempt_id) else "no"
                )
            except ValueError as error:
                verdict = str(error)
            asked[drawn] += 1
            if verdict != ("yes" if expected else "no"):
                wrong[drawn] += 1
    print(f"Model: {judge.MODEL}")
    yes, no = (
        " and ".join(repr(c["letter"]) for c in cases["letters"] if c["is_w"] is is_w)
        for is_w in (True, False)
    )
    print(
        'Supplier: the hat draws a letter and asks AI "Is this the letter W?", and\n'
        "  draws again until the answer is yes. The letter drawn is the Letter.\n"
        f"Expected: yes for {yes}, no for {no}, so each is wrong 0 times.\n"
        "  A wrong yes puts a wrong Letter on the page. A wrong no only costs a draw."
    )
    for letter, total in asked.items():
        print(f"{letter!r}: wrong {wrong[letter]} times in {total}")


if __name__ == "__main__":
    main()
