from core import db
from core.models import Deal, Listing


def make_listing(item_id="v1|1|0", price=100.0, shipping=5.0):
    return Listing(
        item_id=item_id, title="Seiko SKX007", price=price, currency="USD",
        condition="Pre-owned", url="https://ebay.com/itm/1", image_url=None,
        seller_username="seller", seller_feedback_score=100, shipping_cost=shipping,
    )


def test_first_sight_creates_listing_and_snapshot():
    conn = db.connect(":memory:")
    assert db.record_listing(conn, make_listing(), "watches", "Seiko SKX007") is True
    assert conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM price_snapshots").fetchone()[0] == 1


def test_unchanged_price_does_not_add_snapshot():
    conn = db.connect(":memory:")
    db.record_listing(conn, make_listing(), "watches")
    assert db.record_listing(conn, make_listing(), "watches") is False
    assert conn.execute("SELECT COUNT(*) FROM price_snapshots").fetchone()[0] == 1


def test_price_drop_adds_snapshot_and_updates_latest():
    conn = db.connect(":memory:")
    db.record_listing(conn, make_listing(price=100), "watches")
    db.record_listing(conn, make_listing(price=80), "watches")
    assert conn.execute("SELECT COUNT(*) FROM price_snapshots").fetchone()[0] == 2
    assert conn.execute("SELECT last_price FROM listings").fetchone()[0] == 80


def test_record_deal_is_idempotent():
    conn = db.connect(":memory:")
    listing = make_listing()
    db.record_listing(conn, listing, "watches")
    deal = Deal(listing, "watches", 300, 400, 40.0, 112.0, 120.0, 200.0)
    db.record_deal(conn, deal)
    db.record_deal(conn, deal)
    assert conn.execute("SELECT COUNT(*) FROM deals").fetchone()[0] == 1


def test_import_legacy_deals_backfills_once(tmp_path):
    import json
    log = tmp_path / "log.json"
    log.write_text(json.dumps([{
        "id": "v1|9|0", "category": "watches", "title": "Citizen Tsuyosa",
        "price": 65.0, "shipping_cost": 10.0, "landed_cost": 80.6,
        "estimated_value_low": 220, "estimated_value_high": 320,
        "net_profit_low": 96.9, "net_profit_high": 181.9, "discount_pct": 63.3,
        "url": "u", "date_found": "2026-09-01T00:00:00+00:00",
    }]))
    conn = db.connect(":memory:")
    assert db.import_legacy_deals(conn, str(log)) == 1
    assert db.import_legacy_deals(conn, str(log)) == 0
    assert conn.execute("SELECT COUNT(*) FROM deals").fetchone()[0] == 1
