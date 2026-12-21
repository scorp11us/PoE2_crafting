"""Cost of independent repeats of one fixed plan with a fresh base each time."""

from fractions import Fraction
import math
import re

from .exchange import prices_in_exalts
from .probability import odds, simulate


def _amount(value):
    if not re.fullmatch(r"[0-9]{1,15}(?:\.[0-9]{1,12})?", str(value)):
        raise ValueError("Use a nonnegative decimal amount with a decimal point if needed")
    return Fraction(str(value))


def _budget_probability(successes, failures, budget):
    """Include a possible last partial attempt. Bound variable failed-run costs."""
    p = min(1, sum(prob for _, prob in successes))
    if not p:
        return None

    def chance(miss_cost):
        terms = []
        for cost, weight in successes:
            if budget < cost:
                continue
            # The target can first appear at this step after 0..n-1 failures.
            n = 1 + (budget - cost) // miss_cost
            if p == 1:
                cumulative = 1.0
            else:
                log_miss = math.log1p(-float(p)) if p < 0.5 else math.log(float(1 - p))
                cumulative = -math.expm1(n * log_miss)
            terms.append(float(weight / p) * cumulative)
        return min(1.0, math.fsum(terms))

    # When all failures consume the whole plan these bounds coincide.
    costs = [cost for cost, _ in failures] or [Fraction(1)]
    return {"lower": chance(max(costs)), "upper": chance(min(costs))}


def plan_cost(db, snapshot, text, plan, *, mod, digest, base_cost, budget,
              unit="exalt", tier=None, trials=10000, seed=0):
    if not plan or unit not in ("exalt", "divine"):
        raise ValueError("Choose a plan and use exalt or divine as the unit")
    prices = prices_in_exalts(digest)
    missing = (set(plan) | {unit}) - prices.keys()
    if missing:
        raise ValueError("Missing direct exchange rates for " + ", ".join(sorted(missing)))
    base = _amount(base_cost) * prices[unit]
    available = _amount(budget) * prices[unit]

    if len(plan) == 1:
        result = odds(db, snapshot, text, plan[0], mod=mod, tier=tier)
        result.pop("outcomes")
        method = "single_roll_weights"
        hits = [result["selected_weight"]]
        uses = [result["total_weight"]]
    else:
        result = simulate(db, snapshot, text, plan, mod=mod, tier=tier, trials=trials, seed=seed)
        method = "monte_carlo"
        hits, uses = result["hits_by_step"], result["uses_by_step"]

    def money(amount):
        if amount is None:
            return None
        return {"exalt": float(amount),
                "divine": float(amount / prices["divine"]) if "divine" in prices else None}

    successes, failures, steps = [], [], []
    cumulative = base
    for action, reached, hit, following in zip(plan, uses, hits, uses[1:] + [0]):
        cumulative += prices[action]
        # A run ends on a hit, a stalled next step or a completed plan.
        failed = reached - hit - following
        if hit:
            successes.append((cumulative, Fraction(hit, uses[0])))
        if failed:
            failures.append((cumulative, Fraction(failed, uses[0])))
        steps.append({"action": action, "price": money(prices[action]),
                      "cost_through_step": money(cumulative),
                      "reach_probability": reached / uses[0],
                      "first_hit_probability": hit / uses[0]})
    p = Fraction(sum(hits), uses[0])
    mean = sum(cost * prob for cost, prob in successes + failures)
    within = _budget_probability(successes, failures, available)
    risk = None if within is None else {"lower": 1 - within["upper"], "upper": 1 - within["lower"]}
    warnings = []
    if digest["source"] == "file":
        warnings.append("File rates are unverified. They may be synthetic.")
    if digest["source"] == "local":
        warnings.append("Using local assumptions only. No market data requested.")
    if digest["source"] == "scout":
        warnings.append(f"Scout snapshot fetched {digest['age_hours']}h ago. "
                        "The exact time of each current quote is unknown.")
    if digest.get("hours_since_close", 0) > 0:
        warnings.append("Rates are older than the most recent completed hour.")
    if "divine" not in prices:
        warnings.append("No Divine Orb rate available. Amounts shown in Exalted Orbs only.")
    if not p:
        warnings.append("No simulated hits. Increase trials before estimating repeat costs.")
    if len(failures) > 1:
        warnings.append("Budget bounds reflect different costs of failed attempts.")
    result.update(method=method, exchange=digest, input_unit=unit, base_cost=money(base),
                  budget=money(available), steps=steps, mean_cost_per_attempt=money(mean),
                  expected_attempts=float(1 / p) if p else None,
                  expected_cost_to_success=money(mean / p if p else None),
                  success_within_budget=within, budget_shortfall_risk=risk, warnings=warnings)
    return result


def cost_summary(result):
    def money(pair):
        if pair is None:
            return "unknown"
        divine = "" if pair["divine"] is None else f" / {pair['divine']:.6g} Divine"
        return f"{pair['exalt']:.6g} Exalted{divine}"

    def percentage(bounds):
        if bounds is None:
            return "unknown"
        if bounds["lower"] == bounds["upper"]:
            return f"{bounds['lower']:.4%}"
        return f"{bounds['lower']:.4%} to {bounds['upper']:.4%}"

    rates = result["exchange"]
    lines = [
        f"{result['base']} | " + " -> ".join(result["plan"]),
        f"{result['target_mod']} | " + (f"T{result['target_tier']}" if result['target_tier'] else "any tier"),
        f"Unverified model | {result['method']} | {rates['league']} | "
        f"{rates['source']} {rates.get('fetched_utc', rates.get('hour', ''))}".rstrip(),
        f"Fresh base per attempt: {money(result['base_cost'])}",
        f"Chance per attempt: {result['probability']:.6%}",
        f"Mean cost per attempt: {money(result['mean_cost_per_attempt'])}",
        f"Expected cost to first hit: {money(result['expected_cost_to_success'])}",
        f"Budget: {money(result['budget'])}",
        f"Success within budget: {percentage(result['success_within_budget'])}",
        f"Risk of insufficient budget: {percentage(result['budget_shortfall_risk'])}",
    ]
    if result["expected_attempts"] is not None:
        lines.append(f"Expected attempts: {result['expected_attempts']:.6g}")
    if "trials" in result:
        lines.append(f"Simulated hits: {result['hits']}/{result['trials']} | seed {result['seed']}")
    lines.extend("Warning: " + warning for warning in result["warnings"])
    return "\n".join(lines)
