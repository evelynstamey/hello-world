# Give production and development separate AI spending limits

The AI Budget of $30 a month is divided between two workspaces in the Claude Console: $10 for production, and $20 for development and evals. Each workspace has its own key and its own monthly spend limit, which Anthropic enforces.

Until now, only the AI Gateway was to enforce the $30, and it can count only the calls that pass through it. The Owner runs development and evals by hand on the laptop, and no document said how those calls were counted. A faulty eval could spend all the prepaid credits. The server's AI Gateway would still show money left, but every AI call in production would fail.

The laptop runs its own AI Gateway, as it runs its own copy of everything else. That one holds the development key, and the server's holds the production key. Each still records costs and enforces the limit for each Supplier. The workspace limits work even if an AI Gateway has a bug.

The $10 is about four times what [design.md](../design.md#monthly-budget-50) expects a month of production to cost. Anthropic's documentation was checked in December 2026.

## Considered Options

- **One workspace with a $30 limit:** Anthropic would enforce the total, but a faulty eval could still spend production's share.
- **One AI Gateway on the server for both:** keeps one count, but the laptop would need a route to it, and a bug in it could still spend everything.
- **Limits in the two AI Gateways alone:** needs no workspaces, but only our own code would enforce the $30.
- **Two Claude Console organizations:** the only way we found to give production its own credits. It is one more account and balance to look after, and can be added later.

## Consequences

- Both workspaces spend the same prepaid credits, and a limit does not reserve any. Before running evals, check that the balance covers what both may still spend that month, which is $30 at most. With less, a faulty eval can still stop production. Automatic reload stays off.
- The two limits must never add up to more than the AI Budget. Money left in one is not available to the other unless the Owner changes both. If hosting needs part of the $30, as [ADR 0014](0014-stay-on-2-gib-until-measured.md) allows, lower these limits first.
- When a workspace reaches its limit, its AI calls fail until the next month starts in UTC, or until the Owner raises the limit. In production, open Orders then follow [ADR 0010](0010-open-orders-have-an-age-limit.md), and the Published Greeting stays up.
- Anthropic reports a spent workspace limit as error 400, which normally means a faulty request. The AI Gateway must recognize it as a spent limit.
- We found nothing that says how quickly a limit takes effect, so a burst of calls might pass it by a little.
- Create both workspaces instead of using the default one, where a limit might not count all usage. Limit each key to its own workspace, because a key for the whole organization could spend from either.
- The production key is kept as [ADR 0012](0012-deploy-from-the-laptop-with-secrets-on-the-server.md) says. The development key stays in `secrets/` on the laptop and never goes to the server.
- Someone who steals a key is held to its workspace's limit. The Owner's kill switch must disable the right key, so name each key after its workspace.
