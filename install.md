# phone-harness install

phone-harness drives a real phone. First-run flow for agents:
https://github.com/phone-harness/phone-harness/blob/main/onboarding.md.
Day-to-day usage is `phone-harness skill`. It works with an **iPhone**
through iPhone Mirroring on Mac or BetterMirroring on Windows or Linux, an **Android** over adb (USB or
Wi‑Fi), or a phone from Phone Harness Cloud — an Android over adb, or an
iPhone the helpers drive over HTTPS (`phone-harness cloud start` with that
phone's name from `cloud ls`). Same helpers either way; you choose a
default and can switch per call. Reading on-screen text is `screen()`;
the helper names and signatures are in the skill (`SKILL.md`, printed by
`phone-harness skill`).

## Which mode can this machine run?

| Mode | Needs | Detail |
| --- | --- | --- |
| Personal iPhone on Mac | macOS 15+, paired iPhone Mirroring (iOS 18+), Accessibility + Screen Recording for the app that runs Python | [setup/ios.md](https://github.com/phone-harness/phone-harness/blob/main/setup/ios.md) |
| Personal iPhone on Windows (experimental) | Bluetooth LE peripheral support, Windows OCR, Screen Mirroring, Accessibility Zoom on at 1× | [Windows setup](integrations/BetterMirroring/windows/README.md#connect-for-cli-use) |
| Personal iPhone on Linux (experimental) | BlueZ LE peripheral support, local English OCR, Screen Mirroring, Accessibility Zoom at 1× | [Linux setup](integrations/BetterMirroring/linux/README.md#cli-access) |
| Android on the desk | macOS, Linux or Windows; adb; USB or Wireless debugging | [setup/android.md](https://github.com/phone-harness/phone-harness/blob/main/setup/android.md) |
| Cloud iPhone | HTTPS only; a signed-in account | [setup/cloud.md](https://github.com/phone-harness/phone-harness/blob/main/setup/cloud.md) |
| Cloud Android | HTTPS, adb, and outbound TCP to the phone's adb port | [setup/cloud.md](https://github.com/phone-harness/phone-harness/blob/main/setup/cloud.md) |
| Can't install anything | an HTTP client | [setup/api.md](https://github.com/phone-harness/phone-harness/blob/main/setup/api.md) |

A cloud phone is an option for users who don’t have a local phone.

## Fast Path

```bash
uv tool install --python 3.12 --upgrade --force phone-harness
```

Needs [uv](https://docs.astral.sh/uv/) and Python 3.12. The package itself
accepts Python 3.10 or newer. Personal iPhones work on Mac, Windows and Linux. A cloud
iPhone (`cloud start` of the iOS catalog entry) is driven over HTTPS from
any OS. **Android works on macOS, Linux and Windows** and is the default
off a Mac.

Register the skill so the agent reaches for it:

```bash
# Codex
mkdir -p ${CODEX_HOME:-$HOME/.codex}/skills/phone-harness && phone-harness skill > ${CODEX_HOME:-$HOME/.codex}/skills/phone-harness/SKILL.md
```

Claude Code and other agents: register a skill named phone-harness with
`phone-harness skill` as the body plus a short trigger sentence (for
example, "Use this when the task needs the user's phone.").

For a personal iPhone, [set up the connection](#iphone) first. Ask before
downloading BetterMirroring or running receiver diagnostics. On Windows
and Linux the first `doctor ios` check can install dependencies.

For personal commands, set `PHONE_HARNESS_PLATFORM=ios` or
`PHONE_HARNESS_PLATFORM=android` for the process. This keeps the check
on the chosen device even when a cloud session is attached.

```bash
phone-harness <<'PY'
ensure_device()
PY
```

If the check fails, use the sections below.

- Helpers you add live in `~/.phone-harness/agent-workspace`, outside the
  install, so an upgrade does not wipe them. When `~/.phone-harness` is a
  git checkout, they live in
  `~/.local/share/phone-harness/agent-workspace` (`XDG_DATA_HOME` if that
  is set). The same paths are used on every OS. `PH_AGENT_WORKSPACE`
  overrides these. The first run copies the packaged defaults when that
  directory does not exist. An existing workspace is left untouched,
  including a custom `agent_helpers.py`. To get a fresh default, delete
  the workspace folder; it is recreated on the next run.
- The default phone is `phone-harness config set platform ios|android`;
  `phone-harness config` shows every setting and where it came from;
  `PHONE_HARNESS_PLATFORM=android phone-harness …` overrides for one call.
- `phone-harness --doctor` checks the default phone; `--doctor ios` or
  `--doctor android` checks the other.
- Re-run the skill registration after `phone-harness update` so the
  agent's copy matches the code. `phone-harness update` does the upgrade:
  `uv tool upgrade phone-harness` when this is a uv tool, `git pull
  --ff-only` in a checkout, otherwise it prints `pip install -U
  phone-harness` and does not run it. It never updates on its own. A
  newer PyPI release is one stderr line, at most once a day, and only on
  a terminal; `PHONE_HARNESS_NO_UPDATE_CHECK=1` skips the check.
- **No phone on your desk?** `phone-harness cloud login`, then
  `phone-harness cloud ls` and `phone-harness cloud start` (the account
  default) or `phone-harness cloud start PHONE` for a catalog id, label, or
  `ios` / `android` when that names one phone. An Android needs adb, below.
  An iPhone needs no adb and no Mac; driving it is **Cloud iPhone** in
  the skill. A start lasts 15 minutes unless you pass `--for` (`90s`, `15m`,
  or a number of minutes). New accounts get $5 of credit (100 Android minutes).
  A cloud Android emulator bills 5¢ a minute from that credit. A cloud iPhone is
  a real phone on a flat subscription, from $80 a month: it does not bill by the
  minute. An account that has none yet reserves one with `phone-harness cloud
  reserve`, for a $20 per phone refundable deposit: it prints a quote, which
  is authoritative, and a link where the user pays
  ([setup/cloud.md](https://github.com/phone-harness/phone-harness/blob/main/setup/cloud.md)).
  Reservations are for iPhones only (with or without eSIM). Cloud Android
  emulators are on the $20 plan and are not reserved.
- **iMessage from a cloud iPhone.** `phone-harness cloud imessage request
  DEVICE` asks Phone Harness to switch iMessage on for a phone, free. Then
  `phone-harness cloud imessage setup DEVICE` pairs it, once, and
  `phone-harness cloud imessage send DEVICE TO TEXT` sends one iMessage: text
  only, one recipient, no SMS. Recipients see it come from the phone's number
  when it has an eSIM, and otherwise from its Apple Account's email address.
  `phone-harness cloud imessage list DEVICE` reads what the phone sent and
  received (`--follow` prints each new message as it arrives), and
  `phone-harness cloud imessage watch DEVICE` prints each new one as a line
  of JSON, for any program to read with nothing to host. `status` and
  `webhook` (with `webhook test`) are beside them. In a script the
  helpers are `send_imessage(to, text)`, `list_imessages()` and
  `wait_for_imessage()`, which waits for a one-time code or a reply. Only a
  status of `delivered` was seen to arrive, and `sent`, what a send answers
  when the phone hands the message to Messages, is not a failure: never send
  it again to make sure. `list` shows it `delivered` once that is seen, and
  `send --wait-for-delivery` waits for that. The rules are **iMessage on a
  cloud iPhone** in the skill.

No uv? `pip install phone-harness` works too. Upgrade that install with
`pip install -U phone-harness` (what `phone-harness update` prints for it).

## Working from a checkout (contributors)

```bash
git clone https://github.com/phone-harness/phone-harness ~/.phone-harness
cd ~/.phone-harness
pip install -e .
```

`pip install -e .` pulls pyobjc on macOS only. Register the skill the same
way as the Fast Path. A checkout uses its own `agent-workspace/`. Because
that clone sits at `~/.phone-harness`, a separate pip or uv install stores
helpers in `~/.local/share/phone-harness/agent-workspace` instead of
writing into the checkout.

## iPhone

Use `ios` on all three systems. Use `phone-harness config set platform ios`
only if the user wants their personal iPhone as the default.

**Windows and Linux** — BetterMirroring receives AirPlay video and sends
Bluetooth input. Ask before downloading dependencies or starting a session.
Run `phone-harness iphone --help` to check for the receiver, then
`phone-harness doctor ios`. If disconnected, follow the
[Windows](integrations/BetterMirroring/windows/README.md#connect-for-cli-use)
or [Linux](integrations/BetterMirroring/linux/README.md#cli-access) guide.
Start a ten-minute agent session with `phone-harness iphone start`.
Other programs running as the same computer user can also read and
control the iPhone while it’s connected. Use `iphone preview` separately
for manual control.

**Mac** — For agent control, follow [Apple’s iPhone Mirroring setup](setup/ios.md#mac)
and check `phone-harness doctor ios`. Offer the [BetterMirroring installer](integrations/BetterMirroring/README.md#downloads)
only as an optional app for manual control. Ask before downloading it.

### Older CLI

If `phone-harness iphone --help` is unavailable on Windows or Linux, the
installed version and its skill may predate BetterMirroring. Use this
guide for the personal iPhone setup. With the user’s permission,
download and unzip the matching [launcher](integrations/BetterMirroring/README.md#downloads).
In the extracted folder, run the command for that OS.

- Windows PowerShell — `.\BetterMirroring-Windows.cmd --prepare`
- Linux — `sh BetterMirroring-Linux.sh --prepare`

This prints the path to a verified CLI archive without starting a preview.
For this personal iPhone session, use the following command with that path
in place of `phone-harness`, including for diagnostics, starting the receiver
and running helpers. Leave the installed CLI in place.

```sh
uv tool run --python 3.12 --from "PATH_TO_ARCHIVE.zip" phone-harness
```

## Android

See [setup/android.md](https://github.com/phone-harness/phone-harness/blob/main/setup/android.md), then `phone-harness doctor android`.
`phone-harness android` shows known phones; `phone-harness android awake --bg`
keeps one unlocked for a long task and `phone-harness android rest` ends it.

## Both

Set up each as above; `phone-harness config set platform …` picks the default,
`PHONE_HARNESS_PLATFORM=…` picks per call. The desk phones never interfere —
the iPhone uses the local Mac, Windows or Linux connection, the Android uses adb. A
cloud iPhone is a third path: HTTPS ops, covered in the skill.

`phone-harness config set telemetry false` turns off usage telemetry, and so does
`DO_NOT_TRACK=1` or `PHONE_HARNESS_TELEMETRY=0` in the environment. Under Hermes it
is off unless you opt in with `phone-harness config set telemetry true`. Once you
sign in to Phone Harness Cloud, it is linked to your account.

## If It Fails

Check the selected phone with `phone-harness doctor ios` or
`phone-harness doctor android`. Fix the reported requirement before retrying.

- **Windows or Linux iPhone** — If the receiver is missing, check that both devices
  are on the same trusted Wi-Fi. Keep the receiver running. If taps fail,
  check Bluetooth and leave the unlocked phone upright with Zoom on at 1×.
- **Mac iPhone — capture is blank/black**: Screen Recording granted but the
  app that runs your commands wasn't restarted; or Mirroring shows an interstitial (iPhone in Use /
  Connect / Mac Locked) — clear it on the Mac, lock the iPhone if it says in use.
- **Mac iPhone — taps do nothing**: Accessibility missing, or another window stole
  focus (helpers re-activate the window; check for a macOS prompt).
- **Mac iPhone — `--doctor` says pyobjc missing on an install that works**: it is
  running a different Python than the one that has pyobjc. Re-run the Fast
  Path command, or use the interpreter `pip install -e .` used in a checkout.
  Or `pip install pyobjc-framework-Quartz pyobjc-framework-Vision
  pyobjc-framework-Cocoa` for that interpreter.
- **Android — `unauthorized`**: unlock the phone and tap Allow on the "Allow
  USB debugging?" prompt (replug if it does not appear).
- **Android — `no-device`**: USB debugging off, cable/port, or for Wi‑Fi:
  Wireless debugging turned itself off (it does after a reboot) or a different
  network than the Mac. `adb devices` shows what adb sees.
- **Android — `locked`**: unlock the phone; `phone-harness android awake` keeps
  it awake for the session. The harness never types a PIN.
- **Cloud iPhone — `the cloud iPhone is locked or asleep`**: it was left alone
  and went to sleep. `wake()` wakes it and the step can run again. A cloud
  iPhone is set up with no passcode, so there is nothing to type and nothing
  to ask the user for.
- **Cloud iPhone — an iMessage is refused**: the message says why and what to
  do. `imessage_not_enabled` means ask for it with `phone-harness cloud
  imessage request DEVICE`, and Phone Harness switches it on;
  `imessage_needs_setup` means run `phone-harness cloud imessage setup DEVICE`;
  `phone-harness cloud imessage status DEVICE` shows a pause, the caps and
  the use. A setup that says the phone's shortcuts are missing is Phone
  Harness's to fix: nobody builds them.
- **Android — the tree is unavailable on some screen**: that screen never goes
  idle (something animates), so `uiautomator` refuses; read `screenshot()`
  instead or move to a screen that settles.
