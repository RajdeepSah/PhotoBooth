import asyncio
import contextlib

import pytest
from PIL import Image

from booth import config
from booth.printing import queue
from booth.printing.simulated import SimulatedPrinter
from booth.store import Store


@pytest.fixture
def make_config():
    return lambda **sections: config.parse(sections)


@pytest.fixture
def store(tmp_path):
    store = Store(tmp_path / "data" / "booth.db")
    yield store
    store.close()


@pytest.fixture
def picture(tmp_path):
    """Makes a small stand-in for a finished print."""
    def make(colour="red"):
        path = tmp_path / "finished.png"
        Image.new("RGB", (40, 60), colour).save(path)
        return path
    return make


@pytest.fixture
def quick_polls(monkeypatch):
    monkeypatch.setattr(queue, "BUSY_POLL", 0.005)
    monkeypatch.setattr(queue, "IDLE_POLL", 0.005)


@pytest.fixture
def simulated(tmp_path):
    return SimulatedPrinter(tmp_path / "prints", sheet_seconds=0.05)


@contextlib.asynccontextmanager
async def running(work):
    """Runs a background coroutine for the length of a with block."""
    task = asyncio.create_task(work)
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


async def until(condition, seconds=5.0):
    """Wait for something to become true, or fail."""
    deadline = asyncio.get_running_loop().time() + seconds
    while not condition():
        assert asyncio.get_running_loop().time() < deadline, "timed out waiting"
        await asyncio.sleep(0.005)
