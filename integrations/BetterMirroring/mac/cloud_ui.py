"""Native cloud chooser and one isolated interactive owner viewer per cloud tab."""
import threading
import time

import AppKit as A
import Foundation as F
import objc
import WebKit as W

import cloud_client as api
from devices import ListDocument, line
from preview_ui import INK, MUTED, PAPER, ReceiverCard, color, label, session_button


CLOUD = color("315eb4", "94bdff")

# The hosted iPhone viewer also serves full browser windows. Let its actions
# scroll at phone widths. In a small grid tile, leave the space for video.
# Keep the provider's canvas, event handlers and input coordinates intact.
COMPACT_TOOLBAR = """
(() => {
const style = document.createElement("style");
style.textContent = `
  .standalone-watch .viewer-toolbar {min-width: 0; overflow-x: auto}
  .standalone-watch .viewer-actions {flex: 0 0 auto}
  .standalone-watch .viewer-actions button {border-radius: 10px}
  @media (max-width: 340px), (max-height: 440px) {
    .standalone-watch > .standalone-watch-header {display: none}
    .standalone-watch {display: flex; flex-direction: column; padding: 0}
    .standalone-watch-content {flex: 1; min-height: 0}
  }
  @media (max-width: 280px), (max-height: 330px) {
    .standalone-watch .viewer-toolbar {display: none}
  }
`;
document.head.appendChild(style);
})();
"""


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
    confirm(window, f"Start {phone.label} for {minutes} min?",
            f"{phone.system} · {phone.id}\nThis uses your Phone Harness Cloud plan or credits. "
            "Closing the tab keeps the session running. Use the power button to end it early.",
            "Start Session", accepted)


def cloud_settings(parent, board):
    item = session_button(parent, "", board, "settings:")
    item.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_("gearshape", None))
    item.setImagePosition_(A.NSImageOnly)
    item.setToolTip_("Cloud settings")
    item.setAccessibilityLabel_("Cloud settings")
    return item


def ending(window, phone, accepted):
    confirm(window, f"End the session on {phone.label}?",
            "This stops the cloud phone for every viewer and any CLI scripts using this session. "
            "To leave it running, close the tab instead.", "End Session", accepted)


def power(parent, owner):
    b = session_button(parent, "", owner, "endSession:")
    b.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_("power", None))
    b.setImagePosition_(A.NSImageOnly)
    b.setToolTip_("End Cloud Session")
    b.setAccessibilityLabel_("End Cloud Session")
    return b


class CloudPicker(A.NSView):
    @objc.python_method
    def build(self, board):
        self.board = board
        self.title = line(self, "Cloud Phones", 0, 0, 180, 22, bold=True)
        self.done = session_button(self, "Done", self, "done:")
        self.settings = cloud_settings(self, board)
        self.refresh = session_button(self, "", self, "refresh:")
        self.refresh.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_("arrow.clockwise", None))
        self.refresh.setImagePosition_(A.NSImageOnly)
        self.refresh.setToolTip_("Refresh cloud phones")
        self.refresh.setAccessibilityLabel_("Refresh cloud phones")
        self.identity = line(self, "", 0, 0, 180, 13, MUTED)
        self.note = label(self, 13, color=MUTED)
        self.note.setStringValue_("Closing a tab leaves the session running. Use the power button to end it and stop usage.")
        self.info = label(self, 14)
        self.sign = session_button(self, "Sign In…", self, "signIn:", True)
        self.scroll = A.NSScrollView.new()
        self.scroll.setDrawsBackground_(False)
        self.scroll.setHasVerticalScroller_(True)
        self.scroll.setAutohidesScrollers_(True)
        self.document = ListDocument.new()
        self.scroll.setDocumentView_(self.document)
        self.addSubview_(self.scroll)
        self.job = None
        self.rows = {}
        self.catalog = []
        self.stopping = False
        self.setHidden_(True)
        board.root.addSubview_(self)

    def drawRect_(self, rect):
        PAPER.setFill()
        A.NSRectFill(rect)

    @objc.python_method
    def resize(self):
        self.setFrame_(self.board.root.bounds())
        w, h = self.bounds().size
        width = min(w - 36, 520)
        x = round((w - width) / 2)
        self.title.setFrame_(((x, h - 55), (width - 156, 34)))
        self.settings.setFrame_(((x + width - 151, h - 54), (32, 32)))
        self.done.setFrame_(((x + width - 67, h - 54), (67, 32)))
        self.refresh.setFrame_(((x + width - 109, h - 54), (32, 32)))
        self.identity.setFrame_(((x + 1, h - 80), (width - 2, 21)))
        self.scroll.setFrame_(((x, 76), (width, h - 174)))
        self.note.setFrame_(((x + 2, 12), (width - 4, 53)))
        self.info.setFrame_(((x + 10, h / 2 - 18), (width - 20, 78)))
        self.sign.setFrame_(((w / 2 - 78, h / 2 - 78), (156, 38)))
        self.document.setFrameSize_((width, 88 * len(self.catalog)))
        width = self.scroll.contentSize().width
        self.document.setFrameSize_((width, 88 * len(self.catalog)))
        for child in list(self.document.subviews()):
            child.removeFromSuperview()
        self.rows.clear()
        for i, phone in enumerate(self.catalog):
            card = ReceiverCard.alloc().initWithFrame_(((0, 88 * i), (width, 78)))
            self.document.addSubview_(card)
            room = width - (155 if phone.sid else 117)
            duplicate = sum(row.label == phone.label for row in self.catalog) > 1
            name = f"{phone.id[-6:]} · {phone.label}" if duplicate else phone.label
            title = line(card, name, 15, 41, room, 15, bold=True)
            title.setToolTip_(f"{phone.label} · {phone.id}")
            state = ("Running" if phone.sid else "Ready" if phone.available
                     else phone.state.replace("_", " ").capitalize())
            line(card, f"{phone.system} · {state}", 15, 15, room, 13, CLOUD if phone.sid else MUTED)
            if phone.sid:
                stop = power(card, self)
                stop.setFrame_(((width - 45, 22), (32, 34)))
                stop.setAccessibilityLabel_(f"End session on {phone.label}")
                self.rows[stop] = phone
            if phone.available:
                action = "Open" if phone.sid else "Start…"
                button = session_button(card, action, self, "choose:", not phone.sid)
                button.setFrame_(((width - (130 if phone.sid else 93), 22), (78, 34)))
                button.setAccessibilityLabel_(f"{action} {name}, {phone.system}")
                self.rows[button] = phone

    @objc.python_method
    def display(self, message="", identity="Phone Harness Cloud", sign=False):
        self.identity.setStringValue_(identity)
        self.identity.setToolTip_(identity)
        self.info.setStringValue_(message)
        self.sign.setHidden_(not sign)
        self.scroll.setHidden_(not self.catalog)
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
        self.display("No assigned iPhones or saved Android phones yet.", account)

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
            self.board.show(self.board.current, self.board.in_grid)

    @objc.python_method
    def dismiss(self):
        if self.job:
            self.job.set()
            self.job = None
        self.catalog = []
        self.rows.clear()
        self.setHidden_(True)

    def choose_(self, sender):
        phone = self.rows[sender]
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
        phone = self.rows[sender]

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


class CloudPane(F.NSObject):
    """Keep remote input inside WebKit. A cloud pane never has a local HID device."""
    session = controls = device = None

    @objc.python_method
    def build(self, board, phone):
        self.dashboard = board
        self.link = api.Connection(phone)
        self.view = A.NSView.new()
        self.name = label(self.view, 21, A.NSFontWeightSemibold)
        self.name.setLineBreakMode_(A.NSLineBreakByTruncatingTail)
        self.message = label(self.view, 14, color=MUTED)
        self.status = label(self.view, 12, A.NSFontWeightMedium, CLOUD)
        self.status.setAlignment_(A.NSTextAlignmentLeft)
        self.status.setLineBreakMode_(A.NSLineBreakByTruncatingTail)
        self.retry = session_button(self.view, "Reconnect", self, "reconnect:", True)
        self.stop = power(self.view, self)
        self.settings = cloud_settings(self.view, board)
        self.refresh = session_button(self.view, "", self, "reconnect:")
        self.refresh.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_("arrow.clockwise", None))
        self.refresh.setImagePosition_(A.NSImageOnly)
        self.refresh.setToolTip_("Reconnect cloud viewer")
        self.refresh.setAccessibilityLabel_("Reconnect cloud viewer")
        self.viewer = None
        self.timer = None
        self.disposed = self.busy = self.finished = self.changing = False
        self.deadline = self.next_check = 0
        self.notice("Opening…" if phone.sid else "Starting…")

    @objc.python_method
    def notice(self, text, retry=False):
        self.status.setStringValue_("Cloud · " + text)
        self.status.setToolTip_(self.status.stringValue())
        self.name.setStringValue_(self.link.phone.label)
        self.name.setToolTip_(self.link.phone.label)
        self.message.setStringValue_(text)
        self.retry.setHidden_(not retry)
        self.position_message()
        self.retry.setAccessibilityLabel_(f"Reconnect {self.link.phone.label}")
        self.stop.setEnabled_(bool(self.link.sid) and not self.finished and not self.changing)
        self.refresh.setHidden_(self.viewer is None)
        if hasattr(self, "tile"):
            self.tile.update(self, self.dashboard.current is self and not self.dashboard.in_grid)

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
            elif result is None:
                self.unload()
                self.notice("Preparing phone…")
                self.next_check = time.monotonic() + 2
            elif need:
                self.load(result)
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
                COMPACT_TOOLBAR, W.WKUserScriptInjectionTimeAtDocumentEnd, True)
            config.userContentController().addUserScript_(script)
        self.viewer = W.WKWebView.alloc().initWithFrame_configuration_(self.view.bounds(), config)
        self.viewer.setNavigationDelegate_(self)
        self.viewer.setAllowsBackForwardNavigationGestures_(False)
        self.viewer.setAccessibilityLabel_("Cloud phone " + self.link.phone.label)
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
            self.notice("Viewer open · × disconnects")
            if self.dashboard.showing(self):
                self.view.window().makeFirstResponder_(view)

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
        if self.disposed or self.changing or self.busy:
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
            matches = [p for p in phones if p.key == link.phone.key]
            if len(matches) != 1 or not matches[0].available:
                self.ended("Phone unavailable. Check Cloud Phones and try again.")
                return
            phone = matches[0]
            self.ended()
            if not self.dashboard.showing(self) or self.view.window().attachedSheet():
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
                    self.notice("End unconfirmed. Check Cloud Phones or try again.", retry=True)
                else:
                    self.ended()
            background(link.end, finish)
        ending(self.view.window(), link.phone, stop)

    @objc.python_method
    def position_message(self):
        self.name.setHidden_(self.viewer is not None)
        self.message.setHidden_(self.viewer is not None)
        w, h = self.view.bounds().size
        if w < 48 or self.viewer:
            return
        width = w - 48
        lines = self.message.cell().cellSizeForBounds_(((0, 0), (width, 140))).height + 3
        middle = (h + 52) / 2
        space = 0 if self.retry.isHidden() else 60
        top = round(middle + (36 + lines + space) / 2)
        self.name.setFrame_(((24, top - 28), (width, 28)))
        self.message.setFrame_(((24, top - 36 - lines), (width, lines)))
        self.retry.setFrame_(((w / 2 - 72, top - 96 - lines), (144, 40)))

    @objc.python_method
    def layout(self):
        w, h = self.view.bounds().size
        self.status.setFrame_(((16, 15), (w - 150, 21)))
        self.refresh.setFrame_(((w - 129, 9), (34, 34)))
        self.stop.setFrame_(((w - 87, 9), (34, 34)))
        self.settings.setFrame_(((w - 45, 9), (34, 34)))
        self.position_message()
        if self.viewer:
            grid = self.dashboard.in_grid
            parent = self.tile.card if grid else self.view
            if self.viewer.superview() != parent:
                parent.addSubview_(self.viewer)
            width, height = parent.bounds().size
            self.viewer.setFrame_(((10, 36), (width - 20, height - 84)) if grid
                                  else ((0, 52), (w, h - 52)))

    @objc.python_method
    def unload(self):
        if self.viewer:
            self.viewer.setNavigationDelegate_(None)
            self.viewer.stopLoading()
            # Stop the page's streaming sockets even if WebKit retains the view.
            self.viewer.loadHTMLString_baseURL_("", None)
            self.viewer.removeFromSuperview()
            self.viewer = None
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
        if self.timer:
            self.timer.invalidate()
            self.timer = None
        self.unload()
