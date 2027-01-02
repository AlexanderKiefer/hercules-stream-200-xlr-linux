"""reportwin.py — window before a problem is reported: shows all of the report (report.py) and copies it.

Nothing is sent from here. The report goes to the clipboard and the form on GitHub opens in the browser.
"""
import os
import tkinter as tk
from tkinter import filedialog, ttk

import report
from i18n import T

IN = ("Version of the software", "Linux and desktop", "Is the device found?", "Last run logs, without names")
OUT = ("Passwords and sign-ins", "Your name and the name of the PC", "Names from Discord, Twitch and OBS", "Network addresses")


class ReportWindow(tk.Toplevel):
    def __init__(self, parent, th, pages, form, open_url):
        """form = the address of the form, open_url(address) opens it"""
        super().__init__(parent, background=th.window)
        self.th, self.form, self.open_url = th, form, open_url
        self.withdraw()
        self.title(T("Report a problem"))
        self.transient(parent)
        self.resizable(False, False)
        self.report = report.text(pages)
        f = ttk.Frame(self, padding=18)
        f.pack(padx=1, pady=1)
        ttk.Label(f, text=T("This goes with your report"), font=th.font(14, "bold")).pack(anchor="w", pady=(0, 10))
        both = ttk.Frame(f)
        both.pack(anchor="w", fill="x")
        for title, lines, sign, colour in (("Included", IN, "✓", th.ok), ("Never included", OUT, "✕", th.bad)):
            col = ttk.Frame(both)
            col.pack(side="left", anchor="n", padx=(0, 36))
            ttk.Label(col, text=T(title), font=th.font(10, "bold")).pack(anchor="w", pady=(0, 4))
            for text in lines:
                row = ttk.Frame(col)
                row.pack(anchor="w", pady=1)
                ttk.Label(row, text=sign, foreground=colour).pack(side="left", padx=(0, 8))
                ttk.Label(row, text=T(text)).pack(side="left")
        box = ttk.Frame(f)
        box.pack(pady=(14, 0), fill="x")
        self.text = tk.Text(box, width=86, height=15, wrap="none", font="TkFixedFont", background=th.field, foreground=th.text,
                            borderwidth=0, highlightthickness=1, highlightbackground=th.line, highlightcolor=th.line,
                            padx=10, pady=8, selectbackground=th.accent, selectforeground=th.accent_text)
        bar = ttk.Scrollbar(box, command=self.text.yview)
        self.text.config(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.insert("1.0", self.report)
        self.text.config(state="disabled")
        self.said = ttk.Label(f, text=T("On GitHub everybody can see your report. You need an account there. Nothing is sent before "
                                        "you press the button on that page."), wraplength=700, justify="left", foreground=th.muted)
        self.said.pack(anchor="w", pady=(12, 14))
        row = ttk.Frame(f)
        row.pack(fill="x")
        self.go = ttk.Button(row, text=T("Copy and go to GitHub"), style="Main.TButton", command=self.copy)
        self.go.pack(side="left", padx=(0, 8))
        ttk.Button(row, text=T("Save as file…"), command=self.save).pack(side="left")
        ttk.Button(row, text=T("Close"), command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_reqwidth()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_reqheight()) // 2
        self.geometry("%dx%d+%d+%d" % (self.winfo_reqwidth(), self.winfo_reqheight(), max(0, x), max(0, y)))   # stays so
        self.deiconify()
        self.lift()

    def copy(self):
        self.clipboard_clear()
        self.clipboard_append(self.report)
        self.update_idletasks()
        self.say("Copied. Click into the field Report on the page and press Ctrl+V. Leave this window open until then.", self.th.ok)
        self.open_url(self.form)

    def save(self):
        path = filedialog.asksaveasfilename(parent=self, title=T("Save as file…"), initialdir=os.path.expanduser("~"),
                                            initialfile="hercules-report.txt", defaultextension=".txt")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.report)
        except OSError:
            return self.say("The file could not be saved.", self.th.bad)
        self.say("Saved.", self.th.ok)

    def say(self, text, colour):
        self.said.config(text=T(text), foreground=colour)
