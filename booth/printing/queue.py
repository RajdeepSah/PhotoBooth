"""Turns pictures into sheets of paper, one at a time, through every mishap.

Each sheet goes to the printer as a job of its own under a unique name, and is
looked up by that name before it is ever sent. So a crash or a restart can
neither lose a sheet nor print it twice, and the paper and ink counts are exact.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..config import Config
from ..faults import NO_SERVICE, UNKNOWN, Fault
from ..store import Job, Store
from .base import STAGES, Health, Printer, Sheet

log = logging.getLogger(__name__)

BUSY_POLL, IDLE_POLL = 0.5, 2.0
TIME_TO_STOP = 5.0
REFUSALS_ALLOWED = 3


@dataclass
class _AtPrinter:
    """The one sheet the printer is working on."""

    job_id: str
    number: int  # the printer's own number for it
    started: float | None  # None when we can't tell how long it has been going


class PrintQueue:
    def __init__(self, printer: Printer, store: Store, config: Config, pictures: Path, *,
                 moving: Callable[[], bool] = lambda: False,
                 changed: Callable[[], None] = lambda: None) -> None:
        self._printer = printer
        self._store = store
        self._config = config
        self._pictures = pictures
        self._moving = moving
        self._changed = changed
        self._full = {"paper": config.stock.paper, "ink": config.stock.ink}
        self._health = Health()
        self._refused: Fault | None = None  # a fault that only the driver can clear
        self._refusals = 0
        self._sheet: _AtPrinter | None = None
        self._wake = asyncio.Event()
        self._lock = asyncio.Lock()  # held while the sheet at the printer may change
        pictures.mkdir(parents=True, exist_ok=True)
        for supply, count in self._full.items():
            store.set_default(supply, count)
        store.set_default("sheet_seconds", config.printer.sheet_seconds)

    # -- what the rest of the booth asks -------------------------------------

    @property
    def fault(self) -> Fault | None:
        return self._refused or self._health.fault

    @property
    def stage(self) -> str | None:
        return self._health.stage

    @property
    def paper(self) -> int:
        return int(self._store.get("paper"))

    @property
    def ink(self) -> int:
        return int(self._store.get("ink"))

    @property
    def sheets_free(self) -> int:
        """Sheets that can still be promised to someone."""
        promised = sum(job.copies - job.printed for job in self._store.waiting_jobs())
        return max(min(self.paper, self.ink) - promised, 0)

    @property
    def sheet_seconds(self) -> float:
        return self._store.get("sheet_seconds")

    @property
    def held_until_stop(self) -> bool:
        """Whether a sheet is ready to print but waiting for the car to stop."""
        return (self._config.printer.hold_while_moving and self._sheet is None
                and self._moving() and bool(self._store.waiting_jobs()))

    def seconds_left(self) -> dict[str, int]:
        """How long until each waiting job is finished, if nothing goes wrong."""
        started = self._sheet.started if self._sheet else None
        total = started - time.monotonic() if started else 0.0
        left = {}
        for job in self._store.waiting_jobs():
            total += (job.copies - job.printed) * self.sheet_seconds
            left[job.id] = max(round(total), 1)
        return left

    def picture(self, job: Job) -> Path:
        return self._pictures / f"{job.id}.png"

    # -- what people ask for -------------------------------------------------

    def add(self, picture: Path, layout: str, copies: int) -> Job:
        """Print a finished picture. The file is moved, not copied."""
        job = self._store.add_job(layout, copies)
        picture.replace(self.picture(job))
        log.info("job %s: %d x %s", job.id, copies, layout)
        self._wake.set()
        return job

    def reprint(self, job: Job) -> bool:
        if job.state == "waiting" or not self.picture(job).exists():
            return False
        self._store.print_one_more(job)
        self._wake.set()
        return True

    async def cancel(self, job: Job) -> None:
        async with self._lock:
            self._store.finish_job(job, "cancelled")
            if self._sheet and self._sheet.job_id == job.id:
                await self._printer.cancel(self._sheet.number)
                if self._ink_is_down(self._health):
                    self._store.sheet_spoiled()
                self._sheet = None
        self._wake.set()

    async def refilled(self, supply: str, count: int | None = None) -> None:
        self._store.set(supply, self._full[supply] if count is None else count)
        if self.fault and supply in self.fault.empties:
            await self.fixed()

    async def fixed(self) -> None:
        """The driver says the printer is ready, so whatever had run out is full again."""
        async with self._lock:
            for supply in self.fault.empties if self.fault else ():
                if not self._store.get(supply):
                    self._store.set(supply, self._full[supply])
            if await self._has_stopped():
                await self._printer.resume()
            self._refused, self._refusals = None, 0
            self._health = Health()
        self._wake.set()

    async def _has_stopped(self) -> bool:
        """Whether the printer needs telling to go on. It reports a fault a moment
        before it stops, and until it has stopped there is nothing to resume."""
        deadline = time.monotonic() + TIME_TO_STOP
        while True:
            health = await self._printer.health()
            stopping = health.fault and not health.fault.heals_itself and not health.stopped
            if not stopping or time.monotonic() > deadline:
                return health.stopped
            await asyncio.sleep(BUSY_POLL)

    # -- the work ------------------------------------------------------------

    async def run(self) -> None:
        while True:
            self._wake.clear()
            try:
                async with self._lock:
                    await self._step()
            except Exception:
                # The next step looks the sheet up by name and carries on from
                # there. Giving up here would leave someone without their print.
                log.exception("print queue")
                self._sheet = None
            self._changed()
            try:
                await asyncio.wait_for(self._wake.wait(), BUSY_POLL if self._store.waiting_jobs() else IDLE_POLL)
            except TimeoutError:
                pass

    async def _step(self) -> None:
        self._notice(await self._printer.health())
        self._forget_old_pictures()
        if self._health.fault is NO_SERVICE:
            return  # there is no one to ask about anything else
        if self._sheet:
            await self._follow(self._store.job(self._sheet.job_id))
            return
        for job in self._store.waiting_jobs():
            if self.picture(job).exists():
                if not self.fault and not self.held_until_stop:
                    await self._start(job)
                return
            log.warning("job %s is lost: its picture went when the power did", job.id)
            self._store.finish_job(job, "lost")

    def _notice(self, health: Health) -> None:
        before, self._health = self._health, health
        if health.fault == before.fault:
            return
        if health.fault is None:
            log.info("printer: ready again")
            return
        log.warning("printer: %s", health.fault.code)
        if self._sheet:
            self._sheet.started = None
        for supply in health.fault.empties:
            self._store.set(supply, 0)
        if self._ink_is_down(before) and not health.fault.empties:
            self._store.sheet_spoiled()

    @staticmethod
    def _ink_is_down(health: Health) -> bool:
        """Whether stopping now would waste a sheet and its share of the ink."""
        return health.stage in STAGES[1:]

    async def _start(self, job: Job) -> None:
        number, started = await self._printer.find(job.sheet_name), None
        if number is None:
            number, started = await self._printer.send(job.sheet_name, self.picture(job)), time.monotonic()
            log.info("sheet %s sent", job.sheet_name)
        self._sheet = _AtPrinter(job.id, number, started)

    async def _follow(self, job: Job) -> None:
        state = await self._printer.check(self._sheet.number)
        if state is Sheet.WAITING:
            return
        if state is Sheet.PRINTED:
            self._refusals = 0
            if self._sheet.started:
                took = time.monotonic() - self._sheet.started
                self._store.set("sheet_seconds", 0.7 * self.sheet_seconds + 0.3 * took)
            self._store.sheet_printed(job)
            log.info("sheet %s printed; %d paper and %d ink left", job.sheet_name, self.paper, self.ink)
        else:
            self._refusals += 1
            self._refused = await self._printer.why_refused()
            if self._refusals >= REFUSALS_ALLOWED:
                self._refused = self._refused or UNKNOWN
            log.warning("sheet %s refused: %s", job.sheet_name, self._refused and self._refused.code)
            self._store.try_sheet_again(job)
        self._sheet = None
        self._wake.set()  # the next sheet need not wait for the next poll

    def _forget_old_pictures(self) -> None:
        cutoff = time.time() - self._config.session.keep_minutes * 60
        for path in self._pictures.glob("*.png"):
            job = self._store.job(path.stem)
            if job is None or (job.finished and job.finished < cutoff):
                path.unlink(missing_ok=True)
