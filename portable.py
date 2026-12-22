"""Standalone Windows overlay with an embedded, clean catalog."""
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
    ui = QuickBow(root, db, catalog, settings)
    root.deiconify()
    root.update()
    assert root.winfo_viewable() and ui.title["text"] == "Heavy Bow"
    assert "69 pDPS" in ui.details.get(0)
    assert "Mark Skills" in ui.details.get(1)
    ui.mod.current(next(i for i, rs in enumerate(ui.options.values()) if rs[0]["group_id"] == "AdditionalArrows"))
    ui.tiers()
    ui.tier.current(1)
    ui.add()
    ui.job.result(timeout=30)
    ui.poll()
    assert "82" in ui.next["text"], ui.next["text"]
    root.clipboard_get = lambda: sample.replace("65", "85")
    ui.poll()
    ui.job.result(timeout=30)
    ui.poll()
    assert "Szansa" in ui.hint["text"], ui.hint["text"]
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
            raise FileNotFoundError("Brak katalogu łuków.")
        with open_catalog(catalog) as db:
            if testing:
                with tempfile.TemporaryDirectory() as tmp:
                    check(root, db, catalog, Path(tmp) / "goals.json")
                return 0
            settings = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "PoE2Craft" / "goals.json"
            QuickBow(root, db, catalog, settings)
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
