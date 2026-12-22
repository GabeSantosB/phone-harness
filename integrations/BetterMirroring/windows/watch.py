"""One loopback-only iPhone preview with optional Bluetooth input. No recording."""
import asyncio
import contextlib
from functools import partial
import json
import logging
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys

from aiohttp import WSMsgType, web

import airplay
from live import Video
from controls import Controls
from windows_preview_audio import PreviewReceiver

HERE = Path(__file__).resolve().parent


def notice(message):
    # Only lifecycle events and opt-in numeric counters. The receiver prints a pairing code
    # to stdout, so keep its output separate from all launcher diagnostics.
    if sys.stderr:
        print(message, file=sys.stderr, flush=True)


class PreviewScreen(airplay.Screen):
    audio_packets = 0

    def count_audio(self):
        self.audio_packets += 1


async def receive_preview(screen, ready):
    factory = partial(PreviewReceiver, notice=notice, count_packet=screen.count_audio)
    await airplay.serve(screen, ready, receiver_factory=factory)


class Watch:
    def __init__(self, receive=receive_preview, make_device=None):
        self.receive = receive
        self.make_device = make_device
        self.stats = os.environ.get("PHONE_HARNESS_PREVIEW_STATS") == "1"
        self.ticket = secrets.token_urlsafe(32)
        self.host = ""
        self.viewer = None
        self.closed = asyncio.Event()
        self.close_timer = None

    async def start(self):
        app = web.Application(client_max_size=1024)
        app.router.add_get("/", self.page)
        app.router.add_get("/watch.js", self.page)
        app.router.add_get("/video", self.channel)
        self.runner = web.AppRunner(app, access_log=None, shutdown_timeout=4)
        await self.runner.setup()
        await web.TCPSite(self.runner, "127.0.0.1", 0).start()
        self.host = "127.0.0.1:" + str(self.runner.addresses[0][1])
        self.close_timer = asyncio.get_running_loop().call_later(45, self.closed.set)
        return "http://" + self.host + "/#" + self.ticket

    async def page(self, req):
        if req.host != self.host:
            raise web.HTTPForbidden()
        script = req.path == "/watch.js"
        return web.Response(
            body=(HERE / ("watch.js" if script else "index.html")).read_bytes(),
            content_type="text/javascript" if script else "text/html", charset="utf-8",
            headers={
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'none'; script-src 'self'; "
                    "style-src 'unsafe-inline'; img-src data:; base-uri 'none'; "
                    "frame-ancestors 'none'; form-action 'none'; connect-src ws://" + self.host,
            },
        )

    async def preview(self, ws, screen):
        async def ready(source, name, pin):
            video = Video(source)
            source.forward = video.forward
            try:
                await ws.send_json({"state": "ready", "name": name, "pin": pin,
                                    "stats": self.stats, "pc": socket.gethostname().split(".")[0]})
                notice("Screen Mirroring ready.")
                await video.send(ws)
            finally:
                source.forward = None

        try:
            await self.receive(screen, ready)
            return "ended" if screen.count else "timeout"
        except OSError:
            return "unavailable"
        except Exception:
            return "failed"
        finally:
            screen.close()

    async def stream(self, ws):
        screen = PreviewScreen()
        await ws.send_json({"state": "starting"})
        async with Controls(screen, ws, self.make_device, notice) as controls:
            feed = asyncio.create_task(self.preview(ws, screen))
            reader = asyncio.create_task(ws.receive())
            shown = False
            try:
                while not feed.done():
                    await asyncio.wait([reader, feed], return_when=asyncio.FIRST_COMPLETED)
                    if feed.done():
                        break
                    msg = reader.result()
                    if msg.type != WSMsgType.TEXT:
                        return None
                    if msg.data == "displayed":
                        if not shown:
                            notice("Chrome displayed the first frame.")
                            shown = True
                    elif msg.data == "fitted":
                        notice("Window fitted.")
                    else:
                        event = json.loads(msg.data)
                        if not isinstance(event, dict):
                            return None
                        if self.stats and event.get("type") == "stats":
                            drawn, errors = event.get("drawn"), event.get("errors")
                            if not all(type(n) is int and 0 <= n < 2**31 for n in (drawn, errors)):
                                return None
                            notice(f"Preview frames decoded={screen.count} drawn={drawn} "
                                   f"receiver_errors={screen.errors} browser_errors={errors} "
                                   f"audio_packets={screen.audio_packets}")
                        elif event.get("type") in ("enable", "release", "touch", "key", "home"):
                            await controls.handle(event, shown)
                        else:
                            return None
                    reader = asyncio.create_task(ws.receive())
                return feed.result()
            finally:
                reader.cancel()
                feed.cancel()
                await asyncio.gather(reader, feed, return_exceptions=True)

    async def channel(self, req):
        if req.host != self.host or req.headers.get("Origin") != "http://" + self.host:
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(heartbeat=12, max_msg_size=256, compress=False)
        await ws.prepare(req)
        try:
            auth = await ws.receive(timeout=5)
        except asyncio.TimeoutError:
            await ws.close()
            return ws
        if (auth.type != WSMsgType.TEXT or not secrets.compare_digest(
                auth.data.encode(), self.ticket.encode()) or self.viewer is not None):
            await ws.close(code=1008)
            return ws
        self.close_timer.cancel()
        self.viewer = ws
        notice("Local browser connected.")
        try:
            while not ws.closed:
                state = await self.stream(ws)
                if state is None or ws.closed:
                    break
                notice("Preview stopped: " + state)
                await ws.send_json({"state": state})
                # A finished receiver stays off until the user requests another session.
                async with asyncio.timeout(600):
                    async for msg in ws:
                        if msg.type == WSMsgType.TEXT and msg.data == "retry":
                            break
        except (ConnectionError, asyncio.TimeoutError, ValueError):
            pass
        finally:
            self.viewer = None
            self.close_timer = asyncio.get_running_loop().call_later(3, self.closed.set)
            await ws.close()
        return ws

    async def stop(self):
        self.close_timer.cancel()
        if self.viewer:
            await self.viewer.close()
        await self.runner.cleanup()


def chrome_path():
    for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if key in os.environ:
            candidate = Path(os.environ[key]) / "Google" / "Chrome" / "Application" / "chrome.exe"
            if candidate.is_file():
                return str(candidate)
    raise FileNotFoundError("Google Chrome is required for this preview.")


async def preview():
    """Run in the receiver process, without publishing a CLI session."""
    previous = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
            await open_window()
    finally:
        logging.disable(previous)


async def open_window():
    from windows_ble import Keyboard
    chrome = chrome_path()
    watch = Watch(make_device=Keyboard)
    url = await watch.start()
    try:
        subprocess.Popen([chrome, "--window-size=340,640", "--app=" + url],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        await watch.closed.wait()
    finally:
        await watch.stop()
