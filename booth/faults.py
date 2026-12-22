"""What can go wrong with the printer, and what to tell people about it.

Gutenprint's CP1500 backend reports trouble as text ending in a two-digit code,
such as "Printer error: No Ink (07)". The code is what counts: the same backend
also raises CUPS's "media-empty" alert for every fault, paper jams included.
Printers reached directly over the network use standard IPP keywords instead.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Fault:
    code: str
    title: str  # for passengers
    fix: str  # for the driver
    empties: tuple[str, ...] = ()  # supplies this fault proves have run out
    heals_itself: bool = False  # True when no one needs to tell the booth it is fixed


NO_PAPER = Fault("no_paper", "The booth is out of paper",
                 "Put paper in the cassette, glossy side up, and slide it back in.", ("paper",))
NO_TRAY = Fault("no_tray", "The paper cassette is out",
                "Slide the paper cassette into the front of the printer.")
WRONG_PAPER = Fault("wrong_paper", "The booth has the wrong paper",
                    "Load postcard-size paper in the postcard cassette.")
NO_INK = Fault("no_ink", "The booth is out of ink",
               "Fit a new ink cartridge in the side of the printer.", ("ink",))
WRONG_INK = Fault("wrong_ink", "The booth has the wrong ink",
                  "Fit the ink cartridge that came in the same box as the paper.")
NO_PAPER_OR_INK = Fault("no_paper_or_ink", "The booth is out of paper and ink",
                        "Load paper and fit a new ink cartridge.", ("paper", "ink"))
MISMATCH = Fault("mismatch", "The booth has the wrong paper or ink",
                 "Use postcard paper and postcard ink from the same box.")
PAPER_JAM = Fault("paper_jam", "The paper is stuck",
                  "Gently pull the paper out of the front or back slot. If you can't reach it, "
                  "turn the printer off and on.")
INK_JAM = Fault("ink_jam", "The ink cartridge is stuck",
                "Take the ink cartridge out, turn its small gear to take up any slack, and refit it.")
LOW_BATTERY = Fault("low_battery", "The printer's battery is low",
                    "Plug the printer into the power station.")
OFFLINE = Fault("offline", "The printer is switched off",
                "Turn the printer on and check its USB and power cables.", heals_itself=True)
NO_SERVICE = Fault("no_service", "The booth can't reach its printer",
                   "Check the printer is on. If it is, restart the booth.", heals_itself=True)
UNKNOWN = Fault("unknown", "The printer needs attention",
                "Look at the message on the printer's own screen.")

BY_CODE = {
    0x01: LOW_BATTERY, 0x02: NO_PAPER, 0x03: NO_TRAY, 0x04: WRONG_PAPER, 0x05: WRONG_PAPER,
    0x06: NO_INK, 0x07: NO_INK, 0x08: WRONG_INK, 0x09: NO_PAPER_OR_INK, 0x0A: MISMATCH,
    0x0B: PAPER_JAM, 0x0C: INK_JAM, 0x0D: WRONG_INK, 0x0E: WRONG_INK, 0x0F: WRONG_PAPER,
}

BY_KEYWORD = (
    ("offline", OFFLINE), ("shutdown", OFFLINE), ("media-jam", PAPER_JAM),
    ("marker-supply-empty", NO_INK), ("marker-supply-missing", NO_INK),
    ("input-tray-missing", NO_TRAY), ("media-empty", NO_PAPER), ("media-needed", NO_PAPER),
)


def diagnose(message: str, reasons: list[str], *, stopped: bool) -> Fault | None:
    """Work out what is wrong from what the print queue says, if anything is."""
    code = re.search(r"Printer error: .*\(([0-9a-fA-F]{2})\)", message)
    if code:
        return BY_CODE.get(int(code.group(1), 16), UNKNOWN)
    for keyword, fault in BY_KEYWORD:
        if any(reason.startswith(keyword) for reason in reasons):
            return fault
    return UNKNOWN if stopped else None
