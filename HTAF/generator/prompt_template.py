# generator/prompt_template.py — template rendering helpers
# All generated code must be pure ASCII (no Unicode/Korean in identifiers or API strings)

from hil.analyzer import ParsedTSE
from typing import List


def _sig_list(signals: List[str]) -> str:
    """Format a list of signal names as a Python list literal."""
    return "[" + ", ".join(f'"{s}"' for s in signals) + "]"


def _source_repr(sources: dict) -> str:
    lines = []
    for name, val in sources.items():
        safe = name.replace(" ", "_").upper()
        lines.append(f'SOURCE_{safe:<24} = "{name}"')
    return "\n".join(lines)


def _scada_repr(scada: dict) -> str:
    lines = []
    for name, val in scada.items():
        safe = name.replace(" ", "_").upper()
        lines.append(f'SCADA_{safe:<24} = "{name}"')
    return "\n".join(lines)


def render_pytest_ini(topology: str) -> str:
    markers = [
        f"    {topology}: {topology.upper()} converter tests",
        "    signals: basic signal validation",
        "    regulation: output regulation tests",
        "    disturbance: disturbance rejection tests",
        "    openloop: open-loop tests",
        "    protection: protection and edge-case tests",
        "    quality: signal quality tests (ripple, THD, efficiency)",
        "    ieee1547: IEEE 1547 standard compliance tests",
        "    ridethrough: voltage ride-through tests",
        "    frequency: frequency trip tests",
    ]
    return f"""[pytest]
markers =
{chr(10).join(markers)}

testpaths = tests
addopts = -v --tb=short
log_cli = true
log_cli_level = INFO
"""


def render_analysis_py() -> str:
    return '''# utils/analysis.py — waveform analysis utilities
import math
import numpy as np


def calc_ripple_pp(series) -> float:
    """Peak-to-peak ripple."""
    arr = np.asarray(series)
    return float(np.max(arr) - np.min(arr))


def calc_ripple_pct(series, nominal: float) -> float:
    """Peak-to-peak ripple as percentage of nominal."""
    if nominal == 0:
        return 0.0
    return calc_ripple_pp(series) / abs(nominal) * 100.0


def calc_thd(arr, fundamental_hz: float, sample_rate_hz: float,
             max_harmonics: int = 10) -> float:
    """Total harmonic distortion (%)."""
    arr = np.asarray(arr)
    n = len(arr)
    fft_mag = np.abs(np.fft.rfft(arr)) / n * 2
    bin_res = sample_rate_hz / n
    f1_idx = int(round(fundamental_hz / bin_res))
    fundamental = fft_mag[f1_idx] if f1_idx < len(fft_mag) else 1.0
    harmonics_sq = sum(
        fft_mag[min(f1_idx * k, len(fft_mag) - 1)] ** 2
        for k in range(2, max_harmonics + 1)
    )
    return float(np.sqrt(harmonics_sq) / fundamental * 100.0)


def calc_efficiency(v_in, i_in, v_out, i_out) -> float:
    """Power conversion efficiency (%)."""
    p_in = v_in * i_in
    if p_in <= 0:
        return 0.0
    return float(v_out * i_out / p_in * 100.0)


def calc_dab_power_theory(v1, v2, n, delta_deg, ls, fsw) -> float:
    """DAB SPS theoretical power transfer (W).

    P = (V1 * V2 * n * delta * (pi - |delta|)) / (2 * pi^2 * fsw * Ls)
    """
    delta = math.radians(delta_deg)
    return v1 * v2 * n * delta * (math.pi - abs(delta)) / (
        2 * math.pi ** 2 * fsw * ls
    )


def calc_dab_peak_current(v1, v2, n, delta_deg, ls, fsw) -> float:
    """DAB leakage inductor peak current (A), referred to primary side."""
    delta = abs(math.radians(delta_deg))
    return (v1 * (math.pi - 2 * delta) + v2 * n * math.pi) / (
        4 * math.pi * fsw * ls
    )
'''
