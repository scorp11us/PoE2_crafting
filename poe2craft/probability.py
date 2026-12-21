"""Provisional pooled-weight model for ordinary, add-one crafting operations."""

from bisect import bisect_right
from functools import lru_cache
from itertools import accumulate
from random import Random

from .analysis import ACTIONS, eligible_tiers, prepare_item, slots


def _target(pool, mod, tier):
    if tier is not None and (not mod or type(tier) is not int or tier < 1):
        raise ValueError("A positive tier requires a modifier ID or group")
    if mod is None:
        return None
    ids = {r["mod_id"] for r in pool if r["mod_id"] == mod}
    if not ids:
        ids = {r["mod_id"] for r in pool if r["group_id"] == mod}
    if len(ids) > 1 and tier is not None:
        raise ValueError("Tier numbers are local to a modifier. Choose an ID: "
                         + ", ".join(sorted(ids)))
    matches = {(r["mod_id"], r["tier"]) for r in pool
               if r["mod_id"] in ids and (tier is None or r["tier"] == tier)}
    if not matches:
        raise ValueError(f"No eligible target for {mod!r} with the requested tier and plan")
    return matches


def _prepare(db, snapshot, text, plan, mod, tier):
    item, pool = prepare_item(db, snapshot, text)
    if item["issues"]:
        raise ValueError("Cannot roll this item: " + " / ".join(item["issues"]))
    if not plan:
        raise ValueError("Choose at least one operation")
    rarity = item["rarity"]
    capacities = []
    for step, action in enumerate(plan):
        if action not in ACTIONS or ACTIONS[action][1] != rarity:
            raise ValueError(f"Cannot apply {action} to a {rarity} item at step {step + 1}")
        rarity = ACTIONS[action][2]
        free = slots(rarity, item["slot_adjustments"], item["matched_counts"])
        if sum(free.values()) <= step:
            raise ValueError(f"No free slot at step {step + 1}")
        capacities.append(free)

    # These four actions can only expand rarity limits. Validate every weight
    # that could become eligible, even if a rare path is never sampled.
    pool = eligible_tiers(pool, capacities[-1], set())
    if not eligible_tiers(pool, capacities[0], set()):
        raise ValueError("No eligible modifiers for the first operation")
    unknown = [r for r in pool if r["weight"] is None]
    if unknown:
        first = unknown[0]
        raise ValueError(f"Unknown weights for {len(unknown)} eligible tiers, including "
                         f"{first['mod_id']} T{first['tier']}. Cannot estimate odds.")
    target = _target(pool, mod, tier)
    result = {k: item[k] for k in ("snapshot_id", "verification", "base", "base_id",
                                  "item_level", "rarity", "open_slots", "blocked_families")}
    result.update(model="pooled-tier-weights-v1", plan=list(plan), result_rarity=rarity,
                  target_mod=mod, target_tier=tier)
    return result, pool, capacities, target


def odds(db, snapshot, text, action, *, mod=None, tier=None):
    """Return unconditional first-roll probabilities, optionally showing a subset."""
    result, pool, _, target = _prepare(db, snapshot, text, [action], mod, tier)
    total = sum(r["weight"] for r in pool)
    outcomes = [dict(r, probability=r["weight"] / total) for r in pool
                if target is None or (r["mod_id"], r["tier"]) in target]
    selected = sum(r["weight"] for r in outcomes)
    by_side = {side: sum(r["weight"] for r in pool if r["affix"] == side)
               for side in ("prefix", "suffix")}
    result.update(total_weight=total, side_weights=by_side, candidate_count=len(pool),
                  selected_weight=selected, probability=selected / total, outcomes=outcomes)
    return result


def simulate(db, snapshot, text, plan, *, mod, tier=None, trials=10000, seed=0):
    """Repeat a fixed plan from the same item, stopping at the first new target."""
    if not mod:
        raise ValueError("Simulation requires a target modifier")
    if type(trials) is not int or trials < 1 or type(seed) is not int:
        raise ValueError("Use a positive integer trial count and an integer seed")
    result, pool, capacities, target = _prepare(db, snapshot, text, plan, mod, tier)
    rng = Random(seed)

    @lru_cache(maxsize=1024)
    def distribution(step, prefixes, blocked):
        free = {"prefix": capacities[step]["prefix"] - prefixes,
                "suffix": capacities[step]["suffix"] - (step - prefixes)}
        rows = eligible_tiers(pool, free, blocked)
        return rows, list(accumulate(r["weight"] for r in rows))

    hits = [0] * len(plan)
    uses = [0] * len(plan)
    stalled = 0
    for _ in range(trials):
        prefixes = 0
        blocked = frozenset()
        for step in range(len(plan)):
            rows, cumulative = distribution(step, prefixes, blocked)
            if not rows:
                stalled += 1
                break
            uses[step] += 1
            roll = rows[bisect_right(cumulative, rng.randrange(cumulative[-1]))]
            if (roll["mod_id"], roll["tier"]) in target:
                hits[step] += 1
                break
            prefixes += roll["affix"] == "prefix"
            blocked = blocked.union(roll["families"])

    result.update(trials=trials, seed=seed, hits=sum(hits), hits_by_step=hits,
                  uses_by_step=uses, stalled=stalled, probability=sum(hits) / trials)
    return result
