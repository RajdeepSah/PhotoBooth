"""A printer made of nothing, for trying the booth without one.

It takes as long as a real dye-sub print, reports the same passes, and leaves
each finished sheet as a PNG in a folder.
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from ..faults import Fault
from .base import STAGES, Health, Sheet


class SimulatedPrinter:
    def __init__(self, output: Path, sheet_seconds: float) -> None:
        output.mkdir(parents=True, exist_ok=True)
        self.output = output
        self.sheet_seconds = sheet_seconds
        self.fault: Fault | None = None  # set this to break the printer
        self._numbers: dict[str, int] = {}
        self._pictures: dict[int, Path] = {}
        self._printing: int | None = None
        self._started = 0.0

    async def close(self) -> None:
        pass

    async def health(self) -> Health:
        self._advance()
        if self.fault:
            return Health(self.fault, stopped=not self.fault.heals_itself)
        if self._printing is None:
            return Health()
        done = (time.monotonic() - self._started) / self.sheet_seconds
        return Health(stage=STAGES[int(done * len(STAGES))])

    async def send(self, name: str, picture: Path) -> int:
        number = self._numbers[name] = len(self._numbers) + 1
        self._pictures[number] = picture
        self._advance()
        return number

    async def find(self, name: str) -> int | None:
        return self._numbers.get(name)

    async def check(self, number: int) -> Sheet:
        self._advance()
        return Sheet.WAITING if number in self._pictures else Sheet.PRINTED

    async def why_refused(self) -> Fault | None:
        return None

    async def resume(self) -> None:
        self.fault = None

    async def cancel(self, number: int) -> None:
        self._pictures.pop(number, None)
        if self._printing == number:
            self._printing = None

    def _advance(self) -> None:
        if self.fault:
            self._printing = None  # the sheet starts again once the fault is fixed
            return
        now = time.monotonic()
        if self._printing is not None and now - self._started >= self.sheet_seconds:
            picture = self._pictures.pop(self._printing)
            name = next(name for name, number in self._numbers.items() if number == self._printing)
            shutil.copyfile(picture, self.output / f"{name}.png")
            self._printing = None
        if self._printing is None and self._pictures:
            self._printing, self._started = min(self._pictures), now
