"""Loopback-only checks. No phone, discovery, media recording or Bluetooth."""
import asyncio
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch

from pylibairplay import Receiver
from pylibairplay.session import Response

from windows_preview_audio import PreviewReceiver
from watch import PreviewScreen, receive_preview


def response(*streams):
    return Response(body=plistlib.dumps({"streams": list(streams)}, fmt=plistlib.FMT_BINARY))


class AudioTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.options = dict(bind="127.0.0.1", port=0, state_path=str(Path(tmp.name) / "state.json"))
        self.events = []
        self.screen = PreviewScreen()
        self.rx = PreviewReceiver(notice=self.events.append, count_packet=self.screen.count_audio,
                                  **self.options)
        self.addAsyncCleanup(self.rx.close)

    async def setup_request(self, receiver):
        # Pass a synthetic request through the pinned protocol handler, including
        # serialization and Content-Length. Never publish a real receiver.
        server = await asyncio.start_server(receiver._handle_control, "127.0.0.1", 0)
        async with server, asyncio.timeout(4):
            reader, writer = await asyncio.open_connection(*server.sockets[0].getsockname())
            try:
                body = plistlib.dumps({"streams": [{"type": 96}]}, fmt=plistlib.FMT_BINARY)
                writer.write(b"SETUP rtsp://127.0.0.1/1 RTSP/1.0\r\nCSeq: 1\r\n"
                             b"Content-Type: application/x-apple-binary-plist\r\n"
                             + f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
                await writer.drain()
                headers = await reader.readuntil(b"\r\n\r\n")
                self.assertIn(b"RTSP/1.0 200 OK", headers)
                size = int(headers.lower().split(b"content-length: ")[1].splitlines()[0])
                stream, = plistlib.loads(await reader.readexactly(size))["streams"]
                return stream
            finally:
                writer.close()
                await writer.wait_closed()

    async def test_original_and_preview_on_same_setup(self):
        original = Receiver(**self.options)
        self.addAsyncCleanup(original.close)
        baseline = await self.setup_request(original)
        self.assertEqual(baseline, {"type": 96, "dataPort": 0})
        live = await self.setup_request(self.rx)
        self.assertEqual(live["type"], 96)
        self.assertNotEqual(live["dataPort"], live["controlPort"])
        for key, transport in zip(("dataPort", "controlPort"), self.rx._audio_ports):
            self.assertGreater(live[key], 0)
            self.assertEqual(transport.get_extra_info("sockname"), ("127.0.0.1", live[key]))
        # Only the first matching data packet should generate a status event.
        sender, _ = await asyncio.get_running_loop().create_datagram_endpoint(
            asyncio.DatagramProtocol, local_addr=("127.0.0.1", 0))
        try:
            for key in ("controlPort", "dataPort", "dataPort"):
                sender.sendto(b"synthetic", ("127.0.0.1", live[key]))
            async with asyncio.timeout(2):
                while self.screen.audio_packets < 2:
                    await asyncio.sleep(.01)
        finally:
            sender.close()
        self.assertEqual(self.events, ["AirPlay audio ports ready.", "AirPlay audio data received."])
        self.assertEqual(self.screen.audio_packets, 2)
        self.assertEqual(PreviewScreen().audio_packets, 0)

    async def test_reuse_cleanup_and_peer_isolation(self):
        replies = [response({"type": 96, "dataPort": 0}) for _ in range(4)]
        await asyncio.gather(*(self.rx._audio_setup(r, "127.0.0.1") for r in replies[:2]))
        self.assertEqual(replies[0].body, replies[1].body)
        self.assertEqual(self.events, ["AirPlay audio ports ready."])
        ports = self.rx._audio_ports
        original = replies[2].body
        await self.rx._audio_setup(replies[2], "192.0.2.1")
        self.assertEqual(replies[2].body, original)
        ports[0].get_protocol().datagram_received(b"unrelated", ("192.0.2.1", 12))
        self.assertFalse(ports[0].get_protocol().received)
        self.assertEqual(self.screen.audio_packets, 0)
        await self.rx.close()
        self.assertTrue(all(t.is_closing() for t in ports))
        await self.rx._audio_setup(replies[3], "127.0.0.1")
        self.assertEqual(replies[3].body, original)
        self.assertIsNone(self.rx._audio_ports)

    async def test_never_change_other_streams(self):
        other = [{"type": 110, "dataPort": 9234}, {"type": 103, "dataPort": 0},
                 {"type": 96, "dataPort": 8765, "controlPort": 8766}]
        untouched = response(*other)
        previous = untouched.body
        await self.rx._audio_setup(untouched, "127.0.0.1")
        self.assertEqual(untouched.body, previous)
        self.assertIsNone(self.rx._audio_ports)
        mixed = response(*other, {"type": 96, "dataPort": 0})
        await self.rx._audio_setup(mixed, "127.0.0.1")
        streams = plistlib.loads(mixed.body)["streams"]
        self.assertEqual(streams[:-1], other)
        self.assertGreater(streams[-1]["controlPort"], 0)

    async def test_second_bind_failure_preserves_video_only_response(self):
        data = Mock()
        create = AsyncMock(side_effect=[(data, None), OSError("bind failed")])
        reply = response({"type": 96, "dataPort": 0})
        original = reply.body
        with patch.object(asyncio.get_running_loop(), "create_datagram_endpoint", create):
            await self.rx._audio_setup(reply, "127.0.0.1")
        data.close.assert_called_once()
        self.assertIsNone(self.rx._audio_ports)
        self.assertEqual(reply.body, original)
        self.assertEqual(self.events, ["AirPlay audio ports unavailable."])

    async def test_only_preview_opts_in(self):
        with patch("watch.airplay.serve", new_callable=AsyncMock) as serve:
            await receive_preview(self.screen, None)
        self.assertIs(serve.await_args.kwargs["receiver_factory"].func, PreviewReceiver)
        serve.await_args.kwargs["receiver_factory"].keywords["count_packet"]()
        self.assertEqual(self.screen.audio_packets, 1)
