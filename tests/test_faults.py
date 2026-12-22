import pytest

from booth import faults
from booth.faults import diagnose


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
