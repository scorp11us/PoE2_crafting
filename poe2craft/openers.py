"""Joint first-operation outcomes for adaptive planning on the copied bow."""

from collections import defaultdict

from .currency import CHAOS, PARENT, UnavailableRoll, preview_prepared
from .omens import COMBINATIONS, OPENING_OMENS, OMENS


def opening_actions(db, snapshot, item, rows, grade, enabled, prices, remaining, left, repairs, *, unpriced=()):
    """Use actual tiers and tags for this bow, before solver states are merged."""
    actions = {}
    codes = ["alchemy"]
    if left:
        codes.extend(code for code, (_, omen) in COMBINATIONS.items()
                     if omen in OPENING_OMENS and omen in enabled)
    for code in codes:
        if code not in unpriced and (code not in prices or (remaining is not None and prices[code] > remaining)):
            continue
        orb, omen = COMBINATIONS.get(code, (code, None))
        family = PARENT.get(orb, "chaos" if orb in CHAOS else orb)
        if family in ("regal", "exalt", "chaos"):
            desired = family if grade == "standard" else grade + "_" + family
            if grade != "compare" and orb != desired:
                continue
        if family == "alchemy":
            if item["rarity"] == "rare" or any(e["input"]["fractured"] for e in item["explicit"]):
                continue
            actions[code] = dict(draws=4, side=OMENS[omen][1] if omen else None, pool="exalt")
            continue
        if item["rarity"] != ("magic" if family == "regal" else "rare"):
            continue
        if family in ("chaos", "annul") and not repairs:
            continue
        if family == "annul" and len(item["explicit"]) <= (2 if omen == "greater_annulment" else 1):
            continue
        if omen == "greater_exaltation":
            actions[code] = dict(draws=2, side=None, pool=orb)
            continue
        pool = [r for r in rows if not set(item["blocked_families"]).intersection(r["families"])]
        try:
            actions[code] = preview_prepared(db, snapshot, item, pool, code)
        except UnavailableRoll:
            continue
    return actions


def joint_draws(start, draws, capacity, side, pool, masks):
    """Propagate whole sets, combining different orders of the same outcomes."""
    limits = list(capacity)
    if side:
        opposite = int(side == "prefix")
        limits[opposite] = min(limits[opposite], draws - min(draws, limits[1 - opposite]))
    if sum(limits) < start.bit_count() + draws:
        return {}
    states = {start: 1.0}
    for _ in range(draws):
        following = defaultdict(float)
        for mods, mass in states.items():
            free = [(mods & mask).bit_count() < cap for cap, mask in zip(limits, masks)]
            choices = [(bit, weight) for affix, bit, excluded, weight in pool
                       if free[affix] and not mods & excluded]
            if not choices or any(w is None for _, w in choices):
                return {}
            total = sum(w for _, w in choices)
            for bit, weight in choices:
                following[mods | bit] += mass * weight / total
        states = following
    return states


def outcomes(view, initial, pools, keys, conflicts, capacity, bit_for, masks):
    """Yield the removed set, resulting set, and unconditional probability."""
    if "draws" in view:
        pool = [(key[0], keys[key], conflicts[keys[key]], weight)
                for key, weight in pools[view["pool"]].items()]
        removed = initial if view["draws"] == 4 else 0
        states = joint_draws(initial ^ removed, view["draws"], capacity, view["side"], pool, masks)
        for mods, probability in states.items():
            yield removed, mods, probability
    elif "pairs" in view:
        for pair in view["pairs"]:
            removed = sum(bit_for(r) for r in pair["removed"])
            yield removed, initial ^ removed, pair["probability"]
    elif view["branches"]:
        for branch in view["branches"]:
            removed = bit_for(branch["selected"])
            if "replacement" not in branch:
                yield removed, initial ^ removed, branch["probability"]
                continue
            for row in branch["replacement"]:
                yield removed, (initial ^ removed) | bit_for(row), branch["probability"] * row["probability"]
    else:
        for row in view["outcomes"]:
            yield 0, initial | bit_for(row), row["probability"]
