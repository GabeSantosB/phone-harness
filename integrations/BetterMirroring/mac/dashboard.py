"""One window, independent receiver tabs, and a grid of their live canvases."""
import math

import AppKit as A
import Foundation as F
import objc

from preview_ui import INK, LINE, MUTED, PAPER, POSITIVE, ReceiverCard, button, label, session_button


class BoardSurface(A.NSView):
    def drawRect_(self, rect):
        PAPER.setFill()
        A.NSRectFill(self.bounds())
        LINE.setFill()
        w, h = self.bounds().size
        A.NSRectFill(((0, h - 42), (w, 1)))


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
        self.tab = session_button(board.tabs, "", board, "select:")
        self.card = TileCard.new()
        board.tiles.addSubview_(self.card)
        self.open = session_button(self.card, "", board, "select:")
        self.open.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_("arrow.up.right", None))
        self.open.setImagePosition_(A.NSImageRight)
        self.open.setImageHugsTitle_(True)
        self.canvas = type(pane.canvas).new()
        self.canvas.owner = pane
        self.canvas.setImageScaling_(A.NSImageScaleProportionallyUpOrDown)
        self.card.addSubview_(self.canvas)
        self.empty = label(self.card, 13, color=MUTED)
        self.status = label(self.card, 12, A.NSFontWeightMedium)
        self.status.setLineBreakMode_(A.NSLineBreakByTruncatingTail)

    def layout(self, x, y, width, height):
        self.card.setFrame_(((x, y), (width, height)))
        self.open.setFrame_(((12, height - 39), (width - 24, 28)))
        self.canvas.setFrame_(((10, 36), (width - 20, height - 84)))
        self.empty.setFrame_(((8, height / 2 - 24), (width - 16, 40)))
        self.status.setFrame_(((8, 10), (width - 16, 18)))

    def update(self, pane, selected):
        session = pane.session
        code = session.name.split()[-1] if session else "Setup"
        self.tab.setTitle_(code)
        self.tab.setAccessibilityLabel_(f"Receiver {code}" if session else "Connection setup")
        self.tab.primary = selected
        self.tab.restyle(False)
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
        self.root = BoardSurface.alloc().initWithFrame_(first.view.bounds())
        self.window.setContentView_(self.root)
        self.tabs = A.NSView.new()
        self.strip = scroll_area(self.root, self.tabs)
        self.tiles = GridDocument.new()
        self.grid = scroll_area(self.root, self.tiles)
        self.grid.setHasVerticalScroller_(True)
        self.plus = icon(self.root, self, "add:", "plus", "Add iPhone")
        self.toggle = icon(self.root, self, "toggle:", "square.grid.2x2", "Show all phones")
        self.close = icon(self.root, self, "closeTab:", "xmark", "Close setup tab")
        self.panes = []
        self.in_grid = False
        self.current = first
        self.attach(first)

    @objc.python_method
    def attach(self, pane):
        pane.dashboard = self
        pane.view.setClipsToBounds_(True)
        self.root.addSubview_(pane.view)
        pane.tile = Tile(self, pane)
        self.panes.append(pane)
        self.show(pane)

    @objc.python_method
    def multiple(self):
        return sum(p.session is not None for p in self.panes) > 1

    @objc.python_method
    def release_contacts(self):
        for pane in self.panes:
            if pane.controls:
                pane.controls.release()

    @objc.python_method
    def show(self, pane, grid=False):
        self.release_contacts()
        self.window.makeFirstResponder_(None)
        picker = self.current.welcome.picker
        if picker.timer:
            picker.reset()
            self.current.last_state = None
        self.current, self.in_grid = pane, grid
        self.layout()
        if not grid:
            pane.tile.tab.scrollRectToVisible_(pane.tile.tab.bounds())
            if pane.controls:
                self.window.makeFirstResponder_(pane.canvas)

    def add_(self, sender):
        if self.window.attachedSheet():
            return
        for pane in self.panes:
            if pane.session is None:
                self.show(pane)
                return
        pane = type(self.current).new()
        pane.make_window(self.window)
        pane.welcome.show(ended=True)
        self.attach(pane)

    def select_(self, sender):
        for pane in self.panes:
            if sender in (pane.tile.tab, pane.tile.open):
                self.show(pane)
                return

    def closeTab_(self, sender):
        pane = self.current
        if pane.session or len(self.panes) == 1 or self.in_grid:
            return
        pane.welcome.picker.reset()
        self.panes.remove(pane)
        for view in (pane.view, pane.tile.tab, pane.tile.card):
            view.removeFromSuperview()
        self.show(self.panes[-1])

    def toggle_(self, sender):
        self.show(self.current, not self.in_grid)

    def settings_(self, sender):
        self.current.settings_(sender)

    @objc.python_method
    def layout(self):
        w, h = self.root.bounds().size
        n = len(self.panes)
        bar = 42 if n > 1 or self.current.session else 0
        if not bar:
            self.in_grid = False
        body = ((0, 0), (w, h - bar))
        closable = n > 1 and not self.current.session and not self.in_grid
        for control in (self.strip, self.toggle, self.plus):
            control.setHidden_(not bar)
        self.close.setHidden_(not closable)
        self.close.setFrame_(((w - 114, h - 37), (30, 32)))
        self.toggle.setFrame_(((w - 80, h - 37), (32, 32)))
        self.toggle.setContentTintColor_(POSITIVE if self.in_grid else INK)
        self.toggle.setToolTip_("Return to tab" if self.in_grid else "Show all phones")
        self.toggle.setAccessibilityLabel_(self.toggle.toolTip())
        self.plus.setFrame_(((w - 42, h - 37), (32, 32)))
        self.strip.setFrame_(((12, h - bar), (w - (132 if closable else 100), bar)))
        self.tabs.setFrameSize_((max(n * 76, self.strip.bounds().size.width), bar))
        self.grid.setHidden_(not self.in_grid)
        self.grid.setFrame_(body)
        width, height = self.grid.contentSize()
        cols = min(n, max(2, int(width // 190)))
        rows = math.ceil(n / cols)
        tw = math.floor((width - 12) / cols)
        th = max(248, math.floor((height - 12) / rows))
        self.tiles.setFrameSize_((width, max(height, rows * th + 12)))
        for index, pane in enumerate(self.panes):
            pane.view.setHidden_(self.in_grid or self.current is not pane)
            pane.view.setFrame_(body)
            pane.layout()
            tile = pane.tile
            tile.tab.setFrame_(((index * 76, 6), (70, 30)))
            tile.layout(12 + index % cols * tw, 12 + index // cols * th, tw - 12, th - 12)
            tile.update(pane, not self.in_grid and pane is self.current)
            if self.in_grid:
                tile.canvas.setImage_(pane.canvas.image())
            else:
                tile.canvas.setImage_(None)
