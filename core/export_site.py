"""
Exports the database to docs/data/site.json for the dashboard site.

The site is static (GitHub Pages), so instead of querying a server it
reads this one JSON file, regenerated after every scan.

    python -m core.export_site
"""

import json
import os
from datetime import datetime, timedelta, timezone

from core import db
from categories import watches as watches_bands
from core.deal_finder import is_junk_listing
from core.models import Listing

OUT_PATH = "docs/data/site.json"
MAX_DEALS = 300
HISTORY_MIN_POINTS = 2


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def build_payload(conn) -> dict:
    scans = [dict(r) for r in conn.execute(
        """SELECT started_at, finished_at, listings_seen, deals_found
           FROM scans WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT 120"""
    )][::-1]
    last_scan_started = scans[-1]["started_at"] if scans else None

    # A deal counts as "live" if its listing was still returned by the most
    # recent scan (small grace window for scan duration).
    live_cutoff = None
    if last_scan_started:
        live_cutoff = (_parse(last_scan_started) - timedelta(minutes=1)).isoformat()

    rows = conn.execute(
        """SELECT d.item_id, d.found_at, d.estimated_low, d.estimated_high,
                  d.landed_cost, d.net_profit_low, d.net_profit_high, d.discount_pct, d.basis, d.flags,
                  l.category, l.title, l.condition, l.url, l.image_url,
                  l.seller_username, l.seller_feedback, l.last_price, l.last_shipping,
                  l.last_seen, l.first_seen
           FROM deals d JOIN listings l ON l.source = d.source AND l.item_id = d.item_id
           WHERE l.category LIKE 'watches%'
           ORDER BY d.found_at DESC LIMIT ?""",
        (MAX_DEALS,),
    ).fetchall()

    deals = []
    for r in rows:
        # Re-check old deals against today's rules, so deals found before a
        # filter existed (accessories, rusted watches, vintage Jet Stars
        # priced off the modern band) disappear from the site.
        as_listing = Listing(r["item_id"], r["title"], r["last_price"], "USD", r["condition"],
                             r["url"] or "", None, r["seller_username"],
                             r["seller_feedback"] or 0, r["last_shipping"])
        if is_junk_listing(as_listing):
            continue
        if r["category"] == "watches" and watches_bands.estimate_value(as_listing) is None:
            continue
        deal = dict(r)
        deal["live"] = bool(live_cutoff and r["last_seen"] >= live_cutoff)
        deals.append(deal)

    history = {}
    for d in deals:
        pts = conn.execute(
            "SELECT seen_at, price FROM price_snapshots WHERE item_id = ? ORDER BY seen_at",
            (d["item_id"],),
        ).fetchall()
        if len(pts) >= HISTORY_MIN_POINTS:
            history[d["item_id"]] = [[p["seen_at"], p["price"]] for p in pts]

    totals = conn.execute(
        """SELECT (SELECT COUNT(*) FROM listings) AS listings,
                  (SELECT COUNT(*) FROM deals d JOIN listings l ON l.item_id = d.item_id
                    WHERE l.category LIKE 'watches%') AS deals,
                  (SELECT COUNT(*) FROM scans WHERE finished_at IS NOT NULL) AS scans,
                  (SELECT ROUND(AVG(discount_pct), 1) FROM deals) AS avg_discount,
                  (SELECT ROUND(MAX(net_profit_low), 0) FROM deals) AS best_profit"""
    ).fetchone()

    categories = [dict(r) for r in db.category_stats(conn) if r["category"].startswith("watches")]

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "last_scan": scans[-1] if scans else None,
        "totals": dict(totals),
        "categories": categories,
        "scans": scans,
        "deals": deals,
        "history": history,
    }


def main(out_path: str = OUT_PATH) -> None:
    conn = db.connect()
    try:
        payload = build_payload(conn)
    finally:
        conn.close()
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(payload, f, separators=(",", ":"))
    print(f"Wrote {out_path}: {len(payload['deals'])} deals, {len(payload['scans'])} scans")


if __name__ == "__main__":
    main()
