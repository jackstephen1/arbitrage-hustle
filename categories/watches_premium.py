"""
Premium watches: Omega, Tudor, TAG Heuer, Breitling, Grand Seiko and
similar, roughly $500 to $8,000.

Same approach as watches_broad (priced from comparable listings), with
three differences that matter at higher prices:

- Fees: eBay's watch fee is tiered, 15% up to $1,000, 6.5% from $1,000 to
  $7,500, 3% above, plus a $0.40 order fee. A flat 15% would badly
  understate profit on a $3,000 watch. (Per eBay's published schedule for
  Watches, Parts & Accessories; check it if eBay changes its fees.)
- Shipping out: $25 for insured, signature-required shipping instead of $9.50.
- Risk: fakes, frankenwatches and swapped parts are far more common here.
  A deal on this page is a lead to investigate, never a green light.
  eBay's Authenticity Guarantee covers wristwatches sold for $2,000 or
  more at no cost; between $500 and $1,999 buyers can add it for $80.
  Prefer those listings, and ask for caseback, movement and serial photos.

Not included on purpose: Rolex and Patek-tier watches. Capital at risk is
high and counterfeit and scam listings are heavily concentrated there.
Add "Rolex Datejust" etc. to SEARCH_TERMS below if you want them.
"""

from typing import List, Optional, Tuple

from core.models import Listing

CATEGORY_NAME = "watches_premium"
USE_COMPS = True

SEARCH_TERMS: List[str] = [
    "Omega Seamaster",
    "Omega Speedmaster",
    "Omega Constellation",
    "Omega De Ville",
    "Omega Geneve vintage",
    "Tudor Black Bay",
    "Tudor Pelagos",
    "Tudor Ranger",
    "Tudor Prince Date",
    "Tudor Oysterdate",
    "Tudor Heritage",
    "Tag Heuer Carrera",
    "Tag Heuer Aquaracer",
    "Tag Heuer Monaco",
    "Breitling Navitimer",
    "Breitling Superocean",
    "Breitling Colt",
    "Grand Seiko",
    "Zenith El Primero",
    "Oris Aquis",
    "Oris Divers Sixty-Five",
    "Longines HydroConquest",
    "Longines Spirit",
    "IWC Pilot",
    "Nomos Tangente",
    "Cartier Tank",
]

CATEGORY_ID: Optional[str] = "31387"  # Wristwatches
PRICE_RANGE = (500, 8000)
PAGES = 2
PAGE_SIZE = 100

MIN_DISCOUNT_PCT = 20.0
MIN_DISCOUNT_BY_COMPS = [(8, 12.0), (5, 15.0)]
DEEP_DIVE_TOP = 20
DEEP_DIVE_MIN = 4

OUTBOUND_SHIPPING = 25.0  # insured, signature required


def net_proceeds(price: float) -> float:
    """What you keep from selling at `price`: tiered eBay fee, $0.40 order
    fee, and insured shipping out."""
    fee = (
        0.15 * min(price, 1000)
        + 0.065 * max(0.0, min(price, 7500) - 1000)
        + 0.03 * max(0.0, price - 7500)
    )
    return price - fee - 0.40 - OUTBOUND_SHIPPING


def estimate_value(listing: Listing) -> Optional[Tuple[float, float]]:
    """Not used: this category is valued from comparables (USE_COMPS)."""
    return None
