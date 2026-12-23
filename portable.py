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


def check(root, db, catalog, settings, live=False):
    sample = (Path(__file__).parent / ("" if getattr(sys, "frozen", False) else "examples") / "heavy-bow-65.txt").read_text(encoding="utf-8")
    root.clipboard_get = lambda: sample.replace("\n", "\r\n")
    number = 1
    program_dir = settings.parent / "program"
    ui = QuickBow(root, db, catalog, settings, history_dir=program_dir, sequence=lambda: number, online=False)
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
    assert "Chance" in ui.hint["text"] and "Next roll" in ui.hint["text"]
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
    if ui.job:
        ui.job.result(timeout=30)
        ui.poll()
    assert ui.cached.cache_info().hits >= 2
    ui.toggle_view()
    root.update_idletasks()
    assert not ui.details.winfo_manager() and ui.hint.winfo_manager()
    ui.adjust("opacity", 80)
    ui.adjust("scale", 115)
    ui.toggle_view()
    assert ui.details.winfo_manager()
    ui.adjust("scale", 100)
    ui.adjust("opacity", 100)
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
    if getattr(sys, "frozen", False):
        number += 1
        root.clipboard_get = lambda: (
            "Item Class: Bows\nRarity: Magic\nGreatbow of Shining\n--------\nItem Level: 60\n--------\n"
            '{ Suffix Modifier "of Shining" (Tier: 3) — Attack }\n'
            "+20(10-20) to Accuracy Rating\n5% increased Light Radius")
        ui.poll()
        assert not ui.item["issues"]
        assert ui.item["explicit"][0]["matches"][0]["tier"] == 3
        rare = ui.text.replace("Rarity: Magic", "Rarity: Rare").replace("Greatbow of Shining", "Greatbow")
        rare += ('\n{ Suffix Modifier (Tier: 1) }\n18(17-19)% increased Attack Speed'
                 '\n{ Suffix Modifier (Tier: 3) }\nLeeches 7.85(7-7.9)% of Physical Damage as Life')
        number += 1
        root.clipboard_get = lambda: rare
        ui.poll()
        ui.mod.current(next(i for i, rs in enumerate(ui.options.values())
                            if rs[0]["group_id"] == "IncreaseSocketedGemLevel"))
        ui.tiers()
        ui.add()
        ui.job.result(timeout=30)
        ui.poll()
        assert "Chaos Orb" in ui.hint["text"] and "Orb of Annulment" in ui.hint["text"]
        ui.price_button.invoke()
        window = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
        pane = window.winfo_children()[0]
        tabs = next(w for w in pane.winfo_children() if w.winfo_class() == "TNotebook")
        core = tabs.winfo_children()[0]
        fields = [w for w in core.winfo_children() if w.winfo_class() == "TEntry"]
        for field, value in zip(fields, ["0", "0,02", "0.05", "0.2", "1", "2", "0.15"], strict=True):
            field.insert(0, value)
        pane.winfo_children()[-1].winfo_children()[-1].invoke()
        ui.job.result(timeout=30)
        ui.poll()
        assert "Nowa baza" in ui.next["text"], ui.next["text"]
        assert ui.displayed["decision"]["economy"]["best"]["kind"] == "restart"
        assert ui.price_path.is_file()
        if live:
            ui.market_choice.current(0)
            ui.switch_market()
            ui.poll()
            assert ui.market.job
            ui.market.job[1].result(timeout=95)
            ui.poll()
            assert ui.market.snapshot and ui.book["rates"]["annul"]
            assert ui.job
            ui.job.result(timeout=30)
            ui.poll()
            ui.price_button.invoke()
            window = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
            pane = window.winfo_children()[0]
            tabs = next(w for w in pane.winfo_children() if w.winfo_class() == "TNotebook")
            fields = [w for w in tabs.winfo_children()[0].winfo_children() if w.winfo_class() == "TEntry"]
            assert fields[0].get() == "" and fields[1].get() == ui.book["rates"]["transmute"]
            auto = ui.displayed["decision"]["economy"]
            assert auto["source"]["base_quote"]["source"] == "POE2WAY"
            assert auto["source"]["base_quote"]["band"] == "<75"
            assert float(auto["prices"]["base"]) > 0
            fields[0].insert(0, "1")
            pane.winfo_children()[-1].winfo_children()[-1].invoke()
            ui.job.result(timeout=30)
            ui.poll()
            economy = ui.displayed["decision"]["economy"]
            assert economy["source"]["league"] == ui.market.snapshot["league"]
            assert economy["prices"]["chaos"] == ui.book["rates"]["chaos"]
    ui.close()


def main():
    folder = Path(__file__).resolve().parent
    catalog = folder / "poe2.sqlite3"
    root = tk.Tk()
    root.withdraw()
    live = sys.argv[1:] == ["--scout-test"]
    testing = live or sys.argv[1:] == ["--self-test"]
    try:
        if not catalog.is_file():
            raise FileNotFoundError("Bow catalog not found.")
        with open_catalog(catalog) as db:
            if testing:
                with tempfile.TemporaryDirectory() as tmp:
                    check(root, db, catalog, Path(tmp) / "goals.json", live)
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
        elif getattr(sys, "frozen", False):
            import traceback
            Path(sys.executable).with_suffix(".test-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        else:
            raise
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
