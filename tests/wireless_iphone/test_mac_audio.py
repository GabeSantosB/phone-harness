"""Mac playback with synthetic media and a local stub. Never start an AirPlay service."""
import asyncio
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from PIL import Image
from pylibairplay.features import Feature

from airplay import Screen
from mac import mac_audio
from mac.stream import PreviewReceiver
from .test_airplay import encode


def packet(payload, kind=1):
    header = bytearray(62)
    struct.pack_into(">BBxxHI", header, 0, 1, 0, kind, len(payload))
    return bytes(header) + payload


class MacPlayback(unittest.IsolatedAsyncioTestCase):
    async def test_consume_one_stream_and_drop_replacement(self):
        reader = asyncio.StreamReader()
        unit = next(encode([Image.new("RGB", (240, 360), "blue")]))
        start = packet(b"", 64 + (40 << 8) + 14)
        reader.feed_data(start + packet(b"video/x-h264", 2) + packet(unit.data)
                         + start + packet(unit.data))
        reader.feed_eof()
        screen = Screen()
        await mac_audio.read_video(reader, screen)
        self.assertEqual(screen.count, 1)
        self.assertEqual((screen.frame.width, screen.frame.height), (240, 360))

    async def test_invalid_length_rejected_before_read(self):
        reader = asyncio.StreamReader()
        header = bytearray(packet(b""))
        struct.pack_into(">I", header, 6, 0xffffffff)
        reader.feed_data(header)
        reader.feed_eof()
        with self.assertRaisesRegex(RuntimeError, "Invalid video"):
            await mac_audio.read_video(reader, Screen())

    async def test_mac_requires_player(self):
        with patch.object(mac_audio, "player", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "UxPlay"):
                await mac_audio.play_on_mac(Screen(), "Test", AsyncMock())

    @unittest.skipUnless(sys.platform == "darwin", "Mac helper uses a private POSIX pipe")
    async def test_stop_terminates_helper_and_removes_private_session_files(self):
        screen = Screen()
        processes = []
        create = asyncio.create_subprocess_exec

        async def start(*args, **options):
            folder = Path(options["cwd"])
            self.assertEqual(folder.stat().st_mode & 0o077, 0)
            self.assertTrue((folder / "frames.fifo").is_fifo())
            code = Path(options["env"]["UXPLAYRC"]).read_text().strip()
            self.assertRegex(code, r"^pin [0-9]{4}$")
            self.assertNotIn(code.split()[1], args)
            self.assertIn("osxaudiosink", args)
            self.assertIn("-vrtp", args)
            proc = await create(sys.executable, "-c", "import time; time.sleep(10)", **options)
            processes.append((proc, folder))
            asyncio.get_running_loop().call_later(.05, screen.close)
            return proc

        with patch.object(mac_audio, "player", return_value=Path(sys.executable)), \
                patch.object(asyncio, "create_subprocess_exec", start):
            await asyncio.wait_for(mac_audio.play_on_mac(screen, "Test", AsyncMock()), 4)
        proc, folder = processes[0]
        self.assertIsNotNone(proc.returncode)
        self.assertFalse(folder.exists())
        self.assertTrue(screen.ended.is_set())

    async def test_only_iphone_mode_requests_video_only(self):
        with tempfile.TemporaryDirectory() as temp:
            def feature_set(phone_audio):
                rx = PreviewReceiver(name="Test", bind="127.0.0.1", port=0,
                                     state_path=str(Path(temp) / "state.json"), phone_audio=phone_audio)
                return rx.info_plist()["features"]

            default = feature_set(False)
            self.assertTrue(default & Feature.AUDIO)
            self.assertEqual(feature_set(True), default & ~int(Feature.AUDIO))
