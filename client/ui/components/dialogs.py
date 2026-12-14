"""
Modal Dialog Components for HUST Exam.
Includes Create Room Dialog, Join Room Dialog, and Confirmation Dialogs.
"""

import customtkinter as ctk
from typing import Callable, Optional, Dict, Any, List
from client.ui import theme


def _make_modal(dialog: ctk.CTkToplevel, parent):
    """Make a CTkToplevel modal safely across Linux (X11/Wayland) and Windows."""
    dialog.transient(parent)

    def _apply_grab(attempts: int = 15):
        if not dialog.winfo_exists():
            return
        try:
            dialog.lift()
            dialog.focus_force()
            dialog.grab_set()
        except Exception:
            if attempts > 1 and dialog.winfo_exists():
                dialog.after(30, lambda: _apply_grab(attempts - 1))

    dialog.after(10, _apply_grab)


class CreateRoomDialog(ctk.CTkToplevel):
    def __init__(self, parent, on_create: Callable[[Dict[str, Any]], None]):
        super().__init__(parent)
        self.title("Tạo phòng thi mới")
        self.geometry("490x670")
        self.resizable(False, False)
        self.configure(fg_color=theme.SURFACE_COLOR)
        self.on_create = on_create

        # Make modal
        _make_modal(self, parent)

        self._build_ui()
        self.update_idletasks()
        # Center on parent
        x = parent.winfo_x() + (parent.winfo_width() - 490) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 670) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=28, pady=24)

        # Header
        title = ctk.CTkLabel(
            container,
            text="Tạo phòng thi mới",
            font=theme.FONT_TITLE,
            text_color=theme.TEXT_PRIMARY
        )
        title.pack(anchor="w", pady=(0, 4))

        sub = ctk.CTkLabel(
            container,
            text="Thiết lập các thông số đề thi và phòng thi cho thí sinh.",
            font=theme.FONT_CAPTION,
            text_color=theme.TEXT_SECONDARY
        )
        sub.pack(anchor="w", pady=(0, 16))

        # Room Name
        ctk.CTkLabel(container, text="Tên phòng thi", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.name_entry = ctk.CTkEntry(container, placeholder_text="Ví dụ: Kiểm tra giữa kỳ Mạng máy tính", height=38, font=theme.FONT_BODY)
        self.name_entry.insert(0, "Bài kiểm tra trực tuyến HUST")
        self.name_entry.pack(fill="x", pady=(4, 14))

        # Topic & Difficulty (Row)
        row1 = ctk.CTkFrame(container, fg_color="transparent")
        row1.pack(fill="x", pady=(0, 14))

        col_t = ctk.CTkFrame(row1, fg_color="transparent")
        col_t.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkLabel(col_t, text="Chủ đề", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.topic_combo = ctk.CTkComboBox(
            col_t,
            values=["ALL", "Computer Networking", "Database Systems", "Operating Systems", "Data Structures & Algorithms", "Java Core"],
            height=38,
            font=theme.FONT_BODY
        )
        self.topic_combo.set("ALL")
        self.topic_combo.pack(fill="x", pady=(4, 0))

        col_d = ctk.CTkFrame(row1, fg_color="transparent")
        col_d.pack(side="left", fill="x", expand=True, padx=(8, 0))
        ctk.CTkLabel(col_d, text="Độ khó", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.diff_combo = ctk.CTkComboBox(
            col_d,
            values=["ALL", "EASY", "MEDIUM", "HARD"],
            height=38,
            font=theme.FONT_BODY
        )
        self.diff_combo.set("ALL")
        self.diff_combo.pack(fill="x", pady=(4, 0))

        # Question Count & Duration (Row)
        row2 = ctk.CTkFrame(container, fg_color="transparent")
        row2.pack(fill="x", pady=(0, 14))

        col_q = ctk.CTkFrame(row2, fg_color="transparent")
        col_q.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkLabel(col_q, text="Số câu hỏi", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.q_entry = ctk.CTkEntry(col_q, height=38, font=theme.FONT_BODY)
        self.q_entry.insert(0, "5")
        self.q_entry.pack(fill="x", pady=(4, 0))

        col_dur = ctk.CTkFrame(row2, fg_color="transparent")
        col_dur.pack(side="left", fill="x", expand=True, padx=(8, 0))
        ctk.CTkLabel(col_dur, text="Thời gian (phút)", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.dur_entry = ctk.CTkEntry(col_dur, height=38, font=theme.FONT_BODY)
        self.dur_entry.insert(0, "10")
        self.dur_entry.pack(fill="x", pady=(4, 0))

        # Max Participants & Password (Row)
        row3 = ctk.CTkFrame(container, fg_color="transparent")
        row3.pack(fill="x", pady=(0, 14))

        col_p = ctk.CTkFrame(row3, fg_color="transparent")
        col_p.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkLabel(col_p, text="Số thí sinh tối đa", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.max_entry = ctk.CTkEntry(col_p, height=38, font=theme.FONT_BODY)
        self.max_entry.insert(0, "30")
        self.max_entry.pack(fill="x", pady=(4, 0))

        col_pass = ctk.CTkFrame(row3, fg_color="transparent")
        col_pass.pack(side="left", fill="x", expand=True, padx=(8, 0))
        ctk.CTkLabel(col_pass, text="Mật khẩu (tùy chọn)", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.pass_entry = ctk.CTkEntry(col_pass, placeholder_text="Để trống nếu công khai", height=38, font=theme.FONT_BODY)
        self.pass_entry.pack(fill="x", pady=(4, 0))

        # Question Source Scope
        ctk.CTkLabel(container, text="Nguồn câu hỏi", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.scope_combo = ctk.CTkComboBox(
            container,
            values=["Tất cả câu hỏi được phép", "Chỉ câu hỏi của tôi"],
            height=38,
            font=theme.FONT_BODY
        )
        self.scope_combo.set("Tất cả câu hỏi được phép")
        self.scope_combo.pack(fill="x", pady=(4, 10))

        # Error label
        self.err_lbl = ctk.CTkLabel(container, text="", font=theme.FONT_CAPTION, text_color=theme.GOOGLE_RED)
        self.err_lbl.pack(anchor="w", pady=(0, 10))

        # Bottom Action Buttons
        btn_frame = ctk.CTkFrame(container, fg_color="transparent")
        btn_frame.pack(fill="x", side="bottom")

        cancel_btn = ctk.CTkButton(
            btn_frame,
            text="Hủy",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.SURFACE_ALT,
            text_color=theme.TEXT_PRIMARY[0],
            hover_color=theme.BORDER_COLOR,
            height=40,
            command=self.destroy
        )
        cancel_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))

        create_btn = ctk.CTkButton(
            btn_frame,
            text="Tạo phòng thi",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.GOOGLE_BLUE,
            text_color="#ffffff",
            hover_color=theme.GOOGLE_BLUE_HOVER,
            height=40,
            command=self._handle_submit
        )
        create_btn.pack(side="left", fill="x", expand=True, padx=(6, 0))

    def _handle_submit(self):
        name = self.name_entry.get().strip()
        if not name:
            self.err_lbl.configure(text="Vui lòng nhập tên phòng thi!")
            return

        try:
            q_cnt = int(self.q_entry.get().strip())
            dur = int(self.dur_entry.get().strip())
            max_p = int(self.max_entry.get().strip())
            if q_cnt <= 0 or dur <= 0 or max_p <= 0:
                raise ValueError()
        except ValueError:
            self.err_lbl.configure(text="Số câu hỏi, thời gian và số người phải là số nguyên dương!")
            return

        scope_val = "MINE" if "của tôi" in (self.scope_combo.get() or "").lower() else "ALL"
        data = {
            "room_name": name,
            "duration_minutes": dur,
            "question_count": q_cnt,
            "topic": self.topic_combo.get(),
            "difficulty": self.diff_combo.get(),
            "max_participants": max_p,
            "room_password": self.pass_entry.get().strip(),
            "question_scope": scope_val,
        }
        self.destroy()
        self.on_create(data)


class JoinRoomDialog(ctk.CTkToplevel):
    def __init__(self, parent, on_join: Callable[[str, str], None], initial_code: str = ""):
        super().__init__(parent)
        self.title("Tham gia phòng thi")
        self.geometry("420x370")
        self.resizable(False, False)
        self.configure(fg_color=theme.SURFACE_COLOR)
        self.on_join = on_join
        self.initial_code = initial_code

        _make_modal(self, parent)

        self._build_ui()
        self.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - 420) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 370) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=28, pady=24)

        title = ctk.CTkLabel(
            container,
            text="Tham gia bằng mã phòng",
            font=theme.FONT_TITLE,
            text_color=theme.TEXT_PRIMARY
        )
        title.pack(anchor="w", pady=(0, 4))

        sub = ctk.CTkLabel(
            container,
            text="Nhập mã phòng 6 ký tự do giảng viên hoặc bạn cung cấp.",
            font=theme.FONT_CAPTION,
            text_color=theme.TEXT_SECONDARY
        )
        sub.pack(anchor="w", pady=(0, 20))

        # Room Code
        ctk.CTkLabel(container, text="Mã phòng thi (6 ký tự)", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.code_entry = ctk.CTkEntry(
            container, 
            placeholder_text="Ví dụ: ABC123", 
            height=42, 
            font=(theme.FONT_FAMILY, 16, "bold"),
            justify="center"
        )
        if self.initial_code:
            self.code_entry.insert(0, self.initial_code)
        self.code_entry.pack(fill="x", pady=(4, 14))

        # Password
        ctk.CTkLabel(container, text="Mật khẩu phòng (nếu có)", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.pass_entry = ctk.CTkEntry(container, placeholder_text="Để trống nếu không có mật khẩu", height=38, font=theme.FONT_BODY, show="*")
        self.pass_entry.pack(fill="x", pady=(4, 10))

        self.err_lbl = ctk.CTkLabel(container, text="", font=theme.FONT_CAPTION, text_color=theme.GOOGLE_RED)
        self.err_lbl.pack(anchor="w", pady=(0, 10))

        # Buttons
        btn_frame = ctk.CTkFrame(container, fg_color="transparent")
        btn_frame.pack(fill="x", side="bottom")

        cancel_btn = ctk.CTkButton(
            btn_frame,
            text="Hủy",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.SURFACE_ALT,
            text_color=theme.TEXT_PRIMARY[0],
            hover_color=theme.BORDER_COLOR,
            height=40,
            command=self.destroy
        )
        cancel_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))

        join_btn = ctk.CTkButton(
            btn_frame,
            text="Tham gia",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.GOOGLE_BLUE,
            text_color="#ffffff",
            hover_color=theme.GOOGLE_BLUE_HOVER,
            height=40,
            command=self._handle_join
        )
        join_btn.pack(side="left", fill="x", expand=True, padx=(6, 0))

    def _handle_join(self):
        code = self.code_entry.get().strip().upper()
        if not code:
            self.err_lbl.configure(text="Vui lòng nhập mã phòng!")
            return
        pwd = self.pass_entry.get().strip()
        self.destroy()
        self.on_join(code, pwd)


class ConfirmDialog(ctk.CTkToplevel):
    def __init__(self, parent, title_text: str, message: str, on_confirm: Callable[[], None], confirm_text: str = "Đồng ý", is_destructive: bool = False):
        super().__init__(parent)
        self.title(title_text)
        self.geometry("420x250")
        self.resizable(False, False)
        self.configure(fg_color=theme.SURFACE_COLOR)
        self.on_confirm = on_confirm

        _make_modal(self, parent)

        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=28, pady=24)

        t_lbl = ctk.CTkLabel(container, text=title_text, font=theme.FONT_TITLE, text_color=theme.TEXT_PRIMARY)
        t_lbl.pack(anchor="w", pady=(0, 8))

        m_lbl = ctk.CTkLabel(container, text=message, font=theme.FONT_BODY, text_color=theme.TEXT_SECONDARY, wraplength=360, justify="left")
        m_lbl.pack(anchor="w", pady=(0, 20))

        btn_frame = ctk.CTkFrame(container, fg_color="transparent")
        btn_frame.pack(fill="x", side="bottom")

        cancel_btn = ctk.CTkButton(
            btn_frame,
            text="Hủy",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.SURFACE_ALT,
            text_color=theme.TEXT_PRIMARY[0],
            hover_color=theme.BORDER_COLOR,
            height=38,
            command=self.destroy
        )
        cancel_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))

        btn_color = theme.GOOGLE_RED if is_destructive else theme.GOOGLE_BLUE
        hover_color = theme.GOOGLE_RED_HOVER if is_destructive else theme.GOOGLE_BLUE_HOVER
        
        ok_btn = ctk.CTkButton(
            btn_frame,
            text=confirm_text,
            font=theme.FONT_BODY_BOLD,
            fg_color=btn_color,
            text_color="#ffffff",
            hover_color=hover_color,
            height=38,
            command=self._do_confirm
        )
        ok_btn.pack(side="left", fill="x", expand=True, padx=(6, 0))

        self.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - 420) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 250) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _do_confirm(self):
        self.destroy()
        self.on_confirm()


class RoomResultsDialog(ctk.CTkToplevel):
    def __init__(self, parent, room_result: Dict[str, Any]):
        super().__init__(parent)
        code = room_result.get("roomCode", "")
        self.title(f"Kết quả phòng thi {code}")
        self.geometry("680x500")
        self.resizable(False, False)
        self.configure(fg_color=theme.SURFACE_COLOR)
        self.room_result = room_result

        _make_modal(self, parent)

        self._build_ui()
        self.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - 680) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 500) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=24, pady=20)

        code = self.room_result.get("roomCode", "")
        name = self.room_result.get("roomName", "Phòng thi")
        topic = self.room_result.get("topic", "ALL")
        results: List[Dict[str, Any]] = self.room_result.get("results", [])

        ctk.CTkLabel(container, text=f"{name} ({code})", font=theme.FONT_TITLE, text_color=theme.TEXT_PRIMARY, anchor="w").pack(fill="x")
        ctk.CTkLabel(
            container,
            text=f"Chủ đề: {topic}  •  Số thí sinh đã nộp: {len(results)}",
            font=theme.FONT_CAPTION,
            text_color=theme.TEXT_SECONDARY,
            anchor="w"
        ).pack(fill="x", pady=(2, 14))

        scroll = ctk.CTkScrollableFrame(container, fg_color=theme.BG_COLOR, corner_radius=8)
        scroll.pack(fill="both", expand=True, pady=(0, 14))

        if not results:
            ctk.CTkLabel(scroll, text="Chưa có dữ liệu điểm thi cho phòng này.", font=theme.FONT_BODY, text_color=theme.TEXT_SECONDARY).pack(pady=40)
        else:
            col_specs = [
                (0, 50, 0),
                (1, 170, 2),
                (2, 90, 0),
                (3, 85, 0),
                (4, 75, 0),
                (5, 70, 0),
            ]
            hdr = ctk.CTkFrame(scroll, fg_color=theme.SURFACE_ALT, corner_radius=6)
            hdr.pack(fill="x", padx=6, pady=(6, 4))
            for col, min_w, wt in col_specs:
                hdr.grid_columnconfigure(col, minsize=min_w, weight=wt)

            for col, (txt, anch) in enumerate([("Hạng", "center"), ("Thí sinh", "w"), ("Đúng / Tổng", "center"), ("Thời gian", "center"), ("Vi phạm", "center"), ("Điểm", "e")]):
                ctk.CTkLabel(hdr, text=txt, font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_SECONDARY, anchor=anch).grid(row=0, column=col, sticky="ew", padx=6, pady=7)

            for row_data in results:
                r_frame = ctk.CTkFrame(scroll, fg_color=theme.SURFACE_COLOR, corner_radius=6, border_width=1, border_color=theme.BORDER_SUBTLE)
                r_frame.pack(fill="x", padx=6, pady=2)
                for col, min_w, wt in col_specs:
                    r_frame.grid_columnconfigure(col, minsize=min_w, weight=wt)

                rank = row_data.get("rank", 1)
                d_name = row_data.get("displayName") or row_data.get("username", "")
                if len(d_name) > 22:
                    d_name = d_name[:20] + "..."
                correct = row_data.get("correctCount", 0)
                total = row_data.get("totalQuestions", 0)
                t_sec = row_data.get("timeSpentSeconds", 0)
                mins, secs = divmod(t_sec, 60)
                cheats = int(row_data.get("cheatCount", 0) or 0)
                cheat_txt = f"⚠ {cheats}" if cheats > 0 else "0"
                cheat_color = theme.GOOGLE_RED if cheats > 0 else theme.TEXT_MUTED
                sc = row_data.get("score", 0.0)
                sc_color = theme.CLASSROOM_GREEN if sc >= 8.0 else (theme.GOOGLE_BLUE if sc >= 5.0 else theme.GOOGLE_RED)

                ctk.CTkLabel(r_frame, text=f"#{rank}", font=theme.FONT_BODY_BOLD, anchor="center", text_color=theme.TEXT_PRIMARY).grid(row=0, column=0, sticky="ew", padx=6, pady=8)
                ctk.CTkLabel(r_frame, text=d_name, font=theme.FONT_BODY_BOLD, anchor="w", text_color=theme.TEXT_PRIMARY).grid(row=0, column=1, sticky="ew", padx=6, pady=8)
                ctk.CTkLabel(r_frame, text=f"{correct} / {total}", font=theme.FONT_BODY, anchor="center", text_color=theme.TEXT_PRIMARY).grid(row=0, column=2, sticky="ew", padx=6, pady=8)
                ctk.CTkLabel(r_frame, text=f"{mins:02d}:{secs:02d}", font=theme.FONT_CAPTION, anchor="center", text_color=theme.TEXT_SECONDARY).grid(row=0, column=3, sticky="ew", padx=6, pady=8)
                ctk.CTkLabel(r_frame, text=cheat_txt, font=theme.FONT_CAPTION_BOLD, anchor="center", text_color=cheat_color).grid(row=0, column=4, sticky="ew", padx=6, pady=8)
                ctk.CTkLabel(r_frame, text=f"{sc:.1f}", font=theme.FONT_TITLE, anchor="e", text_color=sc_color).grid(row=0, column=5, sticky="ew", padx=6, pady=8)

        ctk.CTkButton(
            container,
            text="Đóng",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.GOOGLE_BLUE,
            hover_color=theme.GOOGLE_BLUE_HOVER,
            height=38,
            width=120,
            command=self.destroy
        ).pack(side="right")


class ProfileDialog(ctk.CTkToplevel):
    def __init__(self, parent, user: Dict[str, Any], on_save: Callable[[Dict[str, str]], None]):
        super().__init__(parent)
        self.title("Quản lý tài khoản")
        self.geometry("460x540")
        self.resizable(False, False)
        self.configure(fg_color=theme.SURFACE_COLOR)
        self.user = user
        self.on_save = on_save

        _make_modal(self, parent)

        self._build_ui()
        self.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - 460) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 540) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=28, pady=24)

        ctk.CTkLabel(container, text="Thông tin tài khoản", font=theme.FONT_TITLE, text_color=theme.TEXT_PRIMARY).pack(anchor="w", pady=(0, 4))
        u_name = self.user.get("username", "")
        role = self.user.get("role", "STUDENT")
        ctk.CTkLabel(container, text=f"Tên đăng nhập: @{u_name}  •  Vai trò: {role}", font=theme.FONT_CAPTION, text_color=theme.TEXT_SECONDARY).pack(anchor="w", pady=(0, 16))

        ctk.CTkLabel(container, text="Họ và tên hiển thị", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.name_entry = ctk.CTkEntry(container, height=38, font=theme.FONT_BODY)
        self.name_entry.insert(0, self.user.get("display_name", u_name))
        self.name_entry.pack(fill="x", pady=(4, 12))

        ctk.CTkLabel(container, text="Email", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.email_entry = ctk.CTkEntry(container, placeholder_text="name@hust.edu.vn", height=38, font=theme.FONT_BODY)
        if self.user.get("email"):
            self.email_entry.insert(0, self.user.get("email", ""))
        self.email_entry.pack(fill="x", pady=(4, 16))

        ctk.CTkLabel(container, text="Đổi mật khẩu (tùy chọn)", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_SECONDARY).pack(anchor="w", pady=(0, 6))

        ctk.CTkLabel(container, text="Mật khẩu hiện tại", font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.cur_pw_entry = ctk.CTkEntry(container, placeholder_text="Nhập mật khẩu cũ nếu muốn đổi", height=36, font=theme.FONT_BODY, show="•")
        self.cur_pw_entry.pack(fill="x", pady=(4, 10))

        ctk.CTkLabel(container, text="Mật khẩu mới", font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.new_pw_entry = ctk.CTkEntry(container, placeholder_text="Để trống nếu giữ nguyên mật khẩu", height=36, font=theme.FONT_BODY, show="•")
        self.new_pw_entry.pack(fill="x", pady=(4, 10))

        self.err_lbl = ctk.CTkLabel(container, text="", font=theme.FONT_CAPTION, text_color=theme.GOOGLE_RED, wraplength=400)
        self.err_lbl.pack(anchor="w", pady=(0, 10))

        btn_frame = ctk.CTkFrame(container, fg_color="transparent")
        btn_frame.pack(fill="x", side="bottom")

        ctk.CTkButton(
            btn_frame,
            text="Hủy",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.SURFACE_ALT,
            text_color=theme.TEXT_PRIMARY[0],
            hover_color=theme.BORDER_COLOR,
            height=38,
            command=self.destroy
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(
            btn_frame,
            text="Lưu thay đổi",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.GOOGLE_BLUE,
            text_color="#ffffff",
            hover_color=theme.GOOGLE_BLUE_HOVER,
            height=38,
            command=self._handle_save
        ).pack(side="left", fill="x", expand=True, padx=(6, 0))

    def _handle_save(self):
        d_name = self.name_entry.get().strip()
        email = self.email_entry.get().strip()
        cur_pw = self.cur_pw_entry.get()
        new_pw = self.new_pw_entry.get()

        if not d_name:
            self.err_lbl.configure(text="Vui lòng nhập họ và tên hiển thị!")
            return
        if new_pw and not cur_pw:
            self.err_lbl.configure(text="Vui lòng nhập mật khẩu hiện tại để đổi mật khẩu mới!")
            return
        if new_pw and len(new_pw) < 6:
            self.err_lbl.configure(text="Mật khẩu mới phải có ít nhất 6 ký tự!")
            return

        self.destroy()
        self.on_save({
            "display_name": d_name,
            "email": email,
            "current_password": cur_pw,
            "new_password": new_pw,
        })
