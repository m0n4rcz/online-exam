"""
Question Navigation Palette Component for the Exam Screen.
Shows numbered chips for every question in the exam, reflecting answered/unanswered
and currently selected state with theme colors.
"""

import customtkinter as ctk
from typing import Callable, Dict, List
from client.ui import theme

class QuestionNavPalette(ctk.CTkFrame):
    def __init__(self, master, total_questions: int, on_select: Callable[[int], None], **kwargs):
        super().__init__(master, fg_color=theme.SURFACE_COLOR, corner_radius=12, border_width=1, border_color=theme.BORDER_COLOR, **kwargs)
        self.total_questions = total_questions
        self.on_select = on_select
        self.current_index = 0
        self.answers: Dict[int, str] = {}
        self.buttons: List[ctk.CTkButton] = []
        
        self._build_ui()

    def _build_ui(self):
        # Header
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", padx=14, pady=(12, 8))
        
        ctk.CTkLabel(
            hdr,
            text="Danh sách câu hỏi",
            font=theme.FONT_TITLE,
            text_color=theme.TEXT_PRIMARY
        ).pack(anchor="w")

        self.summary_label = ctk.CTkLabel(
            hdr,
            text=f"Đã trả lời: 0 / {self.total_questions}",
            font=theme.FONT_CAPTION,
            text_color=theme.TEXT_SECONDARY
        )
        self.summary_label.pack(anchor="w", pady=(2, 0))

        # Buttons grid container with scrollbar
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", height=320)
        self.scroll.pack(fill="both", expand=True, padx=8, pady=4)

        # 4 columns grid
        cols = 4
        for i in range(self.total_questions):
            r = i // cols
            c = i % cols
            btn = ctk.CTkButton(
                self.scroll,
                text=str(i + 1),
                font=theme.FONT_BODY_BOLD,
                width=44,
                height=40,
                corner_radius=8,
                fg_color=theme.SURFACE_ALT,
                text_color=theme.TEXT_PRIMARY[0],
                hover_color=theme.GOOGLE_BLUE_LIGHT,
                command=lambda idx=i: self._on_btn_click(idx)
            )
            btn.grid(row=r, column=c, padx=4, pady=4, sticky="nsew")
            self.buttons.append(btn)

        for col_idx in range(cols):
            self.scroll.grid_columnconfigure(col_idx, weight=1)

        self._refresh_styles()

    def _on_btn_click(self, idx: int):
        self.current_index = idx
        self._refresh_styles()
        self.on_select(idx)

    def set_current_question(self, idx: int):
        self.current_index = idx
        self._refresh_styles()

    def record_answer(self, q_idx: int, choice: str):
        self.answers[q_idx] = choice
        self.summary_label.configure(text=f"Đã trả lời: {len(self.answers)} / {self.total_questions}")
        self._refresh_styles()

    def _refresh_styles(self):
        for i, btn in enumerate(self.buttons):
            is_cur = (i == self.current_index)
            is_ans = (i in self.answers and bool(self.answers[i]))

            if is_cur:
                # Active question: Google Blue
                btn.configure(
                    fg_color=theme.GOOGLE_BLUE,
                    text_color="#ffffff",
                    border_width=2,
                    border_color=theme.GOOGLE_BLUE_HOVER
                )
            elif is_ans:
                # Answered question: Classroom Green
                btn.configure(
                    fg_color=theme.CLASSROOM_GREEN,
                    text_color="#ffffff",
                    border_width=0
                )
            else:
                # Unanswered: Neutral surface
                btn.configure(
                    fg_color=theme.SURFACE_ALT,
                    text_color=theme.TEXT_PRIMARY[0],
                    border_width=0
                )
