"""BetterMirroring welcome screen, preferences and illustrated setup guide."""
from pathlib import Path
from xml.sax.saxutils import escape

import AppKit as A
import Foundation as F
import objc

from control_picker import ControlPicker


AUDIO_CHOICES = ("iPhone", "Mute")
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


def button_shape(bounds):
    """Use the same soft corners at every button height, inset for a one-point stroke."""
    (x, y), (w, h) = A.NSInsetRect(bounds, .5, .5)
    right, bottom = x + w, y + h
    radius = min(w, h) * .4
    # Longer tangent handles than a circular arc give the corners a squircle profile.
    inset = radius / 3
    path = A.NSBezierPath.bezierPath()
    path.moveToPoint_((x + radius, y))
    path.lineToPoint_((right - radius, y))
    path.curveToPoint_controlPoint1_controlPoint2_((right, y + radius), (right - inset, y), (right, y + inset))
    path.lineToPoint_((right, bottom - radius))
    path.curveToPoint_controlPoint1_controlPoint2_(
        (right - radius, bottom), (right, bottom - inset), (right - inset, bottom))
    path.lineToPoint_((x + radius, bottom))
    path.curveToPoint_controlPoint1_controlPoint2_((x, bottom - radius), (x + inset, bottom), (x, bottom - inset))
    path.lineToPoint_((x, y + radius))
    path.curveToPoint_controlPoint1_controlPoint2_((x + radius, y), (x, y + inset), (x + inset, y))
    path.closePath()
    return path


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
            bg, border = (POSITIVE_SOFT, POSITIVE) if self.hover else (POSITIVE, POSITIVE)
        else:
            bg, border = (SOFT, INK) if self.hover else (PAPER, LINE)
        shape = button_shape(self.bounds())
        bg.setFill()
        shape.fill()
        border.setStroke()
        shape.stroke()
        shape.addClip()
        objc.super(SessionButton, self).drawRect_(rect)

    def drawFocusRingMask(self):
        button_shape(self.bounds()).fill()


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
        self.heading.setStringValue_(owner.window.title())
        self.byline = label(self.card, 16, A.NSFontWeightMedium, MUTED)
        self.byline.setStringValue_("by Phone Harness")
        self.byline.setFrame_(((0, 116), (360, 24)))
        self.start = session_button(self.card, "Connect iPhone", owner, "startSession:", primary=True)
        self.start.setFrame_(((104, 50), (152, 42)))
        self.start.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_("airplayvideo", None))
        self.start.setToolTip_("Start an AirPlay receiver, then choose it on the iPhone. Bluetooth control is optional.")
        self.start.setImageHugsTitle_(True)
        self.start.setImagePosition_(A.NSImageRight)
        self.control_row = A.NSView.alloc().initWithFrame_(((20, 24), (320, 64)))
        self.card.addSubview_(self.control_row)
        caption = label(self.control_row, 13, A.NSFontWeightMedium)
        caption.setStringValue_("Bluetooth control")
        caption.setFrame_(((0, 38), (122, 20)))
        self.picker = ControlPicker.new()
        target = session_button(self.control_row, "Choose later", self.picker, "open:")
        target.setFrame_(((128, 31), (188, 33)))
        target_hint = label(self.control_row, 12, color=MUTED)
        target_hint.setFrame_(((0, 0), (320, 20)))
        self.picker.build(target, target_hint)
        self.detail = label(self.card, 14, color=MUTED)
        self.detail.setFrame_(((2, 0), (356, 41)))
        self.guide = label(self.card, 12, color=MUTED)
        self.guide.setFrame_(((0, 241), (360, 18)))
        self.fields = ReceiverCard.alloc().initWithFrame_(((22, 0), (316, 236)))
        self.card.addSubview_(self.fields)
        for y in (187, 139):
            rule = A.NSBox.alloc().initWithFrame_(((16, y), (284, 2)))
            rule.setBoxType_(A.NSBoxSeparator)
            self.fields.addSubview_(rule)
        self.destination = self.row("Receiver", 202)
        self.code = self.row("AirPlay code", 154)
        self.code.setFont_(A.NSFont.monospacedSystemFontOfSize_weight_(17, A.NSFontWeightSemibold))
        heading = label(self.fields, 13, A.NSFontWeightSemibold)
        heading.setStringValue_("Bluetooth control")
        heading.setAlignment_(A.NSTextAlignmentLeft)
        heading.setFrame_(((17, 107), (176, 20)))
        optional = label(self.fields, 12, color=MUTED)
        optional.setStringValue_("Optional")
        optional.setAlignment_(A.NSTextAlignmentRight)
        optional.setFrame_(((200, 107), (99, 20)))

    @objc.python_method
    def layout_card(self):
        w, h = self.bounds().size
        # Keep the receiver, code and both Bluetooth actions together, even at 382 × 480.
        waiting = not self.fields.isHidden()
        extra = 0 if self.detail.isHidden() else 28
        offset = self.fields.frame().size.height - 88 if waiting else 54 + extra
        mark_size = min(112, h - 188 - offset - 32) if waiting else 112
        height = 188 + offset + mark_size
        self.card.setFrame_(((round((w - 360) / 2), round((h - height) / 2)), (360, height)))
        self.mark.setFrame_(((round((360 - mark_size) / 2), 188 + offset), (mark_size, mark_size)))
        self.heading.setFrameOrigin_((0, 138 + offset))
        self.byline.setFrameOrigin_((0, 116 + offset))
        self.start.setFrameOrigin_((104, 50 + offset))
        self.control_row.setFrameOrigin_((20, 24 + extra))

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
        self.detail.setStringValue_(error or "")
        self.detail.setHidden_(not error)
        self.control_row.setHidden_(session is not None)
        self.fields.setHidden_(not ready)
        self.guide.setHidden_(not ready)
        self.guide.setStringValue_("On iPhone, open Control Center → Screen Mirroring")
        self.destination.setStringValue_(session.name if ready else "")
        self.code.setStringValue_(session.pin if ready else "")
        self.start.setHidden_(ready)
        self.start.setEnabled_(session is None)
        self.start.restyle(False)
        if session:
            self.start.setTitle_("Stopping…" if session.stopping else "Starting…")
        else:
            self.start.setTitle_("Connect" if ended else "Connect iPhone")


class SheetBackground(A.NSView):
    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        # AppKit's dirty rect can extend beyond a pane into the fixed header.
        PAPER.setFill()
        A.NSRectFill(self.bounds())


def sheet_text(view, copy, x, y, width, size=14, weight=A.NSFontWeightRegular, color=BODY):
    field = label(view, size, weight, color)
    field.setAlignment_(A.NSTextAlignmentLeft)
    field.setPreferredMaxLayoutWidth_(width)
    field.setFrameOrigin_((x, y))
    set_sheet_text(field, copy)
    return field


def set_sheet_text(field, copy):
    width = field.preferredMaxLayoutWidth()
    style = A.NSMutableParagraphStyle.new()
    style.setLineSpacing_(4)
    field.setAttributedStringValue_(F.NSAttributedString.alloc().initWithString_attributes_(
        copy, {A.NSFontAttributeName: field.font(), A.NSForegroundColorAttributeName: field.textColor(),
               A.NSParagraphStyleAttributeName: style}))
    height = field.cell().cellSizeForBounds_(((0, 0), (width, 2000))).height + 2
    field.setFrameSize_((width, height))


class SetupPage(SheetBackground):
    @objc.python_method
    def text(self, copy, heading=False):
        width = self.bounds().size.width
        if heading:
            field = sheet_text(self, copy, 0, self.y, width, 17, A.NSFontWeightSemibold, INK)
        else:
            field = sheet_text(self, copy, 0, self.y, width)
        self.y = A.NSMaxY(field.frame()) + (6 if heading else 12)

    @objc.python_method
    def picture(self, name, height, description, receiver=None):
        width = self.bounds().size.width
        height = round(height * width / 340)
        item = illustration(self, name, ((0, self.y), (width, height)), description, receiver)
        self.y += height + 28
        return item

    @objc.python_method
    def build(self, receiver):
        self.y = 24
        self.text("1. Start a session", True)
        self.text("Bluetooth control is optional. Choose later keeps control off until you ask. "
                  "Choosing a phone targets only Bluetooth input. The app can’t verify which phone sends video.")
        self.text("Use the same trusted Wi-Fi on both devices. Click Connect iPhone on your Mac, or Connect "
                  "after a session ends. Allow local network access if prompted. Keep your iPhone unlocked.")
        self.y += 14
        self.text("2. Mirror your screen", True)
        self.text("On iPhone, open Control Center and tap Screen Mirroring. Choose the BetterMirroring "
                  "name with the four characters shown on your Mac. Enter the AirPlay code if asked.")
        self.text("After a development reload, select the new receiver shown in each tab. "
                  "Choose Bluetooth control again if you need it.")
        self.mirror = self.picture("mirror", 148, "Screen Mirroring in Control Center and the receiver list", receiver)
        self.text("3. Connect Bluetooth for control", True)
        self.text("For viewing only, click Save Phone once the picture appears. For control, allow Bluetooth access on your Mac.")
        self.text("Already paired? Click Choose Bluetooth target and pick your iPhone. "
                  "Saved targets can be offline. Check the receiver on the iPhone before enabling control.")
        self.text("If the Bluetooth control menu is empty, unlock your iPhone and click Refresh connections. "
                  "Or choose Find by iPhone name and enter the name in Settings → General → About → Name.")
        self.text("For a new phone, click Pair for Control → Start Pairing in its tab. Open Settings → Bluetooth "
                  "on just that iPhone and tap your Mac or PH Keys. Minimize BetterMirroring if the Mac prompt is hidden.")
        self.text("Compare the two Bluetooth codes. Cancel if either is missing or they differ. "
                  "The AirPlay code is separate. Connected on iPhone can appear before input is ready.")
        self.text("Click Pairing Help to choose a saved target or restart pairing. After a delay the button reads "
                  "“Retry or Reconnect”. "
                  "For a selected target, Fix Control retries the same phone. Other tabs can keep mirroring.")
        self.picture("bluetooth", 93, "Example of PH Keys in Bluetooth settings for a new pairing")
        self.text("4. Turn on Zoom for touch", True)
        self.text("On iPhone, open Settings → Accessibility → Zoom. Turn on Zoom and leave it on at 1×. "
                  "If the screen enlarges, double-tap with three fingers to return to normal size.")
        self.picture("zoom", 104, "Zoom enabled at 1× with the three-finger double-tap gesture")
        self.text("5. Control your iPhone", True)
        self.text("Hold your iPhone upright. When Input ready appears, click Check Control. "
                  "Confirm the phone and receiver, then click Enable Control. "
                  "Once you see Control on or Control → your phone’s name, click to tap, drag to swipe or type in a text field.")
        self.text("6. Save your phone", True)
        self.text("Click Save Phone below the picture. Give it a label, then open Devices to reconnect later. "
                  "Choose the new receiver on the iPhone. Select the saved Bluetooth target and confirm it again.")
        self.text("Disconnect Input and Stop Control keep video running. Click the power icon (Stop Session) next to Settings "
                  "to end both connections and leave BetterMirroring open.")
        self.text("7. Add another iPhone", True)
        self.text("Click + to open another tab. Choose a different Bluetooth target for control, then "
                  "click Connect. On that iPhone, mirror to the new receiver code.")
        self.text("Open Devices from the list icon. "
                  "Setup records previous success. Now shows current viewing and control.")
        self.text("With multiple sessions, use Check Control to confirm the input destination. "
                  "The grid shows all receivers. Click a controlled picture to tap or type. "
                  "A view-only picture opens its tab. Multiple Bluetooth links depend on the devices.")
        self.setFrameSize_((self.bounds().size.width, self.y + 14))


class SettingsTab(A.NSButton):
    selected = False

    def drawRect_(self, rect):
        objc.super(SettingsTab, self).drawRect_(rect)
        width, height = self.bounds().size
        thickness = 2 if self.selected else 1
        (INK if self.selected else LINE).setFill()
        A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            ((0, height - thickness), (width, thickness)), thickness / 2, thickness / 2).fill()


class SettingsSheet(A.NSPanel):
    @objc.python_method
    def choices(self, title, items, icons, current, y, action, help_text):
        view = self.preferences
        width = view.bounds().size.width
        sheet_text(view, title, 0, y, width, 17, A.NSFontWeightSemibold, INK)
        buttons = []
        gap = 8
        step = (width + gap) / len(items)
        for i, (name, symbol) in enumerate(zip(items, icons)):
            item = session_button(view, name, self, action)
            item.setFont_(A.NSFont.systemFontOfSize_weight_(14, A.NSFontWeightMedium))
            item.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_(symbol, None))
            item.setImagePosition_(A.NSImageLeft)
            item.setImageHugsTitle_(True)
            left = round(i * step)
            right = round((i + 1) * step) - gap
            item.setFrame_(((left, y + 35), (right - left, 38)))
            item.setTag_(i)
            buttons.append(item)
        self.select(buttons, current)
        return buttons, sheet_text(view, help_text, 0, y + 85, width, color=MUTED)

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
        width, height = view.bounds().size
        margin = 24
        inner = width - 2 * margin
        mark = illustration(view, "phone", ((margin - 5, 18), (46, 46)), "Phone Harness")
        center = A.NSMidY(mark.frame())
        heading = F.NSMutableAttributedString.alloc().initWithString_attributes_(
            "Settings\n", {A.NSFontAttributeName: A.NSFont.systemFontOfSize_weight_(22, A.NSFontWeightSemibold),
                           A.NSForegroundColorAttributeName: INK})
        heading.appendAttributedString_(F.NSAttributedString.alloc().initWithString_attributes_(
            "Better Mirroring by Phone Harness", {A.NSFontAttributeName: A.NSFont.systemFontOfSize_(12),
                                                  A.NSForegroundColorAttributeName: MUTED}))
        title = A.NSTextField.labelWithAttributedString_(heading)
        title.sizeToFit()
        # Account for the extra leading above the larger first line.
        title.setFrameOrigin_((72, round(center - title.frame().size.height / 2 - 1.5)))
        view.addSubview_(title)
        done = session_button(view, "Done", self, "closeSettings:")
        done.setFont_(A.NSFont.systemFontOfSize_weight_(13, A.NSFontWeightMedium))
        done.setFrame_(((width - margin - 66, center - 16), (66, 32)))
        done.setKeyEquivalent_("\r")

        self.tabs = []
        for index, title in enumerate(("Preferences", "Setup")):
            tab = SettingsTab.buttonWithTitle_target_action_(title, self, "changeTab:")
            tab.setTag_(index)
            tab.setBordered_(False)
            tab.setAccessibilityRole_(A.NSAccessibilityRadioButtonRole)
            tab.setAccessibilitySubrole_(A.NSAccessibilityTabButtonSubrole)
            tab.setFrame_(((margin + index * inner / 2, 76), (inner / 2, 42)))
            view.addSubview_(tab)
            self.tabs.append(tab)

        top = A.NSMaxY(self.tabs[0].frame())
        self.preferences = SheetBackground.alloc().initWithFrame_(((margin, top), (inner, height - top)))
        view.addSubview_(self.preferences)
        self.themes, _ = self.choices(
            "Appearance", APPEARANCES, ("circle.lefthalf.filled", "sun.max", "moon"),
            appearance_index(), 26, "changeAppearance:", "System follows your Mac’s appearance.")
        divider = A.NSBox.alloc().initWithFrame_(((0, 157), (inner, 2)))
        divider.setBoxType_(A.NSBoxSeparator)
        self.preferences.addSubview_(divider)
        self.outputs, self.note = self.choices(
            "Audio", AUDIO_CHOICES, ("iphone", "speaker.slash"),
            AUDIO_CHOICES.index(audio_output()), 184, "changeAudio:", self.audio_note())

        # Leave space outside the text column for an always-visible scroll bar.
        self.guide = A.NSScrollView.alloc().initWithFrame_(((margin, top), (width - margin, height - top)))
        self.page = SetupPage.alloc().initWithFrame_(((0, 0), (inner, 1)))
        self.page.build(receiver)
        self.guide.setDrawsBackground_(False)
        self.guide.setHasVerticalScroller_(True)
        self.guide.setAutohidesScrollers_(True)
        self.guide.setDocumentView_(self.page)
        view.addSubview_(self.guide)
        self.changeTab_(self.tabs[0])

    def changeTab_(self, sender):
        self.preferences.setHidden_(sender.tag() != 0)
        self.guide.setHidden_(sender.tag() != 1)
        for tab in self.tabs:
            tab.selected = tab == sender
            tab.setAccessibilityValue_(int(tab.selected))
            tab.setContentTintColor_(INK if tab.selected else MUTED)
            weight = A.NSFontWeightSemibold if tab.selected else A.NSFontWeightMedium
            tab.setFont_(A.NSFont.systemFontOfSize_weight_(14, weight))
            tab.setNeedsDisplay_(True)

    @objc.python_method
    def audio_note(self):
        if audio_output() == "iPhone":
            return "Keep sound on your iPhone next session. If mirroring stops after a minute, try Mute."
        return "Your next session will be silent. Choose iPhone to try playing sound on your phone."

    def changeAppearance_(self, sender):
        index = sender.tag()
        F.NSUserDefaults.standardUserDefaults().setObject_forKey_(APPEARANCES[index], "BetterMirroringAppearance")
        self.select(self.themes, index)
        apply_appearance(index)

    def changeAudio_(self, sender):
        index = sender.tag()
        F.NSUserDefaults.standardUserDefaults().setObject_forKey_(AUDIO_CHOICES[index], "BetterMirroringAudio")
        self.select(self.outputs, index)
        set_sheet_text(self.note, self.audio_note())

    def closeSettings_(self, sender):
        self.sheetParent().endSheet_(self)

    def cancelOperation_(self, sender):
        self.closeSettings_(sender)
