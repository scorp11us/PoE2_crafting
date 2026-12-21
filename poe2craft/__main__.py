"""Command-line access to the offline catalog."""

import argparse
import json
import sqlite3
from pathlib import Path

from .catalog import normal_pool, snapshot_info
from .database import open_catalog
from .reference import import_reference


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
    args = parser.parse_args()
    if args.command in ("pool", "info") and not args.db.is_file():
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
            if args.command == "pool":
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
