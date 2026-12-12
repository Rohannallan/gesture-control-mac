// The monitoring console: draws what the product measured and decided (emergency/console.py) over the
// take's video. A missing value is not drawn and never made up.
"use strict";

const css = getComputedStyle(document.documentElement);
const C = name => css.getPropertyValue(name).trim();
const COLOUR = { cyan: C("--cyan"), orange: C("--orange"), white: C("--white"), soft: C("--soft"), dim: C("--dim") };
const BONES = [[5, 6], [5, 7], [7, 9], [6, 8], [8, 10], [5, 11], [6, 12], [11, 12], [11, 13], [13, 15], [12, 14],
               [14, 16], [0, 5], [0, 6]];
const POINT_SCORE = 0.3;     // PEOPLE_KEYPOINT_SCORE: a point counts as seen above it
const FULL = 5, NUMBERED = 15; // up to FULL people get full labels; up to NUMBERED a number; more: markers + crowd
const FONT = '-apple-system, "SF Pro Text", "Helvetica Neue", sans-serif';

const $ = id => document.getElementById(id);
const video = $("video"), canvas = $("overlay"), ctx = canvas.getContext("2d"), view = $("view");
const layers = { skeleton: false, floor: true, zones: true, labels: true, crowd: true, autozoom: true };
let data = null, takes = [], current = null, selected = null, zoomed = null, seenIncidents = new Set();
let firstSeen = {}, fit = { scale: 1, x: 0, y: 0 };

// --- loading -------------------------------------------------------------------------------
async function start() {
  takes = await (await fetch("/api/takes")).json();
  const nav = $("cameras");
  for (const take of takes) {
    for (const camera of take.cameras) {
      const button = document.createElement("button");
      button.textContent = `${take.take} · ${camera}`.toUpperCase();
      button.onclick = () => load(take, camera, button);
      nav.appendChild(button);
    }
  }
  const first = nav.querySelector("button");
  if (first) first.click();
}

async function load(take, camera, button) {
  document.querySelectorAll("nav#cameras button").forEach(b => b.classList.toggle("on", b === button));
  $("status").textContent = "PLAYING THE TAKE THROUGH THE PRODUCT …";
  const help = new URLSearchParams(location.search).get("help");
  data = await (await fetch(`/api/take/${take.id}/${camera}` + (help ? `?help=${help}` : ""))).json();
  current = { take, camera };
  selected = null; zoomed = null; seenIncidents = new Set(); firstSeen = {};
  for (const frame of data.frames) for (const p of frame.people) if (!(p.track in firstSeen)) firstSeen[p.track] = frame.t;
  $("where").textContent = `${data.take} / ${data.place} / ${data.room}`.toUpperCase();
  $("practice").hidden = !data.lab;
  canvas.width = data.size[0]; canvas.height = data.size[1];
  video.width = data.size[0]; video.height = data.size[1];
  video.src = `/video/${take.id}/${camera}`;
  marks();
  closeProfile(); unzoom();
  layout();
  video.play().catch(() => {});
}

// --- time ----------------------------------------------------------------------------------
function frameAt() {
  if (!data || !data.frames.length) return null;
  const index = Math.floor(video.currentTime * data.fps + 1e-3);
  let lo = 0, hi = data.frames.length - 1;
  if (data.frames[0].frame > index) return data.frames[0];
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (data.frames[mid].frame <= index) lo = mid; else hi = mid - 1;
  }
  return data.frames[lo];
}

function marks() {
  const box = $("scrub-marks"); box.innerHTML = "";
  const first = {};
  for (const frame of data.frames) for (const card of frame.incidents) if (!(card.number in first)) first[card.number] = frame;
  const span = data.frames.length ? data.frames[data.frames.length - 1].frame / data.fps : 1;
  for (const frame of Object.values(first)) {
    const mark = document.createElement("span");
    mark.style.left = `${100 * (frame.frame / data.fps) / span}%`;
    box.appendChild(mark);
  }
}

// --- layout and zoom -------------------------------------------------------------------------
function layout() {
  if (!data) return;
  const w = window.innerWidth, h = window.innerHeight - 64 - 84;
  const scale = Math.min(w / data.size[0], h / data.size[1]);
  fit = { scale, x: (w - data.size[0] * scale) / 2, y: 64 + (h - data.size[1] * scale) / 2 };
  place();
}

function place() {
  let { scale, x, y } = fit;
  if (zoomed) {
    const [x1, y1, x2, y2] = zoomed.box;
    const want = Math.min(2.8, Math.max(1.2, 0.5 * (window.innerHeight - 148) / Math.max(40, y2 - y1)));
    scale = fit.scale * want;
    x = window.innerWidth / 2 - ((x1 + x2) / 2) * scale;
    y = 64 + (window.innerHeight - 148) / 2 - ((y1 + y2) / 2) * scale;
  }
  view.style.transform = `translate(${x}px, ${y}px) scale(${scale})`;
}

function zoomTo(person) { zoomed = { track: person.track, box: person.box }; place(); }
function unzoom() { zoomed = null; place(); $("incident-detail").hidden = true; }

// --- drawing -------------------------------------------------------------------------------
function text(words, x, y, colour, size = 13, weight = 600, spacing = 1.5, align = "left") {
  ctx.font = `${weight} ${size}px ${FONT}`;
  ctx.letterSpacing = `${spacing}px`;
  ctx.textAlign = align;
  ctx.fillStyle = "rgba(0,0,0,.6)"; ctx.fillText(words, x + 1, y + 1);
  ctx.fillStyle = colour; ctx.fillText(words, x, y);
}

function brackets([x1, y1, x2, y2], colour) {
  const l = Math.max(8, Math.min(22, (x2 - x1) / 4));
  ctx.strokeStyle = colour; ctx.lineWidth = 1.5; ctx.beginPath();
  for (const [x, y, dx, dy] of [[x1, y1, 1, 1], [x2, y1, -1, 1], [x1, y2, 1, -1], [x2, y2, -1, -1]]) {
    ctx.moveTo(x + dx * l, y); ctx.lineTo(x, y); ctx.lineTo(x, y + dy * l);
  }
  ctx.stroke();
}

function skeleton(points, colour) {
  if (!points) return;
  ctx.strokeStyle = colour; ctx.lineWidth = 1.6; ctx.globalAlpha *= 0.9; ctx.beginPath();
  for (const [a, b] of BONES) {
    if (points[a][2] > POINT_SCORE && points[b][2] > POINT_SCORE) {
      ctx.moveTo(points[a][0], points[a][1]); ctx.lineTo(points[b][0], points[b][1]);
    }
  }
  ctx.stroke();
  ctx.fillStyle = colour;
  for (const [x, y, s] of points) if (s > POINT_SCORE) { ctx.beginPath(); ctx.arc(x, y, 2.2, 0, 7); ctx.fill(); }
}

let taken = [];  // label boxes placed this frame, so labels never sit on each other
function free(x, y, w, h) {
  while (taken.some(([tx, ty, tw, th]) => x < tx + tw && tx < x + w && y < ty + th && ty < y + h)) y += 14;
  taken.push([x, y, w, h]);
  return y;
}

function callout(person, rows, colour, right) {
  const [x1, y1, x2] = person.box;
  const ax = (x1 + x2) / 2, ay = y1 + 6;
  const lx = ax + (right ? 70 : -70);
  const ly = free(right ? lx : lx - 260, Math.max(60, y1 - 46) - 14, 260, rows.length * 17 + 8) + 14;
  ctx.strokeStyle = colour; ctx.lineWidth = 1; ctx.beginPath();
  ctx.moveTo(ax, ay); ctx.lineTo(lx, ly); ctx.lineTo(lx + (right ? 16 : -16), ly); ctx.stroke();
  ctx.fillStyle = colour; ctx.beginPath(); ctx.arc(ax, ay, 2.5, 0, 7); ctx.fill();
  const tx = lx + (right ? 22 : -22), align = right ? "left" : "right";
  rows.forEach((row, i) => text(row, tx, ly + 4 + i * 17, i === 0 ? COLOUR.white : colour, i === 0 ? 13 : 11, i === 0 ? 600 : 600, i === 0 ? 2 : 1.4, align));
}

function tag(person, colour) {
  const [x1, y1] = person.box;
  ctx.fillStyle = "rgba(18,18,18,.7)"; ctx.fillRect(x1, y1 - 18, 30, 16);
  text(String(person.track), x1 + 4, y1 - 5, colour, 11, 700, 1);
}

function marker(person, colour) {
  const [x1, , x2, y2] = person.box, x = (x1 + x2) / 2;
  ctx.strokeStyle = colour; ctx.lineWidth = 1.2; ctx.beginPath();
  ctx.moveTo(x, y2 - 7); ctx.lineTo(x + 5, y2 - 2); ctx.lineTo(x, y2 + 3); ctx.lineTo(x - 5, y2 - 2); ctx.closePath(); ctx.stroke();
}

function crowdLayer(people) {
  ctx.save(); ctx.globalCompositeOperation = "lighter";
  for (const p of people) {
    const [x1, , x2, y2] = p.box, r = Math.max(30, (x2 - x1) * 1.6);
    const g = ctx.createRadialGradient((x1 + x2) / 2, y2, 0, (x1 + x2) / 2, y2, r);
    g.addColorStop(0, "rgba(255,110,40,.11)"); g.addColorStop(1, "rgba(255,110,40,0)");
    ctx.fillStyle = g; ctx.fillRect((x1 + x2) / 2 - r, y2 - r, 2 * r, 2 * r);
  }
  ctx.restore();
}

function zonesLayer() {
  ctx.setLineDash([7, 7]); ctx.lineWidth = 1;
  for (const zone of data.zones) {
    const colour = zone.confirmed ? COLOUR.cyan : COLOUR.dim;
    ctx.strokeStyle = colour; ctx.beginPath();
    zone.polygon.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
    ctx.closePath(); ctx.stroke();
    const xs = zone.polygon.map(p => p[0]), ys = zone.polygon.map(p => p[1]);
    const x = Math.min(...xs) + 6, y = free(x, Math.min(...ys) + 4, 170, 15) + 12;
    text(`${zone.kind.toUpperCase()} · ${zone.confirmed ? "REST ZONE" : "PROPOSED"}`, x, y, colour, 11);
  }
  ctx.setLineDash([]);
}

function floorLayer() {
  if (!data.floor) return;
  ctx.strokeStyle = "rgba(255,255,255,.16)"; ctx.lineWidth = 1; ctx.beginPath();
  for (const [a, b] of data.floor.lines) { ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); }
  ctx.stroke();
}

function words(p) {
  if (p.down) return "DOWN";
  if (!p.state) return "POSTURE UNAVAILABLE";
  return p.state.toUpperCase() + (p.rest ? ` · ${p.rest.toUpperCase()}` : "");
}

// --- steady drawing ------------------------------------------------------------------------
// Display only: what is drawn eases toward each new measurement, a body point stays drawn until it has
// been unseen for HIDE_S, a person missing for up to HOLD_S stays drawn, dimmed, at their last place, a
// crowd person's last body reading moves with their box between readings (they are read three times a
// second), and a posture word changes once it has held for WORD_S (DOWN at once). The data, the card's
// facts and the incidents are the measurements themselves.
const EASE_S = 0.12, HIDE_S = 0.3, HOLD_S = 0.5, WORD_S = 0.4, POINTS_KEEP_S = 0.5;
let shown = {}, lastT = null;

function ease(a, b, k) { return a + (b - a) * k; }

function steady(frame) {
  const t = frame.t;
  const jump = lastT === null || t < lastT || t - lastT > 1;
  const k = jump ? 1 : 1 - Math.exp(-(t - lastT) / EASE_S);
  if (jump) shown = {};
  lastT = t;
  const here = new Set();
  for (const p of frame.people) {
    here.add(p.track);
    let d = shown[p.track];
    if (!d) d = shown[p.track] = { box: p.box.slice(), points: null, seenAt: [], pointsT: -1, word: words(p), wordT: t,
                                   pending: null, right: (p.box[0] + p.box[2]) / 2 < canvas.width * 0.62 };
    const before = d.box.slice();
    d.box = d.box.map((v, i) => ease(v, p.box[i], k));
    d.p = p; d.lastT = t;
    if (p.points) {
      if (!d.points) d.points = p.points.map(q => q.slice());
      p.points.forEach((q, i) => {
        if (q[2] > POINT_SCORE) { d.points[i][0] = ease(d.points[i][0], q[0], d.seenAt[i] === undefined ? 1 : k);
                                  d.points[i][1] = ease(d.points[i][1], q[1], d.seenAt[i] === undefined ? 1 : k);
                                  d.seenAt[i] = t; }
      });
      d.pointsT = t;
    } else if (d.points && t - d.pointsT <= POINTS_KEEP_S) {
      const dx = (d.box[0] + d.box[2] - before[0] - before[2]) / 2, dy = (d.box[1] + d.box[3] - before[1] - before[3]) / 2;
      d.points.forEach(q => { q[0] += dx; q[1] += dy; });
    }
    const word = words(p);
    if (p.down || word === d.word) { d.word = word; d.pending = null; }
    else if (!d.pending || d.pending.word !== word) d.pending = { word, t };
    else if (t - d.pending.t >= WORD_S) { d.word = word; d.pending = null; }
  }
  for (const [track, d] of Object.entries(shown)) {
    d.held = !here.has(Number(track));
    if (d.held && t - d.lastT > HOLD_S) delete shown[track];
  }
  return Object.values(shown).sort((a, b) => a.p.track - b.p.track);
}

function drawnPoints(d, t) {
  if (!d.points || t - d.pointsT > POINTS_KEEP_S) return null;
  return d.points.map((q, i) => [q[0], q[1], d.seenAt[i] !== undefined && t - d.seenAt[i] <= HIDE_S ? 1 : 0]);
}

function draw() {
  requestAnimationFrame(draw);
  if (!data) return;
  const frame = frameAt();
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  taken = [];
  if (!frame) return;
  if (layers.floor) floorLayer();
  if (layers.zones) zonesLayer();
  const people = steady(frame), crowd = frame.people.length > NUMBERED;
  if (crowd && layers.crowd) crowdLayer(people.map(d => ({ box: d.box })));
  for (const d of people) {
    const p = d.p, chosen = selected === p.track;
    const colour = p.down ? COLOUR.orange : chosen ? COLOUR.cyan : p.state ? COLOUR.white : COLOUR.dim;
    ctx.globalAlpha = d.held ? 0.35 : 1;
    const at = { track: p.track, box: d.box };
    if (!crowd || chosen) skeleton(drawnPoints(d, frame.t), colour);
    ctx.globalAlpha = d.held ? 0.35 : 1;
    if (crowd && !chosen) { marker(at, colour); continue; }
    brackets(d.box, colour);
    if (!layers.labels || d.held) continue;
    if (frame.people.length <= FULL || chosen) {
      const rows = [`#${p.track}  UNKNOWN`, d.word];
      if (p.rise !== null) rows.push(`HEAD AT ${Math.round(p.rise * 100)}% OF STANDING`);
      callout(at, rows, colour, d.right);
    } else tag(at, colour);
  }
  ctx.globalAlpha = 1;
  overlays(frame);
}

// --- panels ----------------------------------------------------------------------------------
function overlays(frame) {
  const t = frame.t;
  $("clock").textContent = `T+${t.toFixed(1).padStart(5)} S`;
  $("status").textContent = `${frame.people.length} TRACKED · ${data.floor ? data.floor.note : "NO FLOOR · DOWN UNAVAILABLE"}`;
  $("scrub-fill").style.width = `${100 * video.currentTime / (video.duration || 1)}%`;
  $("play").textContent = video.paused ? "▶" : "❚❚";
  $("feed").innerHTML = frame.feed.slice(-4).map(line => `<div>${line}</div>`).join("");
  cards(frame);
  if (selected !== null) profile(frame);
  if (zoomed) {
    const p = frame.people.find(q => q.track === zoomed.track);
    if (p) { zoomed.box = p.box; place(); }
  }
  for (const card of frame.incidents) {
    if (!seenIncidents.has(card.number)) {
      seenIncidents.add(card.number);
      if (layers.autozoom && !video.paused) emergency(card, frame);
    }
  }
  if (!$("incident-detail").hidden) detail(frame);
}

let lastCards = "";
function cards(frame) {
  const live = frame.incidents;
  const count = $("open-count");
  count.textContent = `${live.length} OPEN`; count.className = live.length ? "live" : "";
  const html = live.length ? live.slice(0, 4).map(card => `
    <div class="card" data-number="${card.number}">
      <div class="head">${String(card.number).padStart(2, "0")}  ${card.what}</div>
      <div class="rows">${card.rows.map(r => `<div class="row${/^(ALERTED|NOT ACCEPTED)/.test(r) ? " warn" : ""}">${r}</div>`).join("")}</div>
    </div>`).join("") : `<div class="empty">NO OPEN INCIDENTS</div>`;
  if (html !== lastCards) {
    $("cards").innerHTML = html; lastCards = html;
    $("cards").querySelectorAll(".card").forEach(el => el.onclick = () => {
      const card = frameAt().incidents.find(c => c.number === Number(el.dataset.number));
      if (card) emergency(card, frameAt());
    });
  }
}

function emergency(card, frame) {
  const person = frame.people.find(p => card.tracks.includes(p.track));
  $("incident-detail").hidden = false;
  $("incident-detail").dataset.number = card.number;
  if (person) { selected = person.track; zoomTo(person); $("profile").hidden = false; }
}

function detail(frame) {
  const number = Number($("incident-detail").dataset.number);
  const card = frame.incidents.find(c => c.number === number);
  const tag = `INCIDENT ${String(number).padStart(2, "0")}`;
  $("detail-title").textContent = card ? `${String(number).padStart(2, "0")}  ${card.what} · TIMELINE AND LADDER` : `${tag} · CLOSED`;
  const lines = frame.feed.filter(line => line.includes(tag));
  const ladder = card ? card.rows.slice(1) : [];
  $("detail-timeline").innerHTML = lines.map(l => `<li>${l}</li>`).join("") + ladder.map(r => `<li class="now">${r}</li>`).join("");
}

function profile(frame) {
  const p = frame.people.find(q => q.track === selected);
  const panel = $("profile");
  panel.classList.toggle("down", Boolean(p && p.down));
  $("profile-title").textContent = `PERSON #${selected}`;
  const seenPoints = p && p.points ? p.points.filter(q => q[2] > POINT_SCORE).length : null;
  const facts = [
    ["NAME", "UNKNOWN · NOT ENROLLED"],
    ["STATE", p ? words(p) : "OUT OF VIEW", p && p.down],
    ["HEAD HEIGHT", p && p.rise !== null ? `${Math.round(p.rise * 100)}% OF STANDING` : "UNAVAILABLE"],
    ["REST ZONE", p && p.rest ? p.rest.toUpperCase() : "NONE"],
    ["IN VIEW FOR", `${(frame.t - firstSeen[selected]).toFixed(0)} S`],
    ["BODY POINTS SEEN", seenPoints === null ? "UNAVAILABLE" : `${seenPoints} OF 17`],
  ];
  const incident = frame.incidents.find(c => c.tracks.includes(selected));
  if (incident) facts.push(["INCIDENT", `${String(incident.number).padStart(2, "0")} · ${incident.rows[1]}`, true]);
  $("facts").innerHTML = facts.map(([k, v, alert]) => `<dt>${k}</dt><dd${alert ? ' class="alert"' : ""}>${v}</dd>`).join("");
  face(p);
  spark(frame);
}

function face(p) {
  const f = $("face"), g = f.getContext("2d");
  g.fillStyle = "#0b0b0b"; g.fillRect(0, 0, f.width, f.height);
  g.font = `600 9px ${FONT}`; g.letterSpacing = "1.4px"; g.fillStyle = COLOUR.dim; g.textAlign = "center";
  if (!p) { g.fillText("OUT OF VIEW", f.width / 2, f.height / 2); return; }
  if (layers.skeleton) { g.fillText("NO PICTURE", f.width / 2, f.height / 2); return; }
  const head = p.points ? p.points.slice(0, 5).filter(q => q[2] > POINT_SCORE) : [];
  const [x1, y1, x2, y2] = p.box;
  let cx, cy, side;
  if (head.length >= 2) {
    const xs = head.map(q => q[0]), ys = head.map(q => q[1]);
    side = Math.max(36, (Math.max(...xs) - Math.min(...xs)) * 2.6, (x2 - x1) * 0.45);
    cx = (Math.max(...xs) + Math.min(...xs)) / 2; cy = (Math.max(...ys) + Math.min(...ys)) / 2;
  } else {
    side = Math.max(36, (x2 - x1) * 0.6); cx = (x1 + x2) / 2; cy = y1 + side / 2;
  }
  const w = side, h = side * f.height / f.width;
  g.drawImage(video, cx - w / 2, cy - h / 2, w, h, 0, 0, f.width, f.height);
  g.strokeStyle = p.down ? COLOUR.orange : COLOUR.cyan; g.lineWidth = 1; g.strokeRect(0.5, 0.5, f.width - 1, f.height - 1);
}

function spark(frame) {
  const s = $("spark"), g = s.getContext("2d");
  g.clearRect(0, 0, s.width, s.height);
  const points = [];
  for (const f of data.frames) {
    if (f.t > frame.t) break;
    if (f.t < frame.t - 20) continue;
    const p = f.people.find(q => q.track === selected);
    if (p && p.rise !== null) points.push([f.t, p.rise]);
  }
  g.strokeStyle = "rgba(255,255,255,.12)"; g.beginPath();
  for (const level of [0.25, 0.5, 0.75, 1]) { const y = s.height - level * s.height * 0.9; g.moveTo(0, y); g.lineTo(s.width, y); }
  g.stroke();
  if (points.length < 2) {
    g.font = `600 9px ${FONT}`; g.fillStyle = COLOUR.dim; g.fillText("UNAVAILABLE", 4, s.height / 2); return;
  }
  g.strokeStyle = COLOUR.cyan; g.lineWidth = 1.5; g.beginPath();
  points.forEach(([t, r], i) => {
    const x = s.width * (1 - (frame.t - t) / 20), y = s.height - Math.min(1.2, Math.max(0, r)) * s.height * 0.75;
    i ? g.lineTo(x, y) : g.moveTo(x, y);
  });
  g.stroke();
}

function closeProfile() { selected = null; $("profile").hidden = true; }

// --- input ------------------------------------------------------------------------------------
canvas.addEventListener("click", event => {
  const frame = frameAt(); if (!frame) return;
  const rect = canvas.getBoundingClientRect();
  const x = (event.clientX - rect.left) * canvas.width / rect.width, y = (event.clientY - rect.top) * canvas.height / rect.height;
  const hits = frame.people.filter(p => x >= p.box[0] - 6 && x <= p.box[2] + 6 && y >= p.box[1] - 6 && y <= p.box[3] + 6)
    .sort((a, b) => (a.box[2] - a.box[0]) * (a.box[3] - a.box[1]) - (b.box[2] - b.box[0]) * (b.box[3] - b.box[1]));
  if (hits.length) { selected = hits[0].track; $("profile").hidden = false; } else closeProfile();
});
$("profile-close").onclick = closeProfile;
$("play").onclick = () => video.paused ? video.play() : video.pause();
$("scrub").addEventListener("click", event => {
  const rect = event.currentTarget.getBoundingClientRect();
  video.currentTime = (event.clientX - rect.left) / rect.width * (video.duration || 0);
});
window.addEventListener("resize", layout);
window.addEventListener("keydown", event => {
  const key = event.key.toLowerCase();
  if (key === " ") { event.preventDefault(); video.paused ? video.play() : video.pause(); }
  else if (key === "arrowright") video.currentTime += 5;
  else if (key === "arrowleft") video.currentTime = Math.max(0, video.currentTime - 5);
  else if (key === "escape") { if (zoomed) unzoom(); else closeProfile(); }
  else if (key === "k") { layers.skeleton = !layers.skeleton; view.classList.toggle("skeleton", layers.skeleton); $("mode").textContent = layers.skeleton ? "SKELETON ONLY" : "REPLAY"; }
  else if (key === "f") layers.floor = !layers.floor;
  else if (key === "z") layers.zones = !layers.zones;
  else if (key === "l") layers.labels = !layers.labels;
  else if (key === "c") layers.crowd = !layers.crowd;
  else if (key === "a") layers.autozoom = !layers.autozoom;
});

start();
requestAnimationFrame(draw);
