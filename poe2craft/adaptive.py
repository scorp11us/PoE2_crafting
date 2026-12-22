"""One-bow add-only policy. Choose the next action after each observed outcome."""

from collections import defaultdict
from functools import lru_cache
from math import lcm
from typing import NamedTuple

from .currency import FLOORS, PARENT, ROLLS
from .essences import ESSENCES
from .omens import COMBINATIONS, label


class Decision(NamedTuple):
    action: str
    probability: float
    preferred: float
    optional: float
    rolls: float
    spend: float | None


STOP = Decision("stop", 0, 0, 0, 0, 0)


def _rank(choice):
    # A difference in floating point summation order should not decide a tie.
    def score(p):
        return float(format(p, ".12g"))

    return (score(choice.probability), score(choice.preferred), score(choice.optional),
            -score(choice.spend) if choice.spend is not None else -float("inf"),
            -score(choice.rolls), choice.action not in COMBINATIONS)


def recommend(report, pools, limits, rows, flag, grade, prices, remaining, omen_limit):
    """Maximize completion probability under a hard per-branch spending cap."""
    goals = report["goals"]
    required, preferred, optional = (sum(1 << i for i, g in enumerate(goals) if g["priority"] == priority)
                                     for priority in ("required", "preferred", "optional"))
    present = sum(1 << i for i, g in enumerate(goals) if g["met"])
    start = report["item"]["rarity"]
    # Integers avoid rounding at decimal budget boundaries in the state cache.
    scale = lcm(*(p.denominator for p in prices.values()),
                remaining.denominator if remaining is not None else 1)
    funds = None if remaining is None else int(remaining * scale)
    families = {f for row in rows for f in row["families"]}
    codes = {f: 1 << i for i, f in enumerate(sorted(families))}

    def encode(group):
        return sum(codes[f] for f in group)

    actions = defaultdict(list)
    targets = set()
    for code, pool in pools.items():
        orb = code.partition("+")[0]
        if orb in ESSENCES:
            source, target = "magic", "rare"
        else:
            desired = PARENT[orb] if grade == "standard" else grade + "_" + PARENT[orb]
            if grade != "compare" and orb != desired:
                continue
            _, source, target = ROLLS[orb]
        if not pool or (funds is not None and code not in prices):
            continue
        cost = int(prices[code] * scale) if code in prices else None
        draws = []
        for (side, group, bit), weight in pool.items():
            family = encode(group)
            draws.append((side, family, bit, weight))
            if bit & required:
                targets.add((side, family, bit))
        actions[source].append((code, target, cost, int(code in COMBINATIONS), draws))

    # Above this bound every remaining sequence fits. Merge surplus-budget states.
    max_price = {rarity: max((cost or 0 for _, _, cost, _, _ in actions[rarity]), default=0)
                 for rarity in ("normal", "magic", "rare")}
    max_price["magic"] = max(max_price["magic"], max_price["rare"])
    max_price["normal"] = max(max_price.values())

    @lru_cache(maxsize=None)
    def complete(mask):
        return Decision("complete", 1, (mask & preferred).bit_count(), (mask & optional).bit_count(), 0, 0)

    def follow(target, prefixes, suffixes, blocked, mask, left, budget):
        missing = required & ~mask
        if not missing:
            return complete(mask)
        free = limits["rare"][0] - prefixes, limits["rare"][1] - suffixes
        if sum(free) < missing.bit_count():
            return STOP
        if budget is not None:
            budget = min(budget, max_price[target] * sum(free))
        return solve(target, prefixes, suffixes, blocked, mask, left, budget)

    @lru_cache(maxsize=None)
    def solve(rarity, prefixes, suffixes, blocked, mask, left, budget):
        free = limits["rare"][0] - prefixes, limits["rare"][1] - suffixes
        possible = mask
        for side, family, bit in targets:
            if free[side] > 0 and not blocked & family:
                possible |= bit
        if possible & required != required:
            return STOP
        best = STOP
        for code, target, cost, omen, draws in actions[rarity]:
            if omen > left or (budget is not None and cost > budget):
                continue
            available = prefixes < limits[target][0], suffixes < limits[target][1]
            if not any(available):
                continue
            rest = None if budget is None else budget - cost
            total = success = pref = opt = rolls = spend = 0
            priced = cost is not None
            for side, family, bit, weight in draws:
                if not available[side] or blocked & family:
                    continue
                if weight is None:
                    raise ValueError("Unknown weights in the reachable pool")
                child = follow(target, prefixes + (side == 0), suffixes + side,
                               blocked | family, mask | bit, left - omen, rest)
                total += weight
                success += weight * child.probability
                pref += weight * child.preferred
                opt += weight * child.optional
                rolls += weight * child.rolls
                if child.spend is None:
                    priced = False
                else:
                    spend += weight * child.spend
            if not success:
                continue
            choice = Decision(code, min(1.0, success / total), pref / total, opt / total,
                              1 + rolls / total, (cost / scale + spend / total) if priced else None)
            if best is STOP or _rank(choice) > _rank(best):
                best = choice
        return best

    best = follow(start, 0, 0, 0, present, omen_limit, funds)
    if best is STOP:
        solve.cache_clear()
        return {"unavailable": "No priced add-only finish fits the remaining budget." if funds is not None
                else "No add-only finish with the selected actions."}

    # Expand only the first decision for display. Identical successor states
    # retain all their tier IDs so callers can match an actual copied item.
    code, target, cost, omen, draws = next(a for a in actions[start] if a[0] == best.action)
    orb = code.partition("+")[0]
    total = sum(w for side, _, _, w in draws if limits[target][side] > 0)
    by_state = defaultdict(list)
    for row in rows:
        if orb in ESSENCES:
            spec = ESSENCES[orb]
            if row["group_id"] != spec.group or row["min_item_level"] != spec.mod_level:
                continue
        elif row["min_item_level"] < FLOORS[orb]:
            continue
        state = int(row["affix"] == "suffix"), encode(row["families"]), flag(row)
        if row["weight"] is not None or orb in ESSENCES:
            by_state[state].append(dict(mod_id=row["mod_id"], name=row["name"], tier=row["tier"],
                                        probability=1.0 if orb in ESSENCES else row["weight"] / total))

    branches = []
    for side, family, bit, weight in draws:
        if limits[target][side] <= 0:
            continue
        child = follow(target, int(side == 0), side, family, present | bit, omen_limit - omen,
                       None if funds is None else funds - cost)
        branches.append(dict(outcomes=by_state[side, family, bit], probability=weight / total,
                             goal=bit.bit_length() - 1 if bit & ~present else None,
                             next_action=child.action, finish_probability=child.probability,
                             next_cost=float(prices[child.action]) if child.action in prices else None))
    solve.cache_clear()
    fixed = next((s for s in report["strategies"]
                  if sum(a in COMBINATIONS for a in s["plan"]) <= omen_limit
                  and (remaining is None or all(a in prices for a in s["plan"])
                       and sum(prices[a] for a in s["plan"]) <= remaining)), None)
    return dict(first=code, probability=best.probability, expected_rolls=best.rolls,
                expected_spend=best.spend, first_cost=None if cost is None else cost / scale,
                remaining=None if remaining is None else float(remaining), omen_limit=omen_limit,
                fixed_probability=fixed["probability"] if fixed else None,
                fixed_plan=fixed["plan"] if fixed else None, branches=branches)


def summary_lines(report):
    plan = report["adaptive"]
    if "unavailable" in plan:
        return ["Adaptive plan paused. " + plan["unavailable"]]
    price = "unknown cost" if plan["first_cost"] is None else f"{plan['first_cost']:g} Ex"
    lines = ["Adaptive plan • one bow, additions only",
             f"Next   {label(plan['first'])}   {price}",
             f"Finish all required goals   {plan['probability']:.6%}"]
    if plan["fixed_probability"] is not None:
        lines.append(f"Best fixed plan   {plan['fixed_probability']:.6%}   " + " → ".join(plan["fixed_plan"]))
    else:
        lines.append("No fully priced fixed plan fits this budget.")
    if plan["remaining"] is not None:
        lines.append(f"Available for additions   {plan['remaining']:g} Ex")
    lines.append(f"Directional omens allowed on this path   {plan['omen_limit']}")
    spend = "unknown cost" if plan["expected_spend"] is None else f"{plan['expected_spend']:.4g} Ex"
    lines.append(f"Average from here   {plan['expected_rolls']:.2f} rolls   {spend}")
    lines.append("After this roll • outcome chance → next action • chance to finish from there")
    grouped = defaultdict(list)
    for branch in plan["branches"]:
        grouped[branch["goal"], branch["next_action"]].append(branch)
    # Put target hits first. Distinguish a wrong tier from a successful roll
    # of the same family, even when both branches choose different actions.
    # Describe the largest residual group by exclusion instead of listing
    # every unrelated modifier in the catalog.
    residual = max((key for key in grouped if key[0] is None),
                   key=lambda key: len(grouped[key]), default=None)
    for (goal, action), branches in sorted(grouped.items(),
                                            key=lambda pair: (pair[0][0] is None, pair[0] == residual)):
        mass = sum(b["probability"] for b in branches)
        chance = sum(b["probability"] * b["finish_probability"] for b in branches) / mass
        names = defaultdict(set)
        for branch in branches:
            for outcome in branch["outcomes"]:
                names[outcome["name"]].add(outcome["tier"])
        parts = []
        for name, tiers in sorted(names.items()):
            ordered = sorted(tiers)
            if len(tiers) > 1 and len(tiers) == max(tiers) - min(tiers) + 1:
                ranks = f"T{ordered[0]}–T{ordered[-1]}"
            else:
                ranks = "/".join(f"T{t}" for t in ordered)
            parts.append(f"{name} {ranks}")
        name = ", ".join(parts)
        if (goal, action) == residual and len(parts) > 3:
            name = "All other rolls"
        response = {"complete": "Goals met", "stop": "Stop additions"}.get(action)
        if not response:
            cost = branches[0]["next_cost"]
            price = "unknown cost" if cost is None else f"{cost:g} Ex"
            response = f"{label(action)} ({price})"
        lines.append(f"    {name}   {mass:.5%} → {response}   {chance:.5%}")
    lines.append("Copy the result to update the recommendation for the actual tier.")
    return lines
