"""The whole print path, for real: our queue, CUPS, Gutenprint's CP1500 driver
and its USB back end. Only the printer itself is a stand-in, answering the
driver's USB messages the way Gutenprint's protocol notes say a CP1500 does.
"""

import shutil

import pytest
from conftest import running, until
from fake_cp1500 import rig as rig_module
from fake_cp1500.printer import FEED, MAGENTA, MISMATCH, PAPER_JAM
from fake_cp1500.rig import Rig
from PIL import Image, ImageChops, ImageDraw, ImageStat

from booth import faults
from booth.media import MEDIA
from booth.printing.base import STAGES
from booth.printing.cups import CupsPrinter
from booth.printing.queue import PrintQueue

pytestmark = [
    pytest.mark.skipif(rig_module.missing() is not None, reason=str(rig_module.missing())),
    pytest.mark.usefixtures("quick_polls"),
]

USB_ID = "04a9:3302"

# The driver asks the printer what it is doing once a second, so tests that
# need every pass to be seen must make each one last longer than that.
VISIBLE_PASS = 1.2


@pytest.fixture
def rig():
    rig = Rig("JobRetryInterval 1", stage_seconds=0.3)
    rig.printer.plug_in()
    rig.start()
    rig.add_queue()
    yield rig
    rig.close()


@pytest.fixture
def usb(tmp_path):
    """A stand-in for /sys/bus/usb/devices."""
    device = tmp_path / "usb" / "1-1"

    def plug(is_in):
        shutil.rmtree(device, ignore_errors=True)
        if is_in:
            device.mkdir(parents=True)
            (device / "idVendor").write_text(USB_ID[:4] + "\n")
            (device / "idProduct").write_text(USB_ID[5:] + "\n")
    plug(True)
    plug.devices = str(device.parent)
    return plug


@pytest.fixture
async def make_queue(rig, usb, store, tmp_path, make_config):
    printers = []

    def make():
        printers.append(CupsPrinter("booth", usb_id=USB_ID, socket=rig.socket, usb_devices=usb.devices))
        return PrintQueue(printers[-1], store, make_config(), tmp_path / "queue")
    yield make
    for printer in printers:
        await printer.close()


@pytest.fixture
def card(tmp_path):
    """A test card at the printer's native size. Corners show rotation and mirroring."""
    width, height = MEDIA["selphy-postcard"].size
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 299, 299), fill=(255, 0, 0))
    draw.rectangle((width - 300, 0, width, 299), fill=(0, 255, 0))
    draw.rectangle((0, height - 300, 299, height), fill=(0, 0, 255))
    draw.rectangle((400, 900, 800, 1100), fill=(224, 172, 140))
    path = tmp_path / "card.png"
    image.save(path, dpi=(300, 300))
    return path


async def test_a_printer_that_was_never_connected(rig, usb):
    printer = CupsPrinter("another", usb_id=USB_ID, socket=rig.socket, usb_devices=usb.devices)
    assert (await printer.health()).fault is faults.NO_SERVICE  # it is on, and about to be set up
    usb(False)
    assert (await printer.health()).fault is faults.OFFLINE
    await printer.close()


async def test_the_print_matches_the_picture(rig, make_queue, store, card):
    rig.printer.stage_seconds = VISIBLE_PASS
    expected = Image.open(card).copy()
    queue, stages = make_queue(), []
    async with running(queue.run()):
        job = queue.add(card, "strip", 1)

        def finished():
            if queue.stage and queue.stage not in stages:
                stages.append(queue.stage)
            return store.job(job.id).state == "done"
        await until(finished, 20)
    [sheet] = rig.printer.sheets
    assert sheet.size == expected.size
    assert max(ImageStat.Stat(ImageChops.difference(sheet, expected)).mean) < 1
    assert stages == list(STAGES)
    assert (queue.paper, queue.ink) == (rig.printer.paper, rig.printer.ink) == (17, 53)


async def test_no_picture_stays_on_disk_after_printing(rig, make_queue, store, card):
    queue = make_queue()
    async with running(queue.run()):
        job = queue.add(card, "strip", 1)
        await until(rig.spooled, 10)
        await until(lambda: store.job(job.id).state == "done", 20)
        await until(lambda: not rig.spooled(), 10)


@pytest.mark.parametrize("supply, fault", [("paper", faults.NO_PAPER), ("ink", faults.NO_INK)])
async def test_running_out(rig, make_queue, store, card, supply, fault):
    rig.printer.load(**{supply: 1})
    queue = make_queue()
    async with running(queue.run()):
        job = queue.add(card, "strip", 2)
        await until(lambda: queue.fault is fault, 20)
        assert getattr(queue, supply) == 0
        rig.printer.load(**{supply: 18})
        await queue.refilled(supply, 18)
        await until(lambda: store.job(job.id).state == "done", 20)
    assert len(rig.printer.sheets) == 2
    assert getattr(queue, supply) == 17
    assert (queue.paper, queue.ink) == (rig.printer.paper, rig.printer.ink)


async def test_a_paper_jam(rig, make_queue, store, card):
    rig.printer.stage_seconds = VISIBLE_PASS
    rig.printer.fail(PAPER_JAM, during=MAGENTA)
    queue = make_queue()
    async with running(queue.run()):
        job = queue.add(card, "strip", 1)
        await until(lambda: queue.fault is faults.PAPER_JAM, 20)
        rig.printer.fix()
        await queue.fixed()
        await until(lambda: store.job(job.id).state == "done", 20)
    assert len(rig.printer.sheets) == 1
    assert (queue.paper, queue.ink) == (rig.printer.paper, rig.printer.ink) == (16, 52)


async def test_the_wrong_ink_for_the_paper(rig, make_queue, store, card):
    rig.printer.fail(MISMATCH, during=FEED)
    queue = make_queue()
    async with running(queue.run()):
        job = queue.add(card, "strip", 1)
        await until(lambda: queue.fault is faults.MISMATCH and queue._sheet is None, 20)
        assert rig.printer.jobs_received == 1
        rig.printer.fix()
        await queue.fixed()
        await until(lambda: store.job(job.id).state == "done", 20)
    assert len(rig.printer.sheets) == 1


async def test_switching_the_printer_off_and_on_mid_print(rig, usb, make_queue, store, card):
    rig.printer.stage_seconds = VISIBLE_PASS
    queue = make_queue()
    async with running(queue.run()):
        job = queue.add(card, "strip", 1)
        await until(lambda: queue.stage == "magenta", 20)
        rig.printer.unplug()
        usb(False)
        await until(lambda: queue.fault is faults.OFFLINE)
        rig.printer.plug_in()
        usb(True)
        await until(lambda: store.job(job.id).state == "done", 30)
    assert len(rig.printer.sheets) == 1


async def test_restarting_the_booth_mid_print(rig, make_queue, store, card):
    rig.printer.stage_seconds = VISIBLE_PASS
    before = make_queue()
    async with running(before.run()):
        job = before.add(card, "strip", 2)
        await until(lambda: before.stage == "cyan", 20)
    after = make_queue()
    async with running(after.run()):
        await until(lambda: store.job(job.id).state == "done", 30)
    assert len(rig.printer.sheets) == 2


async def test_cups_going_away_and_coming_back(rig, make_queue, store, card):
    queue = make_queue()
    async with running(queue.run()):
        rig.stop()
        job = queue.add(card, "strip", 1)
        await until(lambda: queue.fault is faults.NO_SERVICE)
        rig.start()
        await until(lambda: store.job(job.id).state == "done", 30)
    assert len(rig.printer.sheets) == 1


async def test_canceling_at_the_printer(rig, make_queue, store, card):
    rig.printer.stage_seconds = VISIBLE_PASS
    queue = make_queue()
    async with running(queue.run()):
        job = queue.add(card, "strip", 3)
        await until(lambda: queue.stage == "yellow", 20)
        await queue.cancel(store.job(job.id))
        await until(lambda: not rig.spooled(), 10)
    assert store.job(job.id).state == "canceled"
