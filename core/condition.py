"""
Condition red flags in listing text (title and description).

scan() returns (hard, soft):
- hard: defects that make a listing not comparable to a working, complete
  watch (rust, no strap, cracked crystal, broken...). The scanner skips these.
- soft: things worth checking before buying (scratches, "as is", replaced
  parts...). The deal is kept but shown with a warning.

Negation is respected for defects that sellers often deny ("no rust",
"not scratched", "rust-free").
"""

import re
from typing import List, Tuple

# (label, regex, can be negated)
HARD = [
    ("rust or corrosion", r"\brust(?:y|ed)?\b|\bcorro(?:ded|sion)\b", True),
    ("no strap or bracelet",
     r"\b(?:no|without|missing)\s+(?:the\s+|a\s+|original\s+)?(?:watch\s+)?(?:strap|band|bracelet|clasp|buckle)s?\b"
     r"|\b(?:strap|band|bracelet)\s+(?:is\s+)?missing\b", False),
    ("missing parts", r"\bmissing\s+(?:the\s+)?(?:crown|hands?|dial|crystal|stem|links?|caseback|case\s*back)\b", False),
    ("head or case only", r"\b(?:watch\s+)?head\s+only\b|\bcase\s+only\b|\bwatch\s+head\b", False),
    ("cracked or broken", r"\bcracked\b|\bshattered\b|\bbroken\b", True),
    ("water damage", r"\bwater\s+damage(?:d)?\b|\bmoisture\s+(?:inside|in\s+the)\b|\bcondensation\s+inside\b", False),
]

SOFT = [
    ("scratches", r"\bscratch(?:es|ed)?\b", True),
    ("wear", r"\bwear\b|\bworn\b", True),
    ("sold as is", r"\bas[\s-]is\b", False),
    ("dents or chips", r"\bdents?\b|\bdented\b|\bchips?\b|\bchipped\b", True),
    ("needs work", r"\bneeds?\s+(?:a\s+)?(?:battery|service|cleaning|repair|new|adjust\w*|regulat\w*)\b", False),
    ("non-original parts",
     r"\bnon[\s-]original\b|\bnot\s+original\b|\breplacement\s+(?:crown|crystal|bracelet|strap|hands?|dial)\b"
     r"|\baftermarket\b|\brelumed\b|\bre-?painted\b|\bre-?dial(?:ed)?\b", False),
    ("polished", r"\bover[\s-]?polished\b|\bheavily\s+polished\b", False),
    ("damage", r"\bdamage(?:d)?\b", True),
    ("plated, not solid metal", r"\b(?:gold|silver|rose\s+gold)[\s-]*plated\b|\bplaqu[eé]\b|\brolled\s+gold\b|\bgold\s+filled\b", False),
    ("keeps poor time", r"\bruns?\s+(?:fast|slow)\b|\b(?:gains|loses)\s+time\b|\bstopp(?:ed|s)\b", False),
]

_NEGATORS = re.compile(r"(?:\bno|\bnot|\bwithout|\bfree\s+of|\bzero|\bnever|n't|\bnor)\W+(?:\w+\W+){0,2}$", re.I)
_NEG_AFTER = re.compile(r"^[\s-]*free\b", re.I)


def _strip_html(text: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\\1>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text)


def _find(rules, text: str) -> List[str]:
    found = []
    for label, pattern, negatable in rules:
        for m in re.finditer(pattern, text, re.I):
            if negatable:
                before = text[max(0, m.start() - 30):m.start()]
                if _NEGATORS.search(before) or _NEG_AFTER.search(text[m.end():m.end() + 8]):
                    continue
            found.append(label)
            break
    return found


def scan(text: str) -> Tuple[List[str], List[str]]:
    clean = _strip_html(text or "")
    return _find(HARD, clean), _find(SOFT, clean)


def hard_defects(text: str) -> List[str]:
    return scan(text)[0]
