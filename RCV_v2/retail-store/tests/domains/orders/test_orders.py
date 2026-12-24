import pytest

from domains.orders.service import DEMO_CUSTOMER_ID, FakeOrders, OrdersAPI


def test_unconfigured_adapter_fails_explicitly() -> None:
    with pytest.raises(NotImplementedError):
        OrdersAPI("https://api.example.com")


@pytest.mark.asyncio
async def test_orders_are_scoped_to_customer():
    orders = FakeOrders()
    order = await orders.find(DEMO_CUSTOMER_ID, "1234")
    assert order is not None
    assert order in await orders.list_for_customer(DEMO_CUSTOMER_ID)
    assert await orders.find("other", "1234") is None
    assert await orders.list_for_customer("other") == []
