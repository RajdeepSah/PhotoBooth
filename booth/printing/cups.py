"""A real printer, reached through a CUPS queue on the booth computer."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from ..faults import NO_SERVICE, OFFLINE, Fault, diagnose
from . import ipp
from .base import Health, Sheet

log = logging.getLogger(__name__)

IDLE, PROCESSING, STOPPED = 3, 4, 5
CANCELED, ABORTED, COMPLETED = 7, 8, 9

# Gutenprint's name for each pass, as it appears in the queue's message.
PASSES = {"Feeding Paper": "feeding", "Printing YELLOW": "yellow", "Printing MAGENTA": "magenta",
          "Printing CYAN": "cyan", "Printing LAMINATE": "coating"}


class CupsPrinter:
    def __init__(self, queue: str, *, usb_id: str = "", socket: str | None = None,
                 usb_devices: str = "/sys/bus/usb/devices") -> None:
        self._client = ipp.CupsClient(queue, socket)
        self._usb_id = usb_id.lower()
        self._usb_devices = Path(usb_devices)

    async def close(self) -> None:
        await self._client.close()

    async def health(self) -> Health:
        try:
            state, message, reasons = await self._queue()
        except ipp.IppError as error:
            # A printer gets its queue the first time it is switched on.
            not_set_up = error.status == ipp.NOT_FOUND and not self._plugged_in()
            return Health(OFFLINE if not_set_up else NO_SERVICE)
        except ipp.Unreachable:
            return Health(NO_SERVICE)
        stopped = state == STOPPED
        if not self._plugged_in():
            return Health(OFFLINE, stopped=stopped)
        # An idle queue goes on showing whatever its last sheet left behind.
        if state == IDLE:
            message = ""
        # The CP1500's driver raises "media-empty" for every fault, and takes it back
        # only when the printer has answered it again, which can be well after the queue
        # was restarted. So over USB the code in the message says what is wrong. Only
        # "offline" always means something: a sheet is waiting for the printer.
        if state == IDLE or self._usb_id:
            reasons = [reason for reason in reasons if reason.startswith("offline")]
        # Other queues also drop their message on a restart before their old alerts.
        elif state == PROCESSING and not message:
            reasons = []
        return Health(diagnose(message, reasons, stopped=stopped),
                      _stage(message) if state == PROCESSING else None, stopped)

    async def why_refused(self) -> Fault | None:
        _, message, _ = await self._queue()
        return diagnose(message, [], stopped=False)

    async def _queue(self) -> tuple[int, str, list[str]]:
        reply = await self._client.request(ipp.GET_PRINTER_ATTRIBUTES, [
            (ipp.KEYWORD, "requested-attributes",
             ["printer-state", "printer-state-message", "printer-state-reasons"]),
        ])
        queue = reply.printers[0]
        return (queue["printer-state"][0], queue.get("printer-state-message", [""])[0],
                queue.get("printer-state-reasons", []))

    async def send(self, name: str, picture: Path) -> int:
        reply = await self._client.request(ipp.PRINT_JOB, [
            (ipp.NAME, "job-name", name),
            (ipp.MIME_TYPE, "document-format", "image/png"),
        ], document=picture.read_bytes())
        return reply.jobs[0]["job-id"][0]

    async def find(self, name: str) -> int | None:
        for which in ("not-completed", "completed"):
            reply = await self._client.request(ipp.GET_JOBS, [
                (ipp.KEYWORD, "which-jobs", which),
                (ipp.KEYWORD, "requested-attributes", ["job-id", "job-name"]),
            ])
            for job in reply.jobs:
                if job.get("job-name") == [name]:
                    return job["job-id"][0]
        return None

    async def check(self, number: int) -> Sheet:
        try:
            reply = await self._client.request(ipp.GET_JOB_ATTRIBUTES, [
                (ipp.INTEGER, "job-id", number),
                (ipp.KEYWORD, "requested-attributes", ["job-state"]),
            ])
        except ipp.IppError as error:
            if error.status == ipp.NOT_FOUND:
                return Sheet.REFUSED
            raise
        state = reply.jobs[0]["job-state"][0]
        if state == COMPLETED:
            return Sheet.PRINTED
        return Sheet.REFUSED if state in (CANCELED, ABORTED) else Sheet.WAITING

    async def resume(self) -> None:
        await self._client.request(ipp.RESUME_PRINTER, as_admin=True)

    async def cancel(self, number: int) -> None:
        try:
            await self._client.request(ipp.CANCEL_JOB, [(ipp.INTEGER, "job-id", number)])
        except ipp.IppError as error:
            log.info("sheet %s could not be canceled: %s", number, error)  # it had already finished

    def _plugged_in(self) -> bool:
        """A printer that is off vanishes from USB. CUPS only notices when it next prints."""
        if not self._usb_id:
            return True
        for vendor in self._usb_devices.glob("*/idVendor"):
            try:
                product = (vendor.parent / "idProduct").read_text().strip()
                if f"{vendor.read_text().strip()}:{product}" == self._usb_id:
                    return True
            except OSError:
                continue  # unplugged while we were looking
        return False


def _stage(message: str) -> str | None:
    found = re.search(r"Printer state: (.+)", message)
    return PASSES.get(found.group(1).strip()) if found else None
