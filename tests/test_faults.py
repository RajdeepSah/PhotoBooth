import pytest

from booth import faults
from booth.faults import diagnose
from booth.printing.cups import IDLE, PROCESSING, STOPPED, CupsPrinter


@pytest.mark.parametrize("message, reasons, stopped, expected", [
    ("Printer error: Paper Feed (No Paper?) (02)", ["media-empty", "paused"], True, faults.NO_PAPER),
    # The driver raises "media-empty" whatever happens, so the code has to win.
    ("Printer error: Paper jam (0b)", ["media-empty", "paused"], True, faults.PAPER_JAM),
    ("Printer error: No Ink (07)", ["media-empty"], True, faults.NO_INK),
    ("Printer error: Something new (7f)", ["media-empty"], True, faults.UNKNOWN),
    # Other printers use the standard words.
    ("", ["marker-supply-empty-error"], True, faults.NO_INK),
    ("", ["offline-report"], False, faults.OFFLINE),
    ("", ["paused"], True, faults.UNKNOWN),
    ("Printer state: Printing YELLOW", ["none"], False, None),
    ("", [], False, None),
])
def test_diagnosis(message, reasons, stopped, expected):
    assert diagnose(message, reasons, stopped=stopped) is expected


@pytest.mark.parametrize("usb_id, state, message, reasons, expected", [
    # What a real queue says after a restart, until the printer has answered.
    ("1:2", PROCESSING, "", ["media-empty"], None),
    ("1:2", PROCESSING, "Printing started", ["media-empty"], None),
    ("1:2", PROCESSING, "Printing page 1, 49%", ["media-empty", "connecting-to-device"], None),
    ("1:2", PROCESSING, "Printer error: No Ink (07)", ["none"], faults.NO_INK),
    ("1:2", STOPPED, "Printer error: Paper jam (0b)", ["media-empty", "paused"], faults.PAPER_JAM),
    ("1:2", IDLE, "Printer error: No Ink (07)", ["media-empty"], None),
    ("1:2", IDLE, "", ["offline-report"], faults.OFFLINE),
    # A printer on the network has no codes, only the alerts.
    ("", PROCESSING, "Sending data to printer.", ["media-empty-error"], faults.NO_PAPER),
    ("", PROCESSING, "", ["media-empty-error"], None),
])
async def test_what_a_queue_says(monkeypatch, usb_id, state, message, reasons, expected):
    async def says():
        return state, message, reasons
    printer = CupsPrinter("booth", usb_id=usb_id)
    monkeypatch.setattr(printer, "_queue", says)
    monkeypatch.setattr(printer, "_plugged_in", lambda: True)
    assert (await printer.health()).fault is expected
    await printer.close()
