"""Bilingual price editor for the portable overlay."""
import json
import tkinter as tk
from tkinter import ttk

from .base_market import lookup
from .economy import CORE, OPTIONAL, base_key, parse_prices
from .omens import label


def base_quote(book, item):
    if not item:
        return None
    key = base_key(item)
    if key in book.get("bases", {}):
        price = book["bases"][key]
        return dict(price=price, source="manual") if price is not None else None
    return lookup(book, item)


def price_set(book, item):
    quote = base_quote(book, item)
    if quote:
        return dict(book.get("rates", {}), base=quote["price"])


def read_prices(path):
    try:
        book = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(book, dict) and isinstance(book.get("bases"), dict) and isinstance(book.get("rates"), dict):
            for value in book["bases"].values():
                parse_prices(dict(book["rates"], base=value))
            return book
    except (OSError, ValueError):
        pass
    return {}


def editor(app):
    tr = app.tr
    item = app.item
    if not item:
        app.note.config(text=tr("Copy a bow before setting prices.", "Skopiuj łuk przed ustawieniem cen."))
        return
    key = base_key(item)
    auto = app.market.mode != "Manual"
    snapshot = app.market.snapshot
    market_price = lookup(app.book, item) if auto else None
    if auto and not snapshot:
        app.market_status()
        app.note.config(text=tr("Wait for Scout or choose Manual.", "Poczekaj na Scout lub wybierz Ręcznie."))
        return
    window = tk.Toplevel(app.root)
    window.title(tr("Prices • Ex per unit", "Ceny • Ex za sztukę"))
    window.transient(app.root)
    window.attributes("-topmost", True)
    window.resizable(False, False)
    pane = ttk.Frame(window, padding=12)
    pane.pack()
    ttk.Label(pane, text=f"{item['base']}   /   iLvl {item['item_level']}    ·    Exalted Orb = 1 Ex",
              font=("Segoe UI", 11, "bold")).pack(anchor="w")
    ttk.Label(pane, text=tr("Normal base price applies to this bow type and iLvl only.\nCurrency prices apply to all bows.",
                            "Cena bazy Normal dotyczy tego typu łuku i iLvl.\nCeny walut są wspólne dla wszystkich łuków.")).pack(anchor="w", pady=6)
    if auto:
        ttk.Label(pane, text=f"PoE2 Scout · {snapshot['league']}   /   "
                  + tr("Blank base = automatic", "Pusta baza = automat")).pack(anchor="w")
    if market_price:
        ttk.Label(pane, text=f"POE2WAY · iLvl {market_price['band']} · {market_price['price']} Ex"
                  + f" · n={market_price['listings']} · {market_price['day']}").pack(anchor="w")
    elif auto:
        ttk.Label(pane, text=tr("No reliable base quote. Enter a price to compare.",
                                "Brak wyceny bazy. Wpisz cenę, aby porównać.")).pack(anchor="w")
    tabs = ttk.Notebook(pane)
    tabs.pack(fill="x")
    rates = app.book.get("rates", {})
    fields = {}
    groups = [(tr("Core", "Podstawowe"), ("base", *CORE, "alchemy")),
              ("Perfect", OPTIONAL[1:7])]
    for name in ("Lesser", "Standard", "Greater"):
        groups.append((name, tuple(k for k in OPTIONAL[7:]
                                   if (label(k).split()[0] if label(k).split()[0] != "Essence" else "Standard") == name)))
    for title, keys in groups:
        page = ttk.Frame(tabs, padding=10)
        tabs.add(page, text=title)
        page.columnconfigure(0, weight=1)
        for i, code in enumerate(keys):
            name = tr("New Normal base", "Nowa baza Normal") if code == "base" else label(code)
            ttk.Label(page, text=name).grid(row=i, column=0, sticky="w", pady=4)
            entry = ttk.Entry(page, width=12)
            entry.grid(row=i, column=1, padx=8)
            fields[code] = entry
            entry.insert(0, (app.book.get("bases", {}).get(key) or "") if code == "base" else rates.get(code, ""))
            if auto and code != "base":
                entry.configure(state="readonly")
    fields["base"].focus_set()
    ttk.Label(pane, text=tr("Alchemy and essences are optional. Blank = excluded.\nUse 0 for a free base. Other prices must be positive.",
                            "Alchemy i esencje są opcjonalne. Puste pole pomija opcję.\nDarmowa baza = 0. Pozostałe ceny muszą być dodatnie.")).pack(anchor="w", pady=5)
    error = ttk.Label(pane, foreground="#ac3030")
    error.pack(anchor="w")

    def save(disable=False):
        if auto and app.market.snapshot is not snapshot:
            error.config(text=tr("Prices changed. Reopen Prices.", "Ceny się zmieniły. Otwórz Ceny ponownie."))
            return
        bases = dict(app.book.get("bases", {}))
        if disable:
            if auto:
                bases[key] = None
            else:
                bases.pop(key, None)
            values = rates
        elif auto and not fields["base"].get().strip():
            bases.pop(key, None)
            values = rates
        else:
            try:
                values = parse_prices({k: w.get() for k, w in fields.items()})
            except ValueError:
                error.config(text=tr("Check the prices on all tabs.", "Sprawdź ceny na wszystkich kartach."))
                return
            bases[key] = values.pop("base")
        book = dict(bases=bases, rates=values)
        try:
            if auto:
                app.market.bases[snapshot["league"]] = bases
                app.market.save()
                window.destroy()
                app.update_market()
                return
            app.price_path.parent.mkdir(exist_ok=True, parents=True)
            tmp = app.price_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(book), encoding="utf-8")
            tmp.replace(app.price_path)
        except OSError:
            error.config(text=tr("Could not save prices.", "Nie udało się zapisać cen."))
            return
        app.manual = app.book = book
        window.destroy()
        app.recalculate()

    bar = ttk.Frame(pane)
    bar.pack(fill="x")
    ttk.Button(bar, text=tr("Disable for this base", "Wyłącz dla tej bazy"), command=lambda: save(True)).pack(side="left")
    ttk.Button(bar, text=tr("Save and compare", "Zapisz i porównaj"), command=save).pack(side="right")
    window.grab_set()
