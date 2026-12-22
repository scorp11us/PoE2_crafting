"""Windows portable entry point."""
import sys
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

from poe2craft.database import open_catalog
from poe2craft.desktop import Workbench


def main():
    folder = Path(sys.executable).parent
    catalog = folder / "poe2.sqlite3"
    root = tk.Tk()
    root.withdraw()
    try:
        if not catalog.is_file():
            raise FileNotFoundError("Rozpakuj cały folder wraz z poe2.sqlite3.")
        with open_catalog(catalog) as db:
            app = Workbench(root, db)
            if sys.argv[1:] == ["--self-test"]:
                app.restore()
                app.preview()
                root.clipboard_get = lambda: ""
                app.open_overlay()
                root.update()
                assert app.overlay.win.winfo_viewable()
                assert "Dextral" in app.overlay.action.cget("text")
                sample = (folder / "heavy-bow-65.txt").read_text(encoding="utf-8")
                root.clipboard_get = lambda: sample.replace("\n", "\r\n")
                app.poll()
                assert "Heavy Bow" in app.overlay.header.cget("text")
                assert "82" in app.overlay.stats.cget("text")
                assert app.overlay.save.cget("text") == "Nowa sesja"
                assert "Fanatic Bow" in app.last
                app.overlay.close()
                root.update_idletasks()
                root.destroy()
                return 0
            root.deiconify()
            root.mainloop()
    except Exception as exc:
        if "--self-test" not in sys.argv:
            messagebox.showerror("PoE2 Crafting", str(exc))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
