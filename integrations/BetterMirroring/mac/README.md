# BetterMirroring for macOS

[All builds and availability](../README.md) · [Windows setup](../windows/README.md)

Mirror an unlocked iPhone over AirPlay in a resizable window. For optional
control, the Mac acts as a Bluetooth keyboard and touch screen. The iPhone
needs no extra app, Developer Mode or external Bluetooth hardware. The
macOS build runs independently of the CLI, which still uses Apple's
iPhone Mirroring for personal iPhone commands on Mac.

## Open BetterMirroring

If BetterMirroring is already in Applications, open it and [set up your
iPhone](#set-up-your-iphone). To build from a repository checkout, install
[uv](https://docs.astral.sh/uv/) and run these commands from the repository root.

```sh
./integrations/BetterMirroring/mac/build.sh
open "$HOME/Applications/BetterMirroring.app"
```

The build downloads dependencies, signs the app locally and runs a self-test.
Each update replaces the same copy in `~/Applications`. If BetterMirroring is
running, the installer waits for you to quit so you can finish your session.
The app opens idle. Click the gear in the lower
right or press ⌘, to open **Settings**. The **Setup** tab has the illustrated
guide, available before and during a session.

### Reload during local development

Run `./integrations/BetterMirroring/mac/build.sh --watch` from the repo root
while developing. The watcher starts with the current files and rebuilds
when you save Mac app code, shared Python code, artwork or the PyInstaller
spec. Use `./integrations/BetterMirroring/mac/build.sh --reload` for one
immediate rebuild and restart.

After the signature and self-test pass, the watcher quits and reopens the
same copy in Applications, even during mirroring. A failed build leaves
the running app in place. Press Control-C to stop watching.

The app restores the tab layout, selected tab or grid and starts a **fresh
receiver** in each previously active tab. The previous suffix helps you
identify each tab. On each iPhone, open **Control Center → Screen Mirroring**
and choose the new receiver. Enter the new code if prompted. The old AirPlay
connection ends when the process exits. Only the iPhone can initiate the
next stream. Select Bluetooth control again if needed. No Bluetooth targets,
codes or phone content are passed between builds. A normal launch starts idle.

## Appearance and audio

In **Settings → Preferences**, choose **System**, **Light** or **Dark**. System follows
the Mac's appearance, including automatic changes. The window keeps the phone's
aspect ratio when resized. The grid fills any space around the video.

Choose **Audio** before starting a session. The app remembers both settings.
An appearance change takes effect immediately. Audio changes apply to the
next session because the iPhone chooses its audio route when it connects.

Both settings use the same built-in AirPlay receiver, code, video decoder
and Bluetooth controls. No extra software is required.

- **Mute** (default) accepts and discards real-time audio so video apps
  can keep playing. The iPhone may be silent while mirroring.
- **iPhone** (experimental) asks iOS to keep sound on the phone by advertising
  video-only mirroring. The phone chooses the output. Try a few videos and
  keep mirroring for over a minute. [Some iOS versions stop video-only
  mirroring after about one minute](https://github.com/FDH2/UxPlay/issues/303).
  If this happens, choose **Mute** and click **Connect**.

## Set up your iPhone

### 1. Start a session

Use the same trusted Wi-Fi on both devices. Keep the iPhone unlocked.
Click **Connect iPhone** on the Mac and allow Local Network access if asked.
The window title stays **BetterMirroring**. The receiver name has a four-character
suffix so you can pick the right entry if older names are still visible.

#### Optional Bluetooth control target

The **Bluetooth control** menu under **Connect iPhone** or **Connect** chooses
where clicks and typing go for one session. The iPhone chooses the AirPlay
video source separately. BetterMirroring cannot verify that the two devices
are the same. Check the phone before sending input.

- **Choose later** leaves Bluetooth off until you use the controls in the
  session. This is the default even if only one phone is listed.
- The menu shows named Bluetooth links, including devices with custom names.
  Other devices can appear. If yours is missing, unlock the iPhone, turn on
  Bluetooth and click **Refresh connections**. Try **Find saved phones…** if
  offered, or **Find by iPhone name…** with the exact name in **Settings →
  General → About → Name**. Both searches take eight seconds. Select the
  device and start within 20 seconds. iOS may hide the name even when nearby.
- Duplicate names are disabled. The Mac checks the selected Bluetooth
  identifier again before connecting. A missing or expired choice leaves
  video available. The app never picks a substitute.
- Every new control connection requires confirmation. Click **Check Control…** and verify the receiver in
  Screen Mirroring on the selected phone. A matching name cannot prove
  identity, and AirPlay may supply only a generic name.

### 2. Mirror your screen

On iPhone, open Control Center and tap **Screen Mirroring** (two overlapping
rectangles). Choose the name shown beside **Receiver** on your Mac. In the
illustration, `XXXX` stands for your session’s four characters. Enter the separate
**AirPlay code** only if prompted.

<img src="artwork/mirror.svg" width="340" alt="Tap Screen Mirroring, then choose BetterMirroring with the matching four characters">

For viewing only, skip to [Save your phone](#6-save-your-phone). Video stays in memory. The app has no
recording, cloud session or agent control endpoint.

### 3. Connect Bluetooth for control

Allow Bluetooth access on your Mac. Use the same iPhone for Bluetooth and
AirPlay. The app cannot verify that they are the same physical device.
The Bluetooth choices appear below the AirPlay code and move below the
live picture when mirroring starts.

- **Paired phone** — click **Choose Bluetooth target…** and select the correct
  phone. Saved targets can appear in a fresh tab even while offline.
  Try **Find saved phones…** or **Find by iPhone name…** if needed.
  See the [shared account guide](#if-the-mac-and-iphone-share-an-apple-account).
- **New pairing** — click **Pair for Control → Start Pairing**. On the same
  iPhone, open **Settings → Bluetooth** and tap **PH Keys** or your Mac's
  name. Minimize BetterMirroring if the Mac request is behind it. Compare
  the two Bluetooth codes and confirm only if they match. Cancel if either
  is missing or they differ. The AirPlay code is separate.

<img src="artwork/bluetooth.svg" width="340" alt="Example of PH Keys in iPhone Bluetooth settings for a new pairing">

### 4. Turn on Zoom for touch

On the iPhone, open **Settings → Accessibility → Zoom** and switch **Zoom** on.
Leave the setting on at **1×**. If the screen enlarges, double-tap with
three fingers to return to normal size. Clicks and swipes can be ignored
when Zoom is off even if typing works.

<img src="artwork/zoom.svg" width="340" alt="Zoom enabled and the three-finger double-tap gesture for 1×">

### 5. Control your iPhone

Keep the phone upright and unlocked. **Input ready** means the phone has
subscribed to keyboard and touch. Click **Check Control…** and verify the
Bluetooth target and the receiver selected in Screen Mirroring on that
iPhone. For a new pairing, also check that you confirmed matching codes.
Click **Enable Control** only when sure. **Disconnect Input** drops the
pending input connection and leaves video running.

When you see **Control on** or **Control →** your phone’s name, click to tap, drag to swipe, or
focus a text field and type with a US English keyboard. **Home** sends
Command-H to iOS. Only the active window can send input.

While the picture has keyboard focus, **Option–Delete** (Option–Backspace)
deletes the previous word in supported iPhone text fields. You can also use
Option–Forward Delete, Command–Delete, and arrow keys with Shift, Option or
Command to navigate or select text. Command–A/C/X/V and Command–Z/Shift–Z
act on the phone. Paste uses the iPhone's clipboard. App and system shortcuts
such as Command–Q, Command–W and Command–Tab stay on the Mac.

### 6. Save your phone

Once you see video, click **Save Phone** under the picture and enter a unique
label. You can save a view-only phone and configure control later. No phone
is saved until you choose to save it.

Next time, open **Devices** on the start screen or the list icon beside the
grid. Choose **Reconnect**, then select the new receiver on your iPhone.
Click **Choose Bluetooth target…** and pick the saved target if available.
The Mac looks up the exact previously confirmed Bluetooth identifier.
A remembered device can be offline. Confirm the target and receiver each time.

## Multiple local iPhones (experimental)

1. Click **Devices → Connect** for a fresh receiver, or **+ → Connect**
   for a new setup tab. Use **Save Phone** after you see the picture.
2. On that iPhone, open **Control Center → Screen Mirroring**. Choose the
   receiver matching the four characters on its tab. Repeat for each phone.
   Only the iPhone can start its video stream.
3. In each tab, select **Choose Bluetooth target…** for an existing connection
   or **Pair for Control → Start Pairing** for a new phone. Pair one at a time. Other tabs
   can keep mirroring. On the new phone, open **Settings → Bluetooth**, tap
   the Mac or **PH Keys** and confirm matching codes on both devices. Set
   **Accessibility → Zoom** to 1× with Zoom on. Confirm the Bluetooth
   target and the receiver on that phone before enabling input. Cancel if
   unsure. iOS may need to reconnect before it subscribes to both reports.
4. Click the **grid** beside **+** to see the phones together. Click or drag
   directly on a controlled tile. A border shows which tile receives typing.
   Click a view-only picture or **Open** to return to its tab.

**Devices** shows two columns for each phone. **Setup** records whether the
tab has received video and whether you confirmed a working keyboard and
touch subscription. It cannot prove that iOS acted on a particular tap.
**Now** shows the current video and control state. **Reconnect** opens a
fresh receiver. Verify its suffix on the physical phone each time.

Only **Save Phone** creates an entry. The Mac stores
labels, setup history and the confirmed CoreBluetooth identifier locally
in `~/Library/Application Support/BetterMirroring/devices.json`. A saved
entry neither establishes an AirPlay identity nor proves the device is nearby.
If the identifier changes, stop the session and use **Remove** in Devices
before adding the phone again. This leaves system pairings alone.

The Mac shares one Bluetooth input service between distinct subscribers.
Each action goes to one phone. A second tab cannot reuse a Bluetooth
subscriber already assigned to another tab. A phone that does not subscribe
to both reports stays view-only. Multiple real phones may not subscribe
concurrently on every Mac or iOS version. Simultaneous listeners and
simulated input routing have been tested locally. Multi-iPhone hardware
behavior still needs verification.

## Stop or restart a session

- **Stop Control** releases Bluetooth input while leaving video running.
  Choose the Bluetooth target and confirm again to resume.
- The **power icon** (Stop Session) beside the gear ends video and control in that tab, clears the picture and code,
  and withdraws the AirPlay receiver. Stopping Screen Mirroring on the phone
  also ends the session. The window stays open and the footer shows **Preview ended**.
- **Connect** creates a fresh receiver name and code in the same window.
  Select the new receiver on the iPhone. The devices may remember their
  Bluetooth pairing.
- The **×** on a tab closes that tab. Closing a live tab asks for confirmation.
  Closing the Mac window quits the app and ends all sessions. The macOS build
  has no session countdown.

## If the Mac and iPhone share an Apple Account

You can try the following without signing out or forgetting either device.
This is experimental. A saved pairing can exist without an active connection.
On a Mac and iPhone where confirming a new pairing repeatedly led to a
disconnect, the saved-device search below opened a connection and the phone
subscribed to both keyboard and touch. We started Bluetooth before mirroring.

1. Keep the iPhone unlocked nearby. Select **Choose Bluetooth target…**.
   If the phone is missing, try **Find saved phones…**. With one receiver,
   **Listen for a paired iPhone…** also accepts an inbound connection.
   BetterMirroring publishes its input services without advertising a new accessory.
   It can accept input subscriptions arriving on an existing link.
2. If **Choose your iPhone** appears, pick the phone you recognize and click
   **Use Connection**. BetterMirroring checks that the selected connection still
   exists. The picker can include other devices because it looks for common
   Bluetooth services such as Battery, Current Time and Device Information.
3. If there is no usable link, **Connection options → Find Saved Device** is
   a separate, optional reconnect test. BetterMirroring scans for eight seconds and
   lists nearby devices whose Bluetooth names match a unique name saved on
   the Mac. Click **Choose your iPhone**, select the phone you recognize
   and click **Connect** within 20 seconds of the scan finishing. Click
   **Find Saved Device** again if the selection expires. Several devices
   can appear and a matching name alone cannot verify a device's identity.
   If asked to pair again, cancel that prompt for this test.
4. **Linked · No input** means the Bluetooth link opened but iOS has not
   subscribed to both reports. **ⓘ Connection details** shows the last observed step.
   Start Screen Mirroring from that iPhone and hold it upright.
   Confirm the target when both input reports are ready.
   If **Fix Control…** appears, reconnect the Mac in iPhone Bluetooth settings
   and try **Retry Input**. This checks the same subscriber again. If you have
   never paired the phone, use **Pair for Control** instead.
   While connecting, **Stop Waiting** releases the app's request and removes
   its services without forgetting the device. AirPlay stays on.

Temporary device choices stay in memory. BetterMirroring does not
read the Apple Account or access clipboard contents. The optional reconnect
test relies on iOS exposing a name and accepting input on a Mac-initiated
link. Either step can fail even when other Continuity features work.

On some setups the iPhone shows live AirPlay video but never lists the Mac as
a Bluetooth accessory. An existing Continuity connection may be a factor.
The iPhone can also briefly say **Connected** and drop the Mac immediately
after you confirm the matching code. Check **ⓘ Connection details** for
**Keyboard and touch subscribed**. The OS handles
pairing and can fail before notifying the preview.

**Live · View only** means that video is working and input is off.
If you tap or type before enabling control, BetterMirroring explains what is
missing. It discards that input immediately. Nothing is replayed later.

During a new pairing, **Pairing Help…** is available immediately. After
35 seconds without both input subscriptions it changes to **Retry or Reconnect…**.
This is a help reminder. The app has no system pairing timeout signal.
Click it to choose a saved Bluetooth target or retry pairing without stopping
AirPlay. Dismiss old pairing prompts first. **ⓘ Connection details** also shows a
snapshot. Reopen it to refresh. If no requests reached the app, the app
cannot tell which step of system pairing failed. A request for the input
layout means the phone reached the Bluetooth service. Only subscriptions
to both keyboard and touch make control available.

- **Restart Pairing** starts a fresh Bluetooth service in the app while
  preserving video. This leaves the Mac’s Bluetooth settings and paired devices
  untouched. It cannot repair a pairing failure inside the operating system.

- If the Mac disappears from the regular Bluetooth list, try
  [Apple's accessory picker](https://support.apple.com/en-us/111775) under
  **Settings → Accessibility → Touch → AssistiveTouch → Devices → Bluetooth
  Devices**. Look for **PH Keys** or the Mac’s name. You can test this
  before starting Screen Mirroring.
- **View Only** leaves AirPlay running and stops Bluetooth pairing.
- During new pairing, **ⓘ → Open iPhone Mirroring** ends AirPlay and opens Apple's separate app for
  control. Lock the iPhone and keep it nearby. Both devices need the same
  Apple Account with two-factor authentication. See
  [Apple's requirements](https://support.apple.com/en-us/120421).

BetterMirroring does not read your iCloud identity, switch accounts or change
system settings. A missing listing alone cannot identify the cause.

## Troubleshooting

- If **Control on** appears but the phone ignores clicks, check that
  **Settings → Accessibility → Zoom** is still on at 1×. Focus a search
  field on the phone by hand to test typing separately. Click **ⓘ Connection details** to see
  how many keyboard and touch reports macOS accepted. A single action can
  take multiple reports. The counts cannot tell whether iOS acted on them.

- If the receiver is missing, check Local Network permission, Wi-Fi isolation
  and VPN routing. The receiver uses the Mac's default network interface and
  a separate port so Apple's AirPlay Receiver can stay on.
- If several **BetterMirroring** entries appear, match the four characters in
  the window. The built-in receiver withdraws its Bonjour entry when a session ends and
  advertises a 30-second lifetime in case the withdrawal is missed. Older
  entries may remain cached longer.
- If a video freezes, check whether it also stops on the phone. Click **ⓘ Connection details**
  to see a snapshot of decoded video frames, the session's audio mode and
  any packets discarded by the built-in receiver. Reopen the panel to refresh.
- If video ends unexpectedly and **ⓘ** is still visible, open it before
  reconnecting. **Last connection** shows the receiver, observed AirPlay event
  and UTC time when available, frame count, audio mode and last Bluetooth
  progress. A socket closing alone cannot tell who stopped the
  session or why. Click **Connect** and choose the new receiver on the iPhone.
- Bluetooth support depends on macOS accepting the HID service and the phone
  subscribing to both input reports. If pairing stalls, cancel pairing and
  retry. A rejected service leaves the app usable for viewing.
- Control pauses when the stream goes stale or rotates. Return to portrait and
  pair again if necessary. A different Bluetooth subscriber ends control.

## Verification

The build runs a bundled `--self-test` that constructs the native window, the
Bluetooth service and a sample frame without advertising a device. From the
repo root, run the offline tests on macOS with

```sh
uv run --isolated --no-project --python 3.12 \
  --with 'pylibairplay[net]==0.2.0' --with av==19.1.0 --with pillow==13.0.0 \
  --with aiohttp==3.14.5 --with pyobjc-framework-CoreBluetooth==13.1 \
  --with pyobjc-framework-Quartz==13.1 \
  python -m unittest discover -s wireless_iphone -t tests
```

For a hardware check, click **Connect iPhone**, mirror a physical iPhone and
click **Choose Bluetooth target…**. Select and confirm the phone and wait
for control to turn on. Click in an empty note, type a
short word and drag to scroll a long list. Stop mirroring and verify the
window clears the picture and no longer sends input. Repeat with Bluetooth
connected before mirroring.

To check media playback, keep Wi-Fi and VPN settings fixed. In a single
mirroring session, play one video and swipe to several new videos. Check for
motion on both screens after each swipe. A clip already playing when you
start mirroring only tests continuation of playback. Check new clips too.
