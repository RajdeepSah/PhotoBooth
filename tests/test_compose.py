from datetime import date

import pytest
from PIL import Image, ImageChops, ImageStat

from booth.compose import CARDS, LAYOUTS, LOOKS, compose, for_printer, plan, test_sheet as make_test_sheet
from booth.config import Printer
from booth.media import MEDIA

DAY = date(2026, 12, 5)


def photos(count, colour=(200, 60, 40)):
    return [Image.new("RGB", (1920, 1080), colour) for _ in range(count)]


def draw(layout, media="selphy-postcard", look="colour", card="white", name="Backseat Booth", shots=None):
    layout = LAYOUTS[layout]
    return compose(layout, MEDIA[media], shots or photos(layout.shots), look=look, card=card, name=name, day=DAY)


@pytest.mark.parametrize("media", MEDIA)
@pytest.mark.parametrize("layout", LAYOUTS)
def test_photos_stay_apart_and_on_the_card(layout, media):
    where = plan(LAYOUTS[layout], MEDIA[media])
    width = where.size[0] if LAYOUTS[layout].landscape else where.size[0] // 2
    assert len(where.frames) == LAYOUTS[layout].shots
    boxes = [*where.frames, where.footer]
    for index, (left, top, right, bottom) in enumerate(boxes):
        assert 0 < left < right < width and 0 < top < bottom <= where.size[1]
        for other in boxes[index + 1:]:
            assert right <= other[0] or left >= other[2] or bottom <= other[1] or top >= other[3]


@pytest.mark.parametrize("media", MEDIA)
@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("card", CARDS)
def test_the_printer_gets_its_exact_size_with_edges_to_spare(layout, media, card):
    picture = draw(layout, media, card=card)
    sheet = for_printer(picture, MEDIA[media], Printer(), card=card)
    trim_x, trim_y = MEDIA[media].trim_x, MEDIA[media].trim_y
    assert sheet.size == MEDIA[media].size
    upright = picture if picture.height > picture.width else picture.transpose(Image.Transpose.ROTATE_90)
    visible = sheet.crop((trim_x, trim_y, sheet.width - trim_x, sheet.height - trim_y))
    assert ImageChops.difference(visible, upright).getbbox() is None
    assert sheet.getpixel((0, 0)) == upright.getpixel((0, 0))


def test_the_two_strips_match():
    strips = draw("strip", shots=[*photos(1, (250, 0, 0)), *photos(1, (0, 250, 0)), *photos(1, (0, 0, 250))])
    half = strips.width // 2
    marks = strips.height // 50  # leave out the cut marks between them
    left = strips.crop((0, marks, half - 2, strips.height - marks))
    right = strips.crop((half, marks, strips.width - 2, strips.height - marks))
    assert ImageChops.difference(left, right).getbbox() is None


def test_shots_go_in_the_order_they_were_taken():
    colours = [(250, 0, 0), (0, 250, 0), (0, 0, 250), (250, 250, 0)]
    grid = draw("grid", shots=[photos(1, colour)[0] for colour in colours])
    for colour, (left, top, right, bottom) in zip(colours, plan(LAYOUTS["grid"], MEDIA["selphy-postcard"]).frames, strict=True):
        middle = grid.getpixel(((left + right) // 2, (top + bottom) // 2))
        assert [value > 200 for value in middle] == [value > 200 for value in colour]


def test_a_long_name_shrinks_to_fit():
    long = "The Extraordinarily Long Named Rolling Photograph Company of Greater Springfield"
    for layout in LAYOUTS:
        card, blank = draw(layout, name=long), draw(layout, name="")
        written = ImageChops.difference(card, blank).getbbox()
        assert written[0] >= 30 and written[2] <= card.width - 30


@pytest.mark.parametrize("look", LOOKS)
def test_looks_keep_highlights_and_shadows(look):
    layout = LAYOUTS["postcard"]
    left, top, right, bottom = plan(layout, MEDIA["selphy-postcard"]).frames[0]
    ramp = Image.linear_gradient("L").resize((1920, 1080)).convert("RGB")
    photo = draw("postcard", look=look, shots=[ramp]).crop((left, top, right, bottom))
    darkest, lightest = photo.convert("L").getextrema()
    assert darkest < 30 and lightest > 225
    if look == "mono":
        red, green, blue = photo.split()
        assert ImageChops.difference(red, blue).getbbox() is None


def test_brighter_lifts_dark_faces_without_washing_out_the_window():
    backlit = Image.new("RGB", (1920, 1080), (255, 255, 255))
    backlit.paste((38, 28, 22), (600, 200, 1320, 1080))
    middle, window = (874, 500), (100, 500)
    before, after = (compose(LAYOUTS["postcard"], MEDIA["selphy-postcard"], [backlit], name="", day=DAY, brighter=brighter)
                     for brighter in (False, True))
    assert after.getpixel(middle)[0] > 1.7 * before.getpixel(middle)[0]
    assert after.getpixel(window) == before.getpixel(window) == (255, 255, 255)


def test_colour_trim_and_centring_change_only_the_paper():
    media, picture = MEDIA["selphy-postcard"], draw("postcard")
    plain = for_printer(picture, media, Printer())
    cooler = for_printer(picture, media, Printer(red=0.9, blue=1.1))
    assert cooler.getpixel((600, 900))[0] < plain.getpixel((600, 900))[0]
    moved = for_printer(picture, media, Printer(shift_right=12, shift_down=-6))
    assert moved.getpixel((612, 894)) == plain.getpixel((600, 900))


@pytest.mark.parametrize("media", MEDIA)
def test_the_test_sheet_fits(media):
    sheet = make_test_sheet(MEDIA[media], Printer(), photos(1)[0], ["one", "two", "three"])
    assert sheet.size == MEDIA[media].size
