"""Local preview smoke tests. Only synthetic media, never a real AirPlay listener."""
import asyncio
import struct
import subprocess
import tempfile
import unittest
from fractions import Fraction
from types import SimpleNamespace
from unittest.mock import patch

import aiohttp
import av
from aiohttp import WSMsgType
from watch import Watch, chrome_path
from digitizer import TOUCH, EMPTY
from reports import KEYBOARD, IDLE, key_report
from pylibairplay import Codec


class FakeKeyboard:
    def __init__(self, *, touch):
        self.touch = touch
        self.active_id = None
        self.sent = []
        self.peers = {"one"}
        self.stopped = asyncio.Event()

    async def create(self):
        pass

    async def advertise(self):
        pass

    def clients(self):
        return {KEYBOARD: self.peers, TOUCH: self.peers}

    async def send(self, rid, report):
        self.sent.append((rid, report))

    def stop(self):
        self.stopped.set()


class TestWatch(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.stop_stream = asyncio.Event()
        self.sent = asyncio.Event()
        self.seen = asyncio.Event()
        self.rx_count = 0
        self.script = ""
        self.watch = Watch(self.simulate)
        self.watch.stats = False
        original_page = self.watch.page
        async def page(req):
            response = await original_page(req)
            if req.path == "/watch.js" and self.script:
                response.body += self.script.encode()
            return response
        self.watch.page = page
        self.url = await self.watch.start()
        self.origin, self.auth = self.url.split("/#")
        self.http = aiohttp.ClientSession()

    async def asyncTearDown(self):
        await self.http.close()
        await self.watch.stop()

    async def simulate(self, screen, ready):
        self.screen = screen
        self.rx_count += 1
        # The first frame precedes browser subscription, as on a fast connection.
        frame = av.VideoFrame(270, 540, "yuv420p")
        for idx, plane in enumerate(frame.planes):
            plane.update(bytes([82 if idx == 0 else 128]) * plane.buffer_size)
        if self.direct:
            enc = av.CodecContext.create("libx264", "w")
            enc.width, enc.height = frame.width, frame.height
            enc.pix_fmt = "yuv420p"
            enc.time_base = Fraction(1, 30)
            enc.options = {"tune":"zerolatency", "preset":"ultrafast"}
            packet, = enc.encode(frame)
            screen.video(SimpleNamespace(codec=Codec.H264,keyframe=True,data=bytes(packet)))
        else:
            screen.frame = frame
            screen.count = 1
            screen.first_frame.set()
            screen.updated = asyncio.get_running_loop().time()
        task = asyncio.create_task(ready(screen, "Test phone", "0000"))
        try:
            self.sent.set()
            if self.watch.stats and self.direct:
                # Simulate motion across several GOPs. Exercise the full path
                # from native H.264 packets through the Chrome canvas.
                for idx in range(36):
                    await asyncio.sleep(.04)
                    frame = av.VideoFrame(270, 540, "yuv420p")
                    shade = 210 if (idx // 4) % 2 else 40
                    for n, plane in enumerate(frame.planes):
                        plane.update(bytes([128 if n else shade]) * plane.buffer_size)
                    frame.pts = idx + 1
                    packet, = enc.encode(frame)
                    screen.video(SimpleNamespace(codec=Codec.H264, keyframe=packet.is_keyframe,
                                                 data=bytes(packet)))
            await self.stop_stream.wait()
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def channel(self, auth=None):
        ws = await self.http.ws_connect(self.origin+"/video", origin=self.origin)
        await ws.send_str(self.auth if auth is None else auth)
        return ws

    async def test_access_and_lifecycle(self):
        async with self.http.get(self.origin) as res:
            self.assertEqual(res.status, 200)
            self.assertNotIn(self.auth, await res.text())
            self.assertEqual(res.headers["Cache-Control"], "no-store")
        async with self.http.get(self.origin+"/watch.py") as res:
            self.assertEqual(res.status, 404)
        async with self.http.get(self.origin, headers={"Host":"unrelated.invalid"}) as res:
            self.assertEqual(res.status, 403)
        with self.assertRaises(aiohttp.WSServerHandshakeError):
            await self.http.ws_connect(self.origin+"/video",origin="https://unrelated.invalid")
        wrong = await self.channel("invalid")
        self.assertEqual((await wrong.receive()).type, WSMsgType.CLOSE)
        self.assertEqual(self.rx_count, 0)
        ws = await self.channel()
        self.assertEqual((await ws.receive_json())["state"],"starting")
        self.assertEqual((await ws.receive_json())["state"],"ready")
        frame = await ws.receive_bytes(timeout=5)
        self.assertEqual(frame[0], 1)
        decoded = av.CodecContext.create("h264","r").decode(av.Packet(frame[1:]))
        self.assertEqual((decoded[0].width,decoded[0].height),(270,540))
        second = await self.channel()
        self.assertEqual((await second.receive()).type,WSMsgType.CLOSE)
        self.stop_stream.set()
        self.assertEqual((await ws.receive_json())["state"],"ended")
        self.stop_stream.clear()
        await ws.send_str("retry")
        self.assertEqual((await ws.receive_json())["state"],"starting")
        self.assertEqual((await ws.receive_json())["state"],"ready")
        self.assertEqual(self.rx_count,2)
        await ws.send_str("tap")
        await asyncio.wait_for(ws.close(),5)
        await asyncio.wait_for(self.watch.closed.wait(),5)

    direct = False

    def fake_radio(self):
        def create(**kw):
            self.device = FakeKeyboard(**kw)
            return self.device
        self.watch.make_device = create

    async def active_view(self):
        self.fake_radio()
        ws = await self.channel()
        self.assertEqual((await ws.receive_json())["state"], "starting")
        ready = frame = False
        while not (ready and frame):
            msg = await ws.receive(timeout=3)
            if msg.type == WSMsgType.BINARY:
                frame = True
            elif msg.json().get("control") == "ready":
                ready = True
        enable = {"type":"enable","width":270,"height":540}
        await ws.send_json(enable)
        self.assertIsNone((await ws.receive_json())["grant"])
        await ws.send_str("displayed")
        await ws.send_json(enable)
        grant = (await ws.receive_json())["grant"]
        self.assertTrue(grant)
        return ws, grant

    async def test_stale_peer_and_no_replay(self):
        ws, grant = await self.active_view()
        await ws.send_json({"type":"release"})
        self.assertIsNone((await ws.receive_json())["grant"])
        await ws.send_json({"type":"enable","width":270,"height":540})
        second = (await ws.receive_json())["grant"]
        self.assertNotEqual(grant, second)
        await ws.send_json({"type":"key","key":"x","grant":grant})
        await ws.send_json({"type":"key","key":"B","grant":second})
        self.assertEqual((await ws.receive_json())["ack"], second)
        self.assertEqual(self.device.sent, [(KEYBOARD,key_report("B")),(KEYBOARD,IDLE)])
        self.device.peers.add("two")
        self.assertEqual((await ws.receive_json(timeout=2))["control"], "changed")
        await ws.send_json({"type":"key","key":"y","grant":second})
        await ws.close()
        await asyncio.wait_for(self.device.stopped.wait(),2)
        self.assertEqual(len(self.device.sent), 2)

    async def test_expired_picture_releases_contact(self):
        ws, grant = await self.active_view()
        await ws.send_json({"type":"touch","phase":"down","x":135,"y":270,
                            "width":270,"height":540,"grant":grant})
        self.assertEqual((await ws.receive_json())["ack"], grant)
        self.screen.updated -= 80
        self.assertEqual((await ws.receive_json(timeout=2))["control"],"video")
        self.assertEqual(self.device.sent[-1], (TOUCH,EMPTY))
        await ws.close()

    async def test_chrome_gestures(self):
        # The browser runs only against this synthetic receiver. No real
        # Bluetooth or host input is involved.
        self.fake_radio()
        self.script = """
        async function exercise() {
          const wait = async test => {
            for (let n=0; n<250; n++) {
              if (test()) return;
              await new Promise(r=>setTimeout(r, 20));
            }
            throw Error("timeout");
          };
          await wait(()=>displayed && link==="ready");
          const point = (type,x,y) => {
            const s=Math.min(innerWidth/270,innerHeight/540);
            screenView.dispatchEvent(new PointerEvent(type, {isPrimary:true, pointerId:1,
              clientX:innerWidth/2+(x-.5)*270*s, clientY:innerHeight/2+(y-.5)*540*s}));
          };
          screenView.setPointerCapture=()=>{};
          point("click",.5,.5);
          byId("enable").click();
          await wait(()=>grant);
          const done = ()=>!queue.length && !inFlight;
          point("pointerdown",.5,.5);
          point("pointerup",.5,.5);
          await wait(done);
          point("pointerdown",.5,.75);
          point("pointermove",.5,.5);
          point("pointerup",.5,.25);
          await wait(done);
          for(const key of ["A", "?", "Enter"]) screenView.dispatchEvent(new KeyboardEvent("keydown",{key}));
          await wait(done);
          point("pointerdown",.5,.5);
          await wait(done);
          window.dispatchEvent(new Event("blur"));
        }
        exercise();
        """
        await self.test_chrome_first_frame()
        sent = self.device.sent
        self.assertEqual([r for i,r in sent if i==KEYBOARD],
                         [key_report("A"),IDLE,key_report("?"),IDLE,key_report("Enter"),IDLE])
        points = [struct.unpack_from("<HH",r,2) for i,r in sent if i==TOUCH and r[0]==1]
        self.assertEqual(len(points),5)
        for (x,y), expected in zip(points,[5000,7500,5000,2500,5000]):
            self.assertAlmostEqual(x,5000,delta=60)
            self.assertAlmostEqual(y,expected,delta=60)
        self.assertEqual(sent.count((TOUCH, EMPTY)),3)

    async def test_chrome_native_keyframe(self):
        self.direct = True
        await self.test_chrome_first_frame()

    async def test_chrome_changing_frames_and_diagnostics(self):
        self.direct = self.watch.stats = True
        # Only inspect generated grayscale frames in the isolated test browser.
        self.script = """
        const originalDraw = ctx.drawImage.bind(ctx);
        let dark = false, bright = false;
        ctx.drawImage = (...args) => {
          originalDraw(...args);
          const level = ctx.getImageData(2,2,1,1).data[0];
          dark ||= level < 60;
          bright ||= level > 180;
        };
        const originalSend = send;
        send = event => {
          if (event.type !== "stats" || (dark && bright)) originalSend(event);
        };
        """
        await self.test_chrome_first_frame()
        self.assertEqual(self.stats["decoded"], 37)
        self.assertEqual(self.stats["audio_packets"], 0)
        self.assertGreater(self.stats["drawn"], 5)
        self.assertEqual((self.stats["receiver_errors"], self.stats["browser_errors"]), (0,0))

    async def test_chrome_first_frame(self):
        # Acknowledgement is sent only after Chrome decodes and draws a frame.
        try:
            chrome = chrome_path()
        except FileNotFoundError:
            self.skipTest("Chrome is required for the browser tests")

        def detect(event):
            if self.watch.stats and event.startswith("Preview frames "):
                self.stats = {key: int(value) for key, value in
                              (item.split("=") for item in event.split()[2:])}
                self.seen.set()
            elif event == ("Input released." if self.script else "Chrome displayed the first frame."):
                self.seen.set()

        with tempfile.TemporaryDirectory(prefix="watch-test-",ignore_cleanup_errors=True) as profile:
            with patch("watch.notice",detect):
                browser = subprocess.Popen(
                    [chrome,"--headless=new","--no-first-run","--disable-background-networking",
                     "--disable-sync","--no-default-browser-check","--user-data-dir="+profile,"--app="+self.url],
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                try:
                    await asyncio.wait_for(self.sent.wait(),10)
                    await asyncio.wait_for(self.seen.wait(),10)
                    self.stop_stream.set()
                finally:
                    if browser.poll() is None:
                        browser.terminate()
                    await asyncio.to_thread(browser.wait,timeout=6)


if __name__ == "__main__":
    unittest.main()
