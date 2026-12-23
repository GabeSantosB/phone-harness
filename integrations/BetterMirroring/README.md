# BetterMirroring by Phone Harness

See your iPhone screen on macOS, Windows or Linux. Use Bluetooth to click, swipe
and type. You don’t need Developer Mode or an app on the iPhone.

| Build | Get started | What you can do |
| --- | --- | --- |
| [macOS](mac/README.md) | [Build and open the app](mac/README.md#open-bettermirroring) | Mirror local iPhones, open cloud phones and switch between tabs or a grid. |
| [Windows](windows/README.md) (experimental) | Run `phone-harness iphone preview` with Chrome and [uv](https://docs.astral.sh/uv/) installed. | Mirror local iPhones in [tabs or a grid](windows/README.md#local-iphone-tabs-experimental). [CLI control](windows/README.md#connect-for-cli-use) runs separately. |
| [Linux](linux/README.md) (experimental) | Run `phone-harness iphone preview` with Chromium or Chrome and uv. | Mirror one iPhone locally or view it through an SSH tunnel. Bluetooth control is optional. |

## Mirror an iPhone

1. Connect the computer and unlocked iPhone to the same trusted Wi-Fi.
2. Click **Connect iPhone**. On Mac and Windows, use **+** to add a tab for another iPhone.
3. On the iPhone, open **Control Center → Screen Mirroring**. Choose
   **BetterMirroring** with the four characters from the Mac tab, or
   the matching numbered **Phone Harness** receiver on Windows or Linux.
   Enter the AirPlay code if prompted.

All previews are muted. For viewing only, you’re done.

## Add control

Pair the **same iPhone** you’re viewing. Confirm Bluetooth codes only if they match.

- **Mac** — Click **Pair for Control → Start Pairing**. On the iPhone, open
  **Settings → Accessibility → Touch → AssistiveTouch → Devices → Bluetooth Devices**
  and tap your Mac’s name. For a paired phone, use **Paired Devices…** in the Mac app.
  [Illustrated Mac setup](mac/README.md#set-up-your-iphone)
- **Windows** — On the iPhone, select the PC in **Settings → Bluetooth**.
  Click **Choose Phone** in the matching tab. Your PC needs Bluetooth LE
  peripheral support. [Windows setup](windows/README.md)
- **Linux** — Select the advertised Bluetooth name in **Settings → Bluetooth**.
  Control requires a BlueZ LE peripheral with encrypted per-device notifications.
  [Linux setup](linux/README.md)

For taps and swipes, keep the iPhone upright and turn on **Settings → Accessibility
→ Zoom** at **1×**. Verify the receiver on that iPhone before clicking **Enable Control**.

## Cloud phones on Mac

Open **Settings → Account** to sign in with your Phone Harness CLI account.
Click **+** to open an assigned iPhone or a saved or temporary Android phone.
Closing a tab leaves the session running and it can still use credits.
Use the power button to end it. [Cloud setup and session controls](mac/README.md#cloud-phones)

## Availability

- **European Union** — BetterMirroring uses [AirPlay Screen Mirroring](https://support.apple.com/en-ie/102661),
  so viewing should work where AirPlay is available, including in the EU.
  We haven’t verified this on a device in the EU. Apple’s [iPhone Mirroring](https://support.apple.com/en-ie/120421)
  is a separate feature that the Phone Harness Mac CLI still uses.
- **Windows** — [Physical iPhone tests](https://github.com/phone-harness/phone-harness/pull/260)
  confirmed taps, dragging and typing. The first frame can take time to appear
  and video may be choppy.
- **Linux** — The experimental receiver supports one local iPhone. Raspberry Pi
  control still needs verification.
