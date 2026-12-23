"""Append-only item observations. Never charge for inferred actions."""

from collections import Counter
import json

from .bow_special import REVEALS, socket_change
from .omens import COMBINATIONS, expand_prices
from .advisor import advise, update_adaptive
from .guaranteed import REPLACEMENTS
from .essences import ESSENCES
from .recovery import recovery_rank
from .restart import budget_pick
from .costs import _amount
from .analysis import analyze_item, implicit_rolls
from .currency import PROPERTY_ACTIONS, PARENT, CHAOS, TRACKABLE, preview


def history(db, session):
    events = db.execute("SELECT * FROM craft_events WHERE session=? ORDER BY step", (session,))
    return [dict(row, delta=json.loads(row["delta"])) for row in events]


def start(db, snapshot, text, config):
    report = advise(db, snapshot, text, **config)
    with db:
        session = db.execute("INSERT INTO craft_sessions(snapshot,config) VALUES (?,?)",
                             (snapshot, json.dumps(config))).lastrowid
        db.execute("INSERT INTO craft_events(session,step,item_text,status,delta) "
                   "VALUES (?,0,?,'start','{}')", (session, text))
    return session, report


def _mods(item):
    result = Counter()
    for entry in item["explicit"]:
        m = entry["matches"][0]
        result[m["mod_id"], m["tier"], tuple(m["values"]), entry["input"]["desecrated"], entry["input"]["fractured"]] += 1
    return result


def _transition(db, snapshot, previous_text, old, new, confirm, *, session):
    if any(old[k] != new[k] for k in ("base_id", "item_level")):
        raise ValueError("Different base or item level. Start a new session.")
    before, after = _mods(old), _mods(new)
    added, removed = list((after - before).elements()), list((before - after).elements())
    unchanged = old["additional_effects"] == new["additional_effects"]
    properties = {key: [old["bow_properties"][key], new["bow_properties"][key]]
                  for key in PROPERTY_ACTIONS.values() if old["bow_properties"][key] != new["bow_properties"][key]}
    possible_restart = old["rarity"] != "normal" and new["rarity"] == "normal" and confirm is None
    if not possible_restart and confirm != "restart" and (properties or confirm in PROPERTY_ACTIONS):
        if (len(properties) != 1 or not unchanged or added or removed or old["rarity"] != new["rarity"]
                or old["bow_properties"]["invalid"] or new["bow_properties"]["invalid"]):
            raise ValueError("Record one quality or socket change at a time with all other modifiers unchanged")
        key = next(iter(properties))
        action = next(code for code, prop in PROPERTY_ACTIONS.items() if prop == key)
        view = preview(db, snapshot, previous_text, action)
        if confirm not in (None, action) or properties[key][1] != view["projected"]:
            raise ValueError(f"Expected a single {action} step. Record multiple uses as a manual expense.")
        return action, "confirmed" if confirm else "inferred", dict(
            added=[], removed=[], effects_changed=False, properties=properties)
    if unchanged and not added and not removed and old["rarity"] == new["rarity"]:
        raise ValueError("No change in recognized modifiers")
    action = None
    if unchanged and len(added) == 1 and not removed and not any(added[0][-2:]) and added[0][0] not in REPLACEMENTS:
        action = next((op["action"] for op in old["operation_preview"]
                       if op["result_rarity"] == new["rarity"]), None)
    if confirm in REVEALS:
        view = preview(db, snapshot, previous_text, confirm)
        allowed = {(r["mod_id"], r["tier"]) for k in ("special_candidates", "ordinary_candidates")
                   for r in view[k]}
        if (not unchanged or removed or len(added) != 1 or not added[0][-2] or added[0][-1]
                or added[0][:2] not in allowed or new["rarity"] != "rare"):
            raise ValueError("Expected one matching revealed desecrated modifier")
        action = confirm
    elif confirm == "socket":
        if added or removed or old["rarity"] != new["rarity"]:
            raise ValueError("Socket confirmation requires unchanged rarity and explicit modifiers")
        action = socket_change(db, snapshot, old, new)
    elif confirm == "restart":
        config = json.loads(db.execute("SELECT config FROM craft_sessions WHERE id=?", (session,)).fetchone()[0])
        if not config.get("adaptive") or config.get("fresh_base_cost") is None:
            raise ValueError("A replacement requires an adaptive session with a Fresh price")
        if old["rarity"] == "normal" or new["rarity"] != "normal" or after or any(new["slot_adjustments"].values()):
            raise ValueError("Paste a fresh Normal bow of the same base and item level")
        if db.execute("SELECT 1 FROM craft_events WHERE session=? AND action='restart' AND status='confirmed'",
                      (session,)).fetchone():
            raise ValueError("A fresh bow has already been recorded in this session")
        action = confirm
    elif confirm is not None:
        confirmed_code = confirm
        confirm, omen = COMBINATIONS.get(confirm, (confirm, None))
        if confirm not in TRACKABLE:
            raise ValueError("Unknown currency")
        view = preview(db, snapshot, previous_text, confirmed_code)
        same = old["rarity"] == new["rarity"]
        def matches(row, value):
            return (row["mod_id"], row["tier"]) == value[:2]

        valid = False
        if any(m[-2] for m in added) and confirm not in ("divine", "fracture"):
            raise ValueError("Use the Jawbone action for a new desecrated modifier")
        if omen == "the_blessed":
            def other_effects(item):
                return [m for m in item["additional_effects"] if m["kind"] != "implicit"]
            valid = (same and not added and not removed and other_effects(old) == other_effects(new)
                     and view["implicit_ranges"] != implicit_rolls(db, snapshot, new))
        elif omen == "greater_exaltation":
            valid = (unchanged and same and not removed and len(added) == 2
                     and all(not m[-1] and any(matches(r, m) and r["probability"]
                                              for r in view["outcomes"]) for m in added))
        elif omen == "greater_annulment":
            valid = (unchanged and same and not added and len(removed) == 2
                     and not any(m[-1] for m in removed)
                     and any({(r["mod_id"], r["tier"]) for r in pair["removed"]} ==
                             {m[:2] for m in removed} for pair in view["pairs"]))
        elif confirm in ESSENCES:
            valid = action == "regal" and matches(view["outcomes"][0], added[0])
        elif confirm in PARENT:
            valid = PARENT[confirm] == action and any(matches(r, added[0]) for r in view["outcomes"])
        elif unchanged and confirm == "alchemy":
            eligible = {(r["mod_id"], r["tier"]) for r in view["outcomes"] if r["probability"]}
            valid = (new["rarity"] == "rare" and sum(after.values()) == 4
                     and all(not m[-1] and m[:2] in eligible for m in after)
                     and (not omen or new["matched_counts"][view["side"]] == view["required_count"]))
        elif unchanged and same and confirm == "divine":
            valid = ({(m[:2], m[-2]) for m in before} == {(m[:2], m[-2]) for m in after}
                     and not any(m[-1] for m in removed + added))
        elif unchanged and same and len(removed) == 1 and not removed[0][-1]:
            if confirm in REPLACEMENTS:
                valid = (len(added) == 1 and not added[0][-1] and matches(view["outcomes"][0], added[0])
                         and any(matches(b["selected"], removed[0]) for b in view["branches"]))
            elif confirm == "annul":
                valid = not added and any(matches(b["selected"], removed[0]) for b in view["branches"])
            elif confirm in CHAOS and len(added) == 1 and not added[0][-1]:
                valid = any(matches(b["selected"], removed[0]) and
                            any(matches(r, added[0]) for r in b["replacement"])
                            for b in view["branches"])
            elif confirm == "fracture":
                valid = added == [(*removed[0][:-1], True)]
        if not valid:
            raise ValueError("Confirmed operation does not match the observed transition")
        action = confirmed_code
    status = "confirmed" if confirm else "inferred" if action else "unknown"
    delta = dict(added=added, removed=removed, effects_changed=not unchanged)
    return action, status, delta


def _unchanged_chaos(db, snapshot, text, confirm):
    orb, _ = COMBINATIONS.get(confirm, (confirm, None))
    if orb not in CHAOS:
        raise ValueError("Select the Chaos Orb used, including any omen")
    view = preview(db, snapshot, text, confirm)
    for branch in view["branches"]:
        selected = branch["selected"]
        if any((r["mod_id"], r["tier"]) == (selected["mod_id"], selected["tier"])
               for r in branch["replacement"]):
            return confirm, "confirmed", dict(added=[], removed=[], effects_changed=False,
                                              unchanged_chaos=True)
    raise ValueError("This Chaos Orb cannot restore the same modifier and tier")


def observe(db, session, text, confirm=None, *, unchanged_chaos=False, forecast=False):
    """Validate a real or foreseen outcome. Forecasts never enter the database."""
    if forecast and (not confirm or confirm == "restart"):
        raise ValueError("Select the currency for the foreseen result")
    row = db.execute("SELECT * FROM craft_sessions WHERE id=?", (session,)).fetchone()
    if not row:
        raise ValueError("Unknown session")
    snapshot = row["snapshot"]
    previous = history(db, session)[-1]
    config = json.loads(row["config"])
    report = _current(db, snapshot, text, config)
    if unchanged_chaos:
        if text.strip() != previous["item_text"].strip():
            raise ValueError("Bow text changed. Use Record result instead")
        action, status, delta = _unchanged_chaos(db, snapshot, text, confirm)
    else:
        old = analyze_item(db, snapshot, previous["item_text"])
        action, status, delta = _transition(db, snapshot, previous["item_text"], old,
                                            report["item"], confirm, session=session)
    if forecast:
        report["forecast"] = {"action": action, "delta": delta}
        report["warnings"].insert(0, "Foreseen result only. Projected spending includes the selected operation. "
                                     "Log the Lock separately if consumed. Session unchanged.")
        return _balance(db, session, report, config, projected=action)
    with db:
        db.execute("INSERT INTO craft_events(session,step,item_text,action,status,delta) "
                   "VALUES (?,?,?,?,?,?)", (session, previous["step"] + 1, text,
                                             action, status, json.dumps(delta)))
    return _balance(db, session, report, config)


def _current(db, snapshot, text, config):
    report = advise(db, snapshot, text, config["goals"], grade=config.get("grade", "standard"),
                    omens=config.get("omens"), omen_limit=config.get("omen_limit", 1),
                    rates=config.get("rates"),
                    fresh_base_cost=config.get("fresh_base_cost"), essences=config.get("essences"))
    # Copies of an intermediate state have no known price.
    report.pop("cheapest", None)
    for strategy in report["strategies"]:
        strategy["expected_cost"] = None
    return report


def _balance(db, session, report, config, *, projected=None):
    report["ledger"], remaining = _ledger(db, session, projected=projected)
    budget_pick(report, remaining)
    rates = expand_prices({k: _amount(v) for k, v in {"exalt": 1, **(config.get("rates") or {})}.items()})
    update_adaptive(db, report, config, rates, remaining)
    for option in report.get("recovery", []):
        price = rates.get(option["action"])
        option["cost"] = float(price) if price is not None else None
        option["affordable"] = (price <= remaining
                                if remaining is not None and price is not None else None)
    if report.get("recovery"):
        report["recovery"].sort(key=recovery_rank)
    if remaining is not None and report["strategies"]:
        affordable = [s for s in report["strategies"]
                      if all(a in rates for a in s["plan"])
                      and sum(rates[a] for a in s["plan"]) <= remaining]
        report["affordable"] = affordable[0]["plan"] if affordable else None
    return report


def preview_observation(db, session, snapshot, text, config):
    """Apply the existing ledger without recording an unconfirmed copy."""
    return _balance(db, session, _current(db, snapshot, text, config), config)


def resume(db, session):
    row = db.execute("SELECT * FROM craft_sessions WHERE id=?", (session,)).fetchone()
    if not row:
        raise ValueError("Unknown session")
    event = history(db, session)[-1]
    config = json.loads(row["config"])
    text = event["item_text"]
    if event["step"] or ledger(db, session)["materials"]:
        report = _balance(db, session, _current(db, row["snapshot"], text, config), config)
    else:
        report = advise(db, row["snapshot"], text, **config)
    return text, config, report


def ledger(db, session):
    return _ledger(db, session)[0]


def _ledger(db, session, *, projected=None):
    row = db.execute("SELECT config FROM craft_sessions WHERE id=?", (session,)).fetchone()
    if not row:
        raise ValueError("Unknown session")
    config = json.loads(row["config"])
    rates = expand_prices({k: _amount(v) for k, v in {"exalt": 1, **(config.get("rates") or {})}.items()})
    if config.get("fresh_base_cost") is not None:
        rates["restart"] = _amount(config["fresh_base_cost"])
    spent = _amount(config.get("base_cost", 0))
    counts = Counter()
    pending = 0
    events = history(db, session)[1:]
    if projected is not None:
        events.append(dict(action=projected, status="confirmed"))
    for event in events:
        action = event["action"]
        if event["status"] == "confirmed":
            components = COMBINATIONS.get(action, (action,))
            if action in REVEALS:
                components = tuple(part for part in REVEALS[action] if part)
            counts.update(components)
            spent += sum(rates.get(k, 0) for k in components)
            if all(k in rates for k in components):
                continue
        pending += 1
    materials = [dict(m) for m in db.execute(
        "SELECT * FROM craft_materials WHERE session=? ORDER BY id", (session,))]
    for m in materials:
        if m["unit_exalt"] is None:
            pending += 1
        else:
            spent += m["quantity"] * _amount(m["unit_exalt"])
    remaining = None
    if not pending and config.get("budget") is not None:
        remaining = _amount(config["budget"]) - spent
    return dict(confirmed=dict(counts), materials=materials, pending=pending, known_exalt=float(spent),
                remaining=None if remaining is None else float(remaining)), remaining


def confirm_last(db, session, action):
    row = db.execute("SELECT snapshot FROM craft_sessions WHERE id=?", (session,)).fetchone()
    events = history(db, session)
    if not row or len(events) < 2 or events[-1]["status"] not in ("inferred", "unknown"):
        raise ValueError("No unconfirmed change")
    snapshot = row["snapshot"]
    previous, current = events[-2:]
    old = analyze_item(db, snapshot, previous["item_text"])
    new = analyze_item(db, snapshot, current["item_text"])
    if action not in ("restart", "socket") and action not in TRACKABLE and action not in COMBINATIONS and action not in REVEALS:
        raise ValueError("Select the currency used for this change")
    action, _, _ = _transition(db, snapshot, previous["item_text"], old, new, action, session=session)
    with db:
        cursor = db.execute("""
            UPDATE craft_events SET status='confirmed', action=?
            WHERE session=? AND step=? AND step=(SELECT max(step) FROM craft_events WHERE session=?)
              AND status IN ('inferred','unknown')
        """, (action, session, current["step"], session))
        if not cursor.rowcount:
            raise ValueError("Session changed. Review the latest step.")
    return ledger(db, session)


def record_material(db, session, name, quantity, unit_exalt=None):
    """Explicit additional expenses only. Do not duplicate confirmed item changes."""
    if not db.execute("SELECT id FROM craft_sessions WHERE id=?", (session,)).fetchone():
        raise ValueError("Start a session first")
    if not db.execute("SELECT 1 FROM currency_catalog WHERE name=?", (name,)).fetchone():
        raise ValueError("Choose a supported currency name")
    if type(quantity) is not int or not 1 <= quantity <= 2**63 - 1:
        raise ValueError("Expected a positive whole quantity")
    if unit_exalt is not None:
        _amount(unit_exalt)
    with db:
        db.execute("INSERT INTO craft_materials(session,name,quantity,unit_exalt) VALUES (?,?,?,?)",
                   (session, name, quantity, None if unit_exalt is None else str(unit_exalt)))
    return ledger(db, session)
