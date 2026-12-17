from datetime import date, datetime

import pytest
import yaml
from pydantic import ValidationError

from losshunter.config import settings
from losshunter.factory import FactoryConfig, load_factory, save_factory


def raw_config() -> dict:
    return yaml.safe_load(settings.factory_config_path.read_text(encoding="utf-8"))


def test_shipped_factory_yaml_is_valid():
    factory = load_factory()
    assert len(factory.lines) == 3
    assert len(factory.machines()) == 9
    assert factory.line_of("M2-03") == "L2"
    assert "sensor_fault" in factory.causes_for("downtime")
    assert "machine_left_on" in factory.causes_for("idle_energy")
    assert "machine_left_on" not in factory.causes_for("downtime")


def test_shift_crossing_midnight():
    factory = load_factory()
    night = next(s for s in factory.shifts if s.code == "C")
    assert night.length_minutes == 480
    start, end = night.window(date(2026, 11, 3))
    assert end == datetime(2026, 11, 4, 7, 0)


def test_tariff_peak_and_off_peak():
    tariff = load_factory().tariff
    assert tariff.rate_at(datetime(2026, 11, 3, 10, 0)) == tariff.peak_rate_rm_per_kwh
    assert tariff.rate_at(datetime(2026, 11, 3, 23, 0)) == tariff.off_peak_rate_rm_per_kwh
    assert tariff.rate_at(datetime(2026, 11, 8, 10, 0)) == tariff.off_peak_rate_rm_per_kwh


def test_duplicate_machine_codes_rejected():
    raw = raw_config()
    raw["lines"][1]["machines"][0]["code"] = "M1-01"
    with pytest.raises(ValidationError, match="Duplicate machine"):
        FactoryConfig.model_validate(raw)


def test_negative_cycle_time_rejected():
    raw = raw_config()
    raw["lines"][0]["machines"][0]["ideal_cycle_seconds"] = -5
    with pytest.raises(ValidationError):
        FactoryConfig.model_validate(raw)


def test_bad_shift_time_rejected():
    raw = raw_config()
    raw["shifts"][0]["start"] = "25:00"
    with pytest.raises(ValidationError):
        FactoryConfig.model_validate(raw)


def test_machine_code_with_sql_characters_rejected():
    raw = raw_config()
    raw["lines"][0]["machines"][0]["code"] = "M1'; DROP TABLE losses;--"
    with pytest.raises(ValidationError):
        FactoryConfig.model_validate(raw)


def test_save_keeps_history(tmp_path):
    path = tmp_path / "factory.yaml"
    path.write_text(settings.factory_config_path.read_text(encoding="utf-8"), encoding="utf-8")
    config = load_factory(path)
    config.alerts.long_stop_minutes = 90
    save_factory(config, path)
    assert load_factory(path).alerts.long_stop_minutes == 90
    assert len(list((tmp_path / "history").glob("factory-*.yaml"))) == 1
