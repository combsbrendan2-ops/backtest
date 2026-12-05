"""No-lookahead tests: run automatically on EVERY registered strategy.

If a strategy's weights on day t change when future rows are added or
scrambled, it is using information it could not have had. That fails here.
"""
import pandas as pd
import pytest

from bt import strategies
from bt.engine.data import synthetic_market_data
from bt.engine.lookahead import assert_no_lookahead

DATA = synthetic_market_data(n_tickers=15, n_days=700, seed=3)


@pytest.mark.parametrize("name", sorted(strategies.REGISTRY))
def test_registered_strategy_has_no_lookahead(name):
    assert_no_lookahead(strategies.get(name), DATA)


class CheatingStrategy:
    """Buys whatever goes up TOMORROW. The test suite must catch this."""

    NAME = "cheater"
    PARAMS = {}

    @staticmethod
    def weights(data, params):
        tomorrow_up = data.close.shift(-1) > data.close
        return tomorrow_up.astype(float) / len(data.tickers)


def test_cheating_strategy_is_caught():
    with pytest.raises(AssertionError, match="lookahead"):
        assert_no_lookahead(CheatingStrategy, DATA)
