"""The web server: the page at / and the live connection at /ws."""

import asyncio
import json
import logging
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from server.commands import parse_command, read_ref
from server.live import Client, LiveMarket

log = logging.getLogger("market")

WEB_FOLDER = Path(__file__).resolve().parent.parent / "web"

# Windows can have a wrong type for .js in its registry, and browsers then refuse to run it.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("text/css", ".css")


class FreshStaticFiles(StaticFiles):
    """Static files that the browser never keeps, so edits show up on reload."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-store"
        return response


def is_local_origin(origin, port):
    """
    True if a page from our own address opened the connection.

    Any website can try to connect to 127.0.0.1 from the user's browser. The browser always
    adds the Origin header, so this keeps other sites out. Programs without a browser send none.
    """
    if origin is None:
        return True
    try:
        parts = urlsplit(origin)
        origin_port = parts.port or 80
    except ValueError:
        return False
    return parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost") and origin_port == port


def create_app(cfg, engine_factory=None, mode=None, seed=None, port=None, web_folder=WEB_FOLDER):
    if engine_factory is None:
        from simulation.engine import SimulationEngine as engine_factory
    port = port or cfg.SERVER_PORT
    live = LiveMarket(cfg, engine_factory, mode=mode, seed=seed)

    @asynccontextmanager
    async def lifespan(app):
        await live.start()
        task = asyncio.create_task(live.run_forever())
        yield
        task.cancel()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.live = live

    @app.websocket("/ws")
    async def websocket_endpoint(socket: WebSocket):
        if not is_local_origin(socket.headers.get("origin"), port):
            await socket.close(code=1008)
            return
        await socket.accept()
        client = Client()
        client.wake.set()
        live.clients.add(client)
        # Sending and receiving run side by side. When either ends, the browser is gone.
        tasks = [
            asyncio.create_task(send_updates(socket, live, client)),
            asyncio.create_task(receive_commands(socket, live, client)),
        ]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            live.clients.discard(client)
            for task in tasks:
                task.cancel()
            await asyncio.wait(tasks)
        for task in tasks:
            if not task.cancelled() and task.exception():
                log.error("A browser connection failed", exc_info=task.exception())
        try:
            await socket.close()
        except RuntimeError:
            pass    # already closed

    app.mount("/", FreshStaticFiles(directory=web_folder, html=True, check_dir=False))
    return app


async def send_updates(socket, live, client):
    """The only place that sends to this browser, so messages never mix."""
    try:
        while True:
            await client.wake.wait()
            client.wake.clear()
            while client.answers:
                await socket.send_text(json.dumps(client.answers.popleft()))
            if client.frame_due:
                client.frame_due = False
                await socket.send_text(json.dumps(live.next_message(client), separators=(",", ":")))
    except WebSocketDisconnect:
        pass


async def receive_commands(socket, live, client):
    while True:
        message = await socket.receive()
        if message["type"] == "websocket.disconnect":
            return
        ref = read_ref(message.get("text"))
        try:
            live.execute(parse_command(message.get("text"), live.cfg))
            if ref is not None:
                client.add_done(ref)
        except ValueError as error:
            client.add_error(str(error), ref)
        except Exception:
            log.exception("A command failed")
            client.add_error("Something went wrong with that command. The market is still running.", ref)
