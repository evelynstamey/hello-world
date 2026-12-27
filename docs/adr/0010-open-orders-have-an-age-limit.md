# Open Orders have an age limit, and a newer Letter closes them

The Publisher closes an open Order without a Letter in two cases: the Order passes its age limit, or its Position gets a Current Letter from a newer Order. A closed Order counts as failed, so the Current Letter stays.

Without this, an Order can stay open with no limit. When QA cannot answer, the Publisher keeps the Letter and asks again, which is right for a short outage. From week 3 QA uses AI, so a spent AI Budget is also an outage, and it can last for weeks. Each Bulk Order would add up to ten open Orders, and all of them would start again, and spend, on the day the AI Budget returned.

The age limit is one day, set as `order_age_limit` in `suppliers.toml`. One day always includes a night, which "d" needs, and the next Bulk Order arrives as the limit passes.

The same outage stops the AI that decides whether to start another Order Attempt. In that case the Publisher gives up and the Order fails. QA has already rejected the Letter, so waiting would protect nothing, and another Order Attempt would need the same AI Budget.

## Considered Options

- **Fail the Order as soon as QA cannot answer:** simpler, but a restart of QA would throw away good Letters that are already paid for.
- **Limit how many times the Publisher asks QA:** the limit would depend on how often the Publisher runs, not on how long the Order has waited.
- **An age limit alone:** enough to stop the pile-up, but an older Order could still spend on a Letter that can never be shown.
- **Close older Orders when a newer one is submitted:** closes them sooner, but if the newer Order fails, a good Letter from the older one is lost.

## Consequences

- The Publisher works on the newest Orders first, and checks both rules before it does anything else with an Order. After an outage, old work is closed before it costs more.
- An Order that passes its age limit loses its Letter, even if only QA's answer was missing.
- The Publisher keeps the ID of an unfinished Order Attempt when it closes the Order, so its cost can still be counted ([ADR 0009](0009-publisher-makes-the-order-attempt-id.md)).
- The Contract has no request to cancel, so a Supplier may finish work that nobody collects. Its own limits stop it.
- The limits are checked only while `work` runs. Orders left from before a long stop are closed when it next runs.
- The time limit of every Supplier must be shorter than the age limit, or the Order ends first.
