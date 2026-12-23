# BetterMirroring by Phone Harness

Mirror your iPhone over AirPlay. Add Bluetooth to click, swipe and type.
You don’t need Developer Mode or an app on the iPhone.

## Downloads

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) first.
Download and unzip the file for your computer. Each ZIP contains a small
installer or launcher. On first use it downloads a pinned version of the
source and checks its SHA-256 before running it. Internet access is required.

| Download | After unzipping | Setup |
| --- | --- | --- |
| [**Download for macOS**](downloads/BetterMirroring-macOS.zip?raw=1) | Run `sh BetterMirroring-macOS.command` in Terminal to build and install the app in your Applications folder. | [Mac guide](mac/README.md) |
| [**Download for Windows**](downloads/BetterMirroring-Windows.zip?raw=1) | Install Chrome and double-click `BetterMirroring-Windows.cmd`. | [Windows guide](windows/README.md) |
| [**Download for Linux**](downloads/BetterMirroring-Linux.zip?raw=1) | Install Chromium or Chrome and run `sh BetterMirroring-Linux.sh` in the extracted folder. | [Linux guide](linux/README.md) |

Mac and Windows support multiple local iPhones in tabs or a grid. Linux
supports one iPhone. The Windows and Linux receivers are experimental.

**Using an agent?** On [Windows](windows/README.md#connect-for-cli-use) and
[Linux](linux/README.md#cli-access), use `phone-harness iphone start` for
a ten-minute agent session. The preview is for manual control. On Mac,
the CLI uses Apple’s iPhone Mirroring. BetterMirroring is optional.
If your CLI has no `iphone` command on Windows or Linux, follow the
[older CLI instructions](../../install.md#older-cli).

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
- **Linux** — The experimental receiver supports one local iPhone. Automated
  tests cover the receiver. Control with a physical iPhone still needs verification.
