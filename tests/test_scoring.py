from core.deal_finder import score_listing, is_junk_listing
from core.models import Listing
from categories import watches


def make(title, price, shipping=0.0, feedback=500, condition="Pre-owned"):
    return Listing(
        item_id="x", title=title, price=price, currency="USD", condition=condition,
        url="u", image_url=None, seller_username="s", seller_feedback_score=feedback,
        shipping_cost=shipping,
    )


def test_cheap_known_model_is_flagged_with_positive_profit():
    deal = score_listing(make("Seiko SKX007 Diver", 150, 10), watches, "watches")
    assert deal is not None
    assert deal.net_profit_low > 0
    assert deal.discount_pct >= watches.MIN_DISCOUNT_PCT


def test_full_price_listing_is_not_a_deal():
    assert score_listing(make("Seiko SKX007 Diver", 400, 10), watches, "watches") is None


def test_unknown_model_is_skipped():
    assert score_listing(make("Mystery Brand Watch", 10), watches, "watches") is None


def test_junk_phrases_and_conditions_rejected():
    assert is_junk_listing(make("Seiko SKX007 for parts", 50))
    assert is_junk_listing(make("Seiko SKX007", 50, condition="For parts or not working"))
    assert is_junk_listing(make("Seiko SKX007", 50, feedback=1))


def test_traska_meteorite_matches_before_venturer():
    assert watches.estimate_value(make("Traska Venturer GMT Dark Meteorite", 900)) == (1000, 1300)
    assert watches.estimate_value(make("Traska Venturer GMT Blue", 500)) == (650, 750)


def test_accessory_titles_are_junk_but_watch_on_bracelet_is_not():
    assert is_junk_listing(make("Bulova Lunar Pilot Bracelet", 75))
    assert is_junk_listing(make("Seiko 5 Replacement Strap", 20))
    assert not is_junk_listing(make("Seiko 5 SKX007 Automatic Diver on Bracelet Watch", 150))
