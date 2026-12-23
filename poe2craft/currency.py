"""Experimental bow currency calculations. No calls to game or market services."""

from collections import defaultdict
from itertools import combinations

from .analysis import ACTIONS, eligible_tiers, implicit_rolls, prepare_item, slots
from .guaranteed import REPLACEMENTS, replacement_rows
from .bow_special import AUGMENTS, JAWBONES, REVEALS, REVEAL_OMENS, active_reveals, reveal_preview
from .catalog import normal_pool
from .essences import ESSENCES, essence_row

ROLLS = dict(ACTIONS)
FLOORS = dict.fromkeys(ACTIONS, 0)
PARENT = {a: a for a in ACTIONS}
for key, (name, source, target) in ACTIONS.items():
    for grade, floor in zip(("greater", "perfect"),
                            (44, 70) if target == "magic" else (35, 50)):
        code = grade + "_" + key
        ROLLS[code] = (grade.title() + " " + name, source, target)
        PARENT[code] = key
        FLOORS[code] = floor

CHAOS = {"chaos": 0, "greater_chaos": 35, "perfect_chaos": 50}
PROPERTY_ACTIONS = {"whetstone": "quality", "artificer": "sockets"}
SPECIAL = {"whetstone": "Blacksmith's Whetstone", "artificer": "Artificer's Orb",
           "alchemy": "Orb of Alchemy", "annul": "Orb of Annulment",
           "fracture": "Fracturing Orb", "divine": "Divine Orb",
           **{k: k.replace("_", " ").title() + " Orb" for k in CHAOS}}
TRACKABLE = {**{k: v[0] for k, v in ROLLS.items()}, **SPECIAL,
             **{k: v.name for k, v in REPLACEMENTS.items()},
             **{k: v.name for k, v in ESSENCES.items()}}


# RePoE base_items, 6e752dd. No comparable before/after pair for the session.
FINISHING = {"mirror": "Mirror of Kalandra", "extraction": "Orb of Extraction",
             "divine+sanctification": "Omen of Sanctification"}


INFINITE = {"lesser_infinite": ("Lesser Essence of the Infinite", 9, 12),
            "infinite": ("Essence of the Infinite", 17, 20),
            "greater_infinite": ("Greater Essence of the Infinite", 25, 27)}
PREVIEWS = {**FINISHING, "wisdom": "Scroll of Wisdom", **{k: v[0] for k, v in INFINITE.items()},
            "essence_abyss": "Essence of the Abyss",
            **{bone + "+putrefaction": bone.replace("_", " ").title() + " + Omen of Putrefaction"
               for bone in JAWBONES}}


class UnavailableRoll(ValueError):
    """No eligible outcome or insufficient weights for this operation."""


def _weighted(rows):
    if not rows:
        raise UnavailableRoll("No eligible tiers")
    if any(r["weight"] is None for r in rows):
        raise UnavailableRoll("Unknown weights in the eligible pool")
    total = sum(r["weight"] for r in rows)
    return [dict(mod_id=r["mod_id"], tier=r["tier"], affix=r["affix"],
                 probability=r["weight"] / total) for r in rows]


def _inclusion(rows, capacity, count):
    # A roll cannot repeat a family. Aggregate equivalent draws before branching.
    groups = defaultdict(int)
    by_group = defaultdict(list)
    for r in rows:
        if r["weight"] is None:
            raise ValueError("Unknown weights in the multi-draw pool")
        key = (r["affix"], frozenset(r["families"]))
        groups[key] += r["weight"]
        by_group[key].append(r)
    states = {(0, frozenset()): 1.0}
    inclusion = defaultdict(float)
    for i in range(count):
        following = defaultdict(float)
        for (prefixes, blocked), mass in states.items():
            free = {"prefix": capacity["prefix"] - prefixes,
                    "suffix": capacity["suffix"] - i + prefixes}
            choices = {k: w for k, w in groups.items()
                       if free[k[0]] > 0 and k[1].isdisjoint(blocked)}
            if not choices:
                raise UnavailableRoll(f"Cannot model {count} complete draws")
            total = sum(choices.values())
            for key, weight in choices.items():
                p = mass * weight / total
                inclusion[key] += p
                if i + 1 < count:
                    following[prefixes + (key[0] == "prefix"), blocked | key[1]] += p
        states = following
    return [dict(tier, probability=tier["probability"] * inclusion[k])
            for k, group in by_group.items() for tier in _weighted(group)]


def preview(db, snapshot, text, action, side=None):
    item, pool = prepare_item(db, snapshot, text)
    return preview_prepared(db, snapshot, item, pool, action, side)


def preview_prepared(db, snapshot, item, pool, action, side=None):
    from .omens import COMBINATIONS, OMENS, label
    code = action
    action, omen = COMBINATIONS.get(code, (code, None))
    if omen:
        if side is not None:
            raise ValueError("Choose a combination or a side, not both")
        side = OMENS[omen][1]
    if code == "wisdom":
        if (side or item["class_id"] != "Bows" or item["rarity"] not in ("magic", "rare")
                or set(item["flags"]) != {"Unidentified"} or "unique" in item["base_id"].lower()):
            raise ValueError("Copy an unidentified Magic or Rare bow")
        return dict(currency=PREVIEWS[code], costs=[PREVIEWS[code]], side=None, verification="unverified",
                    model="Identify the bow and copy it again to reveal existing modifiers. Record expense manually.",
                    outcomes=[], branches=[])
    if item["class_id"] != "Bows" or "unique" in item["base_id"].lower() or item["issues"]:
        raise ValueError("Expected a recognized non-unique bow. " + " / ".join(item["issues"]))
    if code in PREVIEWS and code not in FINISHING:
        if side is not None:
            raise ValueError("This preview cannot target an affix side")
        costs = PREVIEWS[code].split(" + ")
        if code in INFINITE:
            if item["rarity"] != "magic":
                raise ValueError("Infinite requires a Magic bow")
            _, low, high = INFINITE[code]
            effect = (f"Upgrade to Rare. Attribute modifier +{low}–{high} to Strength, "
                      "Dexterity or Intelligence. Attribute weights and conflicts unverified.")
        elif item["rarity"] != "rare":
            raise ValueError("Requires a Rare bow")
        elif code == "essence_abyss":
            if not any(not e["input"]["fractured"] for e in item["explicit"]):
                raise ValueError("Requires a removable modifier")
            effect = ("Remove a random modifier. PoE-Craft lists Mark of the Abyssal Lord. "
                      "Bow eligibility unconfirmed by Path of Building. Verify in game before use.")
        else:
            if any(e["input"]["desecrated"] or e["input"]["fractured"] for e in item["explicit"]):
                raise ValueError("Cannot verify Putrefaction on a fractured or desecrated bow")
            effect = ("CORRUPTS the bow and replaces ALL modifiers with up to six "
                      "unrevealed modifiers. Count and reveal odds unknown.")
        return dict(currency=PREVIEWS[code], costs=costs, side=None, verification="unverified",
                    model=effect + " Preview only. Record expenses manually.", outcomes=[], branches=[])
    if code in FINISHING:
        if side is not None:
            raise ValueError("Finishing operations cannot target an affix side")
        costs = [FINISHING[code]]
        if code == "mirror":
            effect = "Original unchanged. The Mirrored copy cannot be modified."
        elif code == "extraction":
            if not any(m["kind"] == "rune" for m in item["additional_effects"]):
                raise UnavailableRoll("Copy a bow with socketed Augment effects")
            effect = ("DESTROYS the bow. Only non-Socket-Bound Augments return. "
                      "Check binding in game. Individual returns are unknown.")
        else:
            if item["rarity"] != "rare":
                raise ValueError("Sanctification requires a Rare bow")
            costs.append(TRACKABLE["divine"])
            effect = "Sanctifies the bow. Further crafting is blocked. Final values unknown."
        return dict(currency=" + ".join(costs), costs=costs, side=None, verification="unverified",
                    model=effect + " Preview only. Record expenses manually.", outcomes=[], branches=[])
    if action in REVEALS:
        return reveal_preview(db, snapshot, item, pool, action, side)
    if action not in TRACKABLE:
        raise ValueError("Unsupported currency")
    if side is not None and (side not in ("prefix", "suffix") or
                             PARENT.get(action) not in ("exalt", "regal")
                             and action not in CHAOS and action not in REPLACEMENTS and action not in ("annul", "alchemy")):
        raise ValueError("Side requires a supported directional omen")
    result = dict(currency=label(code), side=side, verification="unverified",
                  outcomes=[], branches=[])
    if action in PROPERTY_ACTIONS:
        props = item["bow_properties"]
        key = PROPERTY_ACTIONS[action]
        if key in props["invalid"]:
            raise UnavailableRoll(f"Invalid or duplicate {key} line")
        current = props[key]
        cap = props["quality_cap"] if key == "quality" else 2
        if current is not None and current >= cap:
            raise UnavailableRoll(f"At or above the modeled {key} limit of {cap}")
        if key == "sockets" and current is None and any(m["kind"] == "rune" for m in item["additional_effects"]):
            raise UnavailableRoll("Copy the socket line for a bow with socketed effects")
        suffix = "%" if key == "quality" else ""
        start = "not shown (assuming zero)" if current is None else f"{current}{suffix}"
        target = (current or 0) + 1
        return dict(result, property=key, current=current, projected=target, limit=cap,
                    model=f"One use. {key.title()} {start} → {target}{suffix}. Modeled limit {cap}{suffix}.")
    rarity = item["rarity"]
    changes = item["slot_adjustments"]
    if action in ESSENCES:
        row = essence_row(db, snapshot, item["item_level"], pool, action)
        free = slots("rare", changes, item["matched_counts"])
        if rarity != "magic" or row is None or free[row["affix"]] <= 0:
            raise ValueError("Check Magic bow, free side, family, level, extras.json and bow profile (1.0 for extended essences)")
        return dict(result, model="Magic to Rare. Fixed modifier tier, not fixed numeric rolls.",
                    outcomes=[dict(mod_id=row["mod_id"], tier=row["tier"], affix=row["affix"],
                                   probability=1.0, ranges=row["ranges"], template=row["template"])])
    if action in ROLLS:
        _, source, target = ROLLS[action]
        if source != rarity:
            raise ValueError("Wrong rarity for currency")
        free = slots(target, changes, item["matched_counts"])
        rows = [r for r in eligible_tiers(pool, free, set())
                if r["min_item_level"] >= FLOORS[action] and (not side or r["affix"] == side)]
        if omen in ("homogenising_coronation", "homogenising_exaltation"):
            # Experimental interpretation of "same type". Count each
            # matching tier once, even when several tags overlap.
            active = {e["matches"][0]["mod_id"] for e in item["explicit"]}
            tags = defaultdict(set)
            for mod_id, tag in db.execute("""
                SELECT m.mod_id, t.value FROM modifier_classes c
                JOIN modifiers m USING (snapshot_id, mod_id), json_each(m.tags) t
                WHERE c.snapshot_id=? AND c.class_id='Bows'
            """, (snapshot,)):
                tags[mod_id].add(tag)
            for mod in active & REPLACEMENTS.keys():
                tags[mod].update(REPLACEMENTS[mod].tags)
            for revealed in active_reveals(item):
                tags[revealed["mod_id"]].update(revealed["tags"])
            shared = set().union(*(tags[m] for m in active))
            matching = [r for r in rows if not shared.isdisjoint(tags[r["mod_id"]])]
            return dict(result, outcomes=_weighted(matching), minimum_mod_level=FLOORS[action],
                        existing_tags=sorted(shared),
                        model="Experimental. Require a shared explicit modifier tag, then apply tier weights.")
        if omen == "greater_exaltation":
            return dict(result, outcomes=_inclusion(rows, free, 2), minimum_mod_level=FLOORS[action],
                        model="Experimental. Two sequential draws. Marginal inclusion probabilities.")
        return dict(result, outcomes=_weighted(rows), minimum_mod_level=FLOORS[action])

    catalog = normal_pool(db, snapshot, item["base_id"], item["item_level"])
    mods = [e["matches"][0] for e in item["explicit"]]
    movable = [m for m, e in zip(mods, item["explicit"]) if not e["input"]["fractured"]]
    if action == "alchemy":
        if rarity not in ("normal", "magic") or len(movable) != len(mods):
            raise ValueError("Alchemy requires a normal or unfractured magic bow")
        capacity = slots("rare", changes, {"prefix": 0, "suffix": 0})
        model = "Replace all explicits. Marginal inclusion over four draws."
        if side:
            # The omen maximises one side. Restrict the opposite side to
            # the remaining slots, retaining weights within each side.
            opposite = "suffix" if side == "prefix" else "prefix"
            count = min(4, capacity[side])
            capacity[opposite] = min(capacity[opposite], 4 - count)
            result["required_count"] = count
            model += f" Require {count} {side} modifiers."
        return dict(result, outcomes=_inclusion(catalog, capacity, 4), model=model)
    special = replacement_rows(db, snapshot, item["item_level"]) + active_reveals(item)
    if action in REPLACEMENTS:
        row = next((r for r in special if r["mod_id"] == action), None)
        if rarity != "rare" or not row:
            raise UnavailableRoll(f"Requires a Rare bow, iLvl {REPLACEMENTS[action].level}+, bow profile 1.0 and extras.json")
        if not set(row["families"]).isdisjoint(item["blocked_families"]):
            raise UnavailableRoll("The guaranteed modifier family is already present")
        choices = [m for m in movable if (not side or m["affix"] == side)
                   and (item["open_slots"][row["affix"]] or m["affix"] == row["affix"])]
        if not choices:
            raise UnavailableRoll("No eligible removal leaves room for the guaranteed modifier")
        target = dict(row, probability=1)
        return dict(result, outcomes=[target],
                    branches=[dict(selected=m, probability=1 / len(choices)) for m in choices],
                    model="Experimental. Uniform eligible removal followed by a guaranteed modifier.")
    if rarity == "normal" or (rarity == "magic" and action not in ("annul", "divine")):
        raise ValueError("Wrong rarity for currency")
    if action == "fracture" and (len(mods) < 4 or len(movable) != len(mods)):
        raise ValueError("Require at least four modifiers and no fracture")
    if omen == "the_blessed":
        return dict(result, model="Reroll implicit values only. No distribution assumed.",
                    implicit_ranges=implicit_rolls(db, snapshot, item))
    if action == "divine":
        ranges = {(r["mod_id"], r["tier"]): r["ranges"] for r in catalog + special}
        return dict(result, model="Value ranges only. No distribution assumed.",
                    ranges=[dict(m, ranges=ranges[m["mod_id"], m["tier"]]) for m in movable])
    choices = [m for m in movable if not side or m["affix"] == side]
    if omen == "light":
        choices = [e["matches"][0] for e in item["explicit"]
                   if e["input"]["desecrated"] and not e["input"]["fractured"]]
    if not choices:
        raise UnavailableRoll("No eligible modifier")
    if omen == "greater_annulment":
        pairs = list(combinations(choices, 2))
        if not pairs:
            raise UnavailableRoll("Need two removable modifiers")
        return dict(result, pairs=[dict(removed=pair, probability=1 / len(pairs)) for pair in pairs],
                    model="Experimental. Uniform pairs of unfractured modifiers.")
    if omen == "whittling":
        levels = {(r["mod_id"], r["tier"]): r["min_item_level"] for r in catalog + special}
        def level(mod):
            return levels[mod["mod_id"], mod["tier"]]
        lowest = min(map(level, choices))
        choices = [m for m in choices if level(m) == lowest]
    families = {r["mod_id"]: r["families"] for r in catalog + special}
    for selected in choices:
        branch = dict(selected=selected, probability=1 / len(choices))
        if action in CHAOS:
            retained = [m for m in mods if m is not selected]
            blocked = {f for m in retained for f in families[m["mod_id"]]}
            free = item["open_slots"].copy()
            free[selected["affix"]] += 1
            rows = [r for r in eligible_tiers(catalog, free, blocked)
                    if r["min_item_level"] >= CHAOS[action]]
            branch["replacement"] = _weighted(rows)
        result["branches"].append(branch)
    if omen == "whittling":
        return dict(result, model="Experimental. Lowest modifier level, assuming uniform ties.")
    return dict(result, model="Uniform selection among eligible explicit modifiers")


def catalog(db=None):
    """Name index, separate from the set of mathematically modeled operations."""
    if db is not None:
        yield from map(dict, db.execute("SELECT * FROM currency_catalog ORDER BY name"))
        return
    from pathlib import Path
    from .omens import ADVISOR_OMENS, OMENS, OPENING_OMENS
    names = Path(__file__).with_name("currency_names.txt").read_text(encoding="utf-8").splitlines()
    by_name = {v: k for k, v in TRACKABLE.items()}
    materials = Path(__file__).with_name("material_names.txt").read_text(encoding="utf-8").splitlines()
    extra = Path(__file__).with_name("repoe_names.txt").read_text(encoding="utf-8").splitlines()
    omen_modes = {"Omen of " + key.replace("_", " ").title().replace("The ", "the "):
                  "directional advisor and preview" if key in ADVISOR_OMENS else
                  "first action and preview" if key in OPENING_OMENS else "omen preview"
                  for key in OMENS}
    reveal_names = {k.replace("_", " ").title() for k in JAWBONES}
    reveal_names.update("Omen of " + k.replace("_", " ").title().replace("The ", "the ") for k in REVEAL_OMENS)
    finishing = {v: k for k, v in FINISHING.items()}
    for name in sorted(set(names + materials + extra) | AUGMENTS):
        action = by_name.get(name)
        mode = "manual ledger"
        if name == "Scroll of Wisdom":
            action, mode = "wisdom", "identification preview"
        elif name == "Omen of Putrefaction":
            mode = "corruption risk preview"
        elif name in PREVIEWS.values() and name not in finishing:
            action = next(k for k, v in PREVIEWS.items() if v == name)
            mode = "conditional essence preview"
        elif name in finishing:
            mode = "finishing preview"
            action = finishing[name]
        elif name == "Hinekora's Lock":
            mode = "manual forecast and expense"
        elif name in reveal_names:
            mode = "Desecration candidates and confirmation"
        elif name in AUGMENTS:
            mode = "socket effect"
        elif action in ROLLS or action in ESSENCES:
            mode = "advisor and preview"
        elif action in REPLACEMENTS:
            mode = "adaptive repair and preview"
        elif action in CHAOS or action == "annul":
            mode = "recovery and preview"
        elif name in omen_modes:
            mode = omen_modes[name]
        elif action == "alchemy":
            mode = "first action and preview"
        elif action in PROPERTY_ACTIONS:
            mode = "property preview and tracking"
        elif action == "divine":
            mode = "value ranges"
        elif action:
            mode = "preview"
        yield dict(name=name, action=action, mode=mode,
                   source="RePoE" if name in extra else "PoE-Craft" if name in materials or name in AUGMENTS else "EE2",
                   minimum_mod_level=FLOORS.get(action, CHAOS.get(action)))


PLANNING_MODES = ("advisor and preview", "adaptive repair and preview", "recovery and preview",
                "directional advisor and preview", "first action and preview")


SUPPORT = ("all", "planner", "additional", "manual")
CONFIGURATION = ("all", "pending", "draft")


def filter_catalog(rows, search="", support="all", status="all"):
    """Match all words in any order, with independent support and draft filters."""
    if support not in SUPPORT or status not in CONFIGURATION:
        raise ValueError("Invalid currency filter")
    words = search.casefold().split()
    for row in rows:
        group = ("planner" if row["planner"] else
                 "manual" if row["mode"] == "manual ledger" else "additional")
        if support not in ("all", group) or status not in ("all", row["configuration_status"]):
            continue
        name = row["name"].casefold()
        if all(word in name for word in words):
            yield row


def coverage(db=None, *, rows=None):
    """Count names once, including non-bow materials in the overall index."""
    from collections import Counter
    counts = Counter(row["mode"] for row in (catalog(db) if rows is None else rows))
    return dict(total=sum(counts.values()), planner=sum(counts[m] for m in PLANNING_MODES),
                manual_only=counts["manual ledger"], modes=dict(counts))


def preview_summary(report):
    lines = [report["currency"] + "   /   unverified", report.get("model", "Single draw")]
    if "special_candidates" in report:
        lines.append(f"Omen: {report['omen'] or report['side'] or 'none'}")
        lines.append(f"Ordinary tiers before any guaranteed reveal: {len(report['ordinary_candidates'])}")
        lines.append("Matching special candidates")
        lines.extend(f"{r['affix']}   {r['name']}   {r['text']}" for r in report["special_candidates"])
        if not report["special_candidates"]:
            lines.append("No matching special tiers in this export.")
        return "\n".join(lines)
    for row in report["outcomes"]:
        if "template" in row:
            text = row["template"]
            for i, (low, high) in enumerate(row["ranges"]):
                text = text.replace("{" + str(i) + "}", str(low) if low == high else f"({low}–{high})")
            lines.append(f"{row['affix'].title()} T{row['tier']}   {text}")
    for r in report.get("implicit_ranges", []):
        text = r["template"]
        for i, (low, high) in enumerate(r["ranges"]):
            text = text.replace("{" + str(i) + "}", f"{r['values'][i]:g} ({low:g}–{high:g})")
        lines.append(text)
    for r in report.get("ranges", []):
        lines.append(f"{r['group']} T{r['tier']}  {r['values']} → {r['ranges']}")
    for pair in report.get("pairs", []):
        names = " + ".join(f"{r['group']} T{r['tier']}" for r in pair["removed"])
        lines.append(f"Remove {names}   {pair['probability']:.4%}")
    for branch in report["branches"]:
        mod = branch["selected"]
        lines.append(f"Select {mod['group']} T{mod['tier']}   {branch['probability']:.4%}")
        if "replacement" in branch:
            lines.append("Conditional replacement odds")
            lines.extend(f"    {r['mod_id']} T{r['tier']}   {r['probability']:.5%}"
                         for r in branch["replacement"])
    lines.extend(f"{r['mod_id']} T{r['tier']}   {r['probability']:.5%}" for r in report["outcomes"])
    return "\n".join(lines)


def effects(db, snapshot, text):
    """Describe exported bow-specific effects, without assuming special roll rules."""
    import json
    from .analysis import analyze_item

    item = analyze_item(db, snapshot, text)
    if item["class_id"] != "Bows" or "unique" in item["base_id"].lower() or item["issues"]:
        raise ValueError("Choose a recognized non-unique bow")
    records = db.execute("SELECT * FROM bow_effects WHERE snapshot_id=? ORDER BY name, affix",
                         (snapshot,)).fetchall()
    if not records:
        raise ValueError("Reimport the catalog with extras.json to see bow essences and alloys")
    pool = normal_pool(db, snapshot, item["base_id"], 2**63 - 1)
    actions = {spec.name: code for code, spec in ESSENCES.items()}
    special = {r["name"]: r for r in replacement_rows(db, snapshot, 72)}
    result = []
    for row in records:
        effect = dict(row, ranges=json.loads(row["ranges"]),
                      group_present=row["group_id"] in item["blocked_families"],
                      free_on_current_side=item["open_slots"][row["affix"]],
                      verification="unverified")
        code = actions.get(row["name"])
        if code:
            tier = essence_row(db, snapshot, 2**63 - 1, pool, code)
            if tier:
                effect.update(template=tier["template"], ranges=tier["ranges"], tier=tier["tier"],
                              action=code, minimum_ilvl=max(ESSENCES[code].gate, row["mod_level"]))
        if row["name"] in special:
            tier = special[row["name"]]
            effect.update(ranges=tier["ranges"], tier=1, action=tier["mod_id"], minimum_ilvl=tier["min_item_level"],
                          group_present=bool(set(tier["families"]) & set(item["blocked_families"])))
        result.append(effect)
    return result
