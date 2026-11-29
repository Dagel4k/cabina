// Cabina — consola de control
const $ = (s) => document.querySelector(s);
const api = (p, opt) => fetch(p, opt).then((r) => r.json());
const post = (p, body) =>
  api(p, { method: "POST", headers: { "Content-Type": "application/json" },
           body: body ? JSON.stringify(body) : undefined });

const ISO = [50, 100, 200, 400, 800, 1600, 3200, 6400];
const FPS = [24, 25, 30, 48, 50, 60];
const SHUTTER = ["1/24","1/30","1/50","1/60","1/100","1/120","1/250","1/500",
                 "1/1000","1/2000","1/4000","1/8000"];
const RES_LABEL = { "4k":"4K horizontal", "1080":"1080 horizontal", "3k_vert":"3K vertical", "1080_vert":"1080 vertical" };

// --- sincronizar los controles al estado real (una vez al conectar el espejo) ---
let liveSynced = false;
function resValue(label) {
  if (!label) return null;
  if (/4k/i.test(label)) return "4k";
  if (/3k/i.test(label)) return "3k_vert";
  if (/1080/.test(label)) return /vert/i.test(label) ? "1080_vert" : "1080";
  return null;
}
function syncControlsToLive(st) {
  const rv = resValue(st.resolution); if (rv) $("#res").value = rv;
  if (st.fps != null) $("#fps").value = st.fps;
  if (st.exposure_mode === "auto" || st.exposure_mode === "manual") { $("#expmode").value = st.exposure_mode; gateExposure(); }
  if (ISO.includes(Number(st.iso))) $("#iso").value = Number(st.iso);
  if (SHUTTER.includes(st.shutter)) $("#shutter").value = st.shutter;
  if (typeof st.ev === "number") $("#ev").value = st.ev;
  if (typeof st.white_balance === "number") $("#wb").value = st.white_balance;
}

const fill = (el, items) =>
  (el.innerHTML = items.map((v) => `<option value="${v}">${v}</option>`).join(""));

let toastTimer;
function toast(msg, kind = "ok") {
  const t = $("#toast");
  t.textContent = msg; t.className = "toast show " + kind;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.className = "toast " + kind), 2200);
}
// un comando devuelve accepted:false si la cámara lo rechazó (0xee)
function flag(r, okMsg, failMsg) {
  if (r && r.ok === false) toast("Cámara no alcanzable", "err");
  else if (r && r.accepted === false) toast(failMsg, "warn");
  else toast(okMsg, "ok");
}

// ---------- estado ----------
function render(st) {
  $("#overlay").classList.toggle("hidden", !!st.connected);
  if (!st.connected) $("#overlay-reason").textContent = "Motivo: " + (st.reason || "desconocido");
  const alive = !!(st.link && st.link.alive);
  $("#link-dot").classList.toggle("alive", alive);
  $("#link-text").textContent = st.connected ? (alive ? "en vivo" : "conectada") : "sin cámara";
  $("#mode-label").textContent = st.mode || "—";
  const rs = (st.recording || {}).state;
  const b = $("#rec-badge");
  b.classList.toggle("on", rs === "on");
  // solo avisamos cuando SÍ está grabando (es inferido); en reposo, nada de alarmas
  $("#rec-note").textContent = rs === "on" ? "inferido · verifica en cámara" : "";
  document.querySelectorAll("#modes button").forEach((x) =>
    x.classList.toggle("active", x.dataset.mode === st.mode));
  // sincroniza los controles al estado REAL una vez, al conectar el espejo
  if (!(st.ble && st.ble.connected)) liveSynced = false;
  else if (!liveSynced && st.exposure_mode) { syncControlsToLive(st); liveSynced = true; }
  renderLive(st);
}

// ---------- monitor EN VIVO (espejo real por BLE) ----------
function shortRes(v) {
  if (v == null) return null;
  const s = String(v);
  if (/4k/i.test(s)) return "4K";
  if (/1080/.test(s)) return /vert/i.test(s) ? "1080↕" : "1080p";
  if (/3k/i.test(s)) return "3K↕";
  return s.replace(/\s*\(.*\)\s*/, "");
}
const setLive = (sel, val) => { const e = $(sel); if (e) e.textContent = (val == null || val === "") ? "—" : val; };
function renderLive(st) {
  const o = st.origin || {}, ble = st.ble || {};
  setLive("#lv-res", shortRes(st.resolution));
  setLive("#lv-fps", st.fps);
  setLive("#lv-iso", st.iso);
  setLive("#lv-shutter", st.shutter);
  setLive("#lv-ev", st.ev == null ? null : (st.ev > 0 ? "+" + st.ev : st.ev));
  setLive("#lv-wb", st.white_balance == null ? null : (st.white_balance === "auto" ? "auto" : st.white_balance + "K"));
  setLive("#lv-exp", st.exposure_mode);
  for (const k of ["resolution", "fps", "iso", "shutter", "ev", "white_balance", "exposure_mode"]) {
    const e = $("#s-" + k);
    if (e) e.className = o[k] === "ble" ? "src ble" : o[k] === "pc" ? "src pc" : "src";
  }
  const mt = $("#mirror-tag");
  if (mt) { mt.textContent = ble.connected ? "espejo ● en vivo" : "espejo ○ sin BLE"; mt.classList.toggle("on", !!ble.connected); }
  const et = $("#exp-tag");
  if (et) et.textContent = (o.iso === "ble" || o.exposure_mode === "ble") ? "en vivo" : "ajustar desde PC";
}
const refresh = async () => render(await api("/api/status"));

// el estado se recibe en vivo por WebSocket (0.5 s); el poll es sólo respaldo
function openStateWs() {
  const w = new WebSocket(`ws://${location.host}/ws/state`);
  w.onmessage = (e) => { try { render(JSON.parse(e.data)); } catch (_) {} };
  w.onclose = () => setTimeout(openStateWs, 1000);
}

// ---------- exposición: gating por modo ----------
function gateExposure() {
  const manual = $("#expmode").value === "manual";
  $("#iso").closest(".field").classList.toggle("disabled", !manual);
  $("#shutter").closest(".field").classList.toggle("disabled", !manual);
  $("#ev").closest(".field").classList.toggle("disabled", manual); // EV sólo fuera de Manual
  // también deshabilitados de verdad: el teclado no entra y los lectores de pantalla lo anuncian
  $("#iso").disabled = !manual; $("#shutter").disabled = !manual; $("#ev").disabled = manual;
}

function wire() {
  fill($("#iso"), ISO); $("#iso").value = 400;
  fill($("#shutter"), SHUTTER); $("#shutter").value = "1/60";
  fill($("#fps"), FPS); $("#fps").value = 60;
  $("#expmode").onchange = gateExposure; gateExposure();

  document.querySelectorAll("#modes button").forEach((b) =>
    (b.onclick = async () => { flag(await post("/api/mode", { profile: b.dataset.mode }),
      "Modo: " + b.dataset.mode, "Modo rechazado"); refresh(); }));

  $("#apply-video").onclick = async () => {
    const r = await post("/api/video", { resolution: $("#res").value, fps: +$("#fps").value });
    flag(r, "Video: " + RES_LABEL[$("#res").value] + " " + $("#fps").value + "fps",
         "Rechazado — revisa la orientación (horizontal/vertical)"); refresh();
  };

  $("#apply-exp").onclick = async () => {
    const manual = $("#expmode").value === "manual";
    const body = { exposure_mode: $("#expmode").value, wb: +$("#wb").value };
    if (manual) { body.iso = +$("#iso").value; body.shutter = $("#shutter").value; }
    else { body.ev = parseFloat($("#ev").value); }
    const r = await post("/api/exposure", body);
    const bad = r.results && Object.values(r.results).some((x) => x && x.accepted === false);
    toast(bad ? "Algún ajuste fue rechazado" : "Exposición aplicada", bad ? "warn" : "ok");
    refresh();
  };
  $("#wb-auto").onclick = async () => { await post("/api/exposure", { wb: "auto" }); toast("WB: Auto"); refresh(); };

  $("#rec").onclick = async () => { render(await post("/api/record", { action: "start" })); toast("REC", "err"); };
  $("#stop").onclick = async () => { render(await post("/api/record", { action: "stop" })); toast("STOP"); };
  $("#photo").onclick = async () => { flag(await post("/api/photo"), "Foto tomada", "Foto rechazada (¿modo foto?)"); refresh(); };
  $("#retry").onclick = async () => { render(await post("/api/connect")); };

  wireGimbal(); wirePresets(); wireShots(); wireHotkeys(); openStateWs();
}

// ---------- shot-list (planos de un rodaje) ----------
async function wireShots() {
  $("#shot-add").onclick = async () => {
    const name = $("#shot-name").value.trim();
    if (!name) return toast("Ponle nombre al plano", "warn");
    await post("/api/shots", { name, note: $("#shot-note").value.trim(), profile: currentProfile() });
    $("#shot-name").value = ""; $("#shot-note").value = "";
    toast("Plano añadido"); loadShots();
  };
  loadShots();
}
async function loadShots() {
  const { shots } = await api("/api/shots");
  const ul = $("#shot-list"); ul.innerHTML = "";
  shots.forEach((s, i) => {
    const li = document.createElement("li");
    li.className = "shot" + (s.done ? " done" : "");
    const chk = document.createElement("input"); chk.type = "checkbox"; chk.checked = s.done;
    chk.title = "marcar grabado"; chk.setAttribute("aria-label", `Marcar «${s.name}» como grabada`);
    chk.onchange = async () => { await post(`/api/shots/${s.id}/done`, { done: chk.checked }); loadShots(); };
    const info = document.createElement("div"); info.className = "shot-info";
    const nm = document.createElement("span"); nm.className = "shot-name"; nm.textContent = `${i + 1}. ${s.name}`;
    info.append(nm);
    if (s.note) { const nt = document.createElement("span"); nt.className = "shot-note-txt"; nt.textContent = s.note; info.append(nt); }
    const ap = document.createElement("button"); ap.textContent = "Aplicar"; ap.className = "primary";
    ap.onclick = async () => { await post(`/api/shots/${s.id}/apply`); toast("Plano aplicado"); refresh(); };
    const del = document.createElement("button"); del.textContent = "✕"; del.className = "mini";
    del.onclick = async () => { await fetch(`/api/shots/${s.id}`, { method: "DELETE" }); loadShots(); };
    li.append(chk, info, ap, del); ul.append(li);
  });
}

// ---------- atajos de teclado ----------
function wireHotkeys() {
  const blocked = () => /^(INPUT|SELECT|TEXTAREA|BUTTON)$/.test(document.activeElement.tagName);
  const modes = { "1": "video", "2": "photo", "3": "slowmo", "4": "timelapse" };
  window.addEventListener("keydown", async (e) => {
    if (blocked() || e.repeat || e.ctrlKey || e.metaKey || e.altKey) return;
    const k = e.key.toLowerCase();
    if (k === "r") { e.preventDefault(); render(await post("/api/record", { action: "start" })); toast("REC", "err"); }
    else if (k === " " || k === "s") { e.preventDefault(); render(await post("/api/record", { action: "stop" })); toast("STOP"); }
    else if (k === "p") { e.preventDefault(); flag(await post("/api/photo"), "Foto tomada", "Foto rechazada (¿modo foto?)"); refresh(); }
    else if (modes[k]) { e.preventDefault(); flag(await post("/api/mode", { profile: modes[k] }), "Modo: " + modes[k], "Modo rechazado"); refresh(); }
  });
}

// ---------- gimbal ----------
let ws, held = null, timer = null;
function openWs() {
  ws = new WebSocket(`ws://${location.host}/ws/gimbal`);
  ws.onclose = () => setTimeout(openWs, 800);
}
const sendG = (axis, dir) => {
  const m = { yaw: 0, roll: 0, pitch: 0 }; m[axis] = +$("#g-speed").value * dir;
  if (ws && ws.readyState === 1) ws.send(JSON.stringify(m));
};
function startG(axis, dir, el) {
  if (held) return; held = [axis, dir]; el && el.classList.add("pressed");
  sendG(axis, dir); timer = setInterval(() => sendG(axis, dir), 80);
}
function stopG() {
  if (!held) return; held = null; clearInterval(timer);
  document.querySelectorAll(".g.pressed").forEach((e) => e.classList.remove("pressed"));
  if (ws && ws.readyState === 1) ws.send(JSON.stringify({ yaw: 0, roll: 0, pitch: 0 }));
}
function wireGimbal() {
  openWs();
  document.querySelectorAll(".g[data-axis]").forEach((b) => {
    const a = b.dataset.axis, d = +b.dataset.dir;
    b.addEventListener("pointerdown", (e) => { e.preventDefault(); startG(a, d, b); });
  });
  // ● = regresar al centro y dejar parejo
  $("#g-center").addEventListener("click", async () => {
    flag(await post("/api/gimbal/center"), "Gimbal parejo", "No se pudo nivelar");
  });
  window.addEventListener("pointerup", stopG);
  window.addEventListener("pointercancel", stopG);
  const km = { ArrowUp:["pitch",1], ArrowDown:["pitch",-1], ArrowLeft:["yaw",-1], ArrowRight:["yaw",1] };
  const typing = () => /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName);
  window.addEventListener("keydown", (e) => {
    if (km[e.key] && !held && !typing()) { e.preventDefault(); startG(...km[e.key]); }
  });
  window.addEventListener("keyup", (e) => { if (km[e.key]) stopG(); });
}

// ---------- presets (perfil definido desde el formulario) ----------
function currentProfile() {
  const p = { mode: $("#mode-label").textContent, exposure_mode: $("#expmode").value,
              resolution: $("#res").value, fps: +$("#fps").value, wb: +$("#wb").value };
  if ($("#expmode").value === "manual") { p.iso = +$("#iso").value; p.shutter = $("#shutter").value; }
  return p;
}
async function wirePresets() {
  $("#preset-save").onclick = async () => {
    const name = $("#preset-name").value.trim(); if (!name) return toast("Ponle nombre", "warn");
    await post("/api/presets", { name, profile: currentProfile() });
    $("#preset-name").value = ""; toast("Preset guardado"); loadPresets();
  };
  loadPresets();
}
async function loadPresets() {
  const { presets } = await api("/api/presets");
  const ul = $("#preset-list"); ul.innerHTML = "";
  for (const name of presets) {
    const li = document.createElement("li");
    li.innerHTML = `<span class="pname">${name}</span>`;
    const ap = document.createElement("button"); ap.textContent = "Aplicar"; ap.className = "primary";
    ap.onclick = async () => { await post(`/api/presets/${encodeURIComponent(name)}/apply`); toast("Preset aplicado"); refresh(); };
    const del = document.createElement("button"); del.textContent = "✕"; del.className = "mini";
    del.onclick = async () => { await fetch(`/api/presets/${encodeURIComponent(name)}`, { method: "DELETE" }); loadPresets(); };
    li.append(ap, del); ul.append(li);
  }
}

wire();
refresh();
setInterval(refresh, 3000); // respaldo; el WS /ws/state empuja en vivo
