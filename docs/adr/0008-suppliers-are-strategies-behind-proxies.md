# Suppliers are Strategies, reached through Proxies

Suppliers follow two design patterns, and changes to them must keep both. The names mean what the Refactoring Guru catalog says they mean: [Strategy](https://refactoring.guru/design-patterns/strategy), a behavioral pattern, and [Proxy](https://refactoring.guru/design-patterns/proxy), a structural one.

**Strategy** makes Suppliers interchangeable within one Supplier Seat. Each Supplier is a different method of making Letters, and the Publisher uses all of them in the same way.

| Role in the pattern | In the Corporation |
|---|---|
| Strategy interface | `Supplier` in `orders.py` |
| Concrete strategies | The Suppliers, including the Stand-ins |
| Context | `Fulfilment`, which never knows a Supplier's method |
| Client, which chooses the strategy | `__main__.py`, which reads `suppliers.toml` |

**Proxy** hides the distance to them. Each Supplier runs in its own container, so `HttpSupplier` in `clients.py` represents it inside the Publisher. The catalog calls this a remote proxy. It implements `Supplier`, sends each call over HTTP as the Contract describes, and turns every failure to reach the Supplier into `SupplierFailed`.

## Rules

- `Fulfilment` depends only on `Supplier`. It never imports `clients.py`, and never branches on a Supplier's name or Character.
- A new Supplier needs no new class or branch in the Publisher. Its method stays behind the Contract.
- `HttpSupplier` only carries calls. It does not judge a delivery, start another Order Attempt or enforce the time limit, because those belong to QA and `Fulfilment`.

import-linter enforces the import rule, and Pyright checks that `HttpSupplier` fits `Supplier`. The other rules are checked in review.

## Considered Options

- **Strategy alone, with each Supplier's code inside the Publisher:** simpler, but it ends the isolation between Suppliers and ties them all to Python.
- **HTTP calls made directly in `Fulfilment`:** one class fewer, but it mixes the rules for an Order with network failures, and the tests could no longer replace a Supplier with a simple fake.
- **Suppliers that notify the Publisher when a Letter is ready:** closer to the catalog's Mediator pattern. It needs a Publisher that is always running and a route to it from every Supplier, and lost notifications would still need a time limit.

## Consequences

- Swapping a Supplier changes `suppliers.toml` and nothing in the Publisher.
- The tests use fake Suppliers that implement `Supplier` directly, with no Proxy and no network.
- The Proxy does not have exactly the same interface as the service behind it, as the catalog's version does. The Publisher sees `Supplier`, and the Supplier's container sees the Contract's web requests.
