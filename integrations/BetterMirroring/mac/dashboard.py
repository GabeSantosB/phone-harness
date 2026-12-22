"""One window, independent receiver tabs, and a grid of their live canvases."""
import math

import AppKit as A
import Foundation as F
import objc

from preview_ui import INK, LINE, MUTED, PAPER, POSITIVE, SOFT, ReceiverCard, button, label, session_button
from reload_state import parse_layout
from devices import Devices, PhoneBook
from cloud_ui import CLOUD, CloudPane, CloudPicker


class BoardSurface(A.NSView):
    def drawRect_(self, rect):
        PAPER.setFill()
        A.NSRectFill(self.bounds())
        LINE.setFill()
        w, h = self.bounds().size
        A.NSRectFill(((0, h - 42), (w, 1)))
        SOFT.setFill()
        A.NSRectFill(((0, h - 41), (w, 41)))


class ReceiverTab(A.NSView):
    """Draw a raised tab with curved shoulders that meet the content surface."""
    selected = hover = False
    tracking = None
    cloud = False

    def updateTrackingAreas(self):
        objc.super(ReceiverTab, self).updateTrackingAreas()
        if self.tracking:
            self.removeTrackingArea_(self.tracking)
        self.tracking = A.NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
            A.NSZeroRect, A.NSTrackingMouseEnteredAndExited | A.NSTrackingActiveInKeyWindow |
            A.NSTrackingInVisibleRect, self, None)
        self.addTrackingArea_(self.tracking)

    def mouseEntered_(self, event):
        self.hover = True
        self.setNeedsDisplay_(True)

    def mouseExited_(self, event):
        self.hover = False
        self.setNeedsDisplay_(True)

    def drawRect_(self, rect):
        w, h = self.bounds().size
        if self.selected:
            path = A.NSBezierPath.bezierPath()
            path.moveToPoint_((0, 0))
            path.curveToPoint_controlPoint1_controlPoint2_((9, 10), (6, 0), (9, 4))
            path.lineToPoint_((9, h - 11))
            path.curveToPoint_controlPoint1_controlPoint2_((20, h), (9, h - 4), (13, h))
            path.lineToPoint_((w - 20, h))
            path.curveToPoint_controlPoint1_controlPoint2_((w - 9, h - 11), (w - 13, h), (w - 9, h - 4))
            path.lineToPoint_((w - 9, 10))
            path.curveToPoint_controlPoint1_controlPoint2_((w, 0), (w - 9, 4), (w - 6, 0))
            PAPER.setFill()
            path.fill()
            LINE.setStroke()
            path.stroke()
        elif self.hover:
            PAPER.setFill()
            A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                A.NSInsetRect(self.bounds(), 6, 3), 8, 8).fill()
        else:
            LINE.setFill()
            A.NSRectFill(((w - 5, 9), (1, h - 18)))
        if self.cloud:
            CLOUD.setFill()
            A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                ((19, 1), (w - 38, 2)), 1, 1).fill()


class GridDocument(A.NSView):
    def isFlipped(self):
        return True


class TileCard(ReceiverCard):
    focused = False

    def drawRect_(self, rect):
        objc.super(TileCard, self).drawRect_(rect)
        if self.focused:
            POSITIVE.setStroke()
            outline = A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                A.NSInsetRect(self.bounds(), 1, 1), 16, 16)
            outline.setLineWidth_(2)
            outline.stroke()


def scroll_area(parent, document):
    scroll = A.NSScrollView.new()
    scroll.setAutomaticallyAdjustsContentInsets_(False)
    scroll.setDrawsBackground_(False)
    scroll.setAutohidesScrollers_(True)
    scroll.setDocumentView_(document)
    parent.addSubview_(scroll)
    return scroll


def icon(view, owner, action, symbol, title):
    item = button(view, "", owner, action)
    item.setBordered_(False)
    item.setImagePosition_(A.NSImageOnly)
    item.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_(symbol, None))
    item.setContentTintColor_(INK)
    item.setAccessibilityLabel_(title)
    item.setToolTip_(title)
    return item


class Tile:
    def __init__(self, board, pane):
        self.header = ReceiverTab.new()
        board.tabs.addSubview_(self.header)
        self.tab = button(self.header, "", board, "select:")
        self.tab.setBordered_(False)
        self.tab.setAccessibilityRole_(A.NSAccessibilityRadioButtonRole)
        self.tab.setImagePosition_(A.NSImageLeft)
        self.tab.setImageHugsTitle_(True)
        self.tab.cell().setLineBreakMode_(A.NSLineBreakByTruncatingTail)
        self.close = icon(self.header, board, "closeTab:", "xmark", "Close tab")
        self.close.setSymbolConfiguration_(
            A.NSImageSymbolConfiguration.configurationWithPointSize_weight_(10, A.NSFontWeightMedium))
        self.card = TileCard.new()
        board.tiles.addSubview_(self.card)
        self.open = session_button(self.card, "", board, "select:")
        self.open.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_("arrow.up.right", None))
        self.open.setImagePosition_(A.NSImageRight)
        self.open.setImageHugsTitle_(True)
        self.header.cloud = isinstance(pane, CloudPane)
        if self.header.cloud:
            self.retry = session_button(self.card, "Reconnect", pane, "reconnect:", True)
        else:
            self.canvas = type(pane.canvas).new()
            self.canvas.owner = pane
            self.canvas.setImageScaling_(A.NSImageScaleProportionallyUpOrDown)
            self.card.addSubview_(self.canvas)
        self.empty = label(self.card, 13, color=MUTED)
        self.status = label(self.card, 12, A.NSFontWeightMedium)
        self.status.setLineBreakMode_(A.NSLineBreakByTruncatingTail)

    def layout_header(self, index, width):
        self.header.setFrame_(((index * width, 0), (width, 35)))
        self.tab.setFrame_(((9, 2), (width - 43, 30)))
        self.close.setFrame_(((width - 35, 5), (24, 24)))

    def layout(self, x, y, width, height):
        self.card.setFrame_(((x, y), (width, height)))
        self.open.setFrame_(((12, height - 39), (width - 24, 28)))
        if self.header.cloud:
            self.retry.setFrame_(((width / 2 - 58, height / 2 - 18), (116, 36)))
        else:
            self.canvas.setFrame_(((10, 36), (width - 20, height - 84)))
        self.empty.setFrame_(((8, height / 2 - 24), (width - 16, 40)))
        self.status.setFrame_(((8, 10), (width - 16, 18)))

    def update(self, pane, selected):
        self.header.selected = selected
        self.header.setNeedsDisplay_(True)
        self.tab.setAccessibilityValue_(int(selected))
        self.tab.setAccessibilitySelected_(selected)
        self.tab.setFont_(A.NSFont.systemFontOfSize_weight_(12, A.NSFontWeightSemibold if selected else A.NSFontWeightRegular))
        if self.header.cloud:
            phone = pane.link.phone
            name = f"Cloud · {phone.label} · {phone.system}"
            self.tab.setTitle_(phone.label)
            self.tab.setAccessibilityLabel_(name)
            self.tab.setToolTip_(name)
            self.tab.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_("cloud.fill", None))
            self.tab.setContentTintColor_(CLOUD)
            self.close.setToolTip_("Close tab" if pane.finished else "Disconnect viewer · Session keeps running")
            self.close.setAccessibilityLabel_(f"Close {name}" if pane.finished else
                                              f"Disconnect {name} without ending the session")
            self.open.setTitle_("☁  " + phone.label)
            self.open.cell().setLineBreakMode_(A.NSLineBreakByTruncatingTail)
            self.open.setAccessibilityLabel_(f"Open {name}")
            self.retry.setHidden_(pane.retry.isHidden())
            self.retry.setAccessibilityLabel_(f"Reconnect {name}")
            self.empty.setHidden_(pane.viewer is not None or not pane.retry.isHidden())
            self.empty.setStringValue_(pane.message.stringValue())
            self.status.setTextColor_(CLOUD)
            self.status.setStringValue_(pane.status.stringValue())
            self.status.setToolTip_(pane.status.stringValue())
            return
        session = pane.session
        code = session.name.split()[-1] if session else "Setup"
        self.tab.setTitle_(code)
        self.tab.setAccessibilityLabel_(f"Receiver {code}" if session else "Connection setup")
        self.tab.setToolTip_(None)
        if pane.phone.label:
            self.tab.setToolTip_(pane.phone.title(code))
            self.tab.setAccessibilityLabel_(pane.phone.title(code))
            if pane.controls:
                self.tab.setTitle_(f"{code} · {pane.phone.label}")
                if self.tab.fittingSize().width > self.tab.bounds().size.width:
                    self.tab.setTitle_(code)
        self.tab.setContentTintColor_(INK if selected else MUTED)
        self.tab.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_(
            "iphone" if session else "plus.rectangle", None))
        title = f"Close receiver {code}" if session else "Close setup tab"
        self.close.setAccessibilityLabel_(title)
        self.close.setToolTip_(title)
        self.open.setTitle_(f"Open {code}" if session else "Connect")
        self.empty.setHidden_(bool(pane.last))
        self.canvas.setHidden_(not pane.last)
        self.empty.setStringValue_(pane.status.stringValue() if session else "No active session")
        text = pane.status.stringValue() if pane.controls else "View only" if pane.last else ""
        self.status.setStringValue_(text)
        self.status.setToolTip_(text)
        self.status.setTextColor_(POSITIVE if pane.controls else MUTED)
        self.canvas.setAccessibilityLabel_(f"Receiver {code}. {text}")


class Dashboard(F.NSObject):
    @objc.python_method
    def build(self, first):
        self.window = first.window
        self.first = first
        self.root = BoardSurface.alloc().initWithFrame_(first.view.bounds())
        self.window.setContentView_(self.root)
        self.tabs = A.NSView.new()
        self.strip = scroll_area(self.root, self.tabs)
        self.tiles = GridDocument.new()
        self.grid = scroll_area(self.root, self.tiles)
        self.grid.setHasVerticalScroller_(True)
        self.plus = icon(self.root, self, "add:", "plus", "Add a local iPhone or cloud phone")
        self.add_menu = A.NSMenu.new()
        for title, symbol, action in (("Local iPhone", "iphone", "addLocal:"),
                                      ("Cloud Phone…", "cloud", "addCloud:")):
            item = self.add_menu.addItemWithTitle_action_keyEquivalent_(title, action, "")
            item.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_(symbol, None))
            item.setTarget_(self)
        self.toggle = icon(self.root, self, "toggle:", "square.grid.2x2", "Show all phones")
        self.directory = icon(self.root, self, "devices:", "list.bullet", "Local devices")
        self.book = PhoneBook()
        self.listing = Devices.new()
        self.listing.build(self)
        self.clouds = CloudPicker.new()
        self.clouds.build(self)
        self.panes = []
        self.in_grid = False
        self.current = first
        self.attach(first)

    def devices_(self, sender):
        if self.window.attachedSheet():
            return
        self.release_contacts()
        self.window.makeFirstResponder_(None)
        self.reset_picker()
        self.listing.setHidden_(False)
        self.layout()

    @objc.python_method
    def attach(self, pane):
        pane.dashboard = self
        if not isinstance(pane, CloudPane):
            pane.welcome.picker.saved_choices = pane.saved_choices
            pane.welcome.picker.assigned_to = pane.assigned_to
        pane.view.setClipsToBounds_(True)
        self.root.addSubview_(pane.view)
        pane.tile = Tile(self, pane)
        self.panes.append(pane)
        self.show(pane)

    @objc.python_method
    def showing(self, pane):
        return (self.current is pane and not self.in_grid
                and self.listing.isHidden() and self.clouds.isHidden())

    @objc.python_method
    def multiple(self):
        return sum(p.session is not None for p in self.panes) > 1

    @objc.python_method
    def release_contacts(self):
        for pane in self.panes:
            if pane.controls:
                pane.controls.release()

    @objc.python_method
    def reset_picker(self):
        if not isinstance(self.current, CloudPane):
            picker = self.current.welcome.picker
            if picker.timer:
                picker.reset()
            self.current.last_state = None

    @objc.python_method
    def show(self, pane, grid=False):
        self.listing.setHidden_(True)
        self.clouds.dismiss()
        self.release_contacts()
        self.window.makeFirstResponder_(None)
        self.reset_picker()
        self.current, self.in_grid = pane, grid
        self.layout()
        if not grid:
            pane.tile.header.scrollRectToVisible_(pane.tile.header.bounds())
            if isinstance(pane, CloudPane):
                if pane.viewer:
                    self.window.makeFirstResponder_(pane.viewer)
            elif pane.controls:
                self.window.makeFirstResponder_(pane.canvas)

    def add_(self, sender):
        if self.window.attachedSheet():
            return
        self.release_contacts()
        self.add_menu.popUpMenuPositioningItem_atLocation_inView_(None, (0, -2), self.plus)

    def addLocal_(self, sender):
        self.show(self.blank_tab())

    def addCloud_(self, sender):
        self.release_contacts()
        self.window.makeFirstResponder_(None)
        self.reset_picker()
        self.clouds.setHidden_(False)
        self.layout()
        self.clouds.refresh_(None)

    @objc.python_method
    def cloud_tab(self, phone):
        # A cloud phone keeps its catalog identity across session changes.
        return next((p for p in self.panes if isinstance(p, CloudPane)
                     and p.link.phone.key == phone.key), None)

    @objc.python_method
    def open_cloud(self, phone, minutes):
        pane = self.cloud_tab(phone)
        if pane:
            self.show(pane)
            if pane.changing or pane.already_open(phone):
                return
        else:
            pane = CloudPane.new()
            pane.build(self, phone)
            self.attach(pane)
        pane.begin(phone, minutes)

    @objc.python_method
    def blank_tab(self):
        for pane in self.panes:
            if not isinstance(pane, CloudPane) and pane.session is None and not pane.welcome.picker.selection:
                return pane
        return self.new_tab()

    @objc.python_method
    def new_tab(self):
        pane = type(self.first).new()
        pane.make_window(self.window)
        pane.welcome.show(ended=True)
        self.attach(pane)
        return pane

    @objc.python_method
    def restore(self, value):
        saved = parse_layout(value)
        if not saved:
            return
        selected, grid, slots = saved
        for i, previous in enumerate(slots):
            pane = self.panes[0] if i == 0 else self.new_tab()
            if previous != "-":
                # Reopen listeners only. The phone initiates a fresh AirPlay
                # connection and the user chooses where control goes again.
                pane.reloaded_from = previous
                pane.startSession_(None)
        self.show(self.panes[selected], grid)

    def select_(self, sender):
        for pane in self.panes:
            if sender in (pane.tile.tab, pane.tile.open):
                self.show(pane)
                return

    def closeTab_(self, sender):
        pane = next((p for p in self.panes if sender == p.tile.close), None)
        if not pane or self.window.attachedSheet():
            return
        if isinstance(pane, CloudPane):
            if pane.changing and not pane.link.sid and not pane.finished:
                pane.notice("Waiting for start confirmation…")
                return
            self.remove(pane)
            return
        session = pane.session
        if session and pane.last:
            alert = A.NSAlert.new()
            alert.setMessageText_(f"Close {session.name}?")
            alert.setInformativeText_("This ends video and control for this receiver.")
            alert.addButtonWithTitle_("Close Tab")
            alert.addButtonWithTitle_("Cancel")

            def finish(result):
                if result == A.NSAlertFirstButtonReturn and pane.session is session:
                    self.remove(pane)

            alert.beginSheetModalForWindow_completionHandler_(self.window, finish)
        else:
            self.remove(pane)

    @objc.python_method
    def remove(self, pane):
        if pane not in self.panes:
            return
        if pane.session:
            pane.close_when_stopped = len(self.panes) > 1
            pane.stopSession_(None)
            return
        if len(self.panes) == 1:
            if not isinstance(pane, CloudPane):
                return
            self.new_tab()
        if isinstance(pane, CloudPane):
            pane.shutdown()
        else:
            pane.welcome.picker.reset()
        index = self.panes.index(pane)
        self.panes.remove(pane)
        for view in (pane.view, pane.tile.header, pane.tile.card):
            view.removeFromSuperview()
        if self.current is pane:
            self.show(self.panes[min(index, len(self.panes) - 1)], self.in_grid)
        else:
            self.layout()

    def toggle_(self, sender):
        self.show(self.current, not self.in_grid)

    def settings_(self, sender):
        owner = self.first if isinstance(self.current, CloudPane) else self.current
        owner.settings_(sender)
        if owner.setup and (isinstance(self.current, CloudPane) or not self.clouds.isHidden()):
            owner.setup.changeTab_(owner.setup.cloud_tab)

    @objc.python_method
    def layout(self):
        w, h = self.root.bounds().size
        listing = not self.listing.isHidden() or not self.clouds.isHidden()
        n = len(self.panes)
        bar = 42
        body = ((0, 0), (w, h - bar))
        for control in (self.strip, self.toggle, self.plus, self.directory):
            control.setHidden_(listing)
        self.directory.setFrame_(((w - 118, h - 37), (32, 32)))
        self.toggle.setFrame_(((w - 80, h - 37), (32, 32)))
        self.toggle.setContentTintColor_(POSITIVE if self.in_grid else INK)
        self.toggle.setToolTip_("Return to tab" if self.in_grid else "Show all phones")
        self.toggle.setAccessibilityLabel_(self.toggle.toolTip())
        self.plus.setFrame_(((w - 42, h - 37), (32, 32)))
        self.strip.setFrame_(((3, h - bar), (w - 126, bar)))
        tab_width = max(110, min(160, int((w - 126) / n)))
        self.tabs.setFrameSize_((max(n * tab_width, w - 126), bar))
        self.grid.setHidden_(not self.in_grid or listing)
        self.grid.setFrame_(body)
        width, height = self.grid.contentSize()
        cols = min(n, max(2, int(width // 190)))
        rows = math.ceil(n / cols)
        tw = math.floor((width - 12) / cols)
        th = max(248, math.floor((height - 12) / rows))
        self.tiles.setFrameSize_((width, max(height, rows * th + 12)))
        for index, pane in enumerate(self.panes):
            pane.view.setHidden_(listing or self.in_grid or self.current is not pane)
            pane.view.setFrame_(body)
            tile = pane.tile
            tile.layout_header(index, tab_width)
            tile.layout(12 + index % cols * tw, 12 + index // cols * th, tw - 12, th - 12)
            pane.layout()
            tile.update(pane, not self.in_grid and pane is self.current)
            tile.close.setHidden_(n == 1 and not pane.session and not isinstance(pane, CloudPane))
            if isinstance(pane, CloudPane):
                continue
            if self.in_grid:
                tile.canvas.setImage_(pane.canvas.image())
            else:
                tile.canvas.setImage_(None)
        self.listing.refresh()
        if not self.clouds.isHidden():
            self.clouds.resize()
