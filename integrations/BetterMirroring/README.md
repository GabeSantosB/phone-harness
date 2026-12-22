# BetterMirroring by Phone Harness

Mirror an unlocked iPhone on your computer over AirPlay. Add Bluetooth control
to click, swipe and type. You don't need Developer Mode or an app on the phone.

## Setup

Connect the iPhone and computer to the same trusted Wi-Fi network. Keep the
phone unlocked. To run from this checkout, install [uv](https://docs.astral.sh/uv/)
and run the commands below from the repository root.

| Build | What you need | Receiver to select on iPhone |
| --- | --- | --- |
| [macOS](mac/README.md) | BetterMirroring.app, or uv to build it locally | **BetterMirroring** and the four characters shown in the app |
| [Windows](windows/README.md) (experimental) | Phone Harness with the Windows receiver, uv and Google Chrome | **Phone Harness** and the PC name |

### macOS

Open **BetterMirroring** from Applications. To build and open it from source, run

```sh
./integrations/BetterMirroring/mac/build.sh
open "$HOME/Applications/BetterMirroring.app"
```

The build updates the same app in `~/Applications`. Click **Connect iPhone**
and allow Local Network access if prompted. The power icon ends a session.
Click **Connect** for a new name and code. The gear opens
**Settings** with appearance, audio and an illustrated setup guide.

### Windows

Run `phone-harness iphone preview` in PowerShell with this version of Phone
Harness installed. To run directly from this checkout, use

```powershell
uv run --python 3.12 phone-harness iphone preview
```

The Windows build opens a local Chrome window. Sessions last up to ten
minutes and audio is muted. For agent access, see the separate
[Windows CLI instructions](windows/README.md#connect-for-cli-use).

### On your iPhone

1. Open **Control Center → Screen Mirroring** and select the receiver shown
   on your computer. Enter the AirPlay code if asked. On Windows, click
   **Show AirPlay code** to reveal it. For viewing only, you're done.
2. For control, connect the **same iPhone** over Bluetooth. Confirm matching
   pairing codes if prompted.
   - **Mac** — Allow Bluetooth and click **Choose Bluetooth target…** for
     a paired or saved phone. For a new phone, click **Pair for Control →
     Start Pairing** and select your Mac or **PH Keys** in **Settings →
     Bluetooth**. Cancel if either Bluetooth code is missing or they differ.
   - **Windows** — Choose the PC in **Settings → Bluetooth**. The PC needs
     Bluetooth LE peripheral support.
3. For touch, turn on **Settings → Accessibility → Zoom** and leave it at
   **1×**. Double-tap with three fingers if the screen enlarges. Hold the
   phone upright. On Mac, wait for **Input ready** and click **Check Control…**.
   Verify the target and receiver before clicking **Enable Control**.
   Click **Save Phone** below the picture to keep its
   setup in **Devices**. To add another phone, use [Devices → Connect](mac/README.md#multiple-local-iphones-experimental).
   On Windows, click the picture and choose **Enable control**.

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
  iPhone receiver for Linux. [UxPlay](https://github.com/FDH2/UxPlay) is an
  independent AirPlay receiver for viewing on Linux. It doesn't provide
  BetterMirroring's Bluetooth controls.

The [macOS build](mac/) and [Windows build](windows/) share [AirPlay and input
modules](shared/). Phone Harness's Mac CLI still uses Apple's iPhone Mirroring.
