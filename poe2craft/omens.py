"""Omen combinations for previews and the directional subset used in plans."""

from .guaranteed import REPLACEMENTS
from .currency import PARENT, CHAOS, TRACKABLE

OMENS = {
    "light": ("annul", None),
    "the_blessed": ("divine", None),
    "sinistral_crystallisation": ("crystallisation", "prefix"),
    "dextral_crystallisation": ("crystallisation", "suffix"),
    "homogenising_exaltation": ("exalt", None),
    "homogenising_coronation": ("regal", None),
    "whittling": ("chaos", None),
    "greater_exaltation": ("exalt", None),
    "greater_annulment": ("annul", None),
    "sinistral_alchemy": ("alchemy", "prefix"),
    "dextral_alchemy": ("alchemy", "suffix"),
    "sinistral_annulment": ("annul", "prefix"),
    "dextral_annulment": ("annul", "suffix"),
    "sinistral_erasure": ("chaos", "prefix"),
    "dextral_erasure": ("chaos", "suffix"),
    "sinistral_coronation": ("regal", "prefix"),
    "dextral_coronation": ("regal", "suffix"),
    "sinistral_exaltation": ("exalt", "prefix"),
    "dextral_exaltation": ("exalt", "suffix"),
}
ADVISOR_OMENS = {key for key, (orb, side) in OMENS.items() if side and orb != "alchemy"}
OPENING_OMENS = set(OMENS) - ADVISOR_OMENS - {"the_blessed"}
FAMILIES = PARENT | dict.fromkeys(CHAOS, "chaos") | {"annul": "annul", "alchemy": "alchemy", "divine": "divine"}
FAMILIES.update(dict.fromkeys(REPLACEMENTS, "crystallisation"))
COMBINATIONS = {orb + "+" + omen: (orb, omen)
                for orb, parent in FAMILIES.items()
                for omen, (required, _) in OMENS.items() if required == parent}


def label(action):
    if action == "restart":
        return "Start on a fresh Normal bow"
    if action not in COMBINATIONS:
        return TRACKABLE[action]
    orb, omen = COMBINATIONS[action]
    side = OMENS[omen][1]
    name = omen.replace("_", " ").title().replace("The ", "the ")
    return f"Omen of {name} + {TRACKABLE[orb]}" + (f" ({side})" if side else "")


def expand_prices(prices):
    result = prices.copy()
    for code, (orb, omen) in COMBINATIONS.items():
        if orb in prices and omen in prices:
            result[code] = prices[orb] + prices[omen]
    return result


def variants(plan, enabled, limit=1):
    """Place at most one omen per operation. Each placement consumes a separate copy."""
    def place(actions, start, remaining):
        yield actions
        if not remaining:
            return
        for i in range(start, len(actions)):
            for omen in enabled:
                code = actions[i] + "+" + omen
                if code in COMBINATIONS:
                    changed = actions[:i] + [code] + actions[i+1:]
                    yield from place(changed, i+1, remaining-1)

    yield from place(plan, 0, limit)
