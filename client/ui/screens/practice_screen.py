"""
Solo Practice / Self-Study Screen for HUST Exam.
Configures topic, difficulty, and question count, then requests practice questions (OP_PRACTICE_REQ).
"""

import threading
import customtkinter as ctk
from typing import Callable, Dict, Any
from client.network.client import NetworkClient
from client.ui import theme
from client.ui.components.toast import show_toast

class PracticeScreen(ctk.CTkFrame):
    def __init__(self, master, network: NetworkClient, on_start_practice: Callable[[Dict[str, Any]], None], **kwargs):
        super().__init__(master, fg_color=theme.BG_COLOR, **kwargs)
        self.network = network
        self.on_start_practice = on_start_practice

        self._build_ui()

    def _build_ui(self):
        container = ctk.CTkFrame(
            self,
            fg_color=theme.SURFACE_COLOR,
            corner_radius=16,
            border_width=1,
            border_color=theme.BORDER_COLOR,
            width=540
        )
        container.place(relx=0.5, rely=0.5, anchor="center")

        content = ctk.CTkFrame(container, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=36, pady=32)

        # Header banner
        ctk.CTkLabel(
            content,
            text="Tự luyện tập kiến thức",
            font=theme.FONT_DISPLAY,
            text_color=theme.TEXT_PRIMARY
        ).pack(anchor="w", pady=(0, 4))

        ctk.CTkLabel(
            content,
            text="Chọn chủ đề và mức độ khó để hệ thống tạo đề thi tự luyện ngẫu nhiên cho bạn.",
            font=theme.FONT_BODY,
            text_color=theme.TEXT_SECONDARY,
            wraplength=460,
            justify="left"
        ).pack(anchor="w", pady=(0, 20))

        # Topic
        ctk.CTkLabel(content, text="Chủ đề môn học", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.topic_combo = ctk.CTkComboBox(
            content,
            values=["ALL", "Computer Networking", "Database Systems", "Operating Systems", "Data Structures & Algorithms", "Java Core"],
            height=40,
            font=theme.FONT_BODY
        )
        self.topic_combo.set("ALL")
        self.topic_combo.pack(fill="x", pady=(4, 16))

        # Difficulty
        ctk.CTkLabel(content, text="Mức độ khó", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.diff_combo = ctk.CTkComboBox(
            content,
            values=["ALL", "EASY", "MEDIUM", "HARD"],
            height=40,
            font=theme.FONT_BODY
        )
        self.diff_combo.set("ALL")
        self.diff_combo.pack(fill="x", pady=(4, 16))

        # Question count & duration (row)
        row = ctk.CTkFrame(content, fg_color="transparent")
        row.pack(fill="x", pady=(0, 20))

        col_q = ctk.CTkFrame(row, fg_color="transparent")
        col_q.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkLabel(col_q, text="Số lượng câu hỏi", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.q_combo = ctk.CTkComboBox(col_q, values=["3", "5", "10", "15", "20"], height=40, font=theme.FONT_BODY)
        self.q_combo.set("5")
        self.q_combo.pack(fill="x", pady=(4, 0))

        col_dur = ctk.CTkFrame(row, fg_color="transparent")
        col_dur.pack(side="left", fill="x", expand=True, padx=(8, 0))
        ctk.CTkLabel(col_dur, text="Thời gian (phút)", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.dur_combo = ctk.CTkComboBox(col_dur, values=["3", "5", "10", "15", "20"], height=40, font=theme.FONT_BODY)
        self.dur_combo.set("5")
        self.dur_combo.pack(fill="x", pady=(4, 0))

        # Submit button
        self.start_btn = ctk.CTkButton(
            content,
            text="Bắt đầu làm bài tự luyện",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.CLASSROOM_GREEN,
            hover_color=theme.CLASSROOM_GREEN_HOVER,
            height=44,
            corner_radius=8,
            command=self._on_start
        )
        self.start_btn.pack(fill="x", pady=(8, 0))

    def _on_start(self):
        topic = self.topic_combo.get()
        diff = self.diff_combo.get()
        try:
            q_cnt = int(self.q_combo.get())
            dur = int(self.dur_combo.get())
        except ValueError:
            show_toast(self, "Số câu hỏi và thời gian không hợp lệ!")
            return

        self.start_btn.configure(state="disabled", text="Đang tạo đề thi...")
        show_toast(self, "Đang tạo đề thi từ ngân hàng câu hỏi...")

        threading.Thread(target=self._async_request_practice, args=(topic, diff, q_cnt, dur), daemon=True).start()

    def _async_request_practice(self, topic: str, diff: str, q_cnt: int, dur: int):
        try:
            res = self.network.request_practice(topic, diff, q_cnt, dur)
            qs = res.get("questions", [])
            if not qs:
                self.after(0, lambda: self._show_error("Không tìm thấy câu hỏi phù hợp với tiêu chí đã chọn!"))
                return

            self.after(0, lambda r=res: self._on_success(r))
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda msg=err_msg: self._show_error(msg))

    def _show_error(self, err: str):
        self.start_btn.configure(state="normal", text="Bắt đầu làm bài tự luyện")
        show_toast(self, f"Lỗi: {err}")

    def _on_success(self, res: Dict[str, Any]):
        self.start_btn.configure(state="normal", text="Bắt đầu làm bài tự luyện")
        self.on_start_practice(res)
