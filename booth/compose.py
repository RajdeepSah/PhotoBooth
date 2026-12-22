"""Lays the photos out on a card, exactly as it will come out of the printer.

Passengers see the very picture that gets printed, only smaller. The printer's
version adds what the paper loses: a border of card colour that falls off the
edges, and the colour trim for that printer.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from .config import Printer
from .media import Media

FONTS = Path(__file__).parent / "fonts"
BOLD, SEMIBOLD = "BarlowCondensed-ExtraBold.ttf", "BarlowCondensed-SemiBold.ttf"

NIGHT, CREAM, WHITE, YELLOW = "#15161A", "#FBF6EA", "#FFFFFF", "#FFC52E"

LOOKS = {"colour": "Colour", "mono": "Black & white", "warm": "Warm film"}
CARDS = {"white": "White", "black": "Black"}

Box = tuple[int, int, int, int]


@dataclass(frozen=True)
class Layout:
    id: str
    name: str
    about: str
    shots: int
    landscape: bool = True
    columns: int = 1


LAYOUTS = {layout.id: layout for layout in (
    Layout("strip", "Photo strips", "Three poses, two matching strips", shots=3, landscape=False),
    Layout("postcard", "Postcard", "One big picture of everyone", shots=1),
    Layout("grid", "Four-up", "Four poses on one card", shots=4, columns=2),
)}

# Sizes are for a card 1180 pixels across its short side and scale from there.
_SHORT_SIDE = 1180
_GAP = 24
_STRIP_MARGIN, _STRIP_FOOTER = 36, 368
_CARD_MARGIN, _CARD_FOOTER = 48, 150


@dataclass(frozen=True)
class Plan:
    """Where everything goes on one card, in pixels."""

    size: tuple[int, int]
    frames: tuple[Box, ...]  # for a strip card, those of the left-hand strip
    footer: Box

    @property
    def ratio(self) -> float:
        left, top, right, bottom = self.frames[0]
        return (right - left) / (bottom - top)


@lru_cache
def plan(layout: Layout, media: Media) -> Plan:
    short, long = media.visible
    unit = short / _SHORT_SIDE
    if layout.landscape:
        size = width, height = long, short
        margin, footer = round(_CARD_MARGIN * unit), round(_CARD_FOOTER * unit)
    else:
        size = short, long
        width, height = short // 2, long
        margin, footer = round(_STRIP_MARGIN * unit), round(_STRIP_FOOTER * unit)
    gap = round(_GAP * unit)
    columns, rows = layout.columns, layout.shots // layout.columns
    across = (width - 2 * margin - (columns - 1) * gap) // columns
    down = (height - margin - footer - (rows - 1) * gap) // rows
    frames = tuple(
        (left, top, left + across, top + down)
        for top in (margin + row * (down + gap) for row in range(rows))
        for left in (margin + column * (across + gap) for column in range(columns)))
    return Plan(size, frames, (margin, height - footer, width - margin, height))


def compose(layout: Layout, media: Media, shots: list[Image.Image], *, name: str, day: date,
            look: str = "colour", card: str = "white", brighter: bool = False) -> Image.Image:
    """Draw the card as people will see it: trimmed, and the right way up.

    `brighter` is for faces left dark by a bright window behind them. Passengers
    choose it. The booth can't: it has no way to tell a face in shadow from a
    well-lit one with darker skin.
    """
    where = plan(layout, media)
    picture = Image.new("RGB", where.size, _background(card))
    for shot, box in zip(shots, where.frames, strict=True):
        size = box[2] - box[0], box[3] - box[1]
        photo = ImageOps.fit(shot, size, Image.Resampling.LANCZOS)
        if brighter:
            photo = photo.point(_LIFT * 3)
        picture.paste(_LOOKS[look](photo), box[:2])
    _draw_footer(picture, where.footer, layout, card, name, day)
    if not layout.landscape:
        width, height = where.size
        picture.paste(picture.crop((0, 0, width // 2, height)), (width // 2, 0))
        _draw_cut_marks(picture)
    return picture


def for_printer(picture: Image.Image, media: Media, printer: Printer, *, card: str = "white") -> Image.Image:
    """The same card as the printer wants it: upright, with spare edges to lose."""
    if picture.width > picture.height:
        picture = picture.transpose(Image.Transpose.ROTATE_90)
    sheet = Image.new("RGB", media.size, _background(card))
    sheet.paste(picture, (media.trim_x + printer.shift_right, media.trim_y + printer.shift_down))
    return _trim_colour(sheet, printer)


def _trim_colour(sheet: Image.Image, printer: Printer) -> Image.Image:
    gains = printer.red, printer.green, printer.blue
    if gains == (1.0, 1.0, 1.0):
        return sheet
    return sheet.point([min(round(value * gain), 255) for gain in gains for value in range(256)])


def test_sheet(media: Media, printer: Printer, photo: Image.Image, notes: list[str]) -> Image.Image:
    """A sheet for judging the printer: its colour balance, and how much it cuts off.

    The rulers count millimetres from the edge of the raster, so the first
    number still visible on each side is what that side lost.
    """
    width, height = media.size
    sheet = Image.new("RGB", media.size, WHITE)
    draw = ImageDraw.Draw(sheet)
    mm = media.dpi / 25.4
    small = _font(26)
    for step in range(0, 13):
        at, length = round(step * mm), 60 if step % 2 == 0 else 36
        middle_x, middle_y = width // 2, height // 2
        for line, label, anchor in (
                ((at, middle_y - length, at, middle_y), (at, middle_y - length - 6), "mb"),
                ((width - 1 - at, middle_y - length, width - 1 - at, middle_y), (width - 1 - at, middle_y - length - 6), "mb"),
                ((middle_x - length, at, middle_x, at), (middle_x - length - 6, at), "rm"),
                ((middle_x - length, height - 1 - at, middle_x, height - 1 - at), (middle_x - length - 6, height - 1 - at), "rm")):
            draw.line(line, fill=NIGHT, width=2)
            if step % 2 == 0 and step:
                draw.text(label, str(step), font=small, fill=NIGHT, anchor=anchor)

    left, right = 200, width - 200
    top = 200
    photo = ImageOps.fit(photo, (right - left, round((right - left) / 1.7)), Image.Resampling.LANCZOS)
    sheet.paste(photo, (left, top))
    top += photo.height + 30
    patches = ("#FF0000", "#00FF00", "#0000FF", "#00FFFF", "#FF00FF", "#FFFF00", "#8A573A", "#E9B48C")
    for row in (patches, [f"#{level:02X}{level:02X}{level:02X}" for level in range(0, 256, 17)]):
        across = (right - left) / len(row)
        for index, colour in enumerate(row):
            draw.rectangle((left + index * across, top, left + (index + 1) * across, top + 110), fill=colour)
        top += 130
    # Below the vertical rulers, so nothing overlaps them.
    top = max(top, height // 2 + 40)
    for note in notes:
        draw.text((left, top), note, font=_font(38), fill=NIGHT)
        top += 52
    return _trim_colour(sheet, printer)


def _mono(photo: Image.Image) -> Image.Image:
    grey = photo.convert("L").point(_CONTRAST)
    return Image.merge("RGB", (grey, grey, grey))


def _warm(photo: Image.Image) -> Image.Image:
    toned = photo.convert("RGB", (1.06, 0.03, 0.00, 6, 0.03, 0.97, 0.00, 4, 0.02, 0.10, 0.74, 12))
    return ImageChops.blend(toned, toned.point(_CONTRAST * 3), 0.35)


# Opens the shadows and leaves black and white where they are.
_LIFT = [round(255 * (value / 255) ** 0.65) for value in range(256)]

# A gentle S-curve: darker shadows and brighter highlights around the same middle.
_CONTRAST = [round(255 * (v + 0.16 * math.sin(2 * math.pi * (v - 0.5)) / 2)) for v in (i / 255 for i in range(256))]
_LOOKS = {"colour": lambda photo: photo, "mono": _mono, "warm": _warm}


def _background(card: str) -> str:
    return WHITE if card == "white" else NIGHT


def _draw_footer(picture: Image.Image, box: Box, layout: Layout, card: str, name: str, day: date) -> None:
    left, top, right, bottom = box
    ink = NIGHT if card == "white" else CREAM
    draw = ImageDraw.Draw(picture)
    if layout.landscape:
        middle = (top + bottom) / 2
        plate_width = round((bottom - top) * 2.1)
        _draw_plate(draw, (right - plate_width / 2, middle), plate_width, day)
        font = _fit(name.upper(), (right - left) * 0.68, (bottom - top) * 0.50)
        draw.text((left, middle), name.upper(), font=font, fill=ink, anchor="lm")
    else:
        centre, height = (left + right) / 2, bottom - top
        font = _fit(name.upper(), right - left, height * 0.24)
        draw.text((centre, top + height * 0.29), name.upper(), font=font, fill=ink, anchor="mm")
        _draw_plate(draw, (centre, top + height * 0.63), round((right - left) * 0.56), day)


def _draw_plate(draw: ImageDraw.ImageDraw, centre: tuple[float, float], width: int, day: date) -> None:
    """The date, stamped on a number plate."""
    x, y = centre
    height = width * 0.36
    box = (x - width / 2, y - height / 2, x + width / 2, y + height / 2)
    draw.rounded_rectangle(box, radius=height * 0.18, fill=YELLOW)
    inset = height * 0.07
    draw.rounded_rectangle((box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset),
                           radius=height * 0.13, outline=NIGHT, width=max(round(height * 0.035), 1))
    text = f"{day:%b} {day.day} {day:%Y}".upper()
    draw.text((x, y), text, font=_fit(text, width * 0.80, height * 0.60), fill=NIGHT, anchor="mm")


def _draw_cut_marks(picture: Image.Image) -> None:
    """Short ticks at both ends show where to cut the two strips apart."""
    draw = ImageDraw.Draw(picture)
    middle, length = picture.width // 2, round(picture.height * 0.012)
    for top in (0, picture.height - length):
        draw.line((middle, top, middle, top + length), fill="#9A9A9A", width=2)


@lru_cache
def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONTS / BOLD, size)


def _fit(text: str, width: float, height: float) -> ImageFont.FreeTypeFont:
    """The largest font in which the text fits. `height` is that of its capitals."""
    trial = _font(200)
    left, _, right, _ = trial.getbbox(text)
    capitals = trial.getbbox("H", anchor="ls")
    scale = min(width / max(right - left, 1), height / (capitals[3] - capitals[1]))
    return _font(max(int(200 * scale), 8))
