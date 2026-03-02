from fastapi import FastAPI, UploadFile, File, Query, HTTPException
from fastapi.staticfiles import StaticFiles
from pathlib import Path
import sys

from .har_reader import load_har_from_bytes, normalize_entries
from .analytics import build_summary, filter_entries, aggregate_endpoints
from .errors import HarError

app = FastAPI(title="HAR Visualizer", version="0.1.0")

STATE = {
    "entries": [],
    "summary": None,
    "safe_mode": True,
    "loaded_name": None,
}

def resource_path(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return str(Path(base) / rel)
    return str(Path(__file__).resolve().parent.parent / rel)

@app.get("/api/health")
def health():
    return {"ok": True, "loaded": STATE["loaded_name"], "count": len(STATE["entries"])}

@app.post("/api/load")
async def load_har(file: UploadFile = File(...), safe_mode: bool = Query(True)):
    data = await file.read()

    try:
        har = load_har_from_bytes(data)
        entries = normalize_entries(har, safe_mode=safe_mode)
        summary = build_summary(entries)
    except HarError as e:
        return {"ok": False, "error": str(e)}
    except Exception as e:
        return {"ok": False, "error": f"Unexpected error: {e}"}

    STATE["entries"] = entries
    STATE["summary"] = summary
    STATE["safe_mode"] = bool(safe_mode)
    STATE["loaded_name"] = file.filename

    return {"ok": True, "filename": file.filename, "count": len(entries), "safe_mode": STATE["safe_mode"]}

@app.get("/api/summary")
def summary():
    return {"ok": True, "filename": STATE["loaded_name"], "safe_mode": STATE["safe_mode"], "summary": STATE["summary"]}

@app.get("/api/entries")
def entries(
    # filters (same as UI)
    search: str | None = None,
    host: str | None = None,
    method: str | None = None,
    typ: str | None = None,
    status_min: int | None = None,
    status_max: int | None = None,
    min_ms: float | None = None,
    only_errors: bool = False,

    # sorting
    sort: str | None = Query("started", description="started|duration|status|size"),
    desc: bool = True,

    # pagination
    limit: int = Query(5000, ge=1, le=20000),
    offset: int = Query(0, ge=0),
):
    if not STATE["entries"]:
        return {"ok": True, "count": 0, "offset": offset, "limit": limit, "rows": []}

    filtered = list(filter_entries(
        STATE["entries"],
        search=search,
        host=host,
        method=method,
        typ=typ,
        status_min=status_min,
        status_max=status_max,
        min_ms=min_ms,
        only_errors=only_errors,
    ))

    s = (sort or "started").lower().strip()
    reverse = bool(desc)

    def k_started(e): return int(e.get("started_ms") or 0)
    def k_duration(e): return float(e.get("duration_ms") or 0.0)
    def k_status(e): return int(e.get("status") or 0)
    def k_size(e):
        v = e.get("size")
        return int(v) if isinstance(v, int) else -1

    key_map = {
        "started": k_started,
        "duration": k_duration,
        "status": k_status,
        "size": k_size,
    }
    filtered.sort(key=key_map.get(s, k_started), reverse=reverse)

    page = filtered[offset: offset + limit]

    rows = [{
        "id": e["id"],
        "startedDateTime": e.get("startedDateTime"),
        "method": e.get("method"),
        "host": e.get("host"),
        "path": e.get("path"),
        "status": e.get("status"),
        "type": e.get("type"),
        "duration_ms": e.get("duration_ms"),
        "size": e.get("size"),
    } for e in page]

    return {"ok": True, "count": len(filtered), "offset": offset, "limit": limit, "rows": rows}

@app.get("/api/entry/{entry_id}")
def entry_detail(entry_id: int):
    if entry_id < 0 or entry_id >= len(STATE["entries"]):
        raise HTTPException(status_code=404, detail="Not found")
    return {"ok": True, "entry": STATE["entries"][entry_id]}

@app.get("/api/endpoints")
def endpoints(
    search: str | None = None,
    host: str | None = None,
    method: str | None = None,
    status_min: int | None = None,
    min_ms: float | None = None,
    only_errors: bool = False,
    sort: str | None = Query("error_rate", description="error_rate|count|avg|p95|max"),
    desc: bool = True,
    limit: int = Query(2000, ge=1, le=20000),
):
    if not STATE["entries"]:
        return {"ok": True, "count": 0, "rows": []}

    filtered = list(filter_entries(
        STATE["entries"],
        search=search,
        host=host,
        method=method,
        status_min=status_min,
        min_ms=min_ms,
        only_errors=only_errors
    ))
    rows = aggregate_endpoints(filtered)

    key_map = {
        "error_rate": lambda r: float(r.get("error_rate") or 0),
        "count": lambda r: int(r.get("count") or 0),
        "avg": lambda r: int(r.get("avg_ms") or 0),
        "p95": lambda r: int(r.get("p95_ms") or 0),
        "max": lambda r: int(r.get("max_ms") or 0),
    }
    key = key_map.get((sort or "error_rate").lower(), key_map["error_rate"])
    rows.sort(key=key, reverse=bool(desc))

    return {"ok": True, "count": len(rows), "rows": rows[:limit]}

@app.get("/api/curl/{entry_id}")
def curl_cmd(entry_id: int):
    if entry_id < 0 or entry_id >= len(STATE["entries"]):
        raise HTTPException(status_code=404, detail="Not found")

    e = STATE["entries"][entry_id]
    if STATE["safe_mode"]:
        return {"ok": False, "error": "Disable safe mode to generate a full cURL (URLs/headers may be masked)."}

    method = e.get("method") or "GET"
    url = e.get("raw_url") or e.get("url") or ""
    headers = (e.get("request") or {}).get("headers") or []

    # build curl with safe-ish headers
    parts = [f'curl -X {method} "{url}"']
    for h in headers:
        name = (h.get("name") or "").strip()
        value = (h.get("value") or "")
        if not name:
            continue
        if value == "REDACTED":
            continue
        parts.append(f'-H "{name}: {value}"')

    cmd = " \\\n  ".join(parts)
    return {"ok": True, "curl": cmd}

web_dir = resource_path("web")
app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")