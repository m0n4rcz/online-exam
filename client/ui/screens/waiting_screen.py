"""
Waiting Lobby Screen for HUST Exam.
Features participant roster synchronization (OP_EVENT_ROOM_UPDATE), live room chat (OP_EVENT_ROOM_CHAT),
ready state toggling (OP_TOGGLE_READY_REQ), and exam initiation (OP_START_ROOM_REQ -> OP_EXAM_INIT_DATA).
"""

import threading
import time
import customtkinter as ctk
from typing import Callable, Dict, Any, List, Optional
from client.network.client import NetworkClient
from client.network.protocol import (
    OP_EVENT_ROOM_UPDATE, OP_EVENT_ROOM_START, OP_EXAM_INIT_DATA, OP_EVENT_ROOM_CHAT
)
from client.ui import theme
from client.ui.components.dialogs import ConfirmDialog
from client.ui.components.toast import show_toast

class WaitingScreen(ctk.CTkFrame):
    def __init__(self, master, network: NetworkClient, room_code: str, 
                 on_start_exam: Callable[[Dict[str, Any]], None], 
                 on_leave: Callable[[], None],
                 room_info: Optional[Dict[str, Any]] = None, **kwargs):
        super().__init__(master, fg_color=theme.BG_COLOR, **kwargs)
        self.network = network
        self.room_code = room_code
        self.on_start_exam = on_start_exam
        self.on_leave = on_leave

        self.participants: List[Dict[str, Any]] = []
        self.is_host = False
        self.is_ready = False
        info_obj = (room_info or {}).get("roomInfo", room_info or {})
        self.room_title = info_obj.get("roomName") or f"Phòng thi {room_code}"

        self._build_ui()
        self._register_network_events()
        if room_info and "participants" in room_info:
            self._on_room_update_event(room_info)

    def _register_network_events(self):
        self.network.add_listener(OP_EVENT_ROOM_UPDATE, self._on_room_update_event)
        self.network.add_listener(OP_EVENT_ROOM_START, self._on_room_start_event)
        self.network.add_listener(OP_EXAM_INIT_DATA, self._on_exam_init_data)
        self.network.add_listener(OP_EVENT_ROOM_CHAT, self._on_chat_event)

    def cleanup(self):
        self.network.remove_listener(OP_EVENT_ROOM_UPDATE, self._on_room_update_event)
        self.network.remove_listener(OP_EVENT_ROOM_START, self._on_room_start_event)
        self.network.remove_listener(OP_EXAM_INIT_DATA, self._on_exam_init_data)
        self.network.remove_listener(OP_EVENT_ROOM_CHAT, self._on_chat_event)

    def _build_ui(self):
        # 1. Clean Room Header Bar
        banner = ctk.CTkFrame(self, fg_color=theme.SURFACE_COLOR, height=84, corner_radius=0, border_width=1, border_color=theme.BORDER_COLOR)
        banner.pack(fill="x", side="top")
        banner.pack_propagate(False)

        inner_b = ctk.CTkFrame(banner, fg_color="transparent")
        inner_b.pack(fill="both", expand=True, padx=24, pady=12)

        # Title & Meta (Left)
        b_left = ctk.CTkFrame(inner_b, fg_color="transparent")
        b_left.pack(side="left", fill="x", expand=True)

        self.banner_title = ctk.CTkLabel(
            b_left,
            text=f"Phòng chờ: {self.room_title}",
            font=theme.FONT_DISPLAY,
            text_color=theme.TEXT_PRIMARY,
            anchor="w"
        )
        self.banner_title.pack(anchor="w", fill="x")

        self.banner_sub = ctk.CTkLabel(
            b_left,
            text="Đang chờ tất cả thí sinh sẵn sàng...",
            font=theme.FONT_BODY,
            text_color=theme.TEXT_SECONDARY,
            anchor="w"
        )
        self.banner_sub.pack(anchor="w", fill="x")

        # Room Code Pill & Copy Button (Right)
        b_right = ctk.CTkFrame(inner_b, fg_color="transparent")
        b_right.pack(side="right")

        code_box = ctk.CTkFrame(b_right, fg_color=theme.GOOGLE_BLUE_LIGHT, corner_radius=8)
        code_box.pack(side="left", padx=(0, 8))

        ctk.CTkLabel(
            code_box,
            text=f"MÃ PHÒNG: {self.room_code}",
            font=(theme.FONT_FAMILY, 14, "bold"),
            text_color=theme.GOOGLE_BLUE
        ).pack(side="left", padx=12, pady=6)

        copy_btn = ctk.CTkButton(
            b_right,
            text="Sao chép",
            font=theme.FONT_CAPTION_BOLD,
            fg_color=theme.GOOGLE_BLUE,
            text_color="#ffffff",
            hover_color=theme.GOOGLE_BLUE_HOVER,
            width=82,
            height=34,
            corner_radius=8,
            command=self._copy_code
        )
        copy_btn.pack(side="left")

        # 2. Split Main Body (Participants on Left, Live Chat on Right)
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=24, pady=16)

        # Left Column: Participants Roster
        p_card = ctk.CTkFrame(body, fg_color=theme.SURFACE_COLOR, corner_radius=12, border_width=1, border_color=theme.BORDER_COLOR, width=380)
        p_card.pack(side="left", fill="both", padx=(0, 12))
        p_card.pack_propagate(False)

        p_hdr = ctk.CTkFrame(p_card, fg_color="transparent")
        p_hdr.pack(fill="x", padx=16, pady=14)

        ctk.CTkLabel(p_hdr, text="Danh sách thí sinh", font=theme.FONT_TITLE, text_color=theme.TEXT_PRIMARY).pack(side="left")
        self.part_count_lbl = ctk.CTkLabel(p_hdr, text="(1)", font=theme.FONT_SUBTITLE, text_color=theme.TEXT_SECONDARY)
        self.part_count_lbl.pack(side="left", padx=(6, 0))

        self.p_scroll = ctk.CTkScrollableFrame(p_card, fg_color="transparent")
        self.p_scroll.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # Right Column: Room Chat
        chat_card = ctk.CTkFrame(body, fg_color=theme.SURFACE_COLOR, corner_radius=12, border_width=1, border_color=theme.BORDER_COLOR)
        chat_card.pack(side="left", fill="both", expand=True, padx=(12, 0))

        c_hdr = ctk.CTkFrame(chat_card, fg_color="transparent")
        c_hdr.pack(fill="x", padx=16, pady=14)
        ctk.CTkLabel(c_hdr, text="Trò chuyện phòng thi", font=theme.FONT_TITLE, text_color=theme.TEXT_PRIMARY).pack(side="left")

        self.chat_scroll = ctk.CTkScrollableFrame(chat_card, fg_color="transparent")
        self.chat_scroll.pack(fill="both", expand=True, padx=14, pady=(0, 10))

        # Chat Input Box
        c_input_frame = ctk.CTkFrame(chat_card, fg_color=theme.SURFACE_ALT, height=52, corner_radius=10)
        c_input_frame.pack(fill="x", padx=14, pady=(0, 14))
        c_input_frame.pack_propagate(False)

        self.chat_entry = ctk.CTkEntry(
            c_input_frame,
            placeholder_text="Gửi thông báo hoặc trao đổi với cả lớp...",
            font=theme.FONT_BODY,
            border_width=0,
            fg_color="transparent"
        )
        self.chat_entry.pack(side="left", fill="both", expand=True, padx=(12, 8), pady=8)
        self.chat_entry.bind("<Return>", lambda e: self._send_chat())

        send_btn = ctk.CTkButton(
            c_input_frame,
            text="Gửi",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.GOOGLE_BLUE,
            hover_color=theme.GOOGLE_BLUE_HOVER,
            width=70,
            height=36,
            corner_radius=8,
            command=self._send_chat
        )
        send_btn.pack(side="right", padx=8, pady=8)

        # 3. Bottom Action Toolbar
        action_bar = ctk.CTkFrame(self, fg_color=theme.SURFACE_COLOR, height=64, corner_radius=0, border_width=1, border_color=theme.BORDER_COLOR)
        action_bar.pack(fill="x", side="bottom")
        action_bar.pack_propagate(False)

        bar_inner = ctk.CTkFrame(action_bar, fg_color="transparent")
        bar_inner.pack(fill="both", expand=True, padx=24, pady=12)

        # Leave Room Button
        leave_btn = ctk.CTkButton(
            bar_inner,
            text="Rời phòng",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.SURFACE_ALT,
            text_color=theme.TEXT_PRIMARY[0],
            hover_color=theme.GOOGLE_RED_LIGHT,
            height=38,
            corner_radius=8,
            command=self._confirm_leave
        )
        leave_btn.pack(side="left")

        # Right Action Buttons
        self.ready_btn = ctk.CTkButton(
            bar_inner,
            text="Sẵn sàng",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.CLASSROOM_GREEN,
            hover_color=theme.CLASSROOM_GREEN_HOVER,
            text_color="#ffffff",
            height=38,
            corner_radius=8,
            command=self._toggle_ready
        )
        self.ready_btn.pack(side="right", padx=(10, 0))

        self.start_btn = ctk.CTkButton(
            bar_inner,
            text="Bắt đầu làm bài thi",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.GOOGLE_BLUE,
            hover_color=theme.GOOGLE_BLUE_HOVER,
            text_color="#ffffff",
            height=38,
            corner_radius=8,
            command=self._start_exam
        )
        # Only packed when current user is host

    def _copy_code(self):
        self.clipboard_clear()
        self.clipboard_append(self.room_code)
        show_toast(self, f"Đã sao chép mã phòng: {self.room_code}")

    def _toggle_ready(self):
        threading.Thread(target=self._async_toggle_ready, daemon=True).start()

    def _async_toggle_ready(self):
        try:
            self.network.toggle_ready()
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda msg=err_msg: show_toast(self, f"Lỗi: {msg}"))

    def _start_exam(self):
        show_toast(self, "Đang khởi tạo đề thi và bắt đầu...")
        threading.Thread(target=self._async_start_exam, daemon=True).start()

    def _async_start_exam(self):
        try:
            res = self.network.start_room()
            if not res.get("success"):
                msg = res.get("message", "Không thể bắt đầu thi!")
                self.after(0, lambda m=msg: show_toast(self, m))
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda msg=err_msg: show_toast(self, f"Lỗi: {msg}"))

    def _confirm_leave(self):
        ConfirmDialog(
            self.winfo_toplevel(),
            title_text="Rời phòng thi",
            message="Bạn có chắc chắn muốn rời khỏi phòng thi này không?",
            on_confirm=self._do_leave,
            confirm_text="Rời phòng",
            is_destructive=True
        )

    def _do_leave(self):
        self.cleanup()
        threading.Thread(target=self.network.leave_room, daemon=True).start()
        self.on_leave()

    def _send_chat(self):
        text = self.chat_entry.get().strip()
        if not text:
            return
        self.chat_entry.delete(0, "end")
        threading.Thread(target=self.network.send_room_chat, args=(text,), daemon=True).start()

    def _on_chat_event(self, data: Dict[str, Any]):
        sender = data.get("senderDisplayName") or data.get("senderUsername", "Thành viên")
        msg = data.get("message", "")
        is_me = (self.network.current_user and data.get("senderUsername") == self.network.current_user.get("username"))

        msg_box = ctk.CTkFrame(self.chat_scroll, fg_color="transparent")
        msg_box.pack(fill="x", pady=4)

        bubble = ctk.CTkFrame(
            msg_box,
            fg_color=theme.GOOGLE_BLUE_LIGHT if is_me else theme.SURFACE_ALT,
            corner_radius=10
        )
        bubble.pack(side="right" if is_me else "left", padx=4)

        name_lbl = ctk.CTkLabel(
            bubble,
            text=f"Bạn" if is_me else sender,
            font=theme.FONT_CAPTION_BOLD,
            text_color=theme.GOOGLE_BLUE if is_me else theme.TEXT_SECONDARY
        )
        name_lbl.pack(anchor="w", padx=10, pady=(6, 2))

        txt_lbl = ctk.CTkLabel(
            bubble,
            text=msg,
            font=theme.FONT_BODY,
            text_color=theme.TEXT_PRIMARY,
            wraplength=400,
            justify="left"
        )
        txt_lbl.pack(anchor="w", padx=10, pady=(0, 6))

    def _on_room_update_event(self, data: Dict[str, Any]):
        if data.get("roomStatus") == "CANCELLED":
            self.cleanup()
            show_toast(self, "Giảng viên đã rời phòng. Phòng thi đã bị hủy.")
            self.on_leave()
            return

        participants = data.get("participants", [])
        self.participants = participants
        self.part_count_lbl.configure(text=f"({len(participants)})")

        # Check if current user is host
        my_user = self.network.current_user.get("username", "") if self.network.current_user else ""
        am_host = False
        am_ready = False

        # Re-render participants
        for c in self.p_scroll.winfo_children():
            c.destroy()

        for p in participants:
            u_name = p.get("username", "")
            d_name = p.get("displayName", u_name)
            p_host = p.get("host", False)
            p_ready = p.get("ready", False)

            if u_name.lower() == my_user.lower():
                am_host = p_host
                am_ready = p_ready

            row = ctk.CTkFrame(self.p_scroll, fg_color=theme.SURFACE_ALT, corner_radius=8, height=44)
            row.pack(fill="x", pady=3)
            row.pack_propagate(False)

            # Ready chip (pack right first so it is never clipped)
            if p_ready or p_host:
                chip_txt = "Sẵn sàng"
                chip_bg = theme.CLASSROOM_GREEN_LIGHT
                chip_fg = theme.CLASSROOM_GREEN
            else:
                chip_txt = "Đang chờ"
                chip_bg = theme.SURFACE_COLOR
                chip_fg = theme.TEXT_MUTED

            chip = ctk.CTkLabel(
                row,
                text=chip_txt,
                font=theme.FONT_CAPTION_BOLD,
                fg_color=chip_bg,
                text_color=chip_fg,
                corner_radius=6,
                padx=8,
                pady=2
            )
            chip.pack(side="right", padx=10)

            # Avatar initial
            init_letter = d_name[0].upper() if d_name else "U"
            av = ctk.CTkLabel(
                row,
                text=init_letter,
                font=theme.FONT_CAPTION_BOLD,
                width=28,
                height=28,
                corner_radius=14,
                fg_color=theme.CLASSROOM_GREEN if p_host else theme.GOOGLE_BLUE,
                text_color="#ffffff"
            )
            av.pack(side="left", padx=(8, 8))

            name_box = ctk.CTkFrame(row, fg_color="transparent")
            name_box.pack(side="left", fill="x", expand=True)

            short_name = (d_name[:18] + "...") if len(d_name) > 20 else d_name
            display_str = f"{short_name} (Host)" if p_host else short_name
            ctk.CTkLabel(name_box, text=display_str, font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY, anchor="w").pack(anchor="w", fill="x")

        self.is_host = am_host
        self.is_ready = am_ready

        if self.is_host:
            self.ready_btn.pack_forget()
            self.start_btn.pack(side="right", padx=(10, 0))
            self.banner_sub.configure(text="Bạn là Host phòng thi. Nhấn 'Bắt đầu làm bài thi' khi các thí sinh đã sẵn sàng.")
        else:
            self.start_btn.pack_forget()
            self.ready_btn.pack(side="right", padx=(10, 0))
            if self.is_ready:
                self.ready_btn.configure(
                    text="Hủy sẵn sàng",
                    fg_color=theme.SURFACE_ALT,
                    text_color=theme.TEXT_PRIMARY[0],
                    hover_color=theme.BORDER_COLOR
                )
                self.banner_sub.configure(text="Bạn đã SẴN SÀNG! Đang chờ Host bắt đầu bài thi...")
            else:
                self.ready_btn.configure(
                    text="Sẵn sàng",
                    fg_color=theme.CLASSROOM_GREEN,
                    text_color="#ffffff",
                    hover_color=theme.CLASSROOM_GREEN_HOVER
                )
                self.banner_sub.configure(text="Vui lòng nhấn nút 'Sẵn sàng' khi bạn đã chuẩn bị xong.")

    def _on_room_start_event(self, data: Any):
        show_toast(self, "Bài thi đang bắt đầu!")

    def _on_exam_init_data(self, data: Dict[str, Any]):
        self.cleanup()
        self.on_start_exam(data)
