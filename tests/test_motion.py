import os
import pty

import pytest
from conftest import running, until

from booth import motion
from booth.motion import Motion, speed_kmh


def sentence(knots, fix="A"):
    body = f"GNRMC,123519.00,{fix},4807.038,N,01131.000,E,{knots},084.4,221226,,,A"
    check = 0
    for character in body:
        check ^= ord(character)
    return f"${body}*{check:02X}"


def test_speed_is_read_from_the_standard_sentence():
    assert speed_kmh("$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6A") == pytest.approx(41.5, abs=0.1)


@pytest.mark.parametrize("line", [
    "", "$GPGGA,123519,4807.038,N", sentence("10.0", fix="V"), sentence("10.0")[:-1] + "0", "$GPRMC,1,A", "$GPRMC,1,A,,,,,fast"])
def test_anything_doubtful_is_not_a_speed(line):
    assert speed_kmh(line) is None


def test_crawling_does_not_flicker_between_moving_and_stopped(make_config):
    car = Motion(make_config(motion={"driver": "gps"}))
    seen = []
    for kmh in (0, 5, 9, 5, 2, 5, 9):
        car.hear(sentence(f"{kmh / motion.KNOT:.2f}"))
        seen.append(car.moving)
    assert seen == [False, False, True, True, False, False, True]


def test_losing_the_satellites_counts_as_stopped(make_config, monkeypatch):
    car = Motion(make_config(motion={"driver": "gps"}))
    car.hear(sentence("30.0"))
    assert car.moving
    monkeypatch.setattr(motion, "STALE", 0)
    assert not car.moving


async def test_a_receiver_can_be_unplugged_and_put_back(make_config, tmp_path, monkeypatch):
    monkeypatch.setattr(motion, "RETRY", 0.01)
    port = tmp_path / "ttyACM0"
    car = Motion(make_config(motion={"driver": "gps", "device": str(port)}))
    async with running(car.run()):
        for _ in range(2):
            receiver, device = pty.openpty()
            port.unlink(missing_ok=True)
            port.symlink_to(os.ttyname(device))
            os.write(receiver, (sentence("30.0") + "\r\n").encode())
            await until(lambda: car.moving)
            car._moving = False
            os.close(receiver)
            os.close(device)
