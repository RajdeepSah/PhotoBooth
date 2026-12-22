"""The booth itself: everything the screens can ask of it, in one place."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import AsyncIterator
from datetime import datetime, time as clock
from functools import cached_property
from pathlib import Path

from PIL import Image

from . import __version__
from .compose import LAYOUTS, compose, test_sheet
from .config import Config
from .faults import NO_INK, NO_PAPER
from .light import Light
from .media import MEDIA
from .motion import Motion
from .printing.base import Printer
from .printing.cups import CupsPrinter
from .printing.queue import PrintQueue
from .printing.simulated import SimulatedPrinter
from .sessions import SessionError, Sessions, Style
from .store import Job, Store

log = logging.getLogger(__name__)

SAMPLES = Path(__file__).parent / "samples"
HEARTBEAT = 5.0


def make_printer(config: Config) -> Printer:
    if config.printer.mode == "simulated":
        return SimulatedPrinter(Path(config.storage.data) / "prints", config.printer.sheet_seconds)
    return CupsPrinter(config.printer.queue, usb_id=config.printer.usb_id)


class Booth:
    def __init__(self, config: Config, printer: Printer | None = None) -> None:
        photos = Path(config.storage.photos)
        self.config = config
        self.media = MEDIA[config.printer.media]
        self.store = Store(Path(config.storage.data) / "booth.db")
        self.store.set_default("paused", 0)
        self.light = Light(config)
        self.motion = Motion(config)
        self.sessions = Sessions(photos / "session", config)
        self._printer = printer or make_printer(config)
        self.queue = PrintQueue(self._printer, self.store, config, photos / "queue",
                                moving=lambda: self.motion.moving, changed=self.changed)
        self._listeners: set[asyncio.Event] = set()

    @contextlib.asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        tasks = [asyncio.create_task(work) for work in (self.queue.run(), self.motion.run(), self._tidy())]
        log.info("%s is open, printing to %s", self.config.business.name, type(self._printer).__name__)
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            self.sessions.end()
            self.light.close()
            await self._printer.close()
            self.store.close()

    async def _tidy(self) -> None:
        while True:
            await asyncio.sleep(5)
            if self.sessions.end_if_idle():
                log.info("erased an abandoned session")

    # -- telling the screens what is going on --------------------------------

    def changed(self) -> None:
        for listener in self._listeners:
            listener.set()

    @property
    def screens(self) -> int:
        return len(self._listeners)

    async def updates(self) -> AsyncIterator[dict | None]:
        """The status now and after every change, with a None when nothing has happened for a while.

        Those moments are when a screen that has gone away is noticed.
        """
        listener, last, spoke = asyncio.Event(), None, time.monotonic()
        self._listeners.add(listener)
        try:
            while True:
                listener.clear()
                status = self.status()
                if status != last or time.monotonic() - spoke >= HEARTBEAT:
                    yield status if status != last else None
                    last, spoke = status, time.monotonic()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(listener.wait(), HEARTBEAT)
        finally:
            self._listeners.discard(listener)

    @property
    def closed(self) -> dict | None:
        """Why no one can start a photo right now, in words for passengers."""
        at_next_stop = "Your driver can sort this out at the next stop."
        if self.store.get("paused"):
            return {"title": "The booth is taking a break", "detail": "Your driver will open it again soon."}
        if self.queue.fault:
            return {"title": self.queue.fault.title, "detail": at_next_stop}
        if self.queue.sheets_free == 0:
            fault = NO_PAPER if self.queue.paper <= self.queue.ink else NO_INK
            return {"title": fault.title, "detail": at_next_stop}
        return None

    def status(self) -> dict:
        fault, seconds = self.queue.fault, self.queue.seconds_left()
        return {
            "closed": self.closed,
            "free": self.queue.sheets_free,
            "low": self.queue.sheets_free <= self.config.stock.low,
            "trouble": fault.title if fault else None,
            "stage": self.queue.stage,
            "sheet_seconds": round(self.queue.sheet_seconds, 1),
            "waiting_for_stop": self.queue.held_until_stop,
            "jobs": [{**_job(job), "seconds": seconds.get(job.id)} for job in self.store.recent_jobs()],
        }

    def driver_status(self) -> dict:
        fault, stock = self.queue.fault, self.config.stock
        midnight = datetime.combine(datetime.now(), clock.min).timestamp()
        return {
            "fault": fault and {"title": fault.title, "fix": fault.fix, "heals_itself": fault.heals_itself},
            "supplies": [
                {"id": "paper", "name": "Paper", "left": self.queue.paper, "full": stock.paper},
                {"id": "ink", "name": "Ink", "left": self.queue.ink, "full": stock.ink},
            ],
            "low": stock.low,
            "paused": bool(self.store.get("paused")),
            "today": self.store.prints_since(midnight),
            "total": self.store.prints_since(0),
            "jobs": [{**_job(job), "can_reprint": job.state != "waiting" and self.queue.picture(job).exists()}
                     for job in self.store.recent_jobs()],
            "stage": self.queue.stage,
            "sheet_seconds": round(self.queue.sheet_seconds),
            "time": time.time(),
            "gps": None if self.config.motion.driver == "none" else self.motion.known,
            "version": __version__,
        }

    # -- what passengers do --------------------------------------------------

    async def print_session(self, session_id: str, style: Style, copies: int) -> Job:
        session = self.sessions.get(session_id)
        most = min(self.config.session.max_copies, self.queue.sheets_free)
        if not 1 <= copies <= most:
            raise SessionError(f"The booth can print {most} of these right now." if most
                               else "The booth has run out of paper or ink.")
        picture = await asyncio.to_thread(self.sessions.finish, session, style)
        self.sessions.get(session_id)  # it may have been erased, or printed, while we were busy
        job = self.queue.add(picture, session.layout.id, copies)
        self.sessions.end(session_id)
        self.changed()
        return job

    # -- what the driver does ------------------------------------------------

    def pause(self, paused: bool) -> None:
        self.store.set("paused", int(paused))
        self.changed()

    def print_test_sheet(self) -> Job:
        printer = self.config.printer
        notes = [f"{self.config.business.name} test sheet, {datetime.now():%Y-%m-%d %H:%M}",
                 f"red {printer.red:g}  green {printer.green:g}  blue {printer.blue:g}",
                 f"shift_right {printer.shift_right}  shift_down {printer.shift_down}"]
        sheet = test_sheet(self.media, printer, Image.open(SAMPLES / "1.jpg"), notes)
        path = Path(self.config.storage.photos) / "test-sheet.png"
        sheet.save(path, dpi=(self.media.dpi, self.media.dpi))
        return self.queue.add(path, "test", 1)

    # -- sample prints for the start screen ----------------------------------

    @cached_property
    def samples(self) -> dict[str, Image.Image]:
        photos = [Image.open(SAMPLES / f"{number}.jpg") for number in range(1, 5)]
        cards = {"strip": "white", "postcard": "white", "grid": "black"}
        return {layout.id: compose(layout, self.media, photos[:layout.shots], card=cards[layout.id],
                                   name=self.config.business.name, day=datetime.now().date())
                for layout in LAYOUTS.values()}


def _job(job: Job) -> dict:
    return {"id": job.id, "layout": job.layout, "copies": job.copies, "printed": job.printed,
            "state": job.state, "created": job.created}
