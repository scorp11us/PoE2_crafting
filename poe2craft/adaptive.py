"""Finite crafting policy with optional repairs and a replacement bow. Choose the next action after each observed outcome."""

from bisect import bisect_right
from collections import Counter, defaultdict
from functools import lru_cache
from math import lcm
from typing import NamedTuple

from .analysis import slots
from .currency import CHAOS, FLOORS, PARENT, ROLLS
from .guaranteed import REPLACEMENTS
from .essences import ESSENCES
from .openers import joint_draws, outcomes as opening_outcomes
from .omens import COMBINATIONS, OMENS, label, variants


class Decision(NamedTuple):
    action: str
    probability: float
    preferred: float
    optional: float
    rolls: float
    spend: float | None
    repair_probability: float = 0
    restart_probability: float = 0


STOP = Decision("stop", 0, 0, 0, 0, 0)


def _rank(choice):
    # A difference in floating point summation order should not decide a tie.
    def score(p):
        return float(format(p, ".12g"))

    return (score(choice.probability), score(choice.preferred), score(choice.optional),
            -score(choice.spend) if choice.spend is not None else -float("inf"),
            -score(choice.rolls), choice.action not in COMBINATIONS)


def _bits(mask):
    while mask:
        bit = mask & -mask
        yield bit
        mask ^= bit


def _mean(outcomes):
    """Combine mutually exclusive branches, keeping failed rolls in the denominator."""
    total = success = pref = opt = rolls = spend = repairs = restarts = 0
    priced = True
    for weight, child in outcomes:
        if child is None:
            return None
        total += weight
        success += weight * child.probability
        pref += weight * child.preferred
        opt += weight * child.optional
        rolls += weight * child.rolls
        repairs += weight * child.repair_probability
        restarts += weight * child.restart_probability
        if child.spend is None:
            priced = False
        else:
            spend += weight * child.spend
    if not total:
        return None
    return Decision("", min(1.0, success / total), pref / total, opt / total, rolls / total,
                    spend / total if priced else None, repairs / total, restarts / total)


@lru_cache(maxsize=1)
def _continuations(model):
    """Keep only the latest model's small, reusable decisions across clipboard updates."""
    return {}


def recommend(report, pools, limits, rows, flag, grade, prices, remaining, omen_limit,
              *, omens=(), repairs=0, fresh=None, openings=None, alchemy_omens=(), unpriced=()):
    """Maximize completion probability under a hard per-branch spending cap."""
    item = report["item"]
    goals = report["goals"]
    required, preferred, optional = (sum(1 << i for i, g in enumerate(goals) if g["priority"] == priority)
                                     for priority in ("required", "preferred", "optional"))
    prices = dict(prices)
    if fresh is not None:
        prices["restart"] = fresh
    scale = lcm(*(p.denominator for p in prices.values()),
                remaining.denominator if remaining is not None else 1)
    funds = None if remaining is None else int(remaining * scale)
    costs = {code: int(price * scale) for code, price in prices.items()}

    # Each bit represents a removable modifier, not just a blocked family.
    # A roll that misses the target tier has a different bit from a hit.
    keys = {key: 1 << i for i, key in enumerate(pools["exalt"])}
    special = {}
    for row in rows:
        code = row["mod_id"]
        if code in REPLACEMENTS or code.startswith("desecrated:"):
            key = int(row["affix"] == "suffix"), frozenset(row["families"]), flag(row)
            keys.setdefault(key, 1 << len(keys))
            if code in costs or code in unpriced or (key[2] and any(k.startswith(code + "+") for k in unpriced)):
                special[code] = key
    side_masks = [0, 0]
    conflicts = {}
    goal_bits = {}
    for (side, families, goal), bit in keys.items():
        side_masks[side] |= bit
        goal_bits[bit] = goal
        conflicts[bit] = sum(other for (_, group, _), other in keys.items() if not families.isdisjoint(group))

    def bit_for(row):
        return keys[int(row["affix"] == "suffix"), frozenset(row["families"]), flag(row)]

    lookup = {(r["mod_id"], r["tier"]): r for r in rows}
    initial = locked = 0
    original = {}
    for entry in item["explicit"]:
        match = entry["matches"][0]
        row = lookup[match["mod_id"], match["tier"]]
        bit = bit_for(row)
        initial |= bit
        if entry["input"]["fractured"]:
            locked |= bit
        original[bit] = dict(mod_id=row["mod_id"], name=row["name"], tier=row["tier"])

    @lru_cache(maxsize=None)
    def state(mods):
        mask = 0
        for bit in _bits(mods):
            mask |= goal_bits[bit]
        return mask, (mods & side_masks[0]).bit_count(), (mods & side_masks[1]).bit_count()

    actions = defaultdict(list)
    draws = {}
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
        if not pool:
            continue
        # Chaos uses the corresponding Exalted pool even if Exalted is unpriced.
        draws[code] = [(key[0], keys[key], conflicts[keys[key]], weight)
                       for key, weight in pool.items()]
        if funds is None or code in costs:
            actions[source].append((code, target))
        for key in pool:
            if key[2] & required:
                targets.add((key[0], conflicts[keys[key]], key[2]))

    removal = {}
    for orb in ("annul", *CHAOS):
        if orb != "annul" and grade != "compare" and orb != ("chaos" if grade == "standard" else grade + "_chaos"):
            continue
        for (code,) in variants([orb], omens):
            if code not in costs and code not in unpriced:
                continue
            omen = code.partition("+")[2]
            side_mask = side_masks[int(OMENS[omen][1] == "suffix")] if omen else sum(side_masks)
            removal[code] = side_mask, None if orb == "annul" else orb.replace("chaos", "exalt")
    for orb, (side, _, goal) in special.items():
        bit = keys[special[orb]]
        draws[orb] = [(side, bit, conflicts[bit], 1)]
        if goal & required:
            targets.add((side, conflicts[bit], goal))
        for (code,) in variants([orb], omens):
            if code in costs or code in unpriced:
                omen = code.partition("+")[2]
                select = side_masks[int(OMENS[omen][1] == "suffix")] if omen else sum(side_masks)
                removal[code] = select, orb
    if not removal:
        repairs = 0

    # Non-target families with identical weights in every selected pool
    # are interchangeable if they conflict only with themselves. Keep their
    # multiplicity, and retain actual IDs in the first-roll report.
    equivalent = defaultdict(list)
    for key, bit in keys.items():
        side, _, goal = key
        if not goal and conflicts[bit] == bit and not (locked & bit):
            weights = tuple(int(key == special[a]) if a in special else pools[a].get(key, 0)
                            for a in draws)
            equivalent[side, weights].append(bit)
    groups = [(sum(bits), [sum(bits[:i]) for i in range(len(bits) + 1)])
              for bits in equivalent.values() if len(bits) > 1]

    @lru_cache(maxsize=None)
    def canonical(mods):
        for group, representatives in groups:
            mods = (mods & ~group) | representatives[(mods & group).bit_count()]
        return mods

    # A replacement is an ordinary Normal bow. Item-specific slot adjustments
    # and fractures do not transfer. The replacement is planned add-only.
    plain = {r: tuple(slots(r, Counter(), Counter()).values()) for r in ("magic", "rare")}
    capacities = (limits, plain)
    fresh_alchemy = tuple(code for (code,) in variants(["alchemy"], alchemy_omens)
                          if fresh is not None and code in costs)

    @lru_cache(maxsize=3)
    def fresh_draws(code):
        # A fresh Normal bow has no fractures, explicit modifiers or slot changes.
        # Reuse the joint distribution across budgets and remaining omen counts.
        side = OMENS[COMBINATIONS[code][1]][1] if code in COMBINATIONS else None
        pool = [(key[0], keys[key], conflicts[keys[key]], weight)
                for key, weight in pools["exalt"].items()]
        return joint_draws(0, 4, plain["rare"], side, pool, side_masks)

    # Only the affordability of complete currency sequences matters. All
    # budgets between two successive thresholds allow identical decisions.
    # Ignore actual modifiers here to get a superset of possible spends.
    @lru_cache(maxsize=None)
    def thresholds(rarity, free, left, fixes, replaced):
        moves = set()
        if replaced and rarity == "normal":
            for code in fresh_alchemy:
                omen = code in COMBINATIONS
                if left >= omen:
                    moves.add((costs[code], "rare", free - 4, left - omen, 0, True))
        if free:
            for code, target in actions[rarity]:
                omen = code in COMBINATIONS
                if left >= omen:
                    moves.add((costs[code], target, free - 1, left - omen, fixes, replaced))
        if fixes and rarity == "rare":
            for code, (_, pool) in removal.items():
                omen = code in COMBINATIONS
                if left >= omen:
                    moves.add((costs[code], "rare", free + (pool is None), left - omen, fixes - 1, False))
        if fresh is not None and not replaced:
            moves.add((costs["restart"], "normal", sum(plain["rare"]), left, 0, True))
        amounts = {0}
        for price, *state_key in moves:
            if price > funds:
                continue
            tail = thresholds(*state_key)
            if tail is None:
                return None
            amounts.update(price + amount for amount in tail if price + amount <= funds)
            if len(amounts) > 4096:
                # Highly fractional prices can yield many unique sums. Retain
                # the exact budget as cache key instead of approximating it.
                return None
        return sorted(amounts)

    @lru_cache(maxsize=None)
    def complete(mask):
        return Decision("complete", 1, (mask & preferred).bit_count(), (mask & optional).bit_count(), 0, 0)

    @lru_cache(maxsize=None)
    def effective_budget(rarity, free, left, budget, fixes, replaced):
        amounts = thresholds(rarity, free, left, fixes, replaced)
        if amounts is None:
            return budget
        return amounts[bisect_right(amounts, budget) - 1]

    def follow(rarity, mods, left, budget, fixes, replaced):
        mask, _, _ = state(mods)
        if mask & required == required:
            return complete(mask)
        free = sum(capacities[replaced]["rare"]) - mods.bit_count()
        if (replaced or fresh is None) and (required & ~mask).bit_count() > free + fixes:
            return STOP
        if budget is not None:
            budget = effective_budget(rarity, free, left, budget, fixes, replaced)
            if not budget:
                return STOP
        return solve(rarity, canonical(mods), left, budget, fixes, replaced)

    def eligible(pool, target, mods, replaced):
        _, p, s = state(mods)
        allowed = capacities[replaced][target]
        available = p < allowed[0], s < allowed[1]
        for side, bit, excluded, weight in draws.get(pool, ()):
            if not available[side] or excluded & mods:
                continue
            if weight is None:
                raise ValueError("Unknown weights in the reachable pool")
            yield bit, weight

    @lru_cache(maxsize=60000)
    def replacement(pool, retained, left, budget, fixes):
        # Normalize separately after each possible removal. Erasure only
        # restricts which modifier leaves, never which side replaces it.
        return _mean((w, follow("rare", retained | bit, left, budget, fixes, False))
                     for bit, w in eligible(pool, "rare", retained, False))

    def removable(mods, select, pool):
        eligible_mask = mods & select & ~locked
        if pool in special:
            side, bit, excluded, _ = draws[pool][0]
            if excluded & mods:
                return 0
            if (mods & side_masks[side]).bit_count() >= limits["rare"][side]:
                eligible_mask &= side_masks[side]
        return eligible_mask

    def candidates(rarity, mods, left, budget, fixes, replaced):
        def afford(code):
            return (left or code not in COMBINATIONS) and (budget is None or costs[code] <= budget)

        def rest(code):
            return None if budget is None else budget - costs[code]

        if not replaced and fresh is not None and mods and afford("restart"):
            yield "restart", follow("normal", 0, left, rest("restart"), 0, True)

        if replaced and rarity == "normal":
            for code in fresh_alchemy:
                if not afford(code):
                    continue
                allowance = left - (code in COMBINATIONS)
                balance = rest(code)
                result = _mean((mass, follow("rare", rolled, allowance, balance, 0, True))
                               for rolled, mass in fresh_draws(code).items())
                if result is not None:
                    yield code, result

        mask, p, s = state(mods)
        capacity = capacities[replaced]["rare"]
        free = capacity[0] - p, capacity[1] - s
        missing = required & ~mask
        if missing.bit_count() > sum(free) + fixes:
            return
        possible = mask
        for side, excluded, goal in targets:
            if (free[side] or fixes) and not excluded & (mods if not fixes else locked):
                possible |= goal
        if possible & required != required:
            return

        for code, target in actions[rarity]:
            if not afford(code):
                continue
            balance, allowance = rest(code), left - (code in COMBINATIONS)
            result = _mean((w, follow(target, mods | bit, allowance, balance, fixes, replaced))
                           for bit, w in eligible(code, target, mods, replaced))
            if result is not None:
                yield code, result
        if not fixes or rarity != "rare":
            return
        for code, (select, pool) in removal.items():
            if not afford(code) or (pool is None and mods.bit_count() == 1):
                continue
            balance, allowance = rest(code), left - (code in COMBINATIONS)
            result = _mean((1, replacement(pool, mods ^ bit, allowance, balance, fixes-1) if pool else
                            follow("rare", mods ^ bit, allowance, balance, fixes-1, False))
                           for bit in _bits(removable(mods, select, pool)))
            if result is not None:
                yield code, result

    root = item["rarity"], initial, omen_limit, funds, repairs, False
    options = []
    # Only numerical decisions are shared. Model identity includes bit order,
    # family conflicts, weights, priorities, fractures, prices and legal moves.
    # Item text and session details never enter this cache. Budget, remaining
    # repairs and omens are part of each decision key below.
    shared = _continuations((
        tuple(keys), locked, required, preferred, optional, scale, tuple(costs.items()),
        tuple(tuple(c.items()) for c in capacities),
        tuple((code, tuple(pool)) for code, pool in draws.items()),
        tuple((source, tuple(moves)) for source, moves in actions.items()),
        tuple(removal.items()), fresh_alchemy,
        tuple(pools["exalt"].items()) if fresh_alchemy else (),
    ))

    @lru_cache(maxsize=None)
    def solve(rarity, mods, left, budget, fixes, replaced):
        key = rarity, mods, left, budget, fixes, replaced
        # Always enumerate the current bow to show every first action.
        reusable = key != root and mods.bit_count() <= 3
        if reusable and key in shared:
            return shared[key]
        best = STOP
        for code, child in candidates(rarity, mods, left, budget, fixes, replaced):
            cost = costs.get(code)
            spend = None if cost is None or child.spend is None else cost / scale + child.spend
            choice = child._replace(action=code, rolls=child.rolls + (code != "restart"), spend=spend,
                                    repair_probability=1 if code in removal else child.repair_probability,
                                    restart_probability=1 if code == "restart" else child.restart_probability)
            if key == root:
                options.append(choice)
            if choice.probability:
                if best is STOP or choice.probability > best.probability * (1 + 1e-11):
                    best = choice
                elif choice.probability >= best.probability * (1 - 1e-11) and _rank(choice) > _rank(best):
                    best = choice
        if reusable and len(shared) < 20000:
            shared[key] = best
        return best

    best = solve(*root)
    best_groups = None
    opening_risk = 0

    def lookup_bit(row):
        return bit_for(lookup[row["mod_id"], row["tier"]])

    # The current bow has exact modifier levels and tags. Evaluate these
    # operations before merging future states that intentionally drop them.
    for code, view in (openings or {}).items():
        orb = code.partition("+")[0]
        repair = orb in CHAOS or orb == "annul"
        left = omen_limit - (code in COMBINATIONS)
        balance = None if funds is None else funds - costs[code]
        groups_by_result = defaultdict(list)
        risks = 0
        for removed, mods, mass in opening_outcomes(view, initial, pools, keys, conflicts,
                                                     limits["rare"], lookup_bit, side_masks):
            child = follow("rare", mods, left, balance, repairs - repair, False)
            if state(removed)[0] & required:
                risks += mass
            groups_by_result[state(mods)[0], child.action].append((mass, child))
        mean = _mean(pair for group in groups_by_result.values() for pair in group)
        if mean is None:
            continue
        choice = mean._replace(action=code, rolls=mean.rolls + 1,
                               spend=None if mean.spend is None or code not in costs else costs[code] / scale + mean.spend,
                               repair_probability=1 if repair else mean.repair_probability)
        options.append(choice)
        if choice.probability and (best is STOP or _rank(choice) > _rank(best)):
            best, best_groups, opening_risk = choice, groups_by_result, min(1, risks)
    if best is STOP:
        solve.cache_clear()
        replacement.cache_clear()
        return {"unavailable": "No priced finish fits the remaining budget." if funds is not None
                else "No finish with the selected actions."}

    def describe(outcomes, probability, child, removed=None, goal=0):
        return dict(outcomes=outcomes, probability=probability, removed=removed,
                    goal=goal.bit_length() - 1 if goal else None, next_action=child.action,
                    finish_probability=child.probability,
                    next_cost=float(prices[child.action]) if child.action in prices else None)

    code = best.action
    allowance = omen_limit - (code in COMBINATIONS)
    balance = None if funds is None else funds - costs[code]
    branches = []
    removal_risk = 0
    if best_groups is not None:
        removal_risk = opening_risk
        for (mask, action), group in best_groups.items():
            mass = sum(w for w, _ in group)
            child = _mean(group)._replace(action=action)
            branch = describe([], mass, child)
            branch["matched_goals"] = [i for i in range(len(goals)) if mask & (1 << i)]
            branches.append(branch)
    elif code == "restart":
        branches.append(describe([], 1, follow("normal", 0, allowance, balance, 0, True)))
    else:
        if code in removal:
            select, pool = removal[code]
            selected = list(_bits(removable(initial, select, pool)))
            removal_risk = sum(bool(goal_bits[bit] & required) for bit in selected) / len(selected)
            target = "rare"
        else:
            selected, pool = [0], code
            target = next(t for a, t in actions[item["rarity"]] if a == code)
        after = repairs - (code in removal)
        grouped = defaultdict(list)
        if pool:
            orb = pool.partition("+")[0]
            for row in rows:
                if orb in REPLACEMENTS:
                    if row["mod_id"] != orb:
                        continue
                elif row["mod_id"] in REPLACEMENTS or row["mod_id"].startswith("desecrated:"):
                    continue
                elif orb in ESSENCES:
                    spec = ESSENCES[orb]
                    if row["group_id"] != spec.group or row["min_item_level"] != spec.mod_level:
                        continue
                elif row["min_item_level"] < FLOORS[orb]:
                    continue
                grouped[bit_for(row)].append(row)
        for removed in selected:
            retained = initial ^ removed
            outcomes = list(eligible(pool, target, retained, False)) if pool else [(0, 1)]
            total = sum(w for _, w in outcomes)
            for bit, weight in outcomes:
                child = follow(target, retained | bit, allowance, balance, after, False)
                tiers = [dict(mod_id=r["mod_id"], name=r["name"], tier=r["tier"],
                              probability=(1 if pool in ESSENCES or pool in REPLACEMENTS else r["weight"] / total) / len(selected))
                         for r in grouped[bit]]
                branches.append(describe(tiers, weight / total / len(selected), child,
                                         original.get(removed), goal_bits.get(bit, 0) & ~state(retained)[0]))
    solve.cache_clear()
    replacement.cache_clear()
    state.cache_clear()
    canonical.cache_clear()
    fixed = next((s for s in report["strategies"]
                  if sum(a in COMBINATIONS for a in s["plan"]) <= omen_limit
                  and (remaining is None or all(a in prices for a in s["plan"])
                       and sum(prices[a] for a in s["plan"]) <= remaining)), None)
    return dict(first=code, probability=best.probability, expected_rolls=best.rolls,
                expected_spend=best.spend, first_cost=float(prices[code]) if code in prices else None,
                remaining=None if remaining is None else float(remaining), omen_limit=omen_limit,
                removal_risk=removal_risk, repairs_left=repairs, fresh_available=fresh is not None, alternatives=[
                    dict(first=o.action, probability=o.probability, expected_spend=o.spend)
                    for o in sorted(options, key=_rank, reverse=True)],
                repair_probability=best.repair_probability, restart_probability=best.restart_probability,
                fixed_probability=fixed["probability"] if fixed else None,
                fixed_plan=fixed["plan"] if fixed else None, branches=branches)


def _chance(value, digits=5):
    """Keep small nonzero probabilities distinguishable from impossible events."""
    if 0 < value * 100 < 10 ** -digits:
        return f"{100 * value:.4g}%"
    return f"{value:.{digits}%}"


def _branch_lines(plan):
    """Summarize common continuations separately for each removed modifier."""
    by_removal = defaultdict(lambda: defaultdict(list))
    for branch in plan["branches"]:
        removed = branch["removed"]
        name = f"{removed['name']} T{removed['tier']}" if removed else None
        if "matched_goals" in branch:
            hits = ", ".join(str(i + 1) for i in branch["matched_goals"])
            name = "Goals met: " + hits if hits else "No goals met"
        by_removal[name][branch["goal"], branch["next_action"]].append(branch)
    for removed, grouped in by_removal.items():
        residual = max((key for key in grouped if key[0] is None),
                       key=lambda key: len(grouped[key]), default=None)
        for key in sorted(grouped, key=lambda k: (k[0] is None, k == residual)):
            branches = grouped[key]
            action = key[1]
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
            result = ", ".join(parts)
            if key == residual and len(parts) > 3:
                result = "All other rolls" if len(grouped) > 1 else "Any replacement roll"
            if "matched_goals" in branches[0]:
                result = removed
            elif removed:
                result = f"Removed {removed}" + (f" • added {result}" if result else "")
            if plan["first"] == "restart":
                result = "Fresh Normal bow"
            response = {"complete": "Goals met", "stop": "Stop on this path"}.get(action)
            if not response:
                cost = branches[0]["next_cost"]
                price = "unknown cost" if cost is None else f"{cost:g} Ex"
                response = f"{label(action)} ({price})"
            yield f"    {result}   {_chance(mass)} → {response}   {_chance(chance)}"


def summary_lines(report):
    plan = report["adaptive"]
    if "unavailable" in plan:
        return ["Adaptive plan paused. " + plan["unavailable"]]
    price = "unknown cost" if plan["first_cost"] is None else f"{plan['first_cost']:g} Ex"
    lines = ["Adaptive plan", f"Next   {label(plan['first'])}   {price}",
             f"Finish all required goals   {_chance(plan['probability'], 6)}"]
    if plan["fixed_probability"] is not None:
        lines.append(f"Best fixed add-only plan   {_chance(plan['fixed_probability'], 6)}   " + " → ".join(plan["fixed_plan"]))
    if plan["remaining"] is not None:
        lines.append(f"Available from here   {plan['remaining']:g} Ex")
    lines.append(f"Omens left   {plan['omen_limit']}")
    if plan["repairs_left"]:
        lines.append(f"Repairs left on this bow   {plan['repairs_left']}   •   "
                     f"chance of using a repair   {plan['repair_probability']:.4%}")
    if plan["fresh_available"]:
        lines.append(f"One fresh Normal bow allowed, no further repairs   •   "
                     f"chance of starting over   {plan['restart_probability']:.4%}")
    spend = "unknown cost" if plan["expected_spend"] is None else f"{plan['expected_spend']:.4g} Ex"
    lines.append(f"Average from here   {plan['expected_rolls']:.2f} rolls   {spend}")
    if plan["first"] == "restart":
        lines.append("Copy a new Normal bow of this base and item level. Confirm restart to record its price.")
    if plan["removal_risk"]:
        lines.append(f"First roll • risk of removing a required modifier   {plan['removal_risk']:.4%}")
    if plan["repairs_left"] or plan["fresh_available"] or len(plan["alternatives"]) > 1:
        lines.append("Chance to finish by first action, including later decisions")
        for option in plan["alternatives"]:
            lines.append(f"    {label(option['first'])}   {_chance(option['probability'], 6)}")
    lines.append("Outcome chance → next action • chance to finish from there")
    lines.extend(_branch_lines(plan))
    lines.append("Copy the result to update the recommendation for the actual tier.")
    return lines
