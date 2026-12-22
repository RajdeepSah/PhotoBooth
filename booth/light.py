"""The fill light beside the camera: a strip of LEDs switched by one GPIO pin.

It fades in, so as not to startle anyone at night, and then stays at full. Any
steady level in between would be done by flickering, which cameras record as
dark bands. It also turns itself off, in case whatever turned it on has died.
"""

from __future__ import annotations

import asyncio
import logging

from .config import Config

log = logging.getLogger(__name__)

FADE_SECONDS, FADE_STEPS = 0.4, 20
OFF_AFTER = 90.0


class Light:
    def __init__(self, config: Config) -> None:
        self._led = None
        self._level = 0.0
        self._target = 0.0
        self._fade: asyncio.Task | None = None
        self._timer: asyncio.TimerHandle | None = None
        if config.light.driver == "gpio":
            try:
                from gpiozero import PWMLED  # only installed on the booth computer
                self._led = PWMLED(config.light.pin, frequency=1000)
            except Exception as error:  # gpiozero has many, and a lamp must not stop the booth
                log.error("the light does not work: %s", error)

    @property
    def is_on(self) -> bool:
        return self._target > 0

    def turn(self, on: bool) -> None:
        """Turn the light on or off. Repeat "on" at least every minute to keep it on."""
        if self._timer:
            self._timer.cancel()
            self._timer = None
        if on:
            self._timer = asyncio.get_running_loop().call_later(OFF_AFTER, self.turn, False)
        if self._target != float(on):
            self._target = float(on)
            if self._fade is None or self._fade.done():
                self._fade = asyncio.create_task(self._run_fade())

    async def _run_fade(self) -> None:
        while self._level != self._target:
            step = 1 / FADE_STEPS
            change = min(max(self._target - self._level, -step), step)
            self._level = round(self._level + change, 4)
            if self._led:
                self._led.value = self._level
            await asyncio.sleep(FADE_SECONDS / FADE_STEPS)

    def close(self) -> None:
        for pending in (self._timer, self._fade):
            if pending:
                pending.cancel()
        if self._led:
            self._led.close()
