"""Silent real-time audio for the Windows Chrome preview.

Based on the audio negotiation in ShawnPana's Mac preview (PR #1, bdd0df4).
pylibairplay 0.2.0 advertises audio but answers type 96 SETUP with dataPort=0.
Keep this adaptation local to the preview. Recheck the response and the
private _write hook whenever the receiver dependency changes.
"""
import asyncio
import plistlib

from pylibairplay import Receiver


class DiscardAudio(asyncio.DatagramProtocol):
    """Count packets from the expected sender without retaining any payload."""

    def __init__(self, host, notice, count_packet=None):
        self.host = host
        self.notice = notice
        self.count_packet = count_packet
        self.received = False

    def datagram_received(self, data, addr):
        if addr[0] != self.host:
            return
        if self.count_packet:
            self.count_packet()
        if not self.received:
            self.received = True
            self.notice("AirPlay audio data received.")


class PreviewReceiver(Receiver):
    def __init__(self, *, notice, count_packet=None, **kwargs):
        super().__init__(**kwargs)
        self.notice = notice
        self.count_packet = count_packet
        self._audio_lock = asyncio.Lock()
        self._audio_closed = False
        self._audio_ports = None
        self._audio_host = None

    async def _open_audio(self, host):
        loop = asyncio.get_running_loop()
        endpoint = (self.bind, 0)
        data, _ = await loop.create_datagram_endpoint(
            lambda: DiscardAudio(host, self.notice, self.count_packet), local_addr=endpoint)
        try:
            control, _ = await loop.create_datagram_endpoint(
                asyncio.DatagramProtocol, local_addr=endpoint)
        except BaseException:
            data.close()
            raise
        self._audio_ports = data, control
        self._audio_host = host
        self.notice("AirPlay audio ports ready.")

    async def _audio_setup(self, response, host):
        # Adapt only the library's own successful response. Leave video,
        # buffered audio and any future native audio implementation alone.
        reply = plistlib.loads(response.body)
        missing = [s for s in reply.get("streams", ())
                   if s.get("type") == 96 and s.get("dataPort") == 0 and not s.get("controlPort")]
        if not missing:
            return
        async with self._audio_lock:
            if self._audio_closed or self._audio_host not in (None, host):
                return
            if self._audio_ports is None:
                try:
                    await self._open_audio(host)
                except OSError:
                    # Preserve the original video-only behavior on bind failure.
                    self.notice("AirPlay audio ports unavailable.")
                    return
            data, control = self._audio_ports
            for stream in missing:
                stream["dataPort"] = data.get_extra_info("sockname")[1]
                stream["controlPort"] = control.get_extra_info("sockname")[1]
            response.body = plistlib.dumps(reply, fmt=plistlib.FMT_BINARY)

    async def _write(self, writer, resp, req, secure):
        if (req.method.upper() == "SETUP" and resp.status == 200
                and resp.body.startswith(b"bplist")):
            peer = writer.get_extra_info("peername")
            if peer:
                await self._audio_setup(resp, peer[0])
        await super()._write(writer, resp, req, secure)

    async def close(self):
        async with self._audio_lock:
            if self._audio_closed:
                return
            self._audio_closed = True
            if self._audio_ports:
                for transport in self._audio_ports:
                    transport.close()
                self._audio_ports = self._audio_host = None
        await super().close()
