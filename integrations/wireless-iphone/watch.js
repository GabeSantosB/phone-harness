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
let link = "starting", grant, enabling = false, finger, inFlight, ackTimer, fitTimer;
let pendingHome, homeTimer;
const homeClickMs = 450;
const queue = [];

function send(event) {
  if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(event));
}

// Size from the decoded picture, including the actual Chrome frame and title
// bar. Leave the window alone if the user drags it or resizes it afterwards.
function fit(width, height) {
  clearTimeout(fitTimer);
  if (document.fullscreenElement) return;
  const borderX = Math.max(0, outerWidth - innerWidth);
  const borderY = Math.max(0, outerHeight - innerHeight);
  const scale = Math.min((screen.availHeight - borderY - 22) / height,
                         (screen.availWidth - borderX - 22) / width);
  const w = Math.round(width * scale) + borderX;
  const h = Math.round(height * scale) + borderY;
  if (scale <= 0) return;
  window.resizeTo(w, h);
  window.moveTo(screen.availLeft + Math.round((screen.availWidth - w) / 2),
                screen.availTop + Math.round((screen.availHeight - h) / 2));
  fitTimer = setTimeout(() => {
    if (socket?.readyState === WebSocket.OPEN &&
        Math.abs(innerWidth - innerHeight * width / height) <= 2) socket.send("fitted");
  }, 350);
}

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
  byId("help").textContent = tips[link] || tips.waiting;
  byId("enable").disabled = link !== "ready" || enabling;
}

function askControl() {
  if (!displayed || grant || enabling || dialog.open) return;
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
}

byId("enable").onclick = () => {
  if (!displayed || link !== "ready" || enabling || !dialog.open) return;
  enabling = true;
  promptText();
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
window.addEventListener("blur", () => release());
document.addEventListener("visibilitychange", () => { if (document.hidden) release(); });

function hideCode() {
  byId("pin").hidden = true;
  byId("pin").textContent = "";
  byId("codeButton").setAttribute("aria-expanded", "false");
  byId("codeButton").textContent = "Show AirPlay code";
}
byId("codeButton").onclick = () => {
  if (!byId("pin").hidden) return hideCode();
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
function message(title, text="", retry=false) {
  resetVideo();
  pairingCode = "";
  hideCode();
  byId("waiting").hidden = false;
  byId("heading").textContent = title;
  byId("info").textContent = text;
  byId("info").hidden = !text;
  byId("steps").hidden = byId("hint").hidden = byId("codeButton").hidden = true;
  byId("again").hidden = !retry;
}
function state(data) {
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
    case "starting":
      link = "starting";
      message("Starting preview…");
      break;
    case "ready":
      message("Mirror your iPhone");
      if (data.stats) {
        statsTimer = setInterval(() => {
          if (drawn || decodeErrors) send({type:"stats", drawn, errors:decodeErrors});
        }, 3000);
      }
      byId("name").textContent = data.name;
      byId("pc").textContent = data.pc;
      pairingCode = data.pin;
      byId("steps").hidden = byId("hint").hidden = byId("codeButton").hidden = false;
      fit(390,844);
      break;
    case "ended":
      message("Mirroring ended", "", true);
      break;
    case "timeout":
      message("No video received", "Check that both devices are on the same Wi-Fi, then try again.", true);
      break;
    case "unavailable":
      message("Receiver unavailable", "Check your Wi-Fi and close any other AirPlay receiver on this PC.", true);
      break;
    default:
      message("Preview interrupted", "Stop Screen Mirroring on your iPhone, then try again.", true);
  }
}
function draw(frame) {
  try {
    if (screenView.width !== frame.displayWidth || screenView.height !== frame.displayHeight) {
      release();
      screenView.width = frame.displayWidth;
      screenView.height = frame.displayHeight;
      fit(screenView.width,screenView.height);
    }
    ctx.drawImage(frame, 0, 0);
    drawn++;
    if (!displayed) {
      displayed = true;
      pairingCode = "";
      hideCode();
      byId("waiting").hidden = true;
      screenView.hidden = false;
      if (socket.readyState === WebSocket.OPEN) socket.send("displayed");
    }
    clearTimeout(staleTimer);
    // Static iPhone screens can legitimately go quiet for a full minute.
    staleTimer = setTimeout(() => {
      release();
      dialog.close();
      displayed = false;
      screenView.hidden = true;
      screenView.width = screenView.height = 1;
      if (document.fullscreenElement) document.exitFullscreen().catch(()=>{});
      byId("waiting").hidden = false;
      byId("steps").hidden = byId("hint").hidden = byId("codeButton").hidden = true;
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
    else video(data);
  };
  socket.onclose = ev => {
    if (ev.code===1008 && attempt<5) {
      retryTimer = setTimeout(()=>connect(attempt+1),350);
      return;
    }
    message("Preview closed", "Open the local preview launcher to start again.");
    sessionStorage.removeItem("watch");
  };
}
byId("again").onclick = () => {
  if (socket?.readyState === WebSocket.OPEN) {
    message("Starting preview…");
    socket.send("retry");
  }
};
window.addEventListener("pagehide",()=>{clearTimeout(retryTimer);release();socket?.close();resetVideo()});
if (!ticket) message("Open the local preview launcher");
else if (!window.VideoDecoder) message("Open this preview in Chrome", "This browser cannot decode the live stream.");
else connect();
