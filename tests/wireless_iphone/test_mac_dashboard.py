"""Isolated receiver sockets and offscreen multi-phone windows. No radio or mDNS."""
from importlib.util import find_spec
import asyncio
import socket
import sys
import time
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from PIL import Image

from . import ROOT
from .test_airplay import encode

sys.path.insert(0, str(ROOT / "mac"))
from session import Controls, Session


if sys.platform == "darwin" and find_spec("AppKit"):
    import AppKit as A

    class OffscreenBoardWindow(A.NSWindow):
        def isKeyWindow(self):
            return True


def picture(color):
    return next(encode([Image.new("RGB", (240, 480), color)]))


class ReceiverTests(unittest.TestCase):
    def test_independent_listeners_frames_and_shutdown(self):
        first, second = Session(), Session()
        with patch("airplay.route", return_value="127.0.0.1"), patch("stream.Announcement") as advert:
            advert.return_value.start = AsyncMock()
            advert.return_value.stop = AsyncMock()
            for session in (first, second):
                session.worker.start()
                self.addCleanup(session.stop)
            deadline = time.monotonic() + 6
            while not (first.pin and second.pin) and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertTrue(first.pin and second.pin)
            self.assertNotEqual(first.receiver.port, second.receiver.port)
            self.assertNotEqual(first.receiver.device_id, second.receiver.device_id)
            for session, color in ((first, "red"), (second, "blue")):
                sock = socket.create_connection(("127.0.0.1", session.receiver.port), timeout=2)
                self.addCleanup(sock.close)
                sock.sendall(b"OPTIONS * RTSP/1.0\r\nCSeq: 1\r\n\r\n")
                self.assertIn(b"RTSP/1.0 200 OK", sock.recv(1024))
                async def deliver(rx, frame):
                    rx.on_session(None)
                    rx.on_video(frame)
                asyncio.run_coroutine_threadsafe(deliver(session.receiver, picture(color)), session.loop).result(2)
                self.assertTrue(session.screen.usable())
                with socket.create_connection(("127.0.0.1", session.receiver.port), timeout=2) as probe:
                    probe.sendall(b"OPTIONS * RTSP/1.0\r\nCSeq: 1\r\n\r\n")
                    self.assertIn(b"RTSP/1.0 200 OK", probe.recv(1024))
                session.worker.join(.1)
                self.assertTrue(session.screen.usable())
                self.assertIsNone(session.receiver.end_reason)
            self.assertIsNot(first.screen.frame, second.screen.frame)
            first.stop()
            self.assertFalse(first.worker.is_alive())
            self.assertTrue(second.worker.is_alive())
            self.assertTrue(second.screen.usable())
            self.assertTrue(second.receiver._server.is_serving())
            second.stop()


@unittest.skipUnless(sys.platform == "darwin" and find_spec("AppKit") and find_spec("CoreBluetooth"),
                     "macOS dashboard needs PyObjC")
class DashboardTests(unittest.TestCase):
    def setUp(self):
        import preview
        from dashboard import Dashboard
        self.a = preview.A
        self.a.NSApplication.sharedApplication()
        self.first = preview.Preview.new()
        with patch.object(preview.A, "NSWindow", OffscreenBoardWindow):
            self.first.make_window()
        self.board = Dashboard.new()
        self.board.build(self.first)
        self.addCleanup(self.first.applicationWillTerminate_, None)
        self.window = self.first.window
        self.assertFalse(self.window.isVisible())
        self.assertTrue(self.board.plus.isHidden())
        self.start(self.first, "A123", "red")

    def start(self, pane, suffix, color):
        session = Session()
        session.name, session.pin = "BetterMirroring " + suffix, "0000"
        session.worker = MagicMock()
        with patch("preview.Session", return_value=session):
            pane.welcome.start.performClick_(None)
        session.screen.video(picture(color))
        pane.tick_(None)
        return session

    def add_second(self):
        self.board.plus.performClick_(None)
        second = self.board.current
        self.assertIsNot(second, self.first)
        self.assertEqual(second.welcome.start.title(), "Connect")
        self.assertTrue(self.first.session.screen.usable())
        self.start(second, "B456", "blue")
        self.first.tick_(None)
        self.assertFalse(self.first.action.isHidden())
        self.assertEqual(self.first.action.title(), "Pair for Control")
        self.assertIn("Bluetooth target", second.existing.title())
        return second

    def test_grid_and_tabs_survive_ending_one_session(self):
        from .test_mac_preview import MacTests
        from preview_ui import apply_appearance
        board = self.board
        second = self.add_second()
        board.toggle.performClick_(None)
        self.assertTrue(board.in_grid)
        for theme in (1, 2):
            apply_appearance(theme)
            for size in (self.window.contentMinSize(), (820, 760)):
                self.window.setContentSize_(size)
                board.layout()
                self.assertFalse(self.a.NSIntersectsRect(self.first.tile.card.frame(), second.tile.card.frame()))
                for pane in board.panes:
                    self.assertEqual(pane.tile.canvas.image(), pane.canvas.image())
                    self.assertTrue(pane.view.isHidden())
                    self.assertEqual(pane.tile.status.stringValue(), "View only")
                    for button in (pane.tile.tab, pane.tile.close, pane.tile.open, board.plus, board.toggle):
                        MacTests().assert_button_clickable(board.root, button)
        self.first.tile.open.performClick_(None)
        self.assertFalse(board.in_grid)
        self.assertEqual(board.current, self.first)
        self.first.stop_button.performClick_(None)
        self.first.session.worker.is_alive.return_value = False
        self.first.tick_(None)
        self.assertIsNone(self.first.session)
        self.assertTrue(second.session.screen.usable())
        self.assertFalse(second.session.stopping)
        board.current.tile.close.performClick_(None)
        self.assertEqual(board.panes, [second])
        second.tick_(None)
        self.assertEqual(second.existing.title(), "Choose Bluetooth target…")

    def test_close_inactive_tab_requires_confirmation_and_leaves_current_receiver(self):
        second = self.add_second()
        first = self.first
        self.assertEqual(first.tile.tab.accessibilityValue(), 0)
        self.assertEqual(second.tile.tab.accessibilityValue(), 1)
        self.assertEqual(first.tile.close.accessibilityLabel(), "Close receiver A123")
        with patch("dashboard.A.NSAlert") as alerts:
            first.tile.close.performClick_(None)
            _, respond = alerts.new.return_value.beginSheetModalForWindow_completionHandler_.call_args.args
            respond(self.a.NSAlertSecondButtonReturn)
            self.assertFalse(first.session.stopping)
            first.tile.close.performClick_(None)
            _, respond = alerts.new.return_value.beginSheetModalForWindow_completionHandler_.call_args.args
            respond(self.a.NSAlertFirstButtonReturn)
            first.session.worker.is_alive.return_value = False
            first.tick_(None)
        self.assertEqual(self.board.panes, [second])
        self.assertTrue(second.session.screen.usable())
        self.assertIs(self.board.current, second)

    def test_reload_recovers_receivers_and_selection_without_restoring_control(self):
        self.first.idle()
        first, second = Session(), Session()
        first.worker, second.worker = MagicMock(), MagicMock()
        first.pin, second.pin = "0000", "1111"
        with patch("preview.Session", side_effect=[first, second]), patch("preview.Peripheral") as radio:
            self.board.restore("2:g:A123,-,B456")
            radio.new.assert_not_called()
        self.assertTrue(self.board.in_grid)
        self.assertIs(self.board.current, self.board.panes[2])
        self.assertIsNone(self.board.panes[1].session)
        for tab, code in zip((self.first, self.board.current), ("A123", "B456")):
            tab.session.worker.start.assert_called_once()
            self.assertIsNone(tab.controls)
            self.assertIsNone(tab.last)
            self.assertIn(code, tab.welcome.guide.stringValue())
            self.assertEqual(tab.status.stringValue(), "Waiting for iPhone")

    def test_unexpected_end_displays_the_observed_event_until_reconnect(self):
        first = self.first
        first.session.receiver = MagicMock(end_reason="AirPlay video connection closed", audio=None)
        first.session.worker.is_alive.return_value = False
        first.tick_(None)
        self.assertIsNone(first.session)
        self.assertFalse(first.details_button.isHidden())
        with patch("preview.A.NSAlert") as alerts:
            first.details_button.performClick_(None)
            sheet = alerts.new.return_value
            sheet.setMessageText_.assert_called_once_with("Last connection")
            text, = sheet.setInformativeText_.call_args.args
            self.assertIn("AirPlay video connection closed", text)
            self.assertIn("video frames", text)
        self.assertEqual(first.welcome.start.title(), "Connect")
        self.assertIn("Screen Mirroring", first.welcome.detail.stringValue())

    def test_setup_close_and_view_only_grid_click_send_nothing(self):
        board = self.board
        board.plus.performClick_(None)
        board.plus.performClick_(None)
        self.assertEqual(len(board.panes), 2)
        board.current.tile.close.performClick_(None)
        self.assertEqual(board.panes, [self.first])
        second = self.add_second()
        self.first.device = MagicMock(error=None, link=None)
        self.first.enable_control()
        board.toggle.performClick_(None)
        second.tile.canvas.mouseDown_(None)
        self.assertIs(board.current, second)
        self.assertFalse(board.in_grid)
        self.first.device.send.assert_not_called()

    def test_two_targeted_links_require_a_check_then_send_to_distinct_phones(self):
        from existing import CB, ExistingLink
        from digitizer import TOUCH
        from reports import KEYBOARD

        def reserve(name):
            peer = MagicMock()
            peer.name.return_value = name
            peer.identifier.return_value = name
            link = ExistingLink.new()
            with patch.object(CB, "CBCentralManager"):
                link.start()
            link.manager.state.return_value = CB.CBManagerStatePoweredOn
            link.manager.retrieveConnectedPeripheralsWithServices_.return_value = [peer]
            self.assertTrue(link.reserve(peer))
            return link

        first = self.first
        a, b = reserve("Studio iPhone"), reserve("Other iPhone")
        with patch.object(CB, "CBPeripheralManager") as factory:
            first.use_target(a)
            publisher = first.device
            manager = publisher.manager
            manager.state.return_value = CB.CBManagerStatePoweredOn
            publisher.peripheralManagerDidUpdateState_(manager)
            publisher.peripheralManager_didAddService_error_(manager, publisher.service, None)

            def subscribe(pane, link):
                link.centralManager_didConnectPeripheral_(link.manager, link.target)
                for kind in (KEYBOARD, TOUCH):
                    publisher.peripheralManager_central_didSubscribeToCharacteristic_(
                        manager, link.target, publisher.inputs[kind])
                pane.tick_(None)

            subscribe(first, a)
            self.assertIsNone(first.controls)
            with patch("preview.A.NSAlert") as alerts:
                first.existing.performClick_(None)
                _, confirm = alerts.new.return_value.beginSheetModalForWindow_completionHandler_.call_args.args
                confirm(self.a.NSAlertFirstButtonReturn)
            self.assertTrue(first.controls.valid())
            second = self.add_second_with_control()
            second.use_target(b)
            subscribe(second, b)
            factory.alloc.assert_called_once()
        self.assertIsNone(second.controls)
        self.assertTrue(first.controls.valid())
        self.assertEqual(second.existing.title(), "Check Control…")
        with patch("preview.A.NSAlert") as alerts:
            second.existing.performClick_(None)
            sheet = alerts.new.return_value
            _, answer = sheet.beginSheetModalForWindow_completionHandler_.call_args.args
            answer(self.a.NSAlertSecondButtonReturn)
            self.assertIsNone(second.controls)
            second.existing.performClick_(None)
            _, answer = sheet.beginSheetModalForWindow_completionHandler_.call_args.args
            answer(self.a.NSAlertFirstButtonReturn)
        self.assertTrue(second.controls.valid())
        self.board.toggle.performClick_(None)
        send = manager.updateValue_forCharacteristic_onSubscribedCentrals_
        send.assert_not_called()
        for pane, target in ((second, b.target), (first, a.target)):
            canvas = pane.tile.canvas
            w, h = canvas.bounds().size
            event = MagicMock()
            event.locationInWindow.return_value = canvas.convertPoint_toView_((w / 2, h / 2), None)
            canvas.mouseDown_(event)
            canvas.mouseUp_(event)
            self.assertGreaterEqual(send.call_count, 2)
            self.assertTrue(all(call.args[2] == [target] for call in send.call_args_list))
            send.reset_mock()
        first.stopSession_(None)
        self.assertTrue(second.controls.valid())
        manager.removeAllServices.assert_not_called()

    def add_second_with_control(self):
        self.board.plus.performClick_(None)
        second = self.board.current
        self.start(second, "B456", "blue")
        self.first.tick_(None)
        return second

    def test_grid_input_and_focus_are_local_to_the_clicked_tile(self):
        from reports import KEYBOARD
        from digitizer import TOUCH
        second = self.add_second()
        for pane in (self.first, second):
            pane.device = MagicMock(error=None, link=None)
            pane.controls = Controls(pane.device, pane.session.screen, pane.last)
        self.board.toggle.performClick_(None)
        one, two = self.first.tile.canvas, second.tile.canvas
        key = MagicMock()
        key.modifierFlags.return_value = 0
        key.keyCode.return_value = 0
        key.characters.return_value = "a"
        with self.subTest("first responder"):
            self.window.makeFirstResponder_(one)
            one.keyDown_(key)
            two.keyDown_(key)
            self.assertEqual(self.first.device.send.call_count, 2)
            self.assertEqual(self.first.device.send.call_args.args[0], KEYBOARD)
            second.device.send.assert_not_called()
            self.first.controls.contact("down", (80, 150), (160, 300))
            self.window.makeFirstResponder_(two)
            self.assertIsNone(self.first.controls.point)
            self.assertEqual(self.first.device.send.call_args.args[0], TOUCH)
            self.first.device.send.reset_mock()
            one.keyDown_(key)
            two.keyDown_(key)
            self.first.device.send.assert_not_called()
            self.assertEqual(second.device.send.call_count, 2)
            self.assertTrue(second.tile.card.focused)
            self.assertFalse(self.first.tile.card.focused)
        self.board.toggle.performClick_(None)
        self.assertFalse(second.tile.card.focused)

    def test_devices_list_separates_confirmed_history_from_live_status(self):
        from devices import states, PhoneBook
        from .test_mac_preview import MacTests
        from pathlib import Path
        import tempfile
        board, first = self.board, self.first
        with tempfile.TemporaryDirectory() as folder:
            board.book = PhoneBook(Path(folder) / "test.json")
            second = self.add_second()
            self.assertEqual(states(first.phone, first), ("Set up", "Live", "Not set up", "Off"))
            self.assertTrue(board.book.save(first.phone, "Test phone"))
            self.assertFalse(board.book.save(second.phone, "test PHONE"))
            first.phone.subscriber = "permitted"
            board.book.write()
            self.assertFalse(first.allowed_peer("another"))
            self.assertFalse(second.allowed_peer("permitted"))
            self.window.setContentSize_(self.window.contentMinSize())
            board.directory.performClick_(None)
            self.assertFalse(board.listing.isHidden())
            self.assertTrue(second.view.isHidden())
            for button in (board.listing.done, board.listing.add, *board.listing.rows.keys()):
                MacTests().assert_button_clickable(board.root, button)
            first.session.worker.is_alive.return_value = False
            first.tick_(None)
            self.assertFalse(board.listing.isHidden())
            self.assertEqual(states(first.phone, first), ("Set up", "Offline", "Set up", "Off"))
            saved = PhoneBook(board.book.path)
            profile = saved.saved[first.phone.slot]
            self.assertEqual(profile.label, "Test phone")
            self.assertEqual(states(profile, None), ("Set up", "Offline", "Set up", "Off"))
            self.assertNotIn("A123", board.book.path.read_text())
            self.assertTrue(second.session.screen.usable())
            board.listing.done.performClick_(None)
            self.assertIs(board.current, second)
            self.assertFalse(second.view.isHidden())

    def test_connect_first_then_save_and_reopen_offline_without_input(self):
        from devices import PhoneBook, states
        from .test_mac_preview import MacTests
        from pathlib import Path
        import tempfile
        board = self.board
        with tempfile.TemporaryDirectory() as folder:
            board.book = PhoneBook(Path(folder) / "test.json")
            board.directory.performClick_(None)
            session = Session()
            session.worker, session.pin = MagicMock(), "0000"
            with patch("preview.Session", return_value=session), patch("preview.Peripheral") as radio:
                board.listing.add.performClick_(None)
                radio.new.assert_not_called()
            second = board.current
            self.assertIsNot(self.first, second)
            self.assertFalse(board.book.saved)
            self.assertTrue(second.save_button.isHidden())
            self.assertEqual(states(second.phone, second), ("Not set up", "Waiting", "Not set up", "Off"))
            session.screen.video(picture("blue"))
            second.tick_(None)
            self.window.setContentSize_(self.window.contentMinSize())
            board.layout()
            MacTests().assert_button_clickable(board.root, second.save_button)
            with patch("devices.A.NSAlert") as alerts:
                second.save_button.performClick_(None)
                alert = alerts.new.return_value
                field, = alert.setAccessoryView_.call_args.args
                field.setStringValue_("Desk 2")
                _, accept = alert.beginSheetModalForWindow_completionHandler_.call_args.args
                accept(self.a.NSAlertFirstButtonReturn)
            self.assertEqual(second.phone.label, "Desk 2")
            self.assertEqual(len(board.book.saved), 1)
            self.assertTrue(second.save_button.isHidden())
            self.assertTrue(self.first.session.screen.usable())
            self.assertEqual(states(second.phone, second), ("Set up", "Live", "Not set up", "Off"))
            session.worker.is_alive.return_value = False
            second.tick_(None)
            board.devices_(None)
            reconnect = next(btn for btn in board.listing.rows if btn.title() == "Reconnect")
            new = Session()
            new.worker = MagicMock()
            with patch("preview.Session", return_value=new), patch("preview.Peripheral") as radio:
                reconnect.performClick_(None)
                self.assertIs(second.session, new)
                self.assertEqual(second.phone.label, "Desk 2")
                radio.new.assert_not_called()
                self.assertIsNone(second.controls)

    def test_new_pairing_in_second_tab_is_explicit_and_cannot_survive_session_end(self):
        from peripheral import CB
        from reports import KEYBOARD
        from digitizer import TOUCH
        second = self.add_second()
        with patch.object(CB, "CBPeripheralManager"), patch("preview.A.NSAlert") as alerts:
            second.action.performClick_(None)
            self.assertIn("B456", alerts.new.return_value.setMessageText_.call_args.args[0])
            device = second.device
            manager = device.manager
            manager.state.return_value = CB.CBManagerStatePoweredOn
            device.peripheralManagerDidUpdateState_(manager)
            device.peripheralManager_didAddService_error_(manager, device.service, None)
            peer = MagicMock()
            peer.identifier.return_value = "new"
            for kind in (KEYBOARD, TOUCH):
                device.peripheralManager_central_didSubscribeToCharacteristic_(manager, peer, device.inputs[kind])
            second.tick_(None)
            self.assertIsNone(second.controls)
            second.action.performClick_(None)
            sheet = alerts.new.return_value
            _, confirm = sheet.beginSheetModalForWindow_completionHandler_.call_args.args
            self.assertIn("B456", sheet.setInformativeText_.call_args.args[0])
            second.session.worker.is_alive.return_value = False
            second.tick_(None)
            confirm(self.a.NSAlertFirstButtonReturn)
        self.assertIsNone(second.controls)
        self.assertFalse(second.phone.subscriber)
        self.assertTrue(self.first.session.screen.usable())
        manager.updateValue_forCharacteristic_onSubscribedCentrals_.assert_not_called()
