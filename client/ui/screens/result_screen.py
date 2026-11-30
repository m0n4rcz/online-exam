"""
Exam Result & Question Review Screen for HUST Exam.
Displays overall score, performance evaluation, and question-by-question review with explanations.
"""

import customtkinter as ctk
from typing import Callable, Dict, Any, List
from client.ui import theme

class ResultScreen(ctk.CTkFrame):
    def __init__(self, master, result_data: Dict[str, Any], on_back: Callable[[], None], **kwargs):
        super().__init__(master, fg_color=theme.BG_COLOR, **kwargs)
        self.result_data = result_data
        self.on_back = on_back
        self._wrap_labels: List[ctk.CTkLabel] = []

        self._build_ui()

    def _on_scroll_resize(self, event):
        w = getattr(event, "width", 760)
        if w <= 160:
            return
        target_w = max(360, w - 90)
        if getattr(self, "_last_wrap_w", None) == target_w:
            return
        self._last_wrap_w = target_w
        for lbl in self._wrap_labels:
            try:
                lbl.configure(wraplength=target_w)
            except Exception:
                pass

    def _build_ui(self):
        # Scrollable container for the whole results page
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=32, pady=20)
        scroll.bind("<Configure>", self._on_scroll_resize, add="+")
        self.scroll = scroll

        # 1. Top Score Card
        score = self.result_data.get("score", 0.0)
        correct = self.result_data.get("correctCount", 0)
        total = self.result_data.get("totalQuestions", 0)
        time_spent = self.result_data.get("timeSpentSeconds", 0)
        title = self.result_data.get("title", "Bài thi")
        test_type = self.result_data.get("testType", "EXAM")

        # Grade banner color based on score
        if score >= 8.0:
            banner_bg = theme.CLASSROOM_GREEN
            eval_text = "XUẤT SẮC"
        elif score >= 5.0:
            banner_bg = theme.GOOGLE_BLUE
            eval_text = "ĐẠT YÊU CẦU"
        else:
            banner_bg = theme.GOOGLE_RED
            eval_text = "CẦN CỐ GẮNG THÊM"

        grade_card = ctk.CTkFrame(scroll, fg_color=theme.SURFACE_COLOR, corner_radius=12, border_width=1, border_color=theme.BORDER_COLOR)
        grade_card.pack(fill="x", pady=(0, 20))

        # Clean Top Strip + Header
        strip = ctk.CTkFrame(grade_card, fg_color=banner_bg, height=6, corner_radius=0)
        strip.pack(fill="x", side="top", padx=1, pady=(1, 0))

        hdr_row = ctk.CTkFrame(grade_card, fg_color="transparent")
        hdr_row.pack(fill="x", padx=24, pady=(16, 0))

        hdr_left = ctk.CTkFrame(hdr_row, fg_color="transparent")
        hdr_left.pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(hdr_left, text="KẾT QUẢ BÀI THI", font=theme.FONT_CAPTION_BOLD, text_color=banner_bg).pack(anchor="w")
        ctk.CTkLabel(hdr_left, text=title, font=theme.FONT_DISPLAY, text_color=theme.TEXT_PRIMARY).pack(anchor="w")

        ctk.CTkButton(
            hdr_row,
            text="Về danh sách phòng",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.GOOGLE_BLUE,
            hover_color=theme.GOOGLE_BLUE_HOVER,
            width=165,
            height=38,
            corner_radius=8,
            command=self.on_back
        ).pack(side="right", padx=(12, 0))

        # Stats row
        stats_frame = ctk.CTkFrame(grade_card, fg_color="transparent")
        stats_frame.pack(fill="x", padx=24, pady=18)

        # Big score display
        score_box = ctk.CTkFrame(stats_frame, fg_color=theme.SURFACE_ALT, corner_radius=10, width=190, height=104)
        score_box.pack(side="left", padx=(0, 24))
        score_box.pack_propagate(False)

        ctk.CTkLabel(score_box, text=f"{score:.1f}", font=theme.FONT_SCORE, text_color=banner_bg).pack(pady=(12, 0))
        ctk.CTkLabel(score_box, text="/ 10.0 ĐIỂM", font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_SECONDARY).pack()

        # Detailed metrics
        metrics = ctk.CTkFrame(stats_frame, fg_color="transparent")
        metrics.pack(side="left", fill="both", expand=True)

        m1 = f"• Đánh giá kết quả: {eval_text}"
        m2 = f"• Số câu trả lời đúng: {correct} / {total} câu ({int(correct/total*100) if total > 0 else 0}%)"
        mins, secs = divmod(time_spent, 60)
        m3 = f"• Thời gian làm bài: {mins:02d} phút {secs:02d} giây"
        m4 = f"• Hình thức thi: {'Luyện tập tự do' if test_type == 'SOLO_PRACTICE' else 'Phòng thi trực tuyến'}"

        for txt in [m1, m2, m3, m4]:
            ctk.CTkLabel(metrics, text=txt, font=theme.FONT_BODY, text_color=theme.TEXT_PRIMARY, anchor="w").pack(anchor="w", pady=2)

        # 2. Detailed Question Review Section
        ctk.CTkLabel(
            scroll,
            text="Chi tiết bài làm và giải thích đáp án",
            font=theme.FONT_TITLE,
            text_color=theme.TEXT_PRIMARY
        ).pack(anchor="w", pady=(0, 14))

        reviews: List[Dict[str, Any]] = self.result_data.get("reviews", [])
        if not reviews:
            ctk.CTkLabel(scroll, text="Không có dữ liệu chi tiết cho bài thi này.", font=theme.FONT_BODY, text_color=theme.TEXT_SECONDARY).pack(anchor="w")

        for rev in reviews:
            q_num = rev.get("questionNumber", 1)
            prompt = rev.get("prompt", "")
            student_choice = rev.get("studentChoice", "")
            correct_choice = rev.get("correctChoice", "")
            is_correct = rev.get("correct", False)
            explanation = rev.get("explanation", "Chưa có lời giải chi tiết.")

            rev_card = ctk.CTkFrame(
                scroll,
                fg_color=theme.SURFACE_COLOR,
                corner_radius=12,
                border_width=1,
                border_color=theme.BORDER_COLOR
            )
            rev_card.pack(fill="x", pady=8)

            r_inner = ctk.CTkFrame(rev_card, fg_color="transparent")
            r_inner.pack(fill="both", expand=True, padx=20, pady=16)

            # Header of question review
            r_top = ctk.CTkFrame(r_inner, fg_color="transparent")
            r_top.pack(fill="x", pady=(0, 8))

            status_icon = "ĐÚNG" if is_correct else "SAI"
            chip_bg = theme.CLASSROOM_GREEN_LIGHT if is_correct else theme.GOOGLE_RED_LIGHT
            chip_fg = theme.CLASSROOM_GREEN if is_correct else theme.GOOGLE_RED

            ctk.CTkLabel(
                r_top,
                text=f"Câu {q_num}",
                font=theme.FONT_BODY_BOLD,
                text_color=theme.TEXT_PRIMARY
            ).pack(side="left", padx=(0, 10))

            ctk.CTkLabel(
                r_top,
                text=status_icon,
                font=theme.FONT_CAPTION_BOLD,
                fg_color=chip_bg,
                text_color=chip_fg,
                corner_radius=6,
                padx=8,
                pady=2
            ).pack(side="left")

            # Prompt
            p_lbl = ctk.CTkLabel(
                r_inner,
                text=prompt,
                font=theme.FONT_BODY_BOLD,
                text_color=theme.TEXT_PRIMARY,
                wraplength=700,
                justify="left",
                anchor="w"
            )
            p_lbl.pack(fill="x", pady=(0, 12))
            self._wrap_labels.append(p_lbl)

            # Choices comparison
            choices_box = ctk.CTkFrame(r_inner, fg_color=theme.SURFACE_ALT, corner_radius=8)
            choices_box.pack(fill="x", pady=(0, 10))

            c_text = f"Lựa chọn của bạn: {student_choice if student_choice else '(Bỏ trống)'}   |   Đáp án chính xác: {correct_choice}"
            ctk.CTkLabel(
                choices_box,
                text=c_text,
                font=theme.FONT_BODY_BOLD,
                text_color=theme.CLASSROOM_GREEN if is_correct else theme.GOOGLE_RED
            ).pack(anchor="w", padx=12, pady=8)

            # Explanation box
            exp_box = ctk.CTkFrame(r_inner, fg_color=theme.GOOGLE_BLUE_LIGHT, corner_radius=8)
            exp_box.pack(fill="x")

            e_lbl = ctk.CTkLabel(
                exp_box,
                text=f"Giải thích: {explanation}",
                font=theme.FONT_BODY,
                text_color=theme.TEXT_PRIMARY,
                wraplength=680,
                justify="left",
                anchor="w"
            )
            e_lbl.pack(fill="x", padx=12, pady=10)
            self._wrap_labels.append(e_lbl)
