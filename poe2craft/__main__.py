"""Command-line access to crafting analysis and optional exchange downloads."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .advisor import advise, summary as advisor_summary
from .bow_special import REVEALS, special_effects
from .omens import COMBINATIONS
from .sessions import start, observe, history as session_history, ledger, record_material
from .analysis import ACTIONS, analyze_item
from .bows import overview
from .currency import (PREVIEWS, SUPPORT, CONFIGURATION, coverage, TRACKABLE, catalog,
                       filter_catalog, preview, effects)
from .catalog import normal_pool, snapshot_info
from .costs import plan_cost, cost_summary
from .database import open_catalog
from .exchange import local_rates, parse_hour, rate_history, update_exchange
from .listings import listing_report, listing_summary
from .probability import odds, simulate
from .reference import import_reference
from .scout import scout_history, update_scout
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
    parser = argparse.ArgumentParser(description="PoE2 Crafting Analyzer")
    parser.add_argument("--db", type=Path, default=Path("poe2.sqlite3"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Create an empty catalog or migrate it")
    scout = commands.add_parser("scout-update", help="Manually fetch PoE2 Scout currency prices")
    scout.add_argument("--league", required=True, help="Exact PoE2 league name")
    update = commands.add_parser("exchange-update", help="Save a completed GGG exchange hour")
    update.add_argument("--file", type=Path, help="Import a separate offline exchange response")
    rates = commands.add_parser("rates", help="Show stored exchange rates and snapshots")
    rates.add_argument("--limit", type=int, default=24, help="Number of stored snapshots to show")
    cost = commands.add_parser("cost", help="Estimate repeat costs and budget risk")
    cost.add_argument("--base-cost", required=True, help="Cost of each equivalent starting item")
    cost.add_argument("--budget", required=True, help="Total available including bases")
    cost.add_argument("--unit", choices=["exalt", "divine"], default="exalt")
    cost.add_argument("--rate", action="append", default=[], help="Local assumption, e.g. divine=100")
    for command in (update, rates, cost):
        command.add_argument("--hour", type=parse_hour, help="UTC start such as 2026-01-01T12:00Z")
    for command in (rates, cost):
        command.add_argument("--league", required=True)
        sources = ["ggg", "scout", "file"] + (["local"] if command is cost else [])
        command.add_argument("--source", choices=sources, default="ggg")
        command.add_argument("--refresh", action="store_true", help="Fetch GGG data if uncached")
    load = commands.add_parser("import-reference", help="Load local PoE-Craft JSON files")
    load.add_argument("--bow-profile", choices=["reference", "1.0"], default="reference")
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
    for command in (sim, cost):
        command.add_argument("--plan", nargs="+", required=True, choices=ACTIONS)
        command.add_argument("--trials", type=int, default=10000)
        command.add_argument("--seed", type=int, default=0)
    for command in (analyze, trade, estimate, sim, cost):
        command.add_argument("file", nargs="?", type=Path, help="UTF-8 text file (default: stdin)")
        command.add_argument("--snapshot", type=int)
        command.add_argument("--summary", action="store_true", help="Print a text report")
    for command in (estimate, sim, cost):
        command.add_argument("--mod", required=command is not estimate, help="Exact modifier or group ID")
        command.add_argument("--tier", type=int, help="Exact catalog tier of the target")
    listings = commands.add_parser("listings", help="Summarize manually collected asking prices offline")
    listings.add_argument("file", type=Path)
    listings.add_argument("--summary", action="store_true")
    currencies = commands.add_parser("currencies", help="List currency coverage")
    currencies.add_argument("--summary", action="store_true")
    currencies.add_argument("--search", default="")
    currencies.add_argument("--support", choices=SUPPORT, default="all")
    currencies.add_argument("--status", choices=CONFIGURATION, default="all")
    bows = commands.add_parser("bows", help="Compare bow bases")
    bows.add_argument("--ilvl", type=int, default=82)
    materials = commands.add_parser("effects", help="Inspect bow essences and alloys")
    materials.add_argument("file", type=Path)
    special = commands.add_parser("bow-effects", help="List exported socket effects or Desecration candidates")
    special.add_argument("pool", choices=["socketable", "desecrated"])
    currency = commands.add_parser("currency", help="Preview a single currency on a bow")
    currency.add_argument("file", type=Path)
    currency.add_argument("--action", required=True, choices=[*TRACKABLE, *COMBINATIONS, *REVEALS, *PREVIEWS])
    currency.add_argument("--side", choices=["prefix", "suffix"], help="Directional omen")
    desktop = commands.add_parser("desktop", help="Open the local bow workbench")
    for command in (desktop, bows, materials, currency, special):
        command.add_argument("--snapshot", type=int)
    advisor = commands.add_parser("advise", help="Compare bow crafting plans")
    advisor.add_argument("--snapshot", type=int)
    advisor.add_argument("file", type=Path)
    advisor.add_argument("config", type=Path)
    advisor.add_argument("--start", action="store_true", help="Save a local session")
    advisor.add_argument("--summary", action="store_true")
    update_item = commands.add_parser("observe", help="Record a bow and recalculate plans")
    update_item.add_argument("session", type=int)
    update_item.add_argument("file", type=Path)
    update_item.add_argument("--forecast", action="store_true",
                             help="Evaluate a manually entered foreseen result without saving it")
    update_item.add_argument("--unchanged-chaos", action="store_true",
                             help="Count one explicitly confirmed Chaos roll with identical bow text")
    update_item.add_argument("--confirm", choices=[*TRACKABLE, *COMBINATIONS, *REVEALS, "restart", "socket"])
    material = commands.add_parser("spend", help="Log an additional expense without changing the item")
    material.add_argument("session", type=int)
    material.add_argument("name")
    material.add_argument("--quantity", type=int, default=1)
    material.add_argument("--unit-exalt")
    log = commands.add_parser("history")
    log.add_argument("session", type=int)
    args = parser.parse_args()
    if args.command == "listings":
        try:
            report = listing_report(json.loads(args.file.read_text(encoding="utf-8-sig")))
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        print(listing_summary(report) if args.summary else json.dumps(report, indent=2))
        return
    if args.command not in ("currencies", "init", "import-reference", "exchange-update", "scout-update") and not args.db.is_file():
        parser.error("Database not found. Run import-reference first.")
    try:
        with open_catalog(args.db) as db:
            if args.command == "currencies":
                rows = filter_catalog(catalog(db), args.search, args.support, args.status)
                print(json.dumps(coverage(rows=rows) if args.summary else list(rows), indent=2))
                return
            if args.command == "bows":
                print(json.dumps(list(overview(db, snapshot_info(db, args.snapshot)["id"], args.ilvl)), indent=2))
                return
            if args.command == "effects":
                print(json.dumps(effects(db, snapshot_info(db, args.snapshot)["id"],
                                         args.file.read_text(encoding="utf-8-sig")), indent=2))
                return
            if args.command == "bow-effects":
                print(json.dumps(special_effects(db, snapshot_info(db, args.snapshot)["id"], args.pool), indent=2))
                return
            if args.command == "currency":
                print(json.dumps(preview(db, snapshot_info(db, args.snapshot)["id"],
                                         args.file.read_text(encoding="utf-8-sig"),
                                         args.action, args.side), indent=2))
                return
            if args.command == "desktop":
                from .desktop import launch
                launch(db, args.snapshot)
                return
            if args.command == "spend":
                print(json.dumps(record_material(db, args.session, args.name, args.quantity,
                                                 args.unit_exalt), indent=2))
                return
            if args.command == "history":
                print(json.dumps(dict(ledger=ledger(db, args.session), events=session_history(db, args.session)), indent=2))
                return
            if args.command == "observe":
                result = observe(db, args.session, args.file.read_text(encoding="utf-8-sig"), args.confirm,
                                 unchanged_chaos=args.unchanged_chaos, forecast=args.forecast)
                print(advisor_summary(result))
                return
            if args.command == "advise":
                snapshot = snapshot_info(db, args.snapshot)["id"]
                text = args.file.read_text(encoding="utf-8-sig")
                config = json.loads(args.config.read_text(encoding="utf-8-sig"))
                fields = {"goals", "rates", "budget", "base_cost", "grade", "omens",
                          "fresh_base_cost", "essences", "omen_limit", "adaptive"}
                if not isinstance(config, dict) or "goals" not in config or set(config) - fields:
                    raise ValueError("Expected goals and supported advisor settings")
                if args.start:
                    session, result = start(db, snapshot, text, config)
                    result["session"] = session
                    if args.summary:
                        print(f"Session {session}")
                else:
                    result = advise(db, snapshot, text, **config)
                print(advisor_summary(result) if args.summary else json.dumps(result, indent=2))
                return
            if args.command == "init":
                print(f"Catalog ready: {args.db}")
                return
            if args.command == "scout-update":
                print(json.dumps(update_scout(db, args.league), indent=2))
                return
            if args.command == "exchange-update":
                print(json.dumps(update_exchange(db, args.hour, file=args.file), indent=2))
                return
            if args.command == "cost" and args.rate and args.source != "local":
                raise ValueError("--rate requires --source local")
            if args.command == "cost" and args.source == "local":
                if args.hour is not None or args.refresh:
                    raise ValueError("Local assumptions cannot use --hour or --refresh")
                history = [local_rates(args.league, args.rate)]
            elif args.command in ("rates", "cost"):
                if args.refresh:
                    if args.source != "ggg":
                        raise ValueError("--refresh requires --source ggg")
                    args.hour = parse_hour(update_exchange(db, args.hour)["hour"])
                limit = args.limit if args.command == "rates" else 1
                if args.source == "scout":
                    history = scout_history(db, args.league, hour=args.hour, limit=limit)
                else:
                    history = rate_history(db, args.league, source=args.source, hour=args.hour,
                                           limit=limit)
                if args.command == "rates":
                    print(json.dumps(history, indent=2))
                    return
            if args.command == "import-reference":
                snapshot = import_reference(db, args.folder, bow_profile=args.bow_profile)
            else:
                snapshot = args.snapshot
            result = snapshot_info(db, snapshot)
            result["verification"] = "unverified"
            if args.command in ("analyze", "trade", "odds", "simulate", "cost"):
                text = args.file.read_text(encoding="utf-8-sig") if args.file else sys.stdin.read()
                if args.command == "analyze":
                    result = analyze_item(db, result["id"], text)
                elif args.command == "trade":
                    result = trade_filters(db, result["id"], text, league=args.league,
                                           tolerance=args.tolerance, profile=args.profile,
                                           weapon_mode=args.weapon_mode)
                elif args.command == "odds":
                    result = odds(db, result["id"], text, args.action, mod=args.mod, tier=args.tier)
                elif args.command == "cost":
                    result = plan_cost(db, result["id"], text, args.plan, mod=args.mod,
                                       tier=args.tier, trials=args.trials, seed=args.seed,
                                       digest=history[0], base_cost=args.base_cost,
                                       budget=args.budget, unit=args.unit)
                else:
                    result = simulate(db, result["id"], text, args.plan, mod=args.mod,
                                      tier=args.tier, trials=args.trials, seed=args.seed)
                if args.summary:
                    formatter = {"analyze": item_summary, "trade": trade_summary, "cost": cost_summary}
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
