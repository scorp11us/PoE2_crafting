"""Append-only item observations. Never charge for inferred actions."""

from collections import Counter
import json
from fractions import Fraction

from .advisor import advise
from .costs import _amount
from .analysis import ACTIONS, analyze_item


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
        result[m["mod_id"], m["tier"], tuple(m["values"]), entry["input"]["fractured"]] += 1
    return result


def observe(db, session, text, confirm=None):
    row = db.execute("SELECT * FROM craft_sessions WHERE id=?", (session,)).fetchone()
    if not row:
        raise ValueError("Unknown session")
    snapshot = row["snapshot"]
    previous = history(db, session)[-1]
    old = analyze_item(db, snapshot, previous["item_text"])
    config = json.loads(row["config"])
    report = _current(db, snapshot, text, config)
    new = report["item"]
    if any(old[k] != new[k] for k in ("base_id", "item_level")):
        raise ValueError("Different base or item level. Start a new session.")
    before, after = _mods(old), _mods(new)
    added, removed = list((after - before).elements()), list((before - after).elements())
    unchanged = old["additional_effects"] == new["additional_effects"]
    if unchanged and not added and not removed and old["rarity"] == new["rarity"]:
        raise ValueError("No change in recognized modifiers")
    action = None
    if unchanged and len(added) == 1 and not removed and not added[0][-1]:
        action = next((op["action"] for op in old["operation_preview"]
                       if op["result_rarity"] == new["rarity"]), None)
    if confirm is not None and (confirm not in ACTIONS or confirm != action):
        raise ValueError("Confirmed operation does not match the observed transition")
    status = "confirmed" if confirm else "inferred" if action else "unknown"
    delta = dict(added=added, removed=removed, effects_changed=not unchanged)
    with db:
        db.execute("INSERT INTO craft_events(session,step,item_text,action,status,delta) "
                   "VALUES (?,?,?,?,?,?)", (session, previous["step"] + 1, text,
                                             action, status, json.dumps(delta)))
    return _balance(db, session, report, config)


def _current(db, snapshot, text, config):
    report = advise(db, snapshot, text, config["goals"])
    # Copies of an intermediate state have no known price.
    report.pop("cheapest", None)
    for strategy in report["strategies"]:
        strategy["expected_cost"] = None
    return report


def _balance(db, session, report, config):
    report["ledger"] = ledger(db, session)
    remaining = report["ledger"]["remaining"]
    rates = {"exalt": 1, **(config.get("rates") or {})}
    if remaining is not None and report["strategies"]:
        affordable = [s for s in report["strategies"]
                      if all(a in rates for a in s["plan"])
                      and sum(_amount(rates[a]) for a in s["plan"]) <= Fraction(str(remaining))]
        report["affordable"] = affordable[0]["plan"] if affordable else None
    return report


def resume(db, session):
    row = db.execute("SELECT * FROM craft_sessions WHERE id=?", (session,)).fetchone()
    if not row:
        raise ValueError("Unknown session")
    event = history(db, session)[-1]
    config = json.loads(row["config"])
    text = event["item_text"]
    if event["step"]:
        report = _balance(db, session, _current(db, row["snapshot"], text, config), config)
    else:
        report = advise(db, row["snapshot"], text, **config)
    return text, config, report


def ledger(db, session):
    row = db.execute("SELECT config FROM craft_sessions WHERE id=?", (session,)).fetchone()
    if not row:
        raise ValueError("Unknown session")
    config = json.loads(row["config"])
    rates = {"exalt": 1, **(config.get("rates") or {})}
    spent = _amount(config.get("base_cost", 0))
    counts = Counter()
    pending = 0
    for event in history(db, session)[1:]:
        action = event["action"]
        if event["status"] == "confirmed":
            counts[action] += 1
            if action in rates:
                spent += _amount(rates[action])
                continue
        pending += 1
    remaining = None
    if not pending and config.get("budget") is not None:
        remaining = float(_amount(config["budget"]) - spent)
    return dict(confirmed=dict(counts), pending=pending, known_exalt=float(spent),
                remaining=remaining)


def confirm_last(db, session, action):
    with db:
        cursor = db.execute("""
            UPDATE craft_events SET status='confirmed'
            WHERE session=? AND step=(SELECT max(step) FROM craft_events WHERE session=?)
              AND status='inferred' AND action=?
        """, (session, session, action))
        if not cursor.rowcount:
            raise ValueError("Select the inferred currency for the latest step")
    return ledger(db, session)
