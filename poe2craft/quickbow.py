"""Single-window clipboard advisor. Only selected goals are persisted."""
import json
import sqlite3
import tkinter as tk
from tkinter import ttk
from concurrent.futures import ThreadPoolExecutor

from .advisor import advise
from .analysis import analyze_item
from .catalog import normal_pool, snapshot_info
from .database import open_catalog
from .guaranteed import replacement_rows
from .adaptive import _chance
from .omens import label

BG, CARD, GOLD, MINT, TEXT, MUTED = "#10161e", "#1c2835", "#f4ca83", "#70dfc2", "#edf3fb", "#a9bbce"


def clipboard_bow(value):
    text = value.strip().lstrip("\ufeff").replace("\r\n", "\n")
    return text if text.partition("\n")[0] in ("Item Class: Bows", "Item Class: Bow") else ""


def describe(item):
    weapon = item["weapon"]
    stats = []
    for key, suffix in (("physical_dps", " pDPS"), ("critical_hit_percent", "% crit"),
                        ("attacks_per_second", " ataku/s")):
        if weapon.get(key) is not None:
            stats.append(f"{weapon[key]:g}{suffix}")
    lines = ["  ·  ".join(stats)] if stats else []
    lines.extend(f"{m['kind']}  ·  {m['text']}" for m in item["additional_effects"])
    for entry in item["explicit"]:
        match = entry["matches"]
        tag = f"T{match[0]['tier']}" if len(match) == 1 else "?"
        lines.append(f"{tag}  ·  {entry['input']['text']}")
    return "\n".join(lines) or "Brak opisanych modyfikatorów"


def calculate(path, snapshot, text, goals):
    with open_catalog(path) as db:
        return advise(db, snapshot, text, goals, adaptive=True)


def recommendation(report):
    if report["status"] == "complete":
        return "Cel osiągnięty", "Wszystkie wybrane mody są na łuku."
    minimum = report.get("minimum_ilvl")
    if minimum is None:
        return "Sprzeczne cele", "Te mody nie mogą wystąpić razem."
    if minimum > report["item"]["item_level"]:
        return f"Wymagany iLvl {minimum}", "Wybierz słabszy tier lub inny łuk."
    plan = report.get("adaptive", {})
    if not plan.get("first") or "unavailable" in plan:
        return "Brak dostępnej ścieżki", "Sprawdź zajęte miejsca i wybrane cele."
    return label(plan["first"]), "Szansa na cały cel  ≈ " + _chance(plan["probability"], 3)


class QuickBow:
    def __init__(self, root, db, catalog, settings):
        self.root, self.db, self.catalog, self.settings = root, db, catalog, settings
        self.snapshot = snapshot_info(db, None)["id"]
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.job = None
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
        root.title("PoE2  ·  Łuki")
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

        def line(parent, text="", color=TEXT, size=9, bold=False):
            w = tk.Label(parent, text=text, bg=parent["bg"], fg=color, anchor="w", justify="left",
                         font=("Segoe UI", size, "bold" if bold else "normal"), wraplength="270p")
            w.pack(fill="x")
            return w

        def row():
            w = tk.Frame(body, bg=BG)
            w.pack(fill="x", pady=4)
            return w

        def button(parent, title, action):
            w = tk.Button(parent, text=title, command=action, bg=CARD, fg=GOLD, bd=0, padx=9, pady=4,
                          cursor="hand2", font=("Segoe UI", 9, "bold"), activebackground=GOLD,
                          activeforeground=BG)
            w.pack(side="right", padx=(4, 0))
            return w

        def box(parent, count):
            frame = tk.Frame(parent, bg=CARD)
            frame.pack(fill="both", expand=True, pady=3)
            scroll = ttk.Scrollbar(frame)
            widget = tk.Listbox(frame, height=count, width=48, font=("Segoe UI", 9),
                                bg=CARD, fg=TEXT, bd=0, highlightthickness=0, exportselection=False,
                                selectbackground="#315061", selectforeground=TEXT, yscrollcommand=scroll.set)
            scroll.config(command=widget.yview)
            scroll.pack(side="right", fill="y")
            widget.pack(fill="both", expand=True)
            widget.bind("<Shift-MouseWheel>", lambda e: widget.xview_scroll(-e.delta // 120, "units"))
            return widget

        bar = row()
        self.toggle = button(bar, "●  Ctrl+C", self.pause)
        self.active = True
        line(bar, "POE 2    /    ŁUKI", GOLD, 10, True)
        self.title = line(body, "Skopiuj łuk w grze", TEXT, 14, True)
        self.meta = line(body, "Najedź na łuk i naciśnij Ctrl+C.", MUTED)
        self.details = box(body, 4)
        card = tk.Frame(body, bg=CARD, padx=10, pady=7)
        card.pack(fill="x", pady=6)
        line(card, "NASTĘPNY RUCH", MUTED, 8, True)
        self.next = line(card, "Wybierz cel", MINT, 11, True)
        self.hint = line(card, "Podgląd bez zapisu historii", TEXT)
        bar = row()
        button(bar, "Usuń", self.remove)
        self.count = line(bar, "CELE", GOLD, 10, True)
        self.targets = box(body, 3)
        self.targets.bind("<Delete>", lambda e: self.remove())
        self.targets.bind("<<ListboxSelect>>", self.edit)
        bar = row()
        self.mod = ttk.Combobox(bar, state="readonly", width=45, height=13)
        self.mod.pack(fill="x")
        self.mod.bind("<<ComboboxSelected>>", self.tiers)
        self.mod.bind("<Return>", lambda e: self.add())
        bar = row()
        button(bar, "+  Dodaj / zmień", self.add)
        self.tier = ttk.Combobox(bar, state="readonly", width=20, height=10)
        self.tier.pack(side="left")
        self.note = line(body, "P = prefiks   ·   S = sufiks   ·   Ctrl+C odświeża łuk", MUTED, 8)
        self.render()
        root.update_idletasks()
        root.geometry(f"+{max(0, root.winfo_screenwidth()-root.winfo_reqwidth()-40)}+60")
        self.poll()

    def pause(self):
        self.active = not self.active
        self.toggle.config(text="●  Ctrl+C" if self.active else "▷  Wznów", fg=MINT if self.active else GOLD)
        self.seen = ""

    def poll(self):
        self.root.after(400, self.poll)
        if self.active:
            try:
                text = clipboard_bow(self.root.clipboard_get())
            except tk.TclError:
                text = ""
            if text and text != self.seen:
                self.seen = text
                self.load(text)
        if self.job and self.job.done():
            job, self.job = self.job, None
            try:
                report = job.result()
                self.render(report["goals"])
                self.result(*recommendation(report))
            except (ValueError, sqlite3.Error) as exc:
                self.result("Nie można ocenić planu", str(exc)[:120])

    def load(self, text):
        self.text = text
        self.details.delete(0, "end")
        try:
            self.item = analyze_item(self.db, self.snapshot, text)
        except (ValueError, sqlite3.Error) as exc:
            self.item = None
            self.title.config(text="Nie rozpoznano łuku")
            self.meta.config(text=str(exc)[:100])
            self.recalculate()
            return
        item = self.item
        self.title.config(text=item["base"])
        self.note.config(text="P = prefiks   ·   S = sufiks   ·   Ctrl+C odświeża łuk")
        self.meta.config(text=f"{item['rarity'].title()}    /    iLvl {item['item_level']}    /    "
                         f"Prefiksy {item['matched_counts']['prefix']}   ·   Sufiksy {item['matched_counts']['suffix']}")
        for line in describe(item).splitlines():
            self.details.insert("end", "  " + line)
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
        self.tier.config(values=["Dowolny tier"] + [f"T{n} lub lepszy · iLvl {levels[n]}" for n in self.numbers[1:]])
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
            return self.result("Najpierw skopiuj łuk", "Ctrl+C nad przedmiotem w grze")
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
                return self.note.config(text="Maksymalnie 8 celów.")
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
            self.note.config(text="Nie udało się zapisać celów na dysku.")
        self.recalculate()

    def render(self, checked=()):
        self.targets.delete(0, "end")
        self.count.config(text=f"CELE    {sum(g['met'] for g in checked)} / {len(self.goals)}" if checked
                          else f"CELE    {len(self.goals)}")
        for i, goal in enumerate(self.goals):
            key = goal["mod"]
            name = self.options[key][0]["name"] if key in self.options else self.names.get(key, key)
            tier = f"T{goal['tier']}" if "tier" in goal else "Każdy"
            met = checked and checked[i]["met"]
            self.targets.insert("end", f"  {'✓' if met else '○'}   {tier}   {name}")
            if met:
                self.targets.itemconfig(i, fg=MINT)

    def result(self, title, hint):
        self.next.config(text=title)
        self.hint.config(text=hint)

    def recalculate(self):
        if self.job:
            self.job.cancel()
            self.job = None
        self.render()
        if not self.item:
            self.result("Czekam na łuk", "Skopiuj angielski opis przedmiotu.")
        elif not self.goals:
            self.result("Wybierz cel", "Wskaż mod i tier poniżej, następnie kliknij Dodaj.")
        else:
            self.result("Obliczam…", "Szacunek na podstawie lokalnego katalogu")
            self.job = self.worker.submit(calculate, self.catalog, self.snapshot, self.text, list(self.goals))

    def close(self):
        self.worker.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()
