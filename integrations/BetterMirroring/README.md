# BetterMirroring by Phone Harness

Mirror an unlocked iPhone on your computer over AirPlay. Add Bluetooth control
to click, swipe and type. You don't need Developer Mode or an app on the phone.

## macOS

Open **BetterMirroring** in Applications or [build it locally](mac/README.md#open-bettermirroring).
Click **+** to set up a new local iPhone, open a saved one, or choose a cloud
iPhone or Android. Android offers **Saved** and **Temporary** when available.
[Cloud setup](mac/README.md#cloud-phones) uses the CLI login. Closing a cloud tab
leaves the session running. Use the power button to end it.

For a local iPhone, use the same trusted Wi-Fi on both devices. Local mirroring is muted.

1. Click **Connect iPhone**. Allow Local Network access if asked.
2. On the unlocked iPhone, open **Control Center → Screen Mirroring**.
   Choose **BetterMirroring** with the four characters shown in this tab.
   Enter the AirPlay code if asked. For viewing only, you're done.

### Add Bluetooth control

Allow Bluetooth on the Mac. Use the same iPhone that's sending video.

- **New phone** — Click **Pair for Control → Start Pairing**. On the iPhone, open
  **Settings → Accessibility → Touch → AssistiveTouch → Devices → Bluetooth Devices**.
  **Tap your Mac's name.** Confirm the Bluetooth codes on both devices only if they match.
- **Already paired** — Click **Paired Devices…** and select your iPhone.

**Taps and swipes require Zoom.** On the iPhone, open **Settings → Accessibility → Zoom**
and leave Zoom on at **1×**. Keep the phone upright.

At **Input ready**, click **Check Control…**. On the iPhone you chose for Bluetooth
control, verify that **Screen Mirroring** shows this tab’s receiver. Then click
**Enable Control**.

See the [illustrated Mac guide](mac/README.md#set-up-your-iphone) to save a phone or
[add a second iPhone](mac/README.md#multiple-local-iphones-experimental).

## Windows (experimental)

Install Phone Harness with the Windows receiver, Google Chrome and [uv](https://docs.astral.sh/uv/).
Run `phone-harness iphone preview` in PowerShell and click **Start Session** in
the Chrome window. Connect both devices to the same trusted Wi-Fi. On your
iPhone, open **Control Center → Screen Mirroring** and choose **Phone Harness**
with your PC's name. Click **Show AirPlay code** if prompted.

The preview is muted and has no countdown. Click **Stop Session** or close the
window when you're done. The separate [CLI command](windows/README.md#connect-for-cli-use)
`phone-harness iphone start` has a ten-minute limit.
See [Windows setup](windows/README.md) for Bluetooth control.

## Availability

- **European Union.** [Apple lists iPhone Mirroring as unavailable in the EU](https://support.apple.com/en-ie/120421)
  and recommends [AirPlay for viewing](https://support.apple.com/en-ie/102661).
  Both BetterMirroring builds use AirPlay Screen Mirroring, so viewing should
  work where AirPlay is available, including in the EU. We haven't verified
  this on a device in the EU. Control depends on a separate Bluetooth connection.
- **Windows.** You can mirror directly to a PC without a Mac. [Tests with a physical iPhone](https://github.com/phone-harness/phone-harness/pull/260)
  confirmed taps, dragging and typing on Windows. The first frame could take
  time to appear and video was sometimes choppy.
- **Linux.** This repository has no BetterMirroring build or supported local
  iPhone receiver for Linux.

The [macOS build](mac/) and [Windows build](windows/) share [AirPlay and input
modules](shared/). Phone Harness's Mac CLI still uses Apple's iPhone Mirroring.
