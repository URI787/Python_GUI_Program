"""Tkinter 화면. 네트워크 스레드는 이 파일의 위젯을 직접 조작하지 않습니다."""

from datetime import datetime
import ipaddress
import queue
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from chat_network import ChatConnection


class ChatApp:
    def __init__(self, root, mode):
        self.root = root
        self.mode = mode
        self.connection = None
        self.is_connected = False
        self.closed = False
        self.poll_id = None
        self.status = tk.StringVar(value="연결되지 않음")
        self.host = tk.StringVar(value="127.0.0.1")
        self.port = tk.StringVar(value="5000")
        self.message = tk.StringVar()

        title = "서버" if mode == "server" else "클라이언트"
        root.title(f"1대1 실시간 채팅 - {title}")
        root.geometry("700x530")
        root.minsize(540, 400)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._build_ui(title)
        self.poll_id = root.after(50, self._poll_events)

    def _build_ui(self, title):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        frame = ttk.Frame(self.root, padding=16)
        frame.grid(row=0, column=0, sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(3, weight=1)

        ttk.Label(frame, text=f"1대1 실시간 채팅 · {title}",
                  font=("맑은 고딕", 16, "bold")).grid(row=0, column=0, sticky="w", pady=(0, 14))
        settings = ttk.Frame(frame)
        settings.grid(row=1, column=0, sticky="ew")
        self.host_entry = None
        if self.mode == "client":
            ttk.Label(settings, text="서버 IP").grid(row=0, column=0, padx=(0, 6))
            self.host_entry = ttk.Entry(settings, textvariable=self.host, width=18)
            self.host_entry.grid(row=0, column=1, padx=(0, 12), sticky="ew")
            settings.columnconfigure(1, weight=1)
        else:
            ttk.Label(settings, text="서버 연결 대기").grid(row=0, column=0, padx=(0, 12))
        ttk.Label(settings, text="포트").grid(row=0, column=2, padx=(0, 6))
        self.port_entry = ttk.Entry(settings, textvariable=self.port, width=7)
        self.port_entry.grid(row=0, column=3, padx=(0, 12))
        self.connect_button = ttk.Button(
            settings, text="연결 대기 시작" if self.mode == "server" else "접속",
            command=self.start_connection
        )
        self.connect_button.grid(row=0, column=4)
        self.status_label = ttk.Label(frame, textvariable=self.status, wraplength=630)
        self.status_label.grid(row=2, column=0, sticky="ew", pady=(12, 8))
        frame.bind("<Configure>", lambda event: self.status_label.configure(
            wraplength=max(200, event.width - 32)
        ))

        self.history = ScrolledText(
            frame, wrap=tk.WORD, state=tk.DISABLED,
            font=("맑은 고딕", 11), background="white", padx=12, pady=12,
            height=14
        )
        self.history.grid(row=3, column=0, sticky="nsew")
        self.history.tag_configure("mine", foreground="#1649a3")
        self.history.tag_configure("other", foreground="#087544")
        self.history.tag_configure("system", foreground="#666666")
        self.history.tag_configure("error", foreground="#b3261e")

        compose = ttk.Frame(frame)
        compose.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        compose.columnconfigure(0, weight=1)
        self.message_entry = ttk.Entry(
            compose, textvariable=self.message, font=("맑은 고딕", 11), state=tk.DISABLED
        )
        self.message_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.message_entry.bind("<Return>", self.send_message)
        self.send_button = ttk.Button(
            compose, text="전송", command=self.send_message, state=tk.DISABLED
        )
        self.send_button.grid(row=0, column=1)

    def _set_settings_enabled(self, enabled):
        state = tk.NORMAL if enabled else tk.DISABLED
        self.port_entry.configure(state=state)
        self.connect_button.configure(state=state)
        if self.host_entry is not None:
            self.host_entry.configure(state=state)

    def _set_connected(self, connected):
        self.is_connected = connected
        state = tk.NORMAL if connected else tk.DISABLED
        self.message_entry.configure(state=state)
        self.send_button.configure(state=state)
        if connected:
            self.message_entry.focus_set()

    def _append(self, name, text, tag):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.history.configure(state=tk.NORMAL)
        self.history.insert(tk.END, f"[{timestamp}] {name}: {text}\n", tag)
        self.history.configure(state=tk.DISABLED)
        self.history.see(tk.END)

    def _show_error(self, text):
        self.status.set(text)
        self._append("안내", text, "error")

    def start_connection(self):
        try:
            port = int(self.port.get().strip())
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            self._show_error("포트 번호는 1~65535 사이의 정수로 입력하세요.")
            return
        host = self.host.get().strip()
        if self.mode == "client":
            try:
                ipaddress.IPv4Address(host)
            except ipaddress.AddressValueError:
                self._show_error("올바른 서버 IPv4 주소를 입력하세요. 예: 127.0.0.1")
                return
        if self.connection is not None:
            self.connection.close()
        self.connection = ChatConnection()
        self._set_settings_enabled(False)
        self.status.set("연결 준비 중" if self.mode == "server" else "서버에 접속 중")
        if self.mode == "server":
            self.connection.start_server(port)
        else:
            self.connection.start_client(host, port)

    def send_message(self, event=None):
        text = self.message.get()
        if not text.strip():
            return "break"
        if not self.is_connected or self.connection is None:
            self._show_error("상대방과 연결된 뒤 메시지를 전송하세요.")
            return "break"
        try:
            self.connection.send(text)
        except (ConnectionError, OSError) as error:
            self._show_error(str(error))
            return "break"
        self.message.set("")
        return "break"

    def _handle_event(self, event):
        if event.kind == "waiting":
            self.status.set(event.text)
            self._append("안내", event.text, "system")
        elif event.kind == "connected":
            self._set_connected(True)
            self.status.set(f"연결됨 · 상대방 {event.text}")
            self._append("안내", f"상대방과 연결되었습니다. ({event.text})", "system")
        elif event.kind == "received":
            self._append("상대방", event.text, "other")
        elif event.kind == "sent":
            self._append("나", event.text, "mine")
        elif event.kind in ("error", "disconnected"):
            self._set_connected(False)
            self._set_settings_enabled(True)
            self.status.set(event.text)
            self._append("안내", event.text, "error" if event.kind == "error" else "system")

    def _poll_events(self):
        if self.closed:
            return
        if self.connection is not None:
            # 한 번에 처리할 양을 제한하여 메시지가 몰려도 화면이 응답합니다.
            for _ in range(100):
                try:
                    event = self.connection.events.get_nowait()
                except queue.Empty:
                    break
                self._handle_event(event)
        self.poll_id = self.root.after(50, self._poll_events)

    def close(self):
        self.closed = True
        if self.poll_id is not None:
            self.root.after_cancel(self.poll_id)
        if self.connection is not None:
            self.connection.close()
        self.root.destroy()


def run(mode):
    root = tk.Tk()
    ChatApp(root, mode)
    root.mainloop()
