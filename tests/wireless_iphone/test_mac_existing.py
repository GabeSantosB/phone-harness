"""Simulate the system connection list and HID callbacks without touching a radio."""
from importlib.util import find_spec
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "integrations" / "wireless-iphone" / "mac"))


@unittest.skipUnless(
    sys.platform == "darwin" and all(find_spec(m) for m in ("AppKit", "CoreBluetooth", "Quartz")),
    "macOS preview needs the optional PyObjC frameworks",
)
class ExistingTests(unittest.TestCase):
    def setUp(self):
        from existing import CB, ExistingLink
        from peripheral import Peripheral
        self.cb = CB
        self.device = Peripheral.new()
        with patch.object(CB, "CBPeripheralManager"):
            self.device.start(existing=True)
        self.pm = self.device.manager
        self.pm.state.return_value = CB.CBManagerStatePoweredOn
        self.device.peripheralManagerDidUpdateState_(self.pm)
        self.device.peripheralManager_didAddService_error_(self.pm, self.device.info, None)
        self.link = self.device.link
        self.assertIsInstance(self.link, ExistingLink)
        self.addCleanup(self.device.stop)
        with patch.object(CB, "CBCentralManager"):
            self.device.peripheralManager_didAddService_error_(self.pm, self.device.service, None)
        self.cm = self.link.manager
        self.cm.state.return_value = CB.CBManagerStatePoweredOn
        self.phone = self.peer("Test Phone", "A")
        self.lookup = self.cm.retrieveConnectedPeripheralsWithServices_
        self.lookup.return_value = [self.phone]

    @staticmethod
    def peer(name, code):
        item = MagicMock()
        item.name.return_value = name
        item.identifier.return_value = code
        return item

    def subscribe(self, kind, peer=None):
        self.device.peripheralManager_central_didSubscribeToCharacteristic_(
            self.pm, peer or self.phone, self.device.inputs[kind])

    def test_lookup_is_not_pairing(self):
        self.lookup.return_value = [self.phone, self.phone, self.peer(None, "X")]
        self.link.centralManagerDidUpdateState_(self.cm)
        self.assertEqual(self.link.candidates, [("Test Phone", self.phone)])
        self.pm.startAdvertising_.assert_not_called()
        self.cm.scanForPeripheralsWithServices_options_.assert_not_called()
        self.cm.connectPeripheral_options_.assert_not_called()
        self.assertFalse(self.device.ready())

    def test_selection_rechecks_the_device_not_its_name(self):
        self.link.check(1)
        self.lookup.return_value = [self.peer("Test Phone", "B")]
        self.link.choose(self.phone)
        self.cm.connectPeripheral_options_.assert_not_called()
        self.assertIn("ended", self.link.note)
        self.assertIsNone(self.link.target)

    def test_link_and_both_inputs_are_needed(self):
        from digitizer import TOUCH
        from reports import KEYBOARD
        self.link.check(1)
        self.link.choose(self.phone)
        self.cm.connectPeripheral_options_.assert_called_once_with(self.phone, None)
        self.link.centralManager_didConnectPeripheral_(self.cm, self.phone)
        self.assertFalse(self.device.ready())
        self.subscribe(KEYBOARD)
        self.assertFalse(self.device.ready())
        self.subscribe(TOUCH)
        self.assertTrue(self.device.ready())
        self.pm.updateValue_forCharacteristic_onSubscribedCentrals_.assert_not_called()
        self.link.centralManager_didDisconnectPeripheral_error_(self.cm, self.phone, None)
        self.assertFalse(self.device.ready())

    def test_iphone_can_already_be_the_central(self):
        from digitizer import TOUCH
        from reports import KEYBOARD
        self.lookup.return_value = []
        self.link.check(1)
        self.subscribe(KEYBOARD)
        self.subscribe(TOUCH)
        self.assertTrue(self.device.ready())
        self.cm.connectPeripheral_options_.assert_not_called()

    def test_mismatched_subscriber_stops_and_releases_only_our_request(self):
        from reports import KEYBOARD
        self.link.choose(self.phone)
        self.subscribe(KEYBOARD, self.peer("Test Phone", "other"))
        self.assertIn("different device", self.device.error)
        self.cm.cancelPeripheralConnection_.assert_called_once_with(self.phone)
        self.assertIsNone(self.device.manager)
        self.assertFalse(self.device.ready())

    def test_timeout_and_late_callback(self):
        self.link.choose(self.phone)
        self.link.check(time.monotonic() + 15)
        self.assertIn("did not respond", self.link.failure)
        self.device.stop()
        self.link.centralManager_didConnectPeripheral_(self.cm, self.phone)
        self.assertFalse(self.link.attached)
        self.cm.cancelPeripheralConnection_.assert_called_once_with(self.phone)

    def test_find_saved_is_bounded_and_needs_explicit_selection(self):
        with patch("existing.paired_names", return_value={"test phone"}):
            self.link.find_saved()
            self.cm.scanForPeripheralsWithServices_options_.assert_called_once_with(None, None)
            discovered = self.link.centralManager_didDiscoverPeripheral_advertisementData_RSSI_
            discovered(self.cm, self.peer("Other", "B"), {}, -9)
            discovered(self.cm, self.phone, {self.cb.CBAdvertisementDataIsConnectable: False}, -40)
            self.assertFalse(self.link.seen)
            discovered(self.cm, self.phone, {}, -55)
            self.link.check(self.link.deadline)
            self.cm.stopScan.assert_called_once()
            self.cm.connectPeripheral_options_.assert_not_called()
            self.assertEqual(self.link.candidates, [("Test Phone", self.phone)])
            self.assertFalse(self.link.allowed)
            self.assertFalse(self.link.seen)
            self.link.choose(self.phone, nearby=True)
            self.cm.connectPeripheral_options_.assert_called_once_with(self.phone, None)
            self.assertFalse(self.device.ready())

    def test_nearby_names_are_not_proof_of_identity(self):
        with patch("existing.paired_names", return_value={"test phone"}):
            self.link.find_saved()
            for peer in (self.phone, self.peer("Test Phone", "B")):
                self.link.centralManager_didDiscoverPeripheral_advertisementData_RSSI_(
                    self.cm, peer, {}, -55)
            self.link.check(self.link.deadline)
            self.link.choose(self.phone, nearby=True)
            self.cm.connectPeripheral_options_.assert_not_called()
            self.assertIn("ambiguous", self.link.note)

    def test_cancel_stops_scan_and_discards_late_results(self):
        with patch("existing.paired_names", return_value={"test phone"}):
            self.link.find_saved()
            self.device.stop()
            self.link.centralManager_didDiscoverPeripheral_advertisementData_RSSI_(
                self.cm, self.phone, {}, -45)
            self.assertFalse(self.link.allowed or self.link.candidates or self.link.seen)
            self.cm.stopScan.assert_called_once()
            self.cm.connectPeripheral_options_.assert_not_called()

    def test_picker_uses_a_live_connection_only_after_confirmation(self):
        import preview
        from session import Session
        preview.A.NSApplication.sharedApplication()
        app = preview.Preview.new()
        app.make_window()
        app.session = Session()
        app.session.worker = MagicMock()
        app.device = self.device
        self.link.check(1)
        with patch.object(preview.A, "NSAlert") as alert:
            app.existing_(None)
            sheet = alert.new.return_value
            picker, = sheet.setAccessoryView_.call_args.args
            _, choose = sheet.beginSheetModalForWindow_completionHandler_.call_args.args
            choose(preview.A.NSAlertFirstButtonReturn)
            self.cm.connectPeripheral_options_.assert_not_called()
            picker.selectItemAtIndex_(1)
            choose(preview.A.NSAlertFirstButtonReturn)
            self.cm.connectPeripheral_options_.assert_called_once_with(self.phone, None)
