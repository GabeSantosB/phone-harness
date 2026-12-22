"""One optional Bluetooth input target for one local mirror."""
import asyncio
import contextlib
import secrets
import time

from live import LiveSession
from phone_ops import Phone
from reports import HOME, connected


class Controls:
    def __init__(self, screen, ws, make_device, notice):
        self.screen, self.ws, self.make_device = screen, ws, make_device
        self.notice = notice
        self.ready = asyncio.Event()
        self.lock = asyncio.Lock()
        self.device = self.live = self.monitor = None
        self.state = self.grant = self.size = None
        self.last_input = 0

    async def __aenter__(self):
        if self.make_device:
            self.monitor = asyncio.create_task(self.run())
        return self

    async def __aexit__(self, *args):
        if self.monitor:
            self.monitor.cancel()
            await asyncio.gather(self.monitor, return_exceptions=True)
        await self.disarm()
        if self.device:
            with contextlib.suppress(Exception):
                self.device.stop()

    async def disarm(self):
        self.ready.clear()
        if self.grant:
            self.grant = self.size = None
            self.notice("Input released.")
        if self.live:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self.live.release(), 1)

    def status(self):
        if not self.live:
            return self.state or "starting"
        try:
            if not connected(self.device):
                return "waiting"
            if not self.live.phone.touch.subscribed():
                return "touch"
        except Exception:
            return "changed"
        if not self.screen.usable():
            return "video"
        frame = self.screen.frame
        return "ready" if frame.width < frame.height else "portrait"

    def dimensions(self):
        frame = self.screen.frame
        return (frame.width, frame.height) if frame else None

    async def update(self, state):
        if state != self.state:
            if state == "ready":
                self.notice("Bluetooth touch and video ready.")
            elif state in ("waiting", "unavailable", "touch", "changed"):
                self.notice("Bluetooth " + state + ".")
        self.state = state
        if not self.ws.closed:
            await self.ws.send_json({"control": state, "grant": self.grant})

    async def run(self):
        try:
            self.device = self.make_device(touch=True, home=True)
            await self.device.create()
            await self.device.advertise()
            self.live = LiveSession(Phone(self.device, self.screen), self.ready, lambda: False)
        except Exception:
            await self.update("unavailable")
            return
        while not self.ws.closed:
            async with self.lock:
                status = self.status()
                expired = self.live.busy and time.monotonic() - self.last_input > 5
                if (status != self.state or expired or
                        (self.grant and self.size != self.dimensions())):
                    await self.disarm()
                    await self.update(status)
            await asyncio.sleep(.2)

    async def press_home(self):
        if self.live.busy:
            raise ValueError("Cannot press Home during a touch.")
        # Older pairings may have subscribed only to keyboard and touch.
        # Choose once: retrying an uncertain press could open the app switcher.
        if self.device.active_id not in self.device.clients().get(HOME, {}):
            await self.live.phone.op("nav.home")  # Command+H
            return
        try:
            await self.device.send(HOME, b"\x01")
            await asyncio.sleep(.06)
        finally:
            await self.device.send(HOME, b"\x00")

    async def handle(self, event, displayed):
        # Each activation is scoped to this stream, this size and the original
        # BLE peer. No buffered input survives a release or a new connection.
        async with self.lock:
            kind = event.get("type")
            status = self.status()
            if kind == "release":
                await self.disarm()
                await self.update(status)
                return
            if kind == "enable":
                await self.disarm()
                if (displayed and status == "ready" and self.state == "ready"
                        and (event.get("width"), event.get("height")) == self.dimensions()):
                    self.size = self.dimensions()
                    self.grant = secrets.token_hex(12)
                    self.ready.set()
                    self.notice("Input enabled.")
                await self.update(status)
                return
            if not self.grant or event.get("grant") != self.grant:
                return
            if not displayed or status != "ready" or self.size != self.dimensions():
                await self.disarm()
                await self.update(status)
                return
            try:
                action = self.press_home() if kind == "home" else self.live.input(event)
                await asyncio.wait_for(action, 2)
            except Exception:
                await self.disarm()
                await self.update(self.status())
                return
            self.last_input = time.monotonic()
            await self.ws.send_json({"ack": self.grant})
