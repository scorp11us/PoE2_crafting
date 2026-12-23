"""Compact session view. No game hooks or input simulation."""
import tkinter as tk

from .adaptive import _chance
from .omens import label


def grade_hint(report, english=False):
    comparison = report.get("grade_comparison")
    if not comparison:
        return ""
    base, greater, perfect = comparison["odds"]
    missing = [g for g in report["goals"] if not g["met"] and g["priority"] == "required"]
    if len(missing) > 1:
        target = "any missing goal" if english else "dowolny brakujący cel"
    else:
        tier = missing[0].get("tier")
        target = ("T1" if tier == 1 else f"T{tier}+" if tier else ("any tier" if english else "dowolny tier"))

    def value(p):
        if p is None:
            return "—"
        text = _chance(p, 3)
        if not english:
            text = text.replace(".", ",")
        return text

    def change(p):
        if p is None or base is None:
            return value(p)
        delta = f"{100 * (p - base):+.3f}"
        return value(p) + " (" + (delta if english else delta.replace(".", ",")) + " pp)"

    title = "Next roll" if english else "Następny rzut"
    normal = "Standard" if english else "Zwykły"
    return (f"{title} · {target} · {normal} {value(base)}\n"
            f"Greater {change(greater)}\nPerfect {change(perfect)}")


def guidance(report):
    plan = report.get("adaptive")
    if report["status"] == "complete":
        return "Cel osiągnięty", "Zakończ crafting"
    if report.get("ledger", {}).get("pending"):
        return "Sprawdź historię", "Potwierdź operację lub sprawdź cenę w warsztacie"
    minimum = report.get("minimum_ilvl")
    if minimum and report["item"]["item_level"] < minimum:
        return "Za niski poziom łuku", f"Wybrany cel wymaga iLvl {minimum}. Zmień cel w warsztacie."
    if plan is None:
        return "Brak planu adaptacyjnego", "Sprawdź plan w warsztacie"
    if "unavailable" in plan:
        return "Plan wstrzymany", plan["unavailable"]
    cost = plan["first_cost"]
    price = "brak ceny" if cost is None else f"{cost:g} Ex"
    stats = f"Ruch  {price}     •     Szansa na cel  ≈ {_chance(plan['probability'], 3)}"
    if plan["removal_risk"]:
        stats += f"\nRyzyko utraty wymaganego moda  {_chance(plan['removal_risk'], 2)}"
    if report.get("grade_comparison"):
        stats += "\n" + grade_hint(report)
    return label(plan["first"]), stats


class Overlay:
    def __init__(self, app, report):
        self.app = app
        win = self.win = tk.Toplevel(app.root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg="#826841", padx=1, pady=1)
        bg = "#111921"
        panel = tk.Frame(win, bg=bg, padx=12, pady=9)
        panel.pack(fill="both", expand=True)
        width = int(315 * win.winfo_fpixels("1i") / 96)

        def line(color, size, weight="normal"):
            widget = tk.Label(panel, bg=bg, fg=color, font=("Segoe UI", size, weight),
                              wraplength=width, justify="left", anchor="w")
            widget.pack(fill="x")
            return widget

        self.header = line("#9facb9", 9, "bold")
        self.header.configure(cursor="fleur")
        self.header.bind("<Button-1>", self.grab)
        self.header.bind("<B1-Motion>", self.move)
        self.action = line("#ffda94", 11, "bold")
        self.stats = line("#90ddca", 9)
        bar = tk.Frame(panel, bg=bg)
        bar.pack(fill="x", pady=(7, 0))
        for title, command in (("Zapisz ze schowka", self.copy), ("Warsztat", self.close)):
            tk.Button(bar, text=title, command=command, bg="#243441", fg="#edf4fa",
                      activebackground="#375161", activeforeground="white", bd=0,
                      font=("Segoe UI", 9), padx=8, pady=3, cursor="hand2").pack(
                          side="left", expand=True, fill="x", padx=2)
        self.save = bar.winfo_children()[0]
        win.bind("<Escape>", self.close)
        win.protocol("WM_DELETE_WINDOW", self.close)
        self.update(report)
        win.update_idletasks()
        win.geometry(app.overlay_position or f"+{max(0, win.winfo_screenwidth()-win.winfo_reqwidth()-30)}+80")
        app.root.withdraw()
        win.deiconify()

    def grab(self, event):
        self.offset = event.x_root - self.win.winfo_x(), event.y_root - self.win.winfo_y()

    def move(self, event):
        x = max(0, min(event.x_root - self.offset[0], self.win.winfo_screenwidth()-self.win.winfo_width()))
        y = max(0, min(event.y_root - self.offset[1], self.win.winfo_screenheight()-self.win.winfo_height()))
        self.app.overlay_position = f"+{x}+{y}"
        self.win.geometry(self.app.overlay_position)

    def update(self, report, draft=None, different=False):
        self.draft = draft
        self.different = different
        self.save.config(text="Nowa sesja" if different else "Zapisz wynik" if draft else "Zapisz ze schowka")
        item = report["item"]
        mode = "PODGLĄD" if draft else "AUTOZAPIS" if self.app.watch.get() else "CTRL+C"
        self.header.config(text=f"⠿  {item['base']}   /   iLvl {item['item_level']}    ·    {mode}")
        action, stats = guidance(report)
        self.action.config(text=action)
        self.stats.config(text=stats)

    def error(self, message):
        self.draft = None
        self.save.config(text="Zapisz ze schowka")
        self.action.config(text="Nie zapisano wyniku")
        self.stats.config(text=str(message)[:150])

    def copy(self):
        if self.draft:
            if self.different:
                self.app.run(self.new_session)
            else:
                self.app.run(lambda: self.app.record(self.draft))
            return
        try:
            text = self.win.clipboard_get().strip().replace("\r\n", "\n")
        except tk.TclError:
            return self.error("Skopiuj angielski opis łuku.")
        if text.partition("\n")[0] not in ("Item Class: Bows", "Item Class: Bow"):
            return self.error("Skopiuj angielski opis łuku.")
        self.app.run(lambda: self.app.copied_bow(text, True))

    def new_session(self):
        from .sessions import start
        app = self.app
        app.session, report = start(app.db, app.snapshot, self.draft, app.saved_config)
        app.sessions.set(str(app.session))
        app.last = self.draft
        app.action.current(0)
        app.status.set(f"Nowa sesja {app.session}")
        self.update(report)

    def close(self, event=None):
        self.app.overlay = None
        self.app.root.deiconify()
        self.app.root.lift()
        self.win.destroy()
