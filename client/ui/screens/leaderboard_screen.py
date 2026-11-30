"""
Academic Leaderboard Screen for HUST Exam.
Displays top 3 podium and complete student rankings by subject/topic (OP_LEADERBOARD_REQ).
"""

import threading
import customtkinter as ctk
from typing import Dict, Any, List
from client.network.client import NetworkClient
from client.ui import theme
from client.ui.components.toast import show_toast

class LeaderboardScreen(ctk.CTkFrame):
    def __init__(self, master, network: NetworkClient, **kwargs):
        super().__init__(master, fg_color=theme.BG_COLOR, **kwargs)
        self.network = network
        self.leaderboard_data: List[Dict[str, Any]] = []

        self._build_ui()

    def _build_ui(self):
        # 1. Top Header & Filter Bar
        top_bar = ctk.CTkFrame(self, fg_color=theme.SURFACE_COLOR, height=64, corner_radius=0, border_width=1, border_color=theme.BORDER_COLOR)
        top_bar.pack(fill="x", side="top")
        top_bar.pack_propagate(False)

        inner = ctk.CTkFrame(top_bar, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=24, pady=12)

        ctk.CTkLabel(
            inner,
            text="Bảng xếp hạng học tập",
            font=theme.FONT_TITLE,
            text_color=theme.TEXT_PRIMARY
        ).pack(side="left")

        # Topic Filter
        right_box = ctk.CTkFrame(inner, fg_color="transparent")
        right_box.pack(side="right")

        ctk.CTkLabel(right_box, text="Chủ đề:", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_SECONDARY).pack(side="left", padx=(0, 6))
        self.topic_combo = ctk.CTkComboBox(
            right_box,
            values=["ALL", "Computer Networking", "Database Systems", "Operating Systems", "Data Structures & Algorithms", "Java Core"],
            font=theme.FONT_BODY,
            height=34,
            width=230,
            command=lambda v: self.refresh_data()
        )
        self.topic_combo.set("ALL")
        self.topic_combo.pack(side="left", padx=(0, 10))

        refresh_btn = ctk.CTkButton(
            right_box,
            text="Làm mới",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.SURFACE_ALT,
            text_color=theme.TEXT_PRIMARY[0],
            hover_color=theme.BORDER_COLOR,
            width=96,
            height=34,
            corner_radius=8,
            command=self.refresh_data
        )
        refresh_btn.pack(side="left")

        # Scrollable container
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.pack(fill="both", expand=True, padx=24, pady=16)

        # 2. Podium Section for Top 3
        self.podium_frame = ctk.CTkFrame(self.scroll, fg_color="transparent")
        self.podium_frame.pack(fill="x", pady=(0, 20))

        # 3. Table Section
        self.table_card = ctk.CTkFrame(self.scroll, fg_color=theme.SURFACE_COLOR, corner_radius=12, border_width=1, border_color=theme.BORDER_COLOR)
        self.table_card.pack(fill="x", pady=(0, 16))

        t_hdr = ctk.CTkFrame(self.table_card, fg_color="transparent")
        t_hdr.pack(fill="x", padx=20, pady=14)
        ctk.CTkLabel(t_hdr, text="Bảng điểm chi tiết toàn bộ sinh viên", font=theme.FONT_TITLE, text_color=theme.TEXT_PRIMARY).pack(anchor="w")

        self.table_content = ctk.CTkFrame(self.table_card, fg_color="transparent")
        self.table_content.pack(fill="x", padx=16, pady=(0, 16))

    def refresh_data(self):
        topic = self.topic_combo.get()
        threading.Thread(target=self._fetch_leaderboard, args=(topic,), daemon=True).start()

    def _fetch_leaderboard(self, topic: str):
        try:
            lb = self.network.get_leaderboard(topic)
            self.after(0, lambda data=lb: self._render_leaderboard(data))
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda msg=err_msg: show_toast(self, f"Không thể tải bảng xếp hạng: {msg}"))

    def _render_leaderboard(self, lb: List[Dict[str, Any]]):
        self.leaderboard_data = lb

        # 1. Render Podium
        for c in self.podium_frame.winfo_children():
            c.destroy()

        if len(lb) >= 1:
            # Order: 2nd, 1st, 3rd
            p_container = ctk.CTkFrame(self.podium_frame, fg_color="transparent")
            p_container.pack(fill="x")

            # 2nd Place (Silver)
            if len(lb) >= 2:
                self._create_podium_card(p_container, lb[1], rank=2, medal="", color="#5f6368", bg_tint="#f1f3f4")
            
            # 1st Place (Gold)
            self._create_podium_card(p_container, lb[0], rank=1, medal="", color="#d97706", bg_tint="#fffbeb")

            # 3rd Place (Bronze)
            if len(lb) >= 3:
                self._create_podium_card(p_container, lb[2], rank=3, medal="", color="#b45309", bg_tint="#fef3c7")

        # 2. Render Full Table
        for c in self.table_content.winfo_children():
            c.destroy()

        if not lb:
            ctk.CTkLabel(self.table_content, text="Chưa có dữ liệu xếp hạng cho chủ đề này.", font=theme.FONT_BODY, text_color=theme.TEXT_SECONDARY).pack(pady=12)
            return

        # Table Header (aligned grid columns)
        col_specs = [
            (0, 65, 0),
            (1, 180, 2),
            (2, 120, 1),
            (3, 95, 0),
            (4, 105, 0),
            (5, 105, 0),
        ]

        h_row = ctk.CTkFrame(self.table_content, fg_color=theme.SURFACE_ALT, corner_radius=6)
        h_row.pack(fill="x", pady=(0, 6))
        for col, min_w, wt in col_specs:
            h_row.grid_columnconfigure(col, minsize=min_w, weight=wt)

        headers = [
            ("Hạng", "center"),
            ("Họ và tên", "w"),
            ("Tài khoản", "w"),
            ("Số bài", "center"),
            ("Điểm TB", "center"),
            ("Cao nhất", "e"),
        ]
        for col, (text, anchor) in enumerate(headers):
            ctk.CTkLabel(
                h_row, text=text, font=theme.FONT_CAPTION_BOLD,
                text_color=theme.TEXT_SECONDARY, anchor=anchor
            ).grid(row=0, column=col, sticky="ew", padx=10, pady=8)

        for entry in lb:
            rank = entry.get("rank", 1)
            d_name = entry.get("displayName") or entry.get("username", "")
            u_name = entry.get("username", "")
            exams = entry.get("examsTaken", 0)
            avg = entry.get("averageScore", 0.0)
            max_s = entry.get("highestScore", 0.0)

            is_me = (self.network.current_user and u_name == self.network.current_user.get("username"))
            r_frame = ctk.CTkFrame(
                self.table_content,
                fg_color=theme.GOOGLE_BLUE_LIGHT if is_me else theme.SURFACE_COLOR,
                corner_radius=6,
                border_width=1,
                border_color=theme.GOOGLE_BLUE if is_me else theme.BORDER_SUBTLE
            )
            r_frame.pack(fill="x", pady=2)
            for col, min_w, wt in col_specs:
                r_frame.grid_columnconfigure(col, minsize=min_w, weight=wt)

            rank_txt = f"#{rank}"
            short_name = (d_name[:22] + "...") if len(d_name) > 24 else d_name

            ctk.CTkLabel(r_frame, text=rank_txt, font=theme.FONT_BODY_BOLD, anchor="center", text_color=theme.TEXT_PRIMARY).grid(row=0, column=0, sticky="ew", padx=10, pady=10)
            ctk.CTkLabel(r_frame, text=short_name + (" (Bạn)" if is_me else ""), font=theme.FONT_BODY_BOLD, anchor="w", text_color=theme.TEXT_PRIMARY).grid(row=0, column=1, sticky="ew", padx=10, pady=10)
            ctk.CTkLabel(r_frame, text=f"@{u_name}", font=theme.FONT_CAPTION, anchor="w", text_color=theme.TEXT_SECONDARY).grid(row=0, column=2, sticky="ew", padx=10, pady=10)
            ctk.CTkLabel(r_frame, text=f"{exams} bài", font=theme.FONT_BODY, anchor="center", text_color=theme.TEXT_PRIMARY).grid(row=0, column=3, sticky="ew", padx=10, pady=10)
            ctk.CTkLabel(r_frame, text=f"{avg:.2f}", font=theme.FONT_BODY, anchor="center", text_color=theme.TEXT_PRIMARY).grid(row=0, column=4, sticky="ew", padx=10, pady=10)
            ctk.CTkLabel(r_frame, text=f"{max_s:.1f}", font=theme.FONT_TITLE, anchor="e", text_color=theme.CLASSROOM_GREEN).grid(row=0, column=5, sticky="ew", padx=10, pady=10)

    def _create_podium_card(self, parent, entry: Dict[str, Any], rank: int, medal: str, color: str, bg_tint: str):
        card = ctk.CTkFrame(parent, fg_color=bg_tint, corner_radius=12, border_width=1, border_color=color)
        card.pack(side="left", fill="both", expand=True, padx=8)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=16, pady=14)

        # Rank row
        top_row = ctk.CTkFrame(inner, fg_color="transparent")
        top_row.pack(fill="x", pady=(0, 4))
        ctk.CTkLabel(top_row, text=f"HẠNG {rank}", font=theme.FONT_CAPTION_BOLD, text_color=color).pack(side="left")

        # Name
        name = entry.get("displayName") or entry.get("username", "")
        if len(name) > 22:
            name = name[:20] + "..."
        ctk.CTkLabel(inner, text=name, font=theme.FONT_TITLE, text_color=theme.TEXT_PRIMARY, anchor="w").pack(fill="x", pady=(0, 4))

        # Score & exams
        avg = entry.get("averageScore", 0.0)
        max_s = entry.get("highestScore", 0.0)
        ctk.CTkLabel(inner, text=f"Cao nhất: {max_s:.1f}  •  ĐTB: {avg:.1f}", font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_SECONDARY, anchor="w").pack(fill="x")
