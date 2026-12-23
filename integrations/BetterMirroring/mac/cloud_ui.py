"""Native phone chooser and one isolated interactive owner viewer per cloud tab."""
from pathlib import Path
import threading
import time

import AppKit as A
import Foundation as F
import objc
import WebKit as W

import cloud_client as api
from devices import ListDocument, active_phones, line
from preview_ui import INK, MUTED, PAPER, ReceiverCard, color, icon, label, session_button


CLOUD = color("315eb4", "94bdff")

VIEWER_LAYOUT = Path(__file__).with_name("cloud_viewer.js").read_text(encoding="utf-8")


def main(callback):
    F.NSOperationQueue.mainQueue().addOperationWithBlock_(callback)


def background(operation, complete):
    def worker():
        try:
            result = operation()
        except (Exception, SystemExit) as error:
            main(lambda error=error: complete(None, error))
        else:
            main(lambda: complete(result, None))
    threading.Thread(target=worker, daemon=True).start()


def confirm(window, title, detail, action, accepted):
    alert = A.NSAlert.new()
    alert.setMessageText_(title)
    alert.setInformativeText_(detail)
    alert.addButtonWithTitle_(action)
    alert.addButtonWithTitle_("Cancel")
    alert.beginSheetModalForWindow_completionHandler_(
        window, lambda choice: accepted() if choice == A.NSAlertFirstButtonReturn else None)


def confirm_start(window, phone, minutes, accepted):
    if phone.temporary:
        detail = "Temporary Android starts fresh. Its data is discarded when the session ends."
    elif phone.platform == "android":
        detail = "Saved Android keeps your data between sessions."
    else:
        detail = f"iPhone · {phone.id}"
    confirm(window, f"Start {phone.display_name()} for {minutes} min?",
            f"{detail}\nThis uses your Phone Harness Cloud plan or credits. "
            "Closing the tab keeps the session running. Use the power button to end it early.",
            "Start Session", accepted)


def ending(window, phone, accepted, sid=None):
    name = phone.display_name(sid)
    warning = "This discards the temporary phone’s data. " if phone.temporary else ""
    confirm(window, f"End the session on {name}?",
            warning + "This stops the cloud phone for every viewer and any CLI scripts using this session. "
            "To leave it running, close the tab instead.", "End Session", accepted)


def power(parent, owner):
    b = session_button(parent, "", owner, "endSession:")
    b.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_("power", None))
    b.setImagePosition_(A.NSImageOnly)
    b.setToolTip_("End Cloud Session")
    b.setAccessibilityLabel_("End Cloud Session")
    return b


class PhoneChooser(A.NSView):
    """One entry point. Local choices never wait on the cloud catalog."""
    @objc.python_method
    def build(self, board):
        self.board = board
        self.title = line(self, "Add a phone", 0, 0, 180, 23, bold=True)
        self.done = session_button(self, "Done", self, "done:")
        self.new_local = session_button(self, "Set up a new iPhone", board, "addLocal:", True)
        self.new_local.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_("plus", None))
        self.new_local.setImagePosition_(A.NSImageLeft)
        self.new_local.setImageHugsTitle_(True)
        self.new_local.setToolTip_("Mirror a local iPhone with AirPlay")
        self.note = label(self, 12, color=MUTED)
        self.note.setStringValue_("Closing a cloud tab keeps the session running. Use the power button to end it.")
        self.scroll = A.NSScrollView.new()
        self.scroll.setHasVerticalScroller_(True)
        self.scroll.setAutohidesScrollers_(True)
        self.scroll.setDrawsBackground_(False)
        self.document = ListDocument.new()
        self.scroll.setDocumentView_(self.document)
        self.addSubview_(self.scroll)
        self.cloud_header = A.NSView.new()
        line(self.cloud_header, "Phone Harness Cloud", 0, 25, 210, 15, CLOUD, True)
        self.identity = line(self.cloud_header, "", 0, 0, 180, 12, MUTED)
        self.settings = icon(self.cloud_header, board, "settings:", "gearshape", "Cloud settings")
        self.refresh = icon(self.cloud_header, self, "refresh:", "arrow.clockwise", "Refresh cloud phones")
        self.info = label(self.document, 13, color=MUTED)
        self.info.setAlignment_(A.NSTextAlignmentLeft)
        self.sign = session_button(self.document, "Sign In…", self, "signIn:")
        self.document.addSubview_(self.cloud_header)
        self.job = None
        self.rows = {}
        self.local_rows = {}
        self.catalog = []
        self.stopping = False
        self.setHidden_(True)
        board.root.addSubview_(self)

    def drawRect_(self, rect):
        PAPER.setFill()
        A.NSRectFill(rect)

    @objc.python_method
    def resize(self):
        w, h = self.board.root.bounds().size
        self.setFrame_(self.board.root.bounds())
        width = min(w - 32, 500)
        x = round((w - width) / 2)
        saved = list(self.board.book.saved.values())
        viewport = min(500, h - 178)
        compact = viewport < 400
        step, row = (56, 50) if compact else (74, 66)
        title_y, detail_y = (25, 5) if compact else (34, 10)
        local_y = 26 if compact else 32
        cloud_y = local_y + (step * len(saved) if saved else 32) + (8 if compact else 12)
        rows_y = cloud_y + (44 if compact else 58)
        show_sign = not self.sign.isHidden()
        height = rows_y + step * len(self.catalog) if self.catalog else cloud_y + (144 if show_sign else 104)
        top = round((h + viewport + 178) / 2)
        self.title.setFrame_(((x, top - 52), (width - 80, 32)))
        self.done.setFrame_(((x + width - 66, top - 52), (66, 32)))
        self.new_local.setFrame_(((x, top - 108), (width, 40)))
        self.scroll.setFrame_(((x, top - 125 - viewport), (width, viewport)))
        self.note.setFrame_(((x, top - 171 - viewport), (width, 40)))
        for child in list(self.document.subviews()):
            if child not in (self.cloud_header, self.info, self.sign):
                child.removeFromSuperview()
        self.rows.clear()
        self.local_rows.clear()
        self.document.setFrameSize_((width, height))
        width = self.scroll.contentSize().width
        self.document.setFrameSize_((width, height))
        line(self.document, "Saved on this Mac", 0, 3, width, 15, INK, True)
        if not saved:
            line(self.document, self.board.book.error or "No saved iPhones yet.", 0, 31, width, 13, MUTED)
        active = active_phones(self.board)
        for i, phone in enumerate(saved):
            pane = active.get(phone)
            card = ReceiverCard.alloc().initWithFrame_(((0, local_y + step * i), (width, row)))
            self.document.addSubview_(card)
            detail = pane.session.name if pane else "Local iPhone"
            line(card, phone.label, 14, title_y, width - 138, 14, bold=True)
            line(card, detail, 14, detail_y, width - 138, 12, MUTED)
            action = "Open" if pane else "Reconnect" if phone.viewed else "Set up"
            enter = session_button(card, action, self, "local:")
            enter.setFrame_(((width - 108, row / 2 - 16), (96, 32)))
            enter.setAccessibilityLabel_(f"{action} {phone.label} on this Mac")
            self.local_rows[enter] = phone
        self.cloud_header.setFrame_(((0, cloud_y), (width, 48)))
        self.identity.setFrame_(((0, 5), (width - 90, 19)))
        self.refresh.setFrame_(((width - 78, 10), (32, 32)))
        self.settings.setFrame_(((width - 36, 10), (34, 34)))
        self.info.setFrame_(((0, cloud_y + 51), (width, 51)))
        self.sign.setFrame_(((0, cloud_y + 107), (100, 32)))
        for i, phone in enumerate(self.catalog):
            card = ReceiverCard.alloc().initWithFrame_(((0, rows_y + step * i), (width, row)))
            self.document.addSubview_(card)
            room = width - (155 if phone.sid else 117)
            name = phone.display_name()
            title = line(card, name, 14, title_y, room, 14, bold=True)
            title.setLineBreakMode_(A.NSLineBreakByTruncatingMiddle)
            title.setToolTip_(f"{name} · {phone.detail}")
            state = phone.state.replace("_", " ").capitalize()
            if phone.platform == "android" and phone.available and not phone.sid:
                state = "Starts fresh" if phone.temporary else "Keeps your data"
            line(card, f"{phone.detail} · {state}", 14, detail_y, room, 12, CLOUD if phone.sid else MUTED)
            if phone.sid:
                stop = power(card, self)
                stop.setFrame_(((width - 45, row / 2 - 17), (32, 34)))
                stop.setAccessibilityLabel_(f"End session on {name}, {phone.detail}")
                self.rows[stop] = phone
            if phone.available:
                action = "Open" if phone.sid else "Start…"
                button = session_button(card, action, self, "choose:")
                button.setFrame_(((width - (130 if phone.sid else 93), row / 2 - 17), (78, 34)))
                button.setAccessibilityLabel_(f"{action} {name}, {phone.detail}")
                self.rows[button] = phone

    def local_(self, sender):
        phone = self.local_rows.get(sender)
        if (not self.stopping and phone and self.board.book.saved.get(phone.slot) is phone):
            self.board.listing.open_phone(phone, active_phones(self.board).get(phone))

    @objc.python_method
    def display(self, message="", identity="", sign=False):
        self.identity.setStringValue_(identity)
        self.identity.setToolTip_(identity)
        self.info.setStringValue_(message)
        self.sign.setHidden_(not sign)
        self.new_local.setEnabled_(not self.stopping)
        self.info.setHidden_(bool(self.catalog))
        self.refresh.setEnabled_(not self.stopping)
        self.done.setEnabled_(not self.stopping)
        self.settings.setEnabled_(not self.stopping)
        self.resize()

    @objc.python_method
    def task(self, operation, complete):
        if self.job:
            self.job.set()
        cancel = self.job = threading.Event()

        def finish(result, error):
            if not cancel.is_set():
                self.job = None
                complete(result, error)
        background(lambda: operation(cancel), finish)

    def refresh_(self, sender):
        if self.stopping:
            return
        self.catalog = []
        self.display("Loading phones…")
        self.task(lambda _: api.catalog(), self.loaded)

    @objc.python_method
    def loaded(self, result, error):
        if error:
            self.display(api.explain(error), sign=isinstance(error, api.SignInRequired)
                         or getattr(error, "status", None) == 401)
            return
        account, self.catalog, _ = result
        self.display("No cloud phones available.", account)

    def signIn_(self, sender):
        self.display("Opening sign-in…")

        def login(cancel):
            def present(url, code):
                def show():
                    if not cancel.is_set():
                        self.display(f"Approve sign-in in your browser.\nYour code is {code}.")
                        A.NSWorkspace.sharedWorkspace().openURL_(F.NSURL.URLWithString_(url))
                main(show)
            api.sign_in(cancel, present)

        def complete(_, error):
            if error:
                self.display(api.explain(error), sign=True)
            else:
                self.refresh_(None)
        self.task(login, complete)

    def done_(self, sender):
        if not self.stopping:
            self.board.show(self.board.current)

    @objc.python_method
    def dismiss(self):
        if self.job:
            self.job.set()
            self.job = None
        self.catalog = []
        self.local_rows.clear()
        self.rows.clear()
        self.setHidden_(True)

    def choose_(self, sender):
        phone = self.rows.get(sender)
        if not phone:
            return
        existing = self.board.cloud_tab(phone)
        if existing and existing.changing:
            self.board.show(existing)
            return
        if phone.sid:
            self.board.open_cloud(phone, None)
            return
        try:
            minutes = api.duration()
        except api.Problem as error:
            self.catalog = []
            self.display(str(error))
            return
        confirm_start(self.window(), phone, minutes, lambda: self.board.open_cloud(phone, minutes))

    def endSession_(self, sender):
        phone = self.rows.get(sender)
        if not phone:
            return

        def stop():
            self.stopping = True
            self.catalog = []
            self.display("Ending session…")

            def finish(_, error):
                self.stopping = False
                if error:
                    self.display("Couldn’t confirm the session ended. Refresh to check.\n" + api.explain(error))
                else:
                    tab = self.board.cloud_tab(phone)
                    if tab and tab.link.sid == phone.sid:
                        tab.ended()
                    self.refresh_(None)
            self.task(lambda _: api.Connection(phone).end(), finish)
        ending(self.window(), phone, stop)


# Display order, accessibility label, compact SF Symbol and full button width.
BUTTON_STYLE = {
    "nav.home": ("Home", "house", 82),
    "nav.back": ("Back", "chevron.left", 62),
    "nav.recents": ("Recents", "rectangle.on.rectangle", 74),
    "device.wake": ("Wake", "sun.max", 60),
    "input.keyboard": ("Keyboard", "keyboard", 86),
    "screen.capture": ("Screenshot", "camera", 102),
    "device.rotate": ("Rotate", "rotate.right", 72),
}


class PhoneViewer(W.WKWebView):
    """Reflect interaction in the tab strip without intercepting WebKit input."""

    @objc.python_method
    def engage(self):
        pane = self.navigationDelegate()
        if pane and pane.viewer is self:
            pane.dashboard.engage(pane)

    def mouseDown_(self, event):
        self.engage()
        objc.super(PhoneViewer, self).mouseDown_(event)

    def keyDown_(self, event):
        self.engage()
        objc.super(PhoneViewer, self).keyDown_(event)

    def scrollWheel_(self, event):
        self.engage()
        objc.super(PhoneViewer, self).scrollWheel_(event)


class CloudPane(F.NSObject):
    """WebKit owns direct screen input. The native buttons use this cloud session's API."""
    session = controls = device = None

    @objc.python_method
    def build(self, board, phone):
        self.dashboard = board
        self.link = api.Connection(phone)
        self.view = A.NSView.new()
        self.spinner = A.NSProgressIndicator.new()
        self.spinner.setStyle_(A.NSProgressIndicatorStyleSpinning)
        self.spinner.setDisplayedWhenStopped_(False)
        self.view.addSubview_(self.spinner)
        self.name = label(self.view, 21, A.NSFontWeightSemibold)
        self.name.setLineBreakMode_(A.NSLineBreakByTruncatingTail)
        self.message = label(self.view, 14, color=MUTED)
        self.status = label(self.view, 12, A.NSFontWeightMedium, CLOUD)
        self.status.setAlignment_(A.NSTextAlignmentLeft)
        self.status.setLineBreakMode_(A.NSLineBreakByTruncatingTail)
        self.retry = session_button(self.view, "Reconnect", self, "reconnect:", True)
        self.stop = icon(self.view, self, "endSession:", "power", "End Cloud Session")
        self.settings = icon(self.view, board, "settings:", "gearshape", "Cloud settings")
        self.refresh = session_button(self.view, "Reconnect", self, "reconnect:")
        self.refresh.setToolTip_("Reconnect the viewer to this running session")
        self.refresh.setAccessibilityLabel_("Reconnect cloud viewer")
        self.divider = A.NSBox.new()
        self.divider.setBoxType_(A.NSBoxSeparator)
        self.view.addSubview_(self.divider)
        self.actions = {}
        self.clear_buttons()
        self.viewer = None
        self.timer = None
        self.disposed = self.busy = self.finished = self.changing = False
        self.deadline = self.next_check = 0
        self.notice("Opening…" if phone.sid else "Starting…")

    @objc.python_method
    def notice(self, text, retry=False, loading=False):
        phone = self.link.phone
        source = "Cloud" if phone.platform == "ios" else f"Cloud · {phone.detail}"
        status = f"{source} · {text}"
        if loading or (phone.platform == "android" and text == "Viewer open"):
            status = source
        elif self.viewer and text != "Viewer open":
            status = text
        self.status.setStringValue_(status)
        if retry or self.viewer:
            self.spinner.stopAnimation_(None)
        else:
            self.spinner.startAnimation_(None)
        self.status.setToolTip_(f"{source} · {text}")
        name = phone.display_name(self.link.sid)
        self.name.setStringValue_(name)
        self.name.setToolTip_(name)
        self.message.setStringValue_(text)
        self.retry.setHidden_(not retry)
        self.position_message()
        self.retry.setAccessibilityLabel_(f"Reconnect {name}")
        self.stop.setEnabled_(bool(self.link.sid) and not self.finished and not self.changing)
        self.refresh.setHidden_(self.viewer is None)
        if hasattr(self, "tile"):
            self.tile.update(self, self.dashboard.current is self)

    @objc.python_method
    def already_open(self, phone):
        return bool(phone.sid and self.link.sid == phone.sid and not self.finished and self.retry.isHidden())

    @objc.python_method
    def begin(self, phone, minutes):
        # Replace the session, not the pane. Operations started on the old
        # connection must never update the replacement viewer or its controls.
        self.unload()
        self.link = link = api.Connection(phone)
        self.finished = False
        self.changing = self.busy = True
        self.notice("Opening…" if phone.sid else "Starting…")
        if not self.timer:
            self.timer = F.NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                1, self, "tick:", None, True)

        def finish(_, error):
            if self.disposed or self.link is not link or self.finished:
                return
            self.changing = self.busy = False
            if error:
                self.ended(api.explain(error))
            else:
                self.notice("Connecting…")
                self.poll()
        background(lambda: link.open(minutes), finish)

    @objc.python_method
    def poll(self):
        if self.busy or self.finished or self.disposed:
            return
        self.busy = True
        need = self.viewer is None
        link = self.link

        def finish(result, error):
            if self.disposed or self.link is not link or self.finished:
                return
            self.busy = False
            if isinstance(error, api.Ended):
                self.ended()
            elif error:
                self.unload()
                self.notice(api.explain(error), retry=True)
            elif isinstance(result, api.Loading):
                self.unload()
                self.notice(result.text, loading=True)
                self.next_check = time.monotonic() + 2
            elif need:
                self.load(result)
            elif self.viewer is None and self.retry.isHidden():
                # Reconnect was clicked during the periodic session check.
                self.poll()
            else:
                self.next_check = time.monotonic() + 12
        background(lambda: link.check(need), finish)

    def tick_(self, timer):
        if self.finished or self.changing or not self.retry.isHidden():
            return
        if self.viewer and time.time() >= self.deadline:
            self.unload()
            self.notice("Checking session…")
            self.next_check = 0
            self.poll()
        elif time.monotonic() >= self.next_check:
            self.poll()

    @objc.python_method
    def load(self, grant):
        config = W.WKWebViewConfiguration.new()
        config.setWebsiteDataStore_(W.WKWebsiteDataStore.nonPersistentDataStore())
        config.setMediaTypesRequiringUserActionForPlayback_(W.WKAudiovisualMediaTypeNone)
        if self.link.phone.platform == "ios":
            script = W.WKUserScript.alloc().initWithSource_injectionTime_forMainFrameOnly_(
                VIEWER_LAYOUT, W.WKUserScriptInjectionTimeAtDocumentEnd, True)
            config.userContentController().addUserScript_(script)
        self.viewer = PhoneViewer.alloc().initWithFrame_configuration_(self.view.bounds(), config)
        self.viewer.setUnderPageBackgroundColor_(PAPER)
        self.viewer.setNavigationDelegate_(self)
        self.viewer.setAllowsBackForwardNavigationGestures_(False)
        self.viewer.setAccessibilityLabel_("Cloud phone " + self.link.phone.display_name(self.link.sid))
        self.deadline = grant.expires
        self.next_check = time.monotonic() + 12
        self.notice("Connecting viewer…")
        self.layout()
        self.viewer.loadRequest_(F.NSURLRequest.requestWithURL_(F.NSURL.URLWithString_(grant.url)))

    def webView_decidePolicyForNavigationAction_decisionHandler_(self, view, action, decide):
        url = action.request().URL().absoluteString()
        ok = view == self.viewer and action.targetFrame() and api.viewer_allowed(url, self.link.phone.platform)
        decide(W.WKNavigationActionPolicyAllow if ok else W.WKNavigationActionPolicyCancel)

    def webView_decidePolicyForNavigationResponse_decisionHandler_(self, view, response, decide):
        http = response.response()
        if response.isForMainFrame() and getattr(http, "statusCode", lambda: 200)() >= 400:
            decide(W.WKNavigationResponsePolicyCancel)
            self.viewer_failed(view)
            return
        decide(W.WKNavigationResponsePolicyAllow)

    def webView_didFinishNavigation_(self, view, nav):
        if view == self.viewer:
            self.notice("Viewer open")
            self.fetch_buttons(view)
            if self.dashboard.showing(self):
                self.view.window().makeFirstResponder_(view)

    @objc.python_method
    def fetch_buttons(self, viewer):
        link, expires = self.link, self.deadline

        def finish(buttons, error):
            if self.link is not link or self.viewer is not viewer or self.disposed:
                return
            self.clear_buttons()
            if error:
                self.notice("Controls unavailable")
            else:
                self.buttons = buttons
                for op, (title, symbol, _) in BUTTON_STYLE.items():
                    if op not in buttons.offered:
                        continue
                    item = session_button(self.view, title, self, "phoneAction:")
                    item.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_(symbol, None))
                    item.setToolTip_(title)
                    item.setAccessibilityLabel_(title)
                    self.actions[op] = item
            self.layout()
            self.tile.update(self, self.dashboard.current is self)
        background(lambda: link.buttons(expires), finish)

    @objc.python_method
    def clear_buttons(self):
        self.buttons = None
        self.sending = False
        for item in self.actions.values():
            item.removeFromSuperview()
        self.actions.clear()

    def phoneAction_(self, sender):
        op = next((key for key, button in self.actions.items() if sender == button), None)
        if op and self.dashboard.showing(self):
            self.run_action(op, sender)

    @objc.python_method
    def actions_visible(self):
        return self.dashboard.showing(self) or self.dashboard.tools.active(self)

    @objc.python_method
    def run_action(self, op, sender):
        if op not in self.actions or not self.actions_visible() or self.sending:
            return
        buttons = self.buttons
        if op != "device.rotate":
            self.press(buttons, op)
            return
        menu = A.NSMenu.new()
        for direction in api.ORIENTATIONS:
            name = direction.replace("_", " ").title()
            item = menu.addItemWithTitle_action_keyEquivalent_(name + "…", "rotatePhone:", "")
            item.setTarget_(self)
            item.setRepresentedObject_((buttons, direction))
        menu.popUpMenuPositioningItem_atLocation_inView_(None, (0, 36), sender)

    def rotatePhone_(self, sender):
        buttons, direction = sender.representedObject()
        if buttons is self.buttons and self.actions_visible():
            confirm(self.view.window(), "Rotate this phone?",
                    "This can change Orientation Lock in Settings and take a couple of minutes.",
                    "Rotate", lambda: self.press(buttons, "device.rotate", direction))

    @objc.python_method
    def press(self, buttons, op, direction=None, *, from_title=False):
        visible = (op == "nav.home" and self.dashboard.in_grid and self.dashboard.selected(self)
                   and self.tile.home_target is buttons) if from_title else self.actions_visible()
        if (not buttons or buttons is not self.buttons or op not in self.actions or self.sending
                or self.disposed or self.finished or self.changing or not self.viewer
                or not visible or self.view.window().attachedSheet()):
            return
        self.sending = True
        for item in self.actions.values():
            item.setEnabled_(False)
        self.notice("Rotating…" if op == "device.rotate" else "Sending…")

        def finish(result, error):
            if buttons is not self.buttons:
                return
            self.sending = False
            for item in self.actions.values():
                item.setEnabled_(True)
            if error:
                if getattr(error, "body", {}).get("unsupported"):
                    self.actions.pop(op).removeFromSuperview()
                    self.layout()
                self.notice(str(error) if isinstance(error, api.Problem) else "Action unconfirmed")
                return
            self.notice("Viewer open")
            if op == "screen.capture" and self.actions_visible():
                self.save_capture(result)
        background(lambda: buttons.press(op, direction), finish)

    @objc.python_method
    def save_capture(self, png):
        window = self.view.window()
        if window.attachedSheet():
            return
        panel = A.NSSavePanel.savePanel()
        panel.setNameFieldStringValue_(time.strftime("Screenshot %Y-%m-%d at %H.%M.%S.png"))
        panel.setAllowedFileTypes_(["png"])
        buttons = self.buttons

        def save(choice):
            if choice == A.NSModalResponseOK and buttons is self.buttons:
                data = F.NSData.dataWithBytes_length_(png, len(png))
                if not data.writeToURL_atomically_(panel.URL(), True):
                    self.notice("Couldn’t save screenshot")
        panel.beginSheetModalForWindow_completionHandler_(window, save)

    @objc.python_method
    def layout_buttons(self, width):
        # Keep Home in the local phone's position. Collapse trailing labels
        # into accessible symbols only when the window is too narrow.
        sizes = {op: BUTTON_STYLE[op][2] for op in self.actions}
        for op in reversed(sizes):
            if sum(sizes.values()) + 7 * (len(sizes) - 1) <= width:
                break
            sizes[op] = 32
        x = 16
        for op, item in self.actions.items():
            item.setImagePosition_(A.NSImageOnly if sizes[op] == 32 else A.NSNoImage)
            item.setFrame_(((x, 10), (sizes[op], 32)))
            x += sizes[op] + 7

    def webView_didFailProvisionalNavigation_withError_(self, view, nav, error):
        self.viewer_failed(view)

    def webView_didFailNavigation_withError_(self, view, nav, error):
        self.viewer_failed(view)

    def webViewWebContentProcessDidTerminate_(self, view):
        self.viewer_failed(view)

    @objc.python_method
    def viewer_failed(self, view):
        if self.viewer == view:
            self.unload()
            self.notice("Viewer unavailable. The session may still be running.", retry=True)

    def reconnect_(self, sender):
        if self.disposed or self.changing or (self.busy and not self.viewer):
            return
        if self.dashboard.in_grid:
            self.dashboard.show(self)
        if not self.finished:
            self.unload()
            self.notice("Reconnecting…")
            self.poll()
            return

        # An ended session cannot be revived. Look up the same assigned
        # phone again in case the CLI already started a replacement.
        link = self.link
        self.changing = True
        self.notice("Checking session…")

        def checked(result, error):
            if self.disposed or self.link is not link:
                return
            self.changing = False
            if error:
                self.ended(api.explain(error))
                return
            _, phones, minutes = result
            matches = [p for p in phones if p.key == link.phone.key
                       and (not p.temporary or not p.sid or p.sid == link.sid)]
            if len(matches) != 1 or not matches[0].available:
                self.ended("Phone unavailable. Open + and refresh.")
                return
            phone = matches[0]
            self.ended()
            if not self.dashboard.selected(self) or self.view.window().attachedSheet():
                return
            if phone.sid:
                self.dashboard.open_cloud(phone, None)
            else:
                confirm_start(self.view.window(), phone, minutes,
                              lambda: self.dashboard.open_cloud(phone, minutes))
        background(api.catalog, checked)

    def endSession_(self, sender):
        if self.finished or self.changing or not self.link.sid:
            return
        link = self.link

        def stop():
            if self.disposed or link is not self.link or self.finished:
                return
            self.changing = self.finished = True
            self.unload()
            self.notice("Ending session…")

            def finish(_, error):
                if self.disposed or self.link is not link:
                    return
                self.changing = self.busy = False
                if error:
                    self.finished = False
                    self.notice("End unconfirmed. Open + and refresh or try again.", retry=True)
                else:
                    self.ended()
            background(link.end, finish)
        ending(self.view.window(), link.phone, stop, sid=link.sid)

    @objc.python_method
    def position_message(self):
        self.name.setHidden_(self.viewer is not None)
        self.message.setHidden_(self.viewer is not None)
        w, h = self.view.bounds().size
        if w < 48 or self.viewer:
            return
        width = w - 48
        lines = self.message.cell().cellSizeForBounds_(((0, 0), (width, 140))).height + 3
        middle = (h + 44) / 2
        space = -44 if self.retry.isHidden() else 60
        top = round(middle + (36 + lines + space) / 2)
        self.spinner.setFrame_(((w / 2 - 14, top + 16), (28, 28)))
        self.name.setFrame_(((24, top - 28), (width, 28)))
        self.message.setFrame_(((24, top - 36 - lines), (width, lines)))
        self.retry.setFrame_(((w / 2 - 72, top - 96 - lines), (144, 40)))

    @objc.python_method
    def layout(self):
        w, h = self.view.bounds().size
        footer = 88 if self.actions else 44
        y = footer - 40 if self.actions else 6
        self.divider.setHidden_(not self.viewer)
        self.divider.setFrame_(((0, footer - 1), (w, 2)))
        self.status.setFrame_(((16, y + 7), (w - (224 if self.viewer else 120), 18)))
        self.refresh.setFrame_(((w - 200, y), (98, 32)))
        self.stop.setFrame_(((w - 90, y), (32, 32)))
        self.settings.setFrame_(((w - 44, y), (32, 32)))
        self.layout_buttons(w - 32)
        self.position_message()
        if self.viewer:
            grid = self.dashboard.in_grid
            parent = self.tile.card if grid else self.view
            if self.viewer.superview() != parent:
                parent.addSubview_(self.viewer)
            width, height = parent.bounds().size
            self.viewer.setFrame_(((10, 36), (width - 20, height - 84)) if grid
                                  else ((0, footer), (w, h - footer)))

    @objc.python_method
    def unload(self):
        self.clear_buttons()
        if self.viewer:
            self.viewer.setNavigationDelegate_(None)
            self.viewer.stopLoading()
            # Stop the page's streaming sockets even if WebKit retains the view.
            self.viewer.loadHTMLString_baseURL_("", None)
            self.viewer.removeFromSuperview()
            self.viewer = None
            self.layout()
        self.message.setHidden_(False)

    @objc.python_method
    def ended(self, text="Session ended"):
        self.finished = True
        self.changing = self.busy = False
        if self.timer:
            self.timer.invalidate()
            self.timer = None
        self.unload()
        self.notice(text, retry=True)

    @objc.python_method
    def shutdown(self):
        self.disposed = True
        self.spinner.stopAnimation_(None)
        if self.timer:
            self.timer.invalidate()
            self.timer = None
        self.unload()
