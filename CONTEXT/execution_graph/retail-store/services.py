"""Your services: tools read them from here, and config.py fills them in.

A test swaps them with one `use()` call.
"""

from dataclasses import dataclass

from domains.disputes.service import DisputesService
from domains.orders.service import OrdersService


@dataclass(frozen=True)
class Services:
    orders: OrdersService
    disputes: DisputesService


_installed: Services | None = None


def use(services: Services) -> None:
    """Install the services this process runs with. Called from config.py."""
    global _installed
    _installed = services


def installed() -> Services:
    if _installed is None:
        raise RuntimeError(
            "No services are installed. create_server() in config.py does this; "
            "a test should call services.use(...) with its own implementations."
        )

    return _installed


def orders() -> OrdersService:
    return installed().orders


def disputes() -> DisputesService:
    return installed().disputes
