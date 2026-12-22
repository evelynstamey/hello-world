import logging
from collections.abc import Collection

from publisher.fulfilment import Fulfilment
from publisher.ledger import Ledger
from publisher.orders import positions
from publisher.site import Site

log = logging.getLogger(__name__)


class Publisher:
    """Submit Orders from anywhere, but run `work` in one process at a time."""

    def __init__(
        self, greeting: str, ledger: Ledger, fulfilment: Fulfilment, site: Site
    ):
        self._positions = positions(greeting)
        self._ledger = ledger
        self._fulfilment = fulfilment
        self._site = site

    def submit(self, only: Collection[int] | None = None) -> None:
        """Submit a Bulk Order, or one Order for each Position in `only`."""
        if unknown := set(only or ()) - {
            position.index for position in self._positions
        }:
            raise ValueError(f"No such Position: {sorted(unknown)}")
        self._ledger.submit(
            p for p in self._positions if only is None or p.index in only
        )

    def work(self) -> int:
        """Take every open Order as far as it can go now. Returns how many are still open."""
        self._site.publish(
            self._ledger.current_letters()
        )  # in case a crash came before this
        for order in self._ledger.open_orders():
            try:
                settled = self._fulfilment.advance(order)
            except Exception:  # one Order's trouble must never reach another
                log.exception("Order %s is stuck and will be tried again", order.id)
                continue
            if settled:
                self._ledger.settle(order, settled)
                self._fulfilment.forget(order)
                self._site.publish(self._ledger.current_letters())
        return len(self._ledger.open_orders())
