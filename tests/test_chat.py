"""로컬 소켓으로 실제 송수신과 오류 처리를 검사합니다."""

from pathlib import Path
import queue
import socket
import struct
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chat_network import ChatConnection, MessageDecoder, pack_message


def wait_event(connection, kind, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            event = connection.events.get(timeout=max(0.001, deadline - time.monotonic()))
        except queue.Empty:
            break
        if event.kind == kind:
            return event
        if event.kind == "error":
            raise AssertionError(event.text)
    raise AssertionError(f"{kind} 이벤트를 받지 못했습니다.")


class FramingTests(unittest.TestCase):
    def test_split_korean_and_combined_messages(self):
        texts = ["안녕하세요 😊", "두 번째 메시지", "line1\nline2", ""]
        wire = b"".join(pack_message(text) for text in texts)
        decoder = MessageDecoder()
        actual = []
        for byte in wire:
            actual.extend(decoder.feed(bytes([byte])))
        self.assertEqual(actual, texts)
        self.assertEqual(decoder.buffer, b"")
        self.assertEqual(MessageDecoder().feed(wire), texts)


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.connections = []

    def tearDown(self):
        for connection in self.connections:
            connection.close()
        for connection in self.connections:
            if connection.thread is not None:
                connection.thread.join(timeout=6)
                self.assertFalse(connection.thread.is_alive(), "통신 스레드가 종료되지 않았습니다.")

    def new_connection(self):
        connection = ChatConnection()
        self.connections.append(connection)
        return connection

    def pair(self):
        server = self.new_connection()
        server.start_server(0)
        waiting = wait_event(server, "waiting")
        port = int(waiting.text.split()[1][:-2])
        client = self.new_connection()
        client.start_client("127.0.0.1", port)
        wait_event(server, "connected")
        wait_event(client, "connected")
        return server, client

    def test_bidirectional_korean_and_large_message(self):
        server, client = self.pair()
        server.send("서버에서 보낸 한글 😊")
        self.assertEqual(wait_event(server, "sent").text, "서버에서 보낸 한글 😊")
        self.assertEqual(wait_event(client, "received").text, "서버에서 보낸 한글 😊")
        text = "클라이언트 메시지\n" * 20000
        client.send(text)
        self.assertEqual(wait_event(server, "received").text, text)
        self.assertEqual(wait_event(client, "sent").text, text)

    def test_rapid_messages_preserve_boundaries_and_order(self):
        server, client = self.pair()
        messages = [f"연속 메시지 {i}" for i in range(100)]
        for text in messages:
            client.send(text)
        self.assertEqual(
            [wait_event(server, "received").text for _ in messages], messages
        )

    def test_peer_close_is_reported(self):
        server, client = self.pair()
        client.close()
        event = wait_event(server, "disconnected")
        self.assertIn("종료", event.text)
        server.thread.join(timeout=2)
        self.assertFalse(server.connected.is_set())

    def test_connection_refused_is_reported(self):
        with socket.socket() as unused:
            unused.bind(("127.0.0.1", 0))
            port = unused.getsockname()[1]
            client = self.new_connection()
            client.start_client("127.0.0.1", port)
            event = wait_event(client, "error")
        self.assertIn("연결에 실패", event.text)

    def test_occupied_port_is_reported(self):
        server = self.new_connection()
        server.start_server(0)
        waiting = wait_event(server, "waiting")
        port = int(waiting.text.split()[1][:-2])
        other = self.new_connection()
        other.start_server(port)
        self.assertIn("실패", wait_event(other, "error").text)

    def test_close_while_waiting_releases_port(self):
        server = self.new_connection()
        server.start_server(0)
        waiting = wait_event(server, "waiting")
        port = int(waiting.text.split()[1][:-2])
        server.close()
        server.thread.join(timeout=2)
        self.assertFalse(server.thread.is_alive())
        replacement = self.new_connection()
        replacement.start_server(port)
        wait_event(replacement, "waiting")

    def test_sudden_connection_reset_is_reported(self):
        server = self.new_connection()
        server.start_server(0)
        waiting = wait_event(server, "waiting")
        port = int(waiting.text.split()[1][:-2])
        peer = socket.create_connection(("127.0.0.1", port), timeout=2)
        try:
            wait_event(server, "connected")
            # Windows와 Unix의 linger 구조체 크기가 다릅니다.
            linger = struct.pack("HH" if sys.platform == "win32" else "ii", 1, 0)
            peer.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, linger)
        finally:
            peer.close()
        self.assertIn("오류", wait_event(server, "error").text)

    def test_send_without_connection_is_rejected(self):
        with self.assertRaises(ConnectionError):
            self.new_connection().send("미연결 전송")


if __name__ == "__main__":
    unittest.main()
