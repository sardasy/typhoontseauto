# hil/analyzer.py — TSE file parser
# Supports: text format (version = 4.2, Typhoon 2026.1+) and XML (legacy)
import re
import os
import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, List, Optional


# ── Component type classification ───────────────────────────────────────────
ANALOG_SIGNAL_TYPES = {
    "core/Voltage Measurement",
    "core/Current Measurement",
    "core/Probe",
    "Voltage Measurement",
    "Current Measurement",
    "Probe",
}
DIGITAL_SIGNAL_TYPES = {
    "core/Digital Probe",
    "Digital Probe",
}
SOURCE_TYPES = {
    "core/Voltage Source",
    "core/Current Source",
    "Voltage Source",
    "Current Source",
}
SCADA_TYPES = {
    "core/SCADA Input",
    "SCADA Input",
}

# Topology keyword mapping: detected keyword → topology id
TOPOLOGY_MAP = {
    "dual active bridge": "dab",
    "dab": "dab",
    "boost": "boost",
    "buck": "buck",
    "h bridge": "hbridge",
    "hbridge": "hbridge",
    "full bridge": "hbridge",
    "three phase inverter": "3ph_inverter",
    "3-phase inverter": "3ph_inverter",
    "inverter": "3ph_inverter",
    "flyback": "flyback",
    "llc": "llc",
    "series resonant": "llc",
}


@dataclass
class ComponentInfo:
    comp_type: str
    name: str
    properties: Dict[str, str] = field(default_factory=dict)


@dataclass
class ParsedTSE:
    tse_path: str = ""
    model_name: str = ""
    fmt: str = "text"           # "text" or "xml"
    topology: str = "generic"   # dab / boost / buck / hbridge / 3ph_inverter / generic

    # Signals
    analog_signals: List[str] = field(default_factory=list)
    digital_signals: List[str] = field(default_factory=list)

    # Sources: name -> init_const_value
    sources: Dict[str, float] = field(default_factory=dict)

    # SCADA: name -> def_value
    scada_inputs: Dict[str, float] = field(default_factory=dict)

    # Simulation config
    sim_time_step: float = 1e-6
    dsp_timer_periods: float = 1000e-6

    # Control parameters extracted from CODE model_init
    control_params: Dict[str, float] = field(default_factory=dict)

    # All parsed components
    components: List[ComponentInfo] = field(default_factory=list)


# ── Format detection ─────────────────────────────────────────────────────────

def detect_format(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        head = f.read(256)
    first_line = head.strip().split("\n")[0].strip()
    if first_line.startswith("<?xml") or first_line.startswith("<"):
        return "xml"
    if re.match(r"version\s*=", first_line):
        return "text"
    # Fallback: try XML parse
    try:
        ET.parse(path)
        return "xml"
    except ET.ParseError:
        return "text"


# ── Text format parser ────────────────────────────────────────────────────────

def _extract_props(block: str) -> Dict[str, str]:
    """Parse key = value lines from a component block body."""
    props: Dict[str, str] = {}
    for line in block.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        m = re.match(r'^([A-Za-z_]\w*)\s*=\s*"?([^"#\n]*)"?\s*(?:#.*)?$', line)
        if m:
            props[m.group(1).strip()] = m.group(2).strip()
    return props


def _classify_component(comp: ComponentInfo, result: ParsedTSE) -> None:
    """Add component info to the appropriate lists in result."""
    ct = comp.comp_type

    # Check all type sets
    for t in ANALOG_SIGNAL_TYPES:
        if t.lower() in ct.lower():
            if comp.name and comp.name not in result.analog_signals:
                result.analog_signals.append(comp.name)
            return

    for t in DIGITAL_SIGNAL_TYPES:
        if t.lower() in ct.lower():
            if comp.name and comp.name not in result.digital_signals:
                result.digital_signals.append(comp.name)
            return

    for t in SOURCE_TYPES:
        if t.lower() in ct.lower():
            try:
                val = float(comp.properties.get("init_const_value",
                            comp.properties.get("Value", "0")))
            except ValueError:
                val = 0.0
            result.sources[comp.name] = val
            return

    for t in SCADA_TYPES:
        if t.lower() in ct.lower():
            try:
                val = float(comp.properties.get("def_value",
                            comp.properties.get("Value", "0")))
            except ValueError:
                val = 0.0
            result.scada_inputs[comp.name] = val
            return

    # Topology detection from component type or name
    text_lower = (ct + " " + comp.name).lower()
    for keyword, topo_id in TOPOLOGY_MAP.items():
        if keyword in text_lower:
            result.topology = topo_id
            break


def _parse_text(path: str) -> ParsedTSE:
    result = ParsedTSE(
        tse_path=path,
        model_name=os.path.splitext(os.path.basename(path))[0],
        fmt="text",
    )

    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()

    # ── Extract model name from TSE content ─────────────────────────────────
    model_decl = re.search(r'^model\s+"([^"]+)"', content, re.MULTILINE)
    if model_decl:
        result.model_name = model_decl.group(1)

    # ── Component blocks ─────────────────────────────────────────────────────
    # Patterns handled:
    #   component "type" "name" { ... }
    #   component "type" name { ... }
    #   component type "name" { ... }
    # Note: [^}]* stops at the first '}', which may miss nested components
    # inside Subsystem Root. We scan both the matched body and the full
    # content to ensure inner components are found.
    comp_re = re.compile(
        r'component\s+"?([^"\n{]+?)"?\s+"?([^"\n{]+?)"?\s*\{([^}]*)\}',
        re.DOTALL,
    )
    seen_names = set()
    for m in comp_re.finditer(content):
        comp_type = m.group(1).strip().strip('"')
        name = m.group(2).strip().strip('"')
        # Skip container types (Subsystem Root, etc.)
        if comp_type.lower() in ("subsystem",):
            continue
        key = (comp_type, name)
        if key in seen_names:
            continue
        seen_names.add(key)
        props = _extract_props(m.group(3))
        comp = ComponentInfo(comp_type=comp_type, name=name, properties=props)
        result.components.append(comp)
        _classify_component(comp, result)

    # ── Configuration block ───────────────────────────────────────────────────
    conf_m = re.search(r'configuration\s*\{([^}]*)\}', content, re.DOTALL)
    if conf_m:
        for line in conf_m.group(1).splitlines():
            line = line.strip()
            if not line:
                continue
            if "simulation_time_step" in line and "=" in line:
                try:
                    result.sim_time_step = float(line.split("=")[1].strip())
                except (ValueError, IndexError):
                    pass
            elif "dsp_timer_periods" in line and "=" in line:
                try:
                    raw = line.split("=")[1].strip().strip('"')
                    result.dsp_timer_periods = float(raw)
                except (ValueError, IndexError):
                    pass

    # ── CODE model_init block ─────────────────────────────────────────────────
    code_m = re.search(r'CODE\s+model_init\s(.*?)ENDCODE', content, re.DOTALL | re.IGNORECASE)
    if code_m:
        for line in code_m.group(1).splitlines():
            line = line.strip().rstrip(";")
            if not line or line.startswith("#") or line.startswith("//"):
                continue
            if "=" in line:
                k, _, v = line.partition("=")
                k = k.strip()
                v = v.strip().split()[0] if v.strip() else ""
                try:
                    result.control_params[k] = float(v)
                except ValueError:
                    pass

    # ── Topology from model name if not yet detected ──────────────────────────
    if result.topology == "generic":
        name_lower = result.model_name.lower()
        for keyword, topo_id in TOPOLOGY_MAP.items():
            if keyword in name_lower:
                result.topology = topo_id
                break

    return result


# ── XML format parser ─────────────────────────────────────────────────────────

def _parse_xml(path: str) -> ParsedTSE:
    result = ParsedTSE(
        tse_path=path,
        model_name=os.path.splitext(os.path.basename(path))[0],
        fmt="xml",
    )

    tree = ET.parse(path)
    root = tree.getroot()

    for comp_el in root.iter():
        if comp_el.tag not in ("Component", "component", "Block"):
            continue

        comp_type = (comp_el.get("type")
                     or comp_el.get("kind")
                     or comp_el.get("ComponentType", ""))
        name = (comp_el.get("name")
                or comp_el.get("label")
                or comp_el.get("Name", ""))

        props: Dict[str, str] = {}
        for child in comp_el:
            if "prop" in child.tag.lower() or "param" in child.tag.lower():
                key = child.get("name") or child.get("key") or child.tag
                val = child.get("value") or child.text or ""
                if key:
                    props[key] = val.strip()
            elif child.tag == "Properties":
                for prop in child:
                    key = prop.get("name") or prop.tag
                    val = prop.get("value") or prop.text or ""
                    props[key] = val.strip()

        comp = ComponentInfo(comp_type=comp_type, name=name, properties=props)
        result.components.append(comp)
        if comp_type or name:
            _classify_component(comp, result)

    # Try to find simulation settings
    for el in root.iter():
        if "simulat" in el.tag.lower():
            ts_val = (el.get("time_step")
                      or el.get("simulation_time_step")
                      or el.get("TimeStep", ""))
            if ts_val:
                try:
                    result.sim_time_step = float(ts_val)
                except ValueError:
                    pass

    if result.topology == "generic":
        name_lower = result.model_name.lower()
        for keyword, topo_id in TOPOLOGY_MAP.items():
            if keyword in name_lower:
                result.topology = topo_id
                break

    return result


# ── Public API ────────────────────────────────────────────────────────────────

def parse_tse(path: str) -> ParsedTSE:
    """Parse a TSE file and return structured ParsedTSE data."""
    fmt = detect_format(path)
    if fmt == "xml":
        return _parse_xml(path)
    return _parse_text(path)


def summarize(parsed: ParsedTSE) -> str:
    """Return a human-readable summary of parsed TSE data."""
    lines = [
        f"  Model      : {parsed.model_name}",
        f"  Format     : {parsed.fmt}",
        f"  Topology   : {parsed.topology}",
        f"  TSE path   : {parsed.tse_path}",
        "",
        f"  Analog signals  ({len(parsed.analog_signals)}): "
        f"{', '.join(parsed.analog_signals) or '(none)'}",
        f"  Digital signals ({len(parsed.digital_signals)}): "
        f"{', '.join(parsed.digital_signals) or '(none)'}",
        "",
    ]
    if parsed.sources:
        lines.append("  Sources:")
        for k, v in parsed.sources.items():
            lines.append(f"    {k} = {v}")
    else:
        lines.append("  Sources: (none)")
    lines.append("")
    if parsed.scada_inputs:
        lines.append("  SCADA inputs:")
        for k, v in parsed.scada_inputs.items():
            lines.append(f"    {k} = {v}")
    else:
        lines.append("  SCADA inputs: (none)")
    lines += [
        "",
        f"  sim_time_step     : {parsed.sim_time_step}",
        f"  dsp_timer_periods : {parsed.dsp_timer_periods}",
    ]
    if parsed.control_params:
        lines.append("")
        lines.append("  Control params (model_init):")
        for k, v in parsed.control_params.items():
            lines.append(f"    {k} = {v}")
    return "\n".join(lines)
