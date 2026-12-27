# Write our own AI Gateway

The AI Gateway is a small service of our own, in `gateway/`. It takes the Messages API requests that the Anthropic SDK sends, adds the AI key, forwards them to Anthropic and records what each one cost.

- **Callers:** each Supplier Seat that uses AI has its own Gateway key, as do QA and the Publisher. The caller's SDK sends it where an AI key would go. The Order Attempt ID travels beside it in a header of our own.
- **Limits:** each caller has a limit in dollars for each day, which starts again at midnight UTC. It is $0.03 in production and $1 in development, and each limit is a setting. With nine callers, which is the most there can be, production could spend at most $8.37 in 31 days, within the $10 of [ADR 0015](0015-separate-ai-limits-for-production-and-development.md).
- **A spent limit:** the AI Gateway refuses the call with one error for a spent limit, whether the caller's or the workspace's, and tells the SDK not to send it again. Callers treat it as an ordinary failure, so [the failure rules](../design.md#when-things-go-wrong) apply and the Contract does not change.
- **Records:** the AI Gateway has its own database in the Corporation's Postgres, with its own user and password, which cannot read the Publisher's tables. It records the caller, Order Attempt ID, model, tokens and cost of each call.
- **Costs of an Order Attempt:** when one ends, the Publisher asks the AI Gateway over HTTP what that ID cost, and saves the answer with it.

## Considered Options

- **Run an existing gateway, such as LiteLLM:** less code to write, but a large third-party program would hold the AI key. LiteLLM's production guide suggested starting load tests with 4 GiB of memory for each worker, and the server has 2 GiB ([ADR 0014](0014-stay-on-2-gib-until-measured.md)). We did not measure it.
- **Know the caller by its network, or by the name it gives:** neither needs a key. The first depends on Compose addresses, and with the second any caller can spend another's limit.
- **A monthly limit for each caller:** matches the AI Budget, but a faulty loop could use up a caller's month in an hour.
- **A Supplier that answers "ask me later":** the Order would wait for midnight instead of failing, but every Supplier would have to pass a changed Contract for a rare case.
- **The Publisher reading the AI Gateway's tables, or a SQLite file for the AI Gateway:** the first ties the two parts to each other's tables. The second keeps costs out of Postgres, where [design.md](../design.md#how-it-works) puts them.

## Consequences

- We keep a table of model prices, because the cost of a call is worked out from its tokens. A wrong price makes the limits and the records wrong.
- The AI Gateway supports only what the callers need, which is Messages requests without streaming, to the models in that table. It refuses anything else.
- A caller can pass its limit by a little, because a call's cost is known only after it returns. The AI Gateway caps the length of each answer.
- A spent limit can use up every Order Attempt of an Order within moments. These cost nothing, but they are counted.
- A Provenance Record shows what the Supplier spent. QA's and the Publisher's calls count against their own limits and are not shown. Showing QA's would mean sending QA the Order Attempt ID.
- Code that can read a Gateway key can spend that caller's limit, so AI-written code must run without one.
- A caller can learn only its own spending. Only the Publisher may ask what an Order Attempt cost.
- The Publisher still connects to Postgres as its administrator, so it could read the AI Gateway's database. Only the other direction is closed.
- The AI Gateway joins the network of every Supplier Seat that uses AI, the database's network and one with a route to the internet. It must pass nothing from one Supplier to another.
