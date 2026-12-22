"""The light, driven through gpiozero's own stand-in for a Raspberry Pi."""

import asyncio

import pytest
from conftest import until

from booth import light
from booth.light import Light

gpiozero = pytest.importorskip("gpiozero")


@pytest.fixture
def pin(monkeypatch):
    from gpiozero.pins.mock import MockFactory, MockPWMPin
    factory = MockFactory(pin_class=MockPWMPin)
    monkeypatch.setattr(gpiozero.Device, "pin_factory", factory)
    return factory.pin(18)


async def test_it_fades_up_to_a_steady_full_level_and_back_to_dark(pin, make_config):
    lamp = Light(make_config(light={"driver": "gpio"}))
    lamp.turn(True)
    await until(lambda: 0 < pin.state < 1)
    await until(lambda: pin.state == 1)
    lamp.turn(False)
    await until(lambda: pin.state == 0)
    lamp.close()


async def test_changing_its_mind_half_way_ends_dark(pin, make_config):
    lamp = Light(make_config(light={"driver": "gpio"}))
    lamp.turn(True)
    await until(lambda: pin.state > 0.2)
    lamp.turn(False)
    await until(lambda: pin.state == 0)
    await asyncio.sleep(0.1)
    assert pin.state == 0
    lamp.close()


async def test_it_goes_out_by_itself_if_the_screen_dies(pin, make_config, monkeypatch):
    monkeypatch.setattr(light, "OFF_AFTER", 0.6)
    lamp = Light(make_config(light={"driver": "gpio"}))
    lamp.turn(True)
    await until(lambda: pin.state == 1)
    await until(lambda: pin.state == 0)
    lamp.close()


async def test_a_light_that_fails_does_not_stop_the_booth(make_config, monkeypatch):
    def broken(*args, **options):
        raise gpiozero.exc.BadPinFactory("no pins here")
    monkeypatch.setattr(gpiozero, "PWMLED", broken)
    lamp = Light(make_config(light={"driver": "gpio"}))
    lamp.turn(True)
    lamp.close()


async def test_a_booth_without_a_light_does_not_mind(make_config):
    lamp = Light(make_config())
    lamp.turn(True)
    assert lamp.is_on
    lamp.close()
