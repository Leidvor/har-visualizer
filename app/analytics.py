from collections import Counter, defaultdict
from math import floor

def _bucket(status: int) -> str:
    if status >= 500: return "5xx"
    if status >= 400: return "4xx"
    if status >= 300: return "3xx"
    if status >= 200: return "2xx"
    if status > 0: return "1xx"
    return "0xx"

def _percentile(sorted_vals: list[float], p: float) -> float:
    """
    Percentile linear interpolation on sorted list.
    """
    if not sorted_vals:
        return 0.0
    if p <= 0:
        return float(sorted_vals[0])
    if p >= 100:
        return float(sorted_vals[-1])

    k = (len(sorted_vals) - 1) * (p / 100.0)
    f = floor(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return float(sorted_vals[f])

    d0 = sorted_vals[f] * (c - k)
    d1 = sorted_vals[c] * (k - f)
    return float(d0 + d1)

def build_summary(entries: list[dict]) -> dict:
    if not entries:
        return {
            "count": 0,
            "duration_total_ms": 0,
            "status_buckets": {},
            "top_hosts": [],
            "type_counts": {},
            "latency": {"avg": 0, "p50": 0, "p95": 0, "p99": 0, "max": 0},
        }

    start = min(e["started_ms"] for e in entries)
    end = max(e["started_ms"] + (e.get("duration_ms") or 0) for e in entries)
    duration_total_ms = max(0, end - start)

    status_buckets = Counter(_bucket(int(e.get("status") or 0)) for e in entries)
    host_counts = Counter((e.get("host") or "") for e in entries)
    type_counts = Counter((e.get("type") or "other") for e in entries)

    durs = sorted([float(e.get("duration_ms") or 0.0) for e in entries])
    avg = sum(durs) / len(durs) if durs else 0.0

    return {
        "count": len(entries),
        "duration_total_ms": int(duration_total_ms),
        "status_buckets": dict(status_buckets),
        "top_hosts": [{"host": h, "count": c} for h, c in host_counts.most_common(10)],
        "type_counts": dict(type_counts),
        "latency": {
            "avg": int(avg),
            "p50": int(_percentile(durs, 50)),
            "p95": int(_percentile(durs, 95)),
            "p99": int(_percentile(durs, 99)),
            "max": int(durs[-1] if durs else 0),
        }
    }

def filter_entries(
    entries: list[dict],
    search: str | None = None,
    host: str | None = None,
    method: str | None = None,
    typ: str | None = None,
    status_min: int | None = None,
    status_max: int | None = None,
    min_ms: float | None = None,
    only_errors: bool = False,
):
    s = (search or "").lower().strip()
    h = (host or "").lower().strip()
    m = (method or "").upper().strip()
    t = (typ or "").lower().strip()

    for e in entries:
        st = int(e.get("status") or 0)
        dur = float(e.get("duration_ms") or 0)

        if only_errors and st < 400:
            continue
        if h and (e.get("host") or "").lower() != h:
            continue
        if m and (e.get("method") or "").upper() != m:
            continue
        if t and (e.get("type") or "").lower() != t:
            continue
        if status_min is not None and st < status_min:
            continue
        if status_max is not None and st > status_max:
            continue
        if min_ms is not None and dur < min_ms:
            continue
        if s:
            hay = f'{e.get("method","")} {e.get("host","")} {e.get("path","")} {e.get("url","")}'.lower()
            if s not in hay:
                continue

        yield e

def aggregate_endpoints(entries: list[dict]) -> list[dict]:
    """
    Group by (method, host, path). Compute count/errors/error_rate/avg/p95/max.
    """
    groups = defaultdict(list)
    for e in entries:
        key = (e.get("method") or "", e.get("host") or "", e.get("path") or "")
        groups[key].append(e)

    out = []
    for (method, host, path), items in groups.items():
        durs = sorted([float(i.get("duration_ms") or 0.0) for i in items])
        avg = sum(durs) / len(durs) if durs else 0.0
        p95 = _percentile(durs, 95)
        mx = durs[-1] if durs else 0.0

        err_count = sum(1 for i in items if int(i.get("status") or 0) >= 400)
        count = len(items)
        err_rate = (err_count / count) * 100.0 if count else 0.0

        out.append({
            "method": method,
            "host": host,
            "path": path,
            "count": count,
            "errors": err_count,
            "error_rate": round(err_rate, 2),
            "avg_ms": int(avg),
            "p95_ms": int(p95),
            "max_ms": int(mx),
        })

    return out