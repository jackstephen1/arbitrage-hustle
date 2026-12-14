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


def test_parts_listings_from_first_broad_run_are_junk():
    for t in ("Tissot T120807A Replacement Watch Links 5 Pieces Silver",
              "Seiko Bullhead Automatic 6138-0040 Case / Caseback Spare"):
        assert is_junk_listing(make(t, 100)), t
    # legitimate titles that share words with the junk list
    assert not is_junk_listing(make("Seiko 5 Automatic Tool Watch Link Style Black Dial", 150))


def test_dimensions_are_not_model_numbers():
    from core.valuation import extract_model_key
    assert extract_model_key("Cartier Must Tank 23x30mm Cream Dial") != "cartier:23x30"


def test_plated_is_a_soft_flag():
    from core.condition import scan
    assert "plated, not solid metal" in scan("Cartier 18k Gold Plated Tank")[1]


def test_email_leaves_out_suspiciously_cheap_deals(monkeypatch):
    from core import deal_finder
    from core.models import Deal
    sent = []
    monkeypatch.setenv("ALERT_EMAIL_TO", "a@b.c"); monkeypatch.setenv("ALERT_EMAIL_FROM", "a@b.c")
    monkeypatch.setenv("SMTP_HOST", "h"); monkeypatch.setenv("SMTP_USER", "u"); monkeypatch.setenv("SMTP_PASS", "p")
    monkeypatch.setattr(deal_finder.smtplib, "SMTP_SSL", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("stop")))
    monkeypatch.setattr(deal_finder, "build_email_html", lambda d: sent.append([x.listing.item_id for x in d]) or "")
    good = Deal(make("Seiko SKX007", 300), "watches", 450, 500, 30.0, 320, 50, 90)
    bad = Deal(make("Tissot links", 100), "watches", 450, 500, 80.0, 110, 250, 300)
    bad.listing.item_id = "bad"
    try:
        deal_finder.send_email([good, bad])
    except RuntimeError:
        pass
    assert sent == [["x"]]
