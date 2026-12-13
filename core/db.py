"""
SQLite database layer.

Why this exists: the original scanner only remembered "IDs I've already
alerted on" (seen_listings.json) and the last 500 deals (deals_log.json).
That throws away the most valuable thing the scanner touches: every
listing it looks at, and how prices move over time. Storing all of it
is what makes data-driven valuation (Phase 2) possible.

Tables
------
scans            one row per scanner run (when, how many listings seen)
listings         one row per unique listing (source + item id), with
                 first/last seen times and the latest price
price_snapshots  a row each time a listing's price/shipping changes
deals            listings that cleared the profit filter, with the
                 valuation used at the time

The DB is a single file (data/arbitrage.db by default). Override the
location with the ARBITRAGE_DB environment variable (tests use ":memory:").
"""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterable, Iterator, List, Optional

from core.models import Deal, Listing

DEFAULT_DB_PATH = "data/arbitrage.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at      TEXT NOT NULL,
    finished_at     TEXT,
    listings_seen   INTEGER NOT NULL DEFAULT 0,
    deals_found     INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS listings (
    source          TEXT NOT NULL,
    item_id         TEXT NOT NULL,
    category        TEXT NOT NULL,
    search_term     TEXT,
    title           TEXT NOT NULL,
    condition       TEXT,
    currency        TEXT NOT NULL DEFAULT 'USD',
    url             TEXT,
    image_url       TEXT,
    seller_username TEXT,
    seller_feedback INTEGER,
    first_seen      TEXT NOT NULL,
    last_seen       TEXT NOT NULL,
    last_price      REAL NOT NULL,
    last_shipping   REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (source, item_id)
);
CREATE INDEX IF NOT EXISTS idx_listings_category ON listings(category);
CREATE INDEX IF NOT EXISTS idx_listings_last_seen ON listings(last_seen);

CREATE TABLE IF NOT EXISTS price_snapshots (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT NOT NULL,
    item_id     TEXT NOT NULL,
    seen_at     TEXT NOT NULL,
    price       REAL NOT NULL,
    shipping    REAL NOT NULL DEFAULT 0,
    FOREIGN KEY (source, item_id) REFERENCES listings(source, item_id)
);
CREATE INDEX IF NOT EXISTS idx_snapshots_item ON price_snapshots(source, item_id);

CREATE TABLE IF NOT EXISTS deals (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    source              TEXT NOT NULL,
    item_id             TEXT NOT NULL,
    found_at            TEXT NOT NULL,
    estimated_low       REAL NOT NULL,
    estimated_high      REAL NOT NULL,
    landed_cost         REAL NOT NULL,
    net_profit_low      REAL NOT NULL,
    net_profit_high     REAL NOT NULL,
    discount_pct        REAL NOT NULL,
    UNIQUE (source, item_id),
    FOREIGN KEY (source, item_id) REFERENCES listings(source, item_id)
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect(path: Optional[str] = None) -> sqlite3.Connection:
    path = path or os.environ.get("ARBITRAGE_DB", DEFAULT_DB_PATH)
    if path != ":memory:":
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    # Lightweight migration: older databases predate the `basis` column.
    for column in ("basis", "flags"):
        try:
            conn.execute(f"ALTER TABLE deals ADD COLUMN {column} TEXT")
        except sqlite3.OperationalError:
            pass  # column already exists
    return conn


@contextmanager
def session(path: Optional[str] = None) -> Iterator[sqlite3.Connection]:
    conn = connect(path)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def start_scan(conn: sqlite3.Connection) -> int:
    cur = conn.execute("INSERT INTO scans (started_at) VALUES (?)", (_now(),))
    return cur.lastrowid


def finish_scan(conn: sqlite3.Connection, scan_id: int, listings_seen: int, deals_found: int) -> None:
    conn.execute(
        "UPDATE scans SET finished_at = ?, listings_seen = ?, deals_found = ? WHERE id = ?",
        (_now(), listings_seen, deals_found, scan_id),
    )


def record_listing(
    conn: sqlite3.Connection,
    listing: Listing,
    category: str,
    search_term: Optional[str] = None,
    source: str = "ebay",
) -> bool:
    """
    Upsert a listing. Appends a price snapshot only when the price or
    shipping changed (or on first sight), so the table stays small.
    Returns True if this is the first time we've seen the listing.
    """
    now = _now()
    row = conn.execute(
        "SELECT last_price, last_shipping FROM listings WHERE source = ? AND item_id = ?",
        (source, listing.item_id),
    ).fetchone()

    if row is None:
        conn.execute(
            """INSERT INTO listings
               (source, item_id, category, search_term, title, condition, currency,
                url, image_url, seller_username, seller_feedback,
                first_seen, last_seen, last_price, last_shipping)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                source, listing.item_id, category, search_term, listing.title,
                listing.condition, listing.currency, listing.url, listing.image_url,
                listing.seller_username, listing.seller_feedback_score,
                now, now, listing.price, listing.shipping_cost,
            ),
        )
        _snapshot(conn, source, listing, now)
        return True

    conn.execute(
        """UPDATE listings SET last_seen = ?, title = ?, condition = ?,
           last_price = ?, last_shipping = ? WHERE source = ? AND item_id = ?""",
        (now, listing.title, listing.condition, listing.price,
         listing.shipping_cost, source, listing.item_id),
    )
    if row["last_price"] != listing.price or row["last_shipping"] != listing.shipping_cost:
        _snapshot(conn, source, listing, now)
    return False


def _snapshot(conn: sqlite3.Connection, source: str, listing: Listing, seen_at: str) -> None:
    conn.execute(
        "INSERT INTO price_snapshots (source, item_id, seen_at, price, shipping) VALUES (?,?,?,?,?)",
        (source, listing.item_id, seen_at, listing.price, listing.shipping_cost),
    )


def record_deal(conn: sqlite3.Connection, deal: Deal, source: str = "ebay") -> None:
    conn.execute(
        """INSERT OR IGNORE INTO deals
           (source, item_id, found_at, estimated_low, estimated_high, landed_cost,
            net_profit_low, net_profit_high, discount_pct, basis, flags)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (
            source, deal.listing.item_id, _now(), deal.estimated_value_low,
            deal.estimated_value_high, deal.landed_cost, deal.net_profit_low,
            deal.net_profit_high, deal.discount_pct, deal.notes or None, deal.flags or None,
        ),
    )


def import_legacy_deals(conn: sqlite3.Connection, log_path: str = "docs/deals_log.json") -> int:
    """One-time backfill of the old deals_log.json into the database.
    Safe to run repeatedly — existing rows are skipped. Returns rows added."""
    if not os.path.exists(log_path):
        return 0
    with open(log_path) as f:
        entries = json.load(f)

    added = 0
    for e in entries:
        exists = conn.execute(
            "SELECT 1 FROM deals WHERE source = 'ebay' AND item_id = ?", (e["id"],)
        ).fetchone()
        if exists:
            continue
        found = e.get("date_found") or _now()
        conn.execute(
            """INSERT OR IGNORE INTO listings
               (source, item_id, category, title, condition, url, image_url,
                seller_username, seller_feedback, first_seen, last_seen,
                last_price, last_shipping)
               VALUES ('ebay',?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                e["id"], e.get("category", "unknown"), e.get("title", ""),
                e.get("condition"), e.get("url"), e.get("image_url"),
                e.get("seller_username"), e.get("seller_feedback_score"),
                found, found, e.get("price", 0), e.get("shipping_cost", 0),
            ),
        )
        conn.execute(
            """INSERT OR IGNORE INTO deals
               (source, item_id, found_at, estimated_low, estimated_high, landed_cost,
                net_profit_low, net_profit_high, discount_pct)
               VALUES ('ebay',?,?,?,?,?,?,?,?)""",
            (
                e["id"], found, e.get("estimated_value_low", 0),
                e.get("estimated_value_high", 0), e.get("landed_cost", 0),
                e.get("net_profit_low", 0), e.get("net_profit_high", 0),
                e.get("discount_pct", 0),
            ),
        )
        added += 1
    return added


def category_stats(conn: sqlite3.Connection) -> List[sqlite3.Row]:
    """Quick summary used for sanity checks: listings and median-ish price per category."""
    return conn.execute(
        """SELECT category, COUNT(*) AS listings, ROUND(AVG(last_price), 2) AS avg_price,
                  MIN(first_seen) AS since
           FROM listings GROUP BY category ORDER BY listings DESC"""
    ).fetchall()


def prune(conn: sqlite3.Connection, keep_days: int = 30) -> int:
    """Delete listings not seen for `keep_days` (never ones that became deals)
    along with their price snapshots. Keeps the database file small enough
    to commit to the repo. Returns listings removed."""
    from datetime import timedelta
    cutoff = (datetime.now(timezone.utc) - timedelta(days=keep_days)).isoformat()
    old = """SELECT source, item_id FROM listings
             WHERE last_seen < ? AND NOT EXISTS
               (SELECT 1 FROM deals d WHERE d.source = listings.source AND d.item_id = listings.item_id)"""
    conn.execute(
        f"""DELETE FROM price_snapshots WHERE EXISTS
            (SELECT 1 FROM ({old}) o WHERE o.source = price_snapshots.source
             AND o.item_id = price_snapshots.item_id)""", (cutoff,))
    cur = conn.execute(
        """DELETE FROM listings WHERE last_seen < ? AND NOT EXISTS
           (SELECT 1 FROM deals d WHERE d.source = listings.source AND d.item_id = listings.item_id)""",
        (cutoff,))
    return cur.rowcount
