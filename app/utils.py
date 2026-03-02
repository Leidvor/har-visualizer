import re
from urllib.parse import urlsplit

TOKENISH_RE = re.compile(r"(token|authorization|bearer|apikey|api_key|key|secret|session|jwt)", re.IGNORECASE)

def split_url(url: str):
    try:
        parts = urlsplit(url)
        host = parts.netloc or ""
        path = parts.path or "/"
        query = parts.query or ""
        return host, path, query
    except Exception:
        return "", url, ""

def guess_type(mime: str, url: str) -> str:
    mime = (mime or "").lower()
    u = (url or "").lower()

    if "application/json" in mime:
        return "json"
    if "text/html" in mime:
        return "document"
    if "javascript" in mime or u.endswith(".js"):
        return "script"
    if "css" in mime or u.endswith(".css"):
        return "stylesheet"
    if mime.startswith("image/"):
        return "image"
    if "font" in mime or any(u.endswith(x) for x in [".woff", ".woff2", ".ttf", ".otf"]):
        return "font"
    if "xml" in mime:
        return "xml"
    if "text/plain" in mime:
        return "text"
    return "other"

def safe_mask_headers(headers: list[dict], enabled: bool) -> list[dict]:
    if not enabled:
        return headers or []
    out = []
    for h in headers or []:
        name = (h.get("name") or "")
        value = (h.get("value") or "")
        if TOKENISH_RE.search(name):
            value = "REDACTED"
        out.append({"name": name, "value": value})
    return out