"""
Live Exam Screen for HUST Exam.
Manages the exam session, live question navigation, real-time answer sync (OP_SUBMIT_ANSWER_REQ),
synchronized countdown timer (OP_EVENT_EXAM_TICK), classmate notifications (OP_EVENT_PARTICIPANT_SUBMITTED),
and final submission (OP_SUBMIT_EXAM_REQ -> OP_EXAM_RESULT_RES).
"""

import threading
import time
import customtkinter as ctk
from typing import Callable, Dict, Any, List, Optional
from client.network.client import NetworkClient
from client.network.protocol import (
    OP_EVENT_EXAM_TICK, OP_EVENT_PARTICIPANT_SUBMITTED, OP_EVENT_EXAM_ENDED,
    OP_EXAM_RESULT_RES, OP_EVENT_CHEAT_ALERT
)
from client.ui import theme
from client.ui.components.question_nav import QuestionNavPalette
from client.ui.components.dialogs import ConfirmDialog
from client.ui.components.toast import show_toast

class ExamScreen(ctk.CTkFrame):
    def __init__(self, master, network: NetworkClient, exam_data: Dict[str, Any], 
                 is_practice: bool, on_finish: Callable[[Dict[str, Any]], None], **kwargs):
        super().__init__(master, fg_color=theme.BG_COLOR, **kwargs)
        self.network = network
        self.exam_data = exam_data
        self.is_practice = is_practice
        self.on_finish = on_finish

        self.questions: List[Dict[str, Any]] = exam_data.get("questions", [])
        self.total_q = len(self.questions)
        self.current_idx = 0
        self.selected_answers: Dict[int, str] = {}  # q_idx -> "A"|"B"|"C"|"D"

        # Timing & Anti-cheat state
        self.duration_seconds = exam_data.get("durationSeconds", 600)
        self.seconds_remaining = exam_data.get("secondsRemaining", self.duration_seconds)
        self.start_time = time.time()
        self.is_submitted = False
        self._destroyed = False
        self._reconnecting = False
        self._dialog_open = False
        host_user = (exam_data.get("hostUsername") or "").lower()
        curr_user = (network.current_user.get("username") or "").lower() if network.current_user else ""
        self.is_host = bool(not is_practice and host_user and host_user == curr_user)
        self.cheat_warnings = int(exam_data.get("cheatWarnings", 0) or 0)
        self.proctor_alert_count = 0
        self.max_cheat_warnings = 3
        self._last_focus_loss = 0.0
        self._last_cheat_event = 0.0
        self._focus_bind_id = None
        self._unmap_bind_id = None
        self._copy_bind_ids = []

        self._build_ui()
        self._restore_saved_answers()
        self._register_network_events()
        self._display_question(0)
        self._update_timer_ui(self.seconds_remaining)

        # For practice mode, run a local timer
        if self.is_practice:
            self._start_local_timer()

    def _restore_saved_answers(self):
        saved = self.exam_data.get("savedAnswers") or {}
        if not isinstance(saved, dict):
            return
        for idx, q in enumerate(self.questions):
            qid_str = str(q.get("id", ""))
            choice = saved.get(qid_str)
            if choice:
                self.selected_answers[idx] = choice
                self.palette.record_answer(idx, choice)

    def _register_network_events(self):
        if not self.is_practice:
            self.network.add_listener(OP_EVENT_EXAM_TICK, self._on_exam_tick)
            self.network.add_listener(OP_EVENT_PARTICIPANT_SUBMITTED, self._on_participant_submitted)
            self.network.add_listener(OP_EVENT_EXAM_ENDED, self._on_exam_ended)
            self.network.add_listener(OP_EVENT_CHEAT_ALERT, self._on_cheat_alert_event)
            self.network.add_listener(OP_EXAM_RESULT_RES, self._on_server_pushed_result)
            self.network.add_connection_listener(self._on_exam_connection_change)
            if not self.is_host:
                top = self.winfo_toplevel()
                self._focus_bind_id = top.bind("<FocusOut>", self._on_window_focus_out, add="+")
                self._unmap_bind_id = top.bind("<Unmap>", self._on_window_minimized, add="+")
                blocked_seqs = [
                    "<Control-c>", "<Control-C>",
                    "<Control-v>", "<Control-V>",
                    "<Control-x>", "<Control-X>",
                    "<Control-a>", "<Control-A>",
                    "<Print>",
                ]
                self._copy_bind_ids = [
                    (seq, top.bind(seq, lambda e, s=seq: self._on_blocked_shortcut(s), add="+"))
                    for seq in blocked_seqs
                ]
                self._copy_bind_ids.append(
                    ("<Button-3>", top.bind("<Button-3>", lambda e: "break", add="+"))
                )

    def cleanup(self):
        self._destroyed = True
        if not self.is_practice:
            self.network.remove_listener(OP_EVENT_EXAM_TICK, self._on_exam_tick)
            self.network.remove_listener(OP_EVENT_PARTICIPANT_SUBMITTED, self._on_participant_submitted)
            self.network.remove_listener(OP_EVENT_EXAM_ENDED, self._on_exam_ended)
            self.network.remove_listener(OP_EVENT_CHEAT_ALERT, self._on_cheat_alert_event)
            self.network.remove_listener(OP_EXAM_RESULT_RES, self._on_server_pushed_result)
            self.network.remove_connection_listener(self._on_exam_connection_change)
            try:
                top = self.winfo_toplevel()
                if self._focus_bind_id:
                    top.unbind("<FocusOut>", self._focus_bind_id)
                    self._focus_bind_id = None
                if self._unmap_bind_id:
                    top.unbind("<Unmap>", self._unmap_bind_id)
                    self._unmap_bind_id = None
                for seq, bid in self._copy_bind_ids:
                    top.unbind(seq, bid)
                self._copy_bind_ids = []
            except Exception:
                pass

    def _on_exam_connection_change(self, is_connected: bool, message: str):
        if self.is_practice or self.is_submitted or self._destroyed:
            return
        if not is_connected and not self._reconnecting:
            self._reconnecting = True
            self.progress_lbl.configure(text="Mất kết nối! Đang giữ bài và tự động kết nối lại...")
            threading.Thread(target=self._auto_reconnect_worker, daemon=True).start()

    def _auto_reconnect_worker(self):
        room_code = self.exam_data.get("roomCode") or self.network.current_room_code
        for attempt in range(15):
            if self._destroyed or self.is_submitted:
                return
            time.sleep(2.0)
            if self._destroyed or self.is_submitted:
                return
            if self.network.connect(self.network.server_host, self.network.server_port, timeout=3.0):
                try:
                    res = self.network.reconnect_session(room_code)
                    if res.get("reconnectedToRoom"):
                        # Sync any answers selected while offline
                        for idx, choice in list(self.selected_answers.items()):
                            if idx < len(self.questions):
                                q_id = self.questions[idx].get("id", 0)
                                self.network.submit_answer(q_id, choice)
                        self.after(0, lambda r=res: self._on_reconnect_success(r))
                        return
                    elif res.get("alreadySubmitted") or res.get("roomStatus") == "FINISHED":
                        self.after(0, self._on_reconnect_exam_ended)
                        return
                except Exception:
                    pass
        self.after(0, self._on_reconnect_failed)

    def _on_reconnect_success(self, res: Dict[str, Any]):
        self._reconnecting = False
        if self._destroyed:
            return
        if "secondsRemaining" in res:
            self.seconds_remaining = res["secondsRemaining"]
            self._update_timer_ui(self.seconds_remaining)
        if "cheatWarnings" in res:
            self.cheat_warnings = int(res["cheatWarnings"] or 0)
            self._refresh_cheat_badge()
        self.progress_lbl.configure(text=f"Câu {self.current_idx + 1} / {self.total_q}")
        show_toast(self, "Đã khôi phục kết nối và đồng bộ bài làm!")

    def _on_reconnect_exam_ended(self):
        self._reconnecting = False
        if self._destroyed:
            return
        show_toast(self, "Bài thi đã kết thúc hoặc đã được tự động chấm điểm.")

    def _on_reconnect_failed(self):
        self._reconnecting = False
        if not self._destroyed:
            self.progress_lbl.configure(text="Không thể tự kết nối lại. Vui lòng đăng nhập lại để tiếp tục.")

    def _report_cheat_event(self, reason: str, cooldown: float = 2.0):
        if self.is_practice or self.is_submitted or self.is_host or self._destroyed or self._dialog_open:
            return
        now = time.time()
        if now - self._last_cheat_event < cooldown:
            return
        self._last_cheat_event = now
        threading.Thread(
            target=self.network.send_cheat_alert,
            args=(reason, self.cheat_warnings + 1),
            daemon=True
        ).start()

    def _on_blocked_shortcut(self, seq: str):
        self._report_cheat_event(f"SHORTCUT_BLOCKED:{seq}", cooldown=3.0)
        return "break"

    def _on_window_minimized(self, event):
        if self.is_practice or self.is_submitted or self.is_host or self._destroyed or self._dialog_open:
            return
        try:
            top = self.winfo_toplevel()
            if event.widget is not top:
                return
        except Exception:
            return
        self._report_cheat_event("WINDOW_MINIMIZED", cooldown=2.0)

    def _on_window_focus_out(self, event):
        if self.is_practice or self.is_submitted or self.is_host or self._destroyed or self._dialog_open:
            return
        try:
            top = self.winfo_toplevel()
            if event.widget is not top:
                return
        except Exception:
            return
        # Debounce 150ms to avoid false positives from X11/Wayland modal dialog transitions
        self.after(150, self._verify_focus_still_lost)

    def _verify_focus_still_lost(self):
        if self.is_practice or self.is_submitted or self.is_host or self._destroyed or self._dialog_open:
            return
        try:
            top = self.winfo_toplevel()
            if top.focus_displayof() is not None:
                return
        except Exception:
            return
        now = time.time()
        if now - self._last_focus_loss < 2.0:
            return
        self._last_focus_loss = now
        self._report_cheat_event("WINDOW_FOCUS_LOST", cooldown=1.5)

    def _on_cheat_alert_event(self, data: Dict[str, Any]):
        if self._destroyed or not isinstance(data, dict):
            return
        target_user = (data.get("username") or "").lower()
        curr_user = (self.network.current_user.get("username") or "").lower() if self.network.current_user else ""
        count = int(data.get("warningCount", 0) or 0)
        max_w = int(data.get("maxWarnings", self.max_cheat_warnings) or self.max_cheat_warnings)
        reason = data.get("reason", "WINDOW_FOCUS_LOST")
        d_name = data.get("displayName") or data.get("username", "Thí sinh")

        if target_user == curr_user and not self.is_host:
            self.cheat_warnings = count
            self._refresh_cheat_badge()
            if not data.get("autoSubmitted"):
                show_toast(self, f"Cảnh báo gian lận ({reason}) - lần {count}/{max_w}!")
        elif self.is_host or ((self.network.current_user or {}).get("role") or "").upper() == "ADMIN":
            self.proctor_alert_count += 1
            self._refresh_cheat_badge()
            suffix = " → ĐÃ THU BÀI" if data.get("autoSubmitted") else ""
            show_toast(self, f"⚠ [Giám sát] {d_name}: {reason} ({count}/{max_w}){suffix}")

    def _on_server_pushed_result(self, data: Dict[str, Any]):
        if self._destroyed or self.is_submitted:
            return
        if isinstance(data, dict) and data.get("autoSubmittedByCheat"):
            self.is_submitted = True
            show_toast(self, "Đã tự động nộp bài do vượt quá số lần cảnh báo gian lận!")
            self.cleanup()
            self.on_finish(data)

    def _refresh_cheat_badge(self):
        if not hasattr(self, "cheat_badge"):
            return
        if self.is_host:
            self.cheat_badge.configure(
                text=f"Giám sát: {self.proctor_alert_count} cảnh báo",
                fg_color=theme.GOOGLE_RED_LIGHT if self.proctor_alert_count > 0 else theme.SURFACE_ALT,
                text_color=theme.GOOGLE_RED if self.proctor_alert_count > 0 else theme.TEXT_SECONDARY,
            )
            self.cheat_badge.pack(side="left", padx=(0, 10))
        elif not self.is_practice and self.cheat_warnings > 0:
            self.cheat_badge.configure(
                text=f"⚠ Cảnh báo: {self.cheat_warnings}/{self.max_cheat_warnings}",
                fg_color=theme.GOOGLE_RED_LIGHT,
                text_color=theme.GOOGLE_RED,
            )
            self.cheat_badge.pack(side="left", padx=(0, 10))
        else:
            self.cheat_badge.pack_forget()

    def _build_ui(self):
        # 1. Top Exam Bar
        top_bar = ctk.CTkFrame(self, fg_color=theme.SURFACE_COLOR, height=68, corner_radius=0, border_width=1, border_color=theme.BORDER_COLOR)
        top_bar.pack(fill="x", side="top")
        top_bar.pack_propagate(False)

        top_inner = ctk.CTkFrame(top_bar, fg_color="transparent")
        top_inner.pack(fill="both", expand=True, padx=24, pady=10)

        # Title / Mode
        title_box = ctk.CTkFrame(top_inner, fg_color="transparent")
        title_box.pack(side="left")

        mode_text = "Luyện tập tự do" if self.is_practice else f"Phòng thi trực tuyến: {self.exam_data.get('roomCode', '')}"
        ctk.CTkLabel(title_box, text=mode_text, font=theme.FONT_TITLE, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        
        self.progress_lbl = ctk.CTkLabel(title_box, text=f"Câu 1 / {self.total_q}", font=theme.FONT_CAPTION, text_color=theme.TEXT_SECONDARY)
        self.progress_lbl.pack(anchor="w")

        # Timer & Submit Button (Right)
        right_box = ctk.CTkFrame(top_inner, fg_color="transparent")
        right_box.pack(side="right")

        # Anti-cheat / Proctor Badge
        self.cheat_badge = ctk.CTkLabel(
            right_box,
            text="",
            font=theme.FONT_CAPTION_BOLD,
            corner_radius=8,
            padx=10,
            pady=6,
        )
        self._refresh_cheat_badge()

        # Digital Countdown Badge
        self.timer_frame = ctk.CTkFrame(right_box, fg_color=theme.SURFACE_ALT, corner_radius=10, height=42)
        self.timer_frame.pack(side="left", padx=(0, 14))

        self.timer_icon = ctk.CTkLabel(self.timer_frame, text="Còn lại:", font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_SECONDARY)
        self.timer_icon.pack(side="left", padx=(12, 6))

        self.timer_lbl = ctk.CTkLabel(
            self.timer_frame,
            text=self._format_time(self.seconds_remaining),
            font=theme.FONT_TIMER,
            text_color=theme.TEXT_PRIMARY
        )
        self.timer_lbl.pack(side="left", padx=(0, 14), pady=6)

        # Host End Exam Button (only for host in multiplayer mode)
        host_user = (self.exam_data.get("hostUsername") or "").lower()
        curr_user = (self.network.current_user.get("username") or "").lower() if self.network.current_user else ""
        if not self.is_practice and host_user and host_user == curr_user:
            self.end_room_btn = ctk.CTkButton(
                right_box,
                text="Kết thúc phòng",
                font=theme.FONT_BODY_BOLD,
                fg_color=theme.GOOGLE_RED,
                hover_color=theme.GOOGLE_RED_HOVER,
                height=40,
                corner_radius=8,
                command=self._confirm_host_end_exam
            )
            self.end_room_btn.pack(side="left", padx=(0, 10))

        # Submit Exam Button
        self.submit_btn = ctk.CTkButton(
            right_box,
            text="Nộp bài thi",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.GOOGLE_BLUE,
            hover_color=theme.GOOGLE_BLUE_HOVER,
            height=40,
            corner_radius=8,
            command=self._confirm_submission
        )
        self.submit_btn.pack(side="left")

        # 2. Split Body (Question Nav Palette on Left, Question Form on Right)
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=24, pady=16)

        # Left: Question Navigator
        self.palette = QuestionNavPalette(body, total_questions=self.total_q, on_select=self._on_nav_select, width=260)
        self.palette.pack(side="left", fill="y", padx=(0, 16))

        # Right: Question Content & Options Card
        self.q_card = ctk.CTkFrame(body, fg_color=theme.SURFACE_COLOR, corner_radius=12, border_width=1, border_color=theme.BORDER_COLOR)
        self.q_card.pack(side="left", fill="both", expand=True)

        # Inner scroll for question
        self.q_scroll = ctk.CTkScrollableFrame(self.q_card, fg_color="transparent")
        self.q_scroll.pack(fill="both", expand=True, padx=24, pady=20)
        self.q_scroll.bind("<Configure>", self._on_question_area_resize, add="+")

        # Question Header (Badges)
        badge_box = ctk.CTkFrame(self.q_scroll, fg_color="transparent")
        badge_box.pack(fill="x", pady=(0, 12))

        self.q_num_badge = ctk.CTkLabel(
            badge_box,
            text="Câu 1",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.GOOGLE_BLUE_LIGHT,
            text_color=theme.GOOGLE_BLUE,
            corner_radius=8,
            padx=10,
            pady=4
        )
        self.q_num_badge.pack(side="left", padx=(0, 8))

        self.cat_badge = ctk.CTkLabel(
            badge_box,
            text="NETWORKING",
            font=theme.FONT_CAPTION_BOLD,
            fg_color=theme.SURFACE_ALT,
            text_color=theme.TEXT_SECONDARY,
            corner_radius=8,
            padx=10,
            pady=4
        )
        self.cat_badge.pack(side="left")

        # Question Prompt
        self.prompt_lbl = ctk.CTkLabel(
            self.q_scroll,
            text="Nội dung câu hỏi...",
            font=(theme.FONT_FAMILY, 16, "bold"),
            text_color=theme.TEXT_PRIMARY,
            wraplength=640,
            justify="left",
            anchor="w"
        )
        self.prompt_lbl.pack(fill="x", pady=(0, 24))

        # Option Buttons (A, B, C, D)
        self.option_cards: Dict[str, ctk.CTkFrame] = {}
        self.option_labels: Dict[str, ctk.CTkLabel] = {}
        self.option_radios: Dict[str, ctk.CTkLabel] = {}

        for opt in ["A", "B", "C", "D"]:
            opt_frame = ctk.CTkFrame(
                self.q_scroll,
                fg_color=theme.SURFACE_ALT,
                corner_radius=10,
                border_width=1,
                border_color=theme.BORDER_SUBTLE,
                cursor="hand2"
            )
            opt_frame.pack(fill="x", pady=6)

            inner_opt = ctk.CTkFrame(opt_frame, fg_color="transparent")
            inner_opt.pack(fill="both", expand=True, padx=16, pady=12)

            # Option letter circle
            circle = ctk.CTkLabel(
                inner_opt,
                text=opt,
                font=theme.FONT_BODY_BOLD,
                width=32,
                height=32,
                corner_radius=16,
                fg_color=theme.SURFACE_COLOR,
                text_color=theme.TEXT_PRIMARY[0]
            )
            circle.pack(side="left", padx=(0, 14))

            # Option text
            txt = ctk.CTkLabel(
                inner_opt,
                text="",
                font=theme.FONT_BODY,
                text_color=theme.TEXT_PRIMARY,
                wraplength=540,
                justify="left",
                anchor="w"
            )
            txt.pack(side="left", fill="x", expand=True)

            # Bind clicks
            for w in [opt_frame, inner_opt, circle, txt]:
                w.bind("<Button-1>", lambda e, o=opt: self._select_option(o))

            self.option_cards[opt] = opt_frame
            self.option_labels[opt] = txt
            self.option_radios[opt] = circle

        # Bottom Question Nav (Prev, Next)
        nav_bottom = ctk.CTkFrame(self.q_scroll, fg_color="transparent")
        nav_bottom.pack(fill="x", pady=(32, 10))

        self.prev_btn = ctk.CTkButton(
            nav_bottom,
            text="← Câu trước",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.SURFACE_ALT,
            text_color=theme.TEXT_PRIMARY[0],
            hover_color=theme.BORDER_COLOR,
            width=120,
            height=38,
            corner_radius=8,
            command=self._prev_question
        )
        self.prev_btn.pack(side="left")

        self.next_btn = ctk.CTkButton(
            nav_bottom,
            text="Câu tiếp theo →",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.GOOGLE_BLUE,
            hover_color=theme.GOOGLE_BLUE_HOVER,
            width=140,
            height=38,
            corner_radius=8,
            command=self._next_question
        )
        self.next_btn.pack(side="right")

    def _on_question_area_resize(self, event):
        w = getattr(event, "width", 640)
        if w <= 100 or getattr(self, "_last_q_area_w", None) == w:
            return
        self._last_q_area_w = w
        prompt_w = max(320, w - 36)
        opt_w = max(260, w - 110)
        try:
            self.prompt_lbl.configure(wraplength=prompt_w)
            for lbl in self.option_labels.values():
                lbl.configure(wraplength=opt_w)
        except Exception:
            pass

    def _format_time(self, seconds: int) -> str:
        sec = max(0, seconds)
        m = sec // 60
        s = sec % 60
        return f"{m:02d}:{s:02d}"

    def _start_local_timer(self):
        def _tick():
            if not self.is_submitted and self.seconds_remaining > 0:
                self.seconds_remaining -= 1
                self._update_timer_ui(self.seconds_remaining)
                if self.seconds_remaining <= 0:
                    self._on_time_expired()
                else:
                    self.after(1000, _tick)
        self.after(1000, _tick)

    def _on_exam_tick(self, data: Dict[str, Any]):
        rem = data.get("secondsRemaining", 0)
        self.seconds_remaining = rem
        self._update_timer_ui(rem)

    def _update_timer_ui(self, remaining: int):
        self.timer_lbl.configure(text=self._format_time(remaining))
        if remaining <= 60:
            self.timer_frame.configure(fg_color=theme.GOOGLE_RED_LIGHT)
            self.timer_lbl.configure(text_color=theme.GOOGLE_RED)
            self.timer_icon.configure(text_color=theme.GOOGLE_RED)
        else:
            self.timer_frame.configure(fg_color=theme.SURFACE_ALT)
            self.timer_lbl.configure(text_color=theme.TEXT_PRIMARY[0])
            self.timer_icon.configure(text_color=theme.TEXT_PRIMARY[0])

    def _on_participant_submitted(self, data: Dict[str, Any]):
        user = data.get("username", "Một thí sinh")
        show_toast(self, f"Thí sinh '{user}' đã nộp bài thi!")

    def _confirm_host_end_exam(self):
        self._dialog_open = True
        dlg = ConfirmDialog(
            self.winfo_toplevel(),
            title_text="Kết thúc bài thi cho cả phòng",
            message="Tất cả thí sinh chưa nộp bài sẽ được hệ thống tự động thu bài và chấm điểm ngay lập tức. Bạn chắc chắn muốn kết thúc?",
            on_confirm=self._execute_host_end_exam,
            confirm_text="Kết thúc ngay",
            is_destructive=True
        )
        dlg.bind("<Destroy>", lambda e: setattr(self, "_dialog_open", False), add="+")

    def _execute_host_end_exam(self):
        threading.Thread(target=self._async_host_end_exam, daemon=True).start()

    def _async_host_end_exam(self):
        try:
            self.network.host_end_exam()
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda msg=err_msg: show_toast(self, f"Không thể kết thúc phòng: {msg}"))

    def _on_exam_ended(self, data: Any):
        if not self.is_submitted:
            if isinstance(data, dict) and data.get("endedByHost"):
                show_toast(self, "Host đã kết thúc phòng thi! Đang tự động nộp bài...")
                self._execute_submit(is_early=False)
            else:
                self._on_time_expired()

    def _on_time_expired(self):
        show_toast(self, "Đã hết thời gian làm bài! Đang tự động nộp bài...")
        self._execute_submit(is_early=False)

    def _on_nav_select(self, idx: int):
        self._display_question(idx)

    def _prev_question(self):
        if self.current_idx > 0:
            self._display_question(self.current_idx - 1)

    def _next_question(self):
        if self.current_idx < self.total_q - 1:
            self._display_question(self.current_idx + 1)
        else:
            self._confirm_submission()

    def _display_question(self, idx: int):
        self.current_idx = idx
        self.palette.set_current_question(idx)

        q = self.questions[idx]
        self.q_num_badge.configure(text=f"Câu {idx + 1}")
        self.progress_lbl.configure(text=f"Câu {idx + 1} / {self.total_q}")
        self.cat_badge.configure(text=q.get("category", "IT"))

        # Set prompt text
        self.prompt_lbl.configure(text=q.get("content", ""))

        # Set options text
        self.option_labels["A"].configure(text=q.get("optionA", ""))
        self.option_labels["B"].configure(text=q.get("optionB", ""))
        self.option_labels["C"].configure(text=q.get("optionC", ""))
        self.option_labels["D"].configure(text=q.get("optionD", ""))

        # Update selection styles
        current_choice = self.selected_answers.get(idx)
        for opt in ["A", "B", "C", "D"]:
            if current_choice == opt:
                self.option_cards[opt].configure(
                    fg_color=theme.GOOGLE_BLUE_LIGHT,
                    border_color=theme.GOOGLE_BLUE,
                    border_width=2
                )
                self.option_radios[opt].configure(
                    fg_color=theme.GOOGLE_BLUE,
                    text_color="#ffffff"
                )
            else:
                self.option_cards[opt].configure(
                    fg_color=theme.SURFACE_ALT,
                    border_color=theme.BORDER_SUBTLE,
                    border_width=1
                )
                self.option_radios[opt].configure(
                    fg_color=theme.SURFACE_COLOR,
                    text_color=theme.TEXT_PRIMARY[0]
                )

        # Update prev/next button states
        self.prev_btn.configure(state="normal" if idx > 0 else "disabled")
        if idx == self.total_q - 1:
            self.next_btn.configure(text="Nộp bài thi", fg_color=theme.CLASSROOM_GREEN, hover_color=theme.CLASSROOM_GREEN_HOVER)
        else:
            self.next_btn.configure(text="Câu tiếp theo →", fg_color=theme.GOOGLE_BLUE, hover_color=theme.GOOGLE_BLUE_HOVER)

    def _select_option(self, opt: str):
        if self.is_submitted:
            return

        self.selected_answers[self.current_idx] = opt
        self.palette.record_answer(self.current_idx, opt)
        self._display_question(self.current_idx)

        # In multiplayer, sync answer to backend server immediately
        if not self.is_practice:
            q_id = self.questions[self.current_idx].get("id", 0)
            threading.Thread(target=self.network.submit_answer, args=(q_id, opt), daemon=True).start()

    def _confirm_submission(self):
        self._dialog_open = True
        answered = len(self.selected_answers)
        msg = f"Bạn đã hoàn thành {answered}/{self.total_q} câu hỏi.\nBạn có chắc chắn muốn nộp bài thi ngay bây giờ không?"
        dlg = ConfirmDialog(
            self.winfo_toplevel(),
            title_text="Xác nhận nộp bài thi",
            message=msg,
            on_confirm=lambda: self._execute_submit(is_early=True),
            confirm_text="Nộp bài ngay"
        )
        dlg.bind("<Destroy>", lambda e: setattr(self, "_dialog_open", False), add="+")

    def _execute_submit(self, is_early: bool):
        if self.is_submitted:
            return
        self.is_submitted = True
        self.submit_btn.configure(state="disabled", text="Đang chấm điểm...")
        show_toast(self, "Đang chấm điểm bài thi...")

        time_spent = int(time.time() - self.start_time)
        threading.Thread(target=self._async_submit_worker, args=(time_spent, is_early), daemon=True).start()

    def _async_submit_worker(self, time_spent: int, is_early: bool):
        try:
            if self.is_practice:
                # Format answers dict as {question_id: choice}
                answers_map = {}
                for idx, choice in self.selected_answers.items():
                    if idx < len(self.questions):
                        q_id = str(self.questions[idx].get("id", idx))
                        answers_map[q_id] = choice
                question_ids = [q.get("id") for q in self.questions if q.get("id") is not None]
                topic = self.exam_data.get("topic", "ALL")
                diff = self.exam_data.get("difficulty", "ALL")
                res = self.network.submit_practice(answers_map, topic, diff, time_spent, question_ids=question_ids)
            else:
                res = self.network.submit_exam(time_spent, is_early)

            self.cleanup()
            self.after(0, lambda r=res: self.on_finish(r))
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda msg=err_msg: self._on_submit_error(msg))

    def _on_submit_error(self, err_msg: str):
        self.is_submitted = False
        self.submit_btn.configure(state="normal", text="Nộp bài thi")
        show_toast(self, f"Lỗi nộp bài: {err_msg}")
