"""Plan ordinary add-one crafts by propagating probability across equivalent states."""

from collections import Counter, defaultdict
from fractions import Fraction
from functools import lru_cache

from .guaranteed import REPLACEMENTS, replacement_rows
from .bow_special import AUGMENTS, JAWBONES, REVEAL_OMENS, active_reveals
from .adaptive import recommend, summary_lines
from .analysis import ACTIONS, prepare_item, slots
from .catalog import normal_pool
from .bow_profile import PROFILE
from .bows import DISPUTED
from .currency import CHAOS, FLOORS, ROLLS, TRACKABLE, PARENT, preview_prepared, UnavailableRoll
from .openers import opening_actions
from .omens import ADVISOR_OMENS, OPENING_OMENS, COMBINATIONS, OMENS, expand_prices, label as action_label, variants
from .restart import budget_pick, compare_repairs
from .recovery import _fits, recovery_options
from .essences import ESSENCES, essence_row, upgrades
from .costs import _amount, _budget_probability

SUPPORTED_CLASSES = {"Bows"}


def _goals(rows, goals):
    if not isinstance(goals, list) or not 1 <= len(goals) <= 8:
        raise ValueError("Choose one to eight goals")
    resolved = []
    used = set()
    for goal in goals:
        if not isinstance(goal, dict) or set(goal) - {"mod", "tier", "priority", "alternatives"}:
            raise ValueError("Invalid goal fields")
        priority = goal.get("priority", "required")
        tier = goal.get("tier")
        if priority not in ("required", "preferred", "optional"):
            raise ValueError("Invalid priority")
        if tier is not None and (type(tier) is not int or tier < 1):
            raise ValueError("Choose a positive worst acceptable tier")
        alternatives = goal.get("alternatives", [])
        if not isinstance(alternatives, list):
            raise ValueError("Expected a list of alternatives")
        ids = set()
        for key in [goal.get("mod"), *alternatives]:
            if not isinstance(key, str) or not key.strip():
                raise ValueError("Provide a modifier ID or group")
            matches = {r["mod_id"] for r in rows if r["mod_id"] == key}
            if not matches:
                matches = {r["mod_id"] for r in rows if r["group_id"] == key and r["mod_id"] not in REPLACEMENTS}
            if len(matches) != 1:
                raise ValueError(f"Unknown or ambiguous modifier on this base: {key}")
            ids.update(matches)
        if used & ids:
            raise ValueError("Goals cannot share modifiers")
        used.update(ids)
        eligible = [r for r in rows if r["mod_id"] in ids and
                    (tier is None or r["tier"] <= tier)]
        if not eligible:
            raise ValueError("No matching tier on this base")
        resolved.append(dict(goal, priority=priority, ids=sorted(ids),
                             sides=sorted({r["affix"] for r in eligible}),
                             label=" or ".join(sorted({r["name"] for r in eligible})),
                             minimum_ilvl=min(r["min_item_level"] for r in eligible)))
    if not any(g["priority"] == "required" for g in resolved):
        raise ValueError("Choose at least one required goal")
    return resolved


def _paths(rarity, free):
    for action, (_, source, target) in ACTIONS.items():
        if rarity != source or free[target] <= 0:
            continue
        yield [action]
        for tail in _paths(target, {k: v - 1 for k, v in free.items()}):
            yield [action, *tail]


def _stepper(pools, limits, required, present, goal_count):
    """Reuse identical draw sequences within one item preview, independent of prices."""
    # Assign a bit to each exclusion family so draws need no temporary sets.
    families = {f for pool in pools.values() for _, group, _ in pool for f in group}
    codes = {name: 1 << i for i, name in enumerate(sorted(families))}
    pools = {a: {(side, sum(codes[f] for f in group), bit): weight
                 for (side, group, bit), weight in pool.items()} for a, pool in pools.items()}
    keys = {}
    canonical = {}
    for action, pool in pools.items():
        orb = action.split("+")[0]
        rarity = "rare" if orb in ESSENCES else ROLLS[orb][2]
        identity = rarity, tuple(pool.items())
        canonical[action] = keys.setdefault(identity, action)
    targets = {a: frozenset(k for k in pool if k[2] & required) for a, pool in pools.items()}

    @lru_cache(maxsize=40000)
    def final_draw(action, available, blocked):
        # No later exclusion depends on the identity of a missed modifier.
        weights = defaultdict(int)
        for (side, families, bit), weight in pools[action].items():
            if available[side] and not blocked & families:
                if weight is None:
                    raise ValueError("Unknown weights in the reachable pool")
                weights[bit] += weight
        total = sum(weights.values())
        return tuple((None, 0, bit, w / total) for bit, w in weights.items())

    def advance(states, i, action, remaining, future):
        after = defaultdict(float)
        orb = action.split("+")[0]
        free = limits["rare" if orb in ESSENCES else ROLLS[orb][2]]
        pool = pools[action]
        reached = hits = failed = stalled = 0.0
        bonus = [0.0] * goal_count
        rolls = [0.0] * goal_count
        for (prefixes, blocked, mask), mass in states.items():
            available = (free[0] > prefixes, free[1] > i - prefixes)
            if remaining:
                candidates = [(side, families, bit, weight)
                              for (side, families, bit), weight in pool.items()
                              if available[side] and not blocked & families]
                if any(w is None for *_, w in candidates):
                    raise ValueError("Unknown weights in the reachable pool")
                denominator = sum(w for *_, w in candidates)
            else:
                candidates = final_draw(action, available, blocked)
                denominator = 1
            if not candidates:
                stalled += mass
                continue
            reached += mass
            for side, families, bit, weight in candidates:
                chance = mass * weight / denominator
                if bit and not mask & bit:
                    rolls[bit.bit_length() - 1] += chance
                updated = mask | bit
                if updated & required == required:
                    hits += chance
                    for j in range(goal_count):
                        if updated & (1 << j):
                            bonus[j] += chance
                    continue
                missing = required & ~updated
                if missing.bit_count() <= remaining:
                    count = prefixes + (side == 0)
                    excluded = blocked | families
                    slots_left = (limits["rare"][0] - count, limits["rare"][1] - (i + 1 - count))
                    possible = 0
                    for s, fam, flag in future:
                        if slots_left[s] and not excluded & fam:
                            possible |= flag
                    if possible & missing == missing:
                        after[count, excluded, updated] += chance
                        continue
                failed += chance
        return after, reached, hits, failed, stalled, bonus, rolls

    cache = {}

    def steps(plan):
        sequence = tuple(canonical[a] for a in plan)
        future = frozenset()
        suffixes = []
        for action in reversed(sequence):
            suffixes.append(future)
            future = future | targets[action]
        if not targets[sequence[-1]]:
            return
        states = {(0, 0, present): 1.0}
        for i, action in enumerate(sequence):
            # Future goals and remaining rolls determine pruning of earlier draws.
            remaining = len(sequence) - i - 1
            key = sequence[:i+1], remaining, suffixes[remaining]
            if key not in cache:
                if len(cache) >= 128:
                    cache.clear()
                cache[key] = advance(states, i, action, remaining, suffixes[remaining])
            result = cache[key]
            states = result[0]
            yield result[1:]

    return steps


def _evaluate(plan, stepper, prices, base, budget, goals):
    successes, misses = [], defaultdict(float)
    total_cost = base
    mean_steps = 0
    bonus = [0.0] * len(goals)
    priced = all(a in prices for a in plan)
    steps = []
    for action, (reached, hits, failed, stalled, joint, rolls) in zip(plan, stepper(plan)):
        if not reached:
            return None
        if stalled:
            misses[total_cost] += stalled
        total_cost += prices.get(action, 0)
        if failed:
            misses[total_cost] += failed
        mean_steps += reached
        if hits:
            successes.append((total_cost, hits))
            bonus = [a + b for a, b in zip(bonus, joint)]
        steps.append(dict(action=action, reach=reached, first_success=hits,
                          goal_odds=[min(1.0, p / reached) for p in rolls],
                          cost=float(prices[action]) if action in prices else None))
    # A shorter prefix already covers every attainable success in this case.
    if not steps or not steps[-1]["first_success"]:
        return None
    failures = list(misses.items())
    total = sum(w for _, w in successes)
    if total > 1:
        successes = [(c, w / total) for c, w in successes]
    p = min(1.0, total)
    result = dict(plan=plan, steps=steps, probability=p, next_goal_odds=steps[0]["goal_odds"],
                  joint_success=bonus, mean_steps=mean_steps,
                  steps_to_success=mean_steps / p if p else None,
                  expected_cost=None, budget_chance=None)
    if priced and p:
        mean = sum(float(cost) * w for cost, w in successes + failures)
        result["expected_cost"] = mean / p
        if budget is not None:
            result["budget_chance"] = _budget_probability(successes, failures, budget)
    return result


def _goal_flag(goals):
    def flag(row):
        for i, g in enumerate(goals):
            if row["mod_id"] in g["ids"] and row["tier"] <= (g.get("tier") or 2**63):
                return 1 << i
        return 0

    return flag


def _draw_pools(db, snapshot, item, rows, flag, omens, essences, warnings):
    limits = {r: tuple(slots(r, item["slot_adjustments"], item["matched_counts"]).values())
              for r in ("magic", "rare")}
    pools = {a: {} for a in ROLLS}
    choices = defaultdict(set)
    for row in rows:
        bit = flag(row)
        side = int(row["affix"] == "suffix")
        families = frozenset(row["families"])
        key = side, families, bit
        weight = row["weight"]
        for a, pool in pools.items():
            if row["min_item_level"] >= FLOORS[a]:
                pool[key] = None if weight is None or pool.get(key, 0) is None else pool.get(key, 0) + weight
        choices[bit].add((side, families))
    for code, (orb, omen) in COMBINATIONS.items():
        if omen in omens and orb in ROLLS:
            side = int(OMENS[omen][1] == "suffix")
            pools[code] = {k: w for k, w in pools[orb].items() if k[0] == side}
    enabled = []
    if item["rarity"] in ("normal", "magic"):
        for code in essences:
            row = essence_row(db, snapshot, item["item_level"], rows, code)
            if row:
                side = int(row["affix"] == "suffix")
                pools[code] = {(side, frozenset(row["families"]), flag(row)): 1}
                enabled.append(code)
            else:
                warnings.append(f"{ESSENCES[code].name} unavailable. Check family, level, extras and bow profile.")
    return pools, limits, choices, enabled


def grade_odds(db, report, action):
    """One draw hitting any missing required goal, independent of later plan steps."""
    orb, _, omen = action.partition("+")
    family = "chaos" if orb in CHAOS else PARENT.get(orb)
    if omen == "greater_exaltation" and sum(not g["met"] for g in report["goals"]) > 1:
        return None  # Marginal inclusions overlap for a two-mod draw.
    if not family:
        return None
    item = report["item"]
    missing = [g for g in report["goals"] if not g["met"] and g["priority"] == "required"]
    if not missing:
        return None
    flag = _goal_flag(missing)
    snapshot = item["snapshot_id"]
    pool = normal_pool(db, snapshot, item["base_id"], item["item_level"],
                       blocked_families=tuple(item["blocked_families"]))
    odds = []
    for prefix in ("", "greater_", "perfect_"):
        try:
            roll = preview_prepared(db, snapshot, item, pool, prefix + family + ("+" + omen if omen else ""))
        except UnavailableRoll:
            odds.append(None)
            continue
        hits = sum(r["probability"] for r in roll["outcomes"] if flag(r))
        for branch in roll["branches"]:
            hits += branch["probability"] * sum(r["probability"] for r in branch["replacement"] if flag(r))
        odds.append(hits)
    return dict(action=action, odds=odds)


def update_adaptive(db, report, config, prices, remaining):
    """Replan after the ledger has accounted for the latest observed action."""
    report.pop("grade_comparison", None)
    if not config.get("adaptive") or report["status"] == "complete":
        return
    if config.get("budget") is not None and remaining is None:
        report["adaptive"] = {"unavailable": "Remaining budget unknown. Check unconfirmed actions and missing prices."}
        return
    item = report["item"]
    snapshot = item["snapshot_id"]
    # Removal reopens families. Build pools including the current modifiers,
    # then let the solver exclude occupied families separately in each state.
    rows = normal_pool(db, snapshot, item["base_id"], item["item_level"])
    flag = _goal_flag(report["goals"])
    enabled = config.get("omens") or []
    omens = [o for o in enabled if o in ADVISOR_OMENS]
    blank = dict(item, rarity="normal", matched_counts=Counter())
    pools, limits, _, _ = _draw_pools(db, snapshot, blank, rows, flag, omens, config.get("essences") or [], [])
    counts = report.get("ledger", {}).get("confirmed", {})
    left = max(0, config.get("omen_limit", 1) - sum(n for code, n in counts.items() if code in OMENS or code in REVEAL_OMENS))
    used = sum(n for code, n in counts.items() if code == "annul" or code in CHAOS or code in REPLACEMENTS)
    repairs = max(0, 2 - used)
    fresh = config.get("fresh_base_cost")
    if counts.get("restart"):
        fresh, repairs = None, 0
    unpriced = set()
    if config.get("overlay_options") and remaining is None:
        unpriced = {code for code, (_, omen) in COMBINATIONS.items() if omen in enabled}
    openings = opening_actions(db, snapshot, item, rows, config.get("grade", "standard"),
                               enabled, prices, remaining, left, repairs, unpriced=unpriced)
    active = {e["matches"][0]["mod_id"] for e in item["explicit"]}
    targets = {k for g in report["goals"] if not g["met"] for k in g["ids"] if k in REPLACEMENTS}
    # Only ordinary replacements explicitly targeted on a Rare bow. Never
    # substitute fictitious prices for an unknown cost in budgeted plans.
    if config.get("overlay_options") and remaining is None and item["rarity"] == "rare":
        unpriced.update(targets)
    extra = {code.partition("+")[0] for code in unpriced} & targets
    if REPLACEMENTS.keys() & (prices.keys() | active | extra):
        rows.extend(r for r in replacement_rows(db, snapshot, item["item_level"])
                    if r["mod_id"] in prices or r["mod_id"] in active | extra)
    rows.extend(active_reveals(item))
    report["adaptive"] = recommend(report, pools, limits, rows, flag, config.get("grade", "standard"),
                                   prices, remaining, left, omens=omens, repairs=repairs, openings=openings, unpriced=unpriced,
                                   fresh=None if fresh is None else _amount(fresh),
                                   alchemy_omens=tuple(o for o in enabled if OMENS[o][0] == "alchemy"))
    first = report["adaptive"].get("first")
    if first and config.get("grade") == "compare":
        report["grade_comparison"] = grade_odds(db, report, first)


def advise(db, snapshot, text, goals, *, rates=None, base_cost="0", budget=None, grade="standard",
           omens=None, fresh_base_cost=None, essences=None, omen_limit=1, adaptive=False, overlay_options=False):
    if type(adaptive) is not bool:
        raise ValueError("Adaptive mode must be true or false")
    if type(omen_limit) is not int or omen_limit not in (1, 2):
        raise ValueError("Choose one or two directional omens per plan")
    if essences is None:
        essences = []
    if not isinstance(essences, list) or any(not isinstance(e, str) or e not in ESSENCES for e in essences):
        raise ValueError("Choose supported bow essence IDs")
    essences = list(dict.fromkeys(essences))
    if fresh_base_cost is not None:
        _amount(fresh_base_cost)
    if omens is None:
        omens = []
    if not isinstance(omens, list) or any(not isinstance(o, str) or o not in ADVISOR_OMENS | OPENING_OMENS for o in omens):
        raise ValueError("Choose a list of supported directional omens")
    enabled_omens = list(dict.fromkeys(omens))
    omens = [o for o in enabled_omens if o in ADVISOR_OMENS]
    if grade not in ("standard", "greater", "perfect", "compare"):
        raise ValueError("Invalid currency grade")
    item, rows = prepare_item(db, snapshot, text)
    if item["class_id"] not in SUPPORTED_CLASSES or "unique" in item["base_id"].lower() or item["rarity"] == "unique":
        raise ValueError("Choose a non-unique bow")
    if item["issues"]:
        raise ValueError(" / ".join(item["issues"]))
    if rates is None:
        rates = {}
    if not isinstance(rates, dict) or set(rates) - TRACKABLE.keys() - OMENS.keys() - AUGMENTS - JAWBONES.keys() - REVEAL_OMENS.keys():
        raise ValueError("Use action names for rates")
    prices = {k: _amount(v) for k, v in rates.items()}
    prices.setdefault("exalt", Fraction(1))
    if prices["exalt"] != 1 or not all(prices.values()):
        raise ValueError("Use positive rates in Exalted Orbs, exalt equals 1")
    prices = expand_prices(prices)
    base = _amount(base_cost)
    funds = None if budget is None else _amount(budget)
    catalog = normal_pool(db, snapshot, item["base_id"], 2**63 - 1)
    catalog.extend(replacement_rows(db, snapshot, 72))
    raw_goals = goals
    goals = _goals(catalog, goals)
    catalog.extend(active_reveals(item))
    if overlay_options and item["rarity"] in ("normal", "magic"):
        # Only consider upgrades that can supply a requested tier.
        matches = _goal_flag(goals)
        for code in ESSENCES:
            row = essence_row(db, snapshot, item["item_level"], rows, code)
            if row and matches(row) and code not in essences:
                essences.append(code)
    required = sum(1 << i for i, g in enumerate(goals) if g["priority"] == "required")

    flag = _goal_flag(goals)

    # Find the first item level allowing the entire combination on a blank bow.
    capacity = slots("rare", item["slot_adjustments"], Counter())
    options = {1 << i: set() for i, g in enumerate(goals) if g["priority"] == "required"}
    minimum = None
    for row in sorted(catalog, key=lambda r: r["min_item_level"]):
        bit = flag(row)
        if bit in options:
            options[bit].add((row["affix"], frozenset(row["families"])))
            if _fits(list(options.values()), capacity, frozenset()):
                minimum = row["min_item_level"]
                break

    present = 0
    for entry in item["explicit"]:
        present |= flag(entry["matches"][0])
    for i, goal in enumerate(goals):
        goal["met"] = bool(present & (1 << i))
    result = dict(item=item, goals=goals, minimum_ilvl=minimum, verification="unverified", strategies=[])
    source = db.execute("SELECT source FROM snapshots WHERE id=?", (snapshot,)).fetchone()[0]
    result["bow_profile"] = "1.0" if PROFILE in source else "reference"
    result["warnings"] = []
    if omens:
        limit = "one directional omen" if omen_limit == 1 else "two directional omens on separate rolls"
        result["warnings"].append(f"Comparing up to {limit} per plan. Recheck after each roll.")
    if OPENING_OMENS.intersection(enabled_omens) or "alchemy" in prices:
        result["warnings"].append("Alchemy and first-action omens require Adaptive plan and rates. "
                                  "Alchemy is also considered immediately after restart. "
                                  "Recalculate after each roll.")
    if essences:
        result["warnings"].append("Essence guarantees refer to the modeled tier only. Check in-game eligibility.")
    if any(key in REPLACEMENTS for g in goals for key in g["ids"]):
        result["warnings"].append("Perfect Essence and Alloy targets need Adaptive plan, a rate and an eligible Rare bow. "
                                  "The fixed plan covers ordinary additions only.")
    if item["base"] in DISPUTED:
        result["warnings"].append("Conflicting base stats across exports. Check the displayed weapon.")
    if any(r["group_id"] == "CriticalStrikeChanceIncrease" and flag(r) for r in catalog):
        result["warnings"].append("Critical chance differs across exports (flat vs increased). "
                                  "Verify this target before spending currency.")
    if present & required == required:
        return dict(result, status="complete")

    def finish(status):
        result["status"] = status
        if adaptive:
            config = dict(adaptive=True, overlay_options=overlay_options, grade=grade, omens=enabled_omens, essences=essences,
                          omen_limit=omen_limit, fresh_base_cost=fresh_base_cost, budget=budget)
            update_adaptive(db, result, config, prices, None if funds is None else funds - base)
        return result

    pools, limits, choices, enabled = _draw_pools(
        db, snapshot, item, rows, flag, omens, essences, result["warnings"])
    needed = [choices[1 << i] for i, g in enumerate(goals)
              if not g["met"] and g["priority"] == "required"]
    if not _fits(needed, dict(enumerate(limits["rare"])), frozenset()):
        if item["rarity"] == "rare" and minimum is not None and minimum <= item["item_level"]:
            result["recovery"] = recovery_options(
                db, snapshot, text, item, catalog, flag, required, present, grade, omens,
                prices, None if funds is None else funds - base, include_perfect=overlay_options)
            fresh = None
            if fresh_base_cost is not None:
                blank = f"Rarity: Normal\n{item['base_id']}\n--------\nItem Level: {item['item_level']}"
                fresh = advise(db, snapshot, blank, raw_goals, rates=rates, base_cost=fresh_base_cost,
                               grade=grade, omens=omens, essences=essences, omen_limit=omen_limit)
            result.update(compare_repairs(db, snapshot, text, item, catalog, flag, required,
                                          grade, omens, prices, result["recovery"], fresh, omen_limit))
            budget_pick(result, None if funds is None else funds - base)
        return finish("blocked")
    stepper = _stepper(pools, limits, required, present, len(goals))
    seen_routes = set()
    for plan in _paths(item["rarity"], {r: sum(v) for r, v in limits.items()}):
        if len(plan) < len(needed):
            continue
        for variant in (("standard", "greater", "perfect") if grade == "compare" else (grade,)):
            actions = plan if variant == "standard" else [variant + "_" + a for a in plan]
            for upgraded in upgrades(actions, enabled):
                for route in variants(upgraded, omens, omen_limit):
                    if tuple(route) in seen_routes:
                        continue
                    seen_routes.add(tuple(route))
                    strategy = _evaluate(route, stepper, prices, base, funds, goals)
                    if strategy and strategy["probability"]:
                        result["strategies"].append(strategy)
    strategies = result["strategies"]
    if not strategies:
        return finish("blocked")

    def rank(strategy):
        def score(priority):
            return sum(p for p, goal in zip(strategy["joint_success"], goals)
                       if goal["priority"] == priority)
        # Equivalent draw orders can differ in their last floating-point bits.
        # Compare significant digits so that very rare successes retain their scale.
        def descending(value):
            return -float(format(value, ".12g"))

        return (descending(strategy["probability"]), descending(score("preferred")),
                descending(score("optional")), sum(a in COMBINATIONS for a in strategy["plan"]),
                strategy["steps_to_success"])

    strategies.sort(key=rank)
    if funds is not None:
        affordable = [s for s in strategies if all(a in prices for a in s["plan"])
                      and base + sum(prices[a] for a in s["plan"]) <= funds]
        result["affordable"] = affordable[0]["plan"] if affordable else None
    for label, field in (("fastest", "steps_to_success"), ("cheapest", "expected_cost")):
        if all(s[field] is not None for s in strategies):
            result[label] = min(strategies, key=lambda s: s[field])["plan"]
    if all(s["budget_chance"] for s in strategies):
        result["best_budget"] = max(strategies, key=lambda s: s["budget_chance"]["lower"])["plan"]
    return finish("ready")


def summary(report):
    item = report["item"]
    lines = [f"{item['base']}  /  {item['rarity'].title()}  /  iLvl {item['item_level']}",
             "Unverified catalog and draw model. Estimates only."]
    lines.append(f"Bow profile {report['bow_profile']}  /  snapshot {item['snapshot_id']}")
    props = item["bow_properties"]
    if props["quality"] is not None or props["sockets"] is not None:
        quality = f"{props['quality']}%" if props["quality"] is not None else "unknown"
        sockets = props["sockets"] if props["sockets"] is not None else "unknown"
        lines.append(f"Quality {quality}   /   Sockets {sockets}")
    lines.extend(report["warnings"])
    for entry in item["explicit"]:
        m = entry["matches"][0]
        mark = "Desecrated " if entry["input"]["desecrated"] else ""
        lines.append(f"{mark}{m['affix'].title()} T{m['tier']}  " + entry["input"]["text"].replace("\n", " / "))
    if report["minimum_ilvl"] is None:
        lines.append("Required goals conflict even on a fresh base.")
    else:
        lines.append(f"Minimum iLvl for required modifiers on a fresh base: {report['minimum_ilvl']}")
    if "ledger" in report:
        ledger = report["ledger"]
        lines.append(f"Known spend including base: {ledger['known_exalt']:g} Ex   "
                     f"Unpriced or unconfirmed steps: {ledger['pending']}")
        if ledger["remaining"] is not None:
            lines.append(f"Remaining budget: {ledger['remaining']:g} Ex")
        lines.append("Repeat costs for copies of this intermediate bow are unknown.")
    lines.append("Goals")
    for g in report["goals"]:
        mark = "Met" if g["met"] else "Open"
        tier = f"T{g['tier']} or better" if g.get("tier") else "any tier"
        lines.append(f"{mark}   {g['label']}   {tier}   {g['priority']}   iLvl ≥ {g['minimum_ilvl']}")
    if "adaptive" in report:
        lines.extend(summary_lines(report))
        if "unavailable" in report["adaptive"] and report.get("recovery"):
            lines.append("Check repair prices and confirmed uses. Disable Adaptive plan for one-step estimates.")
        return "\n".join(lines)
    if report["status"] != "ready":
        lines.append("Required goals met. Stop." if report["status"] == "complete" else
                     "No add-only route. Check item level, occupied slots and families.")
        if "best_repair" in report:
            pick = report["best_repair"]
            if pick:
                lines.append(f"Best finish in up to two rolls within budget: {action_label(pick['first'])} first")
                lines.append(f"Up to {pick['cost']:g} Ex • {pick['probability']:.5%} to finish without restart")
                labels = {"complete": "Goals met", "stop": "No affordable finishing move"}
                lines.append("After the first roll • share of outcomes by next action")
                for code, mass in sorted(pick["follow_up"].items(), key=lambda pair: -pair[1]):
                    name = labels[code] if code in labels else action_label(code)
                    lines.append(f"    {name}   {mass:.5%}")
            else:
                lines.append("No priced two-roll finish fits the remaining budget.")
        if "restart" in report:
            comparison = report["restart"]
            lines.append("Future costs only • priced routes • unlimited budget • estimates")
            if "unavailable" in comparison:
                lines.append(comparison["unavailable"])
            else:
                lines.append(f"Fresh Normal bow: {comparison['restart_cost']:.2f} Ex expected to finish")
                lines.append("Repeat from fresh: " + " → ".join(comparison["restart_plan"]))
                if comparison["alternatives"]:
                    too_expensive = {o["action"] for o in report["recovery"] if o["affordable"] is False}
                    choice = comparison["lowest_cost"]
                    if choice in too_expensive:
                        lines.append(f"Lowest expected cost: {choice} (first action over budget)")
                    else:
                        lines.append("Lowest expected cost starts with: " + choice)
                    lines.append("Up to two repairs, then restart if unfinished:")
                    for r in comparison["alternatives"]:
                        lines.append(f"{r['first']}   finish before restart {r['repair_success']:.5%}"
                                     f"   expected total {r['expected_cost']:.2f} Ex")
                else:
                    lines.append("No priced recovery route to compare.")
        if report.get("recovery"):
            lines.append("One-step recovery. Open means compatible slots and families for future additions.")
            lines.append("Removal risk concerns a met required goal, even if rerolled.")
            for option in report["recovery"]:
                cost = option["cost"]
                price = "unknown cost" if cost is None else f"{cost:g} Ex"
                if option["affordable"] is False:
                    price += " (over budget)"
                lines.append(f"{action_label(option['action'])}   {price}")
                lines.append(f"Finish {option['complete']:.5%}   Open {option['open']:.4%}   "
                             f"Still blocked {option['blocked']:.4%}   Removal risk {option['risk']:.4%}")
            lines.append("Copy the bow again after one operation to update the plan.")
        return "\n".join(lines)
    best = report["strategies"][0]
    if "affordable" in report:
        if not report["affordable"]:
            lines.append("Pause. No complete priced route fits the remaining budget.")
            lines.append("The following routes ignore the budget limit.")
        else:
            best = next(s for s in report["strategies"] if s["plan"] == report["affordable"])
            lines.append("Within remaining budget   " + " → ".join(best["plan"]))
    if report.get("affordable", True):
        lines.append("Next for single-attempt success  •  " + action_label(best["plan"][0]))
        lines.append(f"Finish all required goals this attempt   {best['probability']:.6%}")
    for g, p in zip(report["goals"], best["next_goal_odds"]):
        if not g["met"]:
            lines.append(f"Next roll   {p:.5%}   {g['label']}")
    if report.get("affordable", True) and len(best["steps"]) > 1:
        lines.append("Plan • odds for each modifier if you reach that roll")
        for i, step in enumerate(best["steps"], 1):
            price = "unknown cost" if step["cost"] is None else f"{step['cost']:g} Ex"
            lines.append(f"{i}. {action_label(step['action'])}   {price}   reach {step['reach']:.4%}")
            for g, chance in zip(report["goals"], step["goal_odds"]):
                if chance:
                    lines.append(f"    {chance:.5%}   {g['label']}")
        lines.append("Copy the bow again after each roll to recalculate.")
    if any("+" in s["plan"][0] for s in report["strategies"]):
        lines.append("First-roll comparison (before budget limits)")
        seen = set()
        for strategy in report["strategies"]:
            first = strategy["plan"][0]
            if first in seen:
                continue
            seen.add(first)
            odds = zip(report["goals"], strategy["next_goal_odds"])
            chance = sum(p for g, p in odds if not g["met"] and g["priority"] == "required")
            lines.append(f"{action_label(first)}   any missing required mod {chance:.5%}")
    for key, label in (("fastest", "Fewest expected rolls"), ("cheapest", "Lowest expected cost"),
                       ("best_budget", "Best budget lower bound")):
        if key in report:
            lines.append(label + "   " + " → ".join(report[key]))
    lines.append("Routes   /   success per attempt   /   expected totals with restarts")
    for s in report["strategies"]:
        line = " → ".join(s["plan"]) + f"   {s['probability']:.6%}   {s['steps_to_success']:.1f} rolls"
        if s["expected_cost"] is not None:
            line += f"   {s['expected_cost']:.2f} Ex"
        if s["budget_chance"]:
            b = s["budget_chance"]
            line += f"   budget {b['lower']:.3%}–{b['upper']:.3%}"
        lines.append(line)
    return "\n".join(lines)
