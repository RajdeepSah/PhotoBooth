"""The self-check must never call something fine that isn't."""

from dataclasses import replace

import pytest

from booth import doctor
from booth.config import Config


@pytest.fixture
def lit():
    config = Config()
    return replace(config, light=replace(config.light, driver="gpio"))


def test_a_light_without_pins_to_switch_it(lit):
    [(mark, text)] = doctor._light(lit)
    assert mark == doctor.BAD
    assert "can't switch it" in text


def test_a_light_that_can_be_switched(lit, monkeypatch, tmp_path):
    working = tmp_path / "gpiozero" / "pins"
    working.mkdir(parents=True)
    (tmp_path / "gpiozero" / "__init__.py").touch()
    (working / "__init__.py").touch()
    (working / "lgpio.py").write_text("class LGPIOFactory:\n    def close(self): pass\n")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    [(mark, _)] = doctor._light(lit)
    assert mark == doctor.GOOD


def test_every_check_has_an_answer_on_any_computer(capsys):
    assert doctor.run(Config()) in (0, 1)
    findings = capsys.readouterr().out.splitlines()
    assert {line.split()[1] for line in findings} >= {"Printer:", "Camera:", "Light:", "Clock:", "Photos:"}
