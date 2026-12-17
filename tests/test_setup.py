import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from losshunter.config import settings
from losshunter.db import SessionLocal
from losshunter.detect import sync_machines
from losshunter.factory import FactoryNotConfigured, factory_configured, load_factory, starter_factory

pytestmark = pytest.mark.db


SRC = str(Path(__file__).resolve().parents[1] / "src")


@pytest.fixture()
def no_factory(monkeypatch, tmp_path):
    # Points the app at an empty config folder, as on a fresh download, then puts the demo machines back
    original = settings.factory_config_path
    monkeypatch.setattr(settings, "factory_config_path", tmp_path / "factory.yaml")
    yield tmp_path / "factory.yaml"
    with SessionLocal() as db:
        sync_machines(db, load_factory(original))


def cli(*args: str, **env: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "losshunter.cli", *args], capture_output=True, text=True,
                          env={**os.environ, "PYTHONPATH": SRC, **env})


def test_missing_settings_mean_not_configured(no_factory):
    assert not factory_configured()
    with pytest.raises(FactoryNotConfigured):
        load_factory()


def test_api_asks_for_setup_until_the_wizard_saves(client, make_user, no_factory):
    _, admin = make_user("admin")
    _, manager = make_user("manager")
    assert client.get("/api/setup/status", headers=manager).json() == {"configured": False}
    blocked = client.get("/api/dashboard/summary", headers=manager)
    assert blocked.status_code == 409 and blocked.json()["setup_required"] is True
    assert client.get("/api/setup/template", headers=manager).status_code == 403

    draft = client.get("/api/setup/template", headers=admin).json()
    assert draft["lines"] == [] and draft["company"]["name"] == "" and draft["alarm_codes"] == {}
    assert client.put("/api/admin/factory", json=draft, headers=admin).status_code == 422

    draft["company"]["name"] = "Bukit Jaya Foods Sdn Bhd"
    draft["alarm_codes"] = {"F-01": "Filler nozzle blocked"}
    draft["lines"] = [{"code": "P1", "name": "Packing line", "machines": [
        {"code": "FIL-1", "name": "Bottle filler", "ideal_cycle_seconds": 1.5, "profit_per_part_rm": 0.4,
         "material_cost_per_part_rm": 0.6, "running_kw": 11, "idle_kw": 4, "standby_kw": 0.5,
         "standard_changeover_minutes": 20}]}]
    saved = client.put("/api/admin/factory", json=draft, headers=admin)
    assert saved.status_code == 200, saved.text
    assert client.get("/api/setup/status", headers=manager).json() == {"configured": True}
    assert load_factory().machine("FIL-1").name == "Bottle filler"
    audit = client.get("/api/admin/audit?action=factory.setup", headers=admin).json()
    assert audit["items"]


def test_starter_keeps_general_defaults_from_the_demo():
    draft = starter_factory()
    demo = yaml.safe_load(settings.demo_factory_config_path.read_text(encoding="utf-8"))
    assert draft["shifts"] == demo["shifts"] and draft["tariff"] == demo["tariff"]
    assert "unknown" in [c["code"] for c in draft["causes"]]


def test_clear_data_needs_confirmation():
    result = cli("clear-data")
    assert result.returncode == 1 and "--yes" in result.stdout


def test_simulate_refuses_to_replace_a_real_factory(tmp_path):
    path = tmp_path / "factory.yaml"
    shutil.copy(settings.demo_factory_config_path, path)
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw["company"]["name"] = "Bukit Jaya Foods Sdn Bhd"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    result = cli("simulate", FACTORY_CONFIG_PATH=str(path))
    assert result.returncode == 1 and "--replace-config" in result.stdout
    assert "Bukit Jaya" in path.read_text(encoding="utf-8")
