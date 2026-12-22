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
import time

from aiohttp import WSMsgType, web

import airplay
from live import Video
from controls import Controls
from windows_preview_audio import PUBLISH_TIMEOUT, WITHDRAW_TIMEOUT, PreviewReceiver

HERE = Path(__file__).resolve().parent
LOG_LIMIT = 64 * 1024
SHUTDOWN_TIMEOUT = PUBLISH_TIMEOUT + WITHDRAW_TIMEOUT + 2


def notice(message):
    # Only lifecycle events and opt-in numeric counters. The receiver prints a pairing code
    # to stdout, so keep its output separate from all launcher diagnostics.
    if sys.stderr:
        print(message, file=sys.stderr, flush=True)


class PreviewScreen(airplay.Screen):
    def __init__(self):
        super().__init__()
        self.started = time.monotonic()
        self.published = asyncio.Event()
        self.audio_packets = 0
        self.end_reason = None

    def close(self, reason=None):
        if not self.ended.is_set() and reason in ("control_lost", "video_lost"):
            self.end_reason = reason
        super().close(reason)

    def count_audio(self):
        self.audio_packets += 1


async def receive_preview(screen, ready):
    async def published(source, name, pin):
        # airplay.serve's two-second startup wait doesn't guarantee Bonjour
        # registration. Never show the receiver and PIN before it succeeds.
        await screen.published.wait()
        await ready(source, name, pin)

    factory = partial(PreviewReceiver, notice=notice, count_packet=screen.count_audio,
                      published=screen.published)
    await airplay.serve(screen, published, receiver_factory=factory, session_timeout=None)


def preferences(data):
    # Ignore the retired audio option in old settings files and window messages.
    if isinstance(data, dict) and data.get("theme") in ("system", "light", "dark"):
        return {"theme": data["theme"]}
    raise ValueError("Invalid preview preferences")


class Watch:
    def __init__(self, receive=receive_preview, make_device=None, preferences_path=None, log_path=None):
        self.receive = receive
        self.make_device = make_device
        self.log_path = log_path
        # The window uses a new loopback port on each launch. Persist only
        # the theme, never a ticket, pairing code or device name.
        self.preferences_path = preferences_path
        self.options = {"theme": "system"}
        if preferences_path:
            with contextlib.suppress(OSError, ValueError):
                saved = json.loads(preferences_path.read_text(encoding="utf-8"))
                self.options = preferences(saved)
        self.stats = os.environ.get("PHONE_HARNESS_PREVIEW_STATS") == "1"
        self.ticket = secrets.token_urlsafe(32)
        self.host = ""
        self.viewer = None
        self.closed = asyncio.Event()
        self.close_timer = None

    def record(self, event, screen=None):
        # Fixed lifecycle labels and numeric counters only. Never log raw
        # requests, exception messages, connection details or media.
        if not self.log_path:
            return
        line = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + event
        if screen:
            elapsed = time.monotonic() - screen.started
            line += (f" seconds={elapsed:.1f} frames={screen.count}"
                     f" errors={screen.errors} packets={screen.audio_packets}")
        with contextlib.suppress(OSError):
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            if self.log_path.exists() and self.log_path.stat().st_size >= LOG_LIMIT:
                self.log_path.replace(self.log_path.with_suffix(".log.1"))
            with self.log_path.open("a", encoding="utf-8") as out:
                out.write(line + "\n")

    async def configure(self, ws, event):
        self.options = preferences(event)
        if self.preferences_path:
            try:
                self.preferences_path.parent.mkdir(parents=True, exist_ok=True)
                self.preferences_path.write_text(json.dumps(self.options), encoding="utf-8")
            except OSError:
                await ws.send_json({"unsaved": True})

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
                await ws.send_json({"state": "ready", "name": name, "pin": pin, "stats": self.stats})
                self.record("receiver_ready", screen)
                notice("Screen Mirroring ready.")
                await video.send(ws)
            finally:
                source.forward = None

        try:
            await self.receive(screen, ready)
            if screen.end_reason:
                return screen.end_reason
            return "disconnected" if screen.count else "no_video"
        except TimeoutError:
            return "startup_timeout"
        except OSError:
            return "unavailable"
        except Exception:
            return "failed"
        finally:
            screen.close()

    async def stream(self, ws):
        screen = PreviewScreen()
        self.record("start_mute", screen)
        await ws.send_json({"state": "starting"})
        async with Controls(screen, ws, self.make_device, notice) as controls:
            feed = asyncio.create_task(self.preview(ws, screen))
            reader = asyncio.create_task(ws.receive())
            ended = asyncio.create_task(screen.ended.wait())
            shown = False
            try:
                while not feed.done():
                    await asyncio.wait([reader, feed, ended], return_when=asyncio.FIRST_COMPLETED)
                    if screen.ended.is_set() or feed.done():
                        break
                    msg = reader.result()
                    if msg.type != WSMsgType.TEXT:
                        return None
                    if msg.data == "stop":
                        self.record("stop_requested", screen)
                        return "ended"
                    if msg.data == "displayed":
                        if not shown:
                            notice("Chrome displayed the first frame.")
                            self.record("frame_displayed", screen)
                            shown = True
                    elif msg.data == "stale":
                        if shown:
                            self.record("video_stale", screen)
                            shown = False
                            await controls.handle({"type": "release"}, False)
                    elif msg.data == "fitted":
                        notice("Window fitted.")
                    else:
                        event = json.loads(msg.data)
                        if not isinstance(event, dict):
                            return None
                        if event.get("type") == "preferences":
                            await self.configure(ws, event)
                        elif self.stats and event.get("type") == "stats":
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
                if not feed.done():
                    # Drop input and clear the picture before a slow network
                    # cleanup. Start Again is offered only after teardown.
                    self.record("receiver_stopping", screen)
                    await ws.send_json({"state": "stopping"})
            finally:
                reader.cancel()
                ended.cancel()
                if not feed.done() and not screen.ended.is_set():
                    feed.cancel()
                async with controls.lock:
                    await controls.disarm()
                await asyncio.gather(reader, ended, return_exceptions=True)
                if not feed.done():
                    await asyncio.wait([feed], timeout=SHUTDOWN_TIMEOUT)
                if not feed.done():
                    self.record("shutdown_timeout", screen)
                    feed.cancel()
                    # Don't start a second receiver over a stuck one.
                    await ws.close()
            if not feed.done() or feed.cancelled():
                return None
            result = feed.result()
            self.record(result, screen)
            return result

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
        self.record("window_connected")
        try:
            await ws.send_json({"state": "idle", "pc": socket.gethostname().split(".")[0],
                                **self.options})
            # An idle window owns no AirPlay listener or Bluetooth device.
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    break
                if msg.data == "start":
                    state = await self.stream(ws)
                    if state is None or ws.closed:
                        break
                    notice("Preview stopped: " + state)
                    self.record("session_closed")
                    await ws.send_json({"state": state})
                elif msg.data.startswith("{"):
                    # Ignore late input from the previous session.
                    event = json.loads(msg.data)
                    if isinstance(event, dict) and event.get("type") == "preferences":
                        await self.configure(ws, event)
        except (ConnectionError, asyncio.TimeoutError, ValueError):
            self.record("window_connection_error")
        finally:
            if isinstance(ws.exception(), TimeoutError):
                self.record("window_timeout")
            else:
                self.record("window_disconnected")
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
    settings = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "phone-harness" / "BetterMirroring.json"
    watch = Watch(make_device=Keyboard, preferences_path=settings, log_path=settings.with_name("preview.log"))
    watch.record("app_start")
    url = await watch.start()
    try:
        subprocess.Popen([chrome, "--window-size=430,880", "--app=" + url],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        await watch.closed.wait()
    finally:
        await watch.stop()
        watch.record("app_exit")
