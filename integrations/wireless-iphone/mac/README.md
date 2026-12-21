# iPhone Preview for macOS

This experimental Mac app shows one live iPhone screen in a resizable window.
It receives video through AirPlay. For optional control, the Mac can reuse
a saved Bluetooth pairing or advertise a keyboard and touch screen.
There is no iOS app, Developer Mode step,
or external Bluetooth board. The regular Phone Harness CLI still uses Apple's
iPhone Mirroring for personal iPhone commands.

## Open the preview

From a checkout on macOS with `uv` installed, run these commands at the repo root.

```sh
./integrations/wireless-iphone/mac/build.sh
open "dist/iPhone Preview.app"
```

The first build downloads the app's dependencies. The build produces a
standalone, ad hoc signed app for the current Mac. You can drag it to
Applications and double-click it for later sessions. It needs no terminal.

1. Use the same trusted Wi-Fi for both devices. Allow Local Network access on
   the Mac if prompted. Keep the iPhone unlocked.
2. In iPhone Control Center, tap **Screen Mirroring** and select the exact
   **Phone Harness** name in the window. Enter the displayed code only if asked.
   The suffix changes for each session.
3. For viewing alone, you're done. Video stays in memory. Preview accepts
   and discards real-time AirPlay audio packets without playing or saving
   them. The iPhone may route its sound to the silent receiver. This app
   has no cloud session, recording, or agent control endpoint.

## Control the iPhone

1. If the devices already know each other, try **Use Existing Connection**
   first. See the [shared account instructions](#if-the-mac-and-iphone-share-an-apple-account).
   To pair a new accessory, click **Pair for Control** and allow Bluetooth.
   On that same iPhone, open
   **Settings → Bluetooth**, tap **PH Keys** or this Mac's name and confirm any
   matching pairing codes promptly on both screens. You can also do this
   before starting AirPlay.
2. Turn on **Settings → Accessibility → Zoom**. Double-tap with three fingers
   if needed to return to 1×. Keep the phone in portrait orientation.
3. Check that both connections are to the same phone before clicking
   **Enable Control**. The app cannot verify that AirPlay and Bluetooth are
   connected to the same physical device.
4. Click to tap, hold and drag to swipe, or focus a text field and type with a
   US English keyboard. **Home** sends Command-H to iOS. The app only sends
   events while you have control in the active preview window.

While the picture has keyboard focus, **Option–Delete** (Option–Backspace)
deletes the previous word in supported iPhone text fields. You can also use
Option–Forward Delete, Command–Delete, and arrow keys with Shift, Option or
Command to navigate or select text. Command–A/C/X/V and Command–Z/Shift–Z
act on the phone. Paste uses the iPhone's clipboard. App and system shortcuts
such as Command–Q, Command–W and Command–Tab stay on the Mac.

**Stop Control** removes the Bluetooth service and leaves video running.
Stop Screen Mirroring or close the window to end the session. The receiver
stops after ten minutes. **Start Again** opens a new session. Your devices may
remember their Bluetooth pairing.

## If the Mac and iPhone share an Apple Account

You can try the following without signing out or forgetting either device.
This is experimental. A saved pairing can exist without an active connection.
On a Mac and iPhone where confirming a new pairing repeatedly led to a
disconnect, the saved-device search below opened a connection and the phone
subscribed to both keyboard and touch. We started Bluetooth before mirroring.

1. Keep the iPhone unlocked nearby. Click **Use Existing Connection** in
   Preview. Leave the Mac unselected in the iPhone's Bluetooth settings.
   Preview publishes its input services without advertising a new accessory.
   It can accept input subscriptions arriving on an existing link.
2. If **Choose your iPhone** appears, pick the phone you recognize and click
   **Use Connection**. Preview checks that the selected connection still
   exists. The picker can include other devices because it looks for common
   Bluetooth services such as Battery, Current Time and Device Information.
3. If there is no usable link, **Connection options → Find Saved Device** is
   a separate, optional reconnect test. Preview scans for eight seconds and
   lists nearby devices whose Bluetooth names match a unique name saved on
   the Mac. Click **Choose your iPhone**, select the phone you recognize
   and click **Connect** within 20 seconds of the scan finishing. Click
   **Find Saved Device** again if the selection expires. Several devices
   can appear and a matching name alone cannot verify a device's identity.
   If asked to pair again, cancel that prompt for this test.
4. **Linked · No input** means the Bluetooth link opened but iOS has not
   subscribed to both reports. **?** shows the last observed step. Look for
   **Enable Control**. If it is dimmed, start Screen Mirroring from that
   iPhone and hold it upright. Check the live picture before enabling input.
   While connecting, **Stop Waiting** releases Preview's request and removes
   its services without forgetting the device. AirPlay stays on.

Device names and peer references are kept in memory only. Preview does not
read the Apple Account or access clipboard contents. The optional reconnect
test relies on iOS exposing a name and accepting input on a Mac-initiated
link. Either step can fail even when other Continuity features work.

On some setups the iPhone shows live AirPlay video but never lists the Mac as
a Bluetooth accessory. An existing Continuity connection may be a factor.
The iPhone can also briefly say **Connected** and drop the Mac immediately
after you confirm the matching code. Only **Enable Control** in the preview
confirms the phone has subscribed to both keyboard and touch. The OS handles
pairing and can fail before notifying the preview.

**Live · View only** means that video is working and input is off.
If you tap or type before enabling control, Preview explains what is
missing. It discards that input immediately. Nothing is replayed later.

After ten seconds, click **Pairing stalled or Mac missing?** in the window.
The first line shows how far the current attempt got. **?** also shows a
snapshot. Reopen it to refresh. If no requests reached Preview, the app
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
- **Open iPhone Mirroring** ends AirPlay and opens Apple's separate app for
  control. Lock the iPhone and keep it nearby. Both devices need the same
  Apple Account with two-factor authentication. See
  [Apple's requirements](https://support.apple.com/en-us/120421).

The preview does not read your iCloud identity, switch accounts or change
system settings. A missing listing alone cannot identify the cause.

## Troubleshooting

- If **Control on** appears but the phone ignores clicks, check that
  **Settings → Accessibility → Zoom** is still on at 1×. Focus a search
  field on the phone by hand to test typing separately. Click **?** to see
  how many keyboard and touch reports macOS accepted. A single action can
  take multiple reports. The counts cannot tell whether iOS acted on them.

- If the receiver is missing, check Local Network permission, Wi-Fi isolation
  and VPN routing. The receiver uses the Mac's default network interface and
  a separate port so Apple's AirPlay Receiver can stay on.
- If several **Phone Harness** entries appear, match the four characters in
  the window. Preview withdraws its Bonjour entry when a session ends and
  advertises a 30-second lifetime in case the withdrawal is missed. Older
  entries may remain cached longer.
- If a video freezes, check whether it also stops on the phone. Click **?**
  to see a snapshot of decoded video frames and received audio packets.
  Reopen the panel to refresh the counts. **No audio setup** means the phone
  has not requested a real-time audio stream during this session.
- Bluetooth support depends on macOS accepting the HID service and the phone
  subscribing to both input reports. If pairing stalls, cancel pairing and
  retry. A rejected service leaves the preview usable for viewing.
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

For a hardware check, mirror a physical iPhone, pair, click in an empty note,
type a short word and drag to scroll a long list. Stop mirroring and verify the
window clears the picture and no longer sends input. Repeat with a new session.

To check media playback, keep Wi-Fi and VPN settings fixed. In a single
mirroring session, play one video and swipe to several new videos. Check for
motion on both screens after each swipe. A clip already playing when you
start mirroring only tests continuation of playback. Check new clips too.
