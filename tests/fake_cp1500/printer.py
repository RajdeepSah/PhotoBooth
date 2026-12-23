"""A model of the Canon SELPHY CP1500 as seen from its USB port.

It follows the protocol notes published with Gutenprint's own backend: a job is
a 32-byte header and three color planes, and the printer answers every read
with 12 bytes saying what it is doing and what, if anything, is wrong.

The model is only as good as those notes. It proves our software, the CUPS
queue and the real driver work together; it does not prove how a physical
printer feeds paper.
"""

from __future__ import annotations

import socket
import struct
import threading
import time
from pathlib import Path

from PIL import Image

IDLE, FEED, YELLOW, MAGENTA, CYAN, COAT = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20
STAGES = (FEED, YELLOW, MAGENTA, CYAN, COAT)

NO_PAPER, NO_INK, MISMATCH, PAPER_JAM = 0x02, 0x07, 0x0A, 0x0B
HEADER = 32


class FakeCP1500:
    def __init__(self, socket_path: str | Path, *, stage_seconds: float = 0.3,
                 answer_seconds: float = 0.1, paper: int = 18, ink: int = 54) -> None:
        self.socket_path = Path(socket_path)
        self.stage_seconds = stage_seconds
        self.answer_seconds = answer_seconds  # until it does, the queue shows its last fault's alert
        self.paper = paper
        self.ink = ink
        self.sheets: list[Image.Image] = []   # finished prints, in order
        self.jobs_received = 0
        self._planned_fault: tuple[int, int] | None = None
        self._error = 0
        self._error_stage = IDLE
        self._buffer = bytearray()
        self._printing: Image.Image | None = None
        self._started = 0.0
        self._lock = threading.RLock()
        self._server: socket.socket | None = None
        self._clients: set[socket.socket] = set()

    # -- things a person does to the printer --------------------------------

    def plug_in(self) -> None:
        self.socket_path.unlink(missing_ok=True)
        self._server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._server.bind(str(self.socket_path))
        self.socket_path.chmod(0o666)
        self._server.listen()
        threading.Thread(target=self._accept, args=(self._server,), daemon=True).start()

    def unplug(self) -> None:
        self.socket_path.unlink(missing_ok=True)
        if self._server:
            self._server.close()
            self._server = None
        for client in list(self._clients):
            client.close()
        with self._lock:
            self._printing = None
            self._buffer.clear()

    def load(self, *, paper: int | None = None, ink: int | None = None) -> None:
        with self._lock:
            if paper is not None:
                self.paper = paper
            if ink is not None:
                self.ink = ink
            if (self._error == NO_PAPER and self.paper) or (self._error == NO_INK and self.ink):
                self._error = 0

    def fail(self, error: int, during: int) -> None:
        """Make the next sheet fail at the given stage."""
        self._planned_fault = error, during

    def fix(self) -> None:
        with self._lock:
            self._error = 0

    # -- what the USB port does ----------------------------------------------

    def status(self) -> bytes:
        with self._lock:
            state = self._advance()
            return bytes([state, 0, self._error, 0, 0, 0, 0x11, 0, 0, 0, 0, 0])

    def _advance(self) -> int:
        if self._error:
            return self._error_stage
        if self._printing is None:
            return IDLE
        index = int((time.monotonic() - self._started) / self.stage_seconds)
        if self._planned_fault and index >= STAGES.index(self._planned_fault[1]):
            self._error, self._error_stage = self._planned_fault
            self._printing = self._planned_fault = None
            if self._error_stage != FEED:
                self.paper -= 1
                self.ink -= 1
            return self._error_stage
        if index < len(STAGES):
            return STAGES[index]
        self.paper -= 1
        self.ink -= 1
        self.sheets.append(self._printing)
        self._printing = None
        return IDLE

    def _receive(self, data: bytes) -> None:
        with self._lock:
            self._buffer += data
            if len(self._buffer) < HEADER:
                return
            columns, rows = struct.unpack_from("<II", self._buffer, 24)
            if len(self._buffer) < HEADER + 3 * columns * rows:
                return
            job, self._buffer = bytes(self._buffer), bytearray()
            self.jobs_received += 1
            if not self.paper or not self.ink:
                # Refused before the paper moves, so no sheet is spent.
                self._error = NO_INK if self.paper else NO_PAPER
                self._error_stage = FEED
                return
            self._printing = decode(job)
            self._started = time.monotonic()

    def _accept(self, server: socket.socket) -> None:
        while True:
            try:
                client, _ = server.accept()
            except OSError:
                return
            self._clients.add(client)
            threading.Thread(target=self._serve, args=(client,), daemon=True).start()

    def _serve(self, client: socket.socket) -> None:
        def exactly(count: int) -> bytes:
            data = bytearray()
            while len(data) < count:
                chunk = client.recv(min(count - len(data), 1 << 20))
                if not chunk:
                    raise ConnectionError
                data += chunk
            return bytes(data)

        try:
            while True:
                kind = exactly(1)
                (length,) = struct.unpack("=I", exactly(4))
                if kind == b"W":
                    self._receive(exactly(length))
                    client.sendall(b"\x01")
                else:
                    time.sleep(self.answer_seconds)
                    reply = self.status()[:length]
                    client.sendall(struct.pack("=I", len(reply)) + reply)
        except (ConnectionError, OSError):
            pass
        finally:
            self._clients.discard(client)
            client.close()


def decode(job: bytes) -> Image.Image:
    """Turn a raw CP1500 job back into the picture that would come out."""
    if job[18] != 0x50:
        raise ValueError(f"not a postcard job (page code {job[18]:#x})")
    if job[23] != 0x01:
        raise ValueError(f"expected CMY planes, got type {job[23]:#x}")
    size = columns, rows = struct.unpack_from("<II", job, 24)
    plane = columns * rows
    inks = [Image.frombytes("L", size, job[HEADER + i * plane:HEADER + (i + 1) * plane])
            for i in range(3)]
    cyan, magenta, yellow = inks
    # Dye subtracts light: full cyan means no red reaches the eye.
    return Image.merge("RGB", [ink.point(lambda v: 255 - v) for ink in (cyan, magenta, yellow)])
