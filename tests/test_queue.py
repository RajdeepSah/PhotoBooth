"""The print queue, against a printer that can be broken at will."""

import os

import pytest
from conftest import running, until

from booth import faults
from booth.printing.base import Health, Sheet
from booth.printing.queue import PrintQueue

pytestmark = pytest.mark.usefixtures("quick_polls")


@pytest.fixture
def make_queue(simulated, store, tmp_path, make_config):
    def make(at=simulated, moving=lambda: False, **sections):
        return PrintQueue(at, store, make_config(**sections), tmp_path / "queue", moving=moving)
    return make


def printed(simulated):
    return sorted(path.name for path in simulated.output.iterdir())


async def test_every_copy_is_printed_and_counted(make_queue, simulated, store, picture):
    queue = make_queue()
    async with running(queue.run()):
        job = queue.add(picture(), "strip", 3)
        assert queue.sheets_free == 15
        await until(lambda: store.job(job.id).state == "done")
    assert len(printed(simulated)) == 3
    assert (queue.paper, queue.ink) == (15, 51)
    assert store.prints_since(0) == 3


async def test_jobs_print_in_the_order_they_were_added(make_queue, store, picture):
    queue = make_queue()
    first, second = queue.add(picture(), "strip", 1), queue.add(picture(), "grid", 1)
    async with running(queue.run()):
        await until(lambda: store.job(first.id).state == "done")
        assert store.job(second.id).state == "waiting"
        await until(lambda: store.job(second.id).state == "done")


async def test_running_out_of_paper_waits_for_the_driver_then_finishes(make_queue, simulated, store, picture):
    queue = make_queue()
    simulated.fault = faults.NO_PAPER
    async with running(queue.run()):
        job = queue.add(picture(), "strip", 1)
        await until(lambda: queue.fault is faults.NO_PAPER)
        assert queue.paper == 0
        assert not printed(simulated)
        await queue.fixed()
        await until(lambda: store.job(job.id).state == "done")
    assert len(printed(simulated)) == 1
    assert queue.paper == 17


async def test_a_jam_spoils_one_sheet_and_the_print_starts_again(make_queue, simulated, store, picture):
    queue = make_queue()
    simulated.sheet_seconds = 0.5
    async with running(queue.run()):
        job = queue.add(picture(), "strip", 1)
        await until(lambda: queue.stage == "magenta")
        simulated.fault = faults.PAPER_JAM
        await until(lambda: queue.fault is faults.PAPER_JAM)
        assert (queue.paper, queue.ink) == (17, 53)
        await queue.fixed()
        await until(lambda: store.job(job.id).state == "done")
    assert len(printed(simulated)) == 1
    assert (queue.paper, queue.ink) == (16, 52)


async def test_a_switched_off_printer_carries_on_by_itself(make_queue, simulated, store, picture):
    queue = make_queue()
    simulated.fault = faults.OFFLINE
    async with running(queue.run()):
        job = queue.add(picture(), "strip", 1)
        await until(lambda: queue.fault is faults.OFFLINE)
        simulated.fault = None
        await until(lambda: store.job(job.id).state == "done")
    assert queue.paper == 17


async def test_a_restart_mid_print_neither_loses_nor_repeats_a_sheet(make_queue, simulated, store, picture):
    simulated.sheet_seconds = 0.3
    before = make_queue()
    async with running(before.run()):
        job = before.add(picture(), "strip", 2)
        await until(lambda: store.job(job.id).printed == 1 and before.stage)
    after = make_queue()  # the booth program starts again; the printer never stopped
    async with running(after.run()):
        await until(lambda: store.job(job.id).state == "done")
    assert len(printed(simulated)) == 2


async def test_a_picture_lost_in_a_power_cut_does_not_block_the_queue(make_queue, store, picture):
    queue = make_queue()
    lost, kept = queue.add(picture(), "strip", 1), queue.add(picture(), "strip", 1)
    os.remove(queue.picture(lost))
    async with running(queue.run()):
        await until(lambda: store.job(kept.id).state == "done")
    assert store.job(lost.id).state == "lost"


async def test_cancelling_the_current_job_lets_the_next_one_print(make_queue, simulated, store, picture):
    queue = make_queue()
    simulated.sheet_seconds = 0.2
    async with running(queue.run()):
        unwanted, wanted = queue.add(picture(), "strip", 4), queue.add(picture(), "strip", 1)
        await until(lambda: queue.stage == "yellow")
        await queue.cancel(store.job(unwanted.id))
        await until(lambda: store.job(wanted.id).state == "done")
    assert store.job(unwanted.id).printed == 0
    assert [name.split("-")[0] for name in printed(simulated)] == [wanted.id]
    assert queue.paper == 16  # the spoiled sheet and the good one


async def test_a_finished_picture_can_be_printed_again_until_it_is_erased(make_queue, simulated, store, picture):
    queue = make_queue()
    async with running(queue.run()):
        job = queue.add(picture(), "strip", 1)
        await until(lambda: store.job(job.id).state == "done")
        assert queue.reprint(store.job(job.id))
        await until(lambda: len(printed(simulated)) == 2)
    impatient = make_queue(session={"keep_minutes": 0})
    async with running(impatient.run()):
        await until(lambda: not impatient.picture(job).exists())
    assert not impatient.reprint(store.job(job.id))


async def test_reprinting_an_old_job_does_not_disturb_the_one_at_the_printer(make_queue, simulated, store, picture):
    queue = make_queue()
    async with running(queue.run()):
        old = queue.add(picture(), "strip", 1)
        await until(lambda: store.job(old.id).state == "done")
        simulated.sheet_seconds = 0.2
        current = queue.add(picture(), "strip", 1)
        await until(lambda: queue.stage == "magenta")
        queue.reprint(store.job(old.id))
        await until(lambda: not store.waiting_jobs())
    assert store.job(old.id).printed == 2
    assert store.job(current.id).printed == 1
    assert len(printed(simulated)) == 3


async def test_printing_waits_until_the_car_stops(make_queue, simulated, store, picture):
    speed = {"moving": True}
    queue = make_queue(moving=lambda: speed["moving"], printer={"hold_while_moving": True},
                       motion={"driver": "gps"})
    async with running(queue.run()):
        job = queue.add(picture(), "strip", 1)
        await until(lambda: queue.held_until_stop)
        assert not printed(simulated)
        speed["moving"] = False
        await until(lambda: store.job(job.id).state == "done")


class Refuses:
    """A printer that drops the first few sheets it is given."""

    def __init__(self, times, reason=None):
        self.times, self.reason, self.sent = times, reason, []

    async def health(self):
        return Health()

    async def find(self, name):
        return self.sent.index(name) if name in self.sent else None

    async def send(self, name, picture):
        self.sent.append(name)
        return len(self.sent) - 1

    async def check(self, number):
        return Sheet.REFUSED if number < self.times else Sheet.PRINTED

    async def why_refused(self):
        return self.reason


async def test_a_dropped_sheet_is_sent_again(make_queue, store, picture):
    printer = Refuses(times=2)
    queue = make_queue(at=printer)
    async with running(queue.run()):
        job = queue.add(picture(), "strip", 1)
        await until(lambda: store.job(job.id).state == "done")
    assert len(set(printer.sent)) == 3
    assert queue.paper == 17


async def test_a_printer_that_keeps_refusing_stops_the_booth_until_the_driver_looks(make_queue, store, picture):
    printer = Refuses(times=3)
    queue = make_queue(at=printer)
    async with running(queue.run()):
        job = queue.add(picture(), "strip", 1)
        await until(lambda: queue.fault is faults.UNKNOWN)
        assert len(printer.sent) == 3
        await queue.fixed()
        await until(lambda: store.job(job.id).state == "done")


async def test_the_wrong_ink_is_not_retried_until_someone_changes_it(make_queue, store, picture):
    printer = Refuses(times=1, reason=faults.MISMATCH)
    queue = make_queue(at=printer)
    async with running(queue.run()):
        job = queue.add(picture(), "strip", 1)
        await until(lambda: queue.fault is faults.MISMATCH)
        assert len(printer.sent) == 1
        await queue.fixed()
        await until(lambda: store.job(job.id).state == "done")


async def test_the_wait_is_estimated_from_how_long_prints_really_take(make_queue, simulated, store, picture):
    queue = make_queue()
    assert queue.sheet_seconds == 60
    async with running(queue.run()):
        job = queue.add(picture(), "strip", 4)
        assert queue.seconds_left() == {job.id: 240}
        await until(lambda: store.job(job.id).state == "done")
    assert queue.sheet_seconds < 20

