# config/loader.py — loads and merges HTAF test configuration
import os
import yaml
from dataclasses import dataclass, field
from typing import Dict, Any, Optional

_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "test_config.yaml")


@dataclass
class CaptureConfig:
    rate_hz: float = 10e3
    duration_s: float = 1.5
    settle_time_s: float = 0.5


@dataclass
class ToleranceConfig:
    voltage_pct: float = 0.02
    current_pct: float = 0.05
    power_pct: float = 0.10
    strictness_tight: float = 0.75
    strictness_relaxed: float = 0.60


@dataclass
class TestConfig:
    """Merged configuration for test generation."""
    capture: CaptureConfig = field(default_factory=CaptureConfig)
    tolerances: ToleranceConfig = field(default_factory=ToleranceConfig)
    output_dir: str = "tests/"
    # Per-model custom params (vout_ref, vin_nominal, fsw, etc.)
    params: Dict[str, Any] = field(default_factory=dict)
    # Per-model signal name overrides (vout -> "Uout", iout -> "iL")
    signals: Dict[str, str] = field(default_factory=dict)


def _deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge override into base (override wins)."""
    result = dict(base)
    for k, v in override.items():
        if k in result and isinstance(result[k], dict) and isinstance(v, dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def _load_raw(path: str = _CONFIG_PATH) -> dict:
    """Load YAML config file. Returns empty dict on failure."""
    if not os.path.isfile(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data


def _dict_to_capture(d: dict) -> CaptureConfig:
    return CaptureConfig(
        rate_hz=float(d.get("rate_hz", 10e3)),
        duration_s=float(d.get("duration_s", 1.5)),
        settle_time_s=float(d.get("settle_time_s", 0.5)),
    )


def _dict_to_tolerances(d: dict) -> ToleranceConfig:
    return ToleranceConfig(
        voltage_pct=float(d.get("voltage_pct", 0.02)),
        current_pct=float(d.get("current_pct", 0.05)),
        power_pct=float(d.get("power_pct", 0.10)),
        strictness_tight=float(d.get("strictness_tight", 0.75)),
        strictness_relaxed=float(d.get("strictness_relaxed", 0.60)),
    )


def load_config(model_name: str = "", config_path: str = _CONFIG_PATH) -> TestConfig:
    """
    Load test configuration, merging defaults with model-specific overrides.

    Args:
        model_name: TSE model name (e.g. "buck_demo") for per-model overrides.
        config_path: path to test_config.yaml

    Returns:
        TestConfig with merged values.
    """
    raw = _load_raw(config_path)

    # Start from defaults
    defaults = raw.get("defaults", {})

    # Merge model-specific overrides if present
    models = raw.get("models", {}) or {}
    model_override = models.get(model_name, {}) or {}
    merged = _deep_merge(defaults, model_override)

    cap = _dict_to_capture(merged.get("capture", {}))
    tol = _dict_to_tolerances(merged.get("tolerances", {}))
    out_dir = merged.get("output", {}).get("directory", "tests/")
    params = merged.get("params", {}) or {}
    signals = merged.get("signals", {}) or {}

    return TestConfig(
        capture=cap,
        tolerances=tol,
        output_dir=out_dir,
        params=params,
        signals=signals,
    )
