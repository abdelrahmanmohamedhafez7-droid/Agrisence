import pytest

def test_intentional_failure():
    assert 1 == 2, 'C02 deliberate failure: this status must reach the caller'
