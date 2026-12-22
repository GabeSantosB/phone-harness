"""An optional, one-session Bluetooth target. AirPlay never uses this selection."""
from collections import Counter
import time

import AppKit as A
import CoreBluetooth as CB
import Foundation as F
import objc

from existing import ExistingLink, paired_names


class ControlPicker(F.NSObject):
    link = selection = timer = None
    anchor = completion = None
    searching_name = False

    @objc.python_method
    def build(self, button, hint):
        self.button, self.hint = button, hint
        button.setAccessibilityRole_(A.NSAccessibilityPopUpButtonRole)
        button.setAccessibilityLabel_("Bluetooth control")
        button.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_("chevron.down", None))
        button.setImagePosition_(A.NSImageRight)
        button.setImageHugsTitle_(True)
        button.cell().setLineBreakMode_(A.NSLineBreakByTruncatingTail)
        self.refresh()

    @objc.python_method
    def refresh(self):
        name = self.selection[0] if self.selection else "Choose later"
        self.button.setTitle_(name)
        self.button.setAccessibilityValue_(name)
        self.button.setToolTip_(f"Bluetooth control only · {name}. AirPlay video is selected separately.")
        self.hint.setStringValue_("Input goes to this phone. Choose video separately." if self.selection
                                  else "Start AirPlay video separately on your iPhone.")

    @objc.python_method
    def reset(self):
        if self.timer:
            self.timer.invalidate()
            self.timer = None
        if self.link:
            self.link.stop()
        self.link = self.selection = None
        self.anchor = self.completion = None
        self.searching_name = False
        self.refresh()

    @objc.python_method
    def present(self, anchor, completion):
        self.open_(anchor)
        if self.timer:
            self.anchor, self.completion = anchor, completion
            anchor.setTitle_("Cancel search")

    def open_(self, sender):
        # Only an explicit click may ask for Bluetooth access. No HID service,
        # connection request or nearby scan just for opening the menu.
        if self.timer:
            self.reset()
            return
        if not self.link or self.link.failure:
            self.reset()
            self.link = ExistingLink.new()
            self.link.start()
        self.link.check_at = 0
        self.wait_for_results()

    @objc.python_method
    def wait_for_results(self):
        self.timeout = time.monotonic() + 10
        self.button.setTitle_("Cancel search")
        self.hint.setStringValue_("Looking nearby for 8 seconds…" if self.link.scanning
                                  else "Checking Bluetooth connections…")
        self.timer = F.NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            .1, self, "poll:", None, True)

    def poll_(self, timer):
        if not self.link or timer != self.timer:
            return
        link = self.link
        now = time.monotonic()
        link.check(now)
        if not link.failure and (link.scanning or link.manager.state() == CB.CBManagerStateUnknown):
            if now < self.timeout:
                if not link.scanning and now > self.timeout - 9:
                    self.hint.setStringValue_("Allow Bluetooth access if your Mac asks.")
                return
            link.failure = "Bluetooth did not respond."
        self.timer.invalidate()
        self.timer = None
        self.refresh()
        anchor = self.anchor or self.button
        window = anchor.window()
        if window and window.isKeyWindow() and not window.attachedSheet() and not anchor.isHiddenOrHasHiddenAncestor():
            menu = self.menu()
            menu.popUpMenuPositioningItem_atLocation_inView_(
                None, (0, anchor.bounds().size.height + 4), anchor)
        if self.searching_name:
            return
        self.finish()

    @objc.python_method
    def finish(self):
        if not self.timer and self.completion:
            done = self.completion
            selected = bool(self.selection)
            done(self.take(), selected)
        elif not self.timer and not self.selection:
            self.reset()

    def findSaved_(self, sender):
        if self.link:
            self.selection = None
            self.link.find_saved(phones_only=True)
            if self.link.scanning:
                self.wait_for_results()
            else:
                self.hint.setStringValue_("No uniquely named saved phones found.")

    def findByName_(self, sender):
        link = self.link
        if not link:
            return
        window = (self.anchor or self.button).window()
        alert = A.NSAlert.new()
        alert.setMessageText_("Find your iPhone nearby")
        alert.setInformativeText_(
            "Unlock the iPhone and turn on Bluetooth. Enter its exact name from Settings → General → About → Name. "
            "After the eight-second search, choose only your phone. A name alone can’t verify identity.\n\n"
            "If it stays hidden, try Use Existing Connection with one session open. "
            "For a new pairing, click Pair for Control and open Settings → Bluetooth on the iPhone.")
        field = A.NSTextField.alloc().initWithFrame_(((0, 0), (290, 26)))
        field.setPlaceholderString_("iPhone name")
        field.setAccessibilityLabel_("iPhone Bluetooth name")
        alert.setAccessoryView_(field)
        alert.addButtonWithTitle_("Search")
        alert.addButtonWithTitle_("Cancel")
        self.searching_name = True
        self.selection = None

        def search(result):
            if self.link is not link:
                return
            self.searching_name = False
            name = field.stringValue().strip()
            if name and result == A.NSAlertFirstButtonReturn:
                link.find_saved(query=name)
                if link.scanning:
                    self.wait_for_results()
                    return
            self.finish()

        alert.beginSheetModalForWindow_completionHandler_(window, search)
        alert.window().makeFirstResponder_(field)

    @objc.python_method
    def menu(self):
        menu = A.NSMenu.new()
        menu.setAutoenablesItems_(False)

        def item(text, action=None):
            entry = menu.addItemWithTitle_action_keyEquivalent_(text, action, "")
            entry.setTarget_(self)
            entry.setEnabled_(bool(action))
            return entry

        default = item("Choose later", "selectTarget:")
        default.setState_(A.NSControlStateValueOff if self.selection else A.NSControlStateValueOn)
        menu.addItem_(A.NSMenuItem.separatorItem())
        link = self.link
        if link.failure or link.manager.state() != CB.CBManagerStatePoweredOn:
            item("Bluetooth unavailable")
            item("Turn on Bluetooth and allow BetterMirroring in")
            item("System Settings → Privacy & Security → Bluetooth")
            return menu
        # Don't require "iPhone" in the name or a classic Bluetooth pairing.
        # Filter known accessories, but include unclassified live BLE links.
        saved = paired_names(phones_only=True)
        accessories = paired_names() - saved
        candidates = [(name, peer) for name, peer in link.candidates
                      if name.casefold() not in accessories]
        counts = Counter(name.casefold() for name, _ in candidates)
        if candidates:
            item("Nearby name matches" if link.nearby else "Connected Bluetooth devices")
        else:
            item("No nearby match. Keep iPhone unlocked." if link.nearby else "No connected devices found")
        for name, peer in candidates:
            if counts[name.casefold()] != 1:
                item(f"{name} (duplicate name)")
                continue
            option = item(name, "selectTarget:")
            option.setRepresentedObject_((name, peer, link.nearby))
            if self.selection and self.selection[1].identifier() == peer.identifier():
                option.setState_(A.NSControlStateValueOn)
        menu.addItem_(A.NSMenuItem.separatorItem())
        item("Find by iPhone name…", "findByName:")
        if saved:
            item("Find saved phones…", "findSaved:")
        item("Refresh connections", "refreshList:")
        return menu

    def refreshList_(self, sender):
        if self.link:
            self.selection = None
            self.link.deadline = self.link.check_at = 0
            self.wait_for_results()

    def selectTarget_(self, sender):
        self.selection = sender.representedObject()
        self.refresh()

    @objc.python_method
    def take(self):
        """Transfer only a revalidated peer to the HID service, or stay view-only."""
        reserved = None
        if self.selection:
            name, peer, nearby = self.selection
            if (name == (peer.name() or "").strip() and self.link.reserve(peer, nearby)):
                reserved, self.link = self.link, None
        self.reset()
        return reserved
