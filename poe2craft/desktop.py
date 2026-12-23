"""Optional Tk front end for the offline bow advisor."""

import json
import sqlite3
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from .bow_special import JAWBONES, REVEAL_OMENS, REVEALS, AUGMENTS, special_effects
from .advisor import advise, summary
from .bows import bow_list, SHORT
from .guaranteed import REPLACEMENTS, replacement_rows
from .essences import ESSENCES, REFERENCE
from .bow_profile import PROFILE
from .omens import ADVISOR_OMENS, OPENING_OMENS, OMENS, COMBINATIONS
from .currency import (PREVIEWS, SUPPORT, CONFIGURATION, TRACKABLE, catalog,
                       filter_catalog, preview, preview_summary, effects)
from .catalog import normal_pool, snapshot_info
from .overlay import Overlay
from .analysis import analyze_item
from .sessions import preview_observation, record_material, resume, confirm_last, history, ledger, observe, start


class Workbench:
    def __init__(self, root, db, snapshot=None):
        self.root, self.db = root, db
        self.snapshot = snapshot_info(db, snapshot)["id"]
        self.overlay = self.overlay_position = None
        self.session = None
        self.last = None
        root.title("PoE2    /    Bow workshop")
        root.geometry("1140x760")
        root.minsize(890, 650)
        root.configure(bg="#121b23")
        self.status = tk.StringVar(value="Paste an English bow or create a blank base.")
        tk.Label(root, text="BOW   /   CRAFTING ADVISOR", bg="#121b23", fg="#f0c484",
                 font=("Segoe UI", 16, "bold"), anchor="w", padx=18, pady=14).pack(fill="x")
        tk.Label(root, textvariable=self.status, fg="#8fe0cc", bg="#121b23",
                 anchor="w", padx=18, wraplength=850).pack(side="bottom", fill="x", pady=10)
        panel = ttk.Frame(root, padding=12)
        panel.pack(side="left", fill="y")
        self.output = ScrolledText(root, bg="#192731", fg="#e1ebe8", padx=18, pady=16,
                                   font=("Consolas", 11), wrap="word", relief="flat", spacing3=5)
        self.output.pack(fill="both", expand=True, padx=12)
        self.show("Choose a bow and add required goals.\n\n"
                  "Set Advisor grade to compare ordinary, Greater and Perfect orbs. "
                  "Use the currency menu for individual actions. Rates below apply to standard orbs only. Estimates rely on unverified weights.\n\n"
                  "In Adaptive plan, price Annulment or Chaos under Other rates to include repairs. "
                  "Enter Fresh to compare a replacement Normal bow.\n\n"
                  "Start saves the item and goals locally. Copy the same bow after each roll. "
                  "Clipboard monitoring is optional. Only recognized item changes are saved.")
        self.bows = bow_list(db, self.snapshot)
        names = [b["name"] if b["name"] != SHORT else f"{SHORT} (Lv {b['requirements'].get('level')})"
                 for b in self.bows]
        self.grade = tk.StringVar(value="standard")
        self.extra_rates = {}
        self.side = tk.StringVar(value="either")
        menu = tk.Menu(root)
        root.config(menu=menu)
        for label, variable, values in (
                ("Advisor grade", self.grade, ("standard", "greater", "perfect", "compare")),
                ("Preview omen", self.side, ("either", "prefix", "suffix"))):
            sub = tk.Menu(menu, tearoff=False)
            menu.add_cascade(label=label, menu=sub)
            for value in values:
                sub.add_radiobutton(label=value.title(), variable=variable, value=value)
        self.essences = {key: tk.BooleanVar() for key in ESSENCES}
        essence_menu = tk.Menu(menu, tearoff=False)
        menu.add_cascade(label="Advisor essences", menu=essence_menu)
        extended = PROFILE in snapshot_info(db, self.snapshot)["source"]
        for key, enabled in self.essences.items():
            state = "normal" if extended or key in REFERENCE else "disabled"
            essence_menu.add_checkbutton(label=ESSENCES[key].name, variable=enabled, state=state)
        if not extended:
            essence_menu.add_separator()
            essence_menu.add_command(label="More essences in bow profile 1.0", state="disabled")
        self.omens = {key: tk.BooleanVar() for key in OMENS if key in ADVISOR_OMENS | OPENING_OMENS}
        submenu = tk.Menu(menu, tearoff=False)
        menu.add_cascade(label="Advisor omens", menu=submenu)
        for key, enabled in self.omens.items():
            name = key.replace("_", " ").title()
            hint = "first action" if key in OPENING_OMENS else OMENS[key][1]
            submenu.add_checkbutton(label=f"{name} ({hint})", variable=enabled)
        self.omen_limit = tk.IntVar(value=1)
        submenu.add_separator()
        submenu.add_checkbutton(label="Allow two omens on separate rolls", variable=self.omen_limit,
                                offvalue=1, onvalue=2)
        finishing = tk.Menu(menu, tearoff=False)
        menu.add_cascade(label="Special previews", menu=finishing)
        for code, name in PREVIEWS.items():
            finishing.add_command(label=name, command=lambda c=code: self.run(lambda: self.finishing_preview(c)))
        menu.add_command(label="Base details", command=lambda: self.run(self.details))
        menu.add_command(label="Currency index", command=lambda: self.run(self.currency_index))
        menu.add_command(label="Socket effects", command=lambda: self.run(lambda: self.special("socketable")))
        menu.add_command(label="Desecration candidates", command=lambda: self.run(lambda: self.special("desecrated")))
        menu.add_command(label="Essences and alloys", command=lambda: self.run(self.effects))
        menu.add_command(label="Other rates", command=lambda: self.run(self.prices))
        menu.add_command(label="Hinekora's Lock forecast", command=lambda: self.run(self.forecast))
        menu.add_command(label="Log expense", command=lambda: self.run(self.expense))
        if not names:
            raise ValueError("No bow bases in this snapshot")

        def row(label):
            ttk.Label(panel, text=label, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(8, 3))
            frame = ttk.Frame(panel)
            frame.pack(fill="x")
            return frame

        def combo(parent, values, width):
            widget = ttk.Combobox(parent, values=values, width=width, state="readonly")
            widget.current(0)
            widget.pack(side="left", padx=2)
            return widget

        def button(parent, label, callback):
            ttk.Button(parent, text=label, command=lambda: self.run(callback)).pack(side="left", padx=2)

        bar = row("01    Starting bow     /     item level")
        self.base = combo(bar, names, 25)
        self.level = ttk.Entry(bar, width=5)
        self.level.insert(0, "82")
        self.level.pack(side="left")
        button(bar, "Create", self.blank)
        self.text = ScrolledText(panel, width=46, height=9, wrap="word", font=("Consolas", 10))
        self.text.pack(fill="x", pady=5)
        bar = row("02    Modifier     /     worst tier")
        rows = normal_pool(db, self.snapshot, self.bows[0]["base_id"], 2**63 - 1)
        rows.extend(replacement_rows(db, self.snapshot, 72))
        self.mods = {r["mod_id"]: r["name"] for r in rows}
        self.mod = combo(bar, list(self.mods.values()), 38)
        self.tier = combo(bar, ["Any"] + [str(t) for t in sorted({r["tier"] for r in rows})], 5)
        bar = ttk.Frame(panel)
        bar.pack(fill="x", pady=5)
        self.priority = combo(bar, ["required", "preferred", "optional"], 12)
        button(bar, "Add", self.add)
        button(bar, "Remove", self.remove)
        self.goals = []
        self.listbox = tk.Listbox(panel, height=5, width=46, exportselection=False)
        self.listbox.pack(fill="x")
        bar = row("03    Exalted prices     /     leave unknown rates blank")
        self.fields = {}
        for label in ("Base", "Budget", "Transmute", "Augment", "Regal", "Fresh"):
            cell = ttk.Frame(bar)
            cell.pack(side="left", padx=3)
            ttk.Label(cell, text=label).pack()
            self.fields[label] = ttk.Entry(cell, width=8)
            self.fields[label].pack()
        self.fields["Base"].insert(0, "0")
        bar = row("04    Plan and track")
        button(bar, "Preview", self.preview)
        button(bar, "Start session", self.begin)
        button(bar, "History", self.log)
        self.adaptive = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="Adaptive plan", variable=self.adaptive).pack(side="left", padx=5)
        bar = ttk.Frame(panel)
        bar.pack(fill="x", pady=6)
        self.action = combo(bar, ["Infer", "restart", "socket", *TRACKABLE, *COMBINATIONS, *REVEALS], 32)
        button(bar, "Record result", self.record)
        button(bar, "Confirm last", self.confirm)
        self.pin = tk.BooleanVar()
        ttk.Checkbutton(bar, text="On top", variable=self.pin,
                        command=lambda: root.attributes("-topmost", self.pin.get())).pack(side="left")
        self.watch = tk.BooleanVar()
        bar = ttk.Frame(panel)
        bar.pack(fill="x")
        ttk.Checkbutton(bar, text="Monitor clipboard during active session",
                        variable=self.watch).pack(side="left")
        button(bar, "Same Chaos roll", lambda: self.record(unchanged_chaos=True))
        bar = ttk.Frame(panel)
        bar.pack(fill="x", pady=5)
        self.sessions = ttk.Combobox(bar, width=9, state="readonly", postcommand=self.refresh)
        self.sessions.pack(side="left")
        self.refresh()
        button(bar, "Resume", self.restore)
        button(bar, "Nakładka", self.open_overlay)
        root.after(850, self.poll)

    def open_overlay(self):
        if not self.session:
            raise ValueError("Najpierw wybierz Resume lub Start session.")
        _, self.saved_config, report = resume(self.db, self.session)
        self.overlay = Overlay(self, report)
        self.seen = None

    def refresh_overlay(self):
        text, _, report = resume(self.db, self.session)
        self.replace(text)
        self.show(summary(report))
        self.overlay.update(report)

    def refresh(self):
        ids = [row[0] for row in self.db.execute("SELECT id FROM craft_sessions ORDER BY id DESC")]
        self.sessions.configure(values=ids)
        if ids and not self.sessions.get():
            self.sessions.current(0)

    def restore(self):
        if not self.sessions.get():
            raise ValueError("No saved session selected")
        session = int(self.sessions.get())
        text, config, report = resume(self.db, session)
        if report["item"]["snapshot_id"] != self.snapshot:
            raise ValueError("This session uses another catalog. Open desktop with --snapshot for that session.")
        self.watch.set(False)
        self.session = session
        self.last = text
        self.replace(text)
        self.grade.set(config.get("grade", "standard"))
        self.omen_limit.set(config.get("omen_limit", 1))
        self.adaptive.set(config.get("adaptive", False))
        for key, enabled in self.essences.items():
            enabled.set(key in (config.get("essences") or []))
        for key, enabled in self.omens.items():
            enabled.set(key in (config.get("omens") or []))
        self.extra_rates = {k: v for k, v in (config.get("rates") or {}).items()
                            if k not in ("transmute", "augment", "regal", "exalt")}
        self.goals = config["goals"]
        self.listbox.delete(0, "end")
        for goal in report["goals"]:
            self.listbox.insert("end", f"{goal['priority']}  {goal.get('tier', 'Any')}  {goal['label']}")
        values = {"Fresh": config.get("fresh_base_cost"), "Base": config.get("base_cost", 0), "Budget": config.get("budget"),
                  **{k.title(): v for k, v in (config.get("rates") or {}).items()}}
        for name, field in self.fields.items():
            field.delete(0, "end")
            if values.get(name) is not None:
                field.insert(0, str(values[name]))
        self.action.current(0)
        self.show(summary(report))
        self.status.set(f"Resumed session {session}. Clipboard monitoring off.")

    def run(self, callback):
        try:
            callback()
        except (ValueError, sqlite3.Error, tk.TclError) as exc:
            self.status.set(str(exc))
            if self.overlay:
                self.overlay.error(exc)

    def show(self, text):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)
        self.output.configure(state="disabled")

    def replace(self, text):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)

    def special(self, pool):
        rows = special_effects(self.db, self.snapshot, pool)
        note = ("Check socket restrictions in game. Choose socket to confirm one added rune effect."
                if pool == "socketable" else "Exported candidates only. Reveal weights are unknown.")
        self.show(note + "\n\n" + "\n\n".join(
            f"{r['name']}  /  {r['affix']}  /  mod level {r['mod_level']}\n{r['text']}" for r in rows))

    def effects(self):
        rows = effects(self.db, self.snapshot, self.text.get("1.0", "end-1c"))
        lines = ["Unverified effects only. Check eligibility and removal rules in game."]
        for row in rows:
            text = row["template"]
            for i, (low, high) in enumerate(row["ranges"]):
                text = text.replace("{" + str(i) + "}", f"({low:g}–{high:g})")
            warning = " • group present" if row["group_present"] else ""
            if "tier" in row:
                warning += f" • T{row['tier']} • modeled iLvl ≥ {row['minimum_ilvl']}"
            else:
                warning += " • raw export, may combine weapon classes"
            lines.append(f"{row['name']}  /  {row['affix']}{warning}\n{text}")
        self.show("\n\n".join(lines))

    def prices(self):
        from .costs import _amount
        popup = tk.Toplevel(self.root)
        popup.title("Rates for previews and new sessions")
        ttk.Label(popup, text="Exalted Orbs per unit. Leave unknown rates blank.").grid(
            row=0, column=0, padx=10, pady=8)
        fields = {}
        tabs = ttk.Notebook(popup)
        tabs.grid(row=1, column=0, padx=8)
        names = {key: key.replace("_", " ").title() for key in OMENS}
        reveal_rates = {k: k.replace("_", " ").title() for k in (*JAWBONES, *REVEAL_OMENS)}
        orbs = {k: v for k, v in TRACKABLE.items()
                if k not in ESSENCES and k not in REPLACEMENTS and k not in ("transmute", "augment", "regal", "exalt")}
        augments = sorted(AUGMENTS)
        pages = [(f"Sockets {i // 24 + 1}", {k: k for k in augments[i:i+24]}) for i in range(0, len(augments), 24)]
        for label, entries in (("Orbs", orbs), ("Omens", names), ("Abyss", reveal_rates), *pages,
                               ("Rare replacements", {k: v.name for k, v in REPLACEMENTS.items()}),
                               ("Essences", {k: v.name for k, v in ESSENCES.items()})):
            page = ttk.Frame(tabs, padding=8)
            tabs.add(page, text=label)
            for i, (key, name) in enumerate(entries.items()):
                row, column = i % 12, 2 * (i // 12)
                ttk.Label(page, text=name, wraplength=250).grid(row=row, column=column, sticky="w", padx=8)
                field = ttk.Entry(page, width=12)
                field.grid(row=row, column=column+1, padx=8)
                field.insert(0, str(self.extra_rates.get(key, "")))
                fields[key] = field

        def apply():
            rates = {k: f.get().strip() for k, f in fields.items() if f.get().strip()}
            if any(not _amount(value) for value in rates.values()):
                raise ValueError("Rates must be positive")
            self.extra_rates = rates
            popup.destroy()

        ttk.Button(popup, text="Apply", command=lambda: self.run(apply)).grid(
            row=2, column=0, pady=8)
        popup.grab_set()

    def currency_index(self):
        rows = list(catalog(self.db))
        popup = tk.Toplevel(self.root)
        popup.title("Currency index")
        bar = ttk.Frame(popup, padding=8)
        bar.pack(fill="x")
        search = tk.StringVar(popup)
        support = tk.StringVar(popup, "all")
        status = tk.StringVar(popup, "all")
        ttk.Label(bar, text="Name").pack(side="left")
        entry = ttk.Entry(bar, textvariable=search)
        entry.pack(side="left", fill="x", expand=True, padx=6)
        for label, variable, choices in (("Support", support, SUPPORT), ("Configuration", status, CONFIGURATION)):
            ttk.Label(bar, text=label).pack(side="left")
            ttk.Combobox(bar, textvariable=variable, values=choices, state="readonly",
                         width=11).pack(side="left", padx=6)
        count = ttk.Label(bar, width=12)
        count.pack(side="left")
        columns = {"Name": 260, "Support": 260, "Source": 100, "Configuration": 120}
        table = ttk.Treeview(popup, columns=list(columns), show="headings", height=16, selectmode="browse")
        for key, width in columns.items():
            table.heading(key, text=key)
            table.column(key, width=width)
        scroll = ttk.Scrollbar(popup, command=table.yview)
        scroll.pack(side="right", fill="y")
        table.configure(yscrollcommand=scroll.set)
        table.pack(fill="both", expand=True)

        def refresh(*_):
            table.delete(*table.get_children())
            for row in filter_catalog(rows, search.get(), support.get(), status.get()):
                table.insert("", "end", iid=row["name"], values=(
                    row["name"], row["mode"], row["source"], row["configuration_status"]))
            count.configure(text=f"{len(table.get_children())} / {len(rows)}")

        for variable in (search, support, status):
            variable.trace_add("write", refresh)

        session = self.session

        def use_selected(event):
            if self.session != session:
                popup.title("Session changed. Reopen the index to log expenses.")
            elif table.selection():
                self.expense(table.selection()[0])

        if self.session:
            table.bind("<Return>", use_selected)
            table.bind("<Double-1>", use_selected)
            popup.title("Currency index   /   Enter to open expense form")
        refresh()
        entry.focus_set()
        return popup

    def expense(self, selected=""):
        if not self.session:
            raise ValueError("Start a session first")
        session = self.session
        popup = tk.Toplevel(self.root)
        popup.title(f"Additional expense  /  session {session}")
        ttk.Label(popup, text="Only add costs not already recorded. This will not change the bow.").pack(padx=15, pady=10)
        currency = ttk.Combobox(popup, values=[e["name"] for e in catalog(self.db)], width=43, state="readonly")
        currency.set(selected)
        currency.pack()
        ttk.Label(popup, text="Quantity").pack()
        quantity = ttk.Entry(popup)
        quantity.insert(0, "1")
        quantity.pack()
        ttk.Label(popup, text="Ex per unit (blank if unknown)").pack()
        price = ttk.Entry(popup)
        price.pack()

        def save():
            record_material(self.db, session, currency.get(), int(quantity.get()), price.get() or None)
            popup.destroy()
            self.log()
            self.status.set("Saved additional expense")

        ttk.Button(popup, text="Save expense", command=lambda: self.run(save)).pack(pady=12)
        popup.grab_set()

    def details(self):
        base = self.bows[self.base.current()]
        self.show("Unverified base data\n" + json.dumps(base, indent=2))

    def finishing_preview(self, code):
        report = preview(self.db, self.snapshot, self.text.get("1.0", "end-1c"), code)
        self.show(preview_summary(report))

    def currency(self):
        if self.action.get() == "socket":
            return self.special("socketable")
        if self.action.get() == "restart":
            raise ValueError("Use Preview with a Fresh price to compare a replacement bow")
        if self.action.get() == "Infer":
            raise ValueError("Select a currency in the Record result row first")
        action = self.action.get()
        side = "either" if "+" in action else self.side.get()
        report = preview(self.db, self.snapshot, self.text.get("1.0", "end-1c"),
                         action, None if side == "either" else side)
        self.show(preview_summary(report))

    def blank(self):
        base = self.bows[self.base.current()]
        name = base["base_id"] if base["name"] == SHORT else base["name"]
        self.replace(f"Item Class: Bows\nRarity: Normal\n{name}\n--------\n"
                     f"Item Level: {int(self.level.get())}")

    def add(self):
        key = list(self.mods)[self.mod.current()]
        goal = dict(mod=key, priority=self.priority.get())
        if self.tier.get() != "Any":
            goal["tier"] = int(self.tier.get())
        self.goals.append(goal)
        self.listbox.insert("end", f"{self.priority.get()}  {self.tier.get()}  {self.mod.get()}")

    def remove(self):
        for index in reversed(self.listbox.curselection()):
            self.goals.pop(index)
            self.listbox.delete(index)

    def inputs(self):
        fields = {k: v.get().strip() for k, v in self.fields.items()}
        return self.text.get("1.0", "end-1c"), dict(
            essences=[key for key, enabled in self.essences.items() if enabled.get()],
            omens=[key for key, enabled in self.omens.items() if enabled.get()],
            omen_limit=self.omen_limit.get(), adaptive=self.adaptive.get(),
            goals=self.goals, grade=self.grade.get(), fresh_base_cost=fields.pop("Fresh") or None,
            base_cost=fields.pop("Base"), budget=fields.pop("Budget") or None,
            rates=self.extra_rates | {k.lower(): v for k, v in fields.items() if v})

    def preview(self):
        text, config = self.inputs()
        self.show(summary(advise(self.db, self.snapshot, text, **config)))
        self.status.set("Preview only. Start a session to save these goals.")

    def begin(self):
        text, config = self.inputs()
        self.session, result = start(self.db, self.snapshot, text, config)
        self.sessions.set(str(self.session))
        self.last = text
        self.show(summary(result))
        self.status.set(f"Session {self.session} started. Goals and prices fixed until next start.")

    def forecast(self):
        if not self.session:
            raise ValueError("Start a session first")
        self.watch.set(False)
        self.status.set("Clipboard monitoring paused. Resume it after reviewing the actual bow.")
        popup = tk.Toplevel(self.root)
        popup.title("Hinekora's Lock • forecast only")
        ttk.Label(popup, text="Edit the copy to match the result shown in game. No changes will be saved.").pack(pady=6)
        action = ttk.Combobox(popup, values=[*TRACKABLE, *COMBINATIONS, *REVEALS], width=42, state="readonly")
        action.pack()
        if self.action.get() not in ("Infer", "restart", "socket"):
            action.set(self.action.get())
        copy = ScrolledText(popup, width=74, height=14)
        copy.pack(padx=10, pady=8)
        copy.insert("1.0", history(self.db, self.session)[-1]["item_text"])
        error = ttk.Label(popup, wraplength=500)
        error.pack()

        def compare():
            try:
                result = observe(self.db, self.session, copy.get("1.0", "end-1c"), action.get(), forecast=True)
            except ValueError as exc:
                error.configure(text=str(exc))
                return
            self.show(summary(result))
            popup.destroy()

        ttk.Button(popup, text="Evaluate without recording", command=lambda: self.run(compare)).pack(pady=8)
        popup.grab_set()

    def record(self, copied=None, *, unchanged_chaos=False):
        if not self.session:
            raise ValueError("Start a session first")
        text = copied or self.text.get("1.0", "end-1c")
        confirm = None if copied or self.action.get() == "Infer" else self.action.get()
        result = observe(self.db, self.session, text, confirm, unchanged_chaos=unchanged_chaos)
        self.last = text
        self.action.current(0)
        self.replace(text)
        self.show(summary(result))
        if self.overlay:
            self.overlay.update(result)
        event = history(self.db, self.session)[-1]
        self.status.set(f"Session {self.session}  /  Step {event['step']}  /  "
                        f"{event['action'] or 'Change'} ({event['status']})")

    def confirm(self):
        confirm_last(self.db, self.session, self.action.get())
        self.action.current(0)
        self.show(summary(resume(self.db, self.session)[2]))
        self.status.set("Last operation confirmed")

    def log(self):
        if not self.session:
            raise ValueError("Start a session first")
        self.show(json.dumps(ledger(self.db, self.session), indent=2) + "\n\n" + "\n\n".join(f"{e['recorded']} UTC   {e['status']} {e['action'] or ''}\n"
                              + json.dumps(e["delta"]) for e in history(self.db, self.session)))

    def copied_bow(self, text, save=False):
        if text == self.last.strip():
            if self.overlay:
                self.refresh_overlay()
            return
        old = analyze_item(self.db, self.snapshot, self.last)
        new = analyze_item(self.db, self.snapshot, text)
        different = any(old[k] != new[k] for k in ("base_id", "item_level"))
        if self.overlay and (different or not save):
            report = (advise(self.db, self.snapshot, text, **self.saved_config) if different else
                      preview_observation(self.db, self.session, self.snapshot, text, self.saved_config))
            self.overlay.update(report, draft=text, different=different)
            self.replace(text)
            self.show(summary(report))
            self.status.set("Podgląd ze schowka. Start session rozpocznie osobną historię.")
        elif different:
            self.replace(text)
            self.watch.set(False)
            self.status.set("Inny łuk. Wybierz Start session, aby rozpocząć nową historię.")
        else:
            self.record(text)

    def poll(self):
        if self.session and (self.overlay or self.watch.get()):
            try:
                text = self.root.clipboard_get().strip().lstrip("\ufeff").replace("\r\n", "\n")
            except tk.TclError:
                text = ""
            previous = self.seen if self.overlay else self.last.strip()
            if text != previous and text.partition("\n")[0] in ("Item Class: Bows", "Item Class: Bow"):
                self.seen = text
                self.run(lambda: self.copied_bow(text, self.watch.get()))
                if not self.overlay and text != self.last.strip():
                    self.watch.set(False)
        self.root.after(500, self.poll)


def launch(db, snapshot=None):
    root = tk.Tk()
    Workbench(root, db, snapshot)
    root.mainloop()
