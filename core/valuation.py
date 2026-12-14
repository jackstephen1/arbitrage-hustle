"""
Data-driven valuation: price a listing from comparable listings we've
collected, instead of a hand-typed price band.

How it works
------------
1. extract_model_key() pulls a model/reference identifier out of a title
   (e.g. "Seiko SKX009K 7S26-0020 Pepsi" -> "seiko:skx009"). Two listings
   with the same key are treated as the same watch.
2. CompsIndex groups recently seen listings by (key, new-or-used).
3. estimate() prices a listing off its comparables: the low estimate is
   the 25th percentile and the high estimate the median of the OTHER
   listings with that key, both scaled by ASKING_TO_SOLD.

Honest limitation: these are ASKING prices of live listings, and watches
usually sell for less than they are listed at. ASKING_TO_SOLD (0.90) is a
conservative haircut. Replace it with a measured number once we have your
sold flips logged against what they were listed for.
"""

import re
import statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional, Tuple

from core.models import Listing

ASKING_TO_SOLD = 0.90
MIN_COMPS = 4            # other listings needed before we trust a price
COMPS_WINDOW_DAYS = 14   # only compare against listings seen recently

BRANDS = [
    "seiko", "citizen", "orient", "tissot", "hamilton", "bulova", "longines",
    "certina", "casio", "timex", "omega", "rado", "mido", "victorinox",
    "swiss army", "fossil", "invicta", "armitron", "sinn", "junghans", "baltic",
    "traska", "nodus", "zodiac", "glycine", "oris", "tag heuer", "movado",
    "tudor", "breitling", "grand seiko", "zenith", "iwc", "nomos", "panerai",
    "rolex", "cartier", "jaeger-lecoultre", "ulysse nardin", "doxa",
]

# Brands whose reference numbers are purely numeric, so the generic
# "letters + digits" rule can't see them. First capture group is the key.
_BRAND_REF_PATTERNS = {
    "omega": [r"\b(\d{3}\.\d{2}\.\d{2}\.\d{2}\.\d{2})\.\d{3}\b", r"\b(\d{3,4}\.\d{2,4})\b"],
    "tudor": [r"\bM?(\d{5})[A-Z]{0,3}(?:-\d{4})?\b"],
    "rolex": [r"\b(\d{5,6})[A-Z]{0,4}\b"],
}

# Movement/caliber codes that look like model numbers but are shared by
# thousands of different watches.
_CALIBER = re.compile(
    r"^(7s|4r|6r|8r|5r|6t|nh|ne|vk|vh|v1|v8|8n|4s|9015|9075|2824|2892|2836|"
    r"eta|sw200|sw500|pc21|pc32|ronda|miyota|powermatic)\d*", re.I
)
_SIZE_OR_SPEC = re.compile(r"^\d+(mm|m|atm|bar|j|k|g|cm|in|x|th|st|nd|rd|ct|pcs?)$", re.I)
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9.\-/]*[A-Za-z0-9]")
_VINTAGE_SEIKO = re.compile(r"\b(\d{4}-\d{3,4})\b")


def _brand_in(title_lower: str) -> Optional[str]:
    for b in BRANDS:
        if re.search(r"\b" + re.escape(b) + r"\b", title_lower):
            return b
    return None


def _normalise_ref(tok: str) -> Optional[str]:
    t = tok.upper()
    if re.match(r"^\d+(\.\d+)?X\d+(\.\d+)?(MM)?$", t):  # 23x30, 40x47mm: sizes, not models
        return None
    # Tissot style T137.407.11.041.00 / T1374071135101: first seven characters
    flat = t.replace(".", "")
    if re.match(r"^T\d{6,}", flat):
        return flat[:7]
    parts = re.split(r"[-/]", t)
    # DW-5600E-1V -> DW5600E; NJ0150-56W -> NJ0150
    t = parts[0] + parts[1] if len(parts) > 1 and parts[0].isalpha() and len(parts[0]) <= 3 else parts[0]
    t = t.replace(".", "")
    if not (re.search(r"[A-Z]", t) and re.search(r"\d", t)):
        return None
    t = re.sub(r"(?<=\d)[A-Z]{1,2}$", "", t)  # SKX009K -> SKX009
    if len(t) < 4 or len(t) > 12:
        return None
    return t


def extract_model_key(title: str) -> Optional[str]:
    """Return 'brand:reference' (or just 'ref:...') for a title, or None."""
    tl = title.lower()
    brand = _brand_in(tl)

    for pattern in _BRAND_REF_PATTERNS.get(brand or "", []):
        pm = re.search(pattern, title, re.I)
        if pm:
            return f"{brand}:{pm.group(1).lower()}"

    m = _VINTAGE_SEIKO.search(tl)
    if m and (brand in (None, "seiko")):
        return f"seiko:{m.group(1)}"

    for tok in _TOKEN.findall(title):
        if _SIZE_OR_SPEC.match(tok) or _CALIBER.match(tok):
            continue
        ref = _normalise_ref(tok)
        if ref is None or re.match(r"^(19|20)\d{2}$", ref):
            continue
        # skip pure words that merely contain a digit like "5sports" noise
        if re.match(r"^\d+[A-Z]+$", ref):
            continue
        return f"{brand or 'ref'}:{ref.lower()}"
    return None


def _bucket(condition: Optional[str]) -> str:
    return "new" if condition and condition.lower().startswith("new") else "used"


def _landed(listing: Listing) -> float:
    return listing.price + listing.shipping_cost


class CompsIndex:
    def __init__(self) -> None:
        self._by_key: Dict[Tuple[str, str], List[Tuple[str, float]]] = defaultdict(list)

    @classmethod
    def from_db(cls, conn, is_valid: Optional[Callable[[Listing], bool]] = None) -> "CompsIndex":
        cutoff = (datetime.now(timezone.utc) - timedelta(days=COMPS_WINDOW_DAYS)).isoformat()
        idx = cls()
        rows = conn.execute(
            """SELECT item_id, title, condition, seller_feedback, last_price, last_shipping
               FROM listings WHERE category LIKE 'watches%' AND last_seen >= ?""",
            (cutoff,),
        ).fetchall()
        for r in rows:
            listing = Listing(
                item_id=r["item_id"], title=r["title"], price=r["last_price"], currency="USD",
                condition=r["condition"], url="", image_url=None, seller_username=None,
                seller_feedback_score=r["seller_feedback"], shipping_cost=r["last_shipping"],
            )
            if is_valid is not None and not is_valid(listing):
                continue
            idx.add(listing)
        return idx

    def add(self, listing: Listing) -> None:
        key = extract_model_key(listing.title)
        if key:
            self._by_key[(key, _bucket(listing.condition))].append((listing.item_id, _landed(listing)))

    def estimate(self, listing: Listing) -> Optional[Tuple[float, float]]:
        """(low, high) resale estimate from other listings of the same model
        and new/used bucket, or None when there are too few comparables."""
        key = extract_model_key(listing.title)
        if not key:
            return None
        comps = [p for (iid, p) in self._by_key.get((key, _bucket(listing.condition)), [])
                 if iid != listing.item_id]
        if len(comps) < MIN_COMPS:
            return None
        comps.sort()
        median = statistics.median(comps)
        p25 = comps[max(0, int(len(comps) * 0.25) - (1 if len(comps) % 4 == 0 else 0))]
        low, high = min(p25, median) * ASKING_TO_SOLD, median * ASKING_TO_SOLD
        return round(low, 2), round(high, 2)

    def comp_count(self, listing: Listing) -> int:
        """How many OTHER listings of this model (and new/used bucket) we hold."""
        key = extract_model_key(listing.title)
        if not key:
            return 0
        return len([1 for (iid, _) in self._by_key.get((key, _bucket(listing.condition)), [])
                    if iid != listing.item_id])

    def describe(self, listing: Listing) -> str:
        key = extract_model_key(listing.title)
        n = len(self._by_key.get((key, _bucket(listing.condition)), [])) if key else 0
        return f"{key} ({n} comparable listings)"
