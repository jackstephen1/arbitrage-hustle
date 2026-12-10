from core import db, export_site
from core.models import Deal, Listing


def test_export_marks_recent_listing_live_and_old_one_ended():
    conn = db.connect(":memory:")
    mk = lambda i: Listing(i, "Seiko SKX007", 100, "USD", "Pre-owned", "u", None, "s", 50, 5.0)
    for i in ("a", "b"):
        db.record_listing(conn, mk(i), "watches")
        db.record_deal(conn, Deal(mk(i), "watches", 300, 400, 40, 112, 120, 200), "ebay")
    # listing "b" was last seen long before the latest scan
    conn.execute("UPDATE listings SET last_seen = '2020-01-01T00:00:00+00:00' WHERE item_id = 'b'")
    sid = db.start_scan(conn)
    db.finish_scan(conn, sid, 10, 0)
    payload = export_site.build_payload(conn)
    live = {d["item_id"]: d["live"] for d in payload["deals"]}
    assert live == {"a": True, "b": False}
    assert payload["totals"]["deals"] == 2
