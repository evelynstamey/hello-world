# A few deep modules in each part, with enforced layers

The earlier decisions separate the Publisher, QA and the Suppliers but say nothing about the code inside each part. Each one is built from a few modules that hide a lot behind a small interface, and import-linter fails the check when a layer is crossed. In the Publisher, `orders.py` holds the vocabulary and rules and imports no infrastructure. `fulfilment.py` hides LangGraph, `ledger.py` hides Postgres, `site.py` hides the published files and `clients.py` hides HTTP. These four never import each other. Only `publisher.py` combines them, and only `__main__.py` knows the configuration.

The Supplier's half of the Contract, `contract.serve`, is shared code. A Python Supplier is therefore one function, `make(attempt_id, feedback)`, instead of its own copy of the duplicate checks, waiting, timing and failure handling. It is optional, so a Supplier can still use any language and prove itself with the Contract tests.

## Considered Options

- **A folder for each layer, with repositories, services and data mappers:** familiar, but most of those files would only pass calls along.
- **An interface for every dependency:** only Suppliers and QA get one, because the tests replace them with fakes. Postgres does not, because the tests use a real one.
- **Each Supplier serves the Contract itself:** the purest separation, but the same code seven times.

## Consequences

- The Current Letter is found by a query for the newest Order, not stored, so it can never be out of date.
- The Publisher is tested through `submit`, `work` and the published files, so its modules can change without changing the tests.
- A bug in `contract.serve` reaches every Python Supplier at once.
- Only one process may run `work` at a time. Running more needs a lock on each Order. A Postgres lock enforces this: a second process stops at once, and the one already working takes any new Order.
