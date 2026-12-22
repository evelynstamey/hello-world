# Publish each Letter independently

Each Order is for one Letter in one Position, and the Publisher publishes that Letter as soon as QA approves it. A Bulk Order is one Order for each Position, submitted together but handled separately. Letters do not depend on each other, so waiting for all of them would protect nothing, and "d", which works only at night, would delay the rest every day.

## Considered Options

- **Publish a Bulk Order only when every Position is settled:** gives one daily moment of change, but the slowest Supplier sets the pace and one that never answers stops the page updating. This was the earlier design. It called the published set an "Edition", but Replacement Orders and failures already mixed Letters from different Orders.

## Consequences

- Visitors can see Letters from different days side by side.
- A failed Order needs no fallback step, because the Current Letter stays.
- The static files are rebuilt up to once per Position each day instead of once in total, and rebuilds must run one at a time.
- A new Greeting still waits until every Position has a Current Letter.
- There is no record of the whole page on a given day. If that is ever wanted, log each rebuild.
- If Letters ever need to match each other, such as sharing a daily color palette, this decision must be revisited.
