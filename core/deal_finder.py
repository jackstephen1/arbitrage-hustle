"""
Main runner: loops over enabled category modules, searches eBay for each
of their search terms, scores listings against estimated resale value
(factoring in shipping cost, sales tax, and estimated resale fees),
skips listings already alerted on, and emails a summary of any new
deals found.

Run manually:
    python -m core.deal_finder

Run on a schedule: see .github/workflows/run.yml
"""

import importlib
import os
import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List

from core.ebay_client import EbayClient
from core.models import Deal, Listing
from core.seen_store import load_seen, save_seen
from core.deal_store import append_deals
from core import db
from core import condition as condition_check
from core.valuation import CompsIndex, extract_model_key

# Add new category module names here as you build them out
# (must match the filename in categories/, without .py)
ENABLED_CATEGORIES = [
    "watches",
    "watches_broad",
    "watches_premium",
    # "cameras",  # switched off: the project is watches only for now
    # "pokemon",
    # "sports_cards",
    # "vintage",
]

# Title phrases that disqualify a listing regardless of price.
JUNK_PHRASES = [
    "for parts",
    "not working",
    "as is",
    "broken",
    "repair",
    "replica",
    "faux",
    "empty box",
    "box only",
    "case only",
    "women's",
    "womens",
    "ladies",
    "women watch",
    "compatible with",
    "compatible models",
    "bracelet only",
    "strap only",
    "band only",
    "accessory",
    "bezel assembly",
    "bezel insert",
    "needs service",
    "aftermarket",
    "dial only",
    "movement only",
    "crystal only",
    "oem part",
    # worn-out, untested or non-original watches are not comparable to the
    # working, original examples we price them against
    "non-runn",
    "non runn",
    "partial runner",
    "not running",
    "doesn't run",
    "doesn’t run",
    "does not run",
    "untested",
    "salvage",
    "spares",
    "needs repair",
    "for repair",
    "stopped working",
    "custom",
    "refurbished / aftermarket",
]

# Whole-word junk: modded watches (e.g. "Seiko SKX007 Mod") are custom
# builds, not the genuine reference.
JUNK_WORDS = re.compile(
    r"\b(mod|modded|franken\w*|replacement|links|case\s*/\s*caseback|caseback\s+(?:only|spare|sp\w*)|"
    r"watch\s+parts?|parts\s+only|spring\s+bars?|gaskets?)\b",
    re.IGNORECASE,
)

# Condition values (from eBay's own condition field, not just title text)
# that disqualify a listing regardless of price.
JUNK_CONDITIONS = [
    "for parts or not working",
    "for parts",
    "not working",
]

# BUG FIX (found after watches went silent for days): this used to also
# check eBay's full category PATH, which contains the word "Parts" for
# EVERY watch listing regardless of what it actually is — eBay's standard
# breadcrumb is "Jewelry & Watches > Watches, Parts & Accessories >
# Watches > Wristwatches". That's just the parent category's name, not a
# description of the item, so checking the full path against "part"
# incorrectly rejected every single genuine watch. Now this only checks
# eBay's specific "Type" item-specific field (e.g. "Wristwatch" vs
# "Band"/"Bracelet"), which is precise and doesn't have this problem.
JUNK_ITEM_TYPES = [
    "link",
    "movement",
    "crystal",
    "gasket",
    "spare",
    "part",
    "crown",
    "band",
    "bracelet",
    "strap",
    "accessor",
    "buckle",
    "clasp",
]

# Most deals to include in one alert email (the rest stay on the dashboard).
MAX_EMAIL_DEALS = 12

# A discount this large is far more often a mismatch (a part, a different
# variant, a bad comparison) than a bargain. Such deals stay on the dashboard,
# badged "unusually cheap", but are kept out of the email so they don't
# crowd out realistic ones.
EMAIL_MAX_DISCOUNT_PCT = 60.0

# Skip listings from sellers with very low feedback.
MIN_SELLER_FEEDBACK = 5

# Estimated cost of reselling on eBay: final value fee (~15% for Jewelry
# & Watches) plus the flat per-order fee.
RESALE_FEE_PCT = 0.15

# Sales tax on the PURCHASE, applied to (price + shipping). Set for
# delivery to Hillsborough County, FL (Tampa area) — 6% state + 1.5%
# county = 7.5% combined. Update this if the delivery address changes.
SALES_TAX_PCT = 0.075

# Estimated cost to ship the item back out when reselling.
OUTBOUND_SHIPPING_COST = 9.50


# A title that ENDS in "bracelet", "strap" or "band" is an accessory, not a
# watch (e.g. "Bulova Lunar Pilot Bracelet" was flagged as a $255 deal).
# Titles like "Seiko 5 Automatic on Bracelet Watch" don't end that way.
ACCESSORY_TITLE_END = re.compile(r"\b(bracelet|strap|band)s?\W*$", re.IGNORECASE)


def is_junk_listing(listing: Listing) -> bool:
    title_lower = listing.title.lower()
    if ACCESSORY_TITLE_END.search(listing.title) or JUNK_WORDS.search(listing.title):
        return True
    if condition_check.hard_defects(listing.title):
        return True
    if any(phrase in title_lower for phrase in JUNK_PHRASES):
        return True
    if listing.condition:
        condition_lower = listing.condition.lower()
        if any(phrase in condition_lower for phrase in JUNK_CONDITIONS):
            return True
    if (
        MIN_SELLER_FEEDBACK > 0
        and listing.seller_feedback_score is not None
        and listing.seller_feedback_score < MIN_SELLER_FEEDBACK
    ):
        return True
    return False


def verify_complete_item(client: EbayClient, listing: Listing) -> bool:
    """
    Confirm this is genuinely the complete item, not an accessory/part,
    using ONLY eBay's "Type" item specific (e.g. "Wristwatch" vs "Band").
    Does NOT check the full category path anymore — see JUNK_ITEM_TYPES
    comment above for why that was a bug.
    """
    _, item_type, _ = client.get_item_details(listing.item_id)

    if not item_type.strip():
        return True  # no data — don't block on missing data

    item_type_lower = item_type.lower()
    if any(junk_word in item_type_lower for junk_word in JUNK_ITEM_TYPES):
        return False

    return True


def verify_brand(client: EbayClient, category_module, listing: Listing) -> bool:
    """
    Confirm a candidate deal's actual eBay-declared brand matches what
    its title claims.
    """
    expected_fn = getattr(category_module, "expected_brand_for", None)
    if expected_fn is None:
        return True

    expected = expected_fn(listing)
    if expected is None:
        return True

    actual = client.get_item_brand(listing.item_id)
    if not actual:
        return True

    return expected.lower() in actual.lower() or actual.lower() in expected.lower()


def resale_proceeds(price: float, category_module) -> float:
    """What you keep from selling at `price`, after eBay fees and shipping
    out. A category can supply its own `net_proceeds(price)` (e.g. tiered
    fees and insured shipping for expensive watches)."""
    custom = getattr(category_module, "net_proceeds", None)
    if custom is not None:
        return custom(price)
    return price * (1 - RESALE_FEE_PCT) - OUTBOUND_SHIPPING_COST


def score_listing(listing: Listing, category_module, category_name: str,
                  estimate=None, min_discount=None) -> "Deal | None":
    """`estimate` is an optional (low, high) override, used by categories
    that value from comparable listings instead of a manual price band."""
    if is_junk_listing(listing):
        return None

    if estimate is None:
        estimate = category_module.estimate_value(listing)
    if estimate is None:
        return None

    low, high = estimate

    pre_tax_cost = listing.price + listing.shipping_cost
    landed_cost = pre_tax_cost * (1 + SALES_TAX_PCT)
    if landed_cost <= 0 or low <= 0:
        return None

    discount_pct = (low - landed_cost) / low * 100

    net_profit_low = resale_proceeds(low, category_module) - landed_cost
    net_profit_high = resale_proceeds(high, category_module) - landed_cost

    threshold = category_module.MIN_DISCOUNT_PCT if min_discount is None else min_discount
    if discount_pct >= threshold and net_profit_low > 0:
        return Deal(
            listing=listing,
            category=category_name,
            estimated_value_low=low,
            estimated_value_high=high,
            discount_pct=discount_pct,
            landed_cost=landed_cost,
            net_profit_low=net_profit_low,
            net_profit_high=net_profit_high,
        )
    return None


def _collect(client, module, term):
    """Run one search term (several pages if the category asks for it)."""
    low_high = getattr(module, "PRICE_RANGE", (None, None))
    pages = getattr(module, "PAGES", 1)
    page_size = getattr(module, "PAGE_SIZE", 50)
    found = []
    for page in range(pages):
        batch = client.search(
            query=term,
            category_id=getattr(module, "CATEGORY_ID", None),
            min_price=low_high[0],
            max_price=low_high[1],
            limit=page_size,
            offset=page * page_size,
        )
        found.extend(batch)
        if len(batch) < page_size:
            break
    return found


def run() -> List[Deal]:
    client = EbayClient()
    seen_ids = load_seen()
    new_deals: List[Deal] = []

    # The database is additive: if it fails for any reason the scan still
    # runs and alerts exactly as before (comps-based categories then simply
    # find nothing to compare against).
    conn = None
    scan_id = None
    try:
        conn = db.connect()
        db.import_legacy_deals(conn)
        scan_id = db.start_scan(conn)
        conn.commit()
    except Exception as e:
        print(f"Database unavailable, continuing without it: {e}")
        conn = None

    # Pass 1: read every search and record everything we see. Doing this
    # before scoring means comparable-listing valuation sees the whole
    # market, not just the listings that happened to be searched first.
    collected = []  # (category_name, module, listing)
    in_pool = set()

    def take(category_name, module, term, listings):
        for listing in listings:
            if listing.item_id in in_pool:
                continue
            in_pool.add(listing.item_id)
            collected.append((category_name, module, listing))
            if conn is not None:
                try:
                    db.record_listing(conn, listing, category_name, term)
                except Exception as e:
                    print(f"    DB write failed for {listing.item_id}: {e}")
        if conn is not None:
            conn.commit()

    modules = {}
    for category_name in ENABLED_CATEGORIES:
        module = importlib.import_module(f"categories.{category_name}")
        modules[category_name] = module
        print(f"Scanning category: {category_name}")
        for term in module.SEARCH_TERMS:
            print(f"  Searching: {term}")
            try:
                take(category_name, module, term, _collect(client, module, term))
            except Exception as e:
                print(f"    Search failed for '{term}': {e}")

    # Deep dive: find the models that show up most often and search for
    # each one by name. More listings of the same model means tighter
    # price comparisons, which is what makes real deals stand out.
    for category_name, module in modules.items():
        top_n = getattr(module, "DEEP_DIVE_TOP", 0)
        if not (getattr(module, "USE_COMPS", False) and top_n):
            continue
        counts = {}
        for cat, _m, listing in collected:
            if cat != category_name:
                continue
            key = extract_model_key(listing.title)
            if key:
                counts[key] = counts.get(key, 0) + 1
        picks = [k for k, n in sorted(counts.items(), key=lambda kv: -kv[1])
                 if n >= getattr(module, "DEEP_DIVE_MIN", 5)][:top_n]
        for key in picks:
            brand, ref = key.split(":", 1)
            term = ref if brand == "ref" else f"{brand} {ref}"
            print(f"  Deep dive: {term}")
            try:
                take(category_name, module, f"deep:{term}", _collect(client, module, term))
            except Exception as e:
                print(f"    Deep dive failed for '{term}': {e}")

    comps = None
    if conn is not None:
        try:
            comps = CompsIndex.from_db(conn, is_valid=lambda l: not is_junk_listing(l))
        except Exception as e:
            print(f"Could not build comparables index: {e}")

    # Pass 2: score.
    for category_name, module, listing in collected:
        if listing.item_id in seen_ids:
            continue

        estimate = None
        min_discount = None
        if getattr(module, "USE_COMPS", False):
            if comps is None:
                continue
            estimate = comps.estimate(listing)
            if estimate is None:
                continue
            # More comparable listings = a more trustworthy estimate, so a
            # smaller discount is enough to flag.
            tiers = getattr(module, "MIN_DISCOUNT_BY_COMPS", None)
            if tiers:
                n = comps.comp_count(listing)
                min_discount = next((d for need, d in tiers if n >= need), module.MIN_DISCOUNT_PCT)

        deal = score_listing(listing, module, category_name, estimate, min_discount)
        if not deal:
            continue
        if not verify_complete_item(client, listing):
            print(f"    Skipped (not a complete watch — accessory/part): {listing.title}")
            seen_ids.add(listing.item_id)
            continue
        if not verify_brand(client, module, listing):
            print(f"    Skipped (brand mismatch): {listing.title}")
            seen_ids.add(listing.item_id)
            continue
        # Read the seller's description for defects the title doesn't mention.
        get_desc = getattr(client, "get_item_description", None)
        description = get_desc(listing.item_id) if get_desc else ""
        hard, soft = condition_check.scan(f"{listing.title}. {description}")
        if hard:
            print(f"    Skipped ({', '.join(hard)}): {listing.title}")
            seen_ids.add(listing.item_id)
            continue
        deal.flags = "; ".join(soft)
        new_deals.append(deal)
        seen_ids.add(listing.item_id)
        if comps is not None and getattr(module, "USE_COMPS", False):
            deal.notes = comps.describe(listing)
        if conn is not None:
            try:
                db.record_deal(conn, deal)
            except Exception as e:
                print(f"    DB deal write failed for {listing.item_id}: {e}")

    save_seen(seen_ids)
    append_deals(new_deals)

    if conn is not None:
        try:
            db.finish_scan(conn, scan_id, len(collected), len(new_deals))
            removed = db.prune(conn)
            conn.commit()
            if removed:
                print(f"Pruned {removed} listings not seen in 30 days.")
            conn.execute("VACUUM")
        finally:
            conn.close()
    return new_deals


def build_email_html(deals: List[Deal]) -> str:
    cards = "\n".join(deal.as_html_card() for deal in deals)
    vault_url = os.environ.get("VAULT_URL", "")
    vault_link_html = (
        f"""
        <div style="text-align:center;margin:8px 0 20px;">
          <a href="{vault_url}"
             style="display:inline-block;background:#ffffff;color:#111827;
                    font-size:14px;font-weight:600;text-decoration:none;
                    padding:10px 20px;border-radius:6px;border:1px solid #d1d5db;">
            View full deal vault →
          </a>
        </div>
        """
        if vault_url else ""
    )
    return f"""
    <div style="background:#f3f4f6;padding:24px;font-family:-apple-system,
                BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
             style="max-width:560px;margin:0 auto;">
        <tr>
          <td style="padding-bottom:20px;">
            <div style="font-size:20px;font-weight:700;color:#111827;">
              Arbitrage Finder
            </div>
            <div style="font-size:14px;color:#6b7280;margin-top:4px;">
              {len(deals)} new deal(s) found today
            </div>
          </td>
        </tr>
        <tr>
          <td>
            {cards}
          </td>
        </tr>
        <tr>
          <td>
            {vault_link_html}
          </td>
        </tr>
        <tr>
          <td style="padding-top:8px;font-size:12px;color:#9ca3af;">
            Automated scan of live eBay listings against estimated market value,
            after shipping cost, sales tax, outbound shipping, and eBay's resale fee.
            Always double-check condition and seller details before buying.
          </td>
        </tr>
      </table>
    </div>
    """


def send_email(deals: List[Deal]) -> None:
    if not deals:
        print("No new deals found — skipping email.")
        return

    to_addr_raw = os.environ.get("ALERT_EMAIL_TO")
    from_addr = os.environ.get("ALERT_EMAIL_FROM")
    smtp_host = os.environ.get("SMTP_HOST")
    smtp_user = os.environ.get("SMTP_USER")
    smtp_pass = os.environ.get("SMTP_PASS")

    if not all([to_addr_raw, from_addr, smtp_host, smtp_user, smtp_pass]):
        print("Email env vars not fully set — printing deals instead:")
        for deal in deals:
            print(deal.summary_line())
        return

    to_addrs = [addr.strip() for addr in to_addr_raw.split(",") if addr.strip()]

    # Broad search can surface many deals at once; email the best ones and
    # leave the rest in the dashboard.
    realistic = [d for d in deals if d.discount_pct <= EMAIL_MAX_DISCOUNT_PCT]
    if not realistic:
        return  # only suspiciously cheap listings this run: dashboard only
    deals = sorted(realistic, key=lambda d: d.net_profit_low, reverse=True)
    total = len(deals)
    deals = deals[:MAX_EMAIL_DEALS]

    plain_body = "\n\n".join(deal.summary_line() for deal in deals)
    html_body = build_email_html(deals)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = (
        f"{total} new arbitrage deal(s) found"
        if total == len(deals) else f"{total} new arbitrage deals, top {len(deals)} shown"
    )
    msg["From"] = f"Arbitrage Finder <{from_addr}>"
    msg["To"] = ", ".join(to_addrs)
    msg.attach(MIMEText(plain_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP_SSL(smtp_host, 465) as server:
        server.login(smtp_user, smtp_pass)
        server.sendmail(from_addr, to_addrs, msg.as_string())

    print(f"Sent email with {len(deals)} new deal(s).")


if __name__ == "__main__":
    found = run()
    print(f"\nFound {len(found)} new deal(s) total.")
    send_email(found)
