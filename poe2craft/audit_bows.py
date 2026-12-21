"""Offline cross-check against exported Lua text, without evaluating Lua."""

import argparse
from collections import defaultdict
from pathlib import Path
import re

from .bows import overview
from .catalog import normal_pool, snapshot_info
from .database import open_catalog


def compare_tiers(rows, lua):
    tags = {"bow", "weapon", "two_hand_weapon", "twohand", "ranged", "default"}
    candidates = defaultdict(set)
    for line in lua.splitlines():
        m = re.search(r'type = "(Prefix|Suffix)", affix = "([^"]+)", (.*?)statOrder = .*?'
                      r'level = (\d+), .*?weightKey = \{([^}]+)\}, weightVal = \{([^}]+)\}', line)
        if not m:
            continue
        side, name, stats, level, keys, values = m.groups()
        weights = zip(re.findall(r'"([^"]+)"', keys), map(int, re.findall(r'-?\d+', values)))
        if next((w for k, w in weights if k in tags), 0) <= 0:
            continue
        candidates[side.lower(), name, int(level)].add("\n".join(re.findall(r'"([^"]+)"', stats)))
    if not candidates:
        raise ValueError("Unrecognized ModItem.lua format")
    for row in rows:
        key = row["affix"], row["tier_name"], row["min_item_level"]
        ranges = [f"({a:g}-{b:g})" if a != b else f"{a:g}" for a, b in row["ranges"]]
        text = row["template"].format(*ranges)
        yield row, bool(candidates[key]), text in candidates[key]


def report(db, folder):
    snapshot = snapshot_info(db)["id"]
    lua = (folder / "Bases/bow.lua").read_text(encoding="utf-8")
    bows = list(overview(db, snapshot, 82))
    print("| Base | ID suffix | Base damage | APS | Crit % | Base DPS | Differences vs PoB |")
    print("|---|---|---|---|---|---|---|")
    for b in bows:
        props = b["properties"]
        kind = "Physical" if b["physical_dps"] is not None else "Chaos"
        lo, hi = props[kind + " Damage"]
        aps, crit = props["Attacks per Second"], props["Critical Hit Chance"]
        data = lua.split('itemBases["' + b["base_id"] + '"]')[1].split('itemBases')[0]
        diffs = []
        name = re.search('name = "([^"]+)"', data)[1]
        if b["name"] != name:
            diffs.append(name)
        for key, v in ((kind+"Min", lo), (kind+"Max", hi), ("AttackRateBase", aps), ("CritChanceBase", crit)):
            value = re.search(key + r' = ([.0-9]+)', data)
            if not value or float(value[1]) != v:
                diffs.append(f"{key} {value[1] if value else 'unknown'}")
        print(f"| {b['name']} | {b['base_id'].split('/')[-1]} | {kind} {lo:g}–{hi:g} | "
              f"{aps:g} | {crit:g} | {(lo+hi)*aps/2:.2f} | {', '.join(diffs) or '—'} |")

    rows = normal_pool(db, snapshot, bows[0]["base_id"], 82)
    results = list(compare_tiers(rows, (folder / "ModItem.lua").read_text(encoding="utf-8")))
    print(f"\nOf {len(rows)} rows, {sum(r[1] for r in results)} match side, affix name and level. "
          f"{sum(r[2] for r in results)} also match rendered stat text exactly.\n")
    for row, found, exact in results:
        if not exact:
            reason = "stat text differs" if found else "no matching name, level and side"
            print(f"- {row['group_id']} T{row['tier']} ({row['tier_name']}) — {reason}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("data", type=Path)
    parser.add_argument("--db", default="poe2.sqlite3")
    args = parser.parse_args()
    with open_catalog(args.db) as connection:
        report(connection, args.data)
