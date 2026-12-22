"""Is the car moving? A USB GPS receiver says so once a second.

Only its speed is used. Where the car is never leaves this file.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time

from .config import Config

log = logging.getLogger(__name__)

KNOT = 1.852  # km/h
MOVING, STOPPED = 8.0, 3.0  # km/h; the gap stops a crawl from flickering between the two
STALE = 5.0  # seconds without a fix, after which the speed is unknown
RETRY = 5.0


class Motion:
    def __init__(self, config: Config) -> None:
        self._device = config.motion.device if config.motion.driver == "gps" else None
        self._moving = False
        self._heard = float("-inf")

    @property
    def known(self) -> bool:
        return time.monotonic() - self._heard < STALE

    @property
    def moving(self) -> bool:
        """True only when the receiver is sure. In a tunnel, printing goes ahead."""
        return self._moving and self.known

    async def run(self) -> None:
        if self._device is None:
            return
        while True:
            try:
                await self._listen()
            except OSError as error:
                log.warning("GPS receiver: %s", error)
            await asyncio.sleep(RETRY)

    async def _listen(self) -> None:
        import termios  # Linux and macOS only
        import tty

        port = os.open(self._device, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
        loop, closed, pending = asyncio.get_running_loop(), asyncio.Event(), bytearray()

        def readable() -> None:
            try:
                data = os.read(port, 4096)
            except BlockingIOError:
                return
            except OSError:
                data = b""
            if not data:
                closed.set()
                return
            pending.extend(data)
            *lines, rest = pending.split(b"\n")
            pending[:] = rest[-200:]
            for line in lines:
                self.hear(line.decode("ascii", "replace").strip())

        try:
            try:
                tty.setraw(port, termios.TCSANOW)
            except termios.error as error:
                raise OSError(f"{self._device} is not a serial port") from error
            loop.add_reader(port, readable)
            await closed.wait()
        finally:
            loop.remove_reader(port)
            os.close(port)

    def hear(self, sentence: str) -> None:
        """Take the speed from an NMEA "recommended minimum" sentence."""
        speed = speed_kmh(sentence)
        if speed is None:
            return
        self._heard = time.monotonic()
        self._moving = speed > (STOPPED if self._moving else MOVING)


def speed_kmh(sentence: str) -> float | None:
    """The speed in an RMC sentence, or None if it has none we can trust."""
    if not sentence.startswith("$") or sentence[3:6] != "RMC":
        return None
    body, star, given = sentence[1:].partition("*")
    check = 0
    for character in body:
        check ^= ord(character)
    fields = body.split(",")
    if star and given[:2].upper() != f"{check:02X}":
        return None
    if len(fields) < 8 or fields[2] != "A":  # V means no fix yet
        return None
    try:
        return float(fields[7]) * KNOT
    except ValueError:
        return None
