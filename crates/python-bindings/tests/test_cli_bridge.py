"""Integration tests for the Python -> PyO3 -> Rust `audioreconstructor` CLI bridge."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import shutil
import subprocess
import sys
from pathlib import Path

import audioreconstructor
import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
GENERATE_MANIFEST = PACKAGE_ROOT / "tools" / "generate_manifest.py"
EXPECTED_RELEASE_ASSETS = (
    "libonnxruntime-linux-amd64.so",
    "onnxruntime-windows-amd64.dll",
    "libonnxruntime-macos-universal2.dylib",
    "model.onnx",
    "config.json",
)


def _cli_script() -> str:
    found = shutil.which("audioreconstructor")
    if found:
        return found
    candidate = Path(sys.executable).parent / "audioreconstructor"
    assert candidate.is_file(), (
        f"audioreconstructor script not found near {sys.executable}"
    )
    return str(candidate)


def test_package_metadata_reports_v2_and_zero_runtime_dependencies() -> None:
    meta = importlib.metadata.metadata("audioreconstructor")
    assert meta["Name"] == "audioreconstructor"
    assert meta["Version"] == "2.0.0"
    assert meta["Requires-Python"] == ">=3.10"
    assert meta.get_all("Requires-Dist") is None
    assert audioreconstructor.__version__ == "2.0.0"
    assert audioreconstructor.cli_version() == "2.0.0"


def test_run_cli_in_process_returns_clean_exit_codes() -> None:
    assert audioreconstructor.run_cli(["audioreconstructor", "--version"]) == 0
    assert audioreconstructor.run_cli(["audioreconstructor", "-V"]) == 0
    assert audioreconstructor.run_cli(["audioreconstructor", "--help"]) == 0
    assert audioreconstructor.run_cli(["audioreconstructor", "--invalid-flag"]) == 2
    assert audioreconstructor.run_cli(["audioreconstructor", "enhance"]) == 1


@pytest.mark.parametrize(
    "cmd",
    [
        [_cli_script(), "--version"],
        [sys.executable, "-m", "audioreconstructor", "--version"],
    ],
)
def test_console_script_and_module_entrypoint_print_version(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0
    assert "audioreconstructor 2.0.0" in proc.stdout


def test_help_lists_subcommands() -> None:
    proc = subprocess.run(
        [_cli_script(), "--help"], capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0
    for subcommand in ("setup", "doctor", "enhance", "version"):
        assert subcommand in proc.stdout


def test_positional_directory_suggests_folder_flag(tmp_path: Path) -> None:
    proc = subprocess.run(
        [_cli_script(), "enhance", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    combined = proc.stdout + proc.stderr
    assert "--folder" in combined
    assert "Traceback" not in combined
    assert "panicked" not in combined


def test_doctor_against_empty_cache_reports_unhealthy_cleanly(tmp_path: Path) -> None:
    proc = subprocess.run(
        [_cli_script(), "doctor", "--cache-dir", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    combined = proc.stdout + proc.stderr
    assert "audioreconstructor v2.0.0" in combined
    assert "unhealthy" in combined
    assert "Traceback" not in combined
    assert "panicked" not in combined


def test_generate_manifest_produces_schema_v1_for_v2_assets(tmp_path: Path) -> None:
    assets_dir = tmp_path / "assets"
    assets_dir.mkdir()
    payloads: dict[str, bytes] = {}
    for idx, name in enumerate(EXPECTED_RELEASE_ASSETS):
        content = f"asset-{idx}-{name}".encode()
        (assets_dir / name).write_bytes(content)
        payloads[name] = content

    out_path = tmp_path / "manifest.json"
    proc = subprocess.run(
        [
            sys.executable,
            str(GENERATE_MANIFEST),
            "--version",
            "2.0.0",
            "--assets-dir",
            str(assets_dir),
            "--output",
            str(out_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    manifest = json.loads(out_path.read_text(encoding="utf-8"))
    assert manifest["schemaVersion"] == 1
    assert manifest["version"] == "2.0.0"
    assert manifest["releaseTag"] == "audioreconstructor-v2.0.0"
    assert set(manifest["files"].keys()) == set(EXPECTED_RELEASE_ASSETS)
    for name, content in payloads.items():
        entry = manifest["files"][name]
        assert entry["bytes"] == len(content)
        assert entry["sha256"] == hashlib.sha256(content).hexdigest()
