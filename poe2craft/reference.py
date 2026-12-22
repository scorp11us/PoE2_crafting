"""Read the unmodified PoE-Craft scraper output supplied by the user."""

import json
import math
import sqlite3
from hashlib import sha256
from pathlib import Path

from .bow_profile import adjust_bows, profile_source
from .bows import REFERENCE_HASH, supplements

SOURCE = "YacineBedd/PoE-Craft/scraper/out"
IMPORTER_VERSION = 4


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Expected non-empty text, got {value!r}")
    return value


def _rows(value):
    if not isinstance(value, list) or not value:
        raise ValueError("Expected a non-empty list")
    return value


def _number(value, minimum=1):
    if type(value) is not int or not minimum <= value <= 2**63 - 1:
        raise ValueError(f"Expected an integer >= {minimum}, got {value!r}")
    return value


def _weight(value):
    return None if value is None else _number(value, 0)


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _ranges(values):
    if not isinstance(values, list):
        raise ValueError("Expected a list of stat ranges")
    for pair in values:
        if (not isinstance(pair, list) or len(pair) != 2
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in pair)
                or pair[0] > pair[1]):
            raise ValueError(f"Invalid stat range {pair!r}")
    return _json(values)


def _insert_class(db, snapshot, key, item_class):
    db.execute("INSERT INTO item_classes VALUES (?, ?, ?, ?)", (
        snapshot, _text(key), item_class["itemClass"], _json(item_class["classTags"])
    ))
    for base in _rows(item_class["bases"]):
        db.execute("INSERT INTO bases VALUES (?, ?, ?, ?, ?, ?, ?)", (
            snapshot, _text(base["metadata"]), key, _text(base["name"]),
            _json(base.get("requires", {})), _json(base.get("properties", {})),
            _json(base.get("implicits", []))
        ))


def _insert_modifier(db, snapshot, mod):
    key = _text(mod["id"])
    group = _text(mod["group"])
    db.execute("INSERT INTO modifiers VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (
        snapshot, key, _text(mod["name"]), _text(mod["text"]), _text(mod["affix"]),
        group, mod.get("reqDefence"), _json(mod["tags"])
    ))
    families = {group, *(_text(f) for f in _rows(mod["families"]))}
    db.executemany("INSERT INTO modifier_families VALUES (?, ?, ?)",
                   [(snapshot, key, f) for f in sorted(families)])
    db.executemany("INSERT INTO modifier_classes VALUES (?, ?, ?)",
                   [(snapshot, key, _text(c)) for c in _rows(mod["itemClasses"])])
    for tier in _rows(mod["tiers"]):
        rank = _number(tier["t"])
        db.execute("INSERT INTO tiers VALUES (?, ?, ?, ?, ?, ?, ?)", (
            snapshot, key, rank, _number(tier["ilvl"]), tier.get("name"),
            _ranges(tier["v"]), _weight(tier["weight"])
        ))
        for cls, weight in tier.get("weightByClass", {}).items():
            db.execute("INSERT INTO weight_overrides VALUES (?, ?, ?, ?, ?)",
                       (snapshot, key, rank, _text(cls), _weight(weight)))


def import_reference(db: sqlite3.Connection, folder: Path, *, bow_profile="reference") -> int:
    """Import bases and normal modifiers atomically from scraper/out, offline."""
    bases = (folder / "bases.json").read_bytes()
    mods = (folder / "mods.json").read_bytes()
    path = folder / "extras.json"
    extras = path.read_bytes() if path.is_file() else None
    source = SOURCE if extras is None else SOURCE + "#extras-sha256=" + sha256(extras).hexdigest()
    bases_hash, mods_hash = sha256(bases).hexdigest(), sha256(mods).hexdigest()
    if bow_profile == "1.0":
        source = profile_source(source, bases_hash, mods_hash)
    elif bow_profile != "reference":
        raise ValueError("Unknown bow profile")
    identity = (source, bases_hash, mods_hash, IMPORTER_VERSION)
    if db.in_transaction:
        raise ValueError("Import requires a connection without pending changes")
    with db:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute(
            """SELECT id FROM snapshots WHERE source=? AND bases_sha256=?
               AND mods_sha256=? AND importer_version=?""", identity
        ).fetchone()
        if existing:
            return existing[0]
        snapshot = db.execute(
            """INSERT INTO snapshots(source, bases_sha256, mods_sha256, importer_version)
               VALUES (?, ?, ?, ?)""", identity
        ).lastrowid
        context = "bases.json"
        try:
            classes = json.loads(bases)
            if not isinstance(classes, dict) or not classes:
                raise ValueError("Expected a non-empty map of item classes")
            for key, item_class in classes.items():
                context = f"bases.json / {key}"
                if key == "Bows" and identity[1] == REFERENCE_HASH:
                    item_class["bases"].extend(supplements(item_class["bases"]))
                _insert_class(db, snapshot, key, item_class)
            if extras is not None:
                context = "extras.json / essences"
                for effect in _rows(json.loads(extras)["essences"]):
                    if "Bows" in _rows(effect["classes"]):
                        db.execute("INSERT INTO bow_effects VALUES (?, ?, ?, ?, ?, ?, ?)", (
                            snapshot, _text(effect["name"]), effect["affix"], _text(effect["group"]),
                            _text(effect["text"]), _ranges(effect["v"]), _number(effect["modLevel"])
                        ))
            context = "mods.json"
            data = json.loads(mods)
            for pool in ("socketable", "desecrated"):
                context = f"mods.json / {pool}"
                for mod in data.get(pool, []):
                    if "Bows" not in mod.get("itemClasses", []):
                        continue
                    for tier in _rows(mod["tiers"]):
                        name = _text(tier["name"])
                        if name == "Aldur's Legacy" or "vaal" in name.lower():
                            continue
                        db.execute("INSERT INTO bow_special VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (
                            snapshot, pool, _text(mod["id"]), name, _text(mod["affix"]),
                            _json(_rows(mod["families"])), _json(mod["tags"]), _text(mod["text"]),
                            _ranges(tier["v"]), _number(tier["ilvl"]), _number(tier["t"])
                        ))
            context = "mods.json / normal"
            records = _rows(data["normal"])
            if bow_profile == "1.0":
                records = adjust_bows(records)
            for index, mod in enumerate(records):
                context = f"mods.json / normal[{index}]"
                _insert_modifier(db, snapshot, mod)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError,
                sqlite3.IntegrityError) as exc:
            raise ValueError(f"Invalid reference data in {context}: {exc}") from exc
    return snapshot
