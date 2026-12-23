# BetterMirroring for macOS

[All builds and availability](../README.md) · [Windows setup](../windows/README.md)

Mirror an unlocked iPhone over AirPlay. Add Bluetooth control to click, swipe
and type. You don't need Developer Mode or an app on the iPhone.

## Set up your iPhone

### 1. Mirror your iPhone

Connect both devices to the same trusted Wi-Fi. Open **BetterMirroring** on
your Mac and click **Connect iPhone**. Allow Local Network access if asked.

On your unlocked iPhone, open **Control Center → Screen Mirroring**. Choose
**BetterMirroring** with the four characters shown in the Mac tab. Enter
the AirPlay code if asked. Mirroring is muted.

<img src="artwork/mirror.svg" width="340" alt="Screen Mirroring in Control Center and the matching BetterMirroring receiver">

For viewing only, you’re done. **Already paired?** Open **Paired Devices…**,
choose this iPhone and go to step 3. This chooses which phone receives input.
You still start Screen Mirroring on the iPhone.

### 2. Pair a new iPhone

1. In this phone's tab, click **Pair for Control → Start Pairing**.
   Keep the illustrated guide open while you pair. Allow Bluetooth access on the Mac if asked.
2. On this iPhone, open **Settings → Accessibility → Touch → AssistiveTouch → Devices → Bluetooth Devices**.
3. **Tap your Mac's name.** Confirm the Bluetooth codes on both devices only if
   they match. If the Mac prompt is hidden, check behind BetterMirroring.
   Cancel if either code is missing or they differ.

<img src="artwork/bluetooth.svg" width="340" alt="Your Mac's name under Bluetooth Devices in AssistiveTouch">

### 3. Turn on Zoom for taps and swipes

On the iPhone, open **Settings → Accessibility → Zoom**. **Leave Zoom on at 1×**
for taps and swipes. If the screen enlarges, double-tap with three fingers.

<img src="artwork/zoom.svg" width="340" alt="Zoom enabled at 1× and the three-finger double-tap gesture">

### 4. Check the phone

Keep the iPhone upright. Check that **Screen Mirroring** on the selected iPhone
shows this tab’s receiver. BetterMirroring can’t match the two automatically.
If they match, click **Enable Control** below the preview. To keep watching
without control, click **Disconnect Input**.

Click to tap, drag to swipe or type in a text field. **Home** goes to the
Home Screen. **Option–Delete** deletes a word in supported fields.
Paste uses the iPhone's clipboard.

## Save and reconnect

Click **Save Phone** under the picture and give it a label. Next time,
choose **+ → Saved on this Mac** or open **Devices**. Click **Open** for a running
receiver. **Reconnect** starts a receiver and requests the saved Bluetooth
connection if you set up control. On that iPhone, select the new receiver in
**Screen Mirroring**. Verify the phone and click **Enable Control** below the preview.
If the saved target is unavailable, you can still watch the screen.

**Devices** shows past configuration under **Setup** and current status under
**Now**. Saved labels, setup history and confirmed Bluetooth identifiers stay
on your Mac in `~/Library/Application Support/BetterMirroring/devices.json`.
Removing a saved phone leaves system pairings alone.

## Multiple local iPhones (experimental)

Click **+ → Set up a new iPhone** and repeat the steps with the second phone.
Match each phone to its own tab and pair one at a time. Click **Grid view**
to see all phones. Click a controlled tile to tap or drag. The focused tile
receives typing. Interacting with a phone selects its tab. You can also click
a tab to select it without sending input.

At the top left of each card, click the **green expand button** to open that
phone’s tab. Hover over the card and click **Menu** (the sliders) to use its
controls without leaving the grid. Hover over a shortened name to see the full name and ID.
The outline and top bar show which phone you’re controlling. Click **×** or
press **Esc** to bring back the tabs. Turning off **Grid view** opens the last
selected tab.

Hover over a card to reveal **Home** in place of the status below the screen.
Click **Home** or the phone’s title to go to its Home Screen. This works with
local control enabled or when the cloud session offers Home. Expand a local iPhone to finish
Bluetooth setup and verification.

We tested two physical iPhones together and confirmed clicks reached only
the intended phone. Each needs its own Bluetooth connection and confirmation.

## Tab shortcuts

| Shortcut | Action |
| --- | --- |
| ⌘T | Open Add a Phone |
| ⌘W | Close the selected tab, including the focused phone in grid view |
| ⇧⌘W | Close the whole window |
| ⌘1–8 / ⌘9 | Select a tab by position / select the last tab |
| ⌃Tab / ⌃⇧Tab | Select the next / previous tab |
| ⇧⌘] / ⇧⌘[ | Select the next / previous tab |

With Settings, Devices or Add a Phone open, **⌘W** dismisses that view first.
Closing a live local tab asks for confirmation. Closing a cloud tab disconnects
the viewer and leaves the session running. Closing the last tab closes the window.

## Find a phone

Click **+** and search by name, platform, local receiver code or cloud ID.
The muted rows under **Already open** show which tabs are live, waiting
for a phone or need attention. Click **Open** to go straight to that tab
without starting a new session. A cloud session running outside the app
stays in the cloud list so you can join it.

## Cloud phones

1. Open **Settings → Account** from the gear in the top bar or press **⌘,**.
   BetterMirroring shares the CLI login on this Mac. Choose **Sign In with
   Browser** and approve the request. If the browser asks for a code, click
   **Show one-time code**. New users can choose **Create one** first.
2. Click **+** and choose your iPhone or **Android** under **Phone Harness /
   cloud**. **Saved** Android keeps your data
   between sessions. **Temporary** starts fresh and discards data when the
   session ends.
3. Click **Open** to join one running session, or **Open all** to open every
   running session in the current search results in its own tab. **Open all**
   skips open tabs and never starts a new session. **Start…** shows the
   session length before you confirm. Cloud sessions can use credits.
4. Click the phone in its tab or grid tile to control it. Cloud phones use
   the hosted viewer without AirPlay or Bluetooth.

**Settings → Account → Sign Out** signs out both BetterMirroring and the CLI on this Mac. Local
iPhones stay connected. Cloud viewers disconnect, and sessions can keep
using credits. End them first with the power button if you’re done. To switch
accounts, sign out and then click **Sign In with Browser**. After changing the login in the
CLI, return to the app or click the refresh button. If the app uses
`PHONE_HARNESS_API_KEY`, that environment variable takes priority over
browser sign-in.

Cloud phones show the last six characters of the device or saved profile ID.
Temporary Android phones use the session ID once started. Narrow tabs show
just the short ID. Hover over one for the phone name.

Click the **sliders** on a grid card or use the bottom bar in its tab.
Phone actions depend on the session, such as **Home**, **Back** or **Recents**. Hover over compact
icons for their names. **Reconnect** reopens the viewer for the same running
session and checks the available buttons again. It doesn't extend the session.

During startup, the tab and grid show the queue position and estimated time
remaining when the service provides them. Estimates can change. If there's no
estimate, look for elapsed time or **Still starting…**.

Closing a tab or quitting the app disconnects the viewer. The session keeps running
and may continue using credits. Click **+** and **Open** to return to it.
To end it, click the power button in the tab, grid controls or cloud list and confirm.
This also stops any scripts using that session. Opening a tab leaves the CLI’s
selected phone unchanged.

**Reconnect** in an ended tab or grid tile checks for a running session on the
same saved phone before offering a new one. A temporary session cannot be
restored after it ends. Choose another running temporary session from **+** or
confirm a fresh start when available.

In **Settings → Cloud**, enter a positive whole number of minutes and click
**Done**. **Use CLI default** follows `cloud.minutes`. The CLI’s
`cloud.max_minutes` cap applies only to CLI starts.

Phone Harness Cloud checks the requested length when you start a phone. The
[session API](https://phone-harness.com/docs/openapi.json) includes startup time
in that length. Changing the default or reconnecting leaves a running session’s
deadline unchanged.

The app and CLI must use the same configuration directory. Finder launches
use the default location unless you configure the same environment. Cloud
viewer links and phone credentials are never saved with the local tabs.

## Stop or restart a local session

If the AirPlay stream ends, leave the tab open. Once it says **Ready to reconnect**,
unlock the iPhone and choose the same **BetterMirroring** receiver in
**Control Center → Screen Mirroring**. Use the current AirPlay code if asked.
This also applies when you stop mirroring from the phone.

Input pauses when video ends. If the Bluetooth connection stayed active,
verify the phone and click **Enable Control** again. Otherwise, select the
iPhone in **Paired Devices…** first. The Mac can’t tell why a stream ended
or start Screen Mirroring on your iPhone.

**Stop Control** disconnects input and leaves video running. If
the phone says **In use**, stop control in the indicated tab first.
The **power button** ends the session. You can reuse that tab for any
iPhone. Saved phones stay in **Devices**. Closing the window ends all local sessions.

## Appearance and audio

Click the gear in the top bar to open **Settings**. In **Preferences**, choose **System**,
**Light** or **Dark**. System follows your Mac. **Mute** is the only available
audio mode. The **Setup** tab has the illustrated guide.

## Open BetterMirroring

Open `~/Applications/BetterMirroring.app`. To build it from source, install
[uv](https://docs.astral.sh/uv/) and run these commands from the repository root.

```sh
./integrations/BetterMirroring/mac/build.sh
open "$HOME/Applications/BetterMirroring.app"
```

### Reload during local development

Run `./integrations/BetterMirroring/mac/build.sh --watch` to rebuild on changes,
or use `--reload` for a single update. After signing and self-testing, the
build reopens the same app and restores local receiver tabs. Cloud viewers disconnect. On
each iPhone, select its tab’s new receiver. Open **Paired Devices…**, select your
phone and verify it again. A reload never restores a control assignment.

## Verification

Run the same checks as macOS CI from the repo root. This tests the native UI,
local controls and cloud viewer, builds a temporary app, verifies its signature
and runs the bundled self-test. It leaves your installed app and sessions alone.

```sh
./integrations/BetterMirroring/mac/build.sh --check
```

The self-test constructs the native window, Bluetooth service and a sample
frame without advertising a device. To run the full receiver suite separately,
including shared and Windows tests where supported, use

```sh
uv run --isolated --no-project --python 3.12 \
  --with 'pylibairplay[net]==0.2.0' --with av==19.1.0 --with pillow==13.0.0 \
  --with aiohttp==3.14.5 --with pyobjc-framework-CoreBluetooth==13.1 \
  --with pyobjc-framework-Quartz==13.1 --with pyobjc-framework-WebKit==13.1 \
  python -m unittest discover -s wireless_iphone -t tests
```
