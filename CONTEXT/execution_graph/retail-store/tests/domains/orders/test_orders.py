"""Tests for the orders domain.

A placeholder: all that can be said about OrdersAPI is that it still raises.
Replace it with tests for your adapter and your domain rules once you write
them. Nothing here calls a model.
"""

import pytest

from domains.orders.service import OrdersAPI


def test_that_the_orders_backend_is_not_implemented_yet() -> None:
    with pytest.raises(NotImplementedError):
        OrdersAPI("https://api.example.com")
