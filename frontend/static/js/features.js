/* After photos, "Me too" and target times. Loaded on every signed-in page. */
const afterPhotoUrl = id => `/api/complaints/${encodeURIComponent(id)}/after-photo`;
const photoHTML = (url, label) => `<figure style="margin:8px 0;flex:1;min-width:140px"><figcaption class="small muted">${label}</figcaption><img alt="${label} photo" src="${url}" style="max-width:100%;border-radius:10px"></figure>`;

/* ---------- officer drawer ---------- */
document.addEventListener("drawer", ({ detail: { c, me, onChange } }) => {
  const dr = $("#drawer"), history = $(".timeline", dr).previousElementSibling;
  const info = document.createElement("div");
  info.innerHTML = `<p class="small">${dueBadge(c).replace("<br>", "")}${c.supporters ? ` | ${c.supporters} more affected` : ""}${c.rating ? ` | Citizen rating ${c.rating}/5` : ""}</p>
    ${c.has_after_photo ? photoHTML(afterPhotoUrl(c.public_id), "After") : ""}`;
  history.before(info);

  const save = $("#uSave", dr);
  if (!save || ["Resolved", "Rejected"].includes(c.status)) return;
  const box = document.createElement("div");
  box.innerHTML = `<label>After photo <span class="hint">(required to resolve)</span><input type="file" id="aPhoto" accept="image/png,image/jpeg,image/webp"></label>
    <button type="button" class="btn sm" id="aSend">Upload photo</button><p class="form-msg" role="status"></p>`;
  save.before(box);
  $("#aSend", box).onclick = async () => {
    const file = $("#aPhoto", box).files[0], msg = $(".form-msg", box);
    if (!file) return say(msg, "Choose a photo first.", "err");
    const body = new FormData(); body.set("photo", file);
    say(msg, "Uploading...");
    try {
      await api(afterPhotoUrl(c.public_id), { method: "POST", body });
      say(msg, "Photo uploaded. Now set the status to Resolved and save.", "ok");
      onChange && onChange();
    } catch (e) { say(msg, e.message, "err"); }
  };
});

document.addEventListener("DOMContentLoaded", () => {
  const form = $("#cf");
  if (form) { meToo(form); beforeAfter(); }
  else if (location.pathname === "/city") targetTimes();
});

/* ---------- citizen: "Me too" ---------- */
function meToo(form) {
  const box = document.createElement("div");
  $("#send").parentElement.before(box);
  let last = "";
  const check = async () => {
    // wardId() and pick come from the citizen page
    const category = $("#cat").value, ward = typeof wardId === "function" ? wardId() : "";
    const spot = typeof pick !== "undefined" && pick;
    const q = new URLSearchParams({ ward_id: ward, category, ...(spot ? { lat: pick.lat, lng: pick.lng } : {}) }).toString();
    if (q === last) return;
    last = q;
    if (!category || !ward) { box.innerHTML = ""; return; }
    const rows = await api("/api/complaints/nearby?" + q);
    if (q !== last) return;
    box.innerHTML = rows.length ? `<div class="callout info"><b>Already reported ${spot ? "near this spot" : "in this ward"}</b>` + rows.map(r =>
      `<p>${esc(r.location_text || r.category)}<br><span class="small">${esc(r.status)}, ${fmtDate(r.created_at)}${r.distance != null ? `, about ${r.distance} m away` : ""}, ${r.supporters} more affected</span><br>
      <button type="button" class="btn sm" data-support="${esc(r.public_id)}" ${r.supported ? "disabled" : ""}>${r.supported ? "You added Me too" : "Me too"}</button></p>`).join("") +
      `<span class="small">Not the same problem? Carry on and submit yours.</span></div>` : "";
  };
  box.addEventListener("click", async e => {
    const b = e.target.closest("[data-support]");
    if (!b) return;
    b.disabled = true;
    try {
      await api(`/api/complaints/${b.dataset.support}/support`, { method: "POST" });
      b.textContent = "You added Me too";
      toast("Added. You will get an alert when its status changes.");
    } catch (err) { b.disabled = false; toast(err.message); }
  });
  form.addEventListener("reset", () => { last = ""; box.innerHTML = ""; });
  setInterval(() => check().catch(() => { last = ""; }), 1000);
}

/* ---------- citizen: before and after photos ---------- */
function beforeAfter() {
  const list = $("#mineList");
  new MutationObserver(async () => {
    if (!$("article:not([data-photos])", list)) return;
    const cards = $$("article:not([data-photos])", list);
    cards.forEach(a => a.setAttribute("data-photos", ""));
    const byId = new Map((await api("/api/complaints")).map(c => [c.public_id, c]));
    cards.forEach(a => {
      const c = byId.get(($("[data-t]", a) || {}).dataset?.t);
      if (!c) return;
      if (c.status === "Resolved") $("[data-t]", a).before(ratingBox(c));
      if (!c.has_after_photo) return;
      const row = document.createElement("div");
      row.className = "row";
      row.innerHTML = (c.has_photo ? photoHTML(`/api/complaints/${encodeURIComponent(c.public_id)}/photo`, "Before") : "") + photoHTML(afterPhotoUrl(c.public_id), "After");
      $("[data-t]", a).before(row);
    });
  }).observe(list, { childList: true });
}

function ratingBox(c) {
  const box = document.createElement("div");
  box.style.margin = "8px 0";
  const draw = n => {
    box.innerHTML = `<span class="small">${n ? "Your rating" : "Fixed? Rate the work"} </span>` + [1, 2, 3, 4, 5].map(i =>
      `<button type="button" class="btn sm" data-s="${i}" aria-label="${i} of 5 stars" aria-pressed="${i === n}">${i <= n ? "★" : "☆"}</button>`).join(" ");
  };
  box.onclick = async e => {
    const b = e.target.closest("[data-s]");
    if (!b) return;
    try {
      const r = await api(`/api/complaints/${encodeURIComponent(c.public_id)}/rating`, { method: "POST", body: { stars: Number(b.dataset.s) } });
      draw(r.rating); toast("Thank you for rating");
    } catch (err) { toast(err.message); }
  };
  draw(c.rating || 0);
  return box;
}

/* ---------- city admin: target hours per category ---------- */
async function targetTimes() {
  const hours = await api("/api/deadlines");
  const card = document.createElement("div");
  card.className = "card"; card.style.marginTop = "18px";
  card.innerHTML = `<h2>Target times (hours)</h2><p class="muted small">An open complaint that misses its target goes to the city administration. Changes apply to new and reopened complaints.</p>
    <div class="row">${Object.entries(hours).map(([k, v]) => `<label>${esc(k)}<input type="number" min="1" max="2160" step="1" data-cat="${esc(k)}" value="${v}"></label>`).join("")}</div>
    <button type="button" class="btn primary">Save target times</button>`;
  $("main").append(card);
  $("button", card).onclick = async () => {
    const body = Object.fromEntries($$("[data-cat]", card).map(i => [i.dataset.cat, Number(i.value)]));
    try { await api("/api/deadlines", { method: "PUT", body }); toast("Target times saved"); } catch (e) { toast(e.message); }
  };
}