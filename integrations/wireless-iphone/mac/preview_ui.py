"""Phone Harness welcome screen and the illustrated setup sheet."""
from pathlib import Path
from xml.sax.saxutils import escape

import AppKit as A
import Foundation as F
import objc

from mac_audio import AUDIO_CHOICES, player


APPEARANCES = ("System", "Light", "Dark")
NATIVE_THEMES = (None, A.NSAppearanceNameAqua, A.NSAppearanceNameDarkAqua)


def audio_output():
    choice = F.NSUserDefaults.standardUserDefaults().stringForKey_("BetterMirroringAudio")
    return choice if choice in AUDIO_CHOICES else "Mute"


def appearance_index():
    value = F.NSUserDefaults.standardUserDefaults().stringForKey_("BetterMirroringAppearance")
    return APPEARANCES.index(value) if value in APPEARANCES else 0


def apply_appearance(index):
    name = NATIVE_THEMES[index]
    # A nil override keeps all windows and sheets following changes in macOS.
    A.NSApp.setAppearance_(A.NSAppearance.appearanceNamed_(name) if name else None)


def rgb(hex_value):
    return A.NSColor.colorWithSRGBRed_green_blue_alpha_(
        *(int(hex_value[i:i+2], 16) / 255 for i in (0, 2, 4)), 1)


def dark(appearance):
    return appearance.bestMatchFromAppearancesWithNames_(NATIVE_THEMES[1:]) == A.NSAppearanceNameDarkAqua


def color(day, night):
    light_color, dark_color = rgb(day), rgb(night)
    return A.NSColor.colorWithName_dynamicProvider_(
        None, lambda appearance: dark_color if dark(appearance) else light_color)


PAPER = color("f6f7f1", "191c19")
INK = color("20231e", "e5e9df")
MUTED = color("62675e", "9da598")
GRID = color("eaebe5", "242824")
LINE = color("c7cbc0", "42483e")
SOFT = color("eceee6", "252a24")
SURFACE = color("ffffff", "222621")
BODY = color("42473f", "c7cbc0")
POSITIVE = color("42694f", "a5c5aa")
POSITIVE_SOFT = color("e5ede4", "25342a")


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
        self.hover = hover and self.isEnabled()
        self.setContentTintColor_((POSITIVE if self.hover else PAPER) if self.primary else INK)
        self.setNeedsDisplay_(True)

    def drawRect_(self, rect):
        # Resolve dynamic colors when drawing, including macOS appearance changes.
        if self.primary:
            bg, border = (POSITIVE_SOFT, POSITIVE) if self.hover else (INK, INK)
        else:
            bg, border = (SOFT, INK) if self.hover else (PAPER, LINE)
        border.setFill()
        A.NSRectFill(self.bounds())
        bg.setFill()
        A.NSRectFill(A.NSInsetRect(self.bounds(), 1, 1))
        objc.super(SessionButton, self).drawRect_(rect)


def session_button(view, title, target, action, primary=False):
    item = SessionButton.buttonWithTitle_target_action_(title, target, action)
    item.primary = primary
    item.setBordered_(False)
    item.setFont_(A.NSFont.fontWithName_size_("ArialMT", 14 if primary else 13)
                  or A.NSFont.systemFontOfSize_(13))
    item.restyle(False)
    view.addSubview_(item)
    return item


def artwork(name, receiver=None):
    svg = (Path(__file__).parent / "artwork" / (name + ".svg")).read_text(encoding="utf-8")
    if receiver:
        svg = svg.replace("BetterMirroring XXXX", escape(receiver))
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


class ReceiverCard(A.NSView):
    def drawRect_(self, rect):
        path = A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            A.NSInsetRect(self.bounds(), .5, .5), 16, 16)
        SURFACE.setFill()
        path.fill()
        LINE.setStroke()
        path.stroke()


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
        self.detail.setFrame_(((2, 96), (356, 41)))
        self.fields = ReceiverCard.alloc().initWithFrame_(((22, 18), (316, 96)))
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
        title = "Couldn’t start session" if error else "Preview ended" if ended else "Mirror your iPhone"
        centered = A.NSMutableParagraphStyle.new()
        centered.setAlignment_(A.NSTextAlignmentCenter)
        self.heading.setAttributedStringValue_(F.NSAttributedString.alloc().initWithString_attributes_(
            title, {A.NSFontAttributeName: A.NSFont.fontWithName_size_("Arial-BoldMT", 32)
                   or self.heading.font(), A.NSKernAttributeName: -1.4,
                   A.NSParagraphStyleAttributeName: centered, A.NSForegroundColorAttributeName: INK}))
        # Even an empty NSTextField intercepts clicks over Start Session.
        detail = error or ("Mirroring and control are off." if ended else "")
        self.detail.setStringValue_(detail)
        self.detail.setHidden_(not detail)
        self.start.setFrame_(((104, 50 if detail else 81), (152, 42)))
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
                 else label(self, 13, color=BODY))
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
        self.text("On iPhone, open Control Center and tap Screen Mirroring. Choose the BetterMirroring "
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
                  "BetterMirroring open.")
        self.setFrameSize_((340, self.y + 14))


class SheetBackground(A.NSView):
    def drawRect_(self, rect):
        PAPER.setFill()
        A.NSRectFill(rect)


class SettingsSheet(A.NSPanel):
    @objc.python_method
    def choices(self, title, items, current, y, action):
        view = self.contentView()
        caption = label(view, 14, A.NSFontWeightMedium)
        caption.setStringValue_(title)
        caption.setAlignment_(A.NSTextAlignmentLeft)
        caption.setFrame_(((20, y + 3), (106, 23)))
        buttons = []
        for i, name in enumerate(items):
            item = session_button(view, name, self, action)
            item.setFrame_(((132 + 76 * i, y), (76, 30)))
            item.setTag_(i)
            buttons.append(item)
        self.select(buttons, current)
        return buttons

    @objc.python_method
    def select(self, buttons, index):
        for button in buttons:
            button.primary = button.tag() == index
            button.setAccessibilityLabel_(button.title() + (", selected" if button.primary else ""))
            button.restyle(False)

    @objc.python_method
    def build(self, receiver):
        self.setTitle_("Settings")
        self.setReleasedWhenClosed_(False)
        self.setBackgroundColor_(PAPER)
        self.setContentView_(SheetBackground.alloc().initWithFrame_(self.contentView().bounds()))
        view = self.contentView()
        height = view.bounds().size.height
        illustration(view, "phone", ((15, height - 57), (46, 46)), "Phone Harness")
        heading = label(view, 21, A.NSFontWeightBold)
        heading.setStringValue_("Settings")
        heading.setAlignment_(A.NSTextAlignmentLeft)
        heading.setFrame_(((68, height - 35), (205, 27)))
        brand = label(view, 12, color=MUTED)
        brand.setStringValue_("Better Mirroring by Phone Harness")
        brand.setAlignment_(A.NSTextAlignmentLeft)
        brand.setFrame_(((68, height - 54), (214, 18)))
        done = session_button(view, "Done", self, "closeSettings:")
        done.setFrame_(((286, height - 48), (74, 30)))
        done.setKeyEquivalent_("\r")
        self.themes = self.choices("Appearance", APPEARANCES, appearance_index(),
                                   height - 102, "changeAppearance:")
        self.outputs = self.choices("Audio", AUDIO_CHOICES, AUDIO_CHOICES.index(audio_output()),
                                    height - 144, "changeAudio:")
        self.note = label(view, 12, color=MUTED)
        self.note.setAlignment_(A.NSTextAlignmentLeft)
        self.note.setFrame_(((20, height - 200), (340, 53)))
        self.audio_note()
        divider = A.NSBox.alloc().initWithFrame_(((20, height - 208), (340, 2)))
        divider.setBoxType_(A.NSBoxSeparator)
        view.addSubview_(divider)
        scroll = A.NSScrollView.alloc().initWithFrame_(((20, 0), (360, height - 214)))
        self.page = SetupPage.alloc().initWithFrame_(((0, 0), (340, 1)))
        self.page.build(receiver)
        scroll.setDrawsBackground_(False)
        scroll.setHasVerticalScroller_(True)
        scroll.setAutohidesScrollers_(True)
        scroll.setDocumentView_(self.page)
        view.addSubview_(scroll)

    @objc.python_method
    def audio_note(self):
        choice = audio_output()
        if choice == "Mac" and not player():
            message = "Mac playback requires UxPlay and GStreamer. Install them or choose iPhone or Mute."
        elif choice == "Mac":
            message = "Next session uses the Mac’s sound output through UxPlay. Playback is experimental."
        elif choice == "iPhone":
            message = "Next session requests sound on iPhone. Some iOS versions may stop mirroring after a minute."
        else:
            message = "Next session mirrors video without sound. This also silences the iPhone while mirroring."
        self.note.setStringValue_(message)

    def changeAppearance_(self, sender):
        index = sender.tag()
        F.NSUserDefaults.standardUserDefaults().setObject_forKey_(APPEARANCES[index], "BetterMirroringAppearance")
        self.select(self.themes, index)
        apply_appearance(index)

    def changeAudio_(self, sender):
        index = sender.tag()
        F.NSUserDefaults.standardUserDefaults().setObject_forKey_(AUDIO_CHOICES[index], "BetterMirroringAudio")
        self.select(self.outputs, index)
        self.audio_note()

    def closeSettings_(self, sender):
        self.sheetParent().endSheet_(self)

    def cancelOperation_(self, sender):
        self.closeSettings_(sender)
