/* Voice, drafts, emergency banner, assignment, route, hotspots, report, monsoon switch. */
const addCard = html => { const d = document.createElement("div"); d.className = "card"; d.style.marginTop = "18px"; d.innerHTML = html; $("main").append(d); return d; };

document.addEventListener("DOMContentLoaded", () => {
  if ($("#cf")) citizenExtras();
  else if (["/ward", "/city"].includes(location.pathname)) officerExtras().catch(e => toast(e.message));
});

function citizenExtras() {
  const desc = $("#desc"), ids = ["cat", "ward", "desc", "aRoad", "aCircle", "aArea", "aPin"];
  const warn = document.createElement("div");
  warn.className = "callout red"; warn.hidden = true;
  warn.innerHTML = `<b>Is anyone in danger? Call now too.</b><br>Emergency <a href="tel:112">112</a>, electricity (BESCOM) <a href="tel:1912">1912</a>, water and sewage (BWSSB) <a href="tel:1916">1916</a>. This form does not alert emergency services.`;
  desc.parentElement.after(warn);
  const check = () => { warn.hidden = !/live wire|exposed wire|open manhole|electrocut|fire|collapse|ತಂತಿ|तार/i.test(desc.value); };

  // Draft: kept on this device until sent or signed out
  const save = () => { check(); try { localStorage.setItem("draft", JSON.stringify(Object.fromEntries(ids.map(i => [i, $("#" + i)?.value || ""])))); } catch (_) {} };
  const drop = () => { try { localStorage.removeItem("draft"); } catch (_) {} warn.hidden = true; };
  $("#cf").addEventListener("input", save);
  $("#cf").addEventListener("reset", drop);
  $("#logout").addEventListener("click", drop);
  setTimeout(() => { try { const d = JSON.parse(localStorage.getItem("draft")); if (d) { ids.forEach(i => { if (d[i] && $("#" + i)) $("#" + i).value = d[i]; }); check(); } } catch (_) {} }, 800);
  addEventListener("offline", () => toast("No signal. Your text is saved; send it when you are back online."));
  addEventListener("online", () => toast("Back online. You can submit now."));

  const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Speech) return;
  const row = document.createElement("div");
  row.style.marginBottom = "14px";
  row.innerHTML = `<select id="vLang" aria-label="Voice language" style="width:auto;display:inline-block"><option value="en-IN">English</option><option value="kn-IN">ಕನ್ನಡ</option><option value="hi-IN">हिन्दी</option></select> <button type="button" class="btn sm">Speak the problem</button>`;
  desc.parentElement.after(row);
  $("button", row).onclick = () => {
    const r = new Speech(); r.lang = $("#vLang").value;
    r.onresult = e => { desc.value = (desc.value + " " + e.results[0][0].transcript).trim(); save(); };
    r.onerror = () => toast("Could not hear you. Check the microphone permission.");
    r.start(); toast("Listening...");
  };
}

document.addEventListener("drawer", async ({ detail: { c } }) => {
  if (!c.can_edit) return;
  const url = `/api/complaints/${encodeURIComponent(c.public_id)}/assignment`;
  const a = await api(url), box = document.createElement("div");
  box.innerHTML = `<h3>Department and crew</h3><div class="row"><label>Department ${a.saved ? "" : '<span class="hint">(suggested, please confirm)</span>'}<select>${a.departments.map(d => `<option ${d === a.department ? "selected" : ""}>${esc(d)}</option>`).join("")}</select></label>
    <label>Crew<input type="text" maxlength="60" value="${esc(a.crew)}"></label></div><button type="button" class="btn sm">Save assignment</button>`;
  $("#dActions").prepend(box);
  $("button", box).onclick = async () => { try { await api(url, { method: "PUT", body: { department: $("select", box).value, crew: $("input", box).value } }); toast("Assignment saved"); } catch (e) { toast(e.message); } };
});

async function officerExtras() {
  const [spots, rain] = await Promise.all([api("/api/hotspots"), api("/api/monsoon")]);
  const city = location.pathname === "/city";
  const card = addCard(`<h2>Tools</h2><div class="row"><button class="btn" id="xRoute">Plan today's route</button>
    <label>Report month<input type="month" id="xMonth" class="btn"></label><button class="btn" id="xReport">Download report (Excel CSV)</button></div>
    <div id="xLinks"></div><label><input type="checkbox" id="xRain" ${rain.on ? "checked" : ""} ${city ? "" : "disabled"}> Monsoon mode: new flooding, drain and fallen-tree complaints become HIGH</label>
    <h2>Repeat hotspots (90 days)</h2>${spots.length ? '<div class="map sm" id="xMap"></div>' : '<p class="muted">No repeat hotspots yet.</p>'}`);
  $("#xRain").onchange = e => api("/api/monsoon", { method: "PUT", body: { on: e.target.checked } }).then(() => toast("Saved"), err => toast(err.message));
  $("#xReport").onclick = () => { const m = $("#xMonth").value; if (!m) return toast("Choose a month"); location.href = "/api/reports/monthly?month=" + m; };
  $("#xRoute").onclick = async () => {
    let left = (await api("/api/complaints?status=open")).filter(c => c.can_edit && c.lat != null && c.status !== "Rejected");
    if (!left.length) return void ($("#xLinks").textContent = "No open complaints with a map spot.");
    const stops = [left.shift()];  // highest priority first, then nearest neighbour
    while (left.length && stops.length < 10) {
      const a = stops.at(-1), dist = b => Math.hypot(a.lat - b.lat, a.lng - b.lng);
      left.sort((p, q) => dist(p) - dist(q)); stops.push(left.shift());
    }
    const pts = stops.map(s => s.lat + "," + s.lng), end = pts.pop();
    $("#xLinks").innerHTML = `<p><a target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&destination=${end}&waypoints=${encodeURIComponent(pts.join("|"))}">Open ${stops.length}-stop route in Google Maps</a></p>`;
  };
  if (!spots.length) return;
  const map = L.map("xMap").setView([12.97, 77.59], 11);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "&copy; OpenStreetMap contributors" }).addTo(map);
  spots.forEach(s => L.circleMarker([s.lat, s.lng], { radius: 6 + 2 * s.n, color: "#d4322b", fillOpacity: .45 }).bindTooltip(`${esc(s.ward_name)}: ${esc(s.category)}, ${s.n} reports`).addTo(map));
  new ResizeObserver(() => map.invalidateSize()).observe(card);
}