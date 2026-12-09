"""소켓 통신만 담당합니다. GUI에는 Queue로 결과를 전달합니다."""

from collections import deque
from dataclasses import dataclass
import queue
import select
import socket
import struct
import threading


@dataclass(frozen=True)
class NetworkEvent:
    kind: str
    text: str


def pack_message(text):
    """TCP에서 메시지 경계를 알 수 있도록 UTF-8 데이터 앞에 길이를 붙입니다."""
    data = text.encode("utf-8")
    return struct.pack("!I", len(data)) + data


class MessageDecoder:
    """여러 번 나뉘어 오거나 한꺼번에 도착한 메시지를 복원합니다."""

    def __init__(self):
        self.buffer = bytearray()

    def feed(self, data):
        self.buffer.extend(data)
        messages = []
        while len(self.buffer) >= 4:
            length = struct.unpack("!I", self.buffer[:4])[0]
            if len(self.buffer) < 4 + length:
                break
            messages.append(bytes(self.buffer[4:4 + length]).decode("utf-8"))
            del self.buffer[:4 + length]
        return messages


class ChatConnection:
    """한 명의 상대방과 연결하고, 별도 스레드에서 송수신합니다."""

    def __init__(self):
        self.events = queue.Queue()
        self.outgoing = queue.Queue()
        self.stop_event = threading.Event()
        self.connected = threading.Event()
        self.socket_lock = threading.Lock()
        self.listener = None
        self.peer = None
        self.thread = None

    def start_server(self, port):
        self._start(self._serve, port)

    def start_client(self, host, port):
        self._start(self._connect, host, port)

    def _start(self, target, *args):
        if self.thread is not None:
            raise RuntimeError("연결 객체는 한 번만 시작할 수 있습니다.")
        self.thread = threading.Thread(
            target=self._run, args=(target, args), daemon=True
        )
        self.thread.start()

    def _run(self, target, args):
        established = False
        try:
            peer, address = target(*args)
            if self.stop_event.is_set():
                return
            established = True
            self.connected.set()
            self.events.put(NetworkEvent("connected", f"{address[0]}:{address[1]}"))
            self._communicate(peer)
            if not self.stop_event.is_set():
                self.events.put(NetworkEvent("disconnected", "상대방이 연결을 종료했습니다."))
        except (OSError, ValueError, UnicodeError) as error:
            if not self.stop_event.is_set():
                detail = str(error)
                if established:
                    message = f"통신 오류로 연결이 끊어졌습니다. {detail}"
                else:
                    message = f"연결에 실패했습니다. IP 주소와 포트를 확인하세요. {detail}"
                self.events.put(NetworkEvent("error", message))
        finally:
            self.connected.clear()
            self._close_sockets()

    def _serve(self, port):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # Windows에서는 다른 서버가 사용 중인 포트를 중복 점유하지 않습니다.
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        with self.socket_lock:
            self.listener = listener
        listener.bind(("0.0.0.0", port))
        listener.listen(1)
        listener.settimeout(0.2)
        self.events.put(NetworkEvent("waiting", f"포트 {listener.getsockname()[1]}에서 연결 대기 중"))
        while not self.stop_event.is_set():
            try:
                peer, address = listener.accept()
            except socket.timeout:
                continue
            with self.socket_lock:
                self.peer = peer
                self.listener = None
            listener.close()
            return peer, address
        raise OSError("연결 대기를 종료했습니다.")

    def _connect(self, host, port):
        peer = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        with self.socket_lock:
            self.peer = peer
        peer.settimeout(5)
        peer.connect((host, port))
        return peer, peer.getpeername()

    def send(self, text):
        if not self.connected.is_set() or self.stop_event.is_set():
            raise ConnectionError("상대방과 연결된 뒤 메시지를 전송할 수 있습니다.")
        self.outgoing.put((pack_message(text), text))

    def _communicate(self, peer):
        peer.setblocking(False)
        decoder = MessageDecoder()
        pending = deque()
        offset = 0
        while not self.stop_event.is_set():
            while True:
                try:
                    pending.append(self.outgoing.get_nowait())
                except queue.Empty:
                    break
            readable, writable, exceptional = select.select(
                [peer], [peer] if pending else [], [peer], 0.1
            )
            if exceptional:
                raise ConnectionError("소켓 오류가 발생했습니다.")
            if readable:
                try:
                    data = peer.recv(65536)
                except BlockingIOError:
                    continue
                if not data:
                    if decoder.buffer:
                        raise ConnectionError("메시지 수신 도중 연결이 끊어졌습니다.")
                    return
                for message in decoder.feed(data):
                    self.events.put(NetworkEvent("received", message))
            if writable:
                packet, text = pending[0]
                try:
                    count = peer.send(memoryview(packet)[offset:])
                except BlockingIOError:
                    continue
                if count == 0:
                    raise ConnectionError("메시지를 전송할 수 없습니다.")
                offset += count
                if offset == len(packet):
                    pending.popleft()
                    offset = 0
                    self.events.put(NetworkEvent("sent", text))

    def _close_sockets(self):
        with self.socket_lock:
            sockets = (self.peer, self.listener)
            self.peer = None
            self.listener = None
        for sock in sockets:
            if sock is not None:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                sock.close()

    def close(self):
        self.stop_event.set()
        self.connected.clear()
        self._close_sockets()
