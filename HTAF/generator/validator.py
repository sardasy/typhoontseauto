# generator/validator.py — validates generated test code quality
# 3-stage validation: syntax, signal cross-ref, API pattern compliance
import ast
import re
from dataclasses import dataclass, field
from typing import Dict, List, Set

from hil.analyzer import ParsedTSE
from config.loader import TestConfig


# ── Data structures ──────────────────────────────────────────────────────────

@dataclass
class ValidationIssue:
    file: str
    line: int
    severity: str      # "error" or "warning"
    code: str          # e.g. "SYN001", "SIG001", "API001"
    message: str

    def __str__(self):
        prefix = "ERROR" if self.severity == "error" else "WARN"
        loc = f"{self.file}:{self.line}" if self.line > 0 else self.file
        return f"[{prefix}] {self.code} {loc} - {self.message}"


@dataclass
class ValidationResult:
    errors: List[ValidationIssue] = field(default_factory=list)
    warnings: List[ValidationIssue] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return len(self.errors) == 0

    def add(self, issue: ValidationIssue):
        if issue.severity == "error":
            self.errors.append(issue)
        else:
            self.warnings.append(issue)

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "errors": [str(e) for e in self.errors],
            "warnings": [str(w) for w in self.warnings],
        }

    def summary(self) -> str:
        if self.passed and not self.warnings:
            return "Validation passed (no issues)"
        parts = []
        if self.errors:
            parts.append(f"{len(self.errors)} error(s)")
        if self.warnings:
            parts.append(f"{len(self.warnings)} warning(s)")
        return "Validation: " + ", ".join(parts)


# ── Stage 1: AST Syntax Validation ──────────────────────────────────────────

def validate_syntax(files: Dict[str, str], result: ValidationResult) -> None:
    """Parse each .py file with ast.parse() to catch syntax errors."""
    for rel_path, code in files.items():
        if not rel_path.endswith(".py"):
            continue
        try:
            ast.parse(code, filename=rel_path)
        except SyntaxError as e:
            result.add(ValidationIssue(
                file=rel_path,
                line=e.lineno or 0,
                severity="error",
                code="SYN001",
                message=f"SyntaxError: {e.msg}",
            ))


# ── Stage 2: Signal Name Cross-Validation ───────────────────────────────────

# Regex patterns to extract signal names used in generated code
_SIGNAL_REF_PATTERNS = [
    # hil.set_source_constant_value('Vin', ...)
    re.compile(
        r"hil\.set_source_constant_value\s*\(\s*['\"]([^'\"]+)['\"]"
    ),
    # hil.set_scada_input_value('Enable', ...)
    re.compile(
        r"hil\.set_scada_input_value\s*\(\s*['\"]([^'\"]+)['\"]"
    ),
    # capture.start_capture(...signals=[...])
    re.compile(
        r"signals\s*=\s*\[([^\]]*)\]"
    ),
    # hil.read_analog_signal('...')
    re.compile(
        r"hil\.read_analog_signal\s*\(\s*['\"]([^'\"]+)['\"]"
    ),
    # hil.read_digital_signal('...')
    re.compile(
        r"hil\.read_digital_signal\s*\(\s*['\"]([^'\"]+)['\"]"
    ),
]


def _extract_signal_refs(code: str) -> Set[str]:
    """Extract all signal name literals referenced in code."""
    refs = set()
    for pattern in _SIGNAL_REF_PATTERNS:
        for m in pattern.finditer(code):
            text = m.group(1)
            # Handle list items: ["Vout", "Iin"]
            if "," in text or '"' in text or "'" in text:
                for item in re.findall(r"['\"]([^'\"]+)['\"]", text):
                    refs.add(item)
            else:
                refs.add(text.strip())
    return refs


def validate_signals(
    files: Dict[str, str],
    parsed: ParsedTSE,
    result: ValidationResult,
) -> None:
    """Check that signal names in generated code exist in the TSE model."""
    # Build known signal set from TSE
    known: Set[str] = set()
    known.update(parsed.analog_signals)
    known.update(parsed.digital_signals)
    known.update(parsed.sources.keys())
    known.update(parsed.scada_inputs.keys())

    if not known:
        return  # nothing to validate against

    for rel_path, code in files.items():
        if not rel_path.endswith(".py"):
            continue
        # Skip constants.py — it defines signal names, not references them
        if rel_path.endswith("constants.py"):
            continue

        refs = _extract_signal_refs(code)
        for sig in refs:
            if sig and sig not in known:
                # Find line number
                line_no = 0
                for i, line in enumerate(code.splitlines(), 1):
                    if sig in line:
                        line_no = i
                        break
                result.add(ValidationIssue(
                    file=rel_path,
                    line=line_no,
                    severity="warning",
                    code="SIG001",
                    message=f"Signal '{sig}' not found in TSE model. "
                            f"Known: {sorted(known)[:8]}...",
                ))


# ── Stage 3: API Pattern Compliance ─────────────────────────────────────────

# (pattern_regex, severity, code, message)
_FORBIDDEN_PATTERNS = [
    (
        re.compile(r"\btime\.sleep\s*\("),
        "error", "API001",
        "Use hil.wait_sec() instead of time.sleep()",
    ),
    (
        re.compile(r"\bhil\.start_capture\s*\("),
        "error", "API002",
        "Use capture.start_capture() instead of hil.start_capture()",
    ),
    (
        re.compile(r'scope\s*=\s*["\']session["\']'),
        "error", "API003",
        "Use scope='module' instead of scope='session'",
    ),
    (
        re.compile(r"\bhil\.connect\s*\("),
        "error", "API004",
        "hil.connect() is forbidden in test fixtures",
    ),
    (
        re.compile(r"\bhil\.disconnect\s*\("),
        "error", "API005",
        "hil.disconnect() is forbidden in test fixtures",
    ),
    (
        re.compile(r"import\s+typhoon\.api\.hil\s+as\s+hil"),
        "warning", "API006",
        "Use 'from typhoon.api import hil' instead of 'import typhoon.api.hil as hil'",
    ),
    (
        re.compile(r"\bSchematicAPI\s*\("),
        "error", "API007",
        "Use model.load()/model.compile() instead of SchematicAPI() directly",
    ),
    (
        re.compile(r"\bdataBuffer\b"),
        "warning", "API008",
        "Use capture.get_capture_results() instead of dataBuffer polling",
    ),
]

# Signal names must not contain subsystem prefix (dot separator)
_SUBSYSTEM_PREFIX_RE = re.compile(
    r"""(?:signals\s*=\s*\[|(?:set_source_constant_value|set_scada_input_value|"""
    r"""read_analog_signal|read_digital_signal)\s*\(\s*)"""
    r"""['\"]([^'\"]*\.[^'\"]+)['\"]""",
)

# print() in test files (should use report.report_message)
_PRINT_RE = re.compile(r"^\s*print\s*\(", re.MULTILINE)


def validate_api_patterns(
    files: Dict[str, str],
    result: ValidationResult,
) -> None:
    """Check generated code against Typhoon HIL API rules from CLAUDE.md."""
    for rel_path, code in files.items():
        if not rel_path.endswith(".py"):
            continue

        # Check forbidden patterns
        for pattern, severity, err_code, msg in _FORBIDDEN_PATTERNS:
            for m in pattern.finditer(code):
                line_no = code[:m.start()].count("\n") + 1
                result.add(ValidationIssue(
                    file=rel_path, line=line_no,
                    severity=severity, code=err_code, message=msg,
                ))

        # Check subsystem prefix in signal names
        for m in _SUBSYSTEM_PREFIX_RE.finditer(code):
            sig = m.group(1)
            line_no = code[:m.start()].count("\n") + 1
            result.add(ValidationIssue(
                file=rel_path, line=line_no,
                severity="error", code="API009",
                message=f"Signal name '{sig}' contains subsystem prefix "
                        f"(dot). Use component name only.",
            ))

        # Check print() in test files (not in constants or analysis)
        if "test_" in rel_path:
            for m in _PRINT_RE.finditer(code):
                line_no = code[:m.start()].count("\n") + 1
                result.add(ValidationIssue(
                    file=rel_path, line=line_no,
                    severity="warning", code="API010",
                    message="Use report.report_message() instead of print()",
                ))


# ── Stage 4: Structural Checks ──────────────────────────────────────────────

# Duplicate signals in capture list: signals=["iL", "iL"]
_DUP_SIGNAL_RE = re.compile(r"signals\s*=\s*\[([^\]]+)\]")

# Backslash in string literals (Windows path issue)
_BACKSLASH_STR_RE = re.compile(r'"[^"]*\\[^"]*"')

# try/finally around start_simulation
_START_SIM_RE = re.compile(r"hil\.start_simulation\s*\(")
_TRY_FINALLY_RE = re.compile(r"\btry\s*:")


def validate_structure(
    files: Dict[str, str],
    result: ValidationResult,
) -> None:
    """Check structural issues in generated code."""
    for rel_path, code in files.items():
        if not rel_path.endswith(".py"):
            continue

        # Check duplicate signals in capture lists
        for m in _DUP_SIGNAL_RE.finditer(code):
            sigs_str = m.group(1)
            sigs = re.findall(r"['\"]([^'\"]+)['\"]", sigs_str)
            seen = set()
            for s in sigs:
                if s in seen:
                    line_no = code[:m.start()].count("\n") + 1
                    result.add(ValidationIssue(
                        file=rel_path, line=line_no,
                        severity="warning", code="STR001",
                        message=f"Duplicate signal '{s}' in capture list",
                    ))
                seen.add(s)

        # Check backslash in path strings (constants.py)
        if rel_path.endswith("constants.py"):
            for m in _BACKSLASH_STR_RE.finditer(code):
                val = m.group(0)
                # Skip normal escapes like \n, \t
                if re.search(r'\\[^nt"\\]', val):
                    line_no = code[:m.start()].count("\n") + 1
                    result.add(ValidationIssue(
                        file=rel_path, line=line_no,
                        severity="warning", code="STR002",
                        message=f"Backslash in string may cause escape issues: {val[:60]}",
                    ))

        # Check start_simulation has try/finally in test files
        if "test_" in rel_path:
            lines = code.splitlines()
            for i, line in enumerate(lines):
                if "hil.start_simulation()" in line:
                    # Look backwards for try:
                    has_try = False
                    for j in range(max(0, i - 3), i):
                        if "try:" in lines[j]:
                            has_try = True
                            break
                    if not has_try:
                        result.add(ValidationIssue(
                            file=rel_path, line=i + 1,
                            severity="warning", code="STR003",
                            message="hil.start_simulation() not in try/finally block",
                        ))


# ── Public API ───────────────────────────────────────────────────────────────

def validate_signal_resolution(
    parsed: ParsedTSE,
    result: ValidationResult,
    cfg: TestConfig = None,
) -> None:
    """Check signal resolution quality and report warnings."""
    from hil.signal_resolver import resolve_signals
    sig = resolve_signals(parsed, cfg)
    for w in sig.warnings:
        result.add(ValidationIssue(
            file="(signal resolver)",
            line=0,
            severity="warning",
            code="RES001",
            message=w,
        ))


def validate_all(
    files: Dict[str, str],
    parsed: ParsedTSE,
    cfg: TestConfig = None,
) -> ValidationResult:
    """
    Run all validation stages on generated files.

    Args:
        files: dict of relative_path -> generated code content
        parsed: ParsedTSE from the source model
        cfg: optional test config

    Returns:
        ValidationResult with collected errors and warnings
    """
    result = ValidationResult()
    validate_syntax(files, result)
    validate_signals(files, parsed, result)
    validate_api_patterns(files, result)
    validate_structure(files, result)
    validate_signal_resolution(parsed, result, cfg)
    return result
