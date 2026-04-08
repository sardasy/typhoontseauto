# hil/runner.py — HIL simulation runner helpers
# Thin wrappers that enforce CLAUDE.md rules (no hil.connect, scope=module, etc.)
from typhoon.api import hil
from typhoon.test import capture
import typhoon.test.reporting.messages as report


def load_model(compiled_path: str, vhil: bool = True) -> None:
    """Load compiled model onto HIL device (virtual by default)."""
    report.report_message(
        f"Loading model: {compiled_path} (vhil={vhil})"
    )
    hil.load_model(compiled_path, vhil_device=vhil)


def start_capture(duration: float, rate: float, signals: list) -> None:
    """Configure capture BEFORE starting simulation."""
    capture.start_capture(duration=duration, rate=rate, signals=signals)


def run_simulation(settle_sec: float = 0.5):
    """Start simulation and wait for settle time."""
    hil.start_simulation()
    hil.wait_sec(settle_sec)


def stop_and_get(wait: bool = True):
    """Get capture results then stop simulation.

    Returns pandas DataFrame with timedelta64[ns] index.
    """
    df = capture.get_capture_results(wait_capture=wait)
    hil.stop_simulation()
    return df
