import logging
import time
from collections.abc import Collection
from collections.abc import Sequence
from datetime import UTC
from datetime import datetime
from datetime import timedelta

from publisher.fulfilment import Fulfilment
from publisher.ledger import Ledger
from publisher.orders import CostOf
from publisher.orders import Letter
from publisher.orders import Order
from publisher.orders import positions
from publisher.orders import reason_to_close
from publisher.site import Site

log = logging.getLogger(__name__)

_PUBLISH_AGAIN_AFTER = 60  # seconds
_ASK_AGAIN_AFTER = 60  # seconds, after the AI Gateway fails to answer


class Publisher:
    """Submit Orders from anywhere. `work_until_done` lets only one process work at a time."""

    def __init__(
        self,
        greeting: str,
        ledger: Ledger,
        fulfilment: Fulfilment,
        site: Site,
        cost_of: CostOf,
        order_age_limit: timedelta,
    ):
        self._positions = positions(greeting)
        self._ledger = ledger
        self._fulfilment = fulfilment
        self._site = site
        self._order_age_limit = order_age_limit
        self._cost_of = cost_of
        self._publish_after = 0.0
        self._ask_after = 0.0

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

        Raises if the Published Greeting is still out of date at the end. The next call publishes it.
        """
        while True:
            with self._ledger.work_lock() as locked:
                if not locked:
                    log.warning("Another process is working and will take every Order")
                    return
                while self.work():
                    time.sleep(pause)
                published = self._publish(self._ledger.current_letters(), now=True)
            if not self._ledger.open_orders():
                if not published:
                    raise RuntimeError("The Published Greeting is out of date")
                return

    def work(self) -> int:
        """Take every open Order as far as it can go now. Returns how many are still open.

        Takes no lock, so outside tests call `work_until_done`.
        """
        letters = self._ledger.current_letters()
        self._publish(letters)  # in case a crash or a failure came before this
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
                self._publish(letters)
        still_open = self._ledger.open_orders()
        self._ask_costs(still_open)
        return len(still_open)

    def _ask_costs(self, open_orders: Sequence[Order]) -> None:
        """Ask what the ended Order Attempts cost. A failure waits and stops no Order."""
        for order in open_orders:
            try:
                self._ledger.note_ended(order, self._fulfilment.ended(order))
            except Exception:
                log.exception("Order %s has Order Attempts to price later", order.id)
        if time.monotonic() < self._ask_after:
            return
        try:
            for attempt_id in self._ledger.costs_due():
                self._ledger.save_cost(attempt_id, self._cost_of(attempt_id))
        except Exception:
            log.warning("The costs will be asked again later", exc_info=True)
            self._ask_after = time.monotonic() + _ASK_AGAIN_AFTER

    def _publish(self, letters: Sequence[Letter], now: bool = False) -> bool:
        """Returns whether it worked. A failure must not stop work on the Orders.

        After a failure it waits before it tries again, unless told to try `now`.
        """
        if not now and time.monotonic() < self._publish_after:
            return False
        try:
            self._site.publish(letters)
        except Exception:
            log.exception("The Greeting was not published and will be tried again")
            self._publish_after = time.monotonic() + _PUBLISH_AGAIN_AFTER
            return False
        return True
