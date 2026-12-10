"""
Broad watch search, valued from comparable listings.

Unlike categories/watches.py (hand-typed price bands for a short list of
models), this category searches whole brands and styles and prices each
listing against other listings of the SAME model that the scanner has
collected (see core/valuation.py). A listing is only flagged when at least
MIN_COMPS other listings of the same model and condition exist, so
unknown or one-off watches are skipped rather than guessed at.

Tune it:
- Add or remove search terms below. More terms = more coverage and more
  eBay API calls (each term makes up to PAGES calls per scan).
- Raise MIN_DISCOUNT_PCT if alerts are noisy, lower it to see more.
"""

from typing import List, Optional, Tuple

from core.models import Listing

CATEGORY_NAME = "watches_broad"
USE_COMPS = True

SEARCH_TERMS: List[str] = [
    "Seiko automatic watch",
    "Seiko 5 automatic",
    "Seiko diver automatic",
    "Seiko chronograph",
    "Seiko Presage",
    "Seiko Prospex",
    "Seiko vintage automatic",
    "Citizen Eco-Drive",
    "Citizen automatic",
    "Citizen Promaster",
    "Orient automatic watch",
    "Orient Kamasu",
    "Orient Mako",
    "Tissot automatic",
    "Tissot Gentleman",
    "Tissot Seastar",
    "Hamilton automatic",
    "Hamilton Khaki",
    "Bulova chronograph",
    "Bulova automatic",
    "Longines automatic",
    "Certina automatic",
    "Mido automatic",
    "Rado automatic",
    "Victorinox watch",
    "Casio G-Shock",
    "Timex Marlin",
    "Junghans Max Bill",
    "Glycine automatic",
    "Zodiac Sea Wolf",
]

CATEGORY_ID: Optional[str] = "31387"  # Wristwatches
PRICE_RANGE = (100, 1000)   # skip junk under $100 and capital-heavy watches over $1,000
PAGES = 2
PAGE_SIZE = 100

# Comparable-based estimates are noisier than hand-researched bands, so ask
# for a bigger gap before alerting.
MIN_DISCOUNT_PCT = 25.0


def estimate_value(listing: Listing) -> Optional[Tuple[float, float]]:
    """Not used: this category is valued from comparables (USE_COMPS)."""
    return None
