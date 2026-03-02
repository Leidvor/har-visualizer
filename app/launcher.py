import socket
import threading
import webbrowser
import time
import uvicorn

def pick_free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port

def open_browser_when_ready(port: int):
    # petite attente + open
    time.sleep(0.8)
    webbrowser.open(f"http://127.0.0.1:{port}", new=1)

def main():
    port = 6441
    threading.Thread(target=open_browser_when_ready, args=(port,), daemon=True).start()
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, log_level="info")

if __name__ == "__main__":
    main()