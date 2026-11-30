"""
Student Grades, Analytics & History Screen for HUST Exam.
Features overall performance summary cards, score trend chart (Matplotlib),
and detailed past exam history (OP_USER_STATS_REQ & OP_USER_HISTORY_REQ).
"""

import threading
import datetime
import customtkinter as ctk
from typing import Dict, Any, List, Optional
from client.network.client import NetworkClient
from client.ui import theme
from client.ui.components.toast import show_toast

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

class GradesScreen(ctk.CTkFrame):
    def __init__(self, master, network: NetworkClient, **kwargs):
        super().__init__(master, fg_color=theme.BG_COLOR, **kwargs)
        self.network = network
        self.stats: Dict[str, Any] = {}
        self.history: List[Dict[str, Any]] = []

        self._build_ui()

    def _build_ui(self):
        # Top Header
        top_bar = ctk.CTkFrame(self, fg_color=theme.SURFACE_COLOR, height=64, corner_radius=0, border_width=1, border_color=theme.BORDER_COLOR)
        top_bar.pack(fill="x", side="top")
        top_bar.pack_propagate(False)

        inner = ctk.CTkFrame(top_bar, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=24, pady=12)

        ctk.CTkLabel(
            inner,
            text="Kết quả & Tiến độ học tập",
            font=theme.FONT_TITLE,
            text_color=theme.TEXT_PRIMARY
        ).pack(side="left")

        refresh_btn = ctk.CTkButton(
            inner,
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
        refresh_btn.pack(side="right")

        # Scrollable container for stats + chart + history table
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.pack(fill="both", expand=True, padx=24, pady=16)

        # 1. Metric Cards Row
        self.cards_row = ctk.CTkFrame(self.scroll, fg_color="transparent")
        self.cards_row.pack(fill="x", pady=(0, 20))

        self.card_total = self._create_stat_card(self.cards_row, "Tổng số bài thi", "0", "bài", theme.GOOGLE_BLUE)
        self.card_avg = self._create_stat_card(self.cards_row, "Điểm trung bình", "0.0", "/ 10.0", theme.CLASSROOM_GREEN)
        self.card_max = self._create_stat_card(self.cards_row, "Điểm cao nhất", "0.0", "/ 10.0", theme.GOOGLE_YELLOW)
        self.card_acc = self._create_stat_card(self.cards_row, "Độ chính xác", "0%", "tổng thể", theme.GOOGLE_PURPLE)

        # 2. Score Trend Chart Card
        self.chart_card = ctk.CTkFrame(self.scroll, fg_color=theme.SURFACE_COLOR, corner_radius=12, border_width=1, border_color=theme.BORDER_COLOR)
        self.chart_card.pack(fill="x", pady=(0, 24))

        chart_hdr = ctk.CTkFrame(self.chart_card, fg_color="transparent")
        chart_hdr.pack(fill="x", padx=20, pady=(16, 8))
        ctk.CTkLabel(chart_hdr, text="Xu hướng điểm số (10 bài thi gần nhất)", font=theme.FONT_TITLE, text_color=theme.TEXT_PRIMARY).pack(anchor="w")

        self.chart_container = ctk.CTkFrame(self.chart_card, fg_color="transparent", height=240)
        self.chart_container.pack(fill="x", padx=16, pady=(0, 16))

        # 3. History Table Section
        hist_sec = ctk.CTkFrame(self.scroll, fg_color=theme.SURFACE_COLOR, corner_radius=12, border_width=1, border_color=theme.BORDER_COLOR)
        hist_sec.pack(fill="x", pady=(0, 20))

        hist_hdr = ctk.CTkFrame(hist_sec, fg_color="transparent")
        hist_hdr.pack(fill="x", padx=20, pady=16)
        ctk.CTkLabel(hist_hdr, text="Lịch sử bài thi", font=theme.FONT_TITLE, text_color=theme.TEXT_PRIMARY).pack(anchor="w")

        self.hist_container = ctk.CTkFrame(hist_sec, fg_color="transparent")
        self.hist_container.pack(fill="x", padx=16, pady=(0, 16))

    def _create_stat_card(self, parent, title: str, value: str, sub: str, accent_color: str) -> Dict[str, Any]:
        frame = ctk.CTkFrame(parent, fg_color=theme.SURFACE_COLOR, corner_radius=12, border_width=1, border_color=theme.BORDER_COLOR, height=100)
        frame.pack(side="left", fill="both", expand=True, padx=6)
        frame.pack_propagate(False)

        inner = ctk.CTkFrame(frame, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=16, pady=12)

        ctk.CTkLabel(inner, text=title, font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_SECONDARY).pack(anchor="w")
        
        row = ctk.CTkFrame(inner, fg_color="transparent")
        row.pack(anchor="w", pady=(2, 0))

        val_lbl = ctk.CTkLabel(row, text=value, font=theme.FONT_DISPLAY, text_color=accent_color)
        val_lbl.pack(side="left", padx=(0, 6))

        sub_lbl = ctk.CTkLabel(row, text=sub, font=theme.FONT_CAPTION, text_color=theme.TEXT_MUTED)
        sub_lbl.pack(side="left", pady=(8, 0))

        return {"frame": frame, "val": val_lbl, "sub": sub_lbl}

    def refresh_data(self):
        threading.Thread(target=self._fetch_stats_and_history, daemon=True).start()

    def _fetch_stats_and_history(self):
        try:
            stats = self.network.get_user_stats()
            history = self.network.get_user_history()
            self.after(0, lambda s=stats, h=history: self._render_all(s, h))
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda msg=err_msg: show_toast(self, f"Không thể tải dữ liệu điểm số: {msg}"))

    def _render_all(self, stats: Dict[str, Any], history: List[Dict[str, Any]]):
        self.stats = stats
        self.history = history

        # 1. Update Cards
        tot = stats.get("totalExamsTaken", 0)
        avg = stats.get("averageScore", 0.0)
        max_s = stats.get("highestScore", 0.0)
        acc = stats.get("overallAccuracyPercentage", 0.0)

        self.card_total["val"].configure(text=str(tot))
        self.card_avg["val"].configure(text=f"{avg:.1f}")
        self.card_max["val"].configure(text=f"{max_s:.1f}")
        self.card_acc["val"].configure(text=f"{acc:.0f}%")

        # 2. Update Chart
        for w in self.chart_container.winfo_children():
            w.destroy()

        trend: List[Dict[str, Any]] = stats.get("scoreTrend", [])
        fig = Figure(figsize=(8, 2.8), dpi=100)
        ax = fig.add_subplot(111)

        # Style chart with clean academic look
        fig.patch.set_facecolor('#ffffff')
        ax.set_facecolor('#f8f9fa')

        if trend:
            labels = [p.get("testLabel", f"#{i+1}")[:10] for i, p in enumerate(trend)]
            scores = [p.get("score", 0.0) for p in trend]
            x = range(1, len(scores) + 1)

            ax.plot(x, scores, marker='o', color='#1a73e8', linewidth=2.5, markersize=6, label='Điểm số (/10)')
            ax.fill_between(x, scores, color='#e8f0fe', alpha=0.6)
            ax.set_ylim(0, 10.5)
            ax.set_xticks(list(x))
            ax.set_xticklabels([f"Bài {i}" for i in x], fontsize=9)
            ax.set_ylabel("Điểm số", fontsize=9, color='#5f6368')
            ax.grid(True, linestyle='--', alpha=0.4, color='#dadce0')
            ax.legend(loc='upper left', frameon=False, fontsize=9)
        else:
            ax.text(0.5, 0.5, "Chưa có đủ dữ liệu bài thi để vẽ biểu đồ", horizontalalignment='center', verticalalignment='center', transform=ax.transAxes, color='#5f6368', fontsize=11)
            ax.set_xticks([])
            ax.set_yticks([])

        for spine in ax.spines.values():
            spine.set_color('#dadce0')

        fig.tight_layout()
        canvas = FigureCanvasTkAgg(fig, master=self.chart_container)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)

        # 3. Update History Table
        for w in self.hist_container.winfo_children():
            w.destroy()

        if not history:
            ctk.CTkLabel(self.hist_container, text="Chưa có bài thi nào được ghi nhận.", font=theme.FONT_BODY, text_color=theme.TEXT_SECONDARY).pack(pady=12)
            return

        # Table Header (aligned grid columns)
        col_specs = [
            (0, 130, 0),
            (1, 180, 2),
            (2, 95, 0),
            (3, 120, 1),
            (4, 100, 0),
            (5, 70, 0),
        ]

        h_row = ctk.CTkFrame(self.hist_container, fg_color=theme.SURFACE_ALT, corner_radius=6)
        h_row.pack(fill="x", pady=(0, 6))
        for col, min_w, wt in col_specs:
            h_row.grid_columnconfigure(col, minsize=min_w, weight=wt)

        headers = [
            ("Thời gian", "w"),
            ("Tên bài thi", "w"),
            ("Hình thức", "w"),
            ("Chủ đề", "w"),
            ("Đúng / Tổng", "w"),
            ("Điểm", "e"),
        ]
        for col, (text, anchor) in enumerate(headers):
            ctk.CTkLabel(
                h_row, text=text, font=theme.FONT_CAPTION_BOLD,
                text_color=theme.TEXT_SECONDARY, anchor=anchor
            ).grid(row=0, column=col, sticky="ew", padx=10, pady=8)

        for rec in history:
            r_frame = ctk.CTkFrame(self.hist_container, fg_color=theme.SURFACE_COLOR, corner_radius=6, border_width=1, border_color=theme.BORDER_SUBTLE)
            r_frame.pack(fill="x", pady=2)
            for col, min_w, wt in col_specs:
                r_frame.grid_columnconfigure(col, minsize=min_w, weight=wt)

            taken_ts = rec.get("takenAt", 0)
            date_str = datetime.datetime.fromtimestamp(taken_ts / 1000).strftime("%d/%m/%Y %H:%M") if taken_ts > 0 else "-"
            t_str = rec.get("title", "Bài kiểm tra")
            if len(t_str) > 28: t_str = t_str[:26] + "..."
            t_type = "Tự luyện" if rec.get("testType") == "SOLO_PRACTICE" else "Phòng thi"
            topic_str = rec.get("topic", "ALL")
            c_cnt = rec.get("correctCount", 0)
            t_cnt = rec.get("totalQuestions", 0)
            sc = rec.get("score", 0.0)
            sc_color = theme.CLASSROOM_GREEN if sc >= 8.0 else (theme.GOOGLE_BLUE if sc >= 5.0 else theme.GOOGLE_RED)

            ctk.CTkLabel(r_frame, text=date_str, font=theme.FONT_CAPTION, anchor="w", text_color=theme.TEXT_SECONDARY).grid(row=0, column=0, sticky="ew", padx=10, pady=10)
            ctk.CTkLabel(r_frame, text=t_str, font=theme.FONT_BODY_BOLD, anchor="w", text_color=theme.TEXT_PRIMARY).grid(row=0, column=1, sticky="ew", padx=10, pady=10)
            ctk.CTkLabel(r_frame, text=t_type, font=theme.FONT_CAPTION, anchor="w", text_color=theme.TEXT_SECONDARY).grid(row=0, column=2, sticky="ew", padx=10, pady=10)
            ctk.CTkLabel(r_frame, text=topic_str, font=theme.FONT_CAPTION, anchor="w", text_color=theme.TEXT_SECONDARY).grid(row=0, column=3, sticky="ew", padx=10, pady=10)
            ctk.CTkLabel(r_frame, text=f"{c_cnt} / {t_cnt}", font=theme.FONT_BODY, anchor="w", text_color=theme.TEXT_PRIMARY).grid(row=0, column=4, sticky="ew", padx=10, pady=10)
            ctk.CTkLabel(r_frame, text=f"{sc:.1f}", font=theme.FONT_TITLE, anchor="e", text_color=sc_color).grid(row=0, column=5, sticky="ew", padx=10, pady=10)
