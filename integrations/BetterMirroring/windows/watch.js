"use strict";

const byId = id => document.getElementById(id);
const screenView = byId("video");
const ctx = screenView.getContext("2d", {alpha:false, desynchronized:true});
const ticket = location.hash.slice(1) || sessionStorage.getItem("watch");
history.replaceState(null, "", "/");
if (ticket) sessionStorage.setItem("watch", ticket);
let socket, decoder, codec, pairingCode, retryTimer, staleTimer;
let waitingForKey = true;
let displayed = false;
let statsTimer, drawn = 0, decodeErrors = 0;
const dialog = byId("control");
const settings = byId("settings");
const details = byId("details");
let phase = "opening";
let link = "starting", grant, enabling = false, finger, inFlight, ackTimer, fitTimer;
let pendingHome, homeTimer;
const homeClickMs = 450;
const queue = [];

function send(event) {
  if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(event));
}

const active = () => phase === "starting" || phase === "ready";

// Fit once at launch and on picture size changes. The footer never overlays
// the phone's bottom edge, even when a short desktop needs side margins.
function fit(width, height) {
  clearTimeout(fitTimer);
  if (document.fullscreenElement) return;
  const borderX = Math.max(0, outerWidth - innerWidth);
  const borderY = Math.max(0, outerHeight - innerHeight);
  const maxW = screen.availWidth - borderX - 22;
  const maxH = screen.availHeight - borderY - 22;
  const footer = document.querySelector("footer").offsetHeight;
  if (maxW <= 0 || maxH <= footer) return;
  let w = Math.min(414, maxW), h = Math.min(842, maxH);
  if (width && height) {
    const scale = Math.min((maxH - footer) / height, maxW / width);
    w = Math.min(maxW, Math.max(382, Math.round(width * scale)));
    h = Math.round(height * scale) + footer;
  }
  w += borderX;
  h += borderY;
  window.resizeTo(w, h);
  window.moveTo(screen.availLeft + Math.round((screen.availWidth - w) / 2),
                screen.availTop + Math.round((screen.availHeight - h) / 2));
  fitTimer = setTimeout(() => {
    if (width && socket?.readyState === WebSocket.OPEN && active() &&
        Math.abs(innerWidth + borderX - w) <= 2) socket.send("fitted");
  }, 350);
}

const bluetooth = {
  starting:"Starting…", waiting:"Waiting for pairing", touch:"Waiting for touch",
  changed:"Device changed", unavailable:"Unavailable", video:"Connected",
  portrait:"Connected", ready:"Connected"
};
function updateSession() {
  const running = active();
  byId("actions").hidden = byId("detailsButton").hidden = byId("stop").hidden = !running;
  let status = {opening:"Opening…", starting:"Starting…", ready:"Waiting for iPhone",
                stopping:"Stopping…", error:"Session unavailable", closed:"Preview closed"}[phase];
  const paired = ["ready","portrait","video"].includes(link);
  if (displayed) status = grant ? "Control on" : link === "ready" ? "Live · Input ready" : "Live · View only";
  byId("status").textContent = status || "No active session";
  if (!running) return;
  const action = byId("action");
  action.textContent = grant ? "Stop Control" : paired ? "Enable Control" :
    ["unavailable","changed"].includes(link) ? "Control Help" : "Pair for Control";
  action.disabled = enabling || link === "starting" || (paired && (!displayed || link !== "ready"));
  action.classList.toggle("primary", !grant && displayed && link === "ready");
  byId("home").hidden = !grant;
  byId("tip").hidden = !!grant;
  byId("tip").textContent = {
    starting:"Starting Bluetooth…", waiting:"Bluetooth is optional", touch:"Reconnect Bluetooth",
    video:"Bluetooth connected", changed:"Device changed", unavailable:"Bluetooth unavailable",
    portrait:"Rotate iPhone to portrait", ready:displayed ? "Use the same iPhone for both links." : "Bluetooth connected"
  }[link];
  byId("receiverName").textContent = byId("name").textContent || "Starting…";
  byId("picture").textContent = displayed ? screenView.width + " × " + screenView.height : "Waiting for iPhone";
  byId("bluetooth").textContent = bluetooth[link];
}

function showTab(tab) {
  for (const item of settings.querySelectorAll('[role="tab"]')) {
    const selected = item === tab;
    item.tabIndex = selected ? 0 : -1;
    item.setAttribute("aria-selected", String(selected));
    byId(item.getAttribute("aria-controls")).hidden = !selected;
  }
}
for (const tab of settings.querySelectorAll('[role="tab"]')) {
  tab.onclick = () => showTab(tab);
  tab.onkeydown = ev => {
    if (!["ArrowLeft","ArrowRight","Home","End"].includes(ev.key)) return;
    ev.preventDefault();
    const next = ev.key === "Home" || (ev.key !== "End" && tab.id === "setupTab")
      ? byId("prefsTab") : byId("setupTab");
    showTab(next);
    next.focus();
  };
}
function openSettings(setup = false) {
  release();
  hideCode();
  dialog.close();
  details.close();
  showTab(byId(setup ? "setupTab" : "prefsTab"));
  settings.showModal();
  byId("setup").scrollTop = 0;
}
byId("gearButton").onclick = () => openSettings();
byId("hint").onclick = byId("guide").onclick = () => openSettings(true);
byId("done").onclick = () => settings.close();
byId("detailsButton").onclick = () => {
  release();
  hideCode();
  details.showModal();
};
window.addEventListener("keydown", ev => {
  if (ev.ctrlKey && ev.key === "," && !byId("gearButton").disabled && !settings.open) {
    ev.preventDefault();
    openSettings();
  }
});

function applySettings() {
  const theme = settings.querySelector('input[name="theme"]:checked').value;
  document.documentElement.style.colorScheme = theme === "system" ? "light dark" : theme;
  return theme;
}
settings.onchange = () => {
  const theme = applySettings();
  byId("unsaved").hidden = true;
  send({type:"preferences", theme});
};

byId("home").onclick = () => {
  if (grant && finger == null) {
    screenView.focus({preventScroll:true});
    input({type:"home"});
  }
};
byId("action").onclick = () => grant ? release() : askControl();

function promptText() {
  const pc = byId("pc").textContent;
  const tips = {
    starting: "Starting Bluetooth…",
    waiting: "On this iPhone, open Settings → Bluetooth and connect to " + pc + ".",
    touch: "Waiting for touch. Reconnect to " + pc + " in Bluetooth settings.",
    changed: "The Bluetooth device changed. Disconnect other devices and restart this preview.",
    unavailable: "Bluetooth is unavailable. Check Bluetooth on this PC and reopen the preview.",
    video: "Waiting for the live picture. Keep your iPhone unlocked.",
    portrait: "Hold your iPhone upright for touch control.",
    ready: "Confirm this is the same iPhone connected to " + pc +
      " over Bluetooth. Keep it upright with Accessibility → Zoom on at 1×. Esc stops control."
  };
  const canEnable = displayed && link === "ready";
  byId("question").textContent = canEnable ? "Control this iPhone?" : "Connect for control";
  byId("help").textContent = !displayed && link === "ready" ? tips.video : tips[link] || tips.waiting;
  byId("enable").hidden = !canEnable;
  byId("enable").disabled = !canEnable || enabling;
  byId("cancel").textContent = displayed ? "View only" : "Done";
}

function askControl() {
  if (!active() || grant || enabling || dialog.open) return;
  promptText();
  dialog.showModal();
}

function release(notify = true) {
  const wasActive = grant || enabling;
  clearTimeout(ackTimer);
  clearTimeout(homeTimer);
  pendingHome = null;
  queue.length = 0;
  inFlight = grant = null;
  enabling = false;
  if (finger != null && screenView.hasPointerCapture(finger)) screenView.releasePointerCapture(finger);
  finger = null;
  screenView.classList.remove("live");
  screenView.setAttribute("aria-label", "Live iPhone screen. Click or press Enter for control.");
  if (notify && wasActive) send({type:"release"});
  if (wasActive) updateSession();
}

byId("enable").onclick = () => {
  if (!displayed || link !== "ready" || enabling || !dialog.open) return;
  enabling = true;
  promptText();
  updateSession();
  send({type:"enable", width:screenView.width, height:screenView.height});
};
byId("cancel").onclick = () => { release(); dialog.close(); };
dialog.oncancel = () => release();

function controlState(data) {
  link = data.control;
  if (data.grant && enabling && displayed && dialog.open && document.hasFocus()) {
    grant = data.grant;
    enabling = false;
    dialog.close();
    screenView.focus({preventScroll:true});
    screenView.classList.add("live");
    screenView.setAttribute("aria-label","iPhone control enabled. Press Escape to stop.");
  } else {
    const failed = enabling && link === "ready";
    release(false);
    if (data.grant) send({type:"release"});
    promptText();
    if (failed) byId("help").textContent = "The picture changed. Check the iPhone and try again.";
  }
  updateSession();
}

// Keep one report in flight. Only replace consecutive motion samples, never
// a down, an up, or a keystroke. Unsent input is discarded on focus loss.
function flush() {
  if (inFlight || !queue.length || !grant) return;
  inFlight = queue.shift();
  send({...inFlight, grant});
  ackTimer = setTimeout(() => release(), 2200);
}
function input(event) {
  if (!grant || !displayed || !document.hasFocus()) return;
  if (event.phase === "move" && queue.at(-1)?.phase === "move") queue.pop();
  if (queue.length >= 24) return release();
  queue.push(event);
  flush();
}
function touch(ev, phase) {
  const rect = screenView.getBoundingClientRect();
  const {width, height} = screenView;
  const scale = Math.min(rect.width / width, rect.height / height);
  if (!scale) return;
  const x = (ev.clientX - rect.left - (rect.width - width * scale) / 2) / scale;
  const y = (ev.clientY - rect.top - (rect.height - height * scale) / 2) / scale;
  if (phase === "down" && (x < 0 || x >= width || y < 0 || y >= height)) return;
  return {type:"touch",phase,width,height,
          x:Math.max(0, Math.min(width-1, x)),y:Math.max(0, Math.min(height-1, y))};
}

// Only defer the first contact in the Home bar area. A quick click sends
// Home on release, while movement or a long hold starts a real touch.
function startContact(point, time) {
  const {x, y, width, height} = point;
  if (y < height * .975 || Math.abs(x - width / 2) > width * .22) {
    return input(point);
  }
  pendingHome = {start:point, time};
  homeTimer = setTimeout(() => {
    pendingHome = null;
    input(point);
  }, homeClickMs);
}

function continueContact(point, time) {
  if (!point) return release();
  if (pendingHome) {
    const {start, time:began} = pendingHome;
    const dx = Math.abs(point.x - start.x);
    const up = start.y - point.y;
    const threshold = start.height * .006;
    const stationary = Math.max(dx, Math.abs(up)) < threshold;
    if (point.phase === "move" && stationary) return;
    clearTimeout(homeTimer);
    pendingHome = null;
    if (point.phase === "up" && stationary && time - began < homeClickMs) {
      return input({type:"home"});
    }
    // iOS expects a manual upward swipe to begin at the bottom edge.
    if (up >= threshold && up > 1.25 * dx) start.y = start.height - 1;
    input(start);
  }
  input(point);
}

screenView.onpointerdown = ev => {
  if (ev.button !== 0 || !ev.isPrimary || finger != null) return;
  const point = touch(ev, "down");
  if (!point) return;
  screenView.focus({preventScroll:true});
  if (!grant) return;
  ev.preventDefault();
  finger = ev.pointerId;
  screenView.setPointerCapture(finger);
  startContact(point, ev.timeStamp);
};
screenView.onclick = ev => { if (!grant && touch(ev, "down")) askControl(); };
screenView.onpointermove = ev => {
  if (ev.pointerId === finger) continueContact(touch(ev,"move"), ev.timeStamp);
};
screenView.onpointerup = ev => {
  if (ev.pointerId !== finger) return;
  finger = null;
  continueContact(touch(ev,"up"), ev.timeStamp);
};
screenView.onpointercancel = screenView.onlostpointercapture = ev => {
  if (ev.pointerId === finger) release();
};
screenView.oncontextmenu = ev => ev.preventDefault();
const keys = new Set(["Enter","Backspace","Delete","ArrowUp","ArrowDown","ArrowLeft",
                      "ArrowRight","Home","End","PageUp","PageDown"]);
screenView.onkeydown = ev => {
  if (ev.isComposing || ev.ctrlKey || ev.metaKey || ev.altKey) return;
  if (!grant) {
    if (ev.key === "Enter" && !ev.repeat) { ev.preventDefault(); askControl(); }
    return;
  }
  if (ev.key === "Escape" || ev.key === "Tab") { release(); return; }
  if (!keys.has(ev.key) && !/^[ -~]$/.test(ev.key)) return;
  ev.preventDefault();
  if (finger == null) input({type:"key", key:ev.key, modifiers:ev.shiftKey && keys.has(ev.key) ? 2 : 0});
};
window.addEventListener("blur", () => { release(); hideCode(); });
document.addEventListener("visibilitychange", () => { if (document.hidden) release(); });

function hideCode() {
  byId("pin").hidden = true;
  byId("pin").textContent = "";
  byId("codeButton").setAttribute("aria-expanded", "false");
  byId("codeButton").textContent = "Show AirPlay code";
}
byId("codeButton").onclick = () => {
  if (!pairingCode || !byId("pin").hidden) return hideCode();
  byId("pin").textContent = pairingCode;
  byId("pin").hidden = false;
  byId("codeButton").setAttribute("aria-expanded", "true");
  byId("codeButton").textContent = "Hide AirPlay code";
};

function resetVideo() {
  clearInterval(statsTimer);
  drawn = decodeErrors = 0;
  release(false);
  dialog.close();
  clearTimeout(fitTimer);
  clearTimeout(staleTimer);
  if (decoder && decoder.state !== "closed") decoder.close();
  decoder = codec = null;
  waitingForKey = true;
  displayed = false;
  screenView.hidden = true;
  screenView.width = screenView.height = 1;
  if (document.fullscreenElement) document.exitFullscreen().catch(()=>{});
}
function receiverName(name) {
  byId("name").textContent = name;
  byId("guideName").textContent = name || "Phone Harness with your PC name";
  byId("receiverArt").textContent = name.length > 20 ? name.slice(0,19) + "…" : name || "Phone Harness PC";
}

function message(next, title = "Mirror your iPhone", text = "") {
  const wasLive = displayed;
  phase = next;
  resetVideo();
  details.close();
  pairingCode = "";
  hideCode();
  receiverName("");
  byId("waiting").hidden = false;
  byId("heading").textContent = title;
  byId("info").textContent = text;
  byId("info").hidden = !text;
  byId("steps").hidden = true;
  const retry = next === "ended" || next === "error";
  byId("again").hidden = next === "closed";
  byId("again").disabled = !retry && next !== "idle";
  byId("startLabel").textContent = retry ? "Start Again" :
    next === "stopping" ? "Stopping…" : next === "starting" ? "Starting…" : "Start Session";
  byId("startIcon").setAttribute("href", retry ? "#restart" : "#arrow");
  byId("gearButton").disabled = next === "closed";
  updateSession();
  if (wasLive || next === "idle") fit();
}

function state(data) {
  if (data.unsaved) {
    byId("unsaved").hidden = false;
    return;
  }
  if (phase === "stopping" && (!data.state || ["starting","ready"].includes(data.state))) return;
  if (data.control) return controlState(data);
  if (data.ack) {
    if (grant === data.ack) {
      clearTimeout(ackTimer);
      inFlight = null;
      flush();
    }
    return;
  }
  switch (data.state) {
    case "idle":
      byId("pc").textContent = byId("pcArt").textContent = byId("guidePc").textContent = data.pc;
      for (const input of settings.querySelectorAll("input")) input.checked = input.value === data[input.name];
      applySettings();
      message("idle");
      break;
    case "starting":
      link = "starting";
      message("starting");
      break;
    case "ready":
      phase = "ready";
      byId("again").hidden = true;
      byId("steps").hidden = false;
      receiverName(data.name);
      pairingCode = data.pin;
      updateSession();
      if (data.stats) {
        statsTimer = setInterval(() => {
          if (drawn || decodeErrors) send({type:"stats", drawn, errors:decodeErrors});
        }, 3000);
      }
      break;
    case "stopping":
      message("stopping", "Disconnecting…");
      break;
    case "ended":
      message("ended", "Preview ended", "Mirroring and control are off.");
      break;
    case "control_lost":
    case "video_lost":
    case "disconnected":
      message("error", "AirPlay disconnected", "Start again and reconnect from Screen Mirroring on your iPhone.");
      break;
    case "startup_timeout":
      message("error", "Receiver took too long", "Check Wi-Fi on this PC and try again.");
      break;
    case "no_video":
      message("error", "No video received", "Check that both devices are on the same Wi-Fi, then try again.");
      break;
    case "unavailable":
      message("error", "Receiver unavailable", "Check your Wi-Fi and close any other AirPlay receiver on this PC.");
      break;
    default:
      message("error", "Preview interrupted", "Stop Screen Mirroring on your iPhone, then try again.");
  }
}
function draw(frame) {
  try {
    if (screenView.width !== frame.displayWidth || screenView.height !== frame.displayHeight) {
      release();
      screenView.width = frame.displayWidth;
      screenView.height = frame.displayHeight;
      fit(screenView.width,screenView.height);
      if (displayed) updateSession();
    }
    ctx.drawImage(frame, 0, 0);
    drawn++;
    if (!displayed) {
      displayed = true;
      pairingCode = "";
      hideCode();
      byId("waiting").hidden = true;
      screenView.hidden = false;
      updateSession();
      if (dialog.open) promptText();
      if (socket.readyState === WebSocket.OPEN) socket.send("displayed");
    }
    clearTimeout(staleTimer);
    // Static iPhone screens can legitimately go quiet for a full minute.
    staleTimer = setTimeout(() => {
      release();
      if (socket.readyState === WebSocket.OPEN) socket.send("stale");
      dialog.close();
      displayed = false;
      screenView.hidden = true;
      screenView.width = screenView.height = 1;
      if (document.fullscreenElement) document.exitFullscreen().catch(()=>{});
      byId("waiting").hidden = false;
      byId("steps").hidden = true;
      updateSession();
      byId("heading").textContent = "Waiting for video";
      byId("info").textContent = "Unlock your iPhone and check Screen Mirroring.";
      byId("info").hidden = false;
    }, 75000);
  } finally { frame.close(); }
}

// The public receiver delivers complete Annex B frames with a keyframe flag.
function profile(bytes) {
  for (let i=2; i+4<bytes.length; i++) {
    if (bytes[i]===1 && bytes[i-1]===0 && bytes[i-2]===0 && (bytes[i+1]&31)===7) {
      return "avc1." + Array.from(bytes.subarray(i+2,i+5), b=>b.toString(16).padStart(2,"0")).join("");
    }
  }
  return codec || "avc1.42e01f";
}
function decodeError() {
  decodeErrors++;
  release();
  decoder = null;
  waitingForKey = true;
  if (!displayed) byId("heading").textContent = "Waiting for a video frame";
}
function video(buffer) {
  if (buffer.byteLength < 2) return;
  const key = new Uint8Array(buffer)[0] === 1;
  if (waitingForKey && !key) return;
  const bytes = new Uint8Array(buffer,1);
  try {
    if (key) {
      const next = profile(bytes);
      if (!decoder || codec !== next) {
        if (decoder && decoder.state !== "closed") decoder.close();
        codec = next;
        decoder = new VideoDecoder({output:draw, error:decodeError});
        decoder.configure({codec, optimizeForLatency:true});
      }
      waitingForKey = false;
    }
    if (decoder.decodeQueueSize > 20 && !key) {
      waitingForKey = true;
      return;
    }
    decoder.decode(new EncodedVideoChunk({type:key?"key":"delta", timestamp:Math.round(performance.now()*1000),data:bytes}));
  } catch {
    if (decoder && decoder.state !== "closed") decoder.close();
    decodeError();
  }
}
function connect(attempt=0) {
  socket = new WebSocket("ws://"+location.host+"/video");
  socket.binaryType = "arraybuffer";
  socket.onopen = () => socket.send(ticket);
  socket.onmessage = ({data}) => {
    if (typeof data === "string") state(JSON.parse(data));
    else if (phase === "ready") video(data);
  };
  socket.onclose = ev => {
    if (ev.code===1008 && attempt<5) {
      retryTimer = setTimeout(()=>connect(attempt+1),350);
      return;
    }
    settings.close();
    message("closed", "Preview closed", "Reopen Phone Harness to start again.");
    sessionStorage.removeItem("watch");
  };
}
byId("again").onclick = () => {
  if (socket?.readyState === WebSocket.OPEN && !byId("again").disabled) {
    byId("again").disabled = true;
    socket.send("start");
  }
};
byId("stop").onclick = () => {
  if (socket?.readyState === WebSocket.OPEN && active()) {
    release();
    message("stopping");
    socket.send("stop");
  }
};
window.addEventListener("pagehide",()=>{clearTimeout(retryTimer);release();socket?.close();resetVideo()});
if (!ticket) message("closed", "Open Phone Harness from its shortcut");
else if (!window.VideoDecoder) message("closed", "Video unavailable", "This browser cannot decode the live stream.");
else connect();
