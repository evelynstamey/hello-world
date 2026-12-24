import logging
import time
from collections.abc import Collection
from datetime import UTC
from datetime import datetime
from datetime import timedelta

from publisher.fulfilment import Fulfilment
from publisher.ledger import Ledger
from publisher.orders import positions
from publisher.orders import reason_to_close
from publisher.site import Site

log = logging.getLogger(__name__)


class Publisher:
    """Submit Orders from anywhere. `work_until_done` lets only one process work at a time."""

    def __init__(
        self,
        greeting: str,
        ledger: Ledger,
        fulfilment: Fulfilment,
        site: Site,
        order_age_limit: timedelta,
    ):
        self._positions = positions(greeting)
        self._ledger = ledger
        self._fulfilment = fulfilment
        self._site = site
        self._order_age_limit = order_age_limit

    def submit(self, only: Collection[int] | None = None) -> None:
        """Submit a Bulk Order, or one Order for each Position in `only`."""
        if unknown := set(only or ()) - {
            position.index for position in self._positions
        }:
            raise ValueError(f"No such Position: {sorted(unknown)}")
        self._ledger.submit(
            p for p in self._positions if only is None or p.index in only
        )

    def work_until_done(self, pause: float = 1) -> None:
        """Work until no Order is open, or stop at once if another process is working.

        Stopping is safe: the other process checks for open Orders again after it releases the
        lock, so it finds any Order that was submitted before this process tried to work.
        """
        while True:
            with self._ledger.work_lock() as locked:
                if not locked:
                    log.warning("Another process is working and will take every Order")
                    return
                while self.work():
                    time.sleep(pause)
            if not self._ledger.open_orders():
                return

    def work(self) -> int:
        """Take every open Order as far as it can go now. Returns how many are still open.

        Takes no lock, so outside tests call `work_until_done`.
        """
        letters = self._ledger.current_letters()
        self._site.publish(letters)  # in case a crash came before this
        for order in self._ledger.open_orders():
            try:
                reason = reason_to_close(
                    order, letters, self._order_age_limit, datetime.now(UTC)
                )
                if reason:
                    log.warning("Order %s is closed: %s", order.id, reason)
                    settled = self._fulfilment.close(order, reason)
                else:
                    settled = self._fulfilment.advance(order)
            except Exception:  # one Order's trouble must never reach another
                log.exception("Order %s is stuck and will be tried again", order.id)
                continue
            if settled:
                self._ledger.settle(order, settled)
                self._fulfilment.forget(order)
                letters = self._ledger.current_letters()
                self._site.publish(letters)
        return len(self._ledger.open_orders())
