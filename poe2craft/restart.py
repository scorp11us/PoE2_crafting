"""Finite two-operation repair policy with an independent fresh-base fallback."""

from collections import Counter, defaultdict
from functools import lru_cache
from math import fsum

from .currency import CHAOS, FLOORS, preview
from .guaranteed import PERFECT
from .omens import OMENS, variants


def compare_repairs(db, snapshot, text, item, catalog, flag, required, grade, omens,
                    prices, options, fresh, omen_limit):
    """Compare affordable finishes independently of the optional expected cost of restarting."""
    report = {"repair_curves": []}
    restart = None
    if fresh is not None:
        priced = [r for r in fresh["strategies"] if r["expected_cost"] is not None]
        if priced:
            best = min(priced, key=lambda r: r["expected_cost"])
            restart = best["expected_cost"]
            report["restart"] = dict(restart_plan=best["plan"], restart_cost=restart)
        else:
            report["restart"] = dict(unavailable="No priced route on a fresh Normal bow. Check upgrade rates and goals.")
    rows = [r for r in catalog if r["min_item_level"] <= item["item_level"]]
    # Two tiers are interchangeable once rolled if side, families and satisfied goals agree.
    keys = {(r["mod_id"], r["tier"]): (r["affix"], frozenset(r["families"]), flag(r) & required)
            for r in rows}

    def key(mod):
        return keys[mod["mod_id"], mod["tier"]]

    capacity = Counter(item["open_slots"]) + Counter(item["matched_counts"])
    initial = [(key(e["matches"][0]), e["input"]["fractured"]) for e in item["explicit"]]
    grades = ("standard", "greater", "perfect") if grade == "compare" else (grade,)
    actions = []
    for family in ("exalt", "chaos"):
        for g in grades:
            orb = family if g == "standard" else g + "_" + family
            for (code,) in variants([orb], omens):
                if code in prices:
                    actions.append(code)

    def mask(mods):
        done = 0
        for (_, _, bit), _ in mods:
            done |= bit
        return done

    @lru_cache(maxsize=None)
    def hit(retained, floor, side):
        missing = required & ~mask(retained)
        blocked = {f for (_, families, _), _ in retained for f in families}
        occupied = Counter(m[0] for m, _ in retained)
        total = success = 0
        for r in rows:
            affix, families, bit = key(r)
            if (r["min_item_level"] < floor or side and affix != side
                    or occupied[affix] >= capacity[affix] or blocked & families):
                continue
            if r["weight"] is None:
                return None
            total += r["weight"]
            if bit == missing:
                success += r["weight"]
        return success / total if total else None

    @lru_cache(maxsize=None)
    def last(mods, used_omen):
        missing = required & ~mask(mods)
        if not missing:
            return (("complete", 1.0, 0),)
        choices = [("restart", 0.0, 0)]
        if missing.bit_count() > 1:
            return tuple(choices)
        for code in actions:
            orb, _, omen = code.partition("+")
            if used_omen and omen and omen_limit == 1:
                continue
            side = OMENS[omen][1] if omen else None
            if orb in CHAOS:
                # The omen selects the removal side only. Recompute the pool after each removal.
                chances = [hit(mods[:i] + mods[i+1:], CHAOS[orb], None)
                           for i, (mod, locked) in enumerate(mods)
                           if not locked and (not side or mod[0] == side)]
                if not chances or None in chances:
                    continue
                chance = fsum(chances) / len(chances)
            else:
                chance = hit(mods, FLOORS[orb], side)
                if chance is None:
                    continue
            if chance:
                choices.append((code, chance, prices[code]))
        return tuple(choices)

    comparisons = []
    for option in options:
        code = option["action"]
        if code not in prices:
            continue
        orb, _, omen = code.partition("+")
        side = OMENS[omen][1] if omen else None
        view = preview(db, snapshot, text, orb, side)
        branches = view["branches"]
        decisions = defaultdict(float)
        # Each possible first result has its own affordable second-action frontier.
        improvements = defaultdict(float)
        shifts = defaultdict(Counter)
        first_cost = prices[code]
        improvements[first_cost] = 0.0
        for branch in branches:
            retained = initial.copy()
            retained.remove((key(branch["selected"]), False))
            additions = view["outcomes"] if orb in PERFECT else branch.get("replacement", [None])
            for added in additions:
                state = retained + [(key(added), False)] if added else retained
                mass = branch["probability"] * (added["probability"] if added else 1)
                responses = last(tuple(state), bool(omen))
                if restart is not None:
                    best_response = max(responses, key=lambda x: x[1] * restart - float(x[2]))
                    decisions[best_response] += mass
                previous, previous_action = 0.0, "stop"
                shifts[first_cost]["stop"] += mass
                for action, chance, cost in sorted(responses, key=lambda x: x[2]):
                    if chance > previous:
                        threshold = first_cost + cost
                        improvements[threshold] += mass * (chance - previous)
                        shifts[threshold][previous_action] -= mass
                        shifts[threshold][action] += mass
                        previous, previous_action = chance, action
        frontier = []
        chance = 0.0
        follow = Counter()
        for threshold, gain in sorted(improvements.items()):
            chance += gain
            follow.update(shifts[threshold])
            frontier.append(dict(cost=float(threshold), probability=min(chance, 1.0),
                                 follow_up={k: v for k, v in follow.items() if v > 1e-14}))
        report["repair_curves"].append(dict(first=code, points=frontier))
        if restart is None:
            continue
        success = min(1.0, fsum(p * mass for (_, p, _), mass in decisions.items()))
        expense = float(prices[code]) + fsum(c * mass for (_, _, c), mass in decisions.items())
        future = expense + (1 - success) * restart
        follow = defaultdict(float)
        for (next_action, _, _), mass in decisions.items():
            follow[next_action] += mass
        comparisons.append(dict(first=code, follow_up=dict(follow), repair_success=success,
                                repair_spend=expense, expected_cost=future, savings=restart - future))
    if restart is not None:
        comparisons.sort(key=lambda r: r["expected_cost"])
        cheapest = comparisons[0]["first"] if comparisons and comparisons[0]["savings"] > 0 else "restart"
        report["restart"].update(alternatives=comparisons, lowest_cost=cheapest)
    return report


def budget_pick(report, remaining):
    """Maximize completion within two operations, without assuming any future replacement."""
    if remaining is None or not report.get("repair_curves"):
        return
    candidates = []
    for option in report["repair_curves"]:
        for point in option["points"]:
            if point["cost"] <= float(remaining) and point["probability"] > 0:
                candidates.append(dict(first=option["first"], **point))
    report["best_repair"] = max(
        candidates, key=lambda x: (x["probability"], -x["cost"]), default=None)
