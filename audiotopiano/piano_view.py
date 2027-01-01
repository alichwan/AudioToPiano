"""Self-contained HTML/JS piano visualizer (falling-notes roll + keyboard)
synchronized with audio playback."""

from __future__ import annotations

import base64
import json

from .analysis import NoteEvent
from .notes import MIDI_MAX, MIDI_MIN


def _data_uri(mp3: bytes) -> str:
    return "data:audio/mpeg;base64," + base64.b64encode(mp3).decode("ascii")


def piano_html(events: list[NoteEvent], piano_mp3: bytes, original_mp3: bytes | None = None,
               roll_height: int = 260, key_height: int = 150) -> str:
    notes = [{"m": e.midi, "s": round(e.start, 4), "e": round(e.end, 4), "v": round(e.velocity, 3)}
             for e in events]
    cfg = {
        "min": MIDI_MIN, "max": MIDI_MAX, "notes": notes,
        "piano": _data_uri(piano_mp3),
        "original": _data_uri(original_mp3) if original_mp3 else None,
    }
    return (_TEMPLATE
            .replace("__CONFIG__", json.dumps(cfg))
            .replace("__ROLL_H__", str(roll_height))
            .replace("__KEY_H__", str(key_height)))


def component_height(roll_height: int = 260, key_height: int = 150) -> int:
    return roll_height + key_height + 110


_TEMPLATE = r"""
<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
  :root { --bg:#14161c; --panel:#1d2029; --text:#e8e9ee; --muted:#9aa0ad; --accent:#ff8a3d; }
  * { box-sizing:border-box; }
  body { margin:0; font-family: -apple-system, system-ui, "Segoe UI", sans-serif; color:var(--text); background:transparent; }
  .wrap { background:var(--bg); border-radius:12px; padding:12px; }
  .bar { display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin-bottom:10px; }
  audio { flex:1; min-width:260px; height:36px; }
  .seg { display:inline-flex; background:var(--panel); border-radius:8px; padding:3px; }
  .seg button { border:0; background:transparent; color:var(--muted); padding:6px 12px; border-radius:6px; cursor:pointer; font-size:13px; }
  .seg button.on { background:var(--accent); color:#1a1a1a; font-weight:600; }
  .now { font-size:13px; color:var(--muted); min-height:18px; margin:0 2px 6px; font-variant-numeric: tabular-nums; }
  .now b { color:var(--text); }
  #roll { width:100%; height:__ROLL_H__px; display:block; background:#0e1015; border-radius:8px 8px 0 0; }
  #keys { position:relative; width:100%; height:__KEY_H__px; user-select:none; }
  .k { position:absolute; top:0; border-radius:0 0 5px 5px; cursor:pointer; transition: background 40ms; }
  .w { height:100%; background:#f4f4f1; border:1px solid #2a2a2a; z-index:1; }
  .b { height:62%; background:#1b1b1e; border:1px solid #000; z-index:2; }
  .w.on { background:var(--c); }
  .b.on { background:var(--c); }
  .lbl { position:absolute; bottom:5px; width:100%; text-align:center; font-size:9px; color:#666; pointer-events:none; }
  .lbl.c { color:#222; font-weight:700; }
  .on .lbl { color:#111; }
</style></head>
<body><div class="wrap">
  <div class="bar">
    <div class="seg" id="src">
      <button data-src="piano" class="on">Piano</button>
      <button data-src="original">Original</button>
    </div>
    <audio id="player" controls preload="auto"></audio>
  </div>
  <div class="now" id="now">&nbsp;</div>
  <canvas id="roll"></canvas>
  <div id="keys"></div>
</div>
<script>
const CFG = __CONFIG__;
const NAMES = ["C","C#","D","D#","E","F","F#","G","G#","A","A#","B"];
const isBlack = m => [1,3,6,8,10].includes(m % 12);
const name = m => NAMES[m % 12] + (Math.floor(m / 12) - 1);
const hue = m => (m % 12) * 30;
const color = (m, v, a) => `hsla(${hue(m)}, 85%, ${62 - 18 * (v ?? 1)}%, ${a ?? 1})`;
const LOOKAHEAD = 3.0;  // seconds visible above the keyboard

// ---- keyboard geometry (fractions of the width) ----
const whites = [];
for (let m = CFG.min; m <= CFG.max; m++) if (!isBlack(m)) whites.push(m);
const WW = 1 / whites.length, BW = WW * 0.62;
const geom = {};
whites.forEach((m, i) => geom[m] = { x: i * WW, w: WW, black: false });
for (let m = CFG.min; m <= CFG.max; m++) if (isBlack(m)) {
  const left = geom[m - 1];
  geom[m] = { x: left.x + WW - BW / 2, w: BW, black: true };
}

const keysEl = document.getElementById("keys");
const keyEls = {};
for (let m = CFG.min; m <= CFG.max; m++) {
  const g = geom[m], el = document.createElement("div");
  el.className = "k " + (g.black ? "b" : "w");
  el.style.left = (g.x * 100) + "%";
  el.style.width = (g.w * 100) + "%";
  el.title = name(m);
  if (!g.black) {
    const l = document.createElement("div");
    l.className = "lbl" + (m % 12 === 0 ? " c" : "");
    l.textContent = (m % 12 === 0 || m === CFG.min) ? name(m) : NAMES[m % 12];
    el.appendChild(l);
  }
  el.addEventListener("mousedown", () => pluck(m));
  keysEl.appendChild(el);
  keyEls[m] = el;
}

// ---- click a key to hear it (simple WebAudio tone) ----
let actx = null;
function pluck(m) {
  actx = actx || new (window.AudioContext || window.webkitAudioContext)();
  const f = 440 * Math.pow(2, (m - 69) / 12), t = actx.currentTime;
  const g = actx.createGain();
  g.gain.setValueAtTime(0.0001, t);
  g.gain.exponentialRampToValueAtTime(0.35, t + 0.005);
  g.gain.exponentialRampToValueAtTime(0.0001, t + 1.2);
  g.connect(actx.destination);
  [1, 2, 3, 4].forEach((n, i) => {
    const o = actx.createOscillator(), og = actx.createGain();
    o.frequency.value = f * n; og.gain.value = 1 / Math.pow(n, 1.8);
    o.connect(og).connect(g); o.start(t); o.stop(t + 1.25);
  });
  flash(m);
}
function flash(m) {
  const el = keyEls[m]; el.classList.add("on"); el.style.setProperty("--c", color(m, 0.6));
  setTimeout(() => { if (!active.has(m)) el.classList.remove("on"); }, 250);
}

// ---- audio source switching ----
const player = document.getElementById("player");
player.src = CFG.piano;
const srcBtns = document.querySelectorAll("#src button");
if (!CFG.original) srcBtns[1].style.display = "none";
srcBtns.forEach(btn => btn.addEventListener("click", () => {
  if (btn.classList.contains("on")) return;
  srcBtns.forEach(b => b.classList.toggle("on", b === btn));
  const t = player.currentTime, playing = !player.paused;
  player.src = CFG[btn.dataset.src];
  player.addEventListener("loadedmetadata", () => {
    player.currentTime = Math.min(t, player.duration || t);
    if (playing) player.play();
  }, { once: true });
}));

// ---- rendering loop ----
const canvas = document.getElementById("roll"), ctx = canvas.getContext("2d");
const notes = CFG.notes;
let active = new Set();

function resize() {
  const r = window.devicePixelRatio || 1;
  canvas.width = canvas.clientWidth * r; canvas.height = canvas.clientHeight * r;
  ctx.setTransform(r, 0, 0, r, 0, 0);
}
window.addEventListener("resize", resize); resize();

function draw() {
  const t = player.currentTime || 0;
  const W = canvas.clientWidth, H = canvas.clientHeight;
  ctx.clearRect(0, 0, W, H);
  // octave guide lines at each C
  ctx.strokeStyle = "rgba(255,255,255,0.06)"; ctx.lineWidth = 1;
  for (let m = CFG.min; m <= CFG.max; m++) if (m % 12 === 0) {
    const x = geom[m].x * W; ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke();
  }
  const now = new Set(), nowVel = {};
  for (const n of notes) {
    if (n.e < t || n.s > t + LOOKAHEAD) continue;
    const g = geom[n.m];
    const yBot = H - (n.s - t) / LOOKAHEAD * H;
    const yTop = H - (n.e - t) / LOOKAHEAD * H;
    const y0 = Math.max(0, yTop), y1 = Math.min(H, yBot);
    const x = g.x * W + 1, w = Math.max(2, g.w * W - 2);
    ctx.fillStyle = color(n.m, n.v, 0.35 + 0.65 * n.v);
    ctx.beginPath();
    ctx.roundRect ? ctx.roundRect(x, y0, w, Math.max(2, y1 - y0), 3) : ctx.rect(x, y0, w, Math.max(2, y1 - y0));
    ctx.fill();
    if (n.s <= t && t < n.e) { now.add(n.m); nowVel[n.m] = Math.max(nowVel[n.m] || 0, n.v); }
  }
  for (const m of active) if (!now.has(m)) keyEls[m].classList.remove("on");
  for (const m of now) {
    keyEls[m].classList.add("on"); keyEls[m].style.setProperty("--c", color(m, nowVel[m]));
  }
  active = now;
  const list = [...now].sort((a, b) => a - b).map(name);
  document.getElementById("now").innerHTML =
    `${t.toFixed(2)} s &nbsp;·&nbsp; ` + (list.length ? "Playing: <b>" + list.join("  ") + "</b>" : "—");
  requestAnimationFrame(draw);
}
requestAnimationFrame(draw);
</script></body></html>
"""
