import pytest

from domains.disputes.service import DisputeReason, DisputesAPI, FakeDisputes


def test_unconfigured_adapter_fails_explicitly() -> None:
    with pytest.raises(NotImplementedError):
        DisputesAPI("https://api.example.com")


@pytest.mark.asyncio
async def test_repeat_filing_preserves_original_dispute_for_customer():
    disputes = FakeDisputes()
    first = await disputes.file("customer", "9012", DisputeReason.WRONG_ITEM, 249)
    assert await disputes.file("customer", "9012", DisputeReason.NOT_RECEIVED, 10) == first
    assert await disputes.find_for_order("customer", "9012") == first
    assert await disputes.find_for_order("other", "9012") is None
