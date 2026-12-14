"""
Main Application Entry Point for HUST Online Examination System (Python Client).
"""

import sys
import os
import threading
import customtkinter as ctk

# Ensure workspace root is in python path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from client.network.client import NetworkClient
from client.ui import theme
from client.ui.components.top_bar import TopBar
from client.ui.components.toast import show_toast
from client.ui.components.dialogs import ProfileDialog
from client.ui.screens.login_screen import LoginScreen
from client.ui.screens.rooms_screen import RoomsScreen
from client.ui.screens.waiting_screen import WaitingScreen
from client.ui.screens.exam_screen import ExamScreen
from client.ui.screens.result_screen import ResultScreen
from client.ui.screens.practice_screen import PracticeScreen
from client.ui.screens.grades_screen import GradesScreen
from client.ui.screens.leaderboard_screen import LeaderboardScreen
from client.ui.screens.logs_screen import LogsScreen
from client.ui.screens.questions_screen import QuestionsScreen
from client.ui.screens.admin_screen import AdminScreen

class ExamPortalApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        # Window Configuration
        self.title("HUST Exam - Hệ thống thi trực tuyến")
        self.geometry("1240x760")
        self.minsize(1120, 680)
        
        # Clean Light Academic Theme
        ctk.set_appearance_mode("Light")
        ctk.set_default_color_theme("blue")
        self.configure(fg_color=theme.BG_COLOR[0])

        # Network Client
        self.network = NetworkClient()
        # Ensure thread-safe dispatching to Tkinter main thread
        self.network.set_ui_dispatcher(lambda fn: self.after(0, fn))
        self.network.add_connection_listener(self._on_connection_change)

        # Screens storage
        self.current_screen = None
        self.active_room_data = None
        
        # Build UI Container
        self._build_shell()
        
        # Start at Login Screen
        self.show_login_screen()

        # Handle window close
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_shell(self):
        # Top Bar
        self.top_bar = TopBar(
            self,
            on_tab_change=self._on_tab_change,
            on_logout=self._on_logout,
            on_profile=self._open_profile_dialog
        )
        self.top_bar.pack(fill="x", side="top")

        # Main Screen Area
        self.main_container = ctk.CTkFrame(self, fg_color="transparent")
        self.main_container.pack(fill="both", expand=True)

    def _on_connection_change(self, is_connected: bool, message: str):
        addr = f"{self.network.server_host}:{self.network.server_port}"
        self.top_bar.update_connection(is_connected, addr)
        if not is_connected and self.network.current_user:
            show_toast(self, "Mất kết nối tới máy chủ!")

    def _switch_screen(self, screen_widget: ctk.CTkFrame):
        if self.current_screen:
            if hasattr(self.current_screen, "cleanup"):
                try:
                    self.current_screen.cleanup()
                except Exception:
                    pass
            self.current_screen.destroy()
        self.current_screen = screen_widget
        self.current_screen.pack(fill="both", expand=True)

    def show_login_screen(self):
        self.top_bar.nav_frame.pack_forget()
        self.top_bar.update_user(None)
        screen = LoginScreen(self.main_container, self.network, on_login_success=self._on_login_success)
        self._switch_screen(screen)

    def _on_login_success(self, res: dict):
        self.top_bar.nav_frame.pack(side="left", fill="y", padx=10, pady=12)
        self.top_bar.update_user(self.network.current_user)
        self.top_bar.set_active_tab("rooms")
        active_code = res.get("activeRoomCode")
        if active_code:
            show_toast(self, f"Phát hiện bài thi {active_code} đang diễn ra, đang khôi phục...")
            threading.Thread(target=self._resume_active_exam, args=(active_code,), daemon=True).start()
        else:
            self.show_rooms_screen()
            show_toast(self, f"Chào mừng {self.network.current_user.get('display_name')}!")

    def _resume_active_exam(self, room_code: str):
        try:
            res = self.network.reconnect_session(room_code)
            if res.get("reconnectedToRoom"):
                self.after(0, lambda r=res: self._on_start_multiplayer_exam(r))
                return
        except Exception:
            pass
        self.after(0, self.show_rooms_screen)

    def _on_tab_change(self, tab_key: str):
        if isinstance(self.current_screen, ExamScreen) and not self.current_screen.is_practice and not self.current_screen.is_submitted:
            show_toast(self, "Vui lòng nộp bài thi trước khi chuyển sang mục khác!")
            return
        if isinstance(self.current_screen, WaitingScreen):
            threading.Thread(target=self.network.leave_room, daemon=True).start()

        if tab_key == "rooms":
            self.show_rooms_screen()
        elif tab_key == "practice":
            self.show_practice_screen()
        elif tab_key == "questions":
            self.show_questions_screen()
        elif tab_key == "grades":
            self.show_grades_screen()
        elif tab_key == "leaderboard":
            self.show_leaderboard_screen()
        elif tab_key == "logs":
            self.show_logs_screen()
        elif tab_key == "admin":
            self.show_admin_screen()

    def show_rooms_screen(self):
        screen = RoomsScreen(self.main_container, self.network, on_enter_room=self._on_enter_room)
        self._switch_screen(screen)
        screen.refresh_rooms()

    def show_practice_screen(self):
        screen = PracticeScreen(self.main_container, self.network, on_start_practice=self._on_start_practice)
        self._switch_screen(screen)

    def show_grades_screen(self):
        screen = GradesScreen(self.main_container, self.network)
        self._switch_screen(screen)
        screen.refresh_data()

    def show_leaderboard_screen(self):
        screen = LeaderboardScreen(self.main_container, self.network)
        self._switch_screen(screen)
        screen.refresh_data()

    def show_logs_screen(self):
        screen = LogsScreen(self.main_container, self.network)
        self._switch_screen(screen)
        screen.refresh_logs()

    def show_questions_screen(self):
        screen = QuestionsScreen(self.main_container, self.network)
        self._switch_screen(screen)
        screen.refresh_questions()

    def show_admin_screen(self):
        screen = AdminScreen(self.main_container, self.network)
        self._switch_screen(screen)
        screen.refresh_users()

    def _on_enter_room(self, room_code: str, room_info: dict):
        self.active_room_data = room_info
        screen = WaitingScreen(
            self.main_container,
            self.network,
            room_code=room_code,
            on_start_exam=self._on_start_multiplayer_exam,
            on_leave=self.show_rooms_screen,
            room_info=room_info
        )
        self._switch_screen(screen)

    def _on_start_multiplayer_exam(self, exam_data: dict):
        screen = ExamScreen(
            self.main_container,
            self.network,
            exam_data=exam_data,
            is_practice=False,
            on_finish=self._on_exam_finished
        )
        self._switch_screen(screen)

    def _on_start_practice(self, practice_data: dict):
        screen = ExamScreen(
            self.main_container,
            self.network,
            exam_data=practice_data,
            is_practice=True,
            on_finish=self._on_exam_finished
        )
        self._switch_screen(screen)

    def _on_exam_finished(self, result_data: dict):
        is_multiplayer = (result_data.get("testType") == "MULTIPLAYER") or bool(self.network.current_room_code)
        on_back = self._leave_and_show_rooms if is_multiplayer else self.show_rooms_screen
        screen = ResultScreen(
            self.main_container,
            result_data=result_data,
            on_back=on_back
        )
        self._switch_screen(screen)

    def _leave_and_show_rooms(self):
        def _worker():
            try:
                if self.network.is_connected() and self.network.current_room_code:
                    self.network.leave_room()
            except Exception:
                pass
            self.after(0, self.show_rooms_screen)
        threading.Thread(target=_worker, daemon=True).start()

    def _open_profile_dialog(self):
        if not self.network.current_user:
            return
        ProfileDialog(self, self.network.current_user, on_save=self._do_update_profile)

    def _do_update_profile(self, data: dict):
        def _worker():
            try:
                res = self.network.update_profile(
                    display_name=data["display_name"],
                    email=data["email"],
                    current_password=data["current_password"],
                    new_password=data["new_password"],
                )
                if res.get("success"):
                    self.after(0, self._on_profile_updated)
                else:
                    msg = res.get("message", "Cập nhật hồ sơ thất bại!")
                    self.after(0, lambda m=msg: show_toast(self, m))
            except Exception as e:
                err_msg = str(e)
                self.after(0, lambda msg=err_msg: show_toast(self, f"Lỗi cập nhật: {msg}"))
        threading.Thread(target=_worker, daemon=True).start()

    def _on_profile_updated(self):
        self.top_bar.update_user(self.network.current_user)
        show_toast(self, "Đã cập nhật thông tin tài khoản thành công.")

    def _on_logout(self):
        threading.Thread(target=self.network.logout, daemon=True).start()
        self.show_login_screen()
        show_toast(self, "Đã đăng xuất thành công.")

    def _on_close(self):
        try:
            self.network.disconnect()
        except Exception:
            pass
        self.destroy()

ClassroomExamApp = ExamPortalApp

def main():
    app = ExamPortalApp()
    app.mainloop()

if __name__ == "__main__":
    main()
