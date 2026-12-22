"""Compact session view. No game hooks or input simulation."""
import tkinter as tk

from .adaptive import _chance
from .omens import label


def guidance(report):
    plan = report.get("adaptive")
    if report["status"] == "complete":
        return "Cel osiągnięty", "Zakończ crafting"
    if report.get("ledger", {}).get("pending"):
        return "Sprawdź historię", "Potwierdź operację lub sprawdź cenę w warsztacie"
    if plan is None:
        return "Brak planu adaptacyjnego", "Sprawdź plan w warsztacie"
    if "unavailable" in plan:
        return "Plan wstrzymany", plan["unavailable"]
    cost = plan["first_cost"]
    price = "brak ceny" if cost is None else f"{cost:g} Ex"
    stats = f"Ruch  {price}     •     Szansa na cel  ≈ {_chance(plan['probability'], 3)}"
    if plan["removal_risk"]:
        stats += f"\nRyzyko utraty wymaganego moda  {_chance(plan['removal_risk'], 2)}"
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

    def update(self, report):
        item = report["item"]
        mode = "AUTO" if self.app.watch.get() else "RĘCZNIE"
        self.header.config(text=f"⠿  {item['base']}   /   iLvl {item['item_level']}    ·    {mode}")
        action, stats = guidance(report)
        self.action.config(text=action)
        self.stats.config(text=stats)

    def error(self, message):
        self.action.config(text="Nie zapisano wyniku")
        self.stats.config(text=str(message)[:150])

    def copy(self):
        try:
            text = self.win.clipboard_get().strip()
        except tk.TclError:
            return self.error("Skopiuj angielski opis łuku.")
        if not text.startswith(("Item Class: Bows", "Item Class: Bow\n")):
            return self.error("Skopiuj angielski opis łuku.")
        if text == self.app.last:
            return self.app.run(self.app.refresh_overlay)
        self.app.run(lambda: self.app.record(text))

    def close(self, event=None):
        self.app.overlay = None
        self.app.root.deiconify()
        self.app.root.lift()
        self.win.destroy()
