# app/launcher.py
import os
import socket
import threading
import time
import webbrowser

import uvicorn


def _pick_free_port() -> int:
    """
    Pick an available localhost port (best-effort).
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def main():
    # IMPORTANT for PyInstaller:
    # Avoid uvicorn.run("app.main:app", ...) which relies on dynamic import from string.
    # Instead import the FastAPI app object directly.
    from app.main import app as fastapi_app

    host = "127.0.0.1"
    port = _pick_free_port()

    url = f"http://{host}:{port}"
    print(f"[HAR Visualizer] Starting server on {url}")

    # Open the browser shortly after startup (non-blocking)
    def _open_browser():
        time.sleep(0.8)
        try:
            webbrowser.open(url)
        except Exception:
            pass

    threading.Thread(target=_open_browser, daemon=True).start()

    # Run Uvicorn with the app object (no dynamic import)
    uvicorn.run(
        fastapi_app,
        host=host,
        port=port,
        log_level="info",
        access_log=False,
    )


if __name__ == "__main__":
    main()
