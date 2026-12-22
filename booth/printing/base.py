"""What the print queue needs from a printer, whatever kind it is."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol

from ..faults import Fault

# The passes of a dye-sub print, in order.
STAGES = ("feeding", "yellow", "magenta", "cyan", "coating")


@dataclass(frozen=True)
class Health:
    """The printer right now."""

    fault: Fault | None = None
    stage: str | None = None
    stopped: bool = False  # it will not carry on until told to


class Sheet(Enum):
    """How one sheet sent to the printer is getting on."""

    WAITING = "waiting"
    PRINTED = "printed"
    REFUSED = "refused"  # the printer dropped it, so it has to be sent again


class Printer(Protocol):
    async def health(self) -> Health: ...

    async def send(self, name: str, picture: Path) -> int:
        """Hand over one sheet and return the printer's number for it."""

    async def find(self, name: str) -> int | None:
        """The number of a sheet sent earlier, if the printer has it."""

    async def check(self, number: int) -> Sheet: ...

    async def why_refused(self) -> Fault | None:
        """What made the printer drop the last sheet, if it said."""

    async def resume(self) -> None:
        """Carry on after a person has fixed a fault."""

    async def cancel(self, number: int) -> None: ...

    async def close(self) -> None: ...
