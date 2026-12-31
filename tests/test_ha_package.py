"""Check that the distributable component includes the shared forecast engine."""

import importlib.util
import json
from pathlib import Path
from zipfile import ZipFile

from pvprog import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_installation_zip_is_self_contained(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "ha_bundle", ROOT / "scripts/build-ha-integration.py"
    )
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    output = tmp_path / "pvprog.zip"
    builder.build(check=True, output=output)
    with ZipFile(output) as archive:
        names = archive.namelist()
        assert all(name.startswith("custom_components/pvprog/") for name in names)
        assert not any("__pycache__" in name for name in names)
        for module in builder.ENGINE_FILES:
            assert (
                archive.read(f"custom_components/pvprog/_engine/{module}")
                == (ROOT / "src/pvprog" / module).read_bytes()
            )
        manifest = json.loads(archive.read("custom_components/pvprog/manifest.json"))
        assert manifest["version"] == __version__
        assert manifest["domain"] == "pvprog" and manifest["config_flow"]
        for module in (
            "config_flow.py",
            "coordinator.py",
            "sensor.py",
            "button.py",
            "energy.py",
            "actuals.py",
        ):
            assert f"custom_components/pvprog/{module}" in names
        english = json.loads(archive.read("custom_components/pvprog/translations/en.json"))
        german = json.loads(archive.read("custom_components/pvprog/translations/de.json"))
        assert set(english["config"]["step"]) == set(german["config"]["step"])
        assert set(english["entity"]["sensor"]) == set(german["entity"]["sensor"])


def test_marketplace_zip_has_flat_integration_layout_and_licenses(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "ha_bundle", ROOT / "scripts/build-ha-integration.py"
    )
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    output = tmp_path / "pvprog.zip"
    builder.build(check=True, output=output, layout="marketplace")
    with ZipFile(output) as archive:
        assert "manifest.json" in archive.namelist()
        assert "config_flow.py" in archive.namelist()
        assert "_engine/diagnostics.py" in archive.namelist()
        assert "LICENSE" in archive.namelist() and "THIRD_PARTY_NOTICES.md" in archive.namelist()
        assert all(not name.startswith("custom_components/") for name in archive.namelist())
        assert archive.read("LICENSE") == (ROOT / "LICENSE").read_bytes()
        assert archive.testzip() is None
    config = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    assert config["zip_release"] and config["filename"] == output.name
