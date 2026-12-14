"""
Question Bank Management Screen for HUST Exam.
RBAC:
- TEACHER: can view public & own questions; can create, edit, and delete ONLY their own questions.
- ADMIN: can view, create, edit, and delete ALL questions across all authors (system, teachers, admins).
"""

import threading
import customtkinter as ctk
from typing import Callable, Dict, Any, List, Optional
from client.network.client import NetworkClient
from client.ui import theme
from client.ui.components.dialogs import ConfirmDialog, _make_modal
from client.ui.components.toast import show_toast

CATEGORIES = [
    "Computer Networking",
    "Database Systems",
    "Operating Systems",
    "Data Structures & Algorithms",
    "Java Core",
]
DIFFICULTIES = ["EASY", "MEDIUM", "HARD"]


class QuestionEditorDialog(ctk.CTkToplevel):
    def __init__(self, parent, on_save: Callable[[Dict[str, Any]], None], question: Optional[Dict[str, Any]] = None):
        super().__init__(parent)
        self.question = question
        self.on_save = on_save
        is_edit = question is not None

        self.title("Chỉnh sửa câu hỏi" if is_edit else "Tạo câu hỏi mới")
        self.geometry("620x680")
        self.resizable(False, False)
        self.configure(fg_color=theme.SURFACE_COLOR)

        _make_modal(self, parent)
        self._build_ui()

        self.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - 620) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 680) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _build_ui(self):
        q = self.question or {}
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=26, pady=20)

        header_txt = f"Chỉnh sửa câu hỏi #{q.get('id')}" if self.question else "Tạo câu hỏi trắc nghiệm mới"
        ctk.CTkLabel(container, text=header_txt, font=theme.FONT_TITLE, text_color=theme.TEXT_PRIMARY).pack(anchor="w", pady=(0, 2))
        ctk.CTkLabel(
            container,
            text="Câu hỏi có thể dùng cho phòng thi do bạn tạo hoặc chia sẻ cho cả hệ thống.",
            font=theme.FONT_CAPTION,
            text_color=theme.TEXT_SECONDARY,
        ).pack(anchor="w", pady=(0, 12))

        # Category, Difficulty, Correct Option row
        row_meta = ctk.CTkFrame(container, fg_color="transparent")
        row_meta.pack(fill="x", pady=(0, 10))

        col1 = ctk.CTkFrame(row_meta, fg_color="transparent")
        col1.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkLabel(col1, text="Chủ đề", font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.cat_combo = ctk.CTkComboBox(col1, values=CATEGORIES, height=34, font=theme.FONT_BODY)
        self.cat_combo.set(q.get("category") if q.get("category") in CATEGORIES else CATEGORIES[0])
        self.cat_combo.pack(fill="x", pady=(3, 0))

        col2 = ctk.CTkFrame(row_meta, fg_color="transparent")
        col2.pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkLabel(col2, text="Độ khó", font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.diff_combo = ctk.CTkComboBox(col2, values=DIFFICULTIES, height=34, font=theme.FONT_BODY)
        self.diff_combo.set(q.get("difficulty") if q.get("difficulty") in DIFFICULTIES else "MEDIUM")
        self.diff_combo.pack(fill="x", pady=(3, 0))

        col3 = ctk.CTkFrame(row_meta, fg_color="transparent")
        col3.pack(side="left", fill="x", expand=True, padx=(8, 0))
        ctk.CTkLabel(col3, text="Đáp án đúng", font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.corr_combo = ctk.CTkComboBox(col3, values=["A", "B", "C", "D"], height=34, font=theme.FONT_BODY)
        self.corr_combo.set((q.get("correctOption") or "A").upper())
        self.corr_combo.pack(fill="x", pady=(3, 0))

        # Question Content
        ctk.CTkLabel(container, text="Nội dung câu hỏi", font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        self.content_box = ctk.CTkTextbox(container, height=84, font=theme.FONT_BODY, border_width=1, border_color=theme.BORDER_COLOR)
        self.content_box.pack(fill="x", pady=(3, 10))
        if q.get("content"):
            self.content_box.insert("1.0", q["content"])

        # 4 Options
        self.opt_entries: Dict[str, ctk.CTkEntry] = {}
        for opt, key in [("A", "optionA"), ("B", "optionB"), ("C", "optionC"), ("D", "optionD")]:
            opt_row = ctk.CTkFrame(container, fg_color="transparent")
            opt_row.pack(fill="x", pady=3)
            ctk.CTkLabel(opt_row, text=f"Đáp án {opt}:", width=76, font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_PRIMARY, anchor="w").pack(side="left")
            entry = ctk.CTkEntry(opt_row, height=34, font=theme.FONT_BODY, placeholder_text=f"Nhập nội dung đáp án {opt}...")
            if q.get(key):
                entry.insert(0, q[key])
            entry.pack(side="left", fill="x", expand=True)
            self.opt_entries[opt] = entry

        # Explanation
        ctk.CTkLabel(container, text="Giải thích đáp án (tùy chọn)", font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_PRIMARY).pack(anchor="w", pady=(8, 0))
        self.exp_entry = ctk.CTkEntry(container, height=34, font=theme.FONT_BODY, placeholder_text="Giải thích ngắn vì sao đáp án này đúng...")
        if q.get("explanation"):
            self.exp_entry.insert(0, q["explanation"])
        self.exp_entry.pack(fill="x", pady=(3, 10))

        # Exam-only toggle (isPublic = not exam_only)
        self.exam_only_var = ctk.BooleanVar(value=(not q.get("isPublic", True)))
        self.exam_only_chk = ctk.CTkCheckBox(
            container,
            text="Chỉ dùng trong phòng thi (ẩn khỏi chế độ Tự luyện của học sinh)",
            variable=self.exam_only_var,
            font=theme.FONT_BODY,
            text_color=theme.TEXT_PRIMARY,
        )
        self.exam_only_chk.pack(anchor="w", pady=(2, 8))

        self.err_lbl = ctk.CTkLabel(container, text="", font=theme.FONT_CAPTION, text_color=theme.GOOGLE_RED, wraplength=560)
        self.err_lbl.pack(anchor="w", pady=(0, 6))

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
            command=self.destroy,
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(
            btn_frame,
            text="Lưu câu hỏi" if self.question else "Tạo câu hỏi",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.CLASSROOM_GREEN,
            hover_color=theme.CLASSROOM_GREEN_HOVER,
            text_color="#ffffff",
            height=38,
            command=self._handle_submit,
        ).pack(side="left", fill="x", expand=True, padx=(6, 0))

    def _handle_submit(self):
        content = self.content_box.get("1.0", "end-1c").strip()
        opts = {k: self.opt_entries[k].get().strip() for k in ("A", "B", "C", "D")}
        corr = self.corr_combo.get().strip().upper()
        cat = self.cat_combo.get().strip()
        diff = self.diff_combo.get().strip().upper()
        exp = self.exp_entry.get().strip()

        if not content:
            self.err_lbl.configure(text="Vui lòng nhập nội dung câu hỏi!")
            return
        if any(not v for v in opts.values()):
            self.err_lbl.configure(text="Vui lòng nhập đầy đủ cả 4 đáp án A, B, C, D!")
            return
        if corr not in ("A", "B", "C", "D"):
            self.err_lbl.configure(text="Đáp án đúng phải là A, B, C hoặc D!")
            return

        payload: Dict[str, Any] = {
            "content": content,
            "optionA": opts["A"],
            "optionB": opts["B"],
            "optionC": opts["C"],
            "optionD": opts["D"],
            "correctOption": corr,
            "explanation": exp,
            "category": cat,
            "difficulty": diff,
            "isPublic": not bool(self.exam_only_var.get()),
        }
        if self.question and "id" in self.question:
            payload["id"] = self.question["id"]

        self.destroy()
        self.on_save(payload)


class QuestionsScreen(ctk.CTkFrame):
    def __init__(self, master, network: NetworkClient, **kwargs):
        super().__init__(master, fg_color=theme.BG_COLOR, **kwargs)
        self.network = network
        self.all_questions: List[Dict[str, Any]] = []
        self._build_ui()

    def _is_admin(self) -> bool:
        return ((self.network.current_user or {}).get("role") or "").upper() == "ADMIN"

    def _build_ui(self):
        # 1. Top Header
        top_bar = ctk.CTkFrame(self, fg_color=theme.SURFACE_COLOR, height=72, corner_radius=0, border_width=1, border_color=theme.BORDER_COLOR)
        top_bar.pack(fill="x", side="top")
        top_bar.pack_propagate(False)

        inner = ctk.CTkFrame(top_bar, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=24, pady=12)

        title_box = ctk.CTkFrame(inner, fg_color="transparent")
        title_box.pack(side="left")

        ctk.CTkLabel(title_box, text="Ngân hàng câu hỏi", font=theme.FONT_TITLE, text_color=theme.TEXT_PRIMARY).pack(anchor="w")
        role_note = (
            "ADMIN: Toàn quyền xem, tạo, chỉnh sửa và xóa mọi câu hỏi trong hệ thống."
            if self._is_admin()
            else "GIẢNG VIÊN: Tạo câu hỏi cho học sinh và quản lý (sửa/xóa) câu hỏi do bạn tạo."
        )
        self.subtitle_lbl = ctk.CTkLabel(title_box, text=role_note, font=theme.FONT_CAPTION, text_color=theme.TEXT_SECONDARY)
        self.subtitle_lbl.pack(anchor="w")

        actions = ctk.CTkFrame(inner, fg_color="transparent")
        actions.pack(side="right")

        ctk.CTkButton(
            actions,
            text="Làm mới",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.SURFACE_ALT,
            text_color=theme.TEXT_PRIMARY[0],
            hover_color=theme.BORDER_COLOR,
            width=96,
            height=38,
            corner_radius=8,
            command=self.refresh_questions,
        ).pack(side="left", padx=6)

        ctk.CTkButton(
            actions,
            text="+ Tạo câu hỏi",
            font=theme.FONT_BODY_BOLD,
            fg_color=theme.CLASSROOM_GREEN,
            hover_color=theme.CLASSROOM_GREEN_HOVER,
            text_color="#ffffff",
            width=136,
            height=38,
            corner_radius=8,
            command=self._open_create_dialog,
        ).pack(side="left", padx=(6, 0))

        # 2. Filter Toolbar
        filter_bar = ctk.CTkFrame(self, fg_color="transparent")
        filter_bar.pack(fill="x", padx=24, pady=(14, 8))

        self.search_entry = ctk.CTkEntry(
            filter_bar,
            placeholder_text="Tìm kiếm nội dung câu hỏi, tác giả...",
            font=theme.FONT_BODY,
            height=36,
            width=260,
        )
        self.search_entry.pack(side="left", padx=(0, 10))
        self.search_entry.bind("<KeyRelease>", lambda e: self._render_list())

        self.cat_filter = ctk.CTkComboBox(
            filter_bar,
            values=["TẤT CẢ"] + CATEGORIES,
            font=theme.FONT_BODY,
            height=36,
            width=210,
            command=lambda v: self.refresh_questions(),
        )
        self.cat_filter.set("TẤT CẢ")
        self.cat_filter.pack(side="left", padx=(0, 8))

        self.diff_filter = ctk.CTkComboBox(
            filter_bar,
            values=["TẤT CẢ"] + DIFFICULTIES,
            font=theme.FONT_BODY,
            height=36,
            width=125,
            command=lambda v: self.refresh_questions(),
        )
        self.diff_filter.set("TẤT CẢ")
        self.diff_filter.pack(side="left", padx=(0, 8))

        self.mine_only_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            filter_bar,
            text="Chỉ câu hỏi của tôi",
            variable=self.mine_only_var,
            font=theme.FONT_BODY,
            text_color=theme.TEXT_PRIMARY,
            command=self.refresh_questions,
        ).pack(side="left", padx=(4, 10))

        self.author_entry: Optional[ctk.CTkEntry] = None
        if self._is_admin():
            self.author_entry = ctk.CTkEntry(
                filter_bar,
                placeholder_text="Lọc tác giả (username)...",
                font=theme.FONT_BODY,
                height=36,
                width=170,
            )
            self.author_entry.pack(side="left", padx=(0, 6))
            self.author_entry.bind("<Return>", lambda e: self.refresh_questions())

        self.count_lbl = ctk.CTkLabel(filter_bar, text="", font=theme.FONT_CAPTION_BOLD, text_color=theme.TEXT_SECONDARY)
        self.count_lbl.pack(side="right")

        # 3. Scrollable Question Cards
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.pack(fill="both", expand=True, padx=24, pady=(0, 16))

    def refresh_questions(self):
        self.count_lbl.configure(text="Đang tải...")
        cat = self.cat_filter.get()
        cat_arg = "ALL" if cat == "TẤT CẢ" else cat
        diff = self.diff_filter.get()
        diff_arg = "ALL" if diff == "TẤT CẢ" else diff
        mine_only = bool(self.mine_only_var.get())
        author_filter = self.author_entry.get().strip() if self.author_entry else ""
        threading.Thread(
            target=self._fetch_questions,
            args=(cat_arg, diff_arg, mine_only, author_filter),
            daemon=True,
        ).start()

    def _fetch_questions(self, cat: str, diff: str, mine_only: bool, author_filter: str):
        try:
            qs = self.network.get_questions(cat, diff, mine_only, author_filter)
            self.after(0, lambda data=qs: self._on_loaded(data))
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda msg=err_msg: show_toast(self, f"Không thể tải câu hỏi: {msg}"))

    def _on_loaded(self, qs: List[Dict[str, Any]]):
        self.all_questions = qs
        self._render_list()

    def _render_list(self):
        for w in self.scroll.winfo_children():
            w.destroy()

        query = self.search_entry.get().strip().lower()
        filtered = []
        for q in self.all_questions:
            if query:
                hay = " ".join([
                    str(q.get("id", "")),
                    q.get("content", ""),
                    q.get("createdBy", ""),
                    q.get("category", ""),
                ]).lower()
                if query not in hay:
                    continue
            filtered.append(q)

        self.count_lbl.configure(text=f"{len(filtered)} câu hỏi")

        if not filtered:
            box = ctk.CTkFrame(self.scroll, fg_color=theme.SURFACE_COLOR, corner_radius=12, border_width=1, border_color=theme.BORDER_COLOR)
            box.pack(fill="x", pady=24)
            ctk.CTkLabel(box, text="Không có câu hỏi nào phù hợp với bộ lọc.", font=theme.FONT_BODY, text_color=theme.TEXT_SECONDARY).pack(pady=36)
            return

        for q in filtered:
            self._build_question_card(q)

    def _build_question_card(self, q: Dict[str, Any]):
        card = ctk.CTkFrame(self.scroll, fg_color=theme.SURFACE_COLOR, corner_radius=10, border_width=1, border_color=theme.BORDER_COLOR)
        card.pack(fill="x", pady=6)

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=18, pady=14)

        # Header meta row
        meta = ctk.CTkFrame(body, fg_color="transparent")
        meta.pack(fill="x", pady=(0, 8))

        qid = q.get("id", 0)
        cat = q.get("category", "")
        diff = q.get("difficulty", "MEDIUM")
        author = q.get("createdBy", "system")
        is_pub = q.get("isPublic", True)
        can_edit = q.get("canEdit", False)

        ctk.CTkLabel(meta, text=f"#{qid}", font=theme.FONT_CAPTION_BOLD, fg_color=theme.SURFACE_ALT, text_color=theme.TEXT_PRIMARY, corner_radius=6, padx=8, pady=2).pack(side="left", padx=(0, 6))
        ctk.CTkLabel(meta, text=cat, font=theme.FONT_CAPTION_BOLD, fg_color=theme.GOOGLE_BLUE_LIGHT, text_color=theme.GOOGLE_BLUE, corner_radius=6, padx=8, pady=2).pack(side="left", padx=(0, 6))

        diff_bg = theme.CLASSROOM_GREEN_LIGHT if diff == "EASY" else (theme.GOOGLE_RED_LIGHT if diff == "HARD" else theme.GOOGLE_YELLOW_LIGHT)
        diff_fg = theme.CLASSROOM_GREEN if diff == "EASY" else (theme.GOOGLE_RED if diff == "HARD" else theme.GOOGLE_YELLOW)
        ctk.CTkLabel(meta, text=diff, font=theme.FONT_CAPTION_BOLD, fg_color=diff_bg, text_color=diff_fg, corner_radius=6, padx=8, pady=2).pack(side="left", padx=(0, 6))

        vis_text = "Công khai" if is_pub else "Chỉ phòng thi"
        vis_bg = theme.GOOGLE_TEAL_LIGHT if is_pub else theme.GOOGLE_PURPLE_LIGHT
        vis_fg = theme.GOOGLE_TEAL if is_pub else theme.GOOGLE_PURPLE
        ctk.CTkLabel(meta, text=vis_text, font=theme.FONT_CAPTION_BOLD, fg_color=vis_bg, text_color=vis_fg, corner_radius=6, padx=8, pady=2).pack(side="left", padx=(0, 6))

        ctk.CTkLabel(meta, text=f"Tác giả: @{author}", font=theme.FONT_CAPTION, text_color=theme.TEXT_MUTED).pack(side="left", padx=6)

        # Edit/Delete buttons on right ONLY when allowed
        if can_edit:
            ctk.CTkButton(
                meta,
                text="Xóa",
                font=theme.FONT_CAPTION_BOLD,
                fg_color=theme.GOOGLE_RED_LIGHT,
                text_color=theme.GOOGLE_RED,
                hover_color="#fee2e2",
                width=58,
                height=28,
                corner_radius=6,
                command=lambda item=q: self._confirm_delete(item),
            ).pack(side="right", padx=(6, 0))

            ctk.CTkButton(
                meta,
                text="Sửa",
                font=theme.FONT_CAPTION_BOLD,
                fg_color=theme.GOOGLE_BLUE_LIGHT,
                text_color=theme.GOOGLE_BLUE,
                hover_color=theme.GOOGLE_BLUE_ACTIVE,
                width=58,
                height=28,
                corner_radius=6,
                command=lambda item=q: self._open_edit_dialog(item),
            ).pack(side="right")

        # Content
        ctk.CTkLabel(
            body,
            text=q.get("content", ""),
            font=theme.FONT_BODY_BOLD,
            text_color=theme.TEXT_PRIMARY,
            wraplength=980,
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(0, 6))

        corr = (q.get("correctOption") or "").upper()
        opts_text = (
            f"A. {q.get('optionA', '')}   |   "
            f"B. {q.get('optionB', '')}   |   "
            f"C. {q.get('optionC', '')}   |   "
            f"D. {q.get('optionD', '')}"
        )
        ctk.CTkLabel(
            body,
            text=opts_text,
            font=theme.FONT_CAPTION,
            text_color=theme.TEXT_SECONDARY,
            wraplength=980,
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        ctk.CTkLabel(
            body,
            text=f"Đáp án đúng: {corr}" + (f"  •  {q.get('explanation')}" if q.get("explanation") else ""),
            font=theme.FONT_CAPTION_BOLD,
            text_color=theme.CLASSROOM_GREEN,
            wraplength=980,
            justify="left",
            anchor="w",
        ).pack(fill="x")

    def _open_create_dialog(self):
        QuestionEditorDialog(self.winfo_toplevel(), on_save=self._do_add_question)

    def _open_edit_dialog(self, q: Dict[str, Any]):
        QuestionEditorDialog(self.winfo_toplevel(), on_save=self._do_update_question, question=q)

    def _do_add_question(self, payload: Dict[str, Any]):
        def _worker():
            try:
                self.network.add_question(payload)
                self.after(0, lambda: show_toast(self, "Đã tạo câu hỏi mới thành công!"))
                self.after(0, self.refresh_questions)
            except Exception as e:
                err_msg = str(e)
                self.after(0, lambda msg=err_msg: show_toast(self, f"Không thể tạo câu hỏi: {msg}"))
        threading.Thread(target=_worker, daemon=True).start()

    def _do_update_question(self, payload: Dict[str, Any]):
        def _worker():
            try:
                self.network.update_question(payload)
                self.after(0, lambda: show_toast(self, "Đã cập nhật câu hỏi thành công!"))
                self.after(0, self.refresh_questions)
            except Exception as e:
                err_msg = str(e)
                self.after(0, lambda msg=err_msg: show_toast(self, f"Không thể cập nhật câu hỏi: {msg}"))
        threading.Thread(target=_worker, daemon=True).start()

    def _confirm_delete(self, q: Dict[str, Any]):
        qid = q.get("id", 0)
        ConfirmDialog(
            self.winfo_toplevel(),
            title_text=f"Xóa câu hỏi #{qid}",
            message=f"Bạn có chắc chắn muốn xóa câu hỏi #{qid}?\nHành động này không thể hoàn tác.",
            on_confirm=lambda: self._do_delete(qid),
            confirm_text="Xóa câu hỏi",
            is_destructive=True,
        )

    def _do_delete(self, qid: int):
        def _worker():
            try:
                self.network.delete_question(qid)
                self.after(0, lambda: show_toast(self, f"Đã xóa câu hỏi #{qid}."))
                self.after(0, self.refresh_questions)
            except Exception as e:
                err_msg = str(e)
                self.after(0, lambda msg=err_msg: show_toast(self, f"Không thể xóa câu hỏi: {msg}"))
        threading.Thread(target=_worker, daemon=True).start()
