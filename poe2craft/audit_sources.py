"""Read-only comparison of local bow tiers, RePoE PoE2 and Craft of Exile via exile-mcp."""

import argparse
import gzip
import json
from pathlib import Path

from .bows import bow_list
from .catalog import normal_pool, snapshot_info
from .database import open_catalog


def compare(db, snapshot, repoe, coe):
    def read(name):
        return json.loads((repoe / name).read_bytes())

    groups = read("mods_by_base.json")["Bows"]
    mods = read("mods.json")
    with (gzip.open if coe.suffix == ".gz" else open)(coe, "rb") as stream:
        export = json.load(stream)
    candidates = export["classes"]["Bows"]["tiers"]
    remote = {x["id"]: x for x in candidates}
    if len(remote) != len(candidates):
        raise ValueError("Duplicate Craft of Exile modifier IDs")
    pools = {}
    for group in groups.values():
        members = {key: (side, level) for side in ("prefix", "suffix")
                   for family in group["mods"][side].values() for key, level in family.items()}
        for base in group["bases"]:
            if base in pools:
                raise ValueError("Duplicate RePoE base ID")
            pools[base] = members
    bows = bow_list(db, snapshot)
    if not bows:
        raise ValueError("No bows in snapshot")
    baseline = pools[bows[0]["base_id"]]
    if any(pools.get(b["base_id"]) != baseline for b in bows):
        raise ValueError("Missing or divergent RePoE bow pools. Review each base separately.")
    local = normal_pool(db, snapshot, bows[0]["base_id"], 2**63 - 1)
    if any(normal_pool(db, snapshot, b["base_id"], 2**63 - 1) != local for b in bows[1:]):
        raise ValueError("Local bow pools differ")
    by_key = {(r["affix"], r["tier_name"], r["min_item_level"], tuple(sorted(r["families"]))): r
              for r in local}
    if len(by_key) != len(local):
        raise ValueError("Ambiguous local tier identity")
    mismatches = {}
    matched = 0
    for key, (side, level) in baseline.items():
        x = remote.get(key)
        m = mods[key]
        if (not x or (x["side"], x["ilvl"]) != (side, level)
                or (m["generation_type"], m["required_level"]) != (side, level)
                or m["name"] != x["name"] or sorted(m["groups"]) != sorted(x["families"])):
            mismatches[key] = ["source identity"]
            continue
        row = by_key.pop((side, x["name"], level, tuple(sorted(x["families"]))), None)
        if not row:
            mismatches[key] = ["absent locally"]
            continue
        matched += 1
        ranges = [[v["min"], v["max"]] for v in x["ranges"]]
        differences = [field for field in ("weight", "tier") if row[field] != x[field]]
        if row["ranges"] != ranges:
            differences.append("range representation")
        if differences:
            mismatches[key] = differences
    return dict(snapshot=snapshot, bows=len(bows), repoe_ordinary=len(baseline),
                coe_version=export["sourceVersion"], coe_date=export["fetchedAt"],
                coe_outside_ordinary=sorted(remote.keys() - baseline.keys()),
                matched=matched, local_only=[r["tier_name"] for r in by_key.values()],
                differences=mismatches, verification="unverified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repoe", type=Path)
    parser.add_argument("coe", type=Path)
    parser.add_argument("--db", type=Path, default=Path("poe2.sqlite3"))
    parser.add_argument("--snapshot", type=int)
    args = parser.parse_args()
    if not args.db.is_file():
        parser.error("Import a reference catalog first")
    try:
        with open_catalog(args.db) as db:
            sid = snapshot_info(db, args.snapshot)["id"]
            print(json.dumps(compare(db, sid, args.repoe, args.coe), indent=2))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))
