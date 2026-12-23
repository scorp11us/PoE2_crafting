"""Expected future Ex spend. Ignore sunk costs and stop when all required goals are met."""
from math import fsum

from .advisor import advise, _goal_flag
from .catalog import normal_pool
from .bow_special import active_reveals
from .costs import _amount
from .guaranteed import replacement_rows, PERFECT
from .essences import ESSENCES
from .openers import joint_draws
from .recovery import recovery_options
from .restart import compare_repairs

CORE = ("transmute", "augment", "regal", "chaos", "annul")
OPTIONAL = ("alchemy", *PERFECT, *ESSENCES)


def base_key(item):
    return f"{item['base_id']}@{item['item_level']}"


def parse_prices(values):
    clean = {}
    for key in ("base", *CORE, *OPTIONAL):
        value = str(values.get(key, "")).strip().replace(",", ".")
        if not value and key in OPTIONAL:
            continue
        if not _amount(value) and key != "base":
            raise ValueError("Currency rates must be positive")
        clean[key] = value
    return clean


def alchemy_route(rows, flag, required, base, price):
    """One four-mod Alchemy per fresh base. Aggregate all orders of eligible hits."""
    weights = {}
    for row in rows:
        if row["weight"] is None:
            return None
        key = (int(row["affix"] == "suffix"), frozenset(row["families"]), flag(row))
        weights[key] = weights.get(key, 0) + row["weight"]
    keys = {key: 1 << i for i, key in enumerate(weights)}
    pool = []
    for key, bit in keys.items():
        side, families, _ = key
        excluded = sum(other for (_, group, _), other in keys.items() if group & families)
        pool.append((side, bit, excluded, weights[key]))
    masks = [sum(bit for (side, _, _), bit in keys.items() if side == i) for i in (0, 1)]
    outcomes = joint_draws(0, 4, (3, 3), None, pool, masks)
    hits = [sum(bit for (_, _, goal), bit in keys.items() if goal == 1 << i)
            for i in range(required.bit_length()) if required & (1 << i)]
    success = fsum(p for state, p in outcomes.items() if all(state & mask for mask in hits))
    if success:
        return dict(plan=["alchemy"], probability=success, expected_cost=float(base + price) / success)


def compare(db, snapshot, text, goals, report, values):
    item = report["item"]
    if report["status"] == "complete" or item["rarity"] != "rare":
        return None
    if report["minimum_ilvl"] is None or report["minimum_ilvl"] > item["item_level"]:
        return None
    clean = parse_prices(values)
    base = _amount(clean["base"])
    prices = {k: _amount(v) for k, v in clean.items() if k != "base"}
    prices["exalt"] = _amount(1)
    blank = f"Rarity: Normal\n{item['base_id']}\n--------\nItem Level: {item['item_level']}"
    fresh = advise(db, snapshot, blank, goals, rates={k: v for k, v in clean.items() if k != "base"},
                   base_cost=clean["base"], overlay_options=True)
    flag = _goal_flag(report["goals"])
    required = sum(1 << i for i, g in enumerate(report["goals"]) if g["priority"] == "required")
    rows = normal_pool(db, snapshot, item["base_id"], item["item_level"])
    if "alchemy" in prices and not any(item["slot_adjustments"].values()):
        route = alchemy_route(rows, flag, required, base, prices["alchemy"])
        if route:
            fresh["strategies"].append(route)
    rows.extend(replacement_rows(db, snapshot, item["item_level"]))
    rows.extend(active_reveals(item))
    present = sum(1 << i for i, g in enumerate(report["goals"]) if g["met"])
    repairs = report.get("recovery")
    if repairs is None:
        repairs = recovery_options(db, snapshot, text, item, rows, flag, required, present, "standard",
                                   [], prices, None, include_perfect=True)
    restart = compare_repairs(db, snapshot, text, item, rows, flag, required, "standard", [], prices,
                              repairs, fresh, 1)["restart"]
    if "unavailable" in restart:
        return dict(unavailable=True, prices=clean)
    baseline = restart["restart_cost"]
    choices = [dict(kind="restart", first="restart", cost=baseline, plan=restart["restart_plan"])]
    risks = {o["action"]: o["risk"] for o in repairs}
    for repair in restart["alternatives"]:
        choices.append(dict(kind="repair", first=repair["first"], cost=repair["expected_cost"],
                            risk=risks[repair["first"]], chance=repair["repair_success"], spend=repair["repair_spend"]))
    for strategy in report["strategies"]:
        if not all(code in prices for code in strategy["plan"]):
            continue
        spend = fsum(step["reach"] * float(prices[step["action"]]) for step in strategy["steps"])
        cost = spend + (1 - strategy["probability"]) * baseline
        choices.append(dict(kind="continue", first=strategy["plan"][0], cost=cost,
                            chance=strategy["probability"], spend=spend, plan=strategy["plan"]))
    best = {}
    for choice in choices:
        kind = choice["kind"]
        if kind not in best or choice["cost"] < best[kind]["cost"]:
            best[kind] = choice
    order = sorted(best.values(), key=lambda c: (round(c["cost"], 10), c["kind"] == "restart"))
    if len(order) == 1 or all(not o.get("chance") for o in order):
        return dict(unavailable=True, prices=clean, restart_cost=baseline)
    return dict(best=order[0], choices=order, savings=order[1]["cost"] - order[0]["cost"],
                prices=clean, restart_plan=restart["restart_plan"], repairs=restart["alternatives"])
