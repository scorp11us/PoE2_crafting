"""Command-line access to the offline catalog."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .analysis import ACTIONS, analyze_item
from .catalog import normal_pool, snapshot_info
from .database import open_catalog
from .probability import odds, simulate
from .reference import import_reference
from .trade import trade_filters, trade_summary
from .weapons import weapon_summary


def item_summary(result):
    """Keep clipboard observations and provisional catalog matches distinct."""
    title = result["name"] or result["base"]
    lines = [
        f"{title} | {result['base']} | {result['rarity'].title()} | iLvl {result['item_level']}",
        f"Reference snapshot {result['snapshot_id']} (unverified)",
    ]
    if result["flags"]:
        lines.append("Flags: " + ", ".join(result["flags"]))
    lines.extend(weapon_summary(result["weapon"]))
    for effect in result["additional_effects"]:
        lines.append(f"{effect['kind'].title()}: {effect['text']}")
    for entry in result["explicit"]:
        source = entry["input"]
        label = "Unresolved"
        if len(entry["matches"]) == 1:
            match = entry["matches"][0]
            label = f"{match['affix'].title()} T{match['tier']}"
        elif source["kind"] != "plain":
            label += f" ({source['kind']} header)"
        if source["fractured"]:
            label += " [fractured]"
        lines.append(f"{label}: " + source["text"].replace("\n", " / "))
    slots = result["open_slots"]
    if slots is None:
        lines.append("Free slots: unknown")
    else:
        lines.append(f"Free slots: {slots['prefix']} prefix, {slots['suffix']} suffix")
    for issue in result["issues"]:
        lines.append("Warning: " + issue)
    if not result["operation_preview"]:
        lines.append("No basic add-one operation preview available.")
    for action in result["operation_preview"]:
        counts = action["candidate_tiers"]
        lines.append(f"{action['currency']} -> {action['result_rarity'].title()} | "
                     f"candidate tiers: {counts.get('prefix', 0)} prefix, "
                     f"{counts.get('suffix', 0)} suffix | unknown weights: {action['unknown_weights']}")
    return "\n".join(lines)


def probability_summary(result):
    lines = [
        f"{result['base']} | iLvl {result['item_level']} | " + " -> ".join(result["plan"]),
        f"Unverified estimates | snapshot {result['snapshot_id']} | {result['model']}",
    ]
    if result["target_mod"]:
        tier = f"T{result['target_tier']}" if result["target_tier"] else "any tier"
        lines.append(f"Target: {result['target_mod']} ({tier})")
    if "trials" in result:
        lines.append(f"Monte Carlo: {result['hits']}/{result['trials']} hits "
                     f"({result['probability']:.6%}) | seed {result['seed']}")
        for i, action in enumerate(result["plan"]):
            lines.append(f"{i+1}. {action}: {result['uses_by_step'][i]} uses, "
                         f"{result['hits_by_step'][i]} first hits")
        lines.append(f"Stalled before completing plan: {result['stalled']}")
    else:
        total = result["total_weight"]
        lines.append(f"Eligible tiers: {result['candidate_count']} | total weight {total}")
        for side, weight in result["side_weights"].items():
            lines.append(f"{side.title()}: {weight / total:.6%}")
        if result["target_mod"]:
            lines.append(f"Target chance: {result['selected_weight']}/{total} "
                         f"({result['probability']:.6%})")
        for row in result["outcomes"]:
            lines.append(f"{row['affix']} | {row['mod_id']} T{row['tier']} "
                         f"({row['tier_name'] or row['name']}) | "
                         f"{row['weight']}/{total} = {row['probability']:.6%}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="PoE2 Crafting Analyzer · offline catalog")
    parser.add_argument("--db", type=Path, default=Path("poe2.sqlite3"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Create an empty catalog or migrate it")
    load = commands.add_parser("import-reference", help="Load local PoE-Craft JSON files")
    load.add_argument("folder", type=Path, help="Path to scraper/out")
    info = commands.add_parser("info", help="Show snapshot provenance and counts")
    info.add_argument("--snapshot", type=int)
    pool = commands.add_parser("pool", help="List unverified normal modifier candidates")
    pool.add_argument("base", help="Exact name or metadata ID")
    pool.add_argument("--ilvl", type=int, required=True)
    pool.add_argument("--snapshot", type=int)
    pool.add_argument("--block", action="append", default=[], help="Exclude a modifier family")
    analyze = commands.add_parser("analyze", help="Inspect one copied English item")
    trade = commands.add_parser("trade", help="Prepare manual PoE2 Trade comparison filters")
    trade.add_argument("--league", required=True, help="League to select on Trade")
    trade.add_argument("--tolerance", type=int, default=10, help="Roll tolerance in percent")
    trade.add_argument("--profile", choices=["equipment", "base"], default="equipment",
                       help="Compare finished equipment or crafting bases")
    trade.add_argument("--weapon-mode", choices=["similar", "upgrade"], default="similar",
                       help="Compare similar weapon properties or require equal or better values")
    estimate = commands.add_parser("odds", help="Estimate one roll using unverified weights")
    estimate.add_argument("--action", required=True, choices=ACTIONS)
    sim = commands.add_parser("simulate", help="Estimate first hits over a fixed plan")
    sim.add_argument("--plan", nargs="+", required=True, choices=ACTIONS)
    sim.add_argument("--trials", type=int, default=10000)
    sim.add_argument("--seed", type=int, default=0)
    for command in (analyze, trade, estimate, sim):
        command.add_argument("file", nargs="?", type=Path, help="UTF-8 text file (default: stdin)")
        command.add_argument("--snapshot", type=int)
        command.add_argument("--summary", action="store_true", help="Print a text report")
    for command in (estimate, sim):
        command.add_argument("--mod", required=command is sim, help="Exact modifier or group ID")
        command.add_argument("--tier", type=int, help="Exact catalog tier of the target")
    args = parser.parse_args()
    if args.command not in ("init", "import-reference") and not args.db.is_file():
        parser.error("Database not found. Run import-reference first.")
    try:
        with open_catalog(args.db) as db:
            if args.command == "init":
                print(f"Catalog ready: {args.db}")
                return
            if args.command == "import-reference":
                snapshot = import_reference(db, args.folder)
            else:
                snapshot = args.snapshot
            result = snapshot_info(db, snapshot)
            result["verification"] = "unverified"
            if args.command in ("analyze", "trade", "odds", "simulate"):
                text = args.file.read_text(encoding="utf-8-sig") if args.file else sys.stdin.read()
                if args.command == "analyze":
                    result = analyze_item(db, result["id"], text)
                elif args.command == "trade":
                    result = trade_filters(db, result["id"], text, league=args.league,
                                           tolerance=args.tolerance, profile=args.profile,
                                           weapon_mode=args.weapon_mode)
                elif args.command == "odds":
                    result = odds(db, result["id"], text, args.action, mod=args.mod, tier=args.tier)
                else:
                    result = simulate(db, result["id"], text, args.plan, mod=args.mod,
                                      tier=args.tier, trials=args.trials, seed=args.seed)
                if args.summary:
                    formatter = {"analyze": item_summary, "trade": trade_summary}
                    print(formatter.get(args.command, probability_summary)(result))
                    return
            elif args.command == "pool":
                candidates = normal_pool(db, result["id"], args.base, args.ilvl,
                                         blocked_families=tuple(args.block))
                result = {
                    "snapshot": result, "base": args.base, "item_level": args.ilvl,
                    "blocked_families": args.block, "candidate_count": len(candidates),
                    "unknown_weights": sum(c["weight"] is None for c in candidates),
                    "candidates": candidates,
                }
            print(json.dumps(result, indent=2))
    except (ValueError, sqlite3.Error, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
