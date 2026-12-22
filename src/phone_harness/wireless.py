"""Opt-in local transport. Never fall back to a cloud phone or a different session."""
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from .remote import Remote
from .transport import Unsupported


START = "Run 'phone-harness iphone start' and connect Bluetooth and Screen Mirroring."


def _record_preview_exit(code):
    # The receiver can't record its own native crash. Keep only the last
    # unexpected launcher exit, never stdout, stderr or command arguments.
    try:
        folder = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "phone-harness"
        folder.mkdir(parents=True, exist_ok=True)
        when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        (folder / "preview-last-exit.log").write_text(f"{when} exit={code}\n", encoding="utf-8")
    except OSError:
        pass


def run_receiver(action):
    """Resolve the receiver from the installed wheel or a source checkout."""
    if sys.platform != "win32":
        raise RuntimeError("The local Bluetooth receiver requires Windows.")
    uv = shutil.which("uv")
    if not uv:
        print("Install uv to run the Windows iPhone receiver.", file=sys.stderr)
        return 1
    package = Path(__file__).resolve().parent
    script = package / "wireless_iphone" / "receiver.py"
    if not script.is_file() and package.parent.name == "src":
        script = package.parent.parent / "integrations" / "BetterMirroring" / "windows" / "receiver.py"
    if not script.is_file():
        print("This installation is missing the Windows iPhone receiver. Reinstall Phone Harness.",
              file=sys.stderr)
        return 1
    # uv isolates the receiver's pinned media and WinRT dependencies from the CLI.
    command = [uv, "run", "--no-project", "--python", "3.12", "--script", str(script), action]
    if action == "start":
        command.append("--touch")
    try:
        # Check the original stream because the CLI wraps sys.stderr even under pythonw.
        options = {}
        if action == "preview" and sys.__stderr__ is None:
            options["creationflags"] = subprocess.CREATE_NO_WINDOW
        code = subprocess.run(command, **options).returncode
        if action == "preview" and code:
            _record_preview_exit(code)
        return code
    except KeyboardInterrupt:
        return 130
    except OSError as exc:
        print(f"Could not start the Windows iPhone receiver: {exc}", file=sys.stderr)
        return 1


def doctor():
    """Check the selected phone without advertising or sending input."""
    try:
        state = Wireless()._op("session.state", timeout=2)
    except RuntimeError as error:
        print(f"  [FAIL] Windows iPhone: {error}", flush=True)
        run_receiver("doctor")
        return 1
    if state != "ready":
        print("  [FAIL] Check Bluetooth and Screen Mirroring on the same iPhone.")
        return 1
    print("  [PASS] Windows iPhone connected via Bluetooth and Screen Mirroring.")
    return 0


class Wireless(Remote):
    name = "wireless"

    def __init__(self):
        root = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "phone-harness"
        try:
            endpoint = json.loads((root / "wireless-session.json").read_text(encoding="utf8"))
            self.port = int(endpoint["port"])
            self.session_id = endpoint["id"]
            token = endpoint["token"]
            if (not 0 < self.port < 65536 or not re.fullmatch(r"[0-9a-f]{24}", self.session_id)
                    or not re.fullmatch(r"[A-Za-z0-9_-]+", token)):
                raise ValueError()
            super().__init__(f"http://127.0.0.1:{self.port}/sessions/{self.session_id}", token)
        except (OSError, KeyError, ValueError, TypeError):
            raise RuntimeError(START) from None

    def _call(self, method, path, body=None, timeout=60):
        # No redirects, proxies or account headers on this loopback connection.
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            conn.request(method, "/sessions/" + self.session_id + path,
                         json.dumps(body) if body else None,
                         {"Content-Type": "application/json", "Authorization": "Bearer " + self.token})
            response = conn.getresponse()
            data = json.loads(response.read(16 * 1024 * 1024))
            if not isinstance(data, dict) or (response.status == 200 and
                    ("result" if path == "/op" else "ops") not in data):
                raise ValueError("Invalid receiver response")
        except (OSError, ValueError, http.client.HTTPException):
            raise RuntimeError("Local iPhone connection closed. " + START) from None
        finally:
            conn.close()
        if response.status != 200:
            raise RuntimeError(data.get("error", "Local phone access expired."))
        return data

    def send(self, op, **kw):
        if not self.supports(op):
            raise Unsupported(f"The wireless iPhone does not support {op!r}")
        return super().send(op, **kw)

    def _session_detail(self):
        return "Personal iPhone via the Windows receiver"
