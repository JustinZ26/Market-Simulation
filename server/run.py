"""Starts the web server and opens the browser."""

import logging
import socket
import webbrowser

import uvicorn

from server.app import WEB_FOLDER, create_app

MAX_MESSAGE_BYTES = 64 * 1024    # uvicorn drops anything larger before we even read it


class BrowserServer(uvicorn.Server):
    """Opens the page once the server is really ready, warm-up included."""

    url = None

    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started:
            print(f"The market is live at {self.url}  (Ctrl+C to stop)")
            if self.config.open_browser:
                webbrowser.open(self.url)


def run_server(cfg, port=None, mode=None, seed=None, open_browser=True):
    """Returns an exit code: 0 after a normal stop, 1 if the server could not start."""
    port = port or cfg.SERVER_PORT
    sock = reserve_port(cfg.SERVER_HOST, port)
    if sock is None:
        print(f"Port {port} is already in use. Maybe the simulator is still running in another window?")
        print(f"Close it, or pick another port: python main.py --port {port + 1}")
        return 1
    if not (WEB_FOLDER / "index.html").exists():
        print("Note: web/index.html is missing, so the page will be empty.")

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    config = uvicorn.Config(
        create_app(cfg, mode=mode, seed=seed, port=port),
        log_level="warning", ws="websockets", ws_max_size=MAX_MESSAGE_BYTES,
        timeout_graceful_shutdown=2,
    )
    config.open_browser = open_browser
    server = BrowserServer(config)
    server.url = f"http://{cfg.SERVER_HOST}:{port}"
    print("Warming up the market...")
    try:
        server.run(sockets=[sock])
    except KeyboardInterrupt:
        pass
    finally:
        sock.close()
    return 0 if server.started else 1


def reserve_port(host, port):
    """Take the port now, so a busy one gives a clear message instead of a long error."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        # On Windows, two programs could otherwise share one port.
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        sock.bind((host, port))
    except OSError:
        sock.close()
        return None
    return sock
