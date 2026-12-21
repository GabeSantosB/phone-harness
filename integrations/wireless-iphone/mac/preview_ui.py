"""Phone Harness welcome screen and the illustrated setup sheet."""
from pathlib import Path
from xml.sax.saxutils import escape

import AppKit as A
import Foundation as F
import objc


def rgb(hex_value, alpha=1):
    return A.NSColor.colorWithSRGBRed_green_blue_alpha_(
        *(int(hex_value[i:i+2], 16) / 255 for i in (0, 2, 4)), alpha)


PAPER = rgb("f6f7f1")
INK = rgb("20231e")
MUTED = rgb("62675e")
GRID = rgb("eaebe5")


def label(view, size, weight=A.NSFontWeightRegular, color=INK):
    item = A.NSTextField.labelWithString_("")
    item.setFont_(A.NSFont.systemFontOfSize_weight_(size, weight))
    item.setTextColor_(color)
    item.setAlignment_(A.NSTextAlignmentCenter)
    item.setLineBreakMode_(A.NSLineBreakByWordWrapping)
    view.addSubview_(item)
    return item


def button(view, title, target, action):
    item = A.NSButton.buttonWithTitle_target_action_(title, target, action)
    view.addSubview_(item)
    return item


class SessionButton(A.NSButton):
    """Keep native button actions and keyboard focus with Phone Cloud's primary and outline styles."""
    tracking = None
    primary = False

    def updateTrackingAreas(self):
        objc.super(SessionButton, self).updateTrackingAreas()
        if self.tracking:
            self.removeTrackingArea_(self.tracking)
        self.tracking = A.NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
            A.NSZeroRect, A.NSTrackingMouseEnteredAndExited | A.NSTrackingActiveInKeyWindow |
            A.NSTrackingInVisibleRect, self, None)
        self.addTrackingArea_(self.tracking)

    def mouseEntered_(self, event):
        self.restyle(True)

    def mouseExited_(self, event):
        self.restyle(False)

    @objc.python_method
    def restyle(self, hover):
        hover = hover and self.isEnabled()
        if self.primary:
            bg, fg = (rgb("e5ede4"), rgb("42694f")) if hover else (INK, PAPER)
            border = fg if hover else INK
        else:
            bg, fg = (rgb("eceee6") if hover else PAPER), INK
            border = INK if hover else rgb("c7cbc0")
        self.layer().setBackgroundColor_(bg.CGColor())
        self.layer().setBorderColor_(border.CGColor())
        self.setContentTintColor_(fg)


def session_button(view, title, target, action, primary=False):
    item = SessionButton.buttonWithTitle_target_action_(title, target, action)
    item.primary = primary
    item.setBordered_(False)
    item.setFont_(A.NSFont.fontWithName_size_("ArialMT", 14 if primary else 13)
                  or A.NSFont.systemFontOfSize_(13))
    item.setWantsLayer_(True)
    item.layer().setBorderWidth_(1)
    item.restyle(False)
    view.addSubview_(item)
    return item


def artwork(name, receiver=None):
    svg = (Path(__file__).parent / "artwork" / (name + ".svg")).read_text(encoding="utf-8")
    if receiver:
        svg = svg.replace("Phone Harness XXXX", escape(receiver))
    image = A.NSImage.alloc().initWithData_(svg.encode("utf-8"))
    if image is None:
        raise ValueError(f"Could not load {name} artwork")
    return image


def illustration(view, name, frame, description, receiver=None):
    item = A.NSImageView.alloc().initWithFrame_(frame)
    item.setImageScaling_(A.NSImageScaleProportionallyUpOrDown)
    item.setImage_(artwork(name, receiver))
    item.setAccessibilityLabel_(description)
    view.addSubview_(item)
    return item


class Paper(A.NSView):
    def drawRect_(self, rect):
        PAPER.setFill()
        A.NSRectFill(rect)
        w, h = self.bounds().size
        GRID.setFill()
        for x in range(int(w / 2) % 40, int(w), 40):
            A.NSRectFill(((x, 0), (.5, h)))
        for y in range(int(h) % 40, int(h), 40):
            A.NSRectFill(((0, y), (w, .5)))


class Welcome(Paper):
    @objc.python_method
    def build(self, owner):
        self.card = A.NSView.alloc().initWithFrame_(((0, 0), (360, 300)))
        self.addSubview_(self.card)
        self.mark = illustration(self.card, "phone", ((124, 188), (112, 112)), "Phone Harness")
        self.heading = label(self.card, 32, A.NSFontWeightBold)
        self.heading.setFrame_(((0, 138), (360, 46)))
        self.start = session_button(self.card, "Start Session", owner, "startSession:", primary=True)
        self.start.setImageHugsTitle_(True)
        self.start.setImagePosition_(A.NSImageRight)
        self.detail = label(self.card, 14, color=MUTED)
        self.detail.setFrame_(((2, 84), (356, 53)))
        self.fields = A.NSView.alloc().initWithFrame_(((22, 18), (316, 96)))
        self.fields.setWantsLayer_(True)
        self.fields.layer().setCornerRadius_(16)
        self.fields.layer().setBackgroundColor_(rgb("ffffff", .92).CGColor())
        self.fields.layer().setBorderColor_(rgb("20231e", .12).CGColor())
        self.fields.layer().setBorderWidth_(1)
        self.card.addSubview_(self.fields)
        rule = A.NSBox.alloc().initWithFrame_(((16, 47), (284, 2)))
        rule.setBoxType_(A.NSBoxSeparator)
        self.fields.addSubview_(rule)
        self.destination = self.row("Receiver", 62)
        self.code = self.row("AirPlay code", 14)
        self.code.setFont_(A.NSFont.monospacedSystemFontOfSize_weight_(17, A.NSFontWeightSemibold))

    @objc.python_method
    def row(self, title, y):
        caption = label(self.fields, 13, color=MUTED)
        caption.setStringValue_(title)
        caption.setAlignment_(A.NSTextAlignmentLeft)
        caption.setFrame_(((17, y), (100, 20)))
        value = label(self.fields, 15, A.NSFontWeightSemibold)
        value.setAlignment_(A.NSTextAlignmentRight)
        value.setFrame_(((116, y - 1), (183, 23)))
        return value

    @objc.python_method
    def show(self, session=None, *, ended=False, error=None):
        ready = bool(session and session.pin and not session.stopping)
        title = "Couldn’t start preview" if error else "Preview ended" if ended else "Mirror your iPhone"
        centered = A.NSMutableParagraphStyle.new()
        centered.setAlignment_(A.NSTextAlignmentCenter)
        self.heading.setAttributedStringValue_(F.NSAttributedString.alloc().initWithString_attributes_(
            title, {A.NSFontAttributeName: A.NSFont.fontWithName_size_("Arial-BoldMT", 32)
                   or self.heading.font(), A.NSKernAttributeName: -1.4,
                   A.NSParagraphStyleAttributeName: centered, A.NSForegroundColorAttributeName: INK}))
        self.detail.setStringValue_(error or ("Mirroring and control are off." if ended else ""))
        self.start.setFrame_(((104, 50 if ended else 81), (152, 42)))
        self.start.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_(
            "arrow.clockwise" if ended else "arrow.right", None))
        self.fields.setHidden_(not ready)
        self.destination.setStringValue_(session.name if ready else "")
        self.code.setStringValue_(session.pin if ready else "")
        self.start.setHidden_(ready)
        self.start.setEnabled_(session is None)
        self.start.restyle(False)
        if session:
            self.start.setTitle_("Stopping…" if session.stopping else "Starting…")
        else:
            self.start.setTitle_("Start Again" if ended else "Start Session")


class SetupPage(A.NSView):
    def isFlipped(self):
        return True

    @objc.python_method
    def text(self, copy, heading=False):
        field = (label(self, 16, A.NSFontWeightSemibold) if heading
                 else label(self, 13, color=rgb("42473f")))
        field.setAlignment_(A.NSTextAlignmentLeft)
        field.setStringValue_(copy)
        field.setPreferredMaxLayoutWidth_(340)
        height = field.cell().cellSizeForBounds_(((0, 0), (340, 2000))).height + 2
        field.setFrame_(((0, self.y), (340, height)))
        self.y += height + (4 if heading else 9)

    @objc.python_method
    def picture(self, name, height, description, receiver=None):
        item = illustration(self, name, ((0, self.y), (340, height)), description, receiver)
        self.y += height + 22
        return item

    @objc.python_method
    def build(self, receiver):
        self.y = 8
        self.text("1. Start a session", True)
        self.text("Connect both devices to the same trusted Wi-Fi. Click Start Session on your Mac. "
                  "Allow local network access if prompted. Keep your iPhone unlocked.")
        self.text("2. Mirror your screen", True)
        self.text("On iPhone, open Control Center and tap Screen Mirroring. Choose the Phone Harness "
                  "name with the four characters shown on your Mac. Enter the AirPlay code if asked.")
        self.mirror = self.picture("mirror", 148, "Screen Mirroring in Control Center and the receiver list", receiver)
        self.text("3. Connect Bluetooth for control", True)
        self.text("For viewing only, skip the remaining steps. To control the same iPhone, allow Bluetooth "
                  "access on your Mac. If you share an Apple Account, try Use Existing Connection first. "
                  "If needed, open Connection options → Find Saved Device and choose your iPhone.")
        self.text("For a new pairing, click Pair for Control. On iPhone, open Settings → Bluetooth. "
                  "Tap your Mac’s name or PH Keys and confirm the matching codes on both devices.")
        self.picture("bluetooth", 93, "Example of PH Keys in Bluetooth settings for a new pairing")
        self.text("4. Turn on Zoom for touch", True)
        self.text("On iPhone, open Settings → Accessibility → Zoom. Turn on Zoom and leave it on at 1×. "
                  "If the screen enlarges, double-tap with three fingers to return to normal size.")
        self.picture("zoom", 104, "Zoom enabled at 1× with the three-finger double-tap gesture")
        self.text("5. Enable control", True)
        self.text("Hold your iPhone upright. Check that video and Bluetooth use the same phone, then "
                  "click Enable Control. Click to tap, drag to swipe or type in a text field.")
        self.text("Stop Control keeps video running. Stop Session ends both connections and leaves "
                  "Phone Harness open.")
        self.setFrameSize_((340, self.y + 14))


class SettingsSheet(A.NSPanel):
    @objc.python_method
    def build(self, receiver):
        self.setTitle_("Settings")
        self.setReleasedWhenClosed_(False)
        self.setBackgroundColor_(PAPER)
        view = self.contentView()
        view.setWantsLayer_(True)
        view.layer().setBackgroundColor_(PAPER.CGColor())
        height = view.bounds().size.height
        heading = label(view, 21, A.NSFontWeightBold)
        heading.setStringValue_("Settings")
        heading.setAlignment_(A.NSTextAlignmentLeft)
        heading.setFrame_(((20, height - 44), (220, 30)))
        done = session_button(view, "Done", self, "closeSettings:")
        done.setFrame_(((286, height - 45), (74, 30)))
        done.setKeyEquivalent_("\r")
        self.page = SetupPage.alloc().initWithFrame_(((0, 0), (340, 1)))
        self.page.build(receiver)
        scroll = A.NSScrollView.alloc().initWithFrame_(((20, 0), (360, height - 56)))
        scroll.setDrawsBackground_(False)
        scroll.setHasVerticalScroller_(True)
        scroll.setAutohidesScrollers_(True)
        scroll.setDocumentView_(self.page)
        view.addSubview_(scroll)

    def closeSettings_(self, sender):
        self.sheetParent().endSheet_(self)

    def cancelOperation_(self, sender):
        self.closeSettings_(sender)
