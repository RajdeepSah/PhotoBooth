"""A small client for the Internet Printing Protocol (RFC 8010 and RFC 8011).

It is how CUPS, the print service on the booth computer, is controlled. Using
it directly gives us the printer's state as data, where the command-line tools
would give us English sentences to pick apart.
"""

from __future__ import annotations

import getpass
import struct
from dataclasses import dataclass, field
from pathlib import Path

import aiohttp

PRINT_JOB = 0x0002
CANCEL_JOB = 0x0008
GET_JOB_ATTRIBUTES = 0x0009
GET_JOBS = 0x000A
GET_PRINTER_ATTRIBUTES = 0x000B
RESUME_PRINTER = 0x0011

NOT_FOUND = 0x0406

INTEGER, BOOLEAN, ENUM = 0x21, 0x22, 0x23
NAME, KEYWORD, URI = 0x42, 0x44, 0x45
CHARSET, LANGUAGE, MIME_TYPE = 0x47, 0x48, 0x49

_OPERATION_GROUP, _JOB_GROUP, _END, _PRINTER_GROUP = 0x01, 0x02, 0x03, 0x04
_FIRST_TEXT_TAG = 0x40

# Where CUPS listens for programs on the same computer: Linux, then macOS.
CUPS_SOCKETS = ("/run/cups/cups.sock", "/private/var/run/cupsd")

Attribute = tuple[int, str, object]


class IppError(Exception):
    """CUPS answered, and the answer was no."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"{message} (IPP status 0x{status:04x})")
        self.status = status


class Unreachable(Exception):
    """CUPS is not running."""


@dataclass
class Response:
    status: int
    operation: dict[str, list] = field(default_factory=dict)
    printers: list[dict[str, list]] = field(default_factory=list)
    jobs: list[dict[str, list]] = field(default_factory=list)


def encode(operation: int, attributes: list[Attribute], job: list[Attribute] = (),
           *, request_id: int = 1) -> bytes:
    out = bytearray(struct.pack(">BBHI", 2, 0, operation, request_id))
    out.append(_OPERATION_GROUP)
    for attribute in attributes:
        _put(out, *attribute)
    if job:
        out.append(_JOB_GROUP)
        for attribute in job:
            _put(out, *attribute)
    out.append(_END)
    return bytes(out)


def _put(out: bytearray, tag: int, name: str, value: object) -> None:
    if isinstance(value, list):  # only the first of several values carries the name
        for index, item in enumerate(value):
            _put(out, tag, "" if index else name, item)
        return
    if tag in (INTEGER, ENUM):
        raw = struct.pack(">i", value)
    elif tag == BOOLEAN:
        raw = bytes([bool(value)])
    else:
        raw = str(value).encode()
    encoded = name.encode()
    out += struct.pack(">BH", tag, len(encoded)) + encoded + struct.pack(">H", len(raw)) + raw


def decode(data: bytes) -> Response:
    try:
        return _decode(data)
    except (struct.error, IndexError):
        raise IppError(0x0500, "CUPS sent an incomplete reply") from None


def _decode(data: bytes) -> Response:
    _, _, status, _ = struct.unpack_from(">BBHI", data)
    response = Response(status)
    position, group, last = 8, response.operation, ""
    while data[position] != _END:
        tag = data[position]
        position += 1
        if tag < 0x10:  # the start of another printer or job
            group = response.operation if tag == _OPERATION_GROUP else {}
            if tag == _JOB_GROUP:
                response.jobs.append(group)
            elif tag == _PRINTER_GROUP:
                response.printers.append(group)
            continue
        (length,) = struct.unpack_from(">H", data, position)
        name = data[position + 2:position + 2 + length].decode("utf-8", "replace")
        position += 2 + length
        (length,) = struct.unpack_from(">H", data, position)
        raw = data[position + 2:position + 2 + length]
        position += 2 + length
        if name:
            last = name
            group[last] = []
        group.setdefault(last, []).append(_value(tag, raw))
    return response


def _value(tag: int, raw: bytes) -> object:
    if tag in (INTEGER, ENUM):
        return struct.unpack(">i", raw)[0]
    if tag == BOOLEAN:
        return raw != b"\x00"
    return raw.decode("utf-8", "replace") if tag >= _FIRST_TEXT_TAG else raw


class CupsClient:
    """Sends requests about one print queue.

    CUPS identifies callers on its local socket by their Linux user, so
    restarting a stopped queue needs no stored password: it is enough for the
    booth's user to be in the lpadmin group.
    """

    def __init__(self, queue: str, socket: str | None = None) -> None:
        self.uri = f"ipp://localhost/printers/{queue}"
        self.user = getpass.getuser()
        self._url = f"http://localhost:631/printers/{queue}"
        self._socket = socket or next((path for path in CUPS_SOCKETS if Path(path).exists()), CUPS_SOCKETS[0])
        self._http: aiohttp.ClientSession | None = None

    async def close(self) -> None:
        if self._http:
            await self._http.close()

    async def request(self, operation: int, attributes: list[Attribute] = (),
                      job: list[Attribute] = (), document: bytes = b"",
                      *, as_admin: bool = False) -> Response:
        if self._http is None:
            self._http = aiohttp.ClientSession(connector=aiohttp.UnixConnector(self._socket))
        body = encode(operation, [
            (CHARSET, "attributes-charset", "utf-8"),
            (LANGUAGE, "attributes-natural-language", "en"),
            (URI, "printer-uri", self.uri),
            (NAME, "requesting-user-name", self.user),
            *attributes,
        ], job) + document
        headers = {"Content-Type": "application/ipp"}
        if as_admin:
            headers["Authorization"] = f"PeerCred {self.user}"
        try:
            async with self._http.post(self._url, data=body, headers=headers,
                                       timeout=aiohttp.ClientTimeout(total=30)) as reply:
                if reply.status in (401, 403):
                    raise IppError(0x0403, f"CUPS refused: add the user {self.user} to the lpadmin group")
                if reply.status != 200:
                    raise IppError(0x0500, f"CUPS answered HTTP {reply.status}")
                response = decode(await reply.read())
        except (aiohttp.ClientError, TimeoutError, OSError) as error:
            raise Unreachable(str(error) or type(error).__name__) from error
        if response.status >= 0x0400:
            message = response.operation.get("status-message", ["CUPS refused the request"])[0]
            raise IppError(response.status, message)
        return response
