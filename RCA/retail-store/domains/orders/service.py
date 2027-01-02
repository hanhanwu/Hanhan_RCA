"""The orders backend, behind a port.

Which implementation runs is decided in config.py, so nothing here is baked
into the tools.
"""

from dataclasses import dataclass
from typing import Protocol, Sequence, runtime_checkable


@dataclass(frozen=True)
class Order:
    id: str
    customer_id: str
    item: str
    status: str
    expected_delivery: str
    total: float
    carrier: str | None = None
    tracking_number: str | None = None
    revision: int | None = None

    @property
    def revision_note(self):
        return f" Record revision {self.revision}." if self.revision is not None else ""

    @property
    def delivered(self) -> bool:
        return self.status == "delivered"


# runtime_checkable so the container can bind an implementation to this port.
@runtime_checkable
class OrdersService(Protocol):
    async def find(self, customer_id: str, order_id: str) -> Order | None:
        """This customer's order, or None if they have no such order.

        An order belonging to someone else must come back as None, exactly
        like one that doesn't exist.
        """
        ...

    async def list_for_customer(self, customer_id: str) -> Sequence[Order]:
        """Every order belonging to this customer."""
        ...


class OrdersAPI:
    """Your real orders backend. Implement this against whatever you have.

    Every method raises until you do; development runs use `FakeOrders`.
    """

    def __init__(self, base_url: str) -> None:
        raise NotImplementedError("Implement OrdersAPI against your orders backend.")

    async def find(self, customer_id: str, order_id: str) -> Order | None:
        raise NotImplementedError

    async def list_for_customer(self, customer_id: str) -> Sequence[Order]:
        raise NotImplementedError


# Sample data for the fake. It belongs to the demo customer, so a guest sees
# none of it until they sign in as them (any token whose `sub` is this id).
DEMO_CUSTOMER_ID = "demo-customer"

SAMPLE_ORDERS = {
    "1234": Order(
        id="1234",
        customer_id=DEMO_CUSTOMER_ID,
        item="ceramic table lamp",
        status="shipped",
        expected_delivery="Thursday",
        total=89.00,
        carrier="UPS",
        tracking_number="1Z999AA10123456784",
    ),
    "5678": Order(
        id="5678",
        customer_id=DEMO_CUSTOMER_ID,
        item="wool throw blanket",
        status="being packed",
        expected_delivery="next Monday",
        total=54.50,
    ),
    "9012": Order(
        id="9012",
        customer_id=DEMO_CUSTOMER_ID,
        item="espresso machine",
        status="delivered",
        expected_delivery="last Tuesday",
        total=249.00,
        carrier="FedEx",
        tracking_number="7712 3456 7890",
    ),
}


class FakeOrders:
    """Runs the agent without a backend."""

    def __init__(self, orders: dict[str, Order] | None = None) -> None:
        self._orders = dict(orders if orders is not None else SAMPLE_ORDERS)

    async def find(self, customer_id: str, order_id: str) -> Order | None:
        order = self._orders.get(order_id)

        if order is None or order.customer_id != customer_id:
            return None

        return order

    async def list_for_customer(self, customer_id: str) -> Sequence[Order]:
        return [order for order in self._orders.values() if order.customer_id == customer_id]
