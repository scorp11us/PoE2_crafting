"""Single-window clipboard advisor. Only selected goals are persisted."""
import json
from functools import lru_cache
from tkinter import font as tkfont
from datetime import datetime
import sqlite3
import tkinter as tk
from tkinter import ttk
from concurrent.futures import ThreadPoolExecutor

from .advisor import advise
from .currency import catalog as materials
from .overlay import grade_hint
from .economy import base_key, compare
from .market import Market, MODES
from .prices_ui import base_quote, editor, price_set, read_prices
from .craftlog import CraftLog, clipboard_sequence, decision
from .analysis import analyze_item
from .catalog import normal_pool, snapshot_info
from .database import open_catalog
from .guaranteed import REPLACEMENTS, replacement_rows
from .adaptive import _chance
from .omens import label, ADVISOR_OMENS, OPENING_OMENS

BG, CARD, GOLD, MINT, TEXT, MUTED = "#10161e", "#1c2835", "#f4ca83", "#70dfc2", "#edf3fb", "#a9bbce"


def clipboard_bow(value):
    text = value.strip().lstrip("\ufeff").replace("\r\n", "\n")
    return text if text.partition("\n")[0] in ("Item Class: Bows", "Item Class: Bow") else ""


def describe(item, english=False):
    weapon = item["weapon"]
    stats = []
    for key, suffix in (("physical_dps", " pDPS"), ("critical_hit_percent", "% crit"),
                        ("attacks_per_second", " APS" if english else " ataku/s")):
        if weapon.get(key) is not None:
            stats.append(f"{weapon[key]:g}{suffix}")
    lines = ["  ·  ".join(stats)] if stats else []
    lines.extend(f"{m['kind']}  ·  {m['text']}" for m in item["additional_effects"])
    for entry in item["explicit"]:
        match = entry["matches"]
        tag = f"T{match[0]['tier']}" if len(match) == 1 else "?"
        lines.append(f"{tag}  ·  {entry['input']['text']}")
    return "\n".join(lines) or ("No modifiers listed" if english else "Brak opisanych modyfikatorów")


def calculate(path, snapshot, text, goals, prices=None, source=None, omen=None):
    with open_catalog(path) as db:
        report = advise(db, snapshot, text, goals, adaptive=True, overlay_options=True, grade="compare",
                        omens=[omen] if omen else [])
        if prices and not omen:
            report["economy"] = compare(db, snapshot, text, goals, report, prices)
            if report["economy"]:
                report["economy"]["source"] = source or {"mode": "manual"}
        return report


def recommendation(report, english=False):
    def tr(en, pl):
        return en if english else pl

    if report["status"] == "complete":
        return tr("Goal reached", "Cel osiągnięty"), tr("All selected modifiers are present.", "Wszystkie wybrane mody są na łuku.")
    minimum = report.get("minimum_ilvl")
    if minimum is None:
        return tr("Conflicting goals", "Sprzeczne cele"), tr("These modifiers cannot roll together.", "Te mody nie mogą wystąpić razem.")
    if minimum > report["item"]["item_level"]:
        return tr(f"Requires iLvl {minimum}", f"Wymagany iLvl {minimum}"), tr("Choose a lower tier or another bow.", "Wybierz słabszy tier lub inny łuk.")
    economy = report.get("economy")
    if economy and not economy.get("unavailable"):
        names = {"restart": tr("New base", "Nowa baza"), "repair": tr("Repair", "Naprawa"),
                 "continue": tr("Continue", "Kontynuuj")}
        best = economy["best"]
        action = best["first"]
        if action == "restart":
            action = economy["restart_plan"][0]
        title = names[best["kind"]] + "  ·  " + label(action)
        costs = "   /   ".join(f"{names[o['kind']]} {o['cost']:.2f}" for o in economy["choices"])
        lines = [tr("Expected Ex to finish", "Średni koszt do celu w Ex"), costs]
        if economy["savings"] < 0.005:
            lines.append(tr("Near tie", "Zbliżony koszt"))
        else:
            lines.append(tr("Expected saving", "Szacowana oszczędność") + f" ≈ {economy['savings']:.2f} Ex")
        if best["kind"] == "repair":
            lines.append(tr("Up to 2 moves, then restart", "Do 2 ruchów, potem nowa baza")
                         + "  ·  " + _chance(best["chance"], 2))
            if best["risk"]:
                lines.append(tr("First roll risk to a goal", "Ryzyko utraty celu w 1. ruchu")
                             + " ≈ " + _chance(best["risk"], 2))
            else:
                lines.append(tr("Removes a modifier. Copy after each roll.", "Usuwa mod. Kopiuj po każdym ruchu."))
        elif best["kind"] == "restart":
            lines.append(tr("Same type and iLvl. Keep the old bow.", "Ten sam typ i iLvl. Zachowaj stary łuk."))
            lines.append(" → ".join(label(code) for code in economy["restart_plan"]))
        else:
            lines.append(tr("Current attempt", "Obecna próba") + " ≈ " + _chance(best["chance"], 2))
        if report.get("grade_comparison"):
            lines.append(tr("Chance plan", "Plan szans") + " · " + label(report["grade_comparison"]["action"]))
            lines.append(grade_hint(report, english))
        if best["kind"] == "repair" and best["risk"]:
            title = tr("Risk of losing a goal", "Ryzyko utraty celu") + " · " + title
        return title, "\n".join(lines)
    plan = report.get("adaptive", {})
    missing = [i for i, g in enumerate(report["goals"]) if not g["met"] and g["priority"] == "required"]
    if not plan.get("first") or "unavailable" in plan:
        item = report["item"]
        if item["rarity"] == "rare":
            lines = []
            options = report.get("recovery", [])
            useful = [o for o in options if o["complete"] or o["open"]]
            safe = [o for o in useful if not o["risk"]]
            for option in sorted(safe or useful or options,
                                 key=lambda o: (o["risk"], -o["complete"], -o["open"])):
                parts = []
                for key, en, pl in (("complete", "goal", "cel"), ("open", "opens route", "otwiera drogę"),
                                    ("risk", "goal loss", "utrata celu")):
                    if option[key]:
                        parts.append(f"{tr(en, pl)} ≈ {_chance(option[key], 3)}")
                lines.append(label(option["action"]) + "  ·  " + ", ".join(parts))
            if lines:
                lines.append(tr("Each removes a mod. Recheck after one use.",
                                "Każda opcja usuwa mod. Skopiuj łuk po użyciu."))
            title = tr("Repair options", "Opcje naprawy")
            for side, en, pl in (("suffix", "Suffixes full", "Brak wolnych sufiksów"),
                                 ("prefix", "Prefixes full", "Brak wolnych prefiksów")):
                if not item["open_slots"][side] and any(report["goals"][i]["sides"] == [side] for i in missing):
                    title = tr(en, pl)
                    if not lines:
                        return title, tr("Exalted Orb cannot add the missing modifier.",
                                         "Exalted Orb nie doda brakującego moda.")
                    break
            if lines:
                if useful and not safe:
                    title = tr("Goal at risk · consider a fresh bow", "Cel zagrożony · rozważ nową bazę")
                elif not useful:
                    title = tr("No one-step repair · consider a fresh bow", "Brak naprawy w 1 ruchu · rozważ nową bazę")
                return title, "\n".join(lines)
        return tr("No available route", "Brak dostępnej ścieżki"), tr("Check occupied slots and selected goals.", "Sprawdź zajęte miejsca i wybrane cele.")
    hint = tr("Chance for full plan", "Szansa całego planu") + " ≈ " + _chance(plan["probability"], 3)
    if report.get("grade_comparison"):
        hint += "\n" + grade_hint(report, english)
    elif len(missing) == 1:
        for route in report["strategies"]:
            if route["plan"][0] == plan["first"]:
                chance = route["next_goal_odds"][missing[0]]
                hint = tr("Next roll", "Następny rzut") + " ≈ " + _chance(chance, 3) + "   ·   " + hint
                break
    if plan["first"].partition("+")[0] in REPLACEMENTS:
        hint = tr("Replaces a modifier.", "Zastępuje jeden mod.") + "\n" + hint
    if plan.get("removal_risk"):
        risk = _chance(plan["removal_risk"], 2)
        hint = tr("Goal loss risk", "Ryzyko utraty celu") + f" {risk}\n" + hint
    return label(plan["first"]), hint


class QuickBow:
    def __init__(self, root, db, catalog, settings, *, history_dir, sequence=clipboard_sequence, online=True):
        self.root, self.db, self.catalog, self.settings = root, db, catalog, settings
        self.preference = settings.with_name("language.txt")
        self.price_path = settings.with_name("prices.json")
        self.manual = read_prices(self.price_path)
        self.market = Market(settings.with_name("scout.json"), enabled=online)
        self.book = self.market.book(self.manual)
        try:
            self.english = self.preference.read_text(encoding="utf-8").strip() != "Polski"
        except OSError:
            self.english = True
        info = snapshot_info(db)
        self.snapshot = info["id"]
        self.history = CraftLog(history_dir / "craft-history.jsonl", info)
        self.sequence = sequence
        self.last_sequence = None
        self.initial = self.sequence()
        self.displayed = None
        self.log_error = False
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.job = None

        @lru_cache(maxsize=8)
        def cached(text, payload):
            goals, prices, source, omen = json.loads(payload)
            return calculate(catalog, self.snapshot, text, goals, prices, source, omen)

        self.cached = cached
        self.omen = tk.StringVar(root)
        self.text = self.seen = ""
        self.item = None
        self.options = {}
        self.names = {}
        self.goals = []
        try:
            saved = json.loads(settings.read_text(encoding="utf-8"))
            if isinstance(saved, list) and len(saved) <= 8 and all(
                    isinstance(g, dict) and isinstance(g.get("mod"), str)
                    and type(g.get("tier", 1)) is int for g in saved):
                self.goals = saved
                base = db.execute("SELECT base_id FROM bases WHERE class_id='Bows' AND snapshot_id=? LIMIT 1",
                                  (self.snapshot,)).fetchone()
                if base:
                    self.names = {r["mod_id"]: r["name"] for r in normal_pool(db, self.snapshot, base[0], 100)}
        except (OSError, ValueError):
            pass

        root.attributes("-topmost", True)
        root.configure(bg=BG)
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.option_add("*TCombobox*Listbox.font", ("Segoe UI", 9))
        root.option_add("*TCombobox*Listbox.background", CARD)
        root.option_add("*TCombobox*Listbox.foreground", TEXT)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TCombobox", arrowcolor=GOLD, padding=4, background=CARD, bordercolor=CARD)
        style.map("TCombobox", fieldbackground=[("readonly", CARD)], foreground=[("readonly", TEXT)],
                  selectbackground=[("readonly", CARD)], selectforeground=[("readonly", TEXT)])
        body = tk.Frame(root, bg=BG, padx=14, pady=10)
        body.pack(fill="both", expand=True)

        def line(parent, text="", color=TEXT, size=10, bold=False):
            w = tk.Label(parent, text=text, bg=parent["bg"], fg=color, anchor="w", justify="left",
                         font=("Segoe UI", size, "bold" if bold else "normal"), wraplength="305p")
            w.pack(fill="x")
            return w

        def row():
            w = tk.Frame(body, bg=BG)
            w.pack(fill="x", pady=4)
            return w

        def button(parent, title, action):
            w = tk.Button(parent, text=title, command=action, bg=CARD, fg=GOLD, bd=0, padx=9, pady=4,
                          cursor="hand2", font=("Segoe UI", 10, "bold"), activebackground=GOLD,
                          activeforeground=BG)
            w.pack(side="right", padx=(4, 0))
            return w

        def box(parent, count):
            frame = tk.Frame(parent, bg=CARD)
            frame.pack(fill="both", expand=True, pady=3)
            scroll = ttk.Scrollbar(frame)
            widget = tk.Listbox(frame, height=count, width=49, font=("Segoe UI", 10),
                                bg=CARD, fg=TEXT, bd=0, highlightthickness=0, exportselection=False,
                                selectbackground="#315061", selectforeground=TEXT, yscrollcommand=scroll.set)
            scroll.config(command=widget.yview)
            scroll.pack(side="right", fill="y")
            widget.pack(fill="both", expand=True)
            widget.bind("<Shift-MouseWheel>", lambda e: widget.xview_scroll(-e.delta // 120, "units"))
            return widget

        bar = row()
        self.language = ttk.Combobox(bar, state="readonly", width=9, values=("English", "Polski"))
        self.language.current(0 if self.english else 1)
        self.language.pack(side="right", padx=(8, 0))
        self.language.bind("<<ComboboxSelected>>", self.change_language)
        self.toggle = button(bar, "●  Ctrl+C", self.pause)
        self.active = True
        self.tools = button(bar, "☰", self.preferences)
        self.brand = line(bar, "", GOLD, 10, True)
        self.title = line(body, "", TEXT, 15, True)
        self.meta = line(body, "", MUTED)
        self.details = tk.Text(body, height=5, width=45, wrap="word", bg=CARD, fg=TEXT,
                               bd=0, highlightthickness=0, padx=9, pady=5, spacing1=2,
                               font=("Segoe UI", 10), state="disabled", takefocus=False)
        self.details.tag_configure("stats", foreground=GOLD, font=("Segoe UI", 10, "bold"))
        self.details.pack(fill="x", pady=(6, 0))
        card = tk.Frame(body, bg="#16302f", padx=10, pady=7, highlightthickness=1,
                        highlightbackground="#29524e")
        card.pack(fill="x", pady=6)
        self.step = line(card, "", MUTED, 9, True)
        self.next = line(card, "", MINT, 12, True)
        self.hint = line(card, "", TEXT)
        bar = row()
        self.delete_button = button(bar, "", self.remove)
        self.price_button = button(bar, "", lambda: editor(self))
        self.count = line(bar, "", GOLD, 10, True)
        self.targets = box(body, 3)
        self.targets.bind("<Delete>", lambda e: self.remove())
        self.targets.bind("<<ListboxSelect>>", self.edit)
        bar = row()
        self.mod = ttk.Combobox(bar, state="readonly", width=45, height=13)
        self.mod.pack(fill="x")
        self.mod.bind("<<ComboboxSelected>>", self.tiers)
        self.mod.bind("<Return>", lambda e: self.add())
        bar = row()
        self.add_button = button(bar, "", self.add)
        self.tier = ttk.Combobox(bar, state="readonly", width=24, height=10)
        self.tier.pack(side="left")
        self.note = line(body, "", MUTED, 9)
        market_row = row()
        self.market_choice = ttk.Combobox(market_row, state="readonly", width=11)
        self.market_choice.pack(side="right", padx=(5, 0))
        self.market_choice.bind("<<ComboboxSelected>>", self.switch_market)
        self.market_note = line(market_row, "", MUTED, 9)
        self.base_note = line(body, "", GOLD, 9)
        self.log_state = line(body, "", MINT, 9)
        self.compact = False
        self.scale = 100
        self.opacity = 100
        self.panel = body
        self.keep = {self.brand.master, self.title, self.meta, card}
        self.layout = [(w, w.pack_info()) for w in body.pack_slaves()]
        self.refresh_language()
        root.update_idletasks()
        root.geometry(f"+{max(0, root.winfo_screenwidth()-root.winfo_reqwidth()-40)}+60")
        self.poll()

    def preferences(self):
        if hasattr(self, "tool_menu"):
            self.tool_menu.destroy()
        menu = self.tool_menu = tk.Menu(self.root, tearoff=False)
        menu.add_command(label=self.tr("Full view" if self.compact else "Compact view",
                                       "Pełny widok" if self.compact else "Widok kompaktowy"),
                         command=self.toggle_view)
        menu.add_command(label=self.tr("Minimize", "Minimalizuj"), command=self.root.iconify)
        for key, title, values in (("opacity", self.tr("Opacity", "Krycie"), (65, 80, 90, 100)),
                                   ("scale", self.tr("Text size", "Rozmiar tekstu"), (85, 100, 115, 130))):
            sub = tk.Menu(menu, tearoff=False)
            menu.add_cascade(label=title, menu=sub)
            for value in values:
                sub.add_command(label=("✓ " if getattr(self, key) == value else "") + str(value) + "%",
                                command=lambda k=key, v=value: self.adjust(k, v))
        submenu = tk.Menu(menu, tearoff=False)
        menu.add_cascade(label=self.tr("Available omen", "Dostępny omen"), menu=submenu)
        for code in [""] + sorted(ADVISOR_OMENS | OPENING_OMENS):
            name = code.replace("_", " ").title() if code else self.tr("None", "Brak")
            submenu.add_radiobutton(label=name, variable=self.omen, value=code, command=self.recalculate)
        menu.add_command(label=self.tr("Record expense / results", "Zapisz zużycie / wyniki"), command=self.expenses)
        menu.tk_popup(self.tools.winfo_rootx(), self.tools.winfo_rooty() + self.tools.winfo_height())

    def toggle_view(self):
        self.compact = not self.compact
        for widget, options in self.layout:
            widget.pack_forget()
            if not self.compact or widget in self.keep:
                widget.pack(**options)
        self.root.geometry("")

    def adjust(self, key, value):
        if key == "opacity":
            self.root.attributes("-alpha", value / 100)
            self.opacity = value
            return
        def resize(parent):
            for widget in parent.winfo_children():
                if isinstance(widget, (tk.Label, tk.Button, tk.Listbox, tk.Text)):
                    if not hasattr(widget, "original_font"):
                        widget.original_font = tkfont.Font(font=widget["font"]).actual()
                    f = widget.original_font
                    widget.configure(font=(f["family"], round(f["size"] * value / 100), f["weight"]))
                resize(widget)
        resize(self.panel)
        self.scale = value
        self.root.geometry("")

    def expenses(self):
        window = tk.Toplevel(self.root)
        window.transient(self.root)
        window.title(self.tr("This run", "Bieżąca sesja"))
        current = self.history.current
        selection = ttk.Combobox(window, width=46, state="readonly",
                                 values=[m["name"] for m in materials(self.db)])
        selection.pack(pady=5, padx=8)
        quantity = ttk.Spinbox(window, from_=1, to=9999, width=8)
        quantity.set(1)
        quantity.pack()
        info = ttk.Label(window, justify="left")
        info.pack(padx=10, pady=6)
        def refresh():
            totals = [f"{n} × {name}" for name, n in sorted(self.history.spent.items())]
            totals.append(self.tr("Confirmed hits / attempts", "Potwierdzone trafienia / próby")
                          + f"  {self.history.hits} / {self.history.attempts}")
            totals.append(self.tr("Expected hits", "Oczekiwane trafienia") + f"  {self.history.expected:.3f}")
            info.config(text="\n".join(totals))
        def record(outcome=None):
            if current != self.history.current or not current or not self.active:
                info.config(text=self.tr("Copy a bow and reopen", "Skopiuj łuk i otwórz ponownie"))
                return
            try:
                if outcome is None:
                    self.history.expense(selection.get(), int(quantity.get()))
                else:
                    self.history.confirm(outcome)
            except (OSError, ValueError) as exc:
                info.config(text=str(exc))
                return
            window.destroy()
        refresh()
        ttk.Button(window, text=self.tr("Record expense", "Zapisz wydatek"), command=record).pack(pady=5)
        if self.history.pending:
            action, chance = self.history.pending
            ttk.Label(window, text=self.tr("Confirm previous roll", "Potwierdź poprzedni rzut") +
                      f" · {label(action)} ({chance:.3%})").pack(padx=10)
            ttk.Label(window, text=self.tr("Includes expense. Did a missing goal roll?",
                                            "Wlicza koszt. Czy wypadł brakujący cel?")).pack()
            for hit in (True, False):
                ttk.Button(window, text=self.tr("Hit" if hit else "Miss", "Trafienie" if hit else "Pudło"),
                           command=lambda h=hit: record(h)).pack(pady=3)

    def tr(self, en, pl):
        return en if self.english else pl

    def change_language(self, event=None):
        self.english = self.language.get() == "English"
        self.refresh_language()
        try:
            self.preference.parent.mkdir(parents=True, exist_ok=True)
            self.preference.write_text(self.language.get(), encoding="utf-8")
        except OSError:
            self.note.config(text=self.tr("Language not saved.", "Nie zapisano języka."))

    def log_status(self):
        if self.log_error:
            text = self.tr("History write failed. Check disk access.", "Błąd zapisu historii. Sprawdź dostęp do dysku.")
        elif self.active:
            text = self.tr("●  Local history  ·  Copies this run", "●  Historia lokalna  ·  Kopie od uruchomienia")
            text += f"  {self.history.count}"
        else:
            text = self.tr("History paused", "Historia wstrzymana")
        self.log_state.config(text=text, fg="#ffac94" if self.log_error else MINT)

    def switch_market(self, event=None):
        try:
            self.market.select(MODES[self.market_choice.current()])
        except OSError:
            self.note.config(text=self.tr("Cannot save league.", "Nie zapisano ligi."))
        self.update_market()

    def update_market(self):
        self.book = self.market.book(self.manual)
        self.market_status()
        self.recalculate()

    def market_status(self):
        market, tr = self.market, self.tr
        snap = market.snapshot
        if market.mode == "Manual":
            message = tr("Manual prices", "Ceny ręczne")
        elif snap:
            stamp = datetime.fromtimestamp(snap["fetched"]).strftime("%d.%m %H:%M")
            message = f"Scout · {snap['league']} · {stamp}"
            if market.failed:
                message += tr(" · cached", " · zapisane")
            elif market.job:
                message += " …"
            elif not snap.get("essences"):
                message += tr(" · no essences", " · bez esencji")
        elif market.failed:
            message = tr("Scout unavailable · retry in 30 min", "Scout niedostępny · ponowienie za 30 min")
        else:
            message = tr("PoE2 Scout · loading prices…", "PoE2 Scout · pobieranie cen…")
        self.market_note.config(text=message, fg=GOLD if market.failed else MUTED)

    def refresh_language(self):
        self.market_choice.config(values=(*MODES[:-1], self.tr("Manual", "Ręcznie")))
        self.market_choice.current(MODES.index(self.market.mode))
        self.market_status()
        self.log_status()
        self.root.title(self.tr("PoE2  ·  Bows", "PoE2  ·  Łuki"))
        self.brand.config(text=self.tr("POE 2    /    BOWS", "POE 2    /    ŁUKI"))
        self.step.config(text=self.tr("NEXT STEP", "NASTĘPNY RUCH"))
        self.delete_button.config(text=self.tr("Remove", "Usuń"))
        self.price_button.config(text=self.tr("Prices", "Ceny"))
        self.add_button.config(text=self.tr("+  Add / update", "+  Dodaj / zmień"))
        self.toggle.config(text="●  Ctrl+C" if self.active else self.tr("▷  Resume", "▷  Wznów"))
        self.note.config(text=self.tr("P = prefix   ·   S = suffix   ·   Ctrl+C updates the bow",
                                      "P = prefiks   ·   S = sufiks   ·   Ctrl+C odświeża łuk"))
        if self.text:
            self.load(self.text)
        else:
            self.title.config(text=self.tr("Copy a bow in game", "Skopiuj łuk w grze"))
            self.meta.config(text=self.tr("Hover over a bow and press Ctrl+C.", "Najedź na łuk i naciśnij Ctrl+C."))
            self.recalculate()

    def pause(self):
        self.active = not self.active
        self.toggle.config(text="●  Ctrl+C" if self.active else self.tr("▷  Resume", "▷  Wznów"), fg=MINT if self.active else GOLD)
        self.log_status()
        if self.active:
            self.initial = self.sequence()
            self.last_sequence = None
            self.history.current = self.history.previous = None

    def read_clipboard(self):
        number = self.sequence()
        if number and number == self.last_sequence:
            return
        try:
            text = clipboard_bow(self.root.clipboard_get())
        except tk.TclError:
            return
        if number and self.sequence() != number:
            return
        initial, self.initial = self.initial == number, -1
        self.last_sequence = number
        if not text:
            self.seen = ""
            return
        if not number and self.seen == text:
            return
        self.seen = text
        before = self.displayed
        self.history.current = None
        self.load(text)
        if not initial:
            try:
                self.history.copy(self.item, text, self.goals, before)
                self.history.display(self.displayed)
                if self.history.current:
                    self.log_error = False
            except OSError:
                self.log_error = True
            self.log_status()

    def poll(self):
        self.root.after(80, self.poll)
        if self.market.tick():
            if self.market.job:
                self.market_status()
            else:
                self.update_market()
        if self.active:
            self.read_clipboard()
        if self.job and self.job.done():
            job, self.job = self.job, None
            try:
                report = job.result()
                self.render(report["goals"])
                self.result(*recommendation(report, self.english), report=report)
            except (ValueError, sqlite3.Error) as exc:
                self.result(self.tr("Unable to evaluate plan", "Nie można ocenić planu"), str(exc)[:120])

    def load(self, text):
        self.text = text
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.configure(state="disabled")
        try:
            self.item = analyze_item(self.db, self.snapshot, text)
        except (ValueError, sqlite3.Error) as exc:
            self.item = None
            self.title.config(text=self.tr("Bow not recognized", "Nie rozpoznano łuku"))
            self.meta.config(text=str(exc)[:100])
            self.recalculate()
            return
        item = self.item
        self.title.config(text=item["base"])
        counts = item["matched_counts"]
        prefix, suffix = self.tr(("Prefixes", "Suffixes"), ("Prefiksy", "Sufiksy"))
        self.meta.config(text=f"{item['rarity'].title()}    /    iLvl {item['item_level']}    /    "
                         f"{prefix} {counts['prefix']}/{counts['prefix'] + item['open_slots']['prefix']}   ·   "
                         f"{suffix} {counts['suffix']}/{counts['suffix'] + item['open_slots']['suffix']}")
        self.details.configure(state="normal")
        self.details.insert("end", describe(item, self.english))
        if item["weapon"].get("physical_dps") is not None:
            self.details.tag_add("stats", "1.0", "1.end")
        self.details.configure(state="disabled")
        selected = self.keys[self.mod.current()] if self.mod.current() >= 0 else None
        tier = self.numbers[self.tier.current()] if self.tier.current() >= 0 else None
        rows = normal_pool(self.db, self.snapshot, item["base_id"], 2**63 - 1)
        rows.extend(replacement_rows(self.db, self.snapshot, 72))
        self.options = {}
        self.names = {}
        for r in sorted(rows, key=lambda x: (x["affix"], x["name"])):
            self.options.setdefault(r["mod_id"], []).append(r)
        self.keys = list(self.options)
        self.mod.config(values=[f"{rs[0]['affix'][0].upper()}  ·  {rs[0]['name']}" for rs in self.options.values()])
        if self.options:
            self.mod.current(self.keys.index(selected) if selected in self.options else 0)
            self.tiers()
            if tier in self.numbers:
                self.tier.current(self.numbers.index(tier))
        self.recalculate()

    def tiers(self, event=None):
        rows = self.options[self.keys[self.mod.current()]]
        levels = {r["tier"]: r["min_item_level"] for r in rows}
        self.numbers = [None, *sorted(levels)]
        self.tier.config(values=[self.tr("Any tier", "Dowolny tier")] + [f"T{n} {self.tr('or better', 'lub lepszy')} · iLvl {levels[n]}" for n in self.numbers[1:]])
        self.tier.current(0)

    def edit(self, event):
        if self.targets.curselection() and self.item:
            goal = self.goals[self.targets.curselection()[0]]
            if goal["mod"] in self.options:
                self.mod.current(self.keys.index(goal["mod"]))
                self.tiers()
                if goal.get("tier") in self.numbers:
                    self.tier.current(self.numbers.index(goal.get("tier")))

    def add(self):
        if not self.item or self.mod.current() < 0:
            return self.result(self.tr("Copy a bow first", "Najpierw skopiuj łuk"), self.tr("Hover over the item and press Ctrl+C", "Ctrl+C nad przedmiotem w grze"))
        key = self.keys[self.mod.current()]
        goal = {"mod": key}
        if self.tier.current() > 0:
            goal["tier"] = self.numbers[self.tier.current()]
        for i, old in enumerate(self.goals):
            if old["mod"] == key:
                self.goals[i] = goal
                break
        else:
            if len(self.goals) >= 8:
                return self.note.config(text=self.tr("Choose up to 8 goals.", "Maksymalnie 8 celów."))
            self.goals.append(goal)
        self.save()

    def remove(self):
        if self.targets.curselection():
            self.goals.pop(self.targets.curselection()[0])
            self.save()

    def save(self):
        try:
            self.settings.parent.mkdir(parents=True, exist_ok=True)
            self.settings.write_text(json.dumps(self.goals), encoding="utf-8")
        except OSError:
            self.note.config(text=self.tr("Could not save your goals.", "Nie udało się zapisać celów na dysku."))
        self.recalculate()

    def render(self, checked=()):
        self.targets.delete(0, "end")
        heading = self.tr("GOALS", "CELE")
        self.count.config(text=f"{heading}    {sum(g['met'] for g in checked)} / {len(self.goals)}" if checked
                          else f"{heading}    {len(self.goals)}")
        for i, goal in enumerate(self.goals):
            key = goal["mod"]
            name = self.options[key][0]["name"] if key in self.options else self.names.get(key, key)
            tier = f"T{goal['tier']}" if "tier" in goal else self.tr("Any", "Każdy")
            met = checked and checked[i]["met"]
            self.targets.insert("end", f"  {'✓' if met else '○'}   {tier}   {name}")
            if met:
                self.targets.itemconfig(i, fg=MINT)

    def result(self, title, hint, report=None):
        econ = report.get("economy") if report else None
        self.step.config(text=self.tr("LOWEST EXPECTED COST", "NAJNIŻSZY ŚREDNI KOSZT")
                         if econ and not econ.get("unavailable") else self.tr("NEXT STEP", "NASTĘPNY RUCH"))
        if econ and econ.get("unavailable"):
            hint += self.tr("\nNo comparable priced routes.", "\nBrak wycenionych tras do porównania.")
        self.next.config(text=title)
        self.hint.config(text=hint)
        if self.omen.get():
            self.step.config(text=self.tr("Omen available", "Dostępny omen") + " · " +
                             self.omen.get().replace("_", " ").title())
        self.displayed = dict(title=title, hint=hint, goals=list(self.goals),
                              base=self.item["base"] if self.item else None,
                              item_level=self.item["item_level"] if self.item else None,
                              decision=decision(report) if report else None)
        if self.active:
            try:
                self.history.display(self.displayed)
            except OSError:
                self.log_error = True
                self.log_status()

    def recalculate(self):
        quote = base_quote(self.book, self.item)
        source = dict(self.book.get("source") or {"mode": "manual"})
        if quote:
            source["base_quote"] = quote
            if quote["source"] == "manual":
                message = self.tr("Manual base", "Baza ręczna") + f" · {quote['price']} Ex"
            else:
                message = f"POE2WAY · iLvl {quote['band']} · ≈ {quote['price']} Ex · n={quote['listings']}"
        elif self.item and self.market.snapshot:
            if base_key(self.item) in self.book.get("bases", {}):
                message = self.tr("Base comparison disabled", "Porównanie bazy wyłączone")
            else:
                message = self.tr("No base quote · see Prices", "Brak wyceny bazy · sprawdź Ceny")
        else:
            message = ""
        self.base_note.config(text=message)
        if self.job:
            self.job.cancel()
            self.job = None
        self.render()
        if not self.item:
            self.result(self.tr("Waiting for a bow", "Czekam na łuk"), self.tr("Copy an English item description.", "Skopiuj angielski opis przedmiotu."))
        elif not self.goals:
            self.result(self.tr("Choose a goal", "Wybierz cel"), self.tr("Select a modifier and tier, then click Add.", "Wskaż mod i tier poniżej, następnie kliknij Dodaj."))
        else:
            self.result(self.tr("Calculating…", "Obliczam…"), self.tr("Estimate based on the local catalog", "Szacunek na podstawie lokalnego katalogu"))
            prices = price_set(self.book, self.item) if not self.omen.get() else None
            payload = json.dumps([self.goals, prices, source if prices else None, self.omen.get()], sort_keys=True)
            self.job = self.worker.submit(self.cached, self.text, payload)

    def close(self):
        self.worker.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()
