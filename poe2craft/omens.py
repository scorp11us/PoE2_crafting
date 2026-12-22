"""Directional omen variants from PoE-Craft b8aecd3."""

from .currency import PARENT, CHAOS, TRACKABLE

OMENS = {
    "sinistral_annulment": ("annul", "prefix"),
    "dextral_annulment": ("annul", "suffix"),
    "sinistral_erasure": ("chaos", "prefix"),
    "dextral_erasure": ("chaos", "suffix"),
    "sinistral_coronation": ("regal", "prefix"),
    "dextral_coronation": ("regal", "suffix"),
    "sinistral_exaltation": ("exalt", "prefix"),
    "dextral_exaltation": ("exalt", "suffix"),
}
FAMILIES = PARENT | dict.fromkeys(CHAOS, "chaos") | {"annul": "annul"}
COMBINATIONS = {orb + "+" + omen: (orb, omen)
                for orb, parent in FAMILIES.items()
                for omen, (required, _) in OMENS.items() if required == parent}


def label(action):
    if action not in COMBINATIONS:
        return TRACKABLE[action]
    orb, omen = COMBINATIONS[action]
    return f"Omen of {omen.replace('_', ' ').title()} + {TRACKABLE[orb]} ({OMENS[omen][1]})"


def expand_prices(prices):
    result = prices.copy()
    for code, (orb, omen) in COMBINATIONS.items():
        if orb in prices and omen in prices:
            result[code] = prices[orb] + prices[omen]
    return result


def variants(plan, enabled):
    """Compare the original with each possible placement of one directional omen."""
    yield plan
    for i, action in enumerate(plan):
        for omen in enabled:
            code = action + "+" + omen
            if code in COMBINATIONS:
                yield plan[:i] + [code] + plan[i+1:]
