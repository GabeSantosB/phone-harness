"""Optional Mac sound via a local UxPlay receiver. No audio recording or forwarding."""
import asyncio
import os
from pathlib import Path
import secrets
import struct
import tempfile

from pylibairplay import Codec, VideoAccessUnit


AUDIO_CHOICES = ("Mac", "iPhone", "Mute")
HELPER = Path.home() / "Library/Application Support/BetterMirroring/Audio"
# UxPlay handles playback through Core Audio. Send the H.264 frames to the
# window using GStreamer's framed GDP format over a private, local FIFO.
PIPELINE = ("config-interval=-1 ! rtph264depay ! "
            "video/x-h264,stream-format=byte-stream,alignment=au ! gdppay ! "
            "filesink location=frames.fifo buffer-mode=unbuffered sync=false")


def player():
    for folder in (HELPER / "bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin"), Path("/opt/local/bin")):
        binary = folder / "uxplay"
        if binary.is_file() and os.access(binary, os.X_OK):
            return binary
    return None


def environment(binary, folder):
    env = os.environ.copy()
    # Do not load a personal UxPlay configuration, write a pairing register,
    # or enable GStreamer tracing in the receiver.
    for key in list(env):
        if key.startswith(("GST_", "DYLD_")):
            del env[key]
    env.update(UXPLAYRC=str(folder / "options"), HOME=str(folder))
    if binary.parent == HELPER / "bin" and (HELPER / "lib/gstreamer-1.0").is_dir():
        env.update(GST_PLUGIN_SYSTEM_PATH_1_0=str(HELPER / "lib/gstreamer-1.0"),
                   GST_PLUGIN_SCANNER_1_0=str(HELPER / "libexec/gstreamer-1.0/gst-plugin-scanner"),
                   GST_REGISTRY_1_0=str(HELPER / "registry.bin"))
    return env


async def read_video(reader, screen):
    """Only one sender per session. Never pass a new stream to enabled controls."""
    while True:
        try:
            header = await reader.readexactly(62)  # GstDataProtocol 1.0
            kind, size = struct.unpack_from(">HI", header, 4)
            if header[:2] != b"\x01\x00" or size > 16 * 1024 * 1024:
                raise RuntimeError("Invalid video from the Mac audio receiver.")
            payload = await reader.readexactly(size)
        except asyncio.IncompleteReadError:
            return
        if kind == 1:  # GST_DP_PAYLOAD_BUFFER
            delta = struct.unpack_from(">H", header, 42)[0] & (1 << 13)
            screen.video(VideoAccessUnit(data=payload, codec=Codec.H264, pts=0,
                                         keyframe=not delta, width=0, height=0))
        elif kind >= 64:
            event = (kind - 64) >> 8
            if event == 110 or (event == 40 and screen.count):  # EOS or another STREAM_START
                return


async def stop_player(process):
    if process.returncode is None:
        try:
            process.terminate()
            await asyncio.wait_for(process.wait(), 1.5)
        except asyncio.TimeoutError:
            process.kill()
        except ProcessLookupError:
            pass
    await process.wait()


async def play_on_mac(screen, name, listening):
    binary = player()
    if not binary:
        raise RuntimeError("Mac audio needs UxPlay. Choose iPhone or Mute in Settings.")
    pin = str(secrets.randbelow(9000) + 1000)
    with tempfile.TemporaryDirectory(prefix="better-mirroring-") as temp:
        folder = Path(temp)
        # Keep the code off the command line. The temporary directory is private.
        (folder / "options").write_text(f"pin {pin}\n", encoding="ascii")
        fifo = folder / "frames.fifo"
        os.mkfifo(fifo, 0o600)
        loop = asyncio.get_running_loop()
        reader = asyncio.StreamReader()
        with os.fdopen(os.open(fifo, os.O_RDONLY | os.O_NONBLOCK), "rb", buffering=0) as pipe:
            transport, _ = await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), pipe)
            try:
                # Ask UxPlay to close the video pipeline at teardown. This lets
                # the reader see EOF even when the helper could accept a new phone.
                proc = await asyncio.create_subprocess_exec(
                    str(binary), "-n", name, "-nh", "-m", "-key", "session.pem", "-nc", "no",
                    "-as", "osxaudiosink", "-vrtp", PIPELINE,
                    cwd=temp, env=environment(binary, folder),
                    stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL)
                try:
                    await watch_player(proc, reader, screen, name, pin, listening)
                finally:
                    await stop_player(proc)
            finally:
                transport.close()
                screen.close()


async def watch_player(process, reader, screen, name, pin, listening):
    exited = asyncio.create_task(process.wait())
    frames = asyncio.create_task(read_video(reader, screen))
    tasks = [exited, frames, asyncio.create_task(screen.ended.wait())]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED, timeout=2)
        if not done:
            tasks.append(asyncio.create_task(listening(screen, name, pin)))
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        if frames in done:
            await frames
        if not screen.ended.is_set() and not screen.count:
            raise RuntimeError("Mac audio couldn’t start. Check UxPlay or select Mute in Settings.")
    finally:
        screen.close()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
