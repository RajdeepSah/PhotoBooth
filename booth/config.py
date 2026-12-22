"""Settings, read once at start-up from one TOML file.

Every setting has a working default, so the booth runs with no file at all.
Anything misspelt or of the wrong type stops start-up with a message that names
the setting: a typo must not turn into a booth that quietly misbehaves.
"""

from __future__ import annotations

import dataclasses
import difflib
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .media import MEDIA


class ConfigError(Exception):
    """The settings file needs fixing. The message says what and where."""


@dataclass(frozen=True)
class Business:
    name: str = "Backseat Booth"
    price: str = ""  # shown on the start screen, e.g. "$5 a print"
    pay_url: str = ""  # shown as a QR code when the print is ready
    pay_label: str = "Enjoyed it? Tip your driver"


@dataclass(frozen=True)
class Session:
    countdown: int = 3
    max_copies: int = 4
    idle_seconds: int = 45
    keep_minutes: int = 10  # how long a finished picture is kept for a reprint


@dataclass(frozen=True)
class Printer:
    mode: str = "simulated"  # "simulated" or "cups"
    queue: str = "booth"  # the CUPS queue to print to
    usb_id: str = ""  # e.g. "04a9:3302"; lets the booth see that the printer is off
    media: str = "selphy-postcard"
    sheet_seconds: int = 60  # first guess; the booth then learns the real figure
    red: float = 1.0  # colour trim for the paper, not the screen
    green: float = 1.0
    blue: float = 1.0
    shift_right: int = 0  # centring, in pixels: 12 is about a millimetre
    shift_down: int = 0
    hold_while_moving: bool = False


@dataclass(frozen=True)
class Stock:
    paper: int = 18  # sheets in a full CP1500 cassette
    ink: int = 54  # prints in one RP-108 ink cartridge
    low: int = 4


@dataclass(frozen=True)
class Light:
    driver: str = "none"  # "none" or "gpio"
    pin: int = 18


@dataclass(frozen=True)
class Motion:
    driver: str = "none"  # "none" or "gps"
    device: str = "/dev/ttyACM0"


@dataclass(frozen=True)
class Driver:
    pin: str = "0000"
    shutdown_command: tuple[str, ...] = ()


@dataclass(frozen=True)
class Server:
    host: str = "127.0.0.1"
    port: int = 8080


@dataclass(frozen=True)
class Storage:
    # On the booth computer the photo folder is in memory, never on the card.
    photos: str = str(Path(tempfile.gettempdir()) / "backseat-booth" / "photos")
    data: str = "data"


@dataclass(frozen=True)
class Config:
    business: Business = field(default_factory=Business)
    session: Session = field(default_factory=Session)
    printer: Printer = field(default_factory=Printer)
    stock: Stock = field(default_factory=Stock)
    light: Light = field(default_factory=Light)
    motion: Motion = field(default_factory=Motion)
    driver: Driver = field(default_factory=Driver)
    server: Server = field(default_factory=Server)
    storage: Storage = field(default_factory=Storage)


CHOICES = {
    "printer.mode": ("simulated", "cups"),
    "printer.media": tuple(MEDIA),
    "light.driver": ("none", "gpio"),
    "motion.driver": ("none", "gps"),
}

RANGES = {
    "session.countdown": (1, 10),
    "session.max_copies": (1, 18),
    "session.idle_seconds": (5, 600),
    "session.keep_minutes": (0, 1440),
    "printer.sheet_seconds": (5, 600),
    "printer.red": (0.5, 1.5),
    "printer.green": (0.5, 1.5),
    "printer.blue": (0.5, 1.5),
    "printer.shift_right": (-60, 60),
    "printer.shift_down": (-60, 60),
    "stock.paper": (1, 1000),
    "stock.ink": (1, 1000),
    "stock.low": (0, 100),
    "server.port": (1, 65535),
}


def load(path: Path | None) -> Config:
    """Read the settings file, or return the defaults when there is none."""
    if path is None:
        return Config()
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"There is no settings file at {path}.") from None
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path} is not valid TOML: {error}.") from None
    return parse(raw)


def parse(raw: dict) -> Config:
    sections = {f.name: f.default_factory for f in dataclasses.fields(Config)}
    _reject_unknown(raw, sections, "section")
    config = Config(**{name: _section(name, kind, raw.get(name, {}))
                       for name, kind in sections.items()})
    if not (config.driver.pin.isdigit() and 4 <= len(config.driver.pin) <= 8):
        raise ConfigError("driver.pin must be 4 to 8 digits, in quotes.")
    if config.motion.driver == "none" and config.printer.hold_while_moving:
        raise ConfigError("printer.hold_while_moving needs a speed source: set motion.driver to \"gps\".")
    return config


def _section(name: str, kind: type, raw: object):
    if not isinstance(raw, dict):
        raise ConfigError(f"[{name}] must be a section of settings.")
    fields = {f.name: f.default for f in dataclasses.fields(kind)}
    _reject_unknown(raw, fields, "setting", prefix=f"{name}.")
    return kind(**{key: _value(f"{name}.{key}", fields[key], value) for key, value in raw.items()})


def _value(where: str, default: object, value: object):
    if isinstance(default, tuple):
        if not (isinstance(value, list) and all(isinstance(item, str) for item in value)):
            raise ConfigError(f"{where} must be a list of strings.")
        return tuple(value)
    if isinstance(default, float) and type(value) is int:
        value = float(value)
    if type(value) is not type(default):
        wanted = {str: "text in quotes", int: "a whole number", float: "a number", bool: "true or false"}
        raise ConfigError(f"{where} must be {wanted[type(default)]}, not {value!r}.")
    if where in CHOICES and value not in CHOICES[where]:
        raise ConfigError(f"{where} must be one of: {', '.join(CHOICES[where])}. It is {value!r}.")
    if where in RANGES and not RANGES[where][0] <= value <= RANGES[where][1]:
        low, high = RANGES[where]
        raise ConfigError(f"{where} must be between {low} and {high}. It is {value}.")
    return value


def _reject_unknown(raw: dict, known: dict, what: str, prefix: str = "") -> None:
    for key in raw:
        if key not in known:
            close = difflib.get_close_matches(key, known, n=1)
            hint = f" Did you mean {prefix}{close[0]}?" if close else ""
            raise ConfigError(f"Unknown {what}: {prefix}{key}.{hint}")
