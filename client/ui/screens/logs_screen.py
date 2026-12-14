"""
Activity Stream & System Audit Logs Screen for HUST Exam.
Displays real-time server activity log entries (OP_GET_LOGS_REQ).
"""

import threading
import datetime
import customtkinter as ctk
from typing import Dict, Any, List
from client.network.client import NetworkClient
from client.ui import theme
from client.ui.components.toast import show_toast

class LogsScreen(ctk.CTkFrame):
    def __init__(self, master, network: NetworkClient, **kwargs):
        super().__init__(master, fg_color=theme.BG_COLOR, **kwargs)
        self.network = network
        self.logs: List[Dict[str, Any]] = []

        self._build_ui()

    def _build_ui(self):
        # 1. Top Header
        top_bar = ctk.CTkFrame(self, fg_color=theme.SURFACE_COLOR, height=64, corner_radius=0, border_width=1, border_color=theme.BORDER_COLOR)
        top_bar.pack(fill="x", side="top")
        top_bar.pack_propagate(False)

        inner = ctk.CTkFrame(top_bar, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=24, pady=12)

        title_box = ctk.CTkFrame(inner, fg_color="transparent")
        title_box.pack(side="left")

        ctk.CTkLabel(
            title_box,
            text="Nhật ký hoạt động hệ thống",
            font=theme.FONT_TITLE,
            text_color=theme.TEXT_PRIMARY
        ).pack(anchor="w")

        role = ((self.network.current_user or {}).get("role") or "STUDENT").upper()
        if role == "ADMIN":
            sub_txt = "ADMIN: Toàn bộ nhật ký hệ thống, gian lận, phân quyền và quản lý câu hỏi."
        elif role == "TEACHER":
            sub_txt = "GIẢNG VIÊN: Hoạt động cá nhân, phòng thi bạn tạo và cảnh báo gian lận trong phòng của bạn."
        else:
            sub_txt = "SINH VIÊN: Nhật ký hoạt động cá nhân của bạn."
        ctk.CTkLabel(title_box, text=sub_txt, font=theme.FONT_CAPTION, text_color=theme.TEXT_SECONDARY).pack(anchor="w")

        right_ctrl = ctk.CTkFrame(inner, fg_color="transparent")
        right_ctrl.pack(side="right")

        self.action_filter = ctk.CTkComboBox(
            right_ctrl,
            values=["Tất cả", "Cảnh báo gian lận", "Quản lý câu hỏi", "Phòng thi", "Đăng nhập / Quản trị"],
            font=theme.FONT_CAPTION_BOLD,
            width=185,
            height=34,
            command=lambda v: self._render_logs(self.logs),
        )
        self.action_filter.set("Tất cả")
        self.action_filter.pack(side="left", padx=(0, 8))

        refresh_btn = ctk.CTkButton(
            right_ctrl,
            text="Làm mới",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.SURFACE_ALT,
            text_color=theme.TEXT_PRIMARY[0],
            hover_color=theme.BORDER_COLOR,
            width=96,
            height=34,
            corner_radius=8,
            command=self.refresh_logs
        )
        refresh_btn.pack(side="left")

        # 2. Logs Scrollable List
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.pack(fill="both", expand=True, padx=24, pady=16)

        self.list_container = ctk.CTkFrame(self.scroll, fg_color=theme.SURFACE_COLOR, corner_radius=12, border_width=1, border_color=theme.BORDER_COLOR)
        self.list_container.pack(fill="both", expand=True)

    def refresh_logs(self):
        threading.Thread(target=self._fetch_logs, daemon=True).start()

    def _fetch_logs(self):
        try:
            logs = self.network.get_activity_logs()
            self.after(0, lambda data=logs: self._render_logs(data))
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda msg=err_msg: show_toast(self, f"Không thể tải nhật ký hoạt động: {msg}"))

    def _render_logs(self, logs: List[Dict[str, Any]]):
        self.logs = logs
        for c in self.list_container.winfo_children():
            c.destroy()

        f_choice = self.action_filter.get() if hasattr(self, "action_filter") else "Tất cả"
        filtered = []
        for log in logs:
            act = (log.get("action") or "").upper()
            if f_choice == "Cảnh báo gian lận" and "CHEAT" not in act:
                continue
            elif f_choice == "Quản lý câu hỏi" and "QUESTION" not in act:
                continue
            elif f_choice == "Phòng thi" and not any(k in act for k in ("ROOM", "EXAM", "RECONNECT")):
                continue
            elif f_choice == "Đăng nhập / Quản trị" and not any(k in act for k in ("LOGIN", "LOGOUT", "REGISTER", "PROFILE", "ROLE")):
                continue
            filtered.append(log)

        if not filtered:
            ctk.CTkLabel(self.list_container, text="Chưa có nhật ký hoạt động nào phù hợp.", font=theme.FONT_BODY, text_color=theme.TEXT_SECONDARY).pack(pady=20)
            return

        # Aligned grid columns
        col_specs = [
            (0, 145, 0),
            (1, 145, 0),
            (2, 125, 0),
            (3, 220, 2),
            (4, 110, 0),
        ]

        h_row = ctk.CTkFrame(self.list_container, fg_color=theme.SURFACE_ALT, corner_radius=6)
        h_row.pack(fill="x", padx=16, pady=(16, 8))
        for col, min_w, wt in col_specs:
            h_row.grid_columnconfigure(col, minsize=min_w, weight=wt)

        headers = [
            ("Thời gian", "w"),
            ("Hành động", "w"),
            ("Người thực hiện", "w"),
            ("Chi tiết sự kiện", "w"),
            ("Địa chỉ IP", "e"),
        ]
        for col, (text, anchor) in enumerate(headers):
            ctk.CTkLabel(
                h_row, text=text, font=theme.FONT_CAPTION_BOLD,
                text_color=theme.TEXT_SECONDARY, anchor=anchor
            ).grid(row=0, column=col, sticky="ew", padx=10, pady=8)

        for log in filtered:
            row = ctk.CTkFrame(self.list_container, fg_color=theme.SURFACE_COLOR, corner_radius=6, border_width=1, border_color=theme.BORDER_SUBTLE)
            row.pack(fill="x", padx=16, pady=2)
            for col, min_w, wt in col_specs:
                row.grid_columnconfigure(col, minsize=min_w, weight=wt)

            ts = log.get("timestamp", 0)
            t_str = datetime.datetime.fromtimestamp(ts / 1000).strftime("%d/%m/%Y %H:%M:%S") if ts > 0 else "-"

            act = log.get("action", "UNKNOWN")
            act_color = theme.GOOGLE_BLUE
            act_bg = theme.GOOGLE_BLUE_LIGHT

            if "LOGIN" in act:
                act_color = theme.CLASSROOM_GREEN
                act_bg = theme.CLASSROOM_GREEN_LIGHT
            elif "LOGOUT" in act:
                act_color = theme.TEXT_MUTED
                act_bg = theme.SURFACE_ALT
            elif "CHEAT" in act:
                act_color = theme.GOOGLE_RED
                act_bg = theme.GOOGLE_RED_LIGHT
            elif "SUBMIT" in act:
                act_color = theme.GOOGLE_PURPLE
                act_bg = theme.GOOGLE_PURPLE_LIGHT
            elif "CREATE" in act or "START" in act or "END" in act:
                act_color = theme.GOOGLE_YELLOW
                act_bg = theme.GOOGLE_YELLOW_LIGHT

            u_name = log.get("username", "ANONYMOUS")
            details = log.get("details", "")
            if len(details) > 54:
                details = details[:52] + "..."
            ip = log.get("ipAddress", "127.0.0.1")

            ctk.CTkLabel(row, text=t_str, font=theme.FONT_CAPTION, anchor="w", text_color=theme.TEXT_SECONDARY).grid(row=0, column=0, sticky="ew", padx=10, pady=10)
            ctk.CTkLabel(
                row, text=act, font=theme.FONT_CAPTION_BOLD,
                corner_radius=6, fg_color=act_bg, text_color=act_color, padx=8, pady=3
            ).grid(row=0, column=1, sticky="w", padx=10, pady=8)
            ctk.CTkLabel(row, text=f"@{u_name}", font=theme.FONT_BODY_BOLD, anchor="w", text_color=theme.TEXT_PRIMARY).grid(row=0, column=2, sticky="ew", padx=10, pady=10)
            ctk.CTkLabel(row, text=details, font=theme.FONT_BODY, anchor="w", text_color=theme.TEXT_SECONDARY).grid(row=0, column=3, sticky="ew", padx=10, pady=10)
            ctk.CTkLabel(row, text=ip, font=theme.FONT_CAPTION, anchor="e", text_color=theme.TEXT_MUTED).grid(row=0, column=4, sticky="ew", padx=10, pady=10)
