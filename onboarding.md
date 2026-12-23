# Onboarding

You are setting up phone-harness with the user, once. Ask as little as
possible: detect what is already in place, and stop only for the steps that
need the user's hands. Tell them exactly what to do on the phone or in System
Settings, then wait.

## 0. Look before you ask

Check the OS, shell, network and installed CLI version. Wait to run
`phone-harness doctor` until the user chooses a phone. On Windows and
Linux an iPhone diagnostic can download receiver dependencies.

## 1. Choose a phone

If the user hasn’t already chosen, ask which phone to set up first. Offer
**their own iPhone on macOS, Windows or Linux**, a local Android, or a
Phone Harness Cloud phone. Having no Mac or no phone attached yet does
not rule out a personal iPhone. Ask which should be the default if needed.

For a personal iPhone, follow step 2. For Android, go to step 3. For a
cloud phone, go to step 6. If installs are unavailable, explain that
constraint and offer the [API](setup/api.md) for cloud phones.

## 2. Personal iPhone

Use the section for the computer running the agent. Keep any attached cloud
session separate. Set `PHONE_HARNESS_PLATFORM=ios` for personal phone commands
during verification and the demo. Only change the default with
`phone-harness config set platform ios` if the user chose it.

### Windows and Linux

Offer BetterMirroring before running iPhone diagnostics or starting the
receiver. If the user already approved this session, reuse that approval.

> May I download and start BetterMirroring so I can control your iPhone
> over AirPlay and Bluetooth? During the ten-minute session, other programs
> running as your computer user can also see and control the phone.

**Wait for a yes.** If they decline, skip the download and stop this setup.
Do not switch devices or rent a phone. On Windows, use a Windows terminal
outside WSL. On Linux, use the Linux receiver directly.

1. Run `phone-harness iphone --help`. If the command is missing, use the
   [older CLI instructions](install.md#older-cli) for this session. The CLI
   includes the receiver and uv fetches its dependencies when needed.
2. Run `phone-harness doctor ios`. If the phone is ready, verify it’s the
   intended phone and skip to **Verify**. Otherwise check Bluetooth and OCR,
   then run `phone-harness iphone start` in another terminal. Keep it
   running. `iphone preview` is for manual use.
3. Give the user the receiver name. On the same trusted Wi-Fi, have them
   unlock the iPhone, pair with that computer in **Settings → Bluetooth**
   and choose the matching receiver in **Control Center → Screen Mirroring**.
   Have them accept only matching codes. For touch, keep the phone upright
   and turn on **Settings → Accessibility → Zoom** at **1×**.
4. Go to **Verify** below. Stop the receiver you started after the demo,
   if the user skips it or if they cancel. Leave pre-existing sessions alone.

If a check fails, help with the specific requirement in the
[Windows guide](integrations/BetterMirroring/windows/README.md#connect-for-cli-use)
or [Linux guide](integrations/BetterMirroring/linux/README.md#cli-access).

### Mac

Agent control uses Apple’s iPhone Mirroring. If BetterMirroring is already
in Applications, leave it alone. Otherwise offer it once as an optional extra.

> Would you also like me to download and install BetterMirroring? It lets
> you mirror and control an unlocked iPhone yourself. I’ll still use
> Apple’s iPhone Mirroring for agent tasks.

Only after they agree, download the [Mac installer](integrations/BetterMirroring/README.md#downloads),
unzip it and run `sh BetterMirroring-macOS.command` in the extracted folder.
It builds locally with uv. Don’t open a second mirroring session. If they
decline or the install fails, continue with Apple’s setup.

- Pair iPhone Mirroring with the phone once (open the app; the pairing prompts
  need the physical phone).
- Grant **Accessibility** and **Screen Recording** in System Settings →
  Privacy & Security to the app that runs your commands (a terminal, or your
  own agent app). `phone-harness doctor ios` names that app. Screen Recording
  takes effect after that app restarts.

Check first — `phone-harness doctor ios` — and only ask for what is missing.
Whenever you capture or verify the screen, bring the Mirroring window forward
so the user can see what you're doing.

## 3. Android

- Use `phone-harness doctor android` to check for adb. Follow the
  [Android guide](setup/android.md) or the install hint for this OS.
- Ask whether they have a USB cable handy.
  - **USB:** Developer options (Settings → About phone → tap Build number 7×)
    → USB debugging → plug in → tap Allow ("Always allow from this computer").
  - **Wi‑Fi:** Developer options → Wireless debugging (on; same Wi‑Fi as the
    computer) → tap the row → "Pair device with pairing code" → they read you the
    6 digits → `phone-harness android pair CODE`.
- `phone-harness config set platform android` if it is the default.

Check with `phone-harness android` and `phone-harness --doctor android`.

## 4. Verify

Run `phone-harness doctor ios` or `phone-harness doctor android` for the
chosen phone. With `PHONE_HARNESS_PLATFORM` set to that platform for this
process, run `ensure_device()`, `screenshot()` and `screen()`. Describe
what came back to the user.

## 5. Demo (opt-in)

Ask whether to open phone-harness.com on the phone (Safari on iPhone, Chrome
on Android), tap "Star on GitHub" and star the repo for them — only if they say
yes. If the phone is locked or the session is paused, report the doctor status
instead.

## 6. Then, a cloud Android (offer it once, after the demo)

Phone Harness Cloud rents the user their own Android in the cloud: the same
helpers, nothing to pair, and the phone keeps its apps and logins between
sessions. **New accounts start with $5 of credit — the first 100 minutes are
free.** If the user chose a cloud phone at the start, follow the
[cloud setup guide](setup/cloud.md) for that phone. Otherwise offer a cloud
Android only once, after the demo on their own phone.

"Want a cloud Android as well? Same tools, nothing to plug in, and your first
100 minutes are free. It is a one-time sign-in in your browser."

For an iPhone user the pitch is testing on Android without owning one; for an
Android user it is a second, always-available phone. If they say no, note it
in the summary and move on. If yes:

- `phone-harness cloud login` — a URL and a code print, and their browser
  opens. They sign in, or create an account right there if they have none.
  (If sign-ups happen to be on a waitlist at the time, they join it there;
  the sign-in then times out and they come back once invited.) Never click
  Sign up, Join or Approve for them.
- Once signed in: `phone-harness cloud start` (it opens the live view in their
  browser), then the same demo as step 5 on the cloud phone — open
  phone-harness.com in Chrome, offer the star — and `phone-harness cloud
  stop`. Keep it to a few minutes: a cloud Android bills by the minute and the
  credit is theirs. (A cloud iPhone is a flat subscription: it does not bill by
  the minute.)
- A user who wants a cloud iPhone and has none on the account (`phone-harness
  cloud ls` lists no iOS phone) reserves one: ask whether it should have an
  eSIM, which plan, how many, and what it is for, then `phone-harness cloud
  reserve ...`. Reserving takes a $20 per phone refundable deposit. The
  command prints a quote, which is authoritative, and a Stripe Checkout link.
  Hand them the link and stop: paying is theirs, like signing up.
  Reservations are for iPhones only (with or without eSIM). Cloud Android
  emulators are on the $20 plan and are not reserved.

## Rules

Never type a PIN. Never change a phone setting without asking. Never sign the
user up for anything or spend their cloud credit beyond the proof. Connecting
the phone is the user's job — relay the doctor's message and wait; don't
retry-loop. After this, day-to-day usage is the phone-harness skill.
Setup reference and troubleshooting:
https://github.com/phone-harness/phone-harness/blob/main/install.md.
