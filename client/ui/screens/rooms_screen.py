"""
Exam Rooms Lobby Screen for HUST Exam.
Presents active exam rooms with search, topic filtering, create room modal, and join room modal.
"""

import threading
import customtkinter as ctk
from typing import Callable, Dict, Any, List, Optional
from client.network.client import NetworkClient
from client.ui import theme
from client.ui.components.room_card import RoomCard
from client.ui.components.dialogs import CreateRoomDialog, JoinRoomDialog, RoomResultsDialog, ConfirmDialog
from client.ui.components.toast import show_toast

class RoomsScreen(ctk.CTkFrame):
    def __init__(self, master, network: NetworkClient, on_enter_room: Callable[[str, Dict[str, Any]], None], **kwargs):
        super().__init__(master, fg_color=theme.BG_COLOR, **kwargs)
        self.network = network
        self.on_enter_room = on_enter_room
        self.all_rooms: List[Dict[str, Any]] = []

        self._build_ui()

    def _build_ui(self):
        # 1. Top Action Bar
        top_bar = ctk.CTkFrame(self, fg_color=theme.SURFACE_COLOR, height=72, corner_radius=0, border_width=1, border_color=theme.BORDER_COLOR)
        top_bar.pack(fill="x", side="top")
        top_bar.pack_propagate(False)

        inner_top = ctk.CTkFrame(top_bar, fg_color="transparent")
        inner_top.pack(fill="both", expand=True, padx=24, pady=12)

        # Title & Subtitle
        title_box = ctk.CTkFrame(inner_top, fg_color="transparent")
        title_box.pack(side="left")

        ctk.CTkLabel(
            title_box,
            text="Phòng thi trực tuyến",
            font=theme.FONT_TITLE,
            text_color=theme.TEXT_PRIMARY
        ).pack(anchor="w")

        self.room_count_lbl = ctk.CTkLabel(
            title_box,
            text="Đang tải danh sách phòng thi...",
            font=theme.FONT_CAPTION,
            text_color=theme.TEXT_SECONDARY
        )
        self.room_count_lbl.pack(anchor="w")

        # Action Buttons (Right)
        actions_box = ctk.CTkFrame(inner_top, fg_color="transparent")
        actions_box.pack(side="right")

        # Refresh button
        refresh_btn = ctk.CTkButton(
            actions_box,
            text="Làm mới",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.SURFACE_ALT,
            text_color=theme.TEXT_PRIMARY[0],
            hover_color=theme.BORDER_COLOR,
            width=96,
            height=38,
            corner_radius=8,
            command=self.refresh_rooms
        )
        refresh_btn.pack(side="left", padx=6)

        # Join by code button
        join_btn = ctk.CTkButton(
            actions_box,
            text="Nhập mã phòng",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.SURFACE_ALT,
            text_color=theme.GOOGLE_BLUE,
            hover_color=theme.GOOGLE_BLUE_LIGHT,
            width=128,
            height=38,
            corner_radius=8,
            command=self._open_join_dialog
        )
        join_btn.pack(side="left", padx=6)

        # Create room button (TEACHER / ADMIN only)
        if self._can_create_room():
            create_btn = ctk.CTkButton(
                actions_box,
                text="+ Tạo phòng mới",
                font=theme.FONT_BODY_BOLD,
                fg_color=theme.CLASSROOM_GREEN,
                hover_color=theme.CLASSROOM_GREEN_HOVER,
                text_color="#ffffff",
                width=136,
                height=38,
                corner_radius=8,
                command=self._open_create_dialog
            )
            create_btn.pack(side="left", padx=(6, 0))

        # 2. Filter & Search Toolbar
        filter_bar = ctk.CTkFrame(self, fg_color="transparent", height=48)
        filter_bar.pack(fill="x", padx=24, pady=(16, 8))

        # Search Entry
        self.search_entry = ctk.CTkEntry(
            filter_bar,
            placeholder_text="Tìm kiếm theo tên phòng, chủ đề, mã phòng...",
            font=theme.FONT_BODY,
            height=38,
            width=340
        )
        self.search_entry.pack(side="left", padx=(0, 12))
        self.search_entry.bind("<KeyRelease>", lambda e: self._apply_filters())

        # Topic Filter Dropdown
        ctk.CTkLabel(filter_bar, text="Chủ đề:", font=theme.FONT_BODY_BOLD, text_color=theme.TEXT_SECONDARY).pack(side="left", padx=(0, 6))
        self.topic_filter = ctk.CTkComboBox(
            filter_bar,
            values=["TẤT CẢ", "Computer Networking", "Database Systems", "Operating Systems", "Data Structures & Algorithms", "Java Core"],
            font=theme.FONT_BODY,
            height=38,
            width=230,
            command=lambda v: self._apply_filters()
        )
        self.topic_filter.set("TẤT CẢ")
        self.topic_filter.pack(side="left", padx=(0, 12))

        # 3. Scrollable Grid Container
        self.scroll_frame = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll_frame.pack(fill="both", expand=True, padx=20, pady=(0, 16))

        # Cards container frame inside scroll
        self.grid_container = ctk.CTkFrame(self.scroll_frame, fg_color="transparent")
        self.grid_container.pack(fill="both", expand=True)

    def _can_create_room(self) -> bool:
        role = (self.network.current_user or {}).get("role", "STUDENT").upper()
        return role in ("TEACHER", "ADMIN")

    def _is_admin(self) -> bool:
        role = (self.network.current_user or {}).get("role", "STUDENT").upper()
        return role == "ADMIN"

    def refresh_rooms(self):
        self.room_count_lbl.configure(text="Đang làm mới...")
        threading.Thread(target=self._fetch_rooms, daemon=True).start()

    def _fetch_rooms(self):
        try:
            rooms = self.network.get_room_list()
            self.after(0, lambda r=rooms: self._on_rooms_loaded(r))
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda msg=err_msg: self._on_rooms_error(msg))

    def _on_rooms_loaded(self, rooms: List[Dict[str, Any]]):
        self.all_rooms = rooms
        self._apply_filters()

    def _on_rooms_error(self, err: str):
        self.room_count_lbl.configure(text="Lỗi khi tải danh sách phòng.")
        show_toast(self, f"Không thể tải danh sách phòng: {err}")

    def _apply_filters(self):
        query = self.search_entry.get().strip().lower()
        topic = self.topic_filter.get()

        filtered = []
        for r in self.all_rooms:
            r_topic = r.get("topic", "ALL").upper()
            if topic != "TẤT CẢ" and r_topic != topic.upper() and r_topic != "ALL":
                continue
            name = (r.get("roomName") or "").lower()
            host = (r.get("hostDisplayName") or r.get("hostUsername") or "").lower()
            code = (r.get("roomCode") or "").lower()
            if query and (query not in name and query not in host and query not in code):
                continue
            filtered.append(r)

        self._render_grid(filtered)

    def _render_grid(self, rooms: List[Dict[str, Any]]):
        # Clear existing
        for child in self.grid_container.winfo_children():
            child.destroy()

        self.room_count_lbl.configure(text=f"Hiện có {len(rooms)} phòng thi đang hoạt động")

        if not rooms:
            empty_box = ctk.CTkFrame(self.grid_container, fg_color=theme.SURFACE_COLOR, corner_radius=12, border_width=1, border_color=theme.BORDER_COLOR)
            empty_box.pack(fill="x", padx=40, pady=36)

            inner = ctk.CTkFrame(empty_box, fg_color="transparent")
            inner.pack(padx=40, pady=48)

            ctk.CTkLabel(inner, text="Chưa có phòng thi nào phù hợp", font=theme.FONT_TITLE, text_color=theme.TEXT_PRIMARY).pack(pady=(0, 6))
            if self._can_create_room():
                ctk.CTkLabel(inner, text="Hãy tạo phòng thi mới hoặc tham gia bằng mã phòng để bắt đầu.", font=theme.FONT_BODY, text_color=theme.TEXT_SECONDARY).pack(pady=(0, 18))
                ctk.CTkButton(
                    inner,
                    text="+ Tạo phòng thi ngay",
                    font=theme.FONT_BODY_BOLD,
                    fg_color=theme.GOOGLE_BLUE,
                    hover_color=theme.GOOGLE_BLUE_HOVER,
                    corner_radius=8,
                    height=38,
                    width=180,
                    command=self._open_create_dialog
                ).pack()
            else:
                ctk.CTkLabel(inner, text="Hãy nhập mã phòng do giảng viên cung cấp để tham gia thi.", font=theme.FONT_BODY, text_color=theme.TEXT_SECONDARY).pack(pady=(0, 18))
                ctk.CTkButton(
                    inner,
                    text="Nhập mã phòng",
                    font=theme.FONT_BODY_BOLD,
                    fg_color=theme.GOOGLE_BLUE,
                    hover_color=theme.GOOGLE_BLUE_HOVER,
                    corner_radius=8,
                    height=38,
                    width=160,
                    command=self._open_join_dialog
                ).pack()
            return

        # Render 3 columns responsive grid
        columns = 3
        is_adm = self._is_admin()
        for c in range(columns):
            self.grid_container.grid_columnconfigure(c, weight=1, uniform="room_col")
        for i, room in enumerate(rooms):
            row = i // columns
            col = i % columns
            card = RoomCard(
                self.grid_container,
                room,
                card_index=i,
                on_enter=self._handle_card_click,
                is_admin=is_adm,
                on_admin_end=self._confirm_admin_end_room,
            )
            card.grid(row=row, column=col, padx=10, pady=10, sticky="nsew")

    def _confirm_admin_end_room(self, room: Dict[str, Any]):
        code = room.get("roomCode", "")
        name = room.get("roomName", code)
        ConfirmDialog(
            self.winfo_toplevel(),
            title_text=f"Kết thúc phòng thi {code}",
            message=f"Bạn đang dùng quyền ADMIN để kết thúc phòng '{name}' ({code}).\nTất cả thí sinh đang thi sẽ bị thu bài ngay lập tức?",
            on_confirm=lambda: self._do_admin_end_room(code),
            confirm_text="Kết thúc phòng",
            is_destructive=True,
        )

    def _do_admin_end_room(self, code: str):
        def _worker():
            try:
                self.network.host_end_exam(code)
                self.after(0, lambda: show_toast(self, f"ADMIN đã kết thúc phòng {code}."))
                self.after(0, self.refresh_rooms)
            except Exception as e:
                err_msg = str(e)
                self.after(0, lambda msg=err_msg: show_toast(self, f"Không thể kết thúc phòng: {msg}"))
        threading.Thread(target=_worker, daemon=True).start()

    def _open_create_dialog(self):
        CreateRoomDialog(self.winfo_toplevel(), on_create=self._do_create_room)

    def _open_join_dialog(self, initial_code: str = ""):
        JoinRoomDialog(self.winfo_toplevel(), on_join=self._do_join_room, initial_code=initial_code)

    def _handle_card_click(self, room: Dict[str, Any]):
        code = room.get("roomCode", "")
        status = room.get("status", "NOT_STARTED")
        if status == "FINISHED":
            show_toast(self, f"Đang tải kết quả phòng {code}...")
            threading.Thread(target=self._async_load_completed_result, args=(code,), daemon=True).start()
            return
        has_pwd = room.get("hasPassword", False)
        if has_pwd:
            self._open_join_dialog(initial_code=code)
        else:
            self._do_join_room(code, "")

    def _async_load_completed_result(self, code: str):
        try:
            res = self.network.get_completed_room_result(code)
            self.after(0, lambda r=res: RoomResultsDialog(self.winfo_toplevel(), r))
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda msg=err_msg: show_toast(self, f"Không thể tải kết quả phòng: {msg}"))

    def _do_create_room(self, data: Dict[str, Any]):
        show_toast(self, "Đang khởi tạo phòng thi...")
        threading.Thread(target=self._async_create, args=(data,), daemon=True).start()

    def _async_create(self, data: Dict[str, Any]):
        try:
            res = self.network.create_room(
                room_name=data["room_name"],
                duration_minutes=data["duration_minutes"],
                question_count=data["question_count"],
                topic=data["topic"],
                difficulty=data["difficulty"],
                max_participants=data["max_participants"],
                room_password=data["room_password"],
                question_scope=data.get("question_scope", "ALL")
            )
            if res.get("success"):
                code = res.get("roomCode", "")
                self.after(0, lambda c=code, r=res: self.on_enter_room(c, r))
            else:
                msg = res.get("message", "Tạo phòng thất bại!")
                self.after(0, lambda m=msg: show_toast(self, m))
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda msg=err_msg: show_toast(self, f"Lỗi tạo phòng: {msg}"))

    def _do_join_room(self, code: str, password: str):
        show_toast(self, f"Đang tham gia phòng {code}...")
        threading.Thread(target=self._async_join, args=(code, password), daemon=True).start()

    def _async_join(self, code: str, password: str):
        try:
            res = self.network.join_room(code, password)
            if res.get("success"):
                self.after(0, lambda c=code, r=res: self.on_enter_room(c, r))
            else:
                msg = res.get("message", "Không thể tham gia phòng!")
                self.after(0, lambda m=msg: show_toast(self, m))
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda msg=err_msg: show_toast(self, f"Lỗi: {msg}"))
