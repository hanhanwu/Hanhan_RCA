"""The disputes backend, behind a port.

`requires_photo` and `parse_reason` are the domain's rules, so they live here
where they can be tested without a server.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Protocol, runtime_checkable


class DisputeReason(Enum):
    DAMAGED = "damaged"
    NOT_RECEIVED = "not_received"
    WRONG_ITEM = "wrong_item"


# What a customer might say, mapped to the reason it means. The agent passes
# its own wording through; this keeps the tool from being brittle about it.
_REASON_WORDS = {
    "damaged": DisputeReason.DAMAGED,
    "damage": DisputeReason.DAMAGED,
    "broken": DisputeReason.DAMAGED,
    "cracked": DisputeReason.DAMAGED,
    "smashed": DisputeReason.DAMAGED,
    "not_received": DisputeReason.NOT_RECEIVED,
    "not received": DisputeReason.NOT_RECEIVED,
    "missing": DisputeReason.NOT_RECEIVED,
    "never arrived": DisputeReason.NOT_RECEIVED,
    "wrong_item": DisputeReason.WRONG_ITEM,
    "wrong item": DisputeReason.WRONG_ITEM,
    "incorrect item": DisputeReason.WRONG_ITEM,
}


def parse_reason(text: str) -> DisputeReason | None:
    """The reason the customer gave, or None if it isn't one we can file."""
    return _REASON_WORDS.get(text.strip().lower())


def requires_photo(reason: DisputeReason) -> bool:
    """Whether this reason cannot be filed without a photo."""
    return reason is DisputeReason.DAMAGED


@dataclass(frozen=True)
class Dispute:
    id: str
    order_id: str
    customer_id: str
    reason: DisputeReason
    status: str
    refund_amount: float
    photo_url: str | None = None


@runtime_checkable
class DisputesService(Protocol):
    async def file(
        self,
        customer_id: str,
        order_id: str,
        reason: DisputeReason,
        refund_amount: float,
        photo_url: str | None = None,
    ) -> Dispute:
        """Open a dispute and return it."""
        ...

    async def find_for_order(self, customer_id: str, order_id: str) -> Dispute | None:
        """This customer's dispute on that order, if they have one."""
        ...


class DisputesAPI:
    """Your real disputes backend. Implement this against whatever you have.

    Every method raises until you do; development runs use `FakeDisputes`.
    """

    def __init__(self, base_url: str) -> None:
        raise NotImplementedError("Implement DisputesAPI against your disputes backend.")

    async def file(
        self,
        customer_id: str,
        order_id: str,
        reason: DisputeReason,
        refund_amount: float,
        photo_url: str | None = None,
    ) -> Dispute:
        raise NotImplementedError

    async def find_for_order(self, customer_id: str, order_id: str) -> Dispute | None:
        raise NotImplementedError


class FakeDisputes:
    """Runs the agent without a backend. One open dispute per order."""

    def __init__(self) -> None:
        self._disputes: dict[tuple[str, str], Dispute] = {}
        self._next_id = 1001

    async def file(
        self,
        customer_id: str,
        order_id: str,
        reason: DisputeReason,
        refund_amount: float,
        photo_url: str | None = None,
    ) -> Dispute:
        existing = self._disputes.get((customer_id, order_id))

        if existing is not None:
            return existing

        dispute = Dispute(
            id=f"D-{self._next_id}",
            order_id=order_id,
            customer_id=customer_id,
            reason=reason,
            status="under review",
            refund_amount=refund_amount,
            photo_url=photo_url,
        )

        self._next_id += 1
        self._disputes[(customer_id, order_id)] = dispute

        return dispute

    async def find_for_order(self, customer_id: str, order_id: str) -> Dispute | None:
        return self._disputes.get((customer_id, order_id))
