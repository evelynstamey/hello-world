# The Publisher makes the Order Attempt ID

The Publisher makes a unique ID for each Order Attempt, saves it, and only then sends it to the Supplier in the request that starts the work. The Supplier sends the same ID to the AI Gateway with each AI call, and ignores a second request to start an Order Attempt that it already knows.

This solves two problems. The AI Gateway knows which Supplier called, but "l" can have three Orders open at once, so only the ID can tell their costs apart. And a Publisher that stopped after starting an Order Attempt, but before saving the Supplier's answer, used to start another one and pay for the work twice.

## Considered Options

- **The Supplier makes the ID and returns it:** the earlier design. The ID is lost if the Publisher stops before saving it, so the duplicate cannot be recognized.
- **Use the Order's number:** simpler, but one Order can have several Order Attempts, and the numbers start again when the database is recreated.

## Consequences

- The Publisher assigns the ID in a step of its own, because LangGraph saves progress only between steps.
- The Publisher keeps the ID of every Order Attempt with its Order, including the failed ones, so their cost can be counted too.
- The Contract tests check that a Supplier ignores a duplicate. They cannot check that it sends the ID to the AI Gateway, so the AI Gateway must refuse calls without one.
- The AI Gateway measures what each Supplier spends in total, but how that divides between Order Attempts depends on the Supplier sending the right ID.
- A Supplier that keeps its Order Attempts in memory forgets them when it restarts, so a duplicate after that does the work again. The cost still goes to the same ID.
