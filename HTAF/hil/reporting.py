# hil/reporting.py — test reporting wrappers
# Always use report.report_message() instead of print().
import typhoon.test.reporting.messages as _report


def msg(text: str) -> None:
    """Emit a report message."""
    _report.report_message(text)


def section(title: str) -> None:
    """Emit a section header in the report."""
    _report.report_message(f"{'='*60}")
    _report.report_message(f"  {title}")
    _report.report_message(f"{'='*60}")


def result(signal: str, mean: float, unit: str = "",
           ref: float = None, tol_pct: float = None) -> None:
    """Emit a standardized measurement result message."""
    line = f"{signal}: mean={mean:.4f}{unit}"
    if ref is not None:
        err = abs(mean - ref) / ref * 100 if ref != 0 else 0
        line += f" (ref={ref}{unit}, err={err:.2f}%)"
    if tol_pct is not None:
        status = "PASS" if (ref is not None and abs(mean - ref) / abs(ref) <= tol_pct) else "INFO"
        line = f"[{status}] {line}"
    _report.report_message(line)
