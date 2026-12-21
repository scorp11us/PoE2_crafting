"""Non-unique bow variants missing in the b8aecd3 export. See docs/bow-audit.md."""

from .catalog import find_base, normal_pool, snapshot_info

ROOT = "Metadata/Items/Weapons/TwoHandWeapons/Bows/FourBow"
SHORT = "Runeforged Shortbow"
REFERENCE_HASH = "0b78dd4424346cbe145beafb23954773470f84581df407539c16527067f3365b"
SUPPLEMENT_IDS = {ROOT + v for v in ("Verisium2b", "10Endgame", "12Endgame")}
DISPUTED = {"Artillery Bow", "Cultist Bow", "Double Limb Bow", "Fanatic Bow",
            "Greatbow", "Heavy Bow", "Obliterator Bow", "Tribal Bow"}


def supplements(bases):
    known = {b["metadata"] for b in bases}
    if ROOT + "1" not in known:
        return []
    variants = [
        ("Verisium2b", SHORT, {"level": 55, "dex": 97}, [44, 81], 1.4,
         ["Projectiles have 50% chance for an additional Projectile when Forking"]),
        ("10Endgame", "Chieftain Bow", {"level": 76, "dex": 163}, [38, 79], 1.15,
         ["Targets can be affected by +1 of your Poisons at the same time"]),
        ("12Endgame", "Warbow", {"level": 75, "str": 41, "dex": 153}, [46, 77], 1.1,
         ["+20% to Maximum Quality", "50% reduced Projectile Range"]),
    ]
    return [dict(name=name, metadata=ROOT + suffix, requires=req,
                 properties={"Physical Damage": damage, "Critical Hit Chance": 5,
                             "Attacks per Second": aps},
                 implicits=[{"text": line, "v": []} for line in effects])
            for suffix, name, req, damage, aps, effects in variants if ROOT + suffix not in known]


def bow_list(db, snapshot):
    info = snapshot_info(db, snapshot)
    bases = [find_base(db, snapshot, r[0]) for r in db.execute(
        "SELECT base_id FROM bases WHERE snapshot_id=? AND class_id='Bows' "
        "AND lower(base_id) NOT LIKE '%unique%' ORDER BY name, base_id", (snapshot,))]


    for b in bases:
        b["source"] = info["source"]
        if info["bases_sha256"] == REFERENCE_HASH:
            if b["base_id"] in SUPPLEMENT_IDS:
                b["source"] = "PathOfBuilding-PoE2 4ca8cb2"
            if b["name"] in DISPUTED:
                b["warning"] = "Conflicting weapon properties across sources. Check copied stats."
    return bases


def overview(db, snapshot, level):
    for base in bow_list(db, snapshot):
        rows = normal_pool(db, snapshot, base["base_id"], level)
        props = base["properties"]
        damage = props.get("Physical Damage")
        aps = props.get("Attacks per Second")
        chaos = props.get("Chaos Damage")
        yield dict(base, item_level=level, physical_dps=sum(damage)*aps/2 if damage and aps else None,
                   chaos_dps=sum(chaos)*aps/2 if chaos and aps else None,
                   tiers=len(rows), unknown_weights=sum(r["weight"] is None for r in rows),
                   verification="unverified")
