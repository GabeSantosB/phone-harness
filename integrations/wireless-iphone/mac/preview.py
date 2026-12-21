"""Native AirPlay preview. Only explicit events in this window can send input."""
import sys
import time

import AppKit as A
import Foundation as F
import Quartz as Q
import objc

from peripheral import Peripheral, LOCAL_NAME
from existing import ExistingLink
from session import Controls, Session, SPECIAL_KEYS


def image_for_frame(frame):
    """Keep the latest frame in memory. PyAV buffers can have padded rows."""
    plane = frame.reformat(format="bgra").planes[0]
    payload = F.NSData.dataWithBytes_length_(plane, plane.buffer_size)
    image = Q.CGImageCreate(frame.width, frame.height, 8, 32, plane.line_size,
                            Q.CGColorSpaceCreateDeviceRGB(),
                            Q.kCGBitmapByteOrder32Little | Q.kCGImageAlphaNoneSkipFirst,
                            Q.CGDataProviderCreateWithCFData(payload), None, False,
                            Q.kCGRenderingIntentDefault)
    return A.NSImage.alloc().initWithCGImage_size_(image, (frame.width, frame.height))


def editing_shortcut(event):
    """Allow text editing in the phone without forwarding general Mac shortcuts."""
    flags = event.modifierFlags()
    cmd = bool(flags & A.NSEventModifierFlagCommand)
    opt = bool(flags & A.NSEventModifierFlagOption)
    shift = bool(flags & A.NSEventModifierFlagShift)
    if flags & A.NSEventModifierFlagControl or (cmd and opt):
        return None
    key = SPECIAL_KEYS.get(event.keyCode())
    prefix = "cmd+" if cmd else "option+" if opt else ""
    if key in ("ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown") and (prefix or shift):
        return prefix + ("shift+" if shift else "") + key.removeprefix("Arrow").lower()
    if not shift and ((opt and key in ("Backspace", "Delete")) or (cmd and key == "Backspace")):
        return prefix + key
    if cmd:
        letter = (event.charactersIgnoringModifiers() or "").lower()
        if letter in ("a", "c", "v", "x", "z") and not shift:
            return "cmd+" + letter
        if letter == "z" and shift:
            return "cmd+shift+z"
    return None


class Canvas(A.NSImageView):
    def acceptsFirstResponder(self):
        return True

    @objc.python_method
    def touch(self, event, phase):
        if phase == "down" and not self.owner.controls:
            self.owner.input_blocked("Tap")
            return
        if self.owner.controls and self.window().isKeyWindow():
            point = self.convertPoint_fromView_(event.locationInWindow(), None)
            self.owner.controls.contact(phase, point, self.bounds().size)

    def mouseDown_(self, event):
        self.window().makeFirstResponder_(self)
        self.touch(event, "down")

    def mouseDragged_(self, event):
        self.touch(event, "move")

    def mouseUp_(self, event):
        self.touch(event, "up")

    @objc.python_method
    def handle_edit(self, event):
        window = self.window()
        if (not self.owner.controls or not window or not window.isKeyWindow()
                or window.firstResponder() != self):
            return False
        combo = editing_shortcut(event)
        if not combo:
            return False
        self.owner.controls.shortcut(combo)
        return True

    def performKeyEquivalent_(self, event):
        # AppKit routes Command combinations here before keyDown:.
        return self.handle_edit(event) or objc.super(Canvas, self).performKeyEquivalent_(event)

    def keyDown_(self, event):
        if self.handle_edit(event):
            return
        if event.modifierFlags() & (A.NSEventModifierFlagCommand | A.NSEventModifierFlagControl
                                    | A.NSEventModifierFlagOption):
            return
        if not self.owner.controls:
            self.owner.input_blocked("Key")
            return
        if self.window().isKeyWindow():
            try:
                self.owner.controls.key(event.keyCode(), event.characters() or "")
            except ValueError:
                self.owner.message("Use US English keyboard characters.")


def label(view, size, weight=A.NSFontWeightRegular, color=None):
    item = A.NSTextField.labelWithString_("")
    item.setFont_(A.NSFont.systemFontOfSize_weight_(size, weight))
    item.setTextColor_(color or A.NSColor.labelColor())
    item.setAlignment_(A.NSTextAlignmentCenter)
    item.setLineBreakMode_(A.NSLineBreakByWordWrapping)
    view.addSubview_(item)
    return item


def button(view, title, target, action):
    item = A.NSButton.buttonWithTitle_target_action_(title, target, action)
    view.addSubview_(item)
    return item


def menu():
    bar = A.NSMenu.new()
    app_menu = A.NSMenu.new()
    bar.addItemWithTitle_action_keyEquivalent_("", None, "").setSubmenu_(app_menu)
    app_menu.addItemWithTitle_action_keyEquivalent_("Hide iPhone Preview", "hide:", "h")
    app_menu.addItem_(A.NSMenuItem.separatorItem())
    app_menu.addItemWithTitle_action_keyEquivalent_("Quit iPhone Preview", "terminate:", "q")
    window = A.NSMenu.alloc().initWithTitle_("Window")
    bar.addItemWithTitle_action_keyEquivalent_("Window", None, "").setSubmenu_(window)
    window.addItemWithTitle_action_keyEquivalent_("Minimize", "performMiniaturize:", "m")
    window.addItemWithTitle_action_keyEquivalent_("Close", "performClose:", "w")
    A.NSApp.setMainMenu_(bar)


class Preview(F.NSObject):
    def applicationDidFinishLaunching_(self, note):
        menu()
        self.make_window()
        self.begin()
        self.timer = F.NSTimer.timerWithTimeInterval_target_selector_userInfo_repeats_(
            1 / 60, self, "tick:", None, True)
        F.NSRunLoop.mainRunLoop().addTimer_forMode_(self.timer, F.NSRunLoopCommonModes)
        self.window.makeKeyAndOrderFront_(None)
        A.NSApp.activateIgnoringOtherApps_(True)

    @objc.python_method
    def make_window(self):
        height = min(842, A.NSScreen.mainScreen().visibleFrame().size.height - 90)
        style = (A.NSWindowStyleMaskTitled | A.NSWindowStyleMaskResizable |
                 A.NSWindowStyleMaskMiniaturizable | A.NSWindowStyleMaskClosable)
        self.window = A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            ((0, 0), (414, height)), style, A.NSBackingStoreBuffered, False)
        self.window.setTitle_("iPhone Preview")
        self.window.setReleasedWhenClosed_(False)
        self.window.setContentMinSize_((382, 480))
        self.window.setAppearance_(A.NSAppearance.appearanceNamed_(A.NSAppearanceNameDarkAqua))
        self.window.center()
        view = self.window.contentView()
        self.canvas = Canvas.alloc().initWithFrame_(view.bounds())
        self.canvas.owner = self
        self.canvas.setImageScaling_(A.NSImageScaleProportionallyUpOrDown)
        self.canvas.setWantsLayer_(True)
        self.canvas.layer().setBackgroundColor_(A.NSColor.blackColor().CGColor())
        view.addSubview_(self.canvas)
        self.card = A.NSView.alloc().initWithFrame_(((0, 0), (380, 370)))
        view.addSubview_(self.card)
        self.symbol = A.NSImageView.alloc().initWithFrame_(((153, 294), (74, 66)))
        self.symbol.setImageScaling_(A.NSImageScaleProportionallyUpOrDown)
        self.symbol.setContentTintColor_(A.NSColor.colorWithSRGBRed_green_blue_alpha_(1,.32,.28,1))
        self.card.addSubview_(self.symbol)
        self.heading = label(self.card, 25, A.NSFontWeightBold)
        self.heading.setFrame_(((0, 235), (380, 36)))
        self.detail = label(self.card, 15, color=A.NSColor.secondaryLabelColor())
        self.detail.setFrame_(((12, 136), (356, 94)))
        self.destination = label(self.card, 21, A.NSFontWeightSemibold)
        self.destination.setFrame_(((0, 105), (380, 31)))
        self.code = label(self.card, 14, color=A.NSColor.secondaryLabelColor())
        self.code.setFrame_(((10, 43), (360, 57)))
        self.retry = button(self.card, "Start Again", self, "restart:")
        self.retry.setFrame_(((104, 84), (172, 36)))
        self.status = label(view, 12, A.NSFontWeightMedium)
        self.status.setAlignment_(A.NSTextAlignmentLeft)
        self.status.setLineBreakMode_(A.NSLineBreakByTruncatingTail)
        self.hint = label(view, 12, color=A.NSColor.secondaryLabelColor())
        self.action = button(view, "Pair for Control", self, "act:")
        self.home = button(view, "Home", self, "home:")
        self.mac_name = F.NSHost.currentHost().localizedName() or "this Mac"
        self.missing = button(view, "Pairing stalled or Mac missing?   ›", self, "missing:")
        self.missing.setBordered_(False)
        self.missing.setContentTintColor_(A.NSColor.systemBlueColor())
        self.existing = button(view, "Use Existing Connection   ›", self, "existing:")
        self.existing.setBordered_(False)
        self.existing.setContentTintColor_(A.NSColor.systemBlueColor())
        self.existing.setToolTip_("Use a live Bluetooth connection without advertising a new keyboard")
        self.help = button(view, "?", self, "help:")
        self.help.setBezelStyle_(A.NSBezelStyleHelpButton)
        self.help.setToolTip_("Connection and control instructions")
        self.device = self.controls = None
        self.stalled = False
        self.pairing_since = 0
        self.window.setDelegate_(self)
        self.windowDidResize_(None)

    def windowDidResize_(self, note):
        w, h = self.window.contentView().bounds().size
        self.canvas.setFrame_(((0, 72), (w, h - 72)))
        self.card.setFrameOrigin_(((w - 380) / 2, (h - 72 - 370) / 2 + 72))
        self.status.setFrame_(((16, 39), (w - 184, 18)))
        self.action.setFrame_(((w - 167, 32), (131, 32)))
        self.home.setFrame_(((w - 235, 32), (70, 32)))
        self.help.setFrame_(((w - 34, 35), (24, 25)))
        self.hint.setFrame_(((6, 2), (w - 12, 26)))
        self.missing.setFrame_(self.hint.frame())
        self.existing.setFrame_(self.hint.frame())
        if self.controls:
            self.controls.release()

    @objc.python_method
    def begin(self):
        self.last = self.last_state = self.displayed = None
        self.notice = ""
        self.until = 0
        self.session = Session()
        self.session.worker.start()
        self.tick_(None)

    def restart_(self, sender):
        self.disconnect()
        self.session.stop()
        self.begin()

    @objc.python_method
    def message(self, text):
        self.notice = text
        self.until = time.monotonic() + 4

    @objc.python_method
    def input_blocked(self, kind):
        # A live AirPlay picture and even iOS's Connected label can precede
        # the HID subscriptions. Never queue a gesture for a later session.
        if not self.last:
            return
        if not self.device:
            reason = "Click Pair for Control first."
        elif not self.device.ready():
            reason = "Waiting for Bluetooth input. Click ? for details."
        elif self.last[0] >= self.last[1]:
            reason = "Rotate the iPhone to portrait."
        else:
            reason = "Click Enable Control first."
        self.message(f"{kind} not sent. {reason}")

    @objc.python_method
    def disconnect(self):
        if self.controls:
            self.controls.release()
            self.controls = None
        if self.device:
            self.device.stop()
            self.device = None

    def act_(self, sender):
        self.notice = ""
        if self.controls or (self.device and not self.device.ready()):
            self.disconnect()
        elif not self.device:
            self.start_pairing()
        else:
            if not self.last or not self.session.screen.usable():
                return
            self.controls = Controls(self.device, self.session.screen, self.last)
            self.window.makeFirstResponder_(self.canvas)
        self.tick_(None)

    def home_(self, sender):
        if self.controls and self.controls.valid():
            self.controls.shortcut("cmd+h")
            self.window.makeFirstResponder_(self.canvas)

    @objc.python_method
    def start_pairing(self):
        self.pairing_since = time.monotonic()
        self.device = Peripheral.new()
        self.device.start()

    def existing_(self, sender):
        if self.controls or not self.session.worker.is_alive():
            return
        device = self.device
        if not device:
            self.notice = ""
            self.pairing_since = time.monotonic()
            self.device = Peripheral.new()
            self.device.start(existing=True)
            self.tick_(None)
            return
        link = device.link
        if not link or device.ready():
            return
        sheet = A.NSAlert.new()
        sheet.setMessageText_("Use Existing Connection")
        choices = list(link.candidates) if not device.peer and not link.target else []
        nearby = link.nearby
        can_search = bool(link.manager and not link.scanning and not link.target and not device.peer)
        if choices:
            picker = A.NSPopUpButton.alloc().initWithFrame_pullsDown_(((0, 0), (292, 26)), False)
            picker.addItemWithTitle_("Select your iPhone…")
            names = [name.casefold() for name, _ in choices]
            for index, (name, _) in enumerate(choices, 1):
                unique = names.count(name.casefold()) == 1
                picker.addItemWithTitle_(name if unique else f"{name} ({index})")
                if not unique:
                    picker.itemAtIndex_(index).setEnabled_(False)
            picker.setAutoenablesItems_(False)
            sheet.setAccessoryView_(picker)
            sheet.setInformativeText_(
                "These nearby devices match saved names. Names alone cannot confirm identity. "
                "Choose only your own iPhone. Cancel if macOS asks to pair again." if nearby else
                "Choose only your iPhone. Other devices can appear here. Preview uses an active "
                "Bluetooth link and waits for iOS to subscribe to both input services.")
            sheet.addButtonWithTitle_("Connect" if nearby else "Use Connection")
            sheet.addButtonWithTitle_("Cancel")
        else:
            text = device.progress()
            if can_search:
                text += ("\n\nKeep your iPhone unlocked nearby. Find Saved Device checks nearby "
                         "Bluetooth names against saved devices for eight seconds. You choose "
                         "whether to connect. No names are saved by Preview.")
            sheet.setInformativeText_(text)
            sheet.addButtonWithTitle_("OK")
        if can_search:
            sheet.addButtonWithTitle_("Find Saved Device")

        def choose(result):
            if (self.device is not device or device.link is not link or device.peer
                    or not self.session.worker.is_alive()):
                return
            search_result = A.NSAlertThirdButtonReturn if choices else A.NSAlertSecondButtonReturn
            if can_search and result == search_result:
                link.find_saved()
                return
            if not choices or result != A.NSAlertFirstButtonReturn:
                return
            index = picker.indexOfSelectedItem() - 1
            if 0 <= index < len(choices) and names.count(names[index]) == 1:
                link.choose(choices[index][1], nearby)

        sheet.beginSheetModalForWindow_completionHandler_(self.window, choose)

    def missing_(self, sender):
        # The OS handles pairing. A failed attempt may produce no peripheral
        # callbacks at all. Only subscriptions establish readiness.
        device = self.device
        if not device or device.ready():
            return
        sheet = A.NSAlert.new()
        sheet.setMessageText_("Waiting for Bluetooth input")
        sheet.setInformativeText_(
            f"{device.progress()}\n\n"
            "Confirm matching codes promptly on both devices. The iPhone can show Connected "
            "before pairing finishes.\n\n"
            "If the Mac disappears after Connect, try the accessory picker on iPhone. "
            "Open Settings → Accessibility → Touch → AssistiveTouch → Devices → Bluetooth Devices. "
            f"Look for “{self.mac_name}” or “{LOCAL_NAME}”.\n\n"
            "Wait for Enable Control in Preview. Restart Pairing keeps video on.\n\n"
            "Apple’s iPhone Mirroring ends AirPlay and needs a locked, nearby iPhone "
            "on the same Apple Account.")
        sheet.addButtonWithTitle_("Keep Waiting")
        sheet.addButtonWithTitle_("View Only")
        sheet.addButtonWithTitle_("Open iPhone Mirroring")
        sheet.addButtonWithTitle_("Restart Pairing")

        def choose(result):
            # The phone may finish connecting or disconnect while the sheet is up.
            if not device or self.device is not device or device.ready():
                return
            if result == A.NSAlertSecondButtonReturn:
                self.disconnect()
            elif result == A.NSAlertThirdButtonReturn:
                self.open_mirroring()
            elif result == A.NSAlertFirstButtonReturn + 3 and self.session.worker.is_alive():
                self.disconnect()
                self.start_pairing()

        sheet.beginSheetModalForWindow_completionHandler_(self.window, choose)

    @objc.python_method
    def open_mirroring(self):
        path = "/System/Applications/iPhone Mirroring.app"
        if not F.NSFileManager.defaultManager().fileExistsAtPath_(path):
            self.message("iPhone Mirroring isn’t installed on this Mac.")
            return
        self.disconnect()
        self.session.stop()
        if not A.NSWorkspace.sharedWorkspace().openURL_(F.NSURL.fileURLWithPath_(path)):
            self.message("Couldn’t open iPhone Mirroring.")

    def help_(self, sender):
        alert = A.NSAlert.new()
        alert.setMessageText_("Connect your iPhone")
        alert.setInformativeText_(
            "Use the same trusted Wi-Fi. Allow Local Network access on the Mac. In iPhone "
            "Control Center, open Screen Mirroring and choose " + self.session.name + ".\n\n"
            "On the same Apple Account, click Use Existing Connection. If needed, choose "
            "Connection options → Find Saved Device and select your iPhone.\n\n"
            f"For a new pairing, click Pair for Control. Select “{self.mac_name}” or “{LOCAL_NAME}” "
            "on the iPhone in Settings → Bluetooth. Confirm matching codes.\n\n"
            "For touch, turn on iPhone Settings → Accessibility → Zoom. Leave it on at 1×. "
            "If magnified, double-tap with three fingers. Keep the iPhone upright and unlocked.\n\n"
            "Click Enable Control. Click to tap, drag to swipe or type in a text field. "
            "Option–Delete deletes a word. Use a US English keyboard.\n\n"
            "Close the window to stop. Sessions last up to 10 minutes.\n\n"
            + self.session.playback_status()
            + (f"\n{self.device.progress()}" if self.device else ""))
        alert.beginSheetModalForWindow_completionHandler_(self.window, None)

    @objc.python_method
    def update_panel(self, live, ended, remaining):
        session = self.session
        active = bool(self.controls)
        link = self.device.link if self.device and isinstance(self.device.link, ExistingLink) else None
        self.canvas.setHidden_(not live)
        self.card.setHidden_(live)
        self.retry.setHidden_(not ended)
        self.home.setHidden_(not active)
        self.action.setHidden_(ended)
        self.action.setEnabled_(True)
        self.destination.setStringValue_("")
        self.code.setStringValue_("")
        if ended:
            icon = "wifi.exclamationmark" if session.error else "rectangle.on.rectangle"
            self.heading.setStringValue_("Couldn’t start preview" if session.error else "Preview ended")
            self.detail.setStringValue_(session.error or "Start a new session to mirror your iPhone again.")
        else:
            icon = "rectangle.on.rectangle"
            self.heading.setStringValue_("Mirror your iPhone" if session.pin else "Starting preview…")
            self.detail.setStringValue_("Connect both devices to the same Wi-Fi.\n\nOn your iPhone, open Control Center,\ntap Screen Mirroring and choose")
            self.destination.setStringValue_(session.name if session.pin else "")
            self.code.setStringValue_(f"If asked, enter  {session.pin}" if session.pin else "")
        self.symbol.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_(icon, None))

        status = "Live · View only" if live else ("Waiting for iPhone" if session.pin else "Starting…")
        hint = "Click Pair for Control to use your mouse and keyboard."
        title = "Pair for Control"
        if self.device:
            if active:
                status, title = "Control on", "Stop Control"
                hint = "For taps and swipes, turn on iPhone Accessibility → Zoom at 1×."
            elif self.device.ready():
                title = "Enable Control"
                if live:
                    status = "Live · Input ready"
                self.action.setEnabled_(bool(live and self.last[0] < self.last[1]))
                hint = "Check both links use this iPhone. Turn on Zoom at 1×."
                if not live:
                    hint = "Bluetooth paired. Start Screen Mirroring on the same iPhone."
                elif self.last[0] >= self.last[1]:
                    hint = "Rotate your iPhone to portrait to enable control."
            elif link:
                title = "Stop Waiting"
                status = self.device.status
                if not self.device.kinds:
                    if link.attached:
                        status = "Linked · No input"
                    elif link.target:
                        status = "Connecting…"
                    elif link.scanning:
                        status = "Checking nearby…"
                    elif link.candidates:
                        status = "Select iPhone"
                    elif link.nearby:
                        status = "No match found"
                    elif link.manager:
                        status = "Waiting for link…"
            else:
                title = "Cancel Pairing"
                hint = f"Bluetooth → {self.mac_name} or {LOCAL_NAME}"
                status = self.device.status
                if self.stalled and not self.device.kinds:
                    status = "Live · No Bluetooth input" if live else "No Bluetooth input"
        if ended:
            status, hint = "Offline", "The receiver is off."
        elif remaining is not None:
            status += f"  ·  {remaining // 60}:{remaining % 60:02d}"
        self.action.setTitle_(title)
        self.status.setStringValue_(status)
        self.hint.setStringValue_(self.notice or hint)
        offer = not ended and not self.notice and (not self.device or (link and not self.device.ready()))
        self.existing.setTitle_("Use Existing Connection   ›" if not link else
                                "Choose your iPhone   ›" if link.candidates and not self.device.peer
                                else "Connection options   ›")
        self.existing.setHidden_(not offer)
        self.missing.setHidden_(not self.stalled)
        self.hint.setHidden_(bool(self.stalled or offer))

    def tick_(self, timer):
        s = self.session
        now = time.monotonic()
        ended = not s.worker.is_alive()
        frame = s.screen.frame
        live = not ended and frame is not None and s.screen.usable()
        if not live:
            if self.last:
                self.canvas.setImage_(None)
                self.last = None
                self.disconnect()
            self.displayed = None
        elif self.displayed is not frame:
            self.canvas.setImage_(image_for_frame(frame))
            self.displayed = frame
            self.last = (frame.width, frame.height)
        if ended:
            self.disconnect()
        link = self.device.link if self.device and isinstance(self.device.link, ExistingLink) else None
        if link and (link.scanning or not self.device.ready()):
            link.check(now)
            if link.failure:
                self.device.stop(link.failure)
        if self.device and self.device.error:
            alert = A.NSAlert.new()
            alert.setMessageText_("Control unavailable")
            alert.setInformativeText_(self.device.error)
            self.disconnect()
            alert.beginSheetModalForWindow_completionHandler_(self.window, None)
        if self.controls and not self.controls.valid():
            self.disconnect()
        if now > self.until:
            self.notice = ""
        remaining = max(0, int(s.deadline - now)) if s.deadline else None
        self.stalled = bool(self.device and not link and not self.device.ready()
                            and now - self.pairing_since >= 10 and not self.notice)
        state = (live, ended, remaining, self.last, s.pin, self.notice, bool(self.controls), self.stalled,
                 self.device and (self.device.status, self.device.ready()), link and link.note)
        if self.last_state != state:
            self.update_panel(live, ended, remaining)
            self.last_state = state

    def windowDidResignKey_(self, note):
        if self.controls:
            self.controls.release()

    def windowWillClose_(self, note):
        A.NSApp.terminate_(None)

    def applicationWillTerminate_(self, note):
        self.timer.invalidate()
        self.disconnect()
        self.session.stop()


if __name__ == "__main__":
    app = A.NSApplication.sharedApplication()
    if "--self-test" in sys.argv:
        import av
        from peripheral import device_info, hid_service
        from zeroconf.asyncio import AsyncZeroconf
        device_info()
        hid_service()
        av.CodecContext.create("h264", "r")
        image_for_frame(av.VideoFrame(390, 844, "yuv420p"))
        Preview.new().make_window()
        sys.exit(0)
    app.setActivationPolicy_(A.NSApplicationActivationPolicyRegular)
    delegate = Preview.new()
    app.setDelegate_(delegate)
    app.run()
