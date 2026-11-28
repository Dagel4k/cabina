// Osmo Studio — consola de control (vanilla JS)
const $ = (s) => document.querySelector(s);
const api = (p, opt) => fetch(p, opt).then((r) => r.json());
const post = (p, body) =>
  api(p, { method: "POST", headers: { "Content-Type": "application/json" },
           body: body ? JSON.stringify(body) : undefined });

const ISO = [50, 100, 200, 400, 800, 1600, 3200, 6400];
const SHUTTER = ["1/24","1/30","1/50","1/60","1/100","1/120","1/250","1/500",
                 "1/1000","1/2000","1/4000","1/8000"];

function fillSelect(el, items) {
  el.innerHTML = items.map((v) => `<option value="${v}">${v}</option>`).join("");
}

// ---------- estado ----------
function render(st) {
  $("#overlay").classList.toggle("hidden", !!st.connected);
  if (!st.connected) $("#overlay-reason").textContent = "Motivo: " + (st.reason || "desconocido");
  $("#link-dot").classList.toggle("alive", !!(st.link && st.link.alive));
  $("#mode-label").textContent = st.mode || "—";
  const rec = st.recording && st.recording.state === "on";
  $("#rec-badge").classList.toggle("on", rec);
  $("#rec-badge").classList.toggle("off", !rec);
  if (st.iso) $("#iso").value = st.iso;
  if (st.shutter) $("#shutter").value = st.shutter;
  if (st.wb && st.wb !== "auto") $("#wb").value = st.wb;
  document.querySelectorAll("#modes button").forEach((b) =>
    b.classList.toggle("active", b.dataset.mode === st.mode));
}
async function refresh() { render(await api("/api/status")); }

// ---------- controles ----------
function wire() {
  fillSelect($("#iso"), ISO); $("#iso").value = 400;
  fillSelect($("#shutter"), SHUTTER); $("#shutter").value = "1/60";

  document.querySelectorAll("#modes button").forEach((b) =>
    b.onclick = async () => { await post("/api/mode", { profile: b.dataset.mode }); refresh(); });

  $("#apply-video").onclick = async () => {
    await post("/api/video", { resolution: $("#res").value, fps: +$("#fps").value }); refresh();
  };
  $("#apply-exp").onclick = async () => {
    const body = { exposure_mode: $("#expmode").value, iso: +$("#iso").value,
                   shutter: $("#shutter").value, wb: +$("#wb").value, ev: parseFloat($("#ev").value) };
    await post("/api/exposure", body); refresh();
  };
  $("#wb-auto").onclick = async () => { await post("/api/exposure", { wb: "auto" }); refresh(); };

  $("#rec").onclick = async () => { render(await post("/api/record", { action: "start" })); };
  $("#stop").onclick = async () => { render(await post("/api/record", { action: "stop" })); };
  $("#photo").onclick = async () => { await post("/api/photo"); refresh(); };
  $("#retry").onclick = async () => { render(await post("/api/connect")); };

  wireGimbal();
  wirePresets();
}

// ---------- gimbal (WS, press-hold + teclas) ----------
let ws, held = null, timer = null;
function openWs() {
  ws = new WebSocket(`ws://${location.host}/ws/gimbal`);
  ws.onclose = () => setTimeout(openWs, 800);
}
function sendG(axis, dir) {
  const sp = +$("#g-speed").value * dir;
  const msg = { yaw: 0, roll: 0, pitch: 0 }; msg[axis] = sp;
  if (ws && ws.readyState === 1) ws.send(JSON.stringify(msg));
}
function startG(axis, dir) {
  if (held) return; held = [axis, dir];
  sendG(axis, dir); timer = setInterval(() => sendG(axis, dir), 150);
}
function stopG() {
  if (!held) return; held = null; clearInterval(timer);
  if (ws && ws.readyState === 1) ws.send(JSON.stringify({ yaw: 0, roll: 0, pitch: 0 }));
}
function wireGimbal() {
  openWs();
  document.querySelectorAll(".g[data-axis]").forEach((b) => {
    const a = b.dataset.axis, d = +b.dataset.dir;
    b.addEventListener("mousedown", () => startG(a, d));
    b.addEventListener("touchstart", (e) => { e.preventDefault(); startG(a, d); });
  });
  window.addEventListener("mouseup", stopG);
  window.addEventListener("touchend", stopG);
  const keymap = { ArrowUp: ["pitch", 1], ArrowDown: ["pitch", -1],
                   ArrowLeft: ["yaw", -1], ArrowRight: ["yaw", 1] };
  window.addEventListener("keydown", (e) => {
    if (keymap[e.key] && !held) { e.preventDefault(); startG(...keymap[e.key]); }
  });
  window.addEventListener("keyup", (e) => { if (keymap[e.key]) stopG(); });
}

// ---------- presets ----------
async function wirePresets() {
  $("#preset-save").onclick = async () => {
    const name = $("#preset-name").value.trim(); if (!name) return;
    const st = await api("/api/status");
    const profile = {};
    for (const k of ["mode","resolution","fps","exposure_mode","iso","shutter","wb"])
      if (st[k] !== undefined) profile[k] = st[k];
    await post("/api/presets", { name, profile }); $("#preset-name").value = ""; loadPresets();
  };
  loadPresets();
}
async function loadPresets() {
  const { presets } = await api("/api/presets");
  $("#preset-list").innerHTML = "";
  for (const name of presets) {
    const li = document.createElement("li");
    li.innerHTML = `<span class="pname">${name}</span>`;
    const apply = document.createElement("button"); apply.textContent = "Aplicar";
    apply.onclick = async () => { await post(`/api/presets/${encodeURIComponent(name)}/apply`); refresh(); };
    const del = document.createElement("button"); del.textContent = "✕"; del.className = "mini";
    del.onclick = async () => { await fetch(`/api/presets/${encodeURIComponent(name)}`, { method: "DELETE" }); loadPresets(); };
    li.append(apply, del); $("#preset-list").append(li);
  }
}

// ---------- arranque ----------
wire();
refresh();
setInterval(refresh, 1500);
