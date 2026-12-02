"""Modal notice that explains an unsuccessful transfer in plain Turkish."""

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from ui.error_messages import ErrorGuide


ACCENT_COLORS = {"error": "#b42318", "warning": "#b54708"}
WINDOW_TITLES = {"error": "Aktarım Hatası", "warning": "Aktarım Bilgisi"}
TEXT_WRAP = 380


def _derived_font(base: tkfont.Font, grow: int = 0, bold: bool = False) -> tkfont.Font:
    """Copy a named font, enlarging it (negative Tk sizes are pixels)."""
    font = base.copy()
    if grow:
        size = font.cget("size")
        font.configure(size=size + grow if size >= 0 else size - grow)
    if bold:
        font.configure(weight="bold")
    return font


class TransferErrorDialog(tk.Toplevel):
    """Show the cause and suggested fixes; Tamam, Enter, Escape or X closes it.

    Unlike the offer dialog this one does not block its caller: transfer
    results arrive as events, and nothing has to be returned to them.
    """

    def __init__(self, parent: tk.Misc, guide: ErrorGuide) -> None:
        super().__init__(parent)
        self.guide = guide
        severity = guide.severity if guide.severity in ACCENT_COLORS else "error"
        accent = ACCENT_COLORS[severity]
        self.title(WINDOW_TITLES[severity])
        self.transient(parent)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", self.close)

        base_font = tkfont.nametofont("TkDefaultFont")
        self._title_font = _derived_font(base_font, grow=3, bold=True)
        self._heading_font = _derived_font(base_font, bold=True)

        tk.Frame(self, width=6, background=accent).grid(row=0, column=0, sticky="ns")
        content = ttk.Frame(self, padding=(18, 16, 20, 16))
        content.grid(row=0, column=1, sticky="nsew")
        # Width needed by the spanning reason text must go to the text column,
        # otherwise grid widens the bullet column and detaches the bullets.
        content.columnconfigure(1, weight=1)

        ttk.Label(
            content, text=guide.title, font=self._title_font, foreground=accent
        ).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(content, text="Ne oldu?", font=self._heading_font).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(12, 2)
        )
        ttk.Label(content, text=guide.reason, wraplength=TEXT_WRAP).grid(
            row=2, column=0, columnspan=2, sticky="w"
        )
        ttk.Label(content, text="Ne yapabilirsiniz?", font=self._heading_font).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(12, 2)
        )
        for row, suggestion in enumerate(guide.suggestions, start=4):
            ttk.Label(content, text="•").grid(row=row, column=0, sticky="nw", padx=(0, 6))
            ttk.Label(content, text=suggestion, wraplength=TEXT_WRAP).grid(
                row=row, column=1, sticky="w", pady=1
            )

        self.ok_button = ttk.Button(content, text="Tamam", command=self.close)
        self.ok_button.grid(
            row=4 + len(guide.suggestions), column=0, columnspan=2, sticky="e", pady=(16, 0)
        )
        self.ok_button.bind("<Return>", self.close)

        parent.update_idletasks()
        self.update_idletasks()
        width, height = self.winfo_reqwidth(), self.winfo_reqheight()
        x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
        self.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")
        if parent.winfo_viewable():
            self.wait_visibility()
            self.grab_set()
        self.ok_button.focus_set()

    def close(self, event: tk.Event | None = None) -> str:
        self.destroy()
        return "break"
