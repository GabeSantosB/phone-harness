"""Session-scoped loopback API for the repo's terminal helpers."""
import asyncio
import contextlib
import json
import os
from pathlib import Path
import re
import secrets
import tempfile

from aiohttp import web

from phone_ops import OPS


class Access:
    def __init__(self, phone, state_dir=None, *, busy=lambda: False, notify=lambda: None):
        self.phone = phone
        self.busy, self.notify = busy, notify
        self.writing = False
        self.file = (state_dir or Path(os.environ.get("LOCALAPPDATA", Path.home())) /
                     "phone-harness") / "wireless-session.json"
        self.runner = self.inflight = self.endpoint = None

    async def enable(self, session_id=None):
        if self.endpoint:
            return
        session = session_id or secrets.token_hex(12)
        if not re.fullmatch(r"[0-9a-f]{24}", session):
            raise ValueError("Invalid local session ID.")
        prefix = "/sessions/" + session
        app = web.Application(client_max_size=16384)
        app.router.add_get(prefix + "/ops", self.handle)
        app.router.add_post(prefix + "/op", self.handle)
        self.runner = web.AppRunner(app, access_log=None, shutdown_timeout=2)
        try:
            await self.runner.setup()
            await web.TCPSite(self.runner, "127.0.0.1", 0).start()
            self.endpoint = dict(id=session, port=self.runner.addresses[0][1],
                                 token=secrets.token_urlsafe(32))
            self.file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile("w", dir=self.file.parent, delete=False) as f:
                json.dump(self.endpoint, f)
            try:
                os.replace(f.name, self.file)
            finally:
                Path(f.name).unlink(missing_ok=True)
        except BaseException:
            await self.close()
            raise

    async def close(self):
        endpoint, self.endpoint = self.endpoint, None
        if self.inflight:
            self.inflight.cancel()
            await asyncio.gather(self.inflight, return_exceptions=True)
        if endpoint:
            with contextlib.suppress(OSError, ValueError):
                if json.loads(self.file.read_text()) == endpoint:
                    self.file.unlink()
        if self.runner:
            await self.runner.cleanup()
            self.runner = None

    async def handle(self, request):
        endpoint = self.endpoint
        if (not endpoint or request.remote != "127.0.0.1" or "Origin" in request.headers
                or request.host != "127.0.0.1:" + str(endpoint["port"])
                or not secrets.compare_digest(request.headers.get("Authorization","").encode(),
                                              ("Bearer "+endpoint["token"]).encode())):
            return web.json_response({"error":"Access denied."}, status=403)
        if request.method == "GET":
            return web.json_response({"ops":OPS})
        try:
            body = await request.json()
            op, kw = body["op"], body["kw"]
            if op not in OPS or not isinstance(kw, dict):
                raise ValueError("Unknown phone operation.")
            writing = not op.startswith(("screen.", "session."))
            if self.inflight or (writing and self.busy()) or endpoint is not self.endpoint:
                return web.json_response({"error":"Phone is busy or access ended."},status=409)
            self.writing = writing
            self.notify()
            self.inflight = asyncio.create_task(self.phone.op(op, **kw))
            try:
                value = await self.inflight
            finally:
                self.inflight = None
                self.writing = False
                self.notify()
            return web.json_response({"result":value},headers={"Cache-Control":"no-store"})
        except (KeyError, TypeError, ValueError, RuntimeError, OSError) as exc:
            return web.json_response({"error":str(exc)}, status=400)
