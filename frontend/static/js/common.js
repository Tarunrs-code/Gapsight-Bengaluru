const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function api(url, opts = {}) {
  const o = { credentials: "same-origin", ...opts };
  if (o.body && !(o.body instanceof FormData)) { o.headers = { "Content-Type": "application/json", ...(o.headers || {}) }; o.body = JSON.stringify(o.body); }
  const r = await fetch(url, o);
  let d = {}; try { d = await r.json(); } catch (_) {}
  if (r.status === 401 && !url.includes("/auth/login")) { location.href = "/"; throw new Error("Please sign in"); }
  if (!r.ok) throw new Error(d.error || "Something went wrong");
  return d;
}
function toast(msg) { const t = document.createElement("div"); t.className = "toast"; t.setAttribute("role", "status"); t.textContent = msg; document.body.append(t); setTimeout(() => t.remove(), 3200); }
function say(el, msg, kind = "") { el.textContent = msg; el.className = "form-msg " + kind; }
const fmtDate = s => s ? new Date(s).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";
const badge = (v, label) => `<span class="badge b-${esc(String(v).replace(/\s+/g, "-"))}">${esc(label || v)}</span>`;
const handlerBadge = c => c.escalated ? `<span class="badge b-city">City admin</span>` : `<span class="badge b-ward">Ward officer</span>`;
const dueBadge = c => !c.due_at || ["Resolved", "Rejected"].includes(c.status) ? "" : c.overdue ? ` <span class="badge b-HIGH">Overdue</span>` : `<br><span class="muted small">Due ${fmtDate(c.due_at)}</span>`;
const ZONE_LABEL = { GREEN: "Green", ORANGE: "Orange", RED: "Red" };
const ZONE_COLOUR = { GREEN: "#2f9e5b", ORANGE: "#f0891f", RED: "#d4322b" };

function tabs(root = document) {
  const btns = $$("[role=tab]", root);
  const show = id => btns.forEach(b => { const on = b.dataset.tab === id; b.setAttribute("aria-selected", on); $("#tab-" + b.dataset.tab).hidden = !on; if (on) b.dispatchEvent(new CustomEvent("shown", { bubbles: true })); });
  btns.forEach(b => b.addEventListener("click", () => { show(b.dataset.tab); history.replaceState(null, "", "#" + b.dataset.tab); }));
  const start = location.hash.slice(1);
  show(btns.some(b => b.dataset.tab === start) ? start : btns[0].dataset.tab);
  return show;
}

async function boot(expectedRole) {
  const me = await api("/api/auth/me");
  if (!me.authenticated || me.role !== expectedRole) { location.href = "/"; throw new Error("redirect"); }
  $("#who").innerHTML = `<b>${esc(me.name)}</b>`;
  $("#rolePill").textContent = me.role_label;
  $("#logout").addEventListener("click", async () => { await api("/api/auth/logout", { method: "POST" }); location.href = "/"; });
  const bell = $("#bellBtn"), menu = $("#bellMenu");
  async function loadNotes() {
    const rows = await api("/api/notifications");
    const unread = rows.filter(r => !r.is_read).length;
    $("#bellDot").hidden = !unread; $("#bellDot").textContent = unread;
    menu.innerHTML = rows.length ? rows.map(r => `<div class="item ${r.is_read ? "" : "unread"}"><b>${esc(r.title)}</b><br>${esc(r.message)}<br><span class="muted small">${fmtDate(r.created_at)}</span></div>`).join("") : `<div class="empty">No notifications</div>`;
  }
  bell.addEventListener("click", async () => { menu.hidden = !menu.hidden; if (!menu.hidden) { await api("/api/notifications/read", { method: "POST" }); setTimeout(loadNotes, 1200); } });
  document.addEventListener("click", e => { if (!e.target.closest(".bell")) menu.hidden = true; });
  if (me.role !== "CITIZEN") insights(me).catch(() => {});
  loadNotes().catch(() => {}); setInterval(() => loadNotes().catch(() => {}), 60000);
  return me;
}

/* ---------- AI ward summary + hotspot trends (officers) ---------- */
async function insights(me) {
  const [wards, hot] = await Promise.all([api("/api/wards"), api("/api/trends")]);
  const mine = wards.filter(w => me.role === "HIGHER_ADMIN" || (me.wards || []).includes(w.ward_id));
  const box = document.createElement("div"); box.className = "card"; box.style.marginTop = "18px";
  box.innerHTML = `<h2>Ward summary (AI)</h2><select id="sWard">${mine.map(w => `<option value="${esc(w.ward_id)}">${esc(w.ward_name)}</option>`).join("")}</select> <button class="btn sm" id="sGo">Summarise</button><p id="sOut" style="white-space:pre-wrap"></p>
    <h2>Rising hotspots (last 7 days)</h2>${hot.length ? hot.map(h => `<div class="stat-row"><span>${esc(h.ward_name)}: ${esc(h.category)}</span><b>${h.before} → ${h.recent}</b></div>`).join("") : `<p class="muted">Nothing rising.</p>`}`;
  $("main").append(box);
  $("#sGo").onclick = async () => { const out = $("#sOut"); out.textContent = "Working..."; try { out.textContent = (await api(`/api/wards/${$("#sWard").value}/summary`, { method: "POST" })).text; } catch (e) { out.textContent = e.message; } };
}

/* ---------- Bengaluru ward zone map ---------- */
class ZoneMap {
  constructor(el, { onSelect, onPick, scopeOnly = false, legend = true } = {}) {
    this.onSelect = onSelect; this.onPick = onPick; this.scopeOnly = scopeOnly; this.layers = {}; this.sel = null; this.zones = null;
    this.map = L.map(el, { zoomControl: true, minZoom: 9, maxZoom: 17, zoomSnap: 0.25 }).setView([12.9716, 77.5946], 11);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "&copy; OpenStreetMap contributors", maxZoom: 19, opacity: .55 }).addTo(this.map);
    if (legend) {
      const c = L.control({ position: "bottomleft" });
      c.onAdd = () => { const d = L.DomUtil.create("div", "legend"); d.innerHTML = `<b>Ward zones</b><br><i style="background:${ZONE_COLOUR.RED}"></i>Red - city admin<br><i style="background:${ZONE_COLOUR.ORANGE}"></i>Orange - ward officer<br><i style="background:${ZONE_COLOUR.GREEN}"></i>Green - on track`; return d; };
      c.addTo(this.map);
    }
    this.ready = this.load();
  }
  async load() {
    const [geo, z] = await Promise.all([api("/api/map/boundaries"), api("/api/map/zones")]);
    this.zones = z; this.geo = geo;
    this.layer = L.geoJSON(geo, {
      style: f => this.style(f.properties.ward_id),
      onEachFeature: (f, l) => {
        const id = f.properties.ward_id; this.layers[id] = l;
        l.on("click", e => { this.select(id); if (this.onPick) this.onPick(id, e.latlng); });
        l.on("mouseover", () => { if (id !== this.sel) l.setStyle({ weight: 2.2, color: "#16202e" }); });
        l.on("mouseout", () => l.setStyle(this.style(id)));
        this.tip(l, id);
      }
    }).addTo(this.map);
    this.invalidate();
    return this;
  }
  tip(l, id) {
    const p = this.layers[id].feature.properties, s = this.zones.wards[id];
    l.bindTooltip(`<b>${esc(p.ward_name)}</b> (${esc(id)})<br>${ZONE_LABEL[s.zone]} zone - ${s.open} open`, { sticky: true });
  }
  style(id) {
    const s = this.zones.wards[id], dim = this.scopeOnly && s.mine === false;
    return { fillColor: ZONE_COLOUR[s.zone], fillOpacity: dim ? .12 : (id === this.sel ? .85 : .62), color: id === this.sel ? "#16202e" : "#ffffff", weight: id === this.sel ? 3 : .8, opacity: dim ? .3 : 1 };
  }
  async refresh() {
    this.zones = await api("/api/map/zones");
    Object.keys(this.layers).forEach(id => { this.layers[id].setStyle(this.style(id)); this.layers[id].unbindTooltip(); this.tip(this.layers[id], id); });
    return this.zones;
  }
  select(id, zoom = false) {
    const prev = this.sel; this.sel = id;
    if (prev && this.layers[prev]) this.layers[prev].setStyle(this.style(prev));
    const l = this.layers[id]; if (!l) return;
    l.setStyle(this.style(id)); l.bringToFront();
    if (zoom) this.map.fitBounds(l.getBounds(), { maxZoom: 14, padding: [30, 30] });
    if (this.onSelect) this.onSelect(id);
  }
  fitMine() { const ls = Object.entries(this.layers).filter(([id]) => this.zones.wards[id].mine).map(([, l]) => l); if (ls.length) this.map.fitBounds(L.featureGroup(ls).getBounds(), { padding: [20, 20] }); }
  invalidate() { setTimeout(() => { this.map.invalidateSize(); if (!this.sel && this.layer) this.map.fitBounds(this.layer.getBounds(), { padding: [10, 10] }); }, 80); }
}

/* ---------- complaint list + drawer (ward officer & city admin) ---------- */
function complaintTable(rows, { showWard = true } = {}) {
  if (!rows.length) return `<div class="empty">No complaints match these filters.</div>`;
  return `<div class="table-wrap"><table><thead><tr><th>ID</th>${showWard ? "<th>Ward</th>" : ""}<th>Issue</th><th>Priority</th><th>Status</th><th>Handled by</th><th>Reported</th></tr></thead><tbody>` +
    rows.map(c => `<tr class="click" data-id="${esc(c.public_id)}" tabindex="0"><td><b>${esc(c.public_id)}</b>${c.is_demo ? ' <span class="badge b-Rejected">demo</span>' : ""}</td>${showWard ? `<td>${esc(c.ward_name)}<br><span class="muted small">${esc(c.ward_id)}</span></td>` : ""}<td><b>${esc(c.category)}</b><div class="clamp muted small">${esc(c.description)}</div>${c.supporters ? `<span class="small">${c.supporters} more affected</span>` : ""}</td><td>${badge(c.priority)}</td><td>${badge(c.status)}${dueBadge(c)}${c.status === "Rejected" && (c.resolution_note || "").startsWith("Irrelevant photo") ? '<br><span class="small">Irrelevant photo</span>' : ""}</td><td>${handlerBadge(c)}</td><td class="small">${fmtDate(c.created_at)}</td></tr>`).join("") + `</tbody></table></div>`;
}
function bindRows(root, open) {
  $$("tr.click", root).forEach(tr => { tr.addEventListener("click", () => open(tr.dataset.id)); tr.addEventListener("keydown", e => { if (e.key === "Enter") open(tr.dataset.id); }); });
}
function timelineHTML(events) {
  return `<ul class="timeline">` + events.map(e => `<li class="${e.kind === "escalated" ? "esc" : ""}"><b>${esc(e.to_status || e.kind)}</b> <span class="muted">- ${esc(e.actor)}, ${fmtDate(e.created_at)}</span>${e.note ? `<br>${esc(e.note)}` : ""}</li>`).join("") + `</ul>`;
}
async function openDrawer(publicId, me, onChange) {
  const scrim = $("#scrim"), dr = $("#drawer");
  const c = await api("/api/complaints/" + encodeURIComponent(publicId));
  const isCity = me.role === "HIGHER_ADMIN";
  const STAT = ["Submitted", "Under Review", "In Progress", "Resolved", "Rejected", "Reopened"];
  dr.innerHTML = `<button class="btn sm close" id="dClose" aria-label="Close">Close</button>
    <h2>${esc(c.public_id)} ${badge(c.status)} ${badge(c.priority)}</h2>
    <p><b>${esc(c.category)}</b> - ${esc(c.ward_name)} (${esc(c.ward_id)})</p>
    <p class="muted small">Reported ${fmtDate(c.created_at)} by ${esc(c.citizen_name || "citizen")} | Handled by ${handlerBadge(c)}</p>
    ${c.escalated ? `<div class="callout red"><b>Escalated to city administration.</b> ${esc(c.escalation_reason || "")}</div>` : ""}
    <p style="white-space:pre-wrap">${esc(c.description)}</p>
    ${c.location_text ? `<p class="muted small">Location: ${esc(c.location_text)}</p>` : ""}
    ${c.has_photo ? `<p><img alt="Photo submitted with the complaint" src="/api/complaints/${encodeURIComponent(c.public_id)}/photo" style="max-width:100%;border-radius:10px"></p>` : ""}
    <p class="muted small">Auto-suggested priority: ${esc(c.suggested_priority)} (keyword rules - an officer decides)</p>
    <h3>History</h3>${timelineHTML(c.events)}
    <div id="dActions"></div>`;
  const acts = $("#dActions", dr);
  if (c.can_edit) {
    acts.innerHTML = `<h3>Update complaint</h3>
      <div class="row"><label>Status<select id="uStatus">${STAT.map(s => `<option ${s === c.status ? "selected" : ""}>${s}</option>`).join("")}</select></label>
      <label>Priority<select id="uPrio">${["HIGH", "MEDIUM", "LOW"].map(s => `<option ${s === c.priority ? "selected" : ""}>${s}</option>`).join("")}</select></label></div>
      <label>Note to citizen <span class="hint">(required to resolve or reject)</span><textarea id="uNote"></textarea></label>
      <button type="button" class="btn sm" id="uDraft">Draft with AI</button>
      <button class="btn primary" id="uSave">Save update</button>
      ${!c.escalated ? `<hr style="border:0;border-top:1px solid var(--line);margin:18px 0"><label>Reason to escalate to city administration<input type="text" id="eNote" placeholder="e.g. needs BESCOM / BWSSB / large budget"></label><button class="btn" id="eBtn">Escalate to city admin</button>` : ""}
      ${c.escalated && isCity ? `<hr style="border:0;border-top:1px solid var(--line);margin:18px 0"><button class="btn" id="rBtn">Return to ward officer</button>` : ""}
      <p class="form-msg" id="dMsg" role="status"></p>`;
    const msg = $("#dMsg", dr);
    const send = async (url, method, body, ok) => { try { await api(url, { method, body }); toast(ok); closeDrawer(); onChange && onChange(); } catch (e) { say(msg, e.message, "err"); } };
    $("#uDraft", dr).onclick = async () => { say(msg, "Drafting..."); try { const d = await api("/api/complaints/" + encodeURIComponent(c.public_id) + "/draft", { method: "POST" }); $("#uNote", dr).value = d.text.slice(0, 1000); say(msg, "Check and edit before saving."); } catch (e) { say(msg, e.message, "err"); } };
    $("#uSave", dr).onclick = () => send("/api/complaints/" + encodeURIComponent(c.public_id), "PATCH", { status: $("#uStatus").value, priority: $("#uPrio").value, note: $("#uNote").value }, "Complaint updated");
    const e = $("#eBtn", dr); if (e) e.onclick = () => send("/api/complaints/" + encodeURIComponent(c.public_id) + "/escalation", "POST", { action: "escalate", note: $("#eNote").value }, "Escalated to city administration");
    const r = $("#rBtn", dr); if (r) r.onclick = () => send("/api/complaints/" + encodeURIComponent(c.public_id) + "/escalation", "POST", { action: "return", note: "" }, "Returned to ward officer");
  } else {
    acts.innerHTML = `<div class="callout info">${c.escalated ? "This complaint is with the city administration. You can follow its progress here but cannot change it." : "You can view this complaint but not edit it."}</div>`;
  }
  scrim.hidden = false; dr.hidden = false; $("#dClose").focus();
  $("#dClose").onclick = closeDrawer; scrim.onclick = closeDrawer;
  document.dispatchEvent(new CustomEvent("drawer", { detail: { c, me, onChange } }));
}
function closeDrawer() { $("#scrim").hidden = true; $("#drawer").hidden = true; }
document.addEventListener("keydown", e => { if (e.key === "Escape" && $("#drawer") && !$("#drawer").hidden) closeDrawer(); });

async function filteredComplaints(prefix, extra = {}) {
  const q = new URLSearchParams(extra);
  ["status", "priority", "category", "q", "ward_id"].forEach(k => { const el = $("#" + prefix + "_" + k); if (el && el.value) q.set(k, el.value); });
  return api("/api/complaints?" + q.toString());
}