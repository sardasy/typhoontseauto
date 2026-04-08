# rag/knowledge_base.py — RAG knowledge base definitions
#
# Stores test patterns, API rules, and IEEE 1547 standards as documents.
# Each document has: id, content (text), metadata (topology, category, source).
# Documents are indexed into ChromaDB collections via MCP tools.

from typing import Dict, List

# ── Collection names ─────────────────────────────────────────────────────────

COLLECTION_TYPHOON_API = "typhoon_api_patterns"
COLLECTION_IEEE_1547 = "ieee_1547_tests"
COLLECTION_PYTEST = "pytest_patterns"

ALL_COLLECTIONS = [COLLECTION_TYPHOON_API, COLLECTION_IEEE_1547, COLLECTION_PYTEST]


# ── Document definitions ─────────────────────────────────────────────────────

def get_typhoon_api_documents() -> Dict[str, list]:
    """Typhoon HIL API usage patterns from CLAUDE.md rules."""
    docs = [
        {
            "id": "api_capture_pattern",
            "content": (
                "Capture pattern: Use capture.start_capture(duration=, rate=, signals=) "
                "BEFORE hil.start_simulation(). Then capture.get_capture_results(wait_capture=True) "
                "returns a DataFrame. NEVER use hil.start_capture() directly."
            ),
            "metadata": {"category": "api_pattern", "topology": "all"},
        },
        {
            "id": "api_assert_constant",
            "content": (
                "Steady-state assertion: signals.assert_is_constant(response, "
                "at_value=around(target, tol_p=0.02), during=[start_s, end_s], "
                "strictness=0.75). The 'during' parameter accepts float seconds. "
                "Use around() from typhoon.test.ranges for tolerance."
            ),
            "metadata": {"category": "api_pattern", "topology": "all"},
        },
        {
            "id": "api_assert_first_order",
            "content": (
                "Step response assertion: signals.assert_is_first_order(response, "
                "time_constant=0.1, init_value=V0, final_value=V1, "
                "tol=V1*0.02, during=[start_s, end_s], time_tol=20e-3). "
                "Validates first-order response tracking."
            ),
            "metadata": {"category": "api_pattern", "topology": "all"},
        },
        {
            "id": "api_wait_timing",
            "content": (
                "Timing: Use hil.wait_sec(seconds) instead of time.sleep(). "
                "hil.wait_sec synchronizes with the HIL simulation clock."
            ),
            "metadata": {"category": "api_pattern", "topology": "all"},
        },
        {
            "id": "api_reporting",
            "content": (
                "Reporting: Use typhoon.test.reporting.messages.report_message(text) "
                "instead of print(). Reports are captured in the Typhoon HIL test log."
            ),
            "metadata": {"category": "api_pattern", "topology": "all"},
        },
        {
            "id": "api_model_load",
            "content": (
                "Model loading: model.load(MODEL_PATH) then model.compile(conditional_compile=True) "
                "then hil.load_model(model.get_compiled_model_file(MODEL_PATH), vhil_device=True). "
                "Use scope='module' fixture. NEVER use scope='session'."
            ),
            "metadata": {"category": "api_pattern", "topology": "all"},
        },
        {
            "id": "api_signal_names",
            "content": (
                "Signal naming: Use component name only, NO subsystem prefix. "
                "Correct: 'Vout', 'Iin'. Wrong: 'My model.Vout'. "
                "DataFrame index is timedelta64[ns], use pd.Timedelta for slicing."
            ),
            "metadata": {"category": "api_pattern", "topology": "all"},
        },
        {
            "id": "api_scada_source",
            "content": (
                "SCADA/Source control: hil.set_scada_input_value(name, value) for SCADA inputs. "
                "hil.set_source_constant_value(name, value=val) for voltage/current sources. "
                "Names must match TSE component names exactly (no prefix)."
            ),
            "metadata": {"category": "api_pattern", "topology": "all"},
        },
    ]
    return {
        "ids": [d["id"] for d in docs],
        "documents": [d["content"] for d in docs],
        "metadatas": [d["metadata"] for d in docs],
    }


def get_ieee_1547_documents() -> Dict[str, list]:
    """IEEE 1547/1547.1 DER interconnection test patterns."""
    docs = [
        {
            "id": "ieee_lvrt",
            "content": (
                "IEEE 1547 LVRT (Low Voltage Ride-Through) test:\n"
                "Category II thresholds: V<0.50pu -> trip in 0.16s, "
                "0.50<=V<0.70pu -> ride-through 10s, 0.70<=V<0.88pu -> ride-through 20s.\n"
                "Test: Set source voltage to target pu, capture Vgrid+Igrid+P, "
                "verify DER stays connected during ride-through window, "
                "trips within required time below threshold.\n"
                "Pattern: parametrize voltage_pu=[0.45, 0.55, 0.75, 0.90]"
            ),
            "metadata": {"category": "ieee_test", "topology": "3ph_inverter",
                         "standard": "IEEE 1547-2018 Sec 6.4.2"},
        },
        {
            "id": "ieee_hvrt",
            "content": (
                "IEEE 1547 HVRT (High Voltage Ride-Through) test:\n"
                "Category II: 1.10<V<=1.20pu -> ride-through 0.5s, V>1.20pu -> trip 0.16s.\n"
                "Test: Step source to overvoltage, verify ride-through or trip behavior.\n"
                "Pattern: parametrize voltage_pu=[1.12, 1.18, 1.22]"
            ),
            "metadata": {"category": "ieee_test", "topology": "3ph_inverter",
                         "standard": "IEEE 1547-2018 Sec 6.4.2"},
        },
        {
            "id": "ieee_freq_trip",
            "content": (
                "IEEE 1547 frequency trip test:\n"
                "OF1: f>62.0Hz -> trip <=0.16s. OF2: f>61.2Hz -> trip <=300s.\n"
                "UF1: f<57.0Hz -> trip <=0.16s. UF2: f<58.5Hz -> trip <=300s.\n"
                "Test: Set grid frequency via source, verify DER disconnects within time.\n"
                "Pattern: parametrize freq_hz=[56.5, 57.5, 61.5, 62.5]"
            ),
            "metadata": {"category": "ieee_test", "topology": "3ph_inverter",
                         "standard": "IEEE 1547-2018 Sec 6.5.1"},
        },
        {
            "id": "ieee_thd",
            "content": (
                "IEEE 1547 harmonic distortion limits:\n"
                "Total THD <= 5.0% at rated current. Individual odd harmonics:\n"
                "h3-h9: <=4.0%, h11-h15: <=2.0%, h17-h21: <=1.5%, h23-h33: <=0.6%.\n"
                "Test: Capture output current, FFT analysis, assert THD < 5%.\n"
                "Use calc_thd(arr, fundamental_hz, sample_rate_hz) from utils/analysis.py."
            ),
            "metadata": {"category": "ieee_test", "topology": "3ph_inverter",
                         "standard": "IEEE 1547-2018 Sec 7.4"},
        },
        {
            "id": "ieee_volt_var",
            "content": (
                "IEEE 1547 Volt-Var test:\n"
                "Default curve: V<0.92pu -> Q=+44%Qmax, V=1.0pu -> Q=0, V>1.08pu -> Q=-44%Qmax.\n"
                "Test: Step voltage through points, capture reactive power Q, "
                "verify Q follows Volt-Var curve within tolerance.\n"
                "Pattern: parametrize voltage_pu=[0.90, 0.95, 1.00, 1.05, 1.10]"
            ),
            "metadata": {"category": "ieee_test", "topology": "3ph_inverter",
                         "standard": "IEEE 1547-2018 Sec 5.3"},
        },
        {
            "id": "ieee_anti_islanding",
            "content": (
                "IEEE 1547 anti-islanding test:\n"
                "DER must detect island condition and cease energizing within 2s.\n"
                "Test: Disconnect grid (open contactor), measure time to DER shutdown.\n"
                "Verify: output current drops to <10% within 2s of island event."
            ),
            "metadata": {"category": "ieee_test", "topology": "3ph_inverter",
                         "standard": "IEEE 1547.1-2020 Sec 5.7"},
        },
        {
            "id": "ieee_dcdc_efficiency",
            "content": (
                "DC-DC converter efficiency test pattern:\n"
                "Measure input power (Vin*Iin) and output power (Vout*Iout).\n"
                "Efficiency = Pout/Pin * 100%. Typical targets: >90% at rated, >80% at 10% load.\n"
                "Pattern: parametrize load_pct=[0.1, 0.25, 0.5, 0.75, 1.0]\n"
                "Use calc_efficiency(v_in, i_in, v_out, i_out) from utils/analysis.py."
            ),
            "metadata": {"category": "ieee_test", "topology": "buck",
                         "standard": "general"},
        },
        {
            "id": "ieee_dab_zvs",
            "content": (
                "DAB soft-switching (ZVS) verification test:\n"
                "At light load, DAB may lose ZVS. Capture switch voltage+current waveforms.\n"
                "Verify: voltage drops to ~0 before current rises (ZVS condition).\n"
                "Test at: phase_shift=[10, 30, 60] degrees.\n"
                "Use calc_dab_peak_current() to estimate operating region."
            ),
            "metadata": {"category": "ieee_test", "topology": "dab",
                         "standard": "general"},
        },
    ]
    return {
        "ids": [d["id"] for d in docs],
        "documents": [d["content"] for d in docs],
        "metadatas": [d["metadata"] for d in docs],
    }


def get_pytest_documents() -> Dict[str, list]:
    """pytest best practices for HIL test code."""
    docs = [
        {
            "id": "pytest_fixture_scope",
            "content": (
                "Fixture scope: Use scope='module' for model loading (heavy operation). "
                "Use scope='function' (default) for parameter reset. "
                "NEVER use scope='session' — Typhoon HIL does not support it."
            ),
            "metadata": {"category": "pytest_pattern", "topology": "all"},
        },
        {
            "id": "pytest_parametrize",
            "content": (
                "Parametrize: @pytest.mark.parametrize('param', [val1, val2]) "
                "for testing multiple operating points. Combine with markers: "
                "@pytest.mark.regulation, @pytest.mark.protection, @pytest.mark.quality."
            ),
            "metadata": {"category": "pytest_pattern", "topology": "all"},
        },
        {
            "id": "pytest_try_finally",
            "content": (
                "Simulation safety: Always wrap hil.start_simulation() in try/finally "
                "with hil.stop_simulation() in finally block. This ensures simulation "
                "stops even if assertions fail mid-test."
            ),
            "metadata": {"category": "pytest_pattern", "topology": "all"},
        },
        {
            "id": "pytest_conftest",
            "content": (
                "conftest.py: setup fixture (scope=module) loads+compiles+loads model. "
                "reset_parameters fixture (scope=function) restores SCADA/source defaults. "
                "Import constants with 'from constants import *'."
            ),
            "metadata": {"category": "pytest_pattern", "topology": "all"},
        },
        {
            "id": "pytest_skip",
            "content": (
                "Conditional skip: Use pytest.skip('reason') when a required signal "
                "or SCADA input is not available in the model. "
                "Example: if not phase_sigs: pytest.skip('No phase signals detected')."
            ),
            "metadata": {"category": "pytest_pattern", "topology": "all"},
        },
    ]
    return {
        "ids": [d["id"] for d in docs],
        "documents": [d["content"] for d in docs],
        "metadatas": [d["metadata"] for d in docs],
    }
