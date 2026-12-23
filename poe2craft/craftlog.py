"""Local, append-only bow observations. No keys, inferred currency or unrelated clipboard text."""
from datetime import datetime, timezone
import json
import sys
from uuid import uuid4


def clipboard_sequence():
    if sys.platform == "win32":
        from ctypes import windll
        return windll.user32.GetClipboardSequenceNumber()
    return None


def decision(report):
    plan = report.get("adaptive", {})
    return dict(grade_comparison=report.get("grade_comparison"),
                status=report["status"], economy=report.get("economy"), goals=report["goals"],
                minimum_ilvl=report.get("minimum_ilvl"), recovery=report.get("recovery", []),
                plan={key: plan[key] for key in ("first", "probability", "alternatives",
                      "removal_risk", "unavailable", "first_cost") if key in plan},
                warnings=report.get("warnings", []))


class CraftLog:
    def __init__(self, path, catalog):
        self.path = path
        self.run = uuid4().hex
        self.catalog = {k: catalog[k] for k in ("source", "importer_version", "mods_sha256",
                                               "bases_sha256") if k in catalog}
        self.current = None
        self.previous = None
        self.count = 0

    def append(self, kind, **fields):
        row = dict(version=1, run=self.run, at=datetime.now(timezone.utc).isoformat(),
                   event=kind, copy_id=self.current, **fields)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")

    def copy(self, item, text, goals, displayed):
        self.current = None
        if not item or item.get("class_id") != "Bows":
            return
        self.current = uuid4().hex
        try:
            self.append("copy", previous_copy=self.previous, before=displayed,
                        catalog=self.catalog, goals=goals, text=text,
                        item={k: item[k] for k in ("base", "base_id", "item_level", "rarity",
                              "explicit", "additional_effects", "weapon", "issues") if k in item})
        except OSError:
            self.current = None
            raise
        self.previous = self.current
        self.count += 1

    def display(self, displayed):
        if self.current:
            self.append("display", **displayed)
