"""
Top Navigation Bar Component for HUST Exam.
Features concise branding, navigation tabs, connection status indicator,
and current user profile badge with role chip and logout action.
"""

import customtkinter as ctk
from typing import Callable, Optional, Dict, Any
from client.ui import theme

class TopBar(ctk.CTkFrame):
    def __init__(self, master, on_tab_change: Callable[[str], None], on_logout: Callable[[], None],
                 on_profile: Optional[Callable[[], None]] = None, **kwargs):
        super().__init__(master, fg_color=theme.SURFACE_COLOR, height=62, corner_radius=0, border_width=1, border_color=theme.BORDER_COLOR, **kwargs)
        self.pack_propagate(False)
        self.on_tab_change = on_tab_change
        self.on_logout = on_logout
        self.on_profile = on_profile
        
        self.active_tab = "rooms"
        self.tab_buttons: Dict[str, ctk.CTkButton] = {}
        
        self._build_ui()

    def _build_ui(self):
        # 1. Left Brand / Logo
        left_box = ctk.CTkFrame(self, fg_color="transparent")
        left_box.pack(side="left", padx=(18, 16), pady=8)

        logo_badge = ctk.CTkLabel(
            left_box,
            text="HE",
            font=(theme.FONT_FAMILY, 13, "bold"),
            width=34,
            height=34,
            corner_radius=8,
            fg_color=theme.GOOGLE_BLUE,
            text_color="#ffffff"
        )
        logo_badge.pack(side="left", padx=(0, 10))
        
        brand_frame = ctk.CTkFrame(left_box, fg_color="transparent")
        brand_frame.pack(side="left")
        
        app_title = ctk.CTkLabel(
            brand_frame, 
            text="HUST Exam", 
            font=theme.FONT_TITLE,
            text_color=theme.TEXT_PRIMARY
        )
        app_title.pack(anchor="w")
        
        app_sub = ctk.CTkLabel(
            brand_frame,
            text="Thi trắc nghiệm trực tuyến",
            font=theme.FONT_CAPTION,
            text_color=theme.TEXT_MUTED
        )
        app_sub.pack(anchor="w")

        # 2. Navigation Tabs (Center-Left)
        self.nav_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.nav_frame.pack(side="left", fill="y", padx=6, pady=12)
        
        tabs = [
            ("rooms", "Phòng thi"),
            ("practice", "Luyện tập"),
            ("questions", "Câu hỏi"),
            ("grades", "Kết quả"),
            ("leaderboard", "Xếp hạng"),
            ("logs", "Nhật ký"),
            ("admin", "Quản trị")
        ]
        
        for key, label in tabs:
            btn = ctk.CTkButton(
                self.nav_frame,
                text=label,
                font=theme.FONT_BODY_BOLD,
                fg_color=theme.GOOGLE_BLUE_LIGHT if key == self.active_tab else "transparent",
                text_color=theme.GOOGLE_BLUE if key == self.active_tab else theme.TEXT_SECONDARY[0],
                hover_color=theme.GOOGLE_BLUE_LIGHT,
                corner_radius=8,
                width=78,
                height=36,
                command=lambda k=key: self._on_tab_click(k)
            )
            self.tab_buttons[key] = btn
            if key not in ("questions", "admin"):
                btn.pack(side="left", padx=2)

        # 3. Right Status & Profile Area
        self.right_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.right_frame.pack(side="right", padx=16, pady=8)
        
        # Connection status pill
        self.conn_frame = ctk.CTkFrame(self.right_frame, fg_color=theme.SURFACE_ALT, corner_radius=8, height=32)
        self.conn_frame.pack(side="left", padx=(0, 10))
        
        self.conn_label = ctk.CTkLabel(self.conn_frame, text="127.0.0.1:8888", font=theme.FONT_CAPTION_BOLD, text_color=theme.CLASSROOM_GREEN)
        self.conn_label.pack(side="left", padx=8, pady=4)
        
        # User profile badge
        self.profile_box = ctk.CTkFrame(self.right_frame, fg_color="transparent")
        self.profile_box.pack(side="left")
        
        self.avatar_label = ctk.CTkLabel(
            self.profile_box,
            text="?",
            width=34,
            height=34,
            corner_radius=17,
            fg_color=theme.GOOGLE_BLUE,
            text_color="#ffffff",
            font=theme.FONT_SUBTITLE
        )
        self.avatar_label.pack(side="left", padx=(0, 8))
        
        self.user_meta_frame = ctk.CTkFrame(self.profile_box, fg_color="transparent")
        self.user_meta_frame.pack(side="left", padx=(0, 10))
        
        self.user_name_label = ctk.CTkLabel(
            self.user_meta_frame,
            text="Khách",
            font=theme.FONT_BODY_BOLD,
            text_color=theme.TEXT_PRIMARY
        )
        self.user_name_label.pack(anchor="w")
        
        self.role_badge = ctk.CTkLabel(
            self.user_meta_frame,
            text="GUEST",
            font=(theme.FONT_FAMILY, 9, "bold"),
            fg_color=theme.SURFACE_ALT,
            text_color=theme.TEXT_SECONDARY,
            corner_radius=6,
            padx=6,
            pady=1
        )
        self.role_badge.pack(anchor="w")
        
        # Profile button
        self.profile_btn = ctk.CTkButton(
            self.right_frame,
            text="Hồ sơ",
            font=theme.FONT_CAPTION_BOLD,
            fg_color=theme.SURFACE_ALT,
            text_color=theme.TEXT_PRIMARY[0],
            hover_color=theme.GOOGLE_BLUE_LIGHT,
            width=62,
            height=32,
            corner_radius=8,
            command=lambda: self.on_profile() if self.on_profile else None
        )
        self.profile_btn.pack(side="left", padx=(0, 6))

        # Logout button
        self.logout_btn = ctk.CTkButton(
            self.right_frame,
            text="Đăng xuất",
            font=theme.FONT_CAPTION_BOLD,
            fg_color=theme.SURFACE_ALT,
            text_color=theme.TEXT_PRIMARY[0],
            hover_color=theme.GOOGLE_RED_LIGHT,
            width=78,
            height=32,
            corner_radius=8,
            command=self.on_logout
        )
        self.logout_btn.pack(side="left")

    def _on_tab_click(self, key: str):
        self.set_active_tab(key)
        self.on_tab_change(key)

    def set_active_tab(self, key: str):
        self.active_tab = key
        for k, btn in self.tab_buttons.items():
            if k == key:
                btn.configure(
                    fg_color=theme.GOOGLE_BLUE_LIGHT,
                    text_color=theme.GOOGLE_BLUE
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    text_color=theme.TEXT_SECONDARY[0]
                )

    def update_user(self, user: Optional[Dict[str, Any]]):
        if user:
            raw_name = user.get("display_name") or user.get("username", "Người dùng")
            name = (raw_name[:16] + "...") if len(raw_name) > 18 else raw_name
            role = user.get("role", "STUDENT")
            initial = raw_name[0].upper() if raw_name else "U"
            
            self.avatar_label.configure(text=initial)
            self.user_name_label.configure(text=name)
            
            # Role styling
            role_upper = role.upper()
            if role_upper == "ADMIN":
                self.role_badge.configure(text="ADMIN", fg_color=theme.GOOGLE_RED_LIGHT, text_color=theme.GOOGLE_RED)
                self.avatar_label.configure(fg_color=theme.GOOGLE_RED)
            elif role_upper == "TEACHER":
                self.role_badge.configure(text="GIẢNG VIÊN", fg_color=theme.CLASSROOM_GREEN_LIGHT, text_color=theme.CLASSROOM_GREEN)
                self.avatar_label.configure(fg_color=theme.CLASSROOM_GREEN)
            else:
                self.role_badge.configure(text="SINH VIÊN", fg_color=theme.GOOGLE_BLUE_LIGHT, text_color=theme.GOOGLE_BLUE)
                self.avatar_label.configure(fg_color=theme.GOOGLE_BLUE)

            # Re-pack navigation tabs strictly according to RBAC role
            for btn in self.tab_buttons.values():
                btn.pack_forget()
            visible_keys = ["rooms", "practice"]
            if role_upper in ("TEACHER", "ADMIN"):
                visible_keys.append("questions")
            visible_keys.extend(["grades", "leaderboard", "logs"])
            if role_upper == "ADMIN":
                visible_keys.append("admin")
            for k in visible_keys:
                if k in self.tab_buttons:
                    self.tab_buttons[k].pack(side="left", padx=2)
                
            self.profile_box.pack(side="left")
            self.profile_btn.pack(side="left", padx=(0, 6))
            self.logout_btn.pack(side="left")
        else:
            self.avatar_label.configure(text="?")
            self.user_name_label.configure(text="Chưa đăng nhập")
            self.role_badge.configure(text="GUEST", fg_color=theme.SURFACE_ALT, text_color=theme.TEXT_SECONDARY)
            self.profile_btn.pack_forget()
            self.logout_btn.pack_forget()

    def update_connection(self, is_connected: bool, address: str = "127.0.0.1:8888"):
        if is_connected:
            self.conn_label.configure(text=address, text_color=theme.CLASSROOM_GREEN)
        else:
            self.conn_label.configure(text="Mất kết nối", text_color=theme.GOOGLE_RED)
