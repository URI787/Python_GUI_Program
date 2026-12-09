"""실제 Tkinter 창에서 연결·입력·버튼·Enter·종료 동작을 검사합니다."""

from pathlib import Path
import socket
import sys
import time
import tkinter as tk
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chat_app import ChatApp


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.server = ChatApp(self.root, "server")
        self.client = ChatApp(tk.Toplevel(self.root), "client")
        self.apps = [self.client, self.server]
        with socket.socket() as temporary:
            temporary.bind(("127.0.0.1", 0))
            self.port = temporary.getsockname()[1]
        self.server.port.set(str(self.port))
        self.client.port.set(str(self.port))
        self.root.update()

    def tearDown(self):
        for app in self.apps:
            if not app.closed:
                app.close()
        for app in self.apps:
            if app.connection is not None and app.connection.thread is not None:
                app.connection.thread.join(timeout=6)
                self.assertFalse(app.connection.thread.is_alive())

    def pump_until(self, condition, timeout=6):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.root.update()
            if condition():
                return
            time.sleep(0.01)
        self.fail("GUI 상태 변경 시간 초과")

    def connect_pair(self):
        self.server.connect_button.invoke()
        self.pump_until(lambda: "대기 중" in self.server.status.get())
        self.client.connect_button.invoke()
        self.pump_until(lambda: self.client.is_connected and self.server.is_connected)

    def history(self, app):
        return app.history.get("1.0", tk.END)

    def test_button_enter_timestamp_color_and_close(self):
        self.connect_pair()
        self.server.message.set("서버의 한글 메시지")
        self.server.send_button.invoke()
        self.assertEqual(self.server.message.get(), "")
        self.pump_until(lambda: "서버의 한글 메시지" in self.history(self.client))
        self.client.message_entry.focus_force()
        self.root.update()
        self.client.message.set("Enter로 보낸 답장")
        self.client.message_entry.event_generate("<Return>")
        self.assertEqual(self.client.message.get(), "")
        self.pump_until(lambda: "Enter로 보낸 답장" in self.history(self.server))
        self.assertRegex(self.history(self.server), r"\[\d{2}:\d{2}:\d{2}\] 나: 서버의 한글 메시지")
        self.assertTrue(self.server.history.tag_ranges("mine"))
        self.assertTrue(self.server.history.tag_ranges("other"))
        self.assertNotEqual(
            self.server.history.tag_cget("mine", "foreground"),
            self.server.history.tag_cget("other", "foreground")
        )
        self.client.close()
        self.pump_until(lambda: "종료" in self.server.status.get())
        self.assertFalse(self.server.is_connected)
        self.assertTrue(self.server.send_button.instate(["disabled"]))
        self.assertTrue(self.server.connect_button.instate(["!disabled"]))

    def test_invalid_address_and_port(self):
        for value in ("", "abc", "0", "65536", "1.5"):
            self.client.port.set(value)
            self.client.connect_button.invoke()
            self.assertIn("포트 번호", self.client.status.get())
            self.assertIsNone(self.client.connection)
        self.client.port.set(str(self.port))
        self.client.host.set("999.300.1.1")
        self.client.connect_button.invoke()
        self.assertIn("IPv4", self.client.status.get())
        self.assertIsNone(self.client.connection)

    def test_failed_connection_can_retry_and_empty_input_is_ignored(self):
        self.client.connect_button.invoke()
        self.pump_until(lambda: "실패" in self.client.status.get())
        self.assertTrue(self.client.connect_button.instate(["!disabled"]))
        self.connect_pair()
        before = self.history(self.client)
        self.client.message.set("   ")
        self.client.send_button.invoke()
        self.root.update()
        self.assertEqual(self.history(self.client), before)
        self.client.message.set("재접속 성공")
        self.client.send_button.invoke()
        self.pump_until(lambda: "재접속 성공" in self.history(self.server))


if __name__ == "__main__":
    unittest.main()
