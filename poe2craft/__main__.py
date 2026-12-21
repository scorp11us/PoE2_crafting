"""Command-line access to the offline catalog."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .analysis import analyze_item
from .catalog import normal_pool, snapshot_info
from .database import open_catalog
from .reference import import_reference


def item_summary(result):
    """Keep clipboard observations and provisional catalog matches distinct."""
    title = result["name"] or result["base"]
    lines = [
        f"{title} | {result['base']} | {result['rarity'].title()} | iLvl {result['item_level']}",
        f"Reference snapshot {result['snapshot_id']} (unverified)",
    ]
    if result["flags"]:
        lines.append("Flags: " + ", ".join(result["flags"]))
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
    analyze.add_argument("file", nargs="?", type=Path, help="UTF-8 text file (default: stdin)")
    analyze.add_argument("--snapshot", type=int)
    analyze.add_argument("--summary", action="store_true", help="Print a short text report")
    args = parser.parse_args()
    if args.command in ("pool", "info", "analyze") and not args.db.is_file():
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
            if args.command == "analyze":
                text = args.file.read_text(encoding="utf-8-sig") if args.file else sys.stdin.read()
                result = analyze_item(db, result["id"], text)
                if args.summary:
                    print(item_summary(result))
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
