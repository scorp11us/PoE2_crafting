"""Standalone Windows overlay with an embedded, clean catalog."""
import json
import os
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import messagebox

from poe2craft.database import open_catalog
from poe2craft.quickbow import QuickBow


def check(root, db, catalog, settings):
    sample = (Path(__file__).parent / ("" if getattr(sys, "frozen", False) else "examples") / "heavy-bow-65.txt").read_text(encoding="utf-8")
    root.clipboard_get = lambda: sample.replace("\n", "\r\n")
    number = 1
    program_dir = settings.parent / "program"
    ui = QuickBow(root, db, catalog, settings, history_dir=program_dir, sequence=lambda: number)
    assert ui.history.path == program_dir / "craft-history.jsonl"
    root.deiconify()
    root.update()
    assert root.winfo_viewable() and ui.title["text"] == "Heavy Bow"
    assert "69 pDPS" in ui.details.get("1.0", "1.end")
    assert "Mark Skills" in ui.details.get("2.0", "2.end")
    assert not ui.history.path.exists()
    number += 1
    ui.poll()
    ui.poll()
    assert ui.history.count == 1
    ui.mod.current(next(i for i, rs in enumerate(ui.options.values()) if rs[0]["group_id"] == "AdditionalArrows"))
    ui.tiers()
    ui.tier.current(1)
    ui.add()
    ui.job.result(timeout=30)
    ui.poll()
    assert "82" in ui.next["text"], ui.next["text"]
    number += 1
    root.clipboard_get = lambda: sample.replace("65", "85")
    ui.poll()
    ui.job.result(timeout=30)
    ui.poll()
    assert "Chance" in ui.hint["text"]
    ui.language.current(1)
    ui.change_language()
    ui.job.result(timeout=30)
    ui.poll()
    assert ui.preference.read_text() == "Polski"
    assert ui.tier.current() == 1
    assert "Szansa" in ui.hint["text"], ui.hint["text"]
    assert ui.history.count == 2
    number += 1
    ui.poll()
    assert ui.history.count == 3
    ui.job.result(timeout=30)
    ui.poll()
    root.clipboard_get = lambda: "private unrelated clipboard text"
    number += 1
    ui.poll()
    ui.pause()
    root.clipboard_get = lambda: sample
    number += 1
    ui.poll()
    ui.pause()
    ui.poll()
    assert ui.history.count == 3
    raw = ui.history.path.read_text(encoding="utf-8")
    assert "private unrelated" not in raw
    events = [json.loads(line) for line in raw.splitlines()]
    copies = [row for row in events if row["event"] == "copy"]
    assert copies[1]["before"]["decision"]["minimum_ilvl"] == 82
    assert copies[2]["before"]["decision"]["plan"]["first"]
    assert copies[2]["previous_copy"] == copies[1]["copy_id"]
    ui.targets.selection_set(0)
    ui.remove()
    assert not ui.goals
    ui.close()


def main():
    folder = Path(__file__).resolve().parent
    catalog = folder / "poe2.sqlite3"
    root = tk.Tk()
    root.withdraw()
    testing = sys.argv[1:] == ["--self-test"]
    try:
        if not catalog.is_file():
            raise FileNotFoundError("Bow catalog not found.")
        with open_catalog(catalog) as db:
            if testing:
                with tempfile.TemporaryDirectory() as tmp:
                    check(root, db, catalog, Path(tmp) / "goals.json")
                return 0
            settings = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "PoE2Craft" / "goals.json"
            # PyInstaller extracts __file__ to a temporary directory on each run.
            program_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else folder
            QuickBow(root, db, catalog, settings, history_dir=program_dir)
            root.deiconify()
            root.mainloop()
    except Exception as exc:
        if not testing:
            messagebox.showerror("PoE2 Crafting", str(exc))
        else:
            raise
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
