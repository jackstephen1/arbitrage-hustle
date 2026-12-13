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


def test_broad_category_flags_underpriced_listing_using_comparables(tmp_path, monkeypatch):
    from categories import watches_broad

    class BroadClient(FakeClient):
        def search(self, query, category_id=None, **kw):
            mk = lambda i, p: Listing(
                item_id=f"v1|{i}|0", title="Seiko SKX009K Pepsi Diver", price=p, currency="USD",
                condition="Pre-owned", url="u", image_url=None, seller_username="s",
                seller_feedback_score=300, shipping_cost=0.0,
            )
            return [mk(i, 400 + i * 10) for i in range(1, 7)] + [mk(99, 150)]

    monkeypatch.chdir(tmp_path)
    os.makedirs("docs")
    monkeypatch.setenv("ARBITRAGE_DB", str(tmp_path / "b.db"))
    monkeypatch.setattr(deal_finder, "EbayClient", BroadClient)
    monkeypatch.setattr(deal_finder, "ENABLED_CATEGORIES", ["watches_broad"])
    monkeypatch.setattr(watches_broad, "SEARCH_TERMS", ["anything"])

    deals = deal_finder.run()
    assert [d.listing.item_id for d in deals] == ["v1|99|0"]
    assert "seiko:skx009" in deals[0].notes
    conn = db.connect(str(tmp_path / "b.db"))
    assert "comparable listings" in conn.execute("SELECT basis FROM deals").fetchone()[0]


def test_deep_dive_searches_common_models_by_name(tmp_path, monkeypatch):
    from categories import watches_broad
    queries = []

    class DeepClient(FakeClient):
        def search(self, query, category_id=None, **kw):
            queries.append(query)
            mk = lambda i, p: Listing(
                item_id=f"{query}|{i}", title="Seiko SKX009K Pepsi Diver", price=p, currency="USD",
                condition="Pre-owned", url="u", image_url=None, seller_username="s",
                seller_feedback_score=300, shipping_cost=0.0,
            )
            return [mk(i, 400 + i) for i in range(6)]

    monkeypatch.chdir(tmp_path)
    os.makedirs("docs")
    monkeypatch.setenv("ARBITRAGE_DB", str(tmp_path / "d.db"))
    monkeypatch.setattr(deal_finder, "EbayClient", DeepClient)
    monkeypatch.setattr(deal_finder, "ENABLED_CATEGORIES", ["watches_broad"])
    monkeypatch.setattr(watches_broad, "SEARCH_TERMS", ["Seiko automatic watch"])
    deal_finder.run()
    assert "seiko skx009" in queries


def test_description_defect_skips_deal_but_soft_flag_is_kept(tmp_path, monkeypatch):
    descriptions = {"v1|1|0": "Case is rusted, no strap.", "v1|2|0": "Light scratches, sold as is."}

    class DescClient(FakeClient):
        def search(self, query, category_id=None, **kw):
            if query != "Seiko SKX007":
                return []
            mk = lambda i: Listing(
                item_id=f"v1|{i}|0", title="Seiko SKX007 Diver", price=140, currency="USD",
                condition="Pre-owned", url="u", image_url=None, seller_username="s",
                seller_feedback_score=300, shipping_cost=10.0,
            )
            return [mk(1), mk(2)]

        def get_item_description(self, item_id):
            return descriptions[item_id]

    monkeypatch.chdir(tmp_path)
    os.makedirs("docs")
    monkeypatch.setenv("ARBITRAGE_DB", str(tmp_path / "c.db"))
    monkeypatch.setattr(deal_finder, "EbayClient", DescClient)
    monkeypatch.setattr(deal_finder, "ENABLED_CATEGORIES", ["watches"])
    deals = deal_finder.run()
    assert [d.listing.item_id for d in deals] == ["v1|2|0"]
    assert "scratches" in deals[0].flags
