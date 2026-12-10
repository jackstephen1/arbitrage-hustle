"""End-to-end test of the scanner loop with a fake eBay client (no network)."""
import os

from core import db, deal_finder
from core.models import Listing


class FakeClient:
    def search(self, query, category_id=None, **kw):
        if query != "Seiko SKX007":
            return []
        mk = lambda i, p: Listing(
            item_id=f"v1|{i}|0", title="Seiko SKX007 Diver", price=p, currency="USD",
            condition="Pre-owned", url="u", image_url=None, seller_username="s",
            seller_feedback_score=300, shipping_cost=10.0,
        )
        return [mk(1, 140), mk(2, 420)]

    def get_item_details(self, item_id):
        return "Seiko", "Wristwatch", ""

    def get_item_brand(self, item_id):
        return "Seiko"


def test_run_records_everything_and_flags_only_the_deal(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    os.makedirs("docs")
    monkeypatch.setenv("ARBITRAGE_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr(deal_finder, "EbayClient", FakeClient)
    monkeypatch.setattr(deal_finder, "ENABLED_CATEGORIES", ["watches"])

    deals = deal_finder.run()
    assert [d.listing.item_id for d in deals] == ["v1|1|0"]

    conn = db.connect(str(tmp_path / "t.db"))
    assert conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM deals").fetchone()[0] == 1
    scan = conn.execute("SELECT * FROM scans").fetchone()
    assert scan["listings_seen"] == 2 and scan["deals_found"] == 1 and scan["finished_at"]
