"""A keyboard and one-finger digitizer. All CoreBluetooth calls run on the main queue."""
from collections import deque
import time

import CoreBluetooth as CB
from Foundation import NSObject
import objc

from digitizer import EMPTY, FEATURE, MAX_CONTACTS, TOUCH, TOUCH_MAP
from existing import ExistingLink
from reports import IDLE, INPUT, KEYBOARD, MAP, OUTPUT, POINTER

LOCAL_NAME = "PH Keys"
uuid = CB.CBUUID.UUIDWithString_
READ = CB.CBCharacteristicPropertyRead
WRITE = CB.CBCharacteristicPropertyWriteWithoutResponse
NOTIFY = CB.CBCharacteristicPropertyNotify | CB.CBCharacteristicPropertyNotifyEncryptionRequired
SECURE = CB.CBAttributePermissionsReadEncryptionRequired
WRITABLE = CB.CBAttributePermissionsWriteEncryptionRequired


def device_info():
    service = CB.CBMutableService.alloc().initWithType_primary_(
        uuid("0000180A-0000-1000-8000-00805F9B34FB"), True)
    service.setCharacteristics_([
        CB.CBMutableCharacteristic.alloc().initWithType_properties_value_permissions_(
            uuid(code), READ, value, CB.CBAttributePermissionsReadable)
        for code, value in (("2A29", b"Phone Harness"), ("2A24", b"BetterMirroring"),
                            ("2A50", bytes([2, 255, 255, 1, 0, 0, 1])))])
    return service


def hid_service():
    # Use the full Bluetooth Base UUID for the service, short IDs on the air.
    service = CB.CBMutableService.alloc().initWithType_primary_(
        uuid("00001812-0000-1000-8000-00805F9B34FB"), True)
    chars, values, inputs = [], {}, {}

    def add(code, props, perms, value, ref=None):
        # Supply even constant values through the encrypted read callback.
        char = CB.CBMutableCharacteristic.alloc().initWithType_properties_value_permissions_(
            uuid(code), props, None, perms)
        if ref:
            char.setDescriptors_([CB.CBMutableDescriptor.alloc().initWithType_value_(
                uuid("2908"), bytes(ref))])
            if ref[1] == INPUT:
                inputs[ref[0]] = char
        chars.append(char)
        if value is not None:
            values[char] = value

    add("2A4A", READ, SECURE, bytes((0x11, 1, 0, 2)))
    add("2A4B", READ, SECURE, MAP + TOUCH_MAP)
    add("2A4C", WRITE, WRITABLE, None)
    for kind, value in ((KEYBOARD, IDLE), (POINTER, bytes(4)), (TOUCH, EMPTY)):
        add("2A4D", READ | NOTIFY, SECURE, value, (kind, INPUT))
    add("2A4D", READ | WRITE | CB.CBCharacteristicPropertyWrite, SECURE | WRITABLE,
        bytes(1), (KEYBOARD, OUTPUT))
    add("2A4D", READ, SECURE, bytes([MAX_CONTACTS]), (TOUCH, FEATURE))
    service.setCharacteristics_(chars)
    return service, values, inputs


class Peripheral(NSObject, protocols=[objc.protocolNamed("CBPeripheralManagerDelegate")]):
    link = publisher = routes = None

    @objc.python_method
    def start(self, existing=False, reserved=None, sharing=None):
        self.error = None
        self.status = "Starting Bluetooth…"
        self.peer = None
        self.kinds = set()
        self.pending = deque()
        self.sent = {KEYBOARD: 0, TOUCH: 0}
        # Only keep the stages reached during this attempt. No device IDs,
        # key data or request bodies are needed to explain a stalled setup.
        self.accessed = self.map_requested = False
        self.link = reserved if reserved is not None else ExistingLink.new() if existing else None
        if sharing is not None:
            self.join(sharing)
            return
        self.manager = CB.CBPeripheralManager.alloc().initWithDelegate_queue_(self, None)

    @objc.python_method
    def join(self, sharing):
        """Share one published service. Each route owns a separate peer and queue."""
        self.manager = None
        if not self.link or not self.link.target or not sharing.ready() or not sharing.peer:
            self.stop("Finish the first Bluetooth connection and select a specific phone.")
            return
        publisher = sharing.publisher or sharing
        key = self.link.target.identifier()
        if key == sharing.peer.identifier() or (publisher.routes and key in publisher.routes):
            self.stop("That Bluetooth device is already in use in another tab.")
            return
        if publisher.routes is None:
            publisher.routes = {sharing.peer.identifier(): sharing}
        publisher.routes[key] = self
        self.publisher = publisher  # Retain the delegate even if its original tab closes.
        self.manager, self.inputs = sharing.manager, sharing.inputs
        self.status = "Waiting for input…"
        self.link.connect()
        # iOS may already have subscribed before the user picked this target.
        for char in self.inputs.values():
            for central in char.subscribedCentrals() or ():
                if central.identifier() == key:
                    self.subscribe(self.manager, central, char)

    @objc.python_method
    def progress(self):
        detail = self.input_progress()
        if self.link and not self.ready():
            return self.link.note + "\n" + detail
        return detail

    @objc.python_method
    def input_progress(self):
        if self.ready():
            return ("Keyboard and touch subscribed.\n"
                    f"macOS accepted {self.sent[TOUCH]} touch reports and "
                    f"{self.sent[KEYBOARD]} keyboard reports. iOS does not confirm each action.")
        if self.kinds:
            channels = [name for kind, name in ((KEYBOARD, "Keyboard"), (TOUCH, "Touch"),
                                                 (POINTER, "Pointer")) if kind in self.kinds]
            return "Subscribed to " + ", ".join(channels) + ". " + self.status
        if self.map_requested:
            return "Input layout requested. No input subscriptions yet."
        if self.accessed:
            return "Bluetooth request received. No input subscriptions yet."
        return "No keyboard or touch requests have reached BetterMirroring."

    @objc.python_method
    def stop(self, error=None):
        self.error = error
        self.kinds.clear()
        self.pending.clear()
        self.peer = None
        if self.link:
            self.link.stop()
            self.link = None
        manager, self.manager = self.manager, None
        publisher = self.publisher or self
        self.publisher = None
        if manager and publisher.routes is not None:
            publisher.routes = {key: route for key, route in publisher.routes.items() if route is not self}
            if publisher.routes:
                return
        if manager:
            manager.setDelegate_(None)
            if manager.state() == CB.CBManagerStatePoweredOn:
                manager.stopAdvertising()
                manager.removeAllServices()

    def peripheralManagerDidUpdateState_(self, manager):
        state = manager.state()
        if self.routes is not None:
            if state != CB.CBManagerStatePoweredOn:
                for route in tuple(self.routes.values()):
                    route.stop("Bluetooth disconnected. Reconnect to resume control.")
            return
        if state == CB.CBManagerStatePoweredOn:
            try:
                self.service, self.values, self.inputs = hid_service()
                self.info = device_info()
                manager.addService_(self.info)
            except Exception as exc:
                self.stop(f"Could not publish Bluetooth controls. {exc}")
        elif state == CB.CBManagerStateUnauthorized:
            self.stop("Allow Bluetooth in System Settings → Privacy & Security → Bluetooth.")
        elif state == CB.CBManagerStatePoweredOff:
            self.stop("Turn on Bluetooth on your Mac, then try again.")
        elif state != CB.CBManagerStateUnknown:
            self.stop("Bluetooth peripheral mode is unavailable on this Mac.")

    def peripheralManager_didAddService_error_(self, manager, service, error):
        if service == self.info:
            # Device information is optional. Only advertise after HID is installed.
            manager.addService_(self.service)
            return
        if error:
            self.stop("macOS declined the keyboard and touchscreen. " + error.localizedDescription())
            return
        if self.link:
            # The system may already have an iPhone connected as a central.
            # Publish on that link without a new accessory advertisement.
            self.status = "Waiting for input…"
            if self.link.target is not None:
                self.link.connect()
            else:
                self.link.start()
            return
        manager.startAdvertising_({CB.CBAdvertisementDataServiceUUIDsKey: [uuid("1812")],
                                   CB.CBAdvertisementDataLocalNameKey: LOCAL_NAME})

    def peripheralManagerDidStartAdvertising_error_(self, manager, error):
        if error:
            self.stop(error.localizedDescription())
        elif not self.peer:
            self.status = "Waiting for iPhone…"

    def peripheralManager_didReceiveReadRequest_(self, manager, request):
        if not self.peer:
            self.status = "Waiting for input…"
        value = self.values.get(request.characteristic())
        result = CB.CBATTErrorReadNotPermitted
        if value is not None:
            if request.offset() > len(value):
                result = CB.CBATTErrorInvalidOffset
            else:
                request.setValue_(value[request.offset():])
                result = CB.CBATTErrorSuccess
                self.accessed = True
                if request.characteristic().UUID() == uuid("2A4B"):
                    self.map_requested = True
        manager.respondToRequest_withResult_(request, result)

    def peripheralManager_didReceiveWriteRequests_(self, manager, requests):
        # Keyboard LEDs and HID suspend/resume do not generate local input.
        result = CB.CBATTErrorSuccess
        for request in requests:
            if request.offset() or len(request.value() or b"") != 1:
                result = CB.CBATTErrorInvalidAttributeValueLength
                break
        if result == CB.CBATTErrorSuccess:
            self.accessed = True
        manager.respondToRequest_withResult_(requests[0], result)

    def peripheralManager_central_didSubscribeToCharacteristic_(self, manager, central, char):
        route = self if self.routes is None else self.routes.get(central.identifier())
        if route and manager == route.manager:
            route.subscribe(manager, central, char)

    @objc.python_method
    def subscribe(self, manager, central, char):
        if self.link and not self.link.accepts(central):
            self.stop("A different device subscribed. Bluetooth control was stopped.")
            return
        if self.peer and self.peer.identifier() != central.identifier():
            self.stop("Multiple devices connected. Pair only the mirrored iPhone.")
            return
        self.peer = central
        manager.stopAdvertising()
        self.kinds.update(k for k, c in self.inputs.items() if c == char)
        if KEYBOARD in self.kinds and TOUCH not in self.kinds:
            self.status = "Waiting for touch…"
        elif TOUCH in self.kinds and KEYBOARD not in self.kinds:
            self.status = "Waiting for keyboard…"
        else:
            self.status = "Waiting for input…"

    def peripheralManager_central_didUnsubscribeFromCharacteristic_(self, manager, central, char):
        route = self if self.routes is None else self.routes.get(central.identifier())
        if route and manager == route.manager and route.peer and route.peer.identifier() == central.identifier():
            route.stop("Bluetooth disconnected. Reconnect to resume control.")

    @objc.python_method
    def ready(self):
        if self.link and (self.link.failure or
                          (self.link.target is not None and not self.link.attached)):
            return False
        return {KEYBOARD, TOUCH} <= self.kinds

    @objc.python_method
    def send(self, kind, data):
        if not self.ready():
            return
        # A false return means CoreBluetooth hasn't accepted the report. Never
        # retry a delivered key or send to all subscribed devices.
        if len(self.pending) >= 32:
            self.stop("Bluetooth fell behind. Reconnect to continue.")
            return
        self.pending.append((kind, data, time.monotonic()))
        if len(self.pending) == 1:
            self.flush()

    @objc.python_method
    def flush(self):
        if not self.ready():
            self.pending.clear()
            return
        while self.pending:
            kind, data, then = self.pending[0]
            if time.monotonic() - then > .25:
                self.stop("Bluetooth timed out. Reconnect to continue.")
                return
            if not self.manager.updateValue_forCharacteristic_onSubscribedCentrals_(
                    data, self.inputs[kind], [self.peer]):
                return
            self.sent[kind] += 1
            self.pending.popleft()

    def peripheralManagerIsReadyToUpdateSubscribers_(self, manager):
        for route in (self,) if self.routes is None else tuple(self.routes.values()):
            if manager == route.manager:
                route.flush()
