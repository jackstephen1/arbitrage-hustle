import pytest

from categories import watches_premium, watches_broad
from core import deal_finder
from core.deal_finder import resale_proceeds, score_listing
from core.models import Listing


def test_premium_fees_are_tiered():
    # $2,000 sale: 15% of $1,000 + 6.5% of $1,000 = $215, +$0.40, +$25 shipping
    assert watches_premium.net_proceeds(2000) == pytest.approx(2000 - 215 - 0.40 - 25)
    assert watches_premium.net_proceeds(500) == pytest.approx(500 - 75 - 0.40 - 25)


def test_default_proceeds_use_flat_fee_for_other_categories():
    assert resale_proceeds(400, watches_broad) == pytest.approx(400 * 0.85 - 9.5)


def test_premium_deal_profit_uses_tiered_fees():
    l = Listing("x", "Omega Seamaster", 1500, "USD", "Pre-owned", "u", None, "s", 500, 0.0)
    deal = score_listing(l, watches_premium, "watches_premium", estimate=(2400, 2800))
    assert deal is not None
    landed = 1500 * (1 + deal_finder.SALES_TAX_PCT)
    assert deal.net_profit_low == pytest.approx(watches_premium.net_proceeds(2400) - landed)


def test_adaptive_threshold_lets_well_supported_models_flag_at_smaller_discount():
    l = Listing("x", "Seiko SKX009", 330, "USD", "Pre-owned", "u", None, "s", 500, 0.0)
    est = (440, 460)  # ~19% under after tax: below 25%, above 15%
    assert score_listing(l, watches_broad, "watches_broad", estimate=est) is None
    assert score_listing(l, watches_broad, "watches_broad", estimate=est, min_discount=15.0) is not None
