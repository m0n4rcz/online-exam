"""
Exam Room Card Component for HUST Exam.
Clean, minimal card layout with a top accent bar, clear status badge, and non-overlapping metadata.
"""

import customtkinter as ctk
from typing import Dict, Any, Callable
from client.ui import theme

class RoomCard(ctk.CTkFrame):
    def __init__(self, master, room_data: Dict[str, Any], card_index: int, on_enter: Callable[[Dict[str, Any]], None],
                 is_admin: bool = False, on_admin_end: Callable[[Dict[str, Any]], None] = None, **kwargs):
        super().__init__(
            master, 
            fg_color=theme.SURFACE_COLOR, 
            corner_radius=12, 
            border_width=1, 
            border_color=theme.BORDER_COLOR, 
            width=300,
            **kwargs
        )
        self.room_data = room_data
        self.on_enter = on_enter
        self.is_admin = is_admin
        self.on_admin_end = on_admin_end
        self.cover = theme.get_cover_for_index(card_index)
        
        self._build_ui()

    def _build_ui(self):
        # 1. Clean Top Accent Strip
        strip = ctk.CTkFrame(self, fg_color=self.cover["bg"], height=6, corner_radius=0)
        strip.pack(fill="x", side="top", padx=1, pady=(1, 0))

        # 2. Card Body
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16, pady=14)

        status = self.room_data.get("status", "NOT_STARTED")
        if status == "IN_PROGRESS":
            st_text = "ĐANG THI"
            st_bg = theme.GOOGLE_YELLOW_LIGHT
            st_fg = theme.GOOGLE_YELLOW
        elif status == "FINISHED":
            st_text = "KẾT THÚC"
            st_bg = theme.SURFACE_ALT
            st_fg = theme.TEXT_MUTED
        else:
            st_text = "SẴN SÀNG"
            st_bg = theme.CLASSROOM_GREEN_LIGHT
            st_fg = theme.CLASSROOM_GREEN

        # Top row: Topic tag + Status chip
        top_row = ctk.CTkFrame(body, fg_color="transparent")
        top_row.pack(fill="x", pady=(0, 8))

        topic_text = self.room_data.get("topic", "ALL")
        ctk.CTkLabel(
            top_row,
            text=topic_text,
            font=theme.FONT_CAPTION_BOLD,
            text_color=theme.GOOGLE_BLUE,
            fg_color=theme.GOOGLE_BLUE_LIGHT,
            corner_radius=6,
            padx=8,
            pady=2
        ).pack(side="left")

        ctk.CTkLabel(
            top_row,
            text=st_text,
            font=(theme.FONT_FAMILY, 10, "bold"),
            fg_color=st_bg,
            text_color=st_fg,
            corner_radius=6,
            padx=8,
            pady=2
        ).pack(side="right")

        # Room Name
        name_str = self.room_data.get("roomName", "Phòng thi")
        if len(name_str) > 30:
            name_str = name_str[:28] + "..."
        ctk.CTkLabel(
            body,
            text=name_str,
            font=theme.FONT_TITLE,
            text_color=theme.TEXT_PRIMARY,
            anchor="w"
        ).pack(fill="x", pady=(0, 2))

        # Room Code + Host
        code_str = self.room_data.get("roomCode", "")
        host_name = self.room_data.get("hostDisplayName") or self.room_data.get("hostUsername", "Giảng viên")
        if len(host_name) > 20:
            host_name = host_name[:18] + "..."
        ctk.CTkLabel(
            body,
            text=f"Mã: {code_str}  •  Giảng viên: {host_name}",
            font=theme.FONT_CAPTION,
            text_color=theme.TEXT_SECONDARY,
            anchor="w"
        ).pack(fill="x", pady=(0, 12))

        # Metadata summary box
        dur = self.room_data.get("durationMinutes", 10)
        q_cnt = self.room_data.get("questionCount", 5)
        curr_p = self.room_data.get("currentParticipants", 1)
        max_p = self.room_data.get("maxParticipants", 30)
        has_pass = self.room_data.get("hasPassword", False)
        diff = self.room_data.get("difficulty", "ALL")

        meta_box = ctk.CTkFrame(body, fg_color=theme.SURFACE_ALT, corner_radius=8)
        meta_box.pack(fill="x", pady=(0, 12))

        meta_inner = ctk.CTkFrame(meta_box, fg_color="transparent")
        meta_inner.pack(fill="x", padx=10, pady=8)

        ctk.CTkLabel(
            meta_inner,
            text=f"{dur} phút  •  {q_cnt} câu  •  Độ khó: {diff}",
            font=theme.FONT_CAPTION,
            text_color=theme.TEXT_SECONDARY,
            anchor="w"
        ).pack(fill="x")

        part_text = f"Thí sinh: {curr_p}/{max_p}"
        if has_pass:
            part_text += "  •  Có mật khẩu"
        if (self.room_data.get("questionScope") or "ALL").upper() == "MINE":
            part_text += "  •  Đề riêng GV"
        ctk.CTkLabel(
            meta_inner,
            text=part_text,
            font=theme.FONT_CAPTION_BOLD,
            text_color=theme.TEXT_PRIMARY,
            anchor="w"
        ).pack(fill="x", pady=(2, 0))

        # 3. Bottom Action Button
        btn_cmd = lambda: self.on_enter(self.room_data)
        if status == "IN_PROGRESS":
            if self.is_admin and self.on_admin_end:
                btn_text = "Kết thúc phòng (Admin)"
                btn_fg = theme.GOOGLE_RED
                btn_tc = "#ffffff"
                btn_hover = theme.GOOGLE_RED_HOVER
                btn_state = "normal"
                btn_cmd = lambda: self.on_admin_end(self.room_data)
            else:
                btn_text = "Đang trong giờ thi"
                btn_fg = theme.SURFACE_ALT
                btn_tc = theme.TEXT_MUTED[0]
                btn_hover = theme.SURFACE_ALT
                btn_state = "disabled"
        elif status == "FINISHED":
            btn_text = "Xem kết quả"
            btn_fg = theme.SURFACE_ALT
            btn_tc = theme.GOOGLE_BLUE
            btn_hover = theme.GOOGLE_BLUE_LIGHT
            btn_state = "normal"
        else:
            btn_text = "Vào phòng thi"
            btn_fg = theme.GOOGLE_BLUE
            btn_tc = "#ffffff"
            btn_hover = theme.GOOGLE_BLUE_HOVER
            btn_state = "normal"

        action_btn = ctk.CTkButton(
            body,
            text=btn_text,
            font=theme.FONT_BODY_BOLD,
            fg_color=btn_fg,
            text_color=btn_tc,
            hover_color=btn_hover,
            state=btn_state,
            corner_radius=8,
            height=36,
            command=btn_cmd
        )
        action_btn.pack(fill="x", side="bottom")
