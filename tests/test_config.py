import pytest

from booth.config import Config, ConfigError, load, parse


def test_no_file_means_every_default(tmp_path):
    assert load(None) == Config()


def test_settings_are_read(tmp_path):
    path = tmp_path / "booth.toml"
    path.write_text('[business]\nname = "Night Cab"\n[printer]\nmode = "cups"\nred = 1\n')
    config = load(path)
    assert config.business.name == "Night Cab"
    assert config.printer.mode == "cups"
    assert config.printer.red == 1.0
    assert config.session == Config().session


@pytest.mark.parametrize("raw, complaint", [
    ({"printr": {}}, "Unknown section: printr. Did you mean printer?"),
    ({"printer": {"mod": "cups"}}, "Unknown setting: printer.mod. Did you mean printer.mode?"),
    ({"printer": {"mode": "laser"}}, "printer.mode must be one of: simulated, cups"),
    ({"printer": {"media": "a4"}}, "printer.media must be one of"),
    ({"printer": {"red": "lots"}}, "printer.red must be a number"),
    ({"session": {"countdown": True}}, "session.countdown must be a whole number"),
    ({"session": {"countdown": 99}}, "session.countdown must be between 1 and 10"),
    ({"driver": {"pin": "12a4"}}, "driver.pin must be 4 to 8 digits"),
    ({"driver": {"shutdown_command": "poweroff"}}, "driver.shutdown_command must be a list"),
    ({"printer": {"hold_while_moving": True}}, "set motion.driver to \"gps\""),
    ({"printer": 3}, r"\[printer\] must be a section"),
])
def test_mistakes_are_explained(raw, complaint):
    with pytest.raises(ConfigError, match=complaint):
        parse(raw)


def test_a_broken_file_names_the_line(tmp_path):
    path = tmp_path / "booth.toml"
    path.write_text("[business\n")
    with pytest.raises(ConfigError, match="line 1"):
        load(path)
