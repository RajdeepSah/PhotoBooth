"""One group of passengers' photos, from the first shot to the finished print.

There is one back seat, so there is one session. Starting another erases it, and
so does printing, leaving, or walking away: photos are kept no longer than they
are needed, and only ever in memory.
"""

from __future__ import annotations

import io
import secrets
import shutil
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from .compose import CARDS, LAYOUTS, LOOKS, Layout, compose, for_printer
from .config import Config
from .media import MEDIA

PREVIEW_SIDE = 1100
LARGEST_PHOTO = 24_000_000  # pixels; anything bigger is not from a webcam


class SessionError(Exception):
    """A request that makes no sense right now. The message says why."""


@dataclass(frozen=True)
class Style:
    """How the passengers want their print to look."""

    look: str
    card: str
    brighter: bool = False

    def __post_init__(self) -> None:
        if self.look not in LOOKS or self.card not in CARDS:
            raise SessionError("There is no such look.")


@dataclass
class Session:
    id: str
    layout: Layout
    folder: Path
    touched: float
    shots: dict[int, Path] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return len(self.shots) == self.layout.shots


class Sessions:
    def __init__(self, folder: Path, config: Config) -> None:
        self._folder = folder
        self._config = config
        self._media = MEDIA[config.printer.media]
        self._current: Session | None = None
        shutil.rmtree(folder, ignore_errors=True)  # whatever a crash left behind
        folder.mkdir(parents=True)

    @property
    def active(self) -> bool:
        return self._current is not None

    def start(self, layout: str) -> Session:
        if layout not in LAYOUTS:
            raise SessionError(f"There is no layout called {layout!r}.")
        self.end()
        name = secrets.token_hex(8)
        folder = self._folder / name
        folder.mkdir()
        self._current = Session(name, LAYOUTS[layout], folder, time.monotonic())
        return self._current

    def get(self, session_id: str) -> Session:
        if self._current is None or self._current.id != session_id:
            raise SessionError("Those photos have been erased. Please start again.")
        self._current.touched = time.monotonic()
        return self._current

    def end(self, session_id: str | None = None) -> None:
        """Erase the current photos, or do nothing if the session named is already gone."""
        if self._current and session_id in (None, self._current.id):
            shutil.rmtree(self._current.folder, ignore_errors=True)
            self._current = None

    def end_if_idle(self) -> bool:
        """The screen ends an abandoned session by itself. This is for when the screen has died."""
        limit = 4 * self._config.session.idle_seconds
        if self._current and time.monotonic() - self._current.touched > limit:
            self.end()
            return True
        return False

    # The three methods below do the slow work, so they are called in a thread.

    def add_shot(self, session: Session, number: int, photo: bytes) -> None:
        if not 1 <= number <= session.layout.shots:
            raise SessionError(f"A {session.layout.name.lower()} print has no photo {number}.")
        try:
            image = Image.open(io.BytesIO(photo), formats=["JPEG", "PNG"])
            if image.width * image.height > LARGEST_PHOTO:
                raise SessionError("That photo is too large.")
            image.load()
        except (UnidentifiedImageError, OSError, SyntaxError) as error:
            raise SessionError("That photo could not be read.") from error
        path = session.folder / f"{number}-{secrets.token_hex(4)}.jpg"
        ImageOps.exif_transpose(image).convert("RGB").save(path, quality=95, subsampling=0)
        old, session.shots[number] = session.shots.get(number), path
        if old:
            old.unlink(missing_ok=True)

    def preview(self, session: Session, style: Style) -> bytes:
        picture = self._compose(session, style)
        picture.thumbnail((PREVIEW_SIDE, PREVIEW_SIDE), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        picture.save(out, "JPEG", quality=88)
        return out.getvalue()

    def finish(self, session: Session, style: Style) -> Path:
        """Make the file that goes to the printer."""
        sheet = for_printer(self._compose(session, style), self._media, self._config.printer, card=style.card)
        path = session.folder / f"finished-{secrets.token_hex(4)}.png"
        sheet.save(path, dpi=(self._media.dpi, self._media.dpi), compress_level=1)
        return path

    def _compose(self, session: Session, style: Style) -> Image.Image:
        if not session.complete:
            raise SessionError("Take all the photos first.")
        photos = [Image.open(session.shots[number]) for number in sorted(session.shots)]
        return compose(session.layout, self._media, photos, name=self._config.business.name, day=date.today(),
                       look=style.look, card=style.card, brighter=style.brighter)
