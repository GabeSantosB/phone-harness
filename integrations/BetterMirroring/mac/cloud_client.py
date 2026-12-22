"""Phone Harness Cloud for BetterMirroring. No CLI session selection or Bluetooth."""
from dataclasses import dataclass, field
import math
from pathlib import Path
import re
import sys
import threading
import time
from urllib.parse import urlsplit
import uuid

# Use the same client from the source checkout and the frozen macOS app.
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from phone_harness import cloud

AUTH_LOCK = threading.Lock()
VIEWERS = {"ios": "https://api.phone-harness.com", "android": "https://live.phone-harness.com"}


class Problem(Exception):
    """A message safe for display. Never surface raw API errors or viewer URLs."""


class SignInRequired(Problem):
    def __init__(self):
        super().__init__("Sign in to Phone Harness Cloud. This also signs in the CLI on this Mac.")


class Ended(Problem):
    pass


@dataclass(frozen=True)
class Phone:
    uid: str = field(repr=False)
    platform: str
    id: str
    label: str
    state: str
    sid: str | None = field(repr=False)

    @property
    def key(self):
        return self.uid, self.platform, self.id

    @property
    def available(self):
        return bool(self.sid) or self.state == ("available" if self.platform == "ios" else "stored")

    @property
    def system(self):
        return "iPhone" if self.platform == "ios" else "Android"

    def matches(self, session):
        key = "device_id" if self.platform == "ios" else "profile"
        return session.get("platform") == self.platform and session.get(key) == self.id


def phones(me):
    rows = []
    for item in cloud._catalog(me):
        platform = item.get("platform")
        if (item.get("temporary") or not item.get("id") or
                (platform, item.get("kind")) not in (("ios", "device"), ("android", "emulator"))):
            continue
        state = item.get("state") or "unavailable"
        if platform == "android" and state == "empty" and not item.get("session"):
            continue
        rows.append(Phone(me["uid"], platform, item["id"], item.get("label") or
                          ("iPhone" if platform == "ios" else "Saved Android"), state, item.get("session")))
    return sorted(rows, key=lambda p: (p.platform != "ios", p.label.casefold()))


MINUTES_KEY = "BetterMirroringCloudMinutes"


def duration_limits():
    """The app can choose a different default without changing the CLI's spending cap."""
    try:
        default = int(cloud.config.get("cloud.minutes"))
        cap = int(cloud.config.get("cloud.max_minutes"))
        if 1 <= default <= cap:
            return default, cap
    except (ValueError, TypeError, OverflowError):
        pass
    raise Problem("Check cloud.minutes and cloud.max_minutes in the Phone Harness CLI.")


def duration():
    default, cap = duration_limits()
    if sys.platform == "darwin":
        from Foundation import NSUserDefaults
        override = NSUserDefaults.standardUserDefaults().stringForKey_(MINUTES_KEY)
        if override and override.isdecimal() and 1 <= int(override) <= cap:
            return int(override)
    return default


def account_token():
    with AUTH_LOCK:
        token = cloud._bearer(required=False)
        if not token:
            raise SignInRequired()
        return token


def account():
    token = account_token()
    try:
        me = cloud._api("GET", "/me", token=token, timeout=12)
    except cloud.CloudError as error:
        if error.status != 401:
            raise
        with AUTH_LOCK:
            token = cloud._bearer(required=False, force_refresh=True)
        if not token:
            raise SignInRequired()
        me = cloud._api("GET", "/me", token=token, timeout=12)
    if not me.get("uid"):
        raise SignInRequired()
    return me, token


def catalog():
    me, _ = account()
    return me.get("email") or "Signed in", phones(me), duration()


def sign_in(cancel, present):
    """The CLI's Clerk device flow. Approval stays in the user's default browser."""
    issuer, client = cloud._oauth()
    status, grant = cloud._form_post(issuer + "/oauth/device_authorization", {
        "client_id": client, "scope": "openid profile email offline_access"})
    if status != 200 or not grant.get("device_code"):
        raise Problem("Couldn’t start sign-in. Try again.")
    url = grant.get("verification_uri_complete") or grant["verification_uri"]
    if urlsplit(url).scheme != "https":
        raise Problem("Invalid sign-in page.")
    present(url, grant["user_code"])
    interval = max(1, int(grant.get("interval") or 5))
    deadline = time.monotonic() + int(grant.get("expires_in") or 600)
    while time.monotonic() < deadline and not cancel.wait(interval):
        status, result = cloud._form_post(issuer + "/oauth/token", {
            "client_id": client, "device_code": grant["device_code"],
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
        if status == 200 and result.get("access_token"):
            me = cloud._api("GET", "/me", token=result["access_token"], timeout=12)
            with AUTH_LOCK:
                if not cancel.is_set() and me.get("uid"):
                    cloud._store_tokens(result, email=me.get("email"))
            return
        if result.get("error") == "slow_down":
            interval += 5
        elif result.get("error") != "authorization_pending":
            raise Problem("Sign-in wasn’t approved. Try again.")
    if not cancel.is_set():
        raise Problem("Sign-in expired. Try again.")


def session_path(sid):
    if not isinstance(sid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", sid):
        raise Problem("Invalid cloud session. Refresh the phone list.")
    return "/sessions/" + sid


def viewer_allowed(url, platform):
    if not isinstance(url, str) or re.search(r"[\s\\\x00-\x1f\x7f]", url):
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return not parts.fragment and f"{parts.scheme}://{parts.netloc}" == VIEWERS.get(platform)


def valid_deadline(value):
    return type(value) in (float, int) and math.isfinite(value) and value > time.time()


@dataclass(frozen=True)
class Viewer:
    url: str = field(repr=False)
    expires: float


class Connection:
    """One account, catalog ID and session per connection. Tabs can replace connections."""
    def __init__(self, phone):
        self.phone = phone
        self.sid = phone.sid
        self._token = None

    def _check_account(self):
        me, token = account()
        if me["uid"] != self.phone.uid:
            raise Problem("Account changed. Switch back in the CLI to manage this session.")
        self._token = token
        return me

    def open(self, minutes):
        available = [p for p in phones(self._check_account()) if p.key == self.phone.key]
        if len(available) != 1 or available[0].sid != self.sid or not available[0].available:
            raise Problem("This phone changed. Refresh the list and choose it again.")
        if self.sid:
            session_path(self.sid)
            return
        if minutes != duration():
            raise Problem("Session length changed. Refresh the phone list.")
        entry = {"platform": self.phone.platform, "id": self.phone.id,
                 "kind": "device" if self.phone.platform == "ios" else "emulator"}
        request = uuid.uuid4().hex
        try:
            created = cloud._api("POST", "/sessions", cloud._create_body(entry, minutes * 60),
                                 token=self._token, headers={"Idempotency-Key": request})
        except (OSError, ValueError):
            # A lost response can mean a billable start. Never repeat the POST.
            try:
                created = cloud._api("GET", "/sessions/requests/" + request, token=self._token, timeout=12)
            except Exception:
                raise Problem("Start unconfirmed. Refresh Cloud Phones to check for a running session.") from None
        session_path(created.get("id"))
        self.sid = created["id"]

    def _session(self):
        if self._token != account_token():
            self._check_account()
        try:
            info = cloud._api("GET", session_path(self.sid), token=self._token, timeout=12)
        except cloud.CloudError as error:
            if error.status in (404, 410):
                raise Ended("Cloud session ended.") from None
            if error.status == 401:
                self._token = None
            raise
        if info.get("id") != self.sid or not self.phone.matches(info):
            raise Problem("Couldn’t verify this phone. Check Cloud Phones before continuing.")
        if info.get("state") in ("ended", "closed", "closing") or info.get("close_requested") is not None:
            raise Ended("Cloud session ended.")
        return info

    def check(self, need_viewer):
        info = self._session()
        if info.get("state") == "provisioning" or info.get("reconnecting"):
            return None
        if info.get("state") != "ready":
            raise Problem("Phone unavailable. Retry or end the session.")
        expiry = info.get("expires_at")
        if type(expiry) not in (float, int) or not math.isfinite(expiry):
            raise Problem("Missing session deadline. Check Cloud Phones.")
        if expiry <= time.time():
            raise Ended("Cloud session ended.")
        if not need_viewer:
            return info["expires_at"]
        grant = cloud._api("GET", session_path(self.sid) + "/owner-viewer", token=self._token, timeout=18)
        if (not viewer_allowed(grant.get("url"), self.phone.platform)
                or not valid_deadline(grant.get("expires_at")) or grant["expires_at"] > info["expires_at"]):
            raise Problem("Couldn’t verify the cloud viewer. Retry or end the session.")
        return Viewer(grant["url"], grant["expires_at"])

    def end(self):
        try:
            self._session()
            cloud._api("DELETE", session_path(self.sid), token=self._token, timeout=15)
        except Ended:
            return
        except cloud.CloudError as error:
            if error.status not in (404, 410):
                raise


def explain(error):
    if isinstance(error, Problem):
        return str(error)
    if isinstance(error, cloud.CloudError):
        if error.status == 401:
            return str(SignInRequired())
        if error.status == 409:
            return "Phone busy or session changing. Refresh and try again."
        if error.status in (402, 403, 429):
            return "Check access, credits and session limits in Phone Harness Cloud."
    return "Couldn’t reach Phone Harness Cloud. Check your connection and retry."
