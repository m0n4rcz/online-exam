"""
Authentication (Sign-in & Sign-up) Screen for HUST Exam.
"""

import threading
import customtkinter as ctk
from typing import Callable, Dict, Any
from client.network.client import NetworkClient
from client.ui import theme

class LoginScreen(ctk.CTkFrame):
    def __init__(self, master, network: NetworkClient, on_login_success: Callable[[Dict[str, Any]], None], **kwargs):
        super().__init__(master, fg_color=theme.BG_COLOR, **kwargs)
        self.network = network
        self.on_login_success = on_login_success
        self.is_register_mode = False

        self._build_ui()

    def _build_ui(self):
        # Center card container
        self.center_frame = ctk.CTkFrame(
            self,
            fg_color=theme.SURFACE_COLOR,
            corner_radius=14,
            border_width=1,
            border_color=theme.BORDER_COLOR,
            width=460
        )
        self.center_frame.place(relx=0.5, rely=0.5, anchor="center")

        content = ctk.CTkFrame(self.center_frame, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=32, pady=24)

        # 1. Branding Header
        logo_box = ctk.CTkFrame(content, fg_color="transparent")
        logo_box.pack(pady=(0, 4))

        logo_badge = ctk.CTkLabel(
            logo_box,
            text="HE",
            font=(theme.FONT_FAMILY, 14, "bold"),
            width=36,
            height=36,
            corner_radius=8,
            fg_color=theme.GOOGLE_BLUE,
            text_color="#ffffff"
        )
        logo_badge.pack(side="left", padx=(0, 10))

        title = ctk.CTkLabel(
            logo_box,
            text="HUST Exam",
            font=(theme.FONT_FAMILY, 22, "bold"),
            text_color=theme.TEXT_PRIMARY
        )
        title.pack(side="left")

        self.subtitle_label = ctk.CTkLabel(
            content,
            text="Đăng nhập vào hệ thống thi trắc nghiệm trực tuyến",
            font=theme.FONT_BODY,
            text_color=theme.TEXT_SECONDARY
        )
        self.subtitle_label.pack(pady=(0, 16))

        # 2. Form Fields
        ctk.CTkLabel(content, text="Tên đăng nhập", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.username_entry = ctk.CTkEntry(content, placeholder_text="Nhập username", height=38, font=theme.FONT_BODY)
        self.username_entry.insert(0, "student01")
        self.username_entry.pack(fill="x", pady=(4, 10))

        ctk.CTkLabel(content, text="Mật khẩu", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.password_entry = ctk.CTkEntry(content, placeholder_text="Nhập mật khẩu", height=38, font=theme.FONT_BODY, show="•")
        self.password_entry.insert(0, "student123")
        self.password_entry.pack(fill="x", pady=(4, 10))

        # Register-only fields (Display Name & Email side-by-side to keep card compact)
        self.reg_fields = ctk.CTkFrame(content, fg_color="transparent")

        reg_col1 = ctk.CTkFrame(self.reg_fields, fg_color="transparent")
        reg_col1.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkLabel(reg_col1, text="Họ và tên", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.display_name_entry = ctk.CTkEntry(reg_col1, placeholder_text="Nguyễn Văn A", height=36, font=theme.FONT_BODY)
        self.display_name_entry.pack(fill="x", pady=(4, 0))

        reg_col2 = ctk.CTkFrame(self.reg_fields, fg_color="transparent")
        reg_col2.pack(side="left", fill="x", expand=True, padx=(6, 0))
        ctk.CTkLabel(reg_col2, text="Email", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.email_entry = ctk.CTkEntry(reg_col2, placeholder_text="name@hust.edu.vn", height=36, font=theme.FONT_BODY)
        self.email_entry.pack(fill="x", pady=(4, 0))

        # Server Host & Port
        server_box = ctk.CTkFrame(content, fg_color="transparent")
        server_box.pack(fill="x", pady=(0, 10))

        s_host_col = ctk.CTkFrame(server_box, fg_color="transparent")
        s_host_col.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkLabel(s_host_col, text="Máy chủ", font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_SECONDARY).pack(anchor="w")
        self.host_entry = ctk.CTkEntry(s_host_col, height=34, font=theme.FONT_CAPTION)
        self.host_entry.insert(0, "127.0.0.1")
        self.host_entry.pack(fill="x", pady=(2, 0))

        s_port_col = ctk.CTkFrame(server_box, fg_color="transparent")
        s_port_col.pack(side="left", fill="x", expand=True, padx=(6, 0))
        ctk.CTkLabel(s_port_col, text="Cổng (Port)", font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_SECONDARY).pack(anchor="w")
        self.port_entry = ctk.CTkEntry(s_port_col, height=34, font=theme.FONT_CAPTION)
        self.port_entry.insert(0, "8888")
        self.port_entry.pack(fill="x", pady=(2, 0))

        # Error / Status message
        self.status_lbl = ctk.CTkLabel(content, text="", font=theme.FONT_CAPTION_BOLD, text_color=theme.GOOGLE_RED, wraplength=390)
        self.status_lbl.pack(pady=(0, 8))

        # Submit button
        self.submit_btn = ctk.CTkButton(
            content,
            text="Đăng nhập",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.GOOGLE_BLUE,
            hover_color=theme.GOOGLE_BLUE_HOVER,
            height=40,
            corner_radius=8,
            command=self._on_submit
        )
        self.submit_btn.pack(fill="x", pady=(0, 10))

        # Switch Mode Toggle
        self.toggle_btn = ctk.CTkButton(
            content,
            text="Chưa có tài khoản? Tạo tài khoản mới",
            font=theme.FONT_CAPTION_BOLD,
            fg_color="transparent",
            text_color=theme.GOOGLE_BLUE,
            hover_color=theme.GOOGLE_BLUE_LIGHT,
            height=30,
            command=self._toggle_mode
        )
        self.toggle_btn.pack(fill="x", pady=(0, 10))

        # Quick Demo Accounts selector
        demo_frame = ctk.CTkFrame(content, fg_color=theme.SURFACE_ALT, corner_radius=8)
        demo_frame.pack(fill="x", pady=(2, 0))

        ctk.CTkLabel(demo_frame, text="Tài khoản mẫu:", font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_SECONDARY).pack(anchor="w", padx=10, pady=(6, 4))
        
        btn_box = ctk.CTkFrame(demo_frame, fg_color="transparent")
        btn_box.pack(fill="x", padx=6, pady=(0, 6))

        demos = [
            ("student01", "student123", "Sinh viên A"),
            ("student02", "student123", "Sinh viên B"),
            ("teacher01", "teacher123", "Giảng viên"),
            ("admin", "admin123", "Admin")
        ]

        for u, p, lbl in demos:
            b = ctk.CTkButton(
                btn_box,
                text=u,
                font=theme.FONT_CAPTION,
                width=68,
                height=26,
                corner_radius=6,
                fg_color=theme.SURFACE_COLOR,
                text_color=theme.TEXT_PRIMARY[0],
                hover_color=theme.GOOGLE_BLUE_LIGHT,
                command=lambda user=u, pwd=p: self._fill_demo(user, pwd)
            )
            b.pack(side="left", padx=3, fill="x", expand=True)

    def _fill_demo(self, user: str, pwd: str):
        self.username_entry.delete(0, "end")
        self.username_entry.insert(0, user)
        self.password_entry.delete(0, "end")
        self.password_entry.insert(0, pwd)
        self.status_lbl.configure(text=f"Đã nạp thông tin tài khoản '{user}'", text_color=theme.CLASSROOM_GREEN)

    def _toggle_mode(self):
        self.is_register_mode = not self.is_register_mode
        if self.is_register_mode:
            self.subtitle_label.configure(text="Đăng ký tài khoản mới trong hệ thống thi")
            self.reg_fields.pack(fill="x", before=self.status_lbl, pady=(0, 10))
            self.submit_btn.configure(text="Tạo tài khoản")
            self.toggle_btn.configure(text="Đã có tài khoản? Quay lại đăng nhập")
        else:
            self.subtitle_label.configure(text="Đăng nhập để vào hệ thống thi trực tuyến HUST")
            self.reg_fields.pack_forget()
            self.submit_btn.configure(text="Đăng nhập")
            self.toggle_btn.configure(text="Chưa có tài khoản? Tạo tài khoản mới")
        self.status_lbl.configure(text="")

    def _on_submit(self):
        user = self.username_entry.get().strip()
        pwd = self.password_entry.get().strip()
        host = self.host_entry.get().strip() or "127.0.0.1"
        try:
            port = int(self.port_entry.get().strip() or "8888")
        except ValueError:
            self.status_lbl.configure(text="Cổng port không hợp lệ!", text_color=theme.GOOGLE_RED)
            return

        if not user or not pwd:
            self.status_lbl.configure(text="Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu!", text_color=theme.GOOGLE_RED)
            return

        self.submit_btn.configure(state="disabled", text="Đang xử lý...")
        self.status_lbl.configure(text="Đang kết nối tới máy chủ...", text_color=theme.GOOGLE_BLUE)

        threading.Thread(target=self._process_auth, args=(user, pwd, host, port), daemon=True).start()

    def _process_auth(self, user: str, pwd: str, host: str, port: int):
        try:
            if not self.network.is_connected() or self.network.server_host != host or self.network.server_port != port:
                if not self.network.connect(host, port, timeout=4.0):
                    self._show_error("Không thể kết nối tới máy chủ C Socket Server!")
                    return

            if self.is_register_mode:
                display_name = self.display_name_entry.get().strip() or user
                email = self.email_entry.get().strip()
                res = self.network.register(user, pwd, display_name, email)
                if res.get("success"):
                    # After register, auto login
                    login_res = self.network.login(user, pwd)
                    self._dispatch_success(login_res)
                else:
                    self._show_error(res.get("message", "Đăng ký thất bại"))
            else:
                login_res = self.network.login(user, pwd)
                if login_res.get("success"):
                    self._dispatch_success(login_res)
                else:
                    self._show_error(login_res.get("message", "Sai tài khoản hoặc mật khẩu!"))
        except Exception as e:
            self._show_error(str(e))

    def _show_error(self, err_msg: str):
        def _ui():
            self.submit_btn.configure(
                state="normal", 
                text="Tạo tài khoản" if self.is_register_mode else "Đăng nhập"
            )
            self.status_lbl.configure(text=err_msg, text_color=theme.GOOGLE_RED)
        self.after(0, _ui)

    def _dispatch_success(self, login_res: Dict[str, Any]):
        def _ui():
            self.submit_btn.configure(state="normal", text="Thành công!")
            self.status_lbl.configure(text="Đăng nhập thành công!", text_color=theme.CLASSROOM_GREEN)
            self.on_login_success(login_res)
        self.after(0, _ui)
