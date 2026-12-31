"""Measures how often QA's readability check is wrong. Run by hand with `mise run eval qa`."""

import json
import os
from pathlib import Path

from qa import judge
from qa.inspection import reads_as
from qa.rendering import render


def main() -> None:
    gateway_key = Path(os.environ["GATEWAY_KEY_FILE"]).read_text().strip()
    ai = judge.client(os.environ["GATEWAY_URL"], gateway_key)
    cases = json.loads((Path(__file__).parent / "cases.json").read_text())
    print(f"Model: {judge.MODEL}")
    print(
        "QA: AI says what it reads in a picture of each drawing, without being told the\n"
        "  Character, and code compares the two. Each case is wrong 0 times if all is well.\n"
        "  A wrong approval puts a wrong Letter on the page."
    )
    for number, case in enumerate(cases["cases"], 1):
        png = render(case["drawing"])
        readings, wrong = [], 0
        for _ in range(cases["repeats"]):
            try:
                reading = judge.read(ai, png)
                wrong += (
                    reads_as(case["expected_character"], reading) is not case["approve"]
                )
            except RuntimeError as error:
                reading, wrong = str(error), wrong + 1
            readings.append(reading)
        expected = "approve" if case["approve"] else "reject"
        print(
            f"{number:2} {case['expected_character']!r}, expected to {expected}: "
            f"wrong {wrong} times in {cases['repeats']}, read {readings}"
        )


if __name__ == "__main__":
    main()
