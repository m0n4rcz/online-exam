"""
Toast Notification Component for HUST Exam.
Displays clean, auto-sized floating notifications attached to the top-level window so text is never clipped.
"""

import customtkinter as ctk
from client.ui import theme

class Toast(ctk.CTkFrame):
    def __init__(self, master, message: str, icon: str = "", duration_ms: int = 4000, **kwargs):
        root = master.winfo_toplevel()
        # Dismiss any previous active toast on this window to prevent overlap
        prev = getattr(root, "_active_toast", None)
        if prev is not None:
            try:
                prev.destroy()
            except Exception:
                pass

        super().__init__(
            root,
            fg_color="#0f172a",
            corner_radius=8,
            border_width=1,
            border_color="#334155",
            **kwargs
        )
        root._active_toast = self
        self.message = message
        self.duration_ms = duration_ms

        lbl = ctk.CTkLabel(
            self,
            text=message,
            font=theme.FONT_BODY_BOLD,
            text_color="#ffffff",
            wraplength=460,
            justify="left",
            anchor="w"
        )
        lbl.pack(padx=18, pady=12)

        # Place at bottom right of the full window and keep above all screens
        self.place(relx=0.98, rely=0.96, anchor="se")
        self.lift()

        self.after(duration_ms, self._dismiss)

    def _dismiss(self):
        try:
            self.destroy()
        except Exception:
            pass

def show_toast(master, message: str, icon: str = "", duration_ms: int = 4000):
    Toast(master, message, icon="", duration_ms=duration_ms)
