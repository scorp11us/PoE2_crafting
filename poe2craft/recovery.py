"""Single removal or replacement on blocked rare bows."""

from .guaranteed import PERFECT, REPLACEMENTS
from .currency import CHAOS, UnavailableRoll, preview
from .omens import OMENS, variants


def _fits(options, free, blocked):
    if not options:
        return True
    for side, families in options[0]:
        if free[side] and families.isdisjoint(blocked):
            if _fits(options[1:], {**free, side: free[side] - 1}, blocked | families):
                return True
    return False


def recovery_options(db, snapshot, text, item, catalog, flag, required, present, grade,
                     omens, prices, remaining, *, include_perfect=False):
    """Enumerate conditional results using the same distributions as currency preview."""
    rows = {(r["mod_id"], r["tier"]): r for r in catalog if r["min_item_level"] <= item["item_level"]}
    targets = {}
    for r in rows.values():
        if r["mod_id"] in REPLACEMENTS:
            continue
        bit = flag(r) & required
        if bit:
            targets.setdefault(bit, set()).add((r["affix"], frozenset(r["families"])))

    def lookup(mod):
        return rows[mod["mod_id"], mod["tier"]]

    existing = [lookup(e["matches"][0]) for e in item["explicit"]]

    def classify(mods):
        mask = 0
        blocked = set()
        free = dict(prefix=0, suffix=0)
        for mod in mods:
            mask |= flag(mod)
            blocked.update(mod["families"])
            free[mod["affix"]] -= 1
        missing = required & ~mask
        if not missing:
            return "complete"
        for side in free:
            free[side] += item["open_slots"][side] + item["matched_counts"][side]
        choices = [options for bit, options in targets.items() if missing & bit]
        return "open" if len(choices) == missing.bit_count() and _fits(choices, free, blocked) else "blocked"

    chaos = list(CHAOS) if grade == "compare" else ["chaos" if grade == "standard" else grade + "_chaos"]
    options = []
    for orb in ["annul", *chaos]:
        for (code,) in variants([orb], omens):
            side = None
            if "+" in code:
                side = OMENS[code.split("+")[1]][1]
            try:
                branches = preview(db, snapshot, text, orb, side)["branches"]
            except UnavailableRoll:
                continue
            outcomes = dict(complete=0.0, open=0.0, blocked=0.0, risk=0.0)
            for branch in branches:
                removed = lookup(branch["selected"])
                retained = existing.copy()
                retained.remove(removed)
                mass = branch["probability"]
                if flag(removed) & present & required:
                    outcomes["risk"] += mass
                if orb == "annul":
                    outcomes[classify(retained)] += mass
                else:
                    for replacement in branch["replacement"]:
                        outcome = classify(retained + [lookup(replacement)])
                        outcomes[outcome] += mass * replacement["probability"]
            if outcomes["complete"] + outcomes["open"] > 0:
                price = prices.get(code)
                options.append(dict(action=code, **outcomes,
                                    cost=None if price is None else float(price),
                                    affordable=None if price is None or remaining is None else price <= remaining))
    if include_perfect:
        for code in PERFECT:
            if (code, 1) not in rows:
                continue
            try:
                view = preview(db, snapshot, text, code)
            except UnavailableRoll:
                continue
            outcomes = dict(complete=0.0, open=0.0, blocked=0.0, risk=0.0)
            for branch in view["branches"]:
                removed = lookup(branch["selected"])
                retained = existing.copy()
                retained.remove(removed)
                mass = branch["probability"]
                if flag(removed) & present & required:
                    outcomes["risk"] += mass
                outcomes[classify(retained + [rows[code, 1]])] += mass
            if outcomes["complete"] + outcomes["open"] > 0:
                options.append(dict(action=code, **outcomes, cost=None, affordable=None))
    return sorted(options, key=recovery_rank)


def recovery_rank(option):
    return (option["affordable"] is False, option["risk"], -option["complete"], -option["open"])
