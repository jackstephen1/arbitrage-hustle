import pytest

from core import db
from core.models import Listing
from core.valuation import CompsIndex, extract_model_key


@pytest.mark.parametrize("title,key", [
    ("Seiko SKX009K 7S26-0020 Pepsi Automatic Diver", "seiko:skx009"),
    ("Citizen NJ0151-88M Tsuyosa 40mm Blue Dial", "citizen:nj0151"),
    ("Tissot PRX Powermatic 80 T137.407.11.041.00", "tissot:t137407"),
    ("Seiko 6309-7049 vintage turtle", "seiko:6309-7049"),
    ("Casio G-Shock DW-5600E-1V 200m", "casio:dw5600"),
    ("Orient Bambino Classic Men Automatic 40mm", None),
])
def test_model_key_extraction(title, key):
    assert extract_model_key(title) == key


def make(i, price, title="Seiko SKX009K Pepsi Diver", condition="Pre-owned", ship=0.0):
    return Listing(i, title, price, "USD", condition, "u", None, "s", 100, ship)


def test_estimate_needs_enough_comparables():
    idx = CompsIndex()
    for i in range(3):
        idx.add(make(f"c{i}", 400))
    assert idx.estimate(make("x", 200)) is None


def test_estimate_uses_other_listings_and_asking_haircut():
    idx = CompsIndex()
    for i, p in enumerate([400, 420, 440, 460, 480]):
        idx.add(make(f"c{i}", p))
    target = make("x", 200)
    idx.add(target)  # the listing itself must not price itself
    low, high = idx.estimate(target)
    assert 0 < low <= high
    assert high == pytest.approx(440 * 0.90, abs=1)  # median of the five others


def test_new_and_used_are_not_mixed():
    idx = CompsIndex()
    for i in range(5):
        idx.add(make(f"n{i}", 700, condition="New with box and papers"))
    assert idx.estimate(make("u", 300, condition="Pre-owned")) is None


def test_prune_removes_stale_listings_but_keeps_deals():
    conn = db.connect(":memory:")
    for iid in ("old", "olddeal", "fresh"):
        db.record_listing(conn, make(iid, 100), "watches")
    conn.execute("UPDATE listings SET last_seen='2020-01-01T00:00:00+00:00' WHERE item_id IN ('old','olddeal')")
    conn.execute("""INSERT INTO deals (source,item_id,found_at,estimated_low,estimated_high,landed_cost,
                    net_profit_low,net_profit_high,discount_pct) VALUES ('ebay','olddeal','x',1,2,1,1,1,1)""")
    assert db.prune(conn) == 1
    ids = {r[0] for r in conn.execute("SELECT item_id FROM listings")}
    assert ids == {"olddeal", "fresh"}
    assert conn.execute("SELECT COUNT(*) FROM price_snapshots WHERE item_id='old'").fetchone()[0] == 0


@pytest.mark.parametrize("title,key", [
    ("Omega Seamaster Planet Ocean 2254.50.00 Automatic 42mm", "omega:2254.50"),
    ("Omega Speedmaster 311.30.42.30.01.005 Moonwatch", "omega:311.30.42.30.01"),
    ("Tudor Black Bay 58 79030N Navy Blue", "tudor:79030"),
    ("Tudor Pelagos M25600TN-0001 Titanium", "tudor:25600"),
    ("TAG Heuer Aquaracer WAY201B Quartz", "tag heuer:way201"),
])
def test_premium_brand_keys(title, key):
    assert extract_model_key(title) == key


def test_comp_count_excludes_the_listing_itself():
    idx = CompsIndex()
    for i in range(3):
        idx.add(make(f"c{i}", 400))
    me = make("me", 200)
    idx.add(me)
    assert idx.comp_count(me) == 3
