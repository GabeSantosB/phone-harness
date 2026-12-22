"""No real account, radio, browser sign-in or cloud sessions."""
from dataclasses import replace
from importlib.util import find_spec
import sys
import threading
import time
import unittest
from unittest.mock import Mock, patch

from . import ROOT
sys.path.insert(0, str(ROOT / "mac"))
import cloud_client as api


def account(sid=None):
    return {"uid": "account", "email": "test@example.invalid", "available": [
        dict(platform="android", kind="emulator", temporary=True, label="Temporary phone"),
        dict(platform="android", kind="emulator", label="Saved phone", id="saved", state="stored"),
        dict(platform="ios", kind="device", label="Studio iPhone", id="studio", session=sid,
             state="running" if sid else "available")]}


def info(**changes):
    return dict(dict(id="abc", device_id="studio", state="ready", platform="ios", expires_at=time.time()+800),
                **changes)


class CloudTests(unittest.TestCase):
    def setUp(self):
        self.me = account("abc")
        self.phone = api.phones(self.me)[0]
        self.link = api.Connection(self.phone)
        self.token = self.enterContext(patch.object(api, "account_token", return_value="private"))
        self.identity = self.enterContext(patch.object(api, "account", return_value=(self.me, "private")))
        self.http = self.enterContext(patch.object(api.cloud, "_api"))
        self.enterContext(patch.object(api, "duration", return_value=15))

    def test_only_assigned_and_saved_phones(self):
        self.assertEqual([p.id for p in api.catalog()[1]], ["studio", "saved"])
        self.me["available"][1]["state"] = "empty"
        self.me["available"][2].update(state="resetting", session=None)
        rows = api.catalog()[1]
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0].available)
        self.me["available"] = []
        self.assertFalse(api.catalog()[1])

    def test_explicit_start_by_device_or_profile_id_never_attaches_cli(self):
        self.identity.return_value = (account(), "private")
        self.http.return_value = {"id": "abc"}
        with patch.object(api.cloud, "_save_state") as save:
            for phone, key in zip(api.phones(account()), ["device_id", "profile_id"]):
                link = api.Connection(phone)
                link.open(15)
                method, route, body = self.http.call_args.args
                self.assertEqual((method, route, body[key], body["timeout_seconds"]),
                                 ("POST", "/sessions", phone.id, 900))
                self.assertIn("Idempotency-Key", self.http.call_args.kwargs["headers"])
                self.assertEqual(link.sid, "abc")
            save.assert_not_called()

    def test_start_loss_recovers_by_request_without_repeated_start(self):
        self.identity.return_value = (account(), "private")
        self.http.side_effect = [TimeoutError(), {"id": "abc"}]
        link = api.Connection(api.phones(account())[0])
        link.open(15)
        start, recovery = self.http.call_args_list
        self.assertEqual(recovery.args, ("GET", "/sessions/requests/" + start.kwargs["headers"]["Idempotency-Key"]))
        self.assertEqual(link.sid, "abc")

    def test_existing_uses_owner_grant_no_watch_or_start(self):
        self.link.open(15)
        url = "https://api.phone-harness.com/iphone/v/temporary/"
        self.http.side_effect = [info(), dict(url=url, expires_at=time.time()+500)]
        grant = self.link.check(True)
        self.assertEqual(grant.url, url)
        self.assertNotIn(url, repr(grant))
        self.assertEqual([c.args for c in self.http.call_args_list],
                         [("GET", "/sessions/abc"), ("GET", "/sessions/abc/owner-viewer")])

    def test_android_matches_profile_and_uses_android_origin(self):
        me = account()
        me["available"][1].update(session="abc", state="running")
        self.identity.return_value = (me, "private")
        link = api.Connection(api.phones(me)[1])
        url = "https://live.phone-harness.com/viewer?mode=control"
        self.http.side_effect = [info(platform="android", profile="saved", device_id=None),
                                 dict(url=url, expires_at=time.time()+100)]
        self.assertEqual(link.check(True).url, url)

    def test_no_input_or_end_on_mismatch(self):
        self.http.return_value = info(device_id="different")
        for operation in (self.link.end, lambda: self.link.check(True)):
            with self.assertRaises(api.Problem):
                operation()
        self.assertTrue(all(c.args == ("GET", "/sessions/abc") for c in self.http.call_args_list))
        self.identity.return_value = (dict(self.me, uid="other"), "changed")
        self.token.return_value = "changed"
        with self.assertRaises(api.Problem):
            self.link.end()
        self.assertEqual(self.http.call_count, 2)

    def test_changing_catalog_does_not_start_another_phone(self):
        self.identity.return_value = (account(), "private")
        with self.assertRaises(api.Problem):
            self.link.open(15)
        self.http.assert_not_called()

    def test_untrusted_viewer_and_expiry(self):
        for url in ("http://api.phone-harness.com", "https://api.phone-harness.com.evil.test",
                    "https://api.phone-harness.com@evil.test", "https://live.phone-harness.com",
                    "https://api.phone-harness.com/#leak", "https://api.phone-harness.com\\@example.test"):
            self.assertFalse(api.viewer_allowed(url, "ios"))
        for expiry in (None, 0, float("inf"), time.time()+1234):
            self.http.side_effect = [info(), dict(url="https://api.phone-harness.com/", expires_at=expiry)]
            with self.assertRaises(api.Problem):
                self.link.check(True)

    def test_preparing_and_reconnecting_never_issue_a_viewer(self):
        self.http.side_effect = [info(state="provisioning"), info(reconnecting=True), info(close_requested=1)]
        self.assertIsNone(self.link.check(True))
        self.assertIsNone(self.link.check(True))
        with self.assertRaises(api.Ended):
            self.link.check(True)
        self.assertTrue(all(c.args == ("GET", "/sessions/abc") for c in self.http.call_args_list))

    def test_session_deadline_is_distinct_from_expiring_viewer(self):
        self.http.return_value = info(expires_at=time.time() - 1)
        with self.assertRaises(api.Ended):
            self.link.check(True)
        self.http.assert_called_once()
        self.http.return_value = info(expires_at=None)
        with self.assertRaisesRegex(api.Problem, "Missing session"):
            self.link.check(True)

    def test_confirmed_duration_cannot_change_before_start(self):
        self.identity.return_value = (account(), "private")
        link = api.Connection(api.phones(account())[0])
        with self.assertRaisesRegex(api.Problem, "length changed"):
            link.open(5)
        self.http.assert_not_called()

    def test_end_only_exact_confirmed_session(self):
        self.http.return_value = info()
        self.link.end()
        self.assertEqual([c.args for c in self.http.call_args_list],
                         [("GET", "/sessions/abc"), ("DELETE", "/sessions/abc")])

    def test_clerk_device_approval_stores_in_cli_only(self):
        start = dict(verification_uri="https://example.invalid/signin", device_code="private", user_code="shown")
        tok = dict(access_token="private")
        self.http.return_value = self.me
        show = Mock()
        cancel = Mock()
        cancel.wait.return_value = cancel.is_set.return_value = False
        with patch.object(api.cloud, "_form_post", side_effect=[(200, start), (200, tok)]), \
                patch.object(api.cloud, "_store_tokens") as store, patch.object(api.cloud, "_save_state") as session:
            api.sign_in(cancel, show)
            show.assert_called_once_with(start["verification_uri"], "shown")
            store.assert_called_once_with(tok, email=self.me["email"])
            session.assert_not_called()

    def test_cancel_sign_in_does_not_write(self):
        stop = threading.Event()
        start = dict(verification_uri="https://example.invalid", device_code="private", user_code="shown")
        with patch.object(api.cloud, "_form_post", return_value=(200, start)), \
                patch.object(api.cloud, "_store_tokens") as store:
            api.sign_in(stop, lambda *_: stop.set())
            store.assert_not_called()


@unittest.skipUnless(sys.platform == "darwin" and find_spec("WebKit") and find_spec("CoreBluetooth"),
                     "macOS cloud viewer needs WebKit and PyObjC")
class CloudWindowTests(unittest.TestCase):
    def setUp(self):
        import preview
        from dashboard import Dashboard
        from .test_mac_dashboard import OffscreenBoardWindow
        self.a = preview.A
        self.a.NSApplication.sharedApplication()
        self.first = preview.Preview.new()
        with patch.object(preview.A, "NSWindow", OffscreenBoardWindow):
            self.first.make_window()
        self.board = Dashboard.new()
        self.board.build(self.first)
        self.window = self.first.window
        self.window.setContentSize_((382,480))
        self.board.layout()
        self.addCleanup(self.first.applicationWillTerminate_, None)
        self.me = account("abc")
        self.phone = api.phones(self.me)[0]
        self.duration = self.enterContext(patch.object(api, "duration", return_value=15))
        self.catalog = self.enterContext(patch.object(api, "catalog", return_value=(
            self.me["email"], api.phones(self.me), 15)))
        self.enterContext(patch.object(api, "account_token", return_value="private"))
        self.check = self.enterContext(patch.object(api.Connection, "check", return_value=None))
        self.http = self.enterContext(patch.object(api.cloud, "_api"))
        self.enterContext(patch.object(api, "account", return_value=(self.me, "private")))

    def pump(self, predicate, timeout=5):
        import Foundation as F
        end = time.monotonic() + timeout
        while not predicate() and time.monotonic() < end:
            F.NSRunLoop.currentRunLoop().runUntilDate_(F.NSDate.dateWithTimeIntervalSinceNow_(.02))
        self.assertTrue(predicate())

    def test_plus_mixed_tabs_and_disconnect_keeps_session(self):
        b = self.board
        self.assertFalse(b.plus.isHidden())
        self.assertEqual([i.title() for i in b.add_menu.itemArray()], ["Local iPhone", "Cloud Phone…"])
        b.add_menu.performActionForItemAtIndex_(1)
        self.pump(lambda: bool(b.clouds.rows))
        self.assertTrue(self.first.view.isHidden())
        self.assertEqual(len(b.clouds.rows), 3)
        button = next(btn for btn in b.clouds.rows if btn.title() == "Open")
        button.performClick_(None)
        pane = b.current
        self.assertIsNone(pane.device)
        self.assertIsNone(pane.controls)
        self.assertTrue(pane.tile.header.cloud)
        self.assertIn("Cloud", pane.tile.tab.accessibilityLabel())
        self.assertEqual(b.blank_tab(), self.first)
        b.toggle.performClick_(None)
        self.assertTrue(b.in_grid)
        pane.tile.open.performClick_(None)
        self.assertIs(b.current, pane)
        pane.tile.close.performClick_(None)
        self.assertEqual(b.panes, [self.first])
        self.http.assert_not_called()

    def test_explicit_end_confirms_and_deletes(self):
        b = self.board
        b.open_cloud(self.phone, 15)
        pane = b.current
        self.pump(lambda: not pane.busy)
        self.http.return_value = info()
        with patch("cloud_ui.ending") as prompt:
            pane.endSession_(None)
            self.http.assert_not_called()
            prompt.call_args.args[-1]()
            self.pump(lambda: pane.finished and not pane.changing)
        self.assertIn(pane, b.panes)
        self.assertFalse(pane.retry.isHidden())
        self.assertEqual(self.http.call_args.args, ("DELETE", "/sessions/abc"))

    def test_signed_out_then_refresh_and_reuse_same_cloud_tab(self):
        b = self.board
        self.catalog.side_effect = api.SignInRequired()
        b.addCloud_(None)
        self.pump(lambda: not b.clouds.sign.isHidden())
        self.assertTrue(b.clouds.scroll.isHidden())
        self.catalog.side_effect = None
        b.clouds.refresh_(None)
        self.pump(lambda: bool(b.clouds.rows))
        for i in range(2):
            if i:
                b.addCloud_(None)
                self.pump(lambda: bool(b.clouds.rows))
            next(btn for btn in b.clouds.rows if btn.title() == "Open").performClick_(None)
            self.pump(lambda: not b.current.busy)
        self.assertEqual(len(b.panes), 2)
        self.http.assert_not_called()

    def ended_tab(self):
        self.board.open_cloud(self.phone, None)
        pane = self.board.current
        self.pump(lambda: not pane.busy)
        pane.ended()
        self.assertFalse(pane.retry.isHidden())
        self.assertIsNone(pane.timer)
        return pane

    def set_catalog(self, sid, minutes=15):
        self.me.update(account(sid))
        self.catalog.return_value = self.me["email"], api.phones(self.me), minutes
        self.duration.return_value = minutes
        return api.phones(self.me)[0]

    def test_start_in_picker_reuses_ended_phone_and_preserves_tab_order(self):
        pane = self.ended_tab()
        before = list(self.board.panes)
        self.set_catalog(None, 7)
        self.http.return_value = {"id": "new"}
        self.board.addCloud_(None)
        self.pump(lambda: bool(self.board.clouds.rows))
        with patch("cloud_ui.confirm") as prompt:
            next(b for b, ph in self.board.clouds.rows.items() if ph.id == "studio").performClick_(None)
            self.http.assert_not_called()
            self.assertIn("7 min", prompt.call_args.args[1])
            prompt.call_args.args[-1]()
            self.pump(lambda: not pane.busy)
        self.assertIs(self.board.current, pane)
        self.assertEqual(self.board.panes, before)
        self.assertEqual(pane.link.sid, "new")
        self.assertFalse(pane.finished)
        self.assertTrue(pane.retry.isHidden())
        self.assertIsNotNone(pane.timer)
        self.http.assert_called_once()
        self.assertEqual(self.http.call_args.args[2]["timeout_seconds"], 420)

    def test_grid_reconnect_joins_replacement_without_start_or_charge(self):
        pane = self.ended_tab()
        self.set_catalog("from-cli")
        self.board.show(self.first, grid=True)
        self.assertFalse(pane.tile.retry.isHidden())
        with patch("cloud_ui.confirm") as prompt:
            pane.tile.retry.performClick_(None)
            self.pump(lambda: pane.link.sid == "from-cli" and not pane.busy)
            prompt.assert_not_called()
        self.assertIs(self.board.current, pane)
        self.assertFalse(self.board.in_grid)
        self.assertEqual(self.board.panes, [self.first, pane])
        self.http.assert_not_called()

    def test_reconnect_cancel_then_confirm_starts_once_in_place(self):
        pane = self.ended_tab()
        self.set_catalog(None)
        self.http.return_value = {"id": "new"}
        with patch("cloud_ui.confirm") as prompt:
            pane.retry.performClick_(None)
            self.pump(lambda: prompt.call_count == 1)
            self.assertFalse(pane.retry.isHidden())
            self.http.assert_not_called()
            pane.retry.performClick_(None)
            self.pump(lambda: prompt.call_count == 2)
            prompt.call_args.args[-1]()
            pane.reconnect_(None)
            self.pump(lambda: not pane.busy)
        self.assertEqual(pane.link.sid, "new")
        self.http.assert_called_once()
        self.assertEqual(self.http.call_args.args[:2], ("POST", "/sessions"))
        self.assertEqual(self.board.panes, [self.first, pane])

    def test_identity_uses_account_platform_and_phone_id_even_when_names_match(self):
        pane = self.ended_tab()
        self.assertIs(self.board.cloud_tab(replace(self.phone, label="Renamed", sid="new")), pane)
        for other in (replace(self.phone, uid="other"), replace(self.phone, platform="android"),
                      replace(self.phone, id="different")):
            self.assertIsNone(self.board.cloud_tab(other))
        self.catalog.return_value = ("Another", [replace(self.phone, uid="other")], 15)
        with patch("cloud_ui.confirm") as prompt:
            pane.retry.performClick_(None)
            self.pump(lambda: not pane.changing)
            prompt.assert_not_called()
        self.assertTrue(pane.finished)
        self.assertIn("unavailable", pane.message.stringValue())
        self.http.assert_not_called()

    def test_late_old_session_reply_cannot_end_replacement_or_load_old_viewer(self):
        self.board.open_cloud(self.phone, None)
        pane = self.board.current
        self.pump(lambda: not pane.busy)
        with patch("cloud_ui.background") as jobs:
            pane.poll()
            late = jobs.call_args.args[1]
        new = self.set_catalog("new")
        self.board.open_cloud(new, None)
        self.pump(lambda: not pane.busy)
        self.assertIs(pane, self.board.current)
        self.assertEqual(pane.link.sid, "new")
        late(None, api.Ended())
        late(api.Viewer("https://api.phone-harness.com/should-not-open", time.time()+60), None)
        self.assertFalse(pane.finished)
        self.assertIsNone(pane.viewer)
        self.assertEqual(self.board.panes, [self.first, pane])

    def test_open_reply_after_session_ended_keeps_reconnect_visible(self):
        with patch("cloud_ui.background") as jobs:
            self.board.open_cloud(self.phone, None)
            pane = self.board.current
            pane.ended()
            jobs.call_args.args[1](None, None)
        self.assertTrue(pane.finished)
        self.assertFalse(pane.retry.isHidden())
        self.assertEqual(pane.message.stringValue(), "Session ended")
        self.http.assert_not_called()

    def test_reconnect_lookup_cannot_reopen_closed_tab(self):
        pane = self.ended_tab()
        with patch("cloud_ui.background") as jobs:
            pane.reconnect_(None)
            self.board.closeTab_(pane.tile.close)
            jobs.call_args.args[1](self.catalog.return_value, None)
        self.assertEqual(self.board.panes, [self.first])
        self.http.assert_not_called()

    def test_end_failure_keeps_tab_and_does_not_retry_delete(self):
        self.board.open_cloud(self.phone, 15)
        tab = self.board.current
        self.pump(lambda: not tab.busy)
        self.http.side_effect = [info(), TimeoutError()]
        with patch("cloud_ui.ending") as prompt:
            tab.endSession_(None)
            prompt.call_args.args[-1]()
            self.pump(lambda: not tab.retry.isHidden())
        self.assertIn(tab, self.board.panes)
        self.assertIn("unconfirmed", tab.status.stringValue())
        self.assertEqual([c.args[0] for c in self.http.call_args_list], ["GET", "DELETE"])

    def test_power_in_list_ends_after_disconnect(self):
        self.board.addCloud_(None)
        self.pump(lambda: bool(self.board.clouds.rows))
        self.http.return_value = info()
        stop = next(btn for btn in self.board.clouds.rows if btn.title() == "")
        with patch("cloud_ui.ending") as prompt:
            stop.performClick_(None)
            self.http.assert_not_called()
            prompt.call_args.args[-1]()
            self.pump(lambda: not self.board.clouds.stopping)
        self.assertEqual(self.http.call_args.args, ("DELETE", "/sessions/abc"))

    def test_no_start_until_confirmed(self):
        b = self.board
        b.addCloud_(None)
        self.pump(lambda: bool(b.clouds.rows))
        with patch("cloud_ui.confirm") as prompt, patch.object(b, "open_cloud") as start:
            next(btn for btn in b.clouds.rows if btn.title() == "Start…").performClick_(None)
            start.assert_not_called()
            prompt.call_args.args[-1]()
            self.assertEqual(start.call_args.args[0].id, "saved")
            self.assertEqual(start.call_args.args[1], 15)

    def test_embedded_webkit_click_in_tab_and_grid(self):
        """Real AppKit click events on an isolated page. No phone or external requests."""
        import http.server
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<!doctype html><title>T</title><body style='margin:0;height:100vh' onclick='document.title += 1'>Tap</body>")

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        origin = f"http://127.0.0.1:{server.server_port}"
        self.enterContext(patch.dict(api.VIEWERS, ios=origin))
        self.check.return_value = api.Viewer(origin + "/", time.time()+200)
        self.board.open_cloud(self.phone, 15)
        pane = self.board.current
        self.pump(lambda: pane.viewer is not None)
        web = pane.viewer
        self.assertFalse(web.configuration().websiteDataStore().isPersistent())
        self.pump(lambda: web.title() == "T")
        local = self.first.controls = Mock()
        self.addCleanup(setattr, self.first, "controls", None)
        for grid, expected in [(False, "T1"), (True, "T11")]:
            self.board.show(pane, grid)
            self.assertEqual(web.superview(), pane.tile.card if grid else pane.view)
            point = web.convertPoint_toView_((55, 70), None)
            target = self.board.root.hitTest_(point)
            self.assertIs(target, web)
            # The test window stays offscreen. Deliver to AppKit's hit-tested
            # responder, then observe a real DOM click in WebKit.
            for kind, send in ((self.a.NSEventTypeLeftMouseDown, target.mouseDown_),
                               (self.a.NSEventTypeLeftMouseUp, target.mouseUp_)):
                event = self.a.NSEvent.mouseEventWithType_location_modifierFlags_timestamp_windowNumber_context_eventNumber_clickCount_pressure_(
                    kind, point, 0, time.monotonic(), self.window.windowNumber(), None, 0, 1, 1.0)
                send(event)
            self.pump(lambda: web.title() == expected)
        self.assertTrue(local.release.called)
        self.assertEqual({call[0] for call in local.mock_calls}, {"release"})
        self.http.assert_not_called()
