# hil/session.py — model load/compile session management
# Scope: module (never session). No hil.connect() / hil.disconnect().
import os
from typhoon.api import hil
from typhoon.api.schematic_editor import model
import typhoon.test.reporting.messages as report


class HILSession:
    """
    Manages model load and compile lifecycle for a test module.

    Usage (in conftest.py):
        session = HILSession(MODEL_PATH, COMPILED_MODEL_PATH)
        session.setup()   # call in module-scoped fixture
    """

    def __init__(self, model_path: str, compiled_path: str,
                 vhil: bool = True):
        self.model_path = model_path
        self.compiled_path = compiled_path
        self.vhil = vhil

    def setup(self) -> None:
        """Load model, compile if needed, and load onto HIL device."""
        report.report_message("Virtual HIL device is used.")
        model.load(self.model_path)
        model.compile(conditional_compile=True)
        hil.load_model(self.compiled_path, vhil_device=self.vhil)

    def teardown(self) -> None:
        """Stop simulation if running (no hil.disconnect)."""
        try:
            hil.stop_simulation()
        except Exception:
            pass
