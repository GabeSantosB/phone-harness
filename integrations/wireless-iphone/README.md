# Personal iPhone on Windows

The experimental receiver is included with Phone Harness. It reads the
screen over AirPlay and sends touch and keyboard input over Bluetooth.
Use a trusted Wi-Fi network. Use the same iPhone for both connections.
While connected, programs running as your Windows user can read the screen
and send input. The control endpoint listens only on this PC.

## Connect

Run `phone-harness doctor ios` in Windows PowerShell. If the iPhone is
connected, skip to **Use Phone Harness**. Otherwise check the Windows OCR
and Bluetooth results. Install a Windows OCR language if needed. Turn on
Bluetooth and check that the adapter supports LE peripheral mode.

Start the receiver and leave it running. The first run needs internet
access for uv to install the receiver dependencies.

    phone-harness iphone start

1. In iPhone Settings > Bluetooth, select this PC. Confirm the matching
   codes if asked. Skip this step if the PC is already connected.
2. Open Control Center > Screen Mirroring. Select **Phone Harness** with
   the PC name. Enter the code from the terminal only if asked.
3. Keep the iPhone upright and unlocked. For taps and drags, turn on
   Settings > Accessibility > Zoom and keep the view at 1×. If the screen
   enlarges, double-tap with three fingers. Wait for **Ready** in the terminal.

## Use Phone Harness

In a second PowerShell window, run a read-only check. The platform override
limits this shell to the personal iPhone even if a cloud phone is attached.

    $env:PHONE_HARNESS_PLATFORM = "ios"
    phone-harness doctor ios
    'print(connection_state(), ensure_device()["w"])' | phone-harness

Watch the iPhone for live changes. To see the current frame on Windows,
use the same shell. This saves a PNG in the temporary folder and opens it
in your image viewer. Remove the PNG when you finish.

    'import os; os.startfile(screenshot())' | phone-harness

Use a US English keyboard layout. To make the personal iPhone the default
for future shells, run `phone-harness config set platform ios`.

## Disconnect

Press Ctrl+C in the receiver terminal or stop Screen Mirroring. The receiver
also stops after ten minutes. Bluetooth pairing stays in Windows.

The receiver keeps the latest frame in memory. It does not start a cloud session.
