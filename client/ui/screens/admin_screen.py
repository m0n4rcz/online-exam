"""
Admin User & Role Management Screen for HUST Exam.
Accessible exclusively by ADMIN accounts (OP_USER_LIST_REQ & OP_USER_SET_ROLE_REQ).
"""

import threading
import customtkinter as ctk
from typing import Dict, Any, List
from client.network.client import NetworkClient
from client.ui import theme
from client.ui.components.toast import show_toast


class AdminScreen(ctk.CTkFrame):
    def __init__(self, master, network: NetworkClient, **kwargs):
        super().__init__(master, fg_color=theme.BG_COLOR, **kwargs)
        self.network = network
        self.users: List[Dict[str, Any]] = []
        self._build_ui()

    def _build_ui(self):
        top_bar = ctk.CTkFrame(self, fg_color=theme.SURFACE_COLOR, height=72, corner_radius=0, border_width=1, border_color=theme.BORDER_COLOR)
        top_bar.pack(fill="x", side="top")
        top_bar.pack_propagate(False)

        inner = ctk.CTkFrame(top_bar, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=24, pady=12)

        title_box = ctk.CTkFrame(inner, fg_color="transparent")
        title_box.pack(side="left")

        ctk.CTkLabel(title_box, text="Quản trị người dùng & Phân quyền", font=theme.FONT_TITLE, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        ctk.CTkLabel(
            title_box,
            text="Chỉ ADMIN có quyền xem danh sách tài khoản và phân quyền STUDENT / TEACHER / ADMIN.",
            font=theme.FONT_CAPTION,
            text_color=theme.TEXT_SECONDARY,
        ).pack(anchor="w")

        ctk.CTkButton(
            inner,
            text="Làm mới",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.SURFACE_ALT,
            text_color=theme.TEXT_PRIMARY[0],
            hover_color=theme.BORDER_COLOR,
            width=96,
            height=36,
            corner_radius=8,
            command=self.refresh_users,
        ).pack(side="right")

        # Summary strip
        self.summary_lbl = ctk.CTkLabel(self, text="", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_SECONDARY, anchor="w")
        self.summary_lbl.pack(fill="x", padx=24, pady=(14, 8))

        # Scrollable Users Table
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.pack(fill="both", expand=True, padx=24, pady=(0, 16))

        self.table_box = ctk.CTkFrame(self.scroll, fg_color=theme.SURFACE_COLOR, corner_radius=12, border_width=1, border_color=theme.BORDER_COLOR)
        self.table_box.pack(fill="both", expand=True)

    def refresh_users(self):
        self.summary_lbl.configure(text="Đang tải danh sách người dùng...")
        threading.Thread(target=self._fetch_users, daemon=True).start()

    def _fetch_users(self):
        try:
            users = self.network.get_users()
            self.after(0, lambda data=users: self._render_users(data))
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda msg=err_msg: show_toast(self, f"Không thể tải danh sách người dùng: {msg}"))

    def _render_users(self, users: List[Dict[str, Any]]):
        self.users = users
        for w in self.table_box.winfo_children():
            w.destroy()

        admins = sum(1 for u in users if (u.get("role") or "").upper() == "ADMIN")
        teachers = sum(1 for u in users if (u.get("role") or "").upper() == "TEACHER")
        students = sum(1 for u in users if (u.get("role") or "").upper() == "STUDENT")
        self.summary_lbl.configure(
            text=f"Tổng: {len(users)} tài khoản   •   ADMIN: {admins}   •   TEACHER: {teachers}   •   STUDENT: {students}"
        )

        if not users:
            ctk.CTkLabel(self.table_box, text="Chưa có tài khoản nào.", font=theme.FONT_BODY, text_color=theme.TEXT_SECONDARY).pack(pady=24)
            return

        col_specs = [
            (0, 50, 0),
            (1, 130, 1),
            (2, 180, 2),
            (3, 210, 2),
            (4, 110, 0),
            (5, 195, 0),
        ]

        h_row = ctk.CTkFrame(self.table_box, fg_color=theme.SURFACE_ALT, corner_radius=6)
        h_row.pack(fill="x", padx=16, pady=(16, 8))
        for col, min_w, wt in col_specs:
            h_row.grid_columnconfigure(col, minsize=min_w, weight=wt)

        headers = [("ID", "center"), ("Username", "w"), ("Họ tên", "w"), ("Email", "w"), ("Vai trò hiện tại", "center"), ("Cấp quyền", "e")]
        for col, (txt, anch) in enumerate(headers):
            ctk.CTkLabel(h_row, text=txt, font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_SECONDARY, anchor=anch).grid(row=0, column=col, sticky="ew", padx=8, pady=8)

        curr_username = ((self.network.current_user or {}).get("username") or "").lower()

        for u in users:
            row = ctk.CTkFrame(self.table_box, fg_color=theme.SURFACE_COLOR, corner_radius=6, border_width=1, border_color=theme.BORDER_SUBTLE)
            row.pack(fill="x", padx=16, pady=3)
            for col, min_w, wt in col_specs:
                row.grid_columnconfigure(col, minsize=min_w, weight=wt)

            uid = u.get("id", 0)
            uname = u.get("username", "")
            dname = u.get("displayName", uname)
            email = u.get("email", "") or "-"
            role = (u.get("role") or "STUDENT").upper()

            r_bg = theme.GOOGLE_RED_LIGHT if role == "ADMIN" else (theme.CLASSROOM_GREEN_LIGHT if role == "TEACHER" else theme.GOOGLE_BLUE_LIGHT)
            r_fg = theme.GOOGLE_RED if role == "ADMIN" else (theme.CLASSROOM_GREEN if role == "TEACHER" else theme.GOOGLE_BLUE)

            ctk.CTkLabel(row, text=f"#{uid}", font=theme.FONT_CAPTION, anchor="center", text_color=theme.TEXT_SECONDARY).grid(row=0, column=0, sticky="ew", padx=8, pady=10)
            ctk.CTkLabel(row, text=f"@{uname}", font=theme.FONT_BODY_BOLD, anchor="w", text_color=theme.TEXT_PRIMARY).grid(row=0, column=1, sticky="ew", padx=8, pady=10)
            ctk.CTkLabel(row, text=dname, font=theme.FONT_BODY, anchor="w", text_color=theme.TEXT_PRIMARY).grid(row=0, column=2, sticky="ew", padx=8, pady=10)
            ctk.CTkLabel(row, text=email, font=theme.FONT_CAPTION, anchor="w", text_color=theme.TEXT_SECONDARY).grid(row=0, column=3, sticky="ew", padx=8, pady=10)
            ctk.CTkLabel(row, text=role, font=theme.FONT_CAPTION_BOLD, fg_color=r_bg, text_color=r_fg, corner_radius=6, padx=8, pady=3).grid(row=0, column=4, padx=8, pady=8)

            ctrl_box = ctk.CTkFrame(row, fg_color="transparent")
            ctrl_box.grid(row=0, column=5, sticky="e", padx=8, pady=6)

            if uname.lower() == curr_username:
                ctk.CTkLabel(ctrl_box, text="Tài khoản hiện tại", font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_MUTED).pack(padx=6)
            else:
                role_var = ctk.StringVar(value=role)
                combo = ctk.CTkComboBox(ctrl_box, values=["STUDENT", "TEACHER", "ADMIN"], variable=role_var, width=115, height=30, font=theme.FONT_CAPTION_BOLD)
                combo.pack(side="left", padx=(0, 6))
                ctk.CTkButton(
                    ctrl_box,
                    text="Lưu",
                    font=theme.FONT_CAPTION_BOLD,
                    fg_color=theme.GOOGLE_BLUE,
                    hover_color=theme.GOOGLE_BLUE_HOVER,
                    text_color="#ffffff",
                    width=56,
                    height=30,
                    corner_radius=6,
                    command=lambda un=uname, rv=role_var: self._save_role(un, rv.get()),
                ).pack(side="left")

    def _save_role(self, username: str, new_role: str):
        def _worker():
            try:
                self.network.set_user_role(username, new_role)
                self.after(0, lambda: show_toast(self, f"Đã cập nhật quyền @{username} → {new_role}"))
                self.after(0, self.refresh_users)
            except Exception as e:
                err_msg = str(e)
                self.after(0, lambda msg=err_msg: show_toast(self, f"Lỗi phân quyền: {msg}"))
        threading.Thread(target=_worker, daemon=True).start()
