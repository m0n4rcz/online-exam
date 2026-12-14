"""
Thread-safe TCP Socket Client for HUST Online Examination System.
Handles connection lifecycle, packet encoding/decoding, asynchronous request correlation,
and server event dispatching to UI components.
"""

import socket
import select
import threading
import json
import time
import logging
from typing import Dict, Any, Optional, Callable, List
from client.network.protocol import (
    MAGIC_NUMBER, HEADER_SIZE, STATUS_OK,
    OP_LOGIN_REQ, OP_LOGIN_RES,
    OP_REGISTER_REQ, OP_REGISTER_RES,
    OP_LOGOUT_REQ, OP_LOGOUT_RES,
    OP_UPDATE_PROFILE_REQ, OP_UPDATE_PROFILE_RES,
    OP_SESSION_CHECK_REQ, OP_SESSION_CHECK_RES,
    OP_USER_LIST_REQ, OP_USER_LIST_RES,
    OP_USER_SET_ROLE_REQ, OP_USER_SET_ROLE_RES,
    OP_ROOM_LIST_REQ, OP_ROOM_LIST_RES,
    OP_COMPLETED_ROOM_RESULT_REQ, OP_COMPLETED_ROOM_RESULT_RES,
    OP_CREATE_ROOM_REQ, OP_CREATE_ROOM_RES,
    OP_JOIN_ROOM_REQ, OP_JOIN_ROOM_RES,
    OP_TOGGLE_READY_REQ, OP_TOGGLE_READY_RES,
    OP_START_ROOM_REQ, OP_START_ROOM_RES,
    OP_LEAVE_ROOM_REQ, OP_LEAVE_ROOM_RES,
    OP_HOST_END_EXAM_REQ, OP_HOST_END_EXAM_RES,
    OP_ROOM_CHAT_REQ, OP_EVENT_ROOM_CHAT,
    OP_EVENT_ROOM_UPDATE, OP_EVENT_ROOM_START,
    OP_EXAM_INIT_DATA,
    OP_SUBMIT_ANSWER_REQ, OP_SUBMIT_ANSWER_RES,
    OP_SUBMIT_EXAM_REQ, OP_EXAM_RESULT_RES,
    OP_EVENT_EXAM_TICK, OP_EVENT_PARTICIPANT_SUBMITTED, OP_EVENT_EXAM_ENDED,
    OP_CHEAT_ALERT, OP_EVENT_CHEAT_ALERT,
    OP_PRACTICE_REQ, OP_PRACTICE_RES,
    OP_PRACTICE_SUBMIT_REQ, OP_PRACTICE_RESULT_RES,
    OP_GET_LOGS_REQ, OP_GET_LOGS_RES,
    OP_QUESTION_LIST_REQ, OP_QUESTION_LIST_RES,
    OP_QUESTION_ADD_REQ, OP_QUESTION_ADD_RES,
    OP_QUESTION_UPDATE_REQ, OP_QUESTION_UPDATE_RES,
    OP_QUESTION_DELETE_REQ, OP_QUESTION_DELETE_RES,
    OP_USER_HISTORY_REQ, OP_USER_HISTORY_RES,
    OP_USER_STATS_REQ, OP_USER_STATS_RES,
    OP_LEADERBOARD_REQ, OP_LEADERBOARD_RES,
    OP_PING, OP_PONG,
    OP_RECONNECT_REQ, OP_RECONNECT_RES,
    pack_packet, unpack_header, opcode_name
)

logger = logging.getLogger("NetworkClient")

class PendingRequest:
    def __init__(self, expected_opcode: int):
        self.expected_opcode = expected_opcode
        self.event = threading.Event()
        self.status: int = -1
        self.payload: Any = None
        self.error: Optional[str] = None

class NetworkClient:
    def __init__(self):
        self._socket: Optional[socket.socket] = None
        self._connected = False
        self._reader_thread: Optional[threading.Thread] = None
        self._heartbeat_thread: Optional[threading.Thread] = None
        self._conn_gen = 0
        self._lock = threading.Lock()
        
        self.server_host = "127.0.0.1"
        self.server_port = 8888
        
        # User session state
        self.current_user: Optional[Dict[str, Any]] = None
        self.current_room_code: Optional[str] = None
        self.auth_token: Optional[str] = None
        
        # Request-response correlation map: opcode -> PendingRequest
        self._pending_requests: Dict[int, PendingRequest] = {}
        self._pending_lock = threading.Lock()
        
        # Event listeners: event_opcode -> list of callback functions
        self._listeners: Dict[int, List[Callable[[Any], None]]] = {}
        self._connection_listeners: List[Callable[[bool, str], None]] = []
        
        # UI dispatcher hook (e.g. root.after) so callbacks execute on main GUI thread
        self.ui_dispatcher: Optional[Callable[[Callable[[], None]], None]] = None

    def set_ui_dispatcher(self, dispatcher: Callable[[Callable[[], None]], None]):
        self.ui_dispatcher = dispatcher

    def _dispatch_to_ui(self, fn: Callable, *args, **kwargs):
        if self.ui_dispatcher:
            self.ui_dispatcher(lambda: fn(*args, **kwargs))
        else:
            fn(*args, **kwargs)

    def is_connected(self) -> bool:
        return self._connected and self._socket is not None

    def connect(self, host: str = "127.0.0.1", port: int = 8888, timeout: float = 4.0) -> bool:
        with self._lock:
            if self._connected:
                self._disconnect_internal(notify=False, clear_session=False)
                
            self.server_host = host
            self.server_port = port
            
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(timeout)
                s.connect((host, port))
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                s.settimeout(None)  # Blocking mode for reader thread
                self._socket = s
                self._connected = True
                self._conn_gen += 1
                gen = self._conn_gen
                
                self._reader_thread = threading.Thread(target=self._read_loop, args=(s,), name="NetClient-Reader", daemon=True)
                self._reader_thread.start()

                self._heartbeat_thread = threading.Thread(target=self._heartbeat_loop, args=(gen,), name="NetClient-Heartbeat", daemon=True)
                self._heartbeat_thread.start()
                
                logger.info(f"Connected to {host}:{port}")
                self._notify_connection(True, f"Connected to {host}:{port}")
                return True
            except Exception as e:
                logger.error(f"Failed to connect to {host}:{port}: {e}")
                self._connected = False
                self._socket = None
                self._notify_connection(False, f"Connection failed: {e}")
                return False

    def disconnect(self):
        with self._lock:
            self._disconnect_internal(notify=True, clear_session=True)

    def _disconnect_internal(self, notify: bool = True, clear_session: bool = False):
        self._connected = False
        self._conn_gen += 1
        if self._socket:
            try:
                self._socket.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                self._socket.close()
            except Exception:
                pass
            self._socket = None

        if clear_session:
            self.current_user = None
            self.current_room_code = None
            self.auth_token = None

        # Wake up all pending requests
        with self._pending_lock:
            for req in self._pending_requests.values():
                req.error = "Connection lost"
                req.event.set()
            self._pending_requests.clear()

        if notify:
            self._notify_connection(False, "Disconnected from server")

    def _heartbeat_loop(self, gen: int):
        while self._connected and self._conn_gen == gen:
            time.sleep(10.0)
            if not self._connected or self._conn_gen != gen:
                break
            try:
                self.ping()
            except Exception as e:
                if self._connected and self._conn_gen == gen:
                    logger.warning(f"Heartbeat ping failed: {e}")
                    with self._lock:
                        if self._conn_gen == gen:
                            self._disconnect_internal(notify=True, clear_session=False)
                break

    def _notify_connection(self, connected: bool, message: str):
        for listener in list(self._connection_listeners):
            try:
                self._dispatch_to_ui(listener, connected, message)
            except Exception as e:
                logger.error(f"Error in connection listener: {e}")

    def add_connection_listener(self, listener: Callable[[bool, str], None]):
        if listener not in self._connection_listeners:
            self._connection_listeners.append(listener)

    def remove_connection_listener(self, listener: Callable[[bool, str], None]):
        if listener in self._connection_listeners:
            self._connection_listeners.remove(listener)

    def add_listener(self, opcode: int, callback: Callable[[Any], None]):
        if opcode not in self._listeners:
            self._listeners[opcode] = []
        if callback not in self._listeners[opcode]:
            self._listeners[opcode].append(callback)

    def remove_listener(self, opcode: int, callback: Callable[[Any], None]):
        if opcode in self._listeners and callback in self._listeners[opcode]:
            self._listeners[opcode].remove(callback)

    def _recv_exact(self, num_bytes: int) -> Optional[bytes]:
        data = bytearray()
        while len(data) < num_bytes:
            try:
                chunk = self._socket.recv(num_bytes - len(data))
                if not chunk:
                    return None
                data.extend(chunk)
            except Exception:
                return None
        return bytes(data)

    def _read_loop(self, sock: socket.socket):
        logger.debug("Reader loop started.")
        while self._connected and self._socket is sock:
            try:
                hdr_bytes = self._recv_exact(HEADER_SIZE)
                if not hdr_bytes:
                    logger.info("Server closed connection.")
                    break
                    
                magic, opcode, status, length = unpack_header(hdr_bytes)
                if magic != MAGIC_NUMBER:
                    logger.error(f"Invalid magic number: 0x{magic:08X}, aborting connection.")
                    break
                    
                payload_str = ""
                if length > 0:
                    payload_bytes = self._recv_exact(length)
                    if not payload_bytes:
                        logger.error("Failed to read full payload from server.")
                        break
                    payload_str = payload_bytes.decode('utf-8', errors='replace')
                    
                self._handle_packet(opcode, status, payload_str)
            except Exception as e:
                if self._connected and self._socket is sock:
                    logger.warning(f"Error in socket reader: {e}")
                break
                
        with self._lock:
            if self._socket is sock:
                self._disconnect_internal(notify=True, clear_session=False)

    def _handle_packet(self, opcode: int, status: int, payload_str: str):
        logger.debug(f"Received {opcode_name(opcode)} [status={status}] len={len(payload_str)}")
        
        # Parse payload as JSON if possible
        payload_data = None
        if payload_str:
            try:
                payload_data = json.loads(payload_str)
            except Exception:
                payload_data = payload_str

        # 1. Check if a caller thread is waiting for this opcode
        with self._pending_lock:
            req = self._pending_requests.pop(opcode, None)
            
        if req:
            req.status = status
            req.payload = payload_data
            if status != STATUS_OK:
                if isinstance(payload_data, dict) and "message" in payload_data:
                    req.error = payload_data["message"]
                else:
                    req.error = f"Request failed with status {status}"
            req.event.set()
            return

        # 2. Otherwise, treat as server-initiated event or broadcast
        if opcode in self._listeners:
            for cb in list(self._listeners[opcode]):
                try:
                    self._dispatch_to_ui(cb, payload_data)
                except Exception as e:
                    logger.error(f"Error in event callback for {opcode_name(opcode)}: {e}")

    def send_packet(self, opcode: int, payload: Any = None, status: int = STATUS_OK) -> bool:
        """Sends a packet without awaiting a response (fire-and-forget)."""
        if not self.is_connected():
            return False
        try:
            raw = pack_packet(opcode, payload, status)
            with self._lock:
                if self._socket:
                    self._socket.sendall(raw)
                    return True
        except Exception as e:
            logger.error(f"Failed to send packet {opcode_name(opcode)}: {e}")
            self.disconnect()
        return False

    def send_request(self, opcode: int, payload: Any, expected_response_opcode: int, timeout: float = 10.0) -> Dict[str, Any]:
        """
        Sends a request and synchronously blocks the calling thread until the response arrives or timeout occurs.
        DO NOT call this on the main GUI thread; run it in a worker thread.
        """
        if not self.is_connected():
            raise ConnectionError("Not connected to server")

        req = PendingRequest(expected_response_opcode)
        with self._pending_lock:
            self._pending_requests[expected_response_opcode] = req

        try:
            raw = pack_packet(opcode, payload, STATUS_OK)
            with self._lock:
                if self._socket:
                    self._socket.sendall(raw)
                else:
                    raise ConnectionError("Socket closed")
        except Exception as e:
            with self._pending_lock:
                self._pending_requests.pop(expected_response_opcode, None)
            self.disconnect()
            raise ConnectionError(f"Send failed: {e}")

        # Wait for reader thread to notify
        finished = req.event.wait(timeout)
        if not finished:
            with self._pending_lock:
                self._pending_requests.pop(expected_response_opcode, None)
            raise TimeoutError(f"Timed out waiting for response {opcode_name(expected_response_opcode)}")

        if req.error:
            raise RuntimeError(req.error)

        return req.payload if isinstance(req.payload, dict) or isinstance(req.payload, list) else {"data": req.payload}

    # ==========================================
    # HIGH-LEVEL API ACTIONS
    # ==========================================

    def login(self, username: str, password: str) -> Dict[str, Any]:
        res = self.send_request(OP_LOGIN_REQ, {"username": username, "password": password}, OP_LOGIN_RES)
        if res.get("success"):
            self.current_user = {
                "username": res.get("username", username),
                "display_name": res.get("displayName", username),
                "email": res.get("email", ""),
                "role": res.get("role", "STUDENT"),
                "token": res.get("token", "")
            }
            self.auth_token = self.current_user["token"]
        return res

    def update_profile(self, display_name: str, email: str, current_password: str = "", new_password: str = "") -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "displayName": display_name,
            "email": email
        }
        if new_password:
            payload["currentPassword"] = current_password
            payload["newPassword"] = new_password
        res = self.send_request(OP_UPDATE_PROFILE_REQ, payload, OP_UPDATE_PROFILE_RES)
        if res.get("success") and self.current_user is not None:
            self.current_user["display_name"] = res.get("displayName", display_name)
            self.current_user["email"] = res.get("email", email)
        return res

    def register(self, username: str, password: str, display_name: str, email: str) -> Dict[str, Any]:
        return self.send_request(OP_REGISTER_REQ, {
            "username": username,
            "password": password,
            "displayName": display_name,
            "email": email
        }, OP_REGISTER_RES)

    def logout(self) -> Dict[str, Any]:
        try:
            res = self.send_request(OP_LOGOUT_REQ, {}, OP_LOGOUT_RES, timeout=3.0)
        finally:
            self.current_user = None
            self.current_room_code = None
            self.auth_token = None
        return res

    def get_room_list(self) -> List[Dict[str, Any]]:
        res = self.send_request(OP_ROOM_LIST_REQ, {}, OP_ROOM_LIST_RES)
        if isinstance(res, dict) and "rooms" in res:
            return res["rooms"]
        return []

    def get_completed_room_result(self, room_code: str) -> Dict[str, Any]:
        return self.send_request(OP_COMPLETED_ROOM_RESULT_REQ, {"roomCode": room_code}, OP_COMPLETED_ROOM_RESULT_RES)

    def create_room(self, room_name: str, duration_minutes: int, question_count: int,
                    topic: str, difficulty: str, max_participants: int = 30,
                    room_password: str = "", question_scope: str = "ALL") -> Dict[str, Any]:
        payload = {
            "roomName": room_name,
            "durationMinutes": duration_minutes,
            "questionCount": question_count,
            "topic": topic,
            "difficulty": difficulty,
            "maxParticipants": max_participants,
            "roomPassword": room_password,
            "questionScope": question_scope
        }
        res = self.send_request(OP_CREATE_ROOM_REQ, payload, OP_CREATE_ROOM_RES)
        if res.get("success"):
            self.current_room_code = res.get("roomCode")
        return res

    def join_room(self, room_code: str, password: str = "") -> Dict[str, Any]:
        payload = {"roomCode": room_code, "password": password}
        res = self.send_request(OP_JOIN_ROOM_REQ, payload, OP_JOIN_ROOM_RES)
        if res.get("success"):
            self.current_room_code = room_code
        return res

    def toggle_ready(self) -> Dict[str, Any]:
        return self.send_request(OP_TOGGLE_READY_REQ, {}, OP_TOGGLE_READY_RES)

    def start_room(self) -> Dict[str, Any]:
        return self.send_request(OP_START_ROOM_REQ, {}, OP_START_ROOM_RES)

    def leave_room(self) -> Dict[str, Any]:
        try:
            res = self.send_request(OP_LEAVE_ROOM_REQ, {}, OP_LEAVE_ROOM_RES, timeout=3.0)
        finally:
            self.current_room_code = None
        return res

    def host_end_exam(self, room_code: Optional[str] = None) -> Dict[str, Any]:
        payload = {"roomCode": room_code} if room_code else {}
        return self.send_request(OP_HOST_END_EXAM_REQ, payload, OP_HOST_END_EXAM_RES, timeout=5.0)

    def send_room_chat(self, message: str):
        self.send_packet(OP_ROOM_CHAT_REQ, {"message": message})

    def submit_answer(self, question_id: int, selected_option: str):
        """Live question answer synchronization."""
        self.send_packet(OP_SUBMIT_ANSWER_REQ, {
            "questionId": question_id,
            "selectedOption": selected_option
        })

    def send_cheat_alert(self, reason: str, warning_count: int):
        """Notify server of potential anti-cheat violation (e.g. window focus lost)."""
        self.send_packet(OP_CHEAT_ALERT, {
            "reason": reason,
            "warningCount": warning_count
        })

    def submit_exam(self, time_spent_seconds: int, is_early: bool = True) -> Dict[str, Any]:
        """Final exam submit: waits for OP_EXAM_RESULT_RES."""
        return self.send_request(OP_SUBMIT_EXAM_REQ, {
            "timeSpentSeconds": time_spent_seconds,
            "isEarlySubmission": is_early
        }, OP_EXAM_RESULT_RES)

    def request_practice(self, topic: str, difficulty: str, question_count: int, duration_minutes: int) -> Dict[str, Any]:
        payload = {
            "topic": topic,
            "difficulty": difficulty,
            "questionCount": question_count,
            "durationMinutes": duration_minutes
        }
        return self.send_request(OP_PRACTICE_REQ, payload, OP_PRACTICE_RES)

    def submit_practice(self, answers: Dict[str, str], topic: str, difficulty: str, time_spent_seconds: int,
                        question_ids: Optional[List[int]] = None) -> Dict[str, Any]:
        payload = {
            "answers": answers,
            "topic": topic,
            "difficulty": difficulty,
            "timeSpentSeconds": time_spent_seconds
        }
        if question_ids is not None:
            payload["questionIds"] = question_ids
        return self.send_request(OP_PRACTICE_SUBMIT_REQ, payload, OP_PRACTICE_RESULT_RES)

    def get_user_history(self) -> List[Dict[str, Any]]:
        res = self.send_request(OP_USER_HISTORY_REQ, {}, OP_USER_HISTORY_RES)
        return res if isinstance(res, list) else res.get("data", [])

    def get_user_stats(self) -> Dict[str, Any]:
        return self.send_request(OP_USER_STATS_REQ, {}, OP_USER_STATS_RES)

    def get_leaderboard(self, topic: str = "ALL") -> List[Dict[str, Any]]:
        res = self.send_request(OP_LEADERBOARD_REQ, {"topic": topic}, OP_LEADERBOARD_RES)
        return res if isinstance(res, list) else res.get("data", [])

    def get_activity_logs(self) -> List[Dict[str, Any]]:
        res = self.send_request(OP_GET_LOGS_REQ, {}, OP_GET_LOGS_RES)
        return res if isinstance(res, list) else res.get("data", [])

    # Question Bank CRUD (TEACHER / ADMIN)
    def get_questions(self, category: str = "ALL", difficulty: str = "ALL",
                      mine_only: bool = False, author_filter: str = "") -> List[Dict[str, Any]]:
        payload = {
            "category": category,
            "difficulty": difficulty,
            "mineOnly": mine_only,
            "authorFilter": author_filter,
        }
        res = self.send_request(OP_QUESTION_LIST_REQ, payload, OP_QUESTION_LIST_RES)
        return res.get("questions", []) if isinstance(res, dict) else []

    def add_question(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return self.send_request(OP_QUESTION_ADD_REQ, data, OP_QUESTION_ADD_RES)

    def update_question(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return self.send_request(OP_QUESTION_UPDATE_REQ, data, OP_QUESTION_UPDATE_RES)

    def delete_question(self, question_id: int) -> Dict[str, Any]:
        return self.send_request(OP_QUESTION_DELETE_REQ, {"id": question_id}, OP_QUESTION_DELETE_RES)

    # Admin User Management (ADMIN ONLY)
    def get_users(self) -> List[Dict[str, Any]]:
        res = self.send_request(OP_USER_LIST_REQ, {}, OP_USER_LIST_RES)
        return res.get("users", []) if isinstance(res, dict) else []

    def set_user_role(self, username: str, role: str) -> Dict[str, Any]:
        return self.send_request(OP_USER_SET_ROLE_REQ, {"username": username, "role": role}, OP_USER_SET_ROLE_RES)

    def ping(self) -> Dict[str, Any]:
        return self.send_request(OP_PING, {}, OP_PONG, timeout=4.0)

    def reconnect_session(self, room_code: Optional[str] = None) -> Dict[str, Any]:
        payload: Dict[str, Any] = {}
        if self.current_user:
            payload["username"] = self.current_user.get("username", "")
        if self.auth_token:
            payload["token"] = self.auth_token
        target_room = room_code if room_code is not None else self.current_room_code
        if target_room:
            payload["roomCode"] = target_room
        res = self.send_request(OP_RECONNECT_REQ, payload, OP_RECONNECT_RES, timeout=6.0)
        if res.get("reconnectedToRoom") and res.get("roomCode"):
            self.current_room_code = res.get("roomCode")
        return res
