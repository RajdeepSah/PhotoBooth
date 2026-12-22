"""Paper sizes, in the pixels each printer actually wants.

A borderless dye-sub print is slightly larger than the paper, so its edges fall
off. `trim` is how much is lost on each side; nothing important may go there.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Media:
    width: int
    height: int
    trim_x: int
    trim_y: int
    paper_mm: tuple[float, float]
    dpi: int = 300

    @property
    def size(self) -> tuple[int, int]:
        return self.width, self.height

    @property
    def visible(self) -> tuple[int, int]:
        """The part of the raster that ends up on the paper."""
        return self.width - 2 * self.trim_x, self.height - 2 * self.trim_y


MEDIA = {
    # 1248 x 1872 is the CP1500's native postcard raster: 105.7 x 158.5 mm,
    # printed onto 100 x 148 mm of paper.
    "selphy-postcard": Media(1248, 1872, trim_x=34, trim_y=62, paper_mm=(100, 148)),
    "4x6": Media(1200, 1800, trim_x=0, trim_y=0, paper_mm=(101.6, 152.4)),
}
