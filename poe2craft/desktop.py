"""Optional Tk front end for the offline bow advisor."""

import json
import sqlite3
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from .advisor import advise, summary
from .analysis import ACTIONS
from .catalog import normal_pool, snapshot_info
from .sessions import resume, confirm_last, history, ledger, observe, start


class Workbench:
    def __init__(self, root, db):
        self.root, self.db = root, db
        self.snapshot = snapshot_info(db)["id"]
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
                  "Plans use ordinary Transmutation, Augmentation, Regal and Exalted Orbs. "
                  "Estimates rely on unverified weights.\n\n"
                  "Start saves the item and goals locally. Copy the same bow after each roll. "
                  "Clipboard monitoring is optional. Only recognized item changes are saved.")
        names = [r[0] for r in db.execute(
            "SELECT name FROM bases WHERE snapshot_id=? AND class_id='Bows' "
            "AND lower(base_id) NOT LIKE '%unique%' ORDER BY name", (self.snapshot,))]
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
        rows = normal_pool(db, self.snapshot, names[0], 2**63 - 1)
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
        for label in ("Base", "Budget", "Transmute", "Augment", "Regal"):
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
        bar = ttk.Frame(panel)
        bar.pack(fill="x", pady=6)
        self.action = combo(bar, ["Infer", *ACTIONS], 12)
        button(bar, "Record result", self.record)
        button(bar, "Confirm last", self.confirm)
        self.pin = tk.BooleanVar()
        ttk.Checkbutton(bar, text="On top", variable=self.pin,
                        command=lambda: root.attributes("-topmost", self.pin.get())).pack(side="left")
        self.watch = tk.BooleanVar()
        ttk.Checkbutton(panel, text="Monitor clipboard during active session",
                        variable=self.watch).pack(anchor="w")
        bar = ttk.Frame(panel)
        bar.pack(fill="x", pady=5)
        self.sessions = ttk.Combobox(bar, width=9, state="readonly", postcommand=self.refresh)
        self.sessions.pack(side="left")
        self.refresh()
        button(bar, "Resume", self.restore)
        root.after(850, self.poll)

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
            raise ValueError("This session uses another catalog. Continue with the observe command.")
        self.watch.set(False)
        self.session = session
        self.last = text
        self.replace(text)
        self.goals = config["goals"]
        self.listbox.delete(0, "end")
        for goal in report["goals"]:
            self.listbox.insert("end", f"{goal['priority']}  {goal.get('tier', 'Any')}  {goal['label']}")
        values = {"Base": config.get("base_cost", 0), "Budget": config.get("budget"),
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

    def show(self, text):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)
        self.output.configure(state="disabled")

    def replace(self, text):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)

    def blank(self):
        self.replace(f"Item Class: Bows\nRarity: Normal\n{self.base.get()}\n--------\n"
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
            goals=self.goals, base_cost=fields.pop("Base"), budget=fields.pop("Budget") or None,
            rates={k.lower(): v for k, v in fields.items() if v})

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

    def record(self, copied=None):
        if not self.session:
            raise ValueError("Start a session first")
        text = copied or self.text.get("1.0", "end-1c")
        confirm = None if copied or self.action.get() == "Infer" else self.action.get()
        result = observe(self.db, self.session, text, confirm)
        self.last = text
        self.action.current(0)
        self.replace(text)
        self.show(summary(result))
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

    def poll(self):
        if self.watch.get() and self.session:
            try:
                text = self.root.clipboard_get().strip()
            except tk.TclError:
                text = ""
            if text != self.last and text.startswith(("Item Class: Bows", "Item Class: Bow\n")):
                self.last = text
                self.run(lambda: self.record(text))
        self.root.after(850, self.poll)


def launch(db):
    root = tk.Tk()
    Workbench(root, db)
    root.mainloop()
