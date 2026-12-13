import pytest

from core.condition import scan
from core.deal_finder import is_junk_listing
from core.models import Listing
from categories import watches


@pytest.mark.parametrize("text,label", [
    ("Vintage Bulova watch, case is rusted", "rust or corrosion"),
    ("Seiko diver no strap included", "no strap or bracelet"),
    ("Accutron missing crown", "missing parts"),
    ("Seiko 6309 watch head only", "head or case only"),
    ("Citizen with a cracked crystal", "cracked or broken"),
])
def test_hard_defects_detected(text, label):
    assert label in scan(text)[0]


@pytest.mark.parametrize("text", [
    "Seiko SKX007 no rust, no scratches, runs great",
    "Omega Seamaster, rust-free dial, original bracelet",
    "Mint, never worn, not damaged",
])
def test_denied_defects_are_not_flagged(text):
    assert scan(text) == ([], [])


def test_soft_flags_are_reported_but_not_hard():
    hard, soft = scan("Seiko 5 with scratches on the case, sold as-is")
    assert hard == [] and {"scratches", "sold as is"} <= set(soft)


def test_html_descriptions_are_read():
    assert scan("<p>Watch is <b>rusted</b> inside</p>")[0] == ["rust or corrosion"]


def make(title):
    return Listing("x", title, 100, "USD", "Pre-owned", "u", None, "s", 500, 0.0)


def test_title_with_hard_defect_is_junk():
    assert is_junk_listing(make("Bulova Jet Star watch no strap rusted"))
    assert not is_junk_listing(make("Seiko SKX007 automatic diver"))


def test_vintage_jet_star_is_not_priced_but_modern_is():
    assert watches.estimate_value(make("Vintage 1973 Bulova 3330 Jet Star Day Date Automatic")) is None
    assert watches.estimate_value(make("Bulova Jet Star Precisionist Chronograph 96B")) == (300, 450)
