#!/usr/bin/env python3
# app.py — HTAF FastAPI web application
#
# Usage:
#   cd HTAF/
#   uvicorn app:app --reload --port 8000
#   Open http://localhost:8000
#
import os
import sys
import tempfile
import shutil
import zipfile
import io

sys.path.insert(0, os.path.dirname(__file__))

from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from hil.analyzer import parse_tse, summarize, ParsedTSE
from generator.test_generator import generate_all
from generator.exporter import write_tests
from generator.validator import validate_all
from config.loader import load_config

app = FastAPI(
    title="HTAF — HIL Test Automation Framework",
    description="Upload a Typhoon HIL .tse model and generate pytest test code automatically.",
    version="1.0.0",
)

# ── Serve static files ─────────────────────────────────────────────────────
_static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.isdir(_static_dir):
    app.mount("/static", StaticFiles(directory=_static_dir), name="static")


# ── In-memory state (single-user, stateless between restarts) ─────────────
_last_parsed: dict = {}


def _format_validation_report(vr) -> str:
    """Format ValidationResult as a plain text report."""
    lines = [f"HTAF Validation Report", f"{'=' * 40}", vr.summary(), ""]
    if vr.errors:
        lines.append("ERRORS:")
        for e in vr.errors:
            lines.append(f"  {e}")
        lines.append("")
    if vr.warnings:
        lines.append("WARNINGS:")
        for w in vr.warnings:
            lines.append(f"  {w}")
        lines.append("")
    if vr.passed and not vr.warnings:
        lines.append("All checks passed.")
    return "\n".join(lines)


@app.get("/", response_class=HTMLResponse)
async def index():
    """Serve the web UI."""
    html_path = os.path.join(_static_dir, "index.html")
    if os.path.isfile(html_path):
        with open(html_path, encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h1>HTAF</h1><p>index.html not found in static/</p>")


@app.post("/parse")
async def parse_endpoint(file: UploadFile = File(...)):
    """
    Upload a .tse file and return parsed summary as JSON.

    Returns:
      {
        "model_name": str,
        "topology": str,
        "fmt": str,
        "analog_signals": [...],
        "digital_signals": [...],
        "sources": {...},
        "scada_inputs": {...},
        "sim_time_step": float,
        "dsp_timer_periods": float,
        "control_params": {...},
        "summary": str
      }
    """
    if not file.filename.endswith(".tse"):
        raise HTTPException(status_code=400, detail="Only .tse files are accepted.")

    # Save to temp file
    suffix = ".tse"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name

    try:
        parsed = parse_tse(tmp_path)
        # Use original filename as fallback if TSE content has no model declaration
        if parsed.model_name == os.path.splitext(os.path.basename(tmp_path))[0]:
            parsed.model_name = os.path.splitext(file.filename)[0]
    except Exception as e:
        os.unlink(tmp_path)
        raise HTTPException(status_code=422, detail=f"Parse error: {e}")

    # Load config for this model
    cfg = load_config(parsed.model_name)

    # Store for generate endpoint
    _last_parsed["parsed"] = parsed
    _last_parsed["tmp_path"] = tmp_path
    _last_parsed["config"] = cfg

    return JSONResponse({
        "model_name": parsed.model_name,
        "topology": parsed.topology,
        "fmt": parsed.fmt,
        "analog_signals": parsed.analog_signals,
        "digital_signals": parsed.digital_signals,
        "sources": parsed.sources,
        "scada_inputs": parsed.scada_inputs,
        "sim_time_step": parsed.sim_time_step,
        "dsp_timer_periods": parsed.dsp_timer_periods,
        "control_params": parsed.control_params,
        "summary": summarize(parsed),
    })


@app.post("/generate")
async def generate_endpoint():
    """
    Generate test files from the last parsed TSE and return as a ZIP archive.

    Must call /parse first.
    """
    parsed: ParsedTSE = _last_parsed.get("parsed")
    if parsed is None:
        raise HTTPException(
            status_code=400,
            detail="No parsed model found. Call /parse first.",
        )

    # Generate file contents with config
    cfg = _last_parsed.get("config")
    try:
        files = generate_all(parsed, cfg)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Generation error: {e}")

    # Validate generated code
    vr = validate_all(files, parsed)

    # Pack into ZIP in memory
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel_path, content in files.items():
            zf.writestr(rel_path, content)
        # Include validation report in ZIP
        zf.writestr("validation_report.txt",
                     _format_validation_report(vr))
        # Bundle the original TSE model file
        tmp_path = _last_parsed.get("tmp_path", "")
        if tmp_path and os.path.isfile(tmp_path):
            tse_name = parsed.model_name + ".tse"
            zf.write(tmp_path, f"models/{tse_name}")
    buf.seek(0)

    zip_name = f"{parsed.model_name}_tests.zip"
    # Store validation result for /validate endpoint
    _last_parsed["validation"] = vr.to_dict()

    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{zip_name}"'},
    )


@app.post("/generate/disk")
async def generate_disk_endpoint(output_dir: str = None):
    """
    Generate test files and write directly to disk.

    Query param: output_dir (defaults to HTAF/tests/ next to app.py)
    """
    parsed: ParsedTSE = _last_parsed.get("parsed")
    if parsed is None:
        raise HTTPException(
            status_code=400,
            detail="No parsed model found. Call /parse first.",
        )

    if not output_dir:
        output_dir = os.path.join(os.path.dirname(__file__), "tests")

    cfg = _last_parsed.get("config")
    try:
        files = generate_all(parsed, cfg)
        vr = validate_all(files, parsed)
        created = write_tests(files, output_dir)
        # Copy bundled model file
        tmp_path = _last_parsed.get("tmp_path", "")
        if tmp_path and os.path.isfile(tmp_path):
            models_dir = os.path.join(output_dir, "models")
            os.makedirs(models_dir, exist_ok=True)
            tse_dest = os.path.join(models_dir, parsed.model_name + ".tse")
            shutil.copyfile(tmp_path, tse_dest)
            created.append(tse_dest)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Write error: {e}")

    return JSONResponse({
        "output_dir": output_dir,
        "created": [os.path.relpath(p, output_dir) for p in created],
        "validation": vr.to_dict(),
    })


@app.post("/rag/init")
async def rag_init_endpoint():
    """Initialize RAG knowledge base (ChromaDB collections)."""
    try:
        from rag.retriever import init_knowledge_base
        result = init_knowledge_base()
        return JSONResponse({
            "status": "initialized",
            "collections": result,
        })
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"RAG init error: {e}")


@app.get("/rag/status")
async def rag_status_endpoint():
    """Return RAG knowledge base status."""
    try:
        from rag.retriever import get_status
        return JSONResponse(get_status())
    except Exception as e:
        return JSONResponse({"initialized": False, "error": str(e)})


@app.get("/validate")
async def validate_endpoint():
    """Return the validation result from the last /generate call."""
    vr = _last_parsed.get("validation")
    if vr is None:
        raise HTTPException(
            status_code=400,
            detail="No validation result. Call /generate first.",
        )
    return JSONResponse(vr)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
