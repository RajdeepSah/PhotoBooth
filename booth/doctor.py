"""Checks the kit piece by piece and says what to do about anything that is wrong."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from .config import Config
from .printing import ipp
from .printing.cups import CupsPrinter

GOOD, WARNING, BAD = "ok  ", "note", "FAIL"
Finding = tuple[str, str]


def run(config: Config) -> int:
    findings = [finding for check in (_printer, _camera, _light, _gps, _clock, _power, _photos, _pin)
                for finding in check(config)]
    for mark, text in findings:
        print(f"{mark}  {text}")
    return 1 if any(mark == BAD for mark, _ in findings) else 0


def _printer(config: Config) -> Iterator[Finding]:
    if config.printer.mode == "simulated":
        yield WARNING, "Printer: simulated. Set printer.mode to \"cups\" to print on paper."
        return

    async def ask():
        printer = CupsPrinter(config.printer.queue, usb_id=config.printer.usb_id)
        try:
            await printer._queue()
            return await printer.health()
        finally:
            await printer.close()
    try:
        health = asyncio.run(ask())
    except ipp.Unreachable:
        yield BAD, "Printer: CUPS is not running. Start it with: sudo systemctl start cups"
    except ipp.IppError as error:
        yield BAD, (f"Printer: not set up yet ({error}). It sets itself up when you switch it on. "
                    "If it is on, check its USB cable.")
    else:
        if health.fault:
            yield BAD, f"Printer: {health.fault.title.lower()}. {health.fault.fix}"
        else:
            yield GOOD, f"Printer: the queue \"{config.printer.queue}\" is ready."


def _camera(config: Config) -> Iterator[Finding]:
    cameras = {(device / "name").read_text().strip() for device in Path("/sys/class/video4linux").glob("video*")
               if "/usb" in str((device / "device").resolve())}
    if cameras:
        yield GOOD, f"Camera: {', '.join(sorted(cameras))}"
    else:
        yield BAD, "Camera: no USB camera found. Check its cable."


def _light(config: Config) -> Iterator[Finding]:
    if config.light.driver == "none":
        yield WARNING, "Light: none. Photos after dark will rely on the screen's glow."
    elif problem := _pins():
        yield BAD, f"Light: this computer can't switch it ({problem}). Run deploy/install.sh again."
    else:
        yield GOOD, f"Light: switched by GPIO{config.light.pin}. Check that it comes on with the camera."


def _pins() -> str | None:
    """What keeps us from the computer's pins, if anything. It takes none of them,
    because the booth may be using them right now."""
    reach = "from gpiozero.pins.lgpio import LGPIOFactory; LGPIOFactory().close()"
    with tempfile.TemporaryDirectory() as folder:  # lgpio leaves a file wherever it starts
        done = subprocess.run([sys.executable, "-c", reach], cwd=folder, capture_output=True, text=True)
    return done.stderr.strip().splitlines()[-1] if done.returncode else None


def _gps(config: Config) -> Iterator[Finding]:
    if config.motion.driver == "gps":
        found = Path(config.motion.device).exists()
        yield (GOOD if found else BAD), f"GPS: {config.motion.device} {'is there' if found else 'is missing. Check its cable.'}"


def _clock(config: Config) -> Iterator[Finding]:
    yield GOOD, f"Clock: {datetime.now():%A %d %B %Y, %H:%M}. This date goes on the prints."
    battery = Path("/sys/class/rtc/rtc0/battery_voltage")
    if battery.exists() and int(battery.read_text()) < 2_000_000:
        yield WARNING, "Clock: no charged clock battery, so the date will be wrong after the power has been off."


def _power(config: Config) -> Iterator[Finding]:
    if not shutil.which("vcgencmd"):
        return
    answer = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True).stdout.strip()
    if not answer.startswith("throttled="):
        yield WARNING, "Power: could not be read."
    elif int(answer.removeprefix("throttled="), 16) & 0x10001:
        yield BAD, "Power: the voltage has dipped since start-up. Use the official 27 W supply and a short cable."
    else:
        yield GOOD, "Power: steady since start-up."


def _photos(config: Config) -> Iterator[Finding]:
    folder = Path(config.storage.photos)
    while not folder.exists():
        folder = folder.parent
    kind = subprocess.run(["stat", "-f", "-c", "%T", folder], capture_output=True, text=True).stdout.strip()
    if kind == "tmpfs":
        yield GOOD, f"Photos: kept in memory only, at {config.storage.photos}."
    else:
        yield WARNING, f"Photos: {config.storage.photos} is on a disk. On the booth computer use a folder under /run."


def _pin(config: Config) -> Iterator[Finding]:
    if config.driver.pin == "0000":
        yield WARNING, "PIN: still 0000. Set driver.pin so passengers can't open the driver's screen."
