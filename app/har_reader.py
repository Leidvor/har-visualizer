import json
from datetime import datetime, timezone
from typing import Any

from .utils import split_url, guess_type, safe_mask_headers
from .errors import HarParseError, HarFormatError


def _parse_dt_ms(s: str) -> int | None:
    """
    Returns epoch ms or None if unparsable.
    Never throws.
    """
    if not s:
        return None
    try:
        s2 = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(s2)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)
    except Exception:
        return None


def load_har_from_bytes(data: bytes) -> dict[str, Any]:
    try:
        return json.loads(data.decode("utf-8", errors="replace"))
    except Exception as e:
        raise HarParseError(f"Invalid JSON HAR: {e}")


def normalize_entries(har: dict[str, Any], safe_mode: bool) -> list[dict[str, Any]]:
    log = har.get("log")
    if not isinstance(log, dict):
        raise HarFormatError("Missing 'log' object")

    entries = log.get("entries")
    if not isinstance(entries, list):
        raise HarFormatError("Missing 'log.entries' list")

    out: list[dict[str, Any]] = []
    base_ms: int | None = None

    for idx, e in enumerate(entries):
        try:
            req = e.get("request", {}) or {}
            res = e.get("response", {}) or {}
            timings = e.get("timings", {}) or {}

            url = req.get("url", "") or ""
            host, path, query = split_url(url)

            started = e.get("startedDateTime") or ""
            started_ms = _parse_dt_ms(started)
            if started_ms is not None:
                base_ms = started_ms if base_ms is None else min(base_ms, started_ms)

            # duration
            try:
                total_ms = float(e.get("time") or 0.0)
            except Exception:
                total_ms = 0.0

            # status/method
            try:
                status = int(res.get("status") or 0)
            except Exception:
                status = 0
            method = (req.get("method") or "").upper()

            # type
            mime = (res.get("content", {}) or {}).get("mimeType") or ""
            typ = guess_type(mime, url)

            # size: try multiple fields, tolerate missing / wrong types
            body_size = (res.get("content", {}) or {}).get("size")
            transfer_size = res.get("_transferSize")
            body_size2 = res.get("bodySize")

            size = None
            for v in (transfer_size, body_size, body_size2):
                if isinstance(v, (int, float)) and v >= 0:
                    size = int(v)
                    break

            # headers masking
            req_headers = safe_mask_headers(req.get("headers") or [], safe_mode)
            res_headers = safe_mask_headers(res.get("headers") or [], safe_mode)

            # safe url handling (keep what you already do)
            safe_url = url if not safe_mode else f"{host}{path}"

            out.append({
                "id": len(out),  # important: reindex after skipping bad entries
                "startedDateTime": started,
                "started_ms": started_ms,  # might be None for now
                "duration_ms": total_ms,
                "method": method,
                "url": safe_url,
                "raw_url": url,  # always kept to generate the curl
                "host": host,
                "path": path,
                "query": "" if safe_mode else query,
                "status": status,
                "statusText": res.get("statusText") or "",
                "type": typ,
                "mimeType": mime,
                "size": size,
                "timings": {
                    "blocked": timings.get("blocked"),
                    "dns": timings.get("dns"),
                    "connect": timings.get("connect"),
                    "ssl": timings.get("ssl"),
                    "send": timings.get("send"),
                    "wait": timings.get("wait"),
                    "receive": timings.get("receive"),
                },
                "request": {
                    "headers": req_headers,
                    "httpVersion": req.get("httpVersion") or "",
                },
                "response": {
                    "headers": res_headers,
                    "httpVersion": res.get("httpVersion") or "",
                }
            })
        except Exception:
            # Never crash on one entry
            continue

    if not out:
        raise HarFormatError("No valid entries found in HAR")

    # Fill started_ms for missing / unparsable dates
    if base_ms is None:
        # no parsable dates at all -> synthetic timeline
        t = 0
        for e in out:
            e["started_ms"] = t
            t += int(e.get("duration_ms") or 0)
    else:
        for i, e in enumerate(out):
            if e.get("started_ms") is None:
                e["started_ms"] = base_ms + i

    return out