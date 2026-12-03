"""Start Study Buddy on the first free port and open the browser."""
import socket
import threading
import time
import webbrowser


def free_port(start: int = 8000, end: int = 8020) -> int:
    for port in range(start, end + 1):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise SystemExit("No free port found between 8000 and 8020. Close other apps and try again.")


def main() -> None:
    import uvicorn

    port = free_port()
    url = f"http://127.0.0.1:{port}"

    def open_when_ready() -> None:
        for _ in range(60):
            try:
                socket.create_connection(("127.0.0.1", port), 0.3).close()
                break
            except OSError:
                time.sleep(0.25)
        webbrowser.open(url)

    threading.Thread(target=open_when_ready, daemon=True).start()
    print(f"\nStudy Buddy is running at {url}\nPress Ctrl+C in this window to stop it.\n")
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
