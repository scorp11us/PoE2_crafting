"""Directional Coronation and Exaltation variants from PoE-Craft b8aecd3."""

from .currency import PARENT, ROLLS

OMENS = {
    "sinistral_coronation": ("regal", "prefix"),
    "dextral_coronation": ("regal", "suffix"),
    "sinistral_exaltation": ("exalt", "prefix"),
    "dextral_exaltation": ("exalt", "suffix"),
}
COMBINATIONS = {orb + "+" + omen: (orb, omen)
                for orb, parent in PARENT.items()
                for omen, (required, _) in OMENS.items() if required == parent}


def label(action):
    if action not in COMBINATIONS:
        return ROLLS[action][0]
    orb, omen = COMBINATIONS[action]
    return f"Omen of {omen.replace('_', ' ').title()} + {ROLLS[orb][0]} ({OMENS[omen][1]})"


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
