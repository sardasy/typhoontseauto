# hil/signal_resolver.py — centralized signal name resolution
#
# Resolves logical signal roles (e.g. "output voltage", "input current")
# to actual signal names from a ParsedTSE model, using:
#   1. Config override (cfg.signals)
#   2. Name pattern matching (keyword heuristics)
#   3. Component type inference (Voltage Measurement -> voltage signal)
#   4. Fallback to first available signal of correct type
#
# Produces warnings for unresolved or uncertain matches.

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from hil.analyzer import ParsedTSE
from config.loader import TestConfig


@dataclass
class ResolvedSignals:
    """Resolved signal names for test generation."""
    # Analog signals by role
    vout: str = ""          # output voltage
    vin: str = ""           # input voltage (measurement, not source)
    iout: str = ""          # output current
    iin: str = ""           # input current
    # Source and SCADA by role
    source_vin: str = ""    # voltage source name
    scada_enable: str = ""  # PWM enable SCADA
    scada_ref: str = ""     # reference setpoint SCADA
    # DAB-specific
    ibatt: str = ""
    vbatt: str = ""
    v1: str = ""
    scada_iref: str = ""
    scada_closed_loop: str = ""
    scada_ol_phase: str = ""
    # Resolution log
    warnings: List[str] = field(default_factory=list)

    @property
    def has_enable(self) -> bool:
        return bool(self.scada_enable)

    @property
    def has_ref(self) -> bool:
        return bool(self.scada_ref)


# ── Keyword tables ───────────────────────────────────────────────────────────

# role -> list of keyword patterns to match (case-insensitive, checked with 'in')
_ANALOG_KEYWORDS: Dict[str, List[str]] = {
    "vout": ["vout", "vo", "uout", "v_out", "output voltage", "vload"],
    "vin":  ["vin", "v_in", "input voltage", "vsource"],
    "iout": ["iout", "io", "i_out", "output current", "iload"],
    "iin":  ["iin", "i_in", "input current", "isource"],
    "ibatt": ["ibatt", "i_batt", "i2", "isec", "i_sec"],
    "vbatt": ["vbatt", "v_batt", "v2", "vsec", "v_sec"],
    "v1":    ["v1", "vpri", "v_pri"],
}

_SCADA_KEYWORDS: Dict[str, List[str]] = {
    "scada_enable":      ["enable", "en", "pwm_en", "pwm enable", "on_off"],
    "scada_ref":         ["ref", "vref", "voltage ref", "setpoint", "set"],
    "scada_iref":        ["iref", "current ref", "i_ref"],
    "scada_closed_loop": ["closed", "cl", "loop mode"],
    "scada_ol_phase":    ["open loop phase", "phase shift", "ol_phase", "delta"],
}

# Component type -> signal category for fallback inference
_VOLTAGE_MEAS_TYPES = {"core/voltage measurement", "voltage measurement"}
_CURRENT_MEAS_TYPES = {"core/current measurement", "current measurement"}


# ── Resolution logic ─────────────────────────────────────────────────────────

def _match_by_keyword(
    candidates: List[str],
    keywords: List[str],
) -> Optional[str]:
    """Find first candidate whose name matches any keyword (case-insensitive)."""
    for kw in keywords:
        for name in candidates:
            if kw == name.lower() or kw in name.lower():
                return name
    return None


def _signals_by_comp_type(p: ParsedTSE, type_set: set) -> List[str]:
    """Return signal names from components matching given type set."""
    return [
        c.name for c in p.components
        if c.comp_type.lower() in type_set
        and c.name in p.analog_signals
    ]


def resolve_signals(
    p: ParsedTSE,
    cfg: TestConfig = None,
) -> ResolvedSignals:
    """
    Resolve logical signal roles to actual names from a parsed TSE model.

    Resolution priority:
      1. cfg.signals override (explicit user mapping)
      2. Keyword matching on signal names
      3. Component type inference
      4. First available of correct type

    Args:
        p: parsed TSE model
        cfg: optional test config with signal overrides

    Returns:
        ResolvedSignals with populated names and warnings
    """
    cfg = cfg or TestConfig()
    r = ResolvedSignals()

    # Pre-classify signals by component type
    voltage_sigs = _signals_by_comp_type(p, _VOLTAGE_MEAS_TYPES)
    current_sigs = _signals_by_comp_type(p, _CURRENT_MEAS_TYPES)

    # ── Resolve analog signals ───────────────────────────────────────────
    for role, keywords in _ANALOG_KEYWORDS.items():
        # Priority 1: config override
        override = cfg.signals.get(role, "")
        if override:
            if override in p.analog_signals:
                setattr(r, role, override)
            else:
                r.warnings.append(
                    f"Config signal override '{role}={override}' "
                    f"not found in model. Available: {p.analog_signals}"
                )
                setattr(r, role, override)  # use anyway, user knows best
            continue

        # Priority 2: keyword match
        matched = _match_by_keyword(p.analog_signals, keywords)
        if matched:
            setattr(r, role, matched)
            continue

        # Priority 3: component type inference
        is_voltage_role = role in ("vout", "vin", "vbatt", "v1")
        is_current_role = role in ("iout", "iin", "ibatt")
        type_pool = voltage_sigs if is_voltage_role else (
            current_sigs if is_current_role else []
        )

        # Pick first unassigned signal from correct type pool
        assigned = {getattr(r, k) for k in _ANALOG_KEYWORDS if getattr(r, k)}
        available = [s for s in type_pool if s not in assigned]
        if available:
            setattr(r, role, available[0])
            r.warnings.append(
                f"Signal '{role}' resolved by component type to "
                f"'{available[0]}' (no keyword match)"
            )
            continue

        # Priority 4: no match — leave empty (no hardcoded fallback)
        # Only warn if this role is commonly expected
        if role in ("vout", "iout"):
            r.warnings.append(
                f"Could not resolve signal role '{role}'. "
                f"Available analog: {p.analog_signals}"
            )

    # ── Resolve source ───────────────────────────────────────────────────
    if p.sources:
        r.source_vin = list(p.sources.keys())[0]

    # ── Resolve SCADA inputs ─────────────────────────────────────────────
    scada_names = list(p.scada_inputs.keys())
    for role, keywords in _SCADA_KEYWORDS.items():
        override = cfg.signals.get(role, "")
        if override:
            if override in scada_names:
                setattr(r, role, override)
            else:
                r.warnings.append(
                    f"Config SCADA override '{role}={override}' "
                    f"not found in model. Available: {scada_names}"
                )
            continue

        matched = _match_by_keyword(scada_names, keywords)
        if matched:
            setattr(r, role, matched)
            # Don't reuse same SCADA for another role
            continue

    return r
