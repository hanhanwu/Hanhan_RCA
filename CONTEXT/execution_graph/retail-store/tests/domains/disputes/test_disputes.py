"""Tests for the disputes domain.

A placeholder: all that can be said about DisputesAPI is that it still raises.
Replace it with tests for your adapter and your domain rules once you write
them. Nothing here calls a model.
"""

import pytest

from domains.disputes.service import DisputesAPI


def test_that_the_disputes_backend_is_not_implemented_yet() -> None:
    with pytest.raises(NotImplementedError):
        DisputesAPI("https://api.example.com")
